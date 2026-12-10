"""Diálogos do Modo Vibração: configurar a captura (duração/taxa) e exibir
o resultado (estatísticas + opção de salvar relatório em PDF)."""
from __future__ import annotations

import app_version

from typing import TYPE_CHECKING

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog,
    QComboBox,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
)

if TYPE_CHECKING:
    from limits.vibration_stats import VibrationStats

# Espelham VIBRATION_MAX_RATE_HZ e VIBRATION_MAX_SAMPLES de
# firmware/src/Config.h (1.7.0) — o firmware limita os dois de qualquer jeito,
# mas repetir aqui permite avisar o usuário ANTES da captura, em vez de
# deixá-lo descobrir a truncagem depois, no resultado. Firmware anterior à
# 1.7.0 vai a 500 amostras/s e 6000 amostras.
MAX_RATE_HZ = 1000
MAX_SAMPLES = 10000
LEGACY_MAX_RATE_HZ = 500
LEGACY_MAX_SAMPLES = 6000
# Taxas que o firmware 1.7.0 faz EXATAS (1000 / N amostras/s: o sensor
# amostra a 1 kHz e a captura guarda 1 a cada N).
RATE_CHOICES_HZ = (1000, 500, 250, 200, 100, 50, 25)
DEFAULT_RATE_HZ = 500
DEFAULT_DURATION_S = 20


def _dlpf_hz(rate_hz: float, legacy: bool = False) -> float:
    from limits.vibration_stats import dlpf_bandwidth_hz

    return dlpf_bandwidth_hz(rate_hz, legacy=legacy)


def firmware_supports_1khz(version: str | None) -> bool:
    """True para firmware >= 1.7.0. Versão desconhecida conta como antiga:
    firmware antigo limita a 500/s sem avisar a taxa real, e o app calcularia
    as frequências com a pedida (o dobro, a 1000/s)."""
    if not version:
        return False
    try:
        return tuple(int(p) for p in version.split(".")[:3]) >= (1, 7, 0)
    except ValueError:
        return False


class VibrationConfigDialog(QDialog):
    def __init__(self, parent=None, firmware_version: str | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Modo Vibração — Configurar captura")
        self._legacy = not firmware_supports_1khz(firmware_version)
        self._max_samples = LEGACY_MAX_SAMPLES if self._legacy else MAX_SAMPLES
        max_rate = LEGACY_MAX_RATE_HZ if self._legacy else MAX_RATE_HZ

        layout = QVBoxLayout(self)

        info = QLabel(
            "Posicione o pan-tilt na posição de referência (ex: 90°) e use "
            "\"Calibrar\" antes de iniciar, para que a variação registrada "
            "seja relativa a essa posição."
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        form = QFormLayout()

        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(5, 600)
        self.duration_spin.setValue(DEFAULT_DURATION_S)
        self.duration_spin.setSuffix(" s")
        form.addRow("Duração da captura:", self.duration_spin)

        self.rate_combo = QComboBox()
        for rate in RATE_CHOICES_HZ:
            if rate <= max_rate:
                self.rate_combo.addItem(f"{rate} amostras/s", rate)
        default = DEFAULT_RATE_HZ if DEFAULT_RATE_HZ <= max_rate else max_rate
        self.rate_combo.setCurrentIndex(max(0, self.rate_combo.findData(default)))
        self.rate_combo.currentIndexChanged.connect(self._update_capacity_note)
        form.addRow("Taxa de amostragem:", self.rate_combo)
        self.duration_spin.valueChanged.connect(self._update_capacity_note)

        layout.addLayout(form)

        if self._legacy:
            legacy = QLabel(
                f"Firmware {firmware_version}: até {LEGACY_MAX_RATE_HZ} amostras/s. Grave o firmware "
                "1.7.0 ou mais novo para capturar a 1000 amostras/s, com o giroscópio no tilt."
            )
            legacy.setWordWrap(True)
            legacy.setStyleSheet("color: #b26a00;")
            layout.addWidget(legacy)

        # O firmware trunca a captura em MAX_SAMPLES amostras por eixo (limite
        # de RAM do buffer). Antes isso acontecia em silêncio: pedindo 30s a
        # 500Hz, vinham 12s e nada avisava. Agora o limite é dito na hora de
        # configurar, não descoberto depois no relatório.
        self.capacity_note = QLabel()
        self.capacity_note.setWordWrap(True)
        layout.addWidget(self.capacity_note)
        self._update_capacity_note()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _rate(self) -> int:
        return int(self.rate_combo.currentData() or DEFAULT_RATE_HZ)

    def _update_capacity_note(self) -> None:
        duration = self.duration_spin.value()
        rate = self._rate()
        requested = duration * rate
        nyquist = rate / 2.0
        if requested > self._max_samples:
            max_duration = self._max_samples / rate
            self.capacity_note.setText(
                f"⚠ A {rate} amostras/s, o firmware captura no máximo {self._max_samples} amostras "
                f"(~{max_duration:.0f} s). A captura será truncada nesse limite, "
                f"e não nos {duration} s pedidos."
            )
            self.capacity_note.setStyleSheet("color: #c62828; font-weight: bold;")
        else:
            self.capacity_note.setText(
                f"{requested} amostras por eixo. Mede de {1.0 / duration:.2f} Hz (resolução) até "
                f"{nyquist:.0f} Hz (Nyquist); o filtro do sensor fica em {_dlpf_hz(rate, self._legacy):.0f} Hz, "
                f"e o que vibra acima disso chega atenuado."
            )
            self.capacity_note.setStyleSheet("color: #888;")

    def result_values(self) -> tuple[float, float]:
        return float(self.duration_spin.value()), float(self._rate())


def _fmt_peaks(stats: "VibrationStats") -> str:
    if not stats.peaks:
        return "Frequência dominante: nenhum pico confiável (sinal compatível com ruído)."
    parts = [
        f"{p.freq_hz:.2f} Hz ({p.amplitude_deg:.3f}°, SNR {p.snr_db:.0f} dB)" for p in stats.peaks
    ]
    head = f"Frequência dominante: <b>{parts[0]}</b>"
    if len(parts) > 1:
        head += "<br>Outros picos: " + "; ".join(parts[1:])
    return head


def _fmt_bands(stats: "VibrationStats") -> str:
    if not stats.bands:
        return ""
    cells = []
    for lo, hi, rms in stats.bands:
        label = f"{lo:.0f}–{hi:.0f} Hz" if lo > 0 else f"&lt; {hi:.0f} Hz"
        cells.append(f"{label}: {rms:.3f}°")
    return "RMS por faixa: " + " &nbsp;|&nbsp; ".join(cells)


def _format_axis_summary(title: str, stats: "VibrationStats") -> str:
    lines = [
        f"<b>{title}</b>" + (f" &nbsp;<i>({stats.method})</i>" if stats.method else ""),
        f"Desvio padrão: {stats.std_dev_deg:.3f}° &nbsp;|&nbsp; "
        f"RMS: {stats.rms_deg:.3f}° &nbsp;|&nbsp; "
        f"Pico a pico: {stats.peak_to_peak_deg:.3f}°",
        f"Mínimo / Máximo: {stats.min_deg:.3f}° / {stats.max_deg:.3f}°",
    ]
    if stats.rate_rms_dps is not None:
        lines.append(f"Velocidade angular RMS: {stats.rate_rms_dps:.3f} °/s")
    lines.append(_fmt_peaks(stats))
    bands = _fmt_bands(stats)
    if bands:
        lines.append(bands)
    if stats.lateral_accel_rms_mg is not None:
        lines.append(
            f"Aceleração lateral (acelerômetro − giro): {stats.lateral_accel_rms_mg:.1f} mg RMS "
            "— o que o método só com acelerômetro leria como inclinação."
        )
    return "<br>".join(lines)


def capture_header(stats: "VibrationStats", rate_hz: float, requested_hz: float | None, repeated: int, measured: bool) -> str:
    rate_txt = f"{rate_hz:.3f} amostras/s" + (" (medida no ESP32)" if measured else "")
    if requested_hz and abs(requested_hz - rate_hz) > 0.01 * requested_hz:
        rate_txt += f", pedida {requested_hz:.0f}"
    text = (
        f"Amostras: {stats.n_samples} &nbsp;|&nbsp; duração efetiva: {stats.duration_s:.2f} s &nbsp;|&nbsp; "
        f"taxa: {rate_txt}<br>"
        f"Resolução de frequência: {rate_hz / max(stats.n_samples, 1):.3f} Hz &nbsp;|&nbsp; "
        f"faixa útil até {min(rate_hz / 2.0, _dlpf_hz(rate_hz, not measured)):.0f} Hz "
        f"(filtro do sensor {_dlpf_hz(rate_hz, not measured):.0f} Hz)"
    )
    if repeated:
        text += f"<br><span style='color:#c62828'>{repeated} amostras com leitura inválida foram repetidas.</span>"
    return text


class VibrationResultDialog(QDialog):
    def __init__(
        self,
        stats: "VibrationStats",
        pan_stats: "VibrationStats | None" = None,
        parent=None,
        on_save_csv=None,
        header: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Modo Vibração — Resultado da captura")
        self._save_requested = False

        layout = QVBoxLayout(self)

        blocks = [
            header or f"Amostras: {stats.n_samples}  (duração efetiva: {stats.duration_s:.2f} s)",
            _format_axis_summary("Inclinação (tilt)", stats),
        ]
        if pan_stats is not None:
            blocks.append(_format_axis_summary("Azimute (pan)", pan_stats))
        elif not app_version.TILT_ONLY:  # app só de inclinação: nem menciona o pan
            blocks.append(
                "<b>Azimute (pan)</b><br>não capturado — firmware anterior à v1.3.0."
            )

        label = QLabel("<br><br>".join(blocks))
        label.setTextFormat(Qt.RichText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        # Com picos, faixas e aceleração lateral (2.5.0) o texto ficou longo:
        # dentro de uma área com rolagem, em vez de ser cortado embaixo.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(label)
        scroll.setMinimumSize(720, 420)
        layout.addWidget(scroll, 1)

        save_btn = QPushButton("Salvar relatório PDF...")
        save_btn.clicked.connect(self._on_save)
        layout.addWidget(save_btn)

        # CSV com as amostras cruas (diagnóstico de trancos e vibração). Não
        # fecha a janela: dá para salvar o CSV e depois o PDF.
        if on_save_csv is not None:
            csv_btn = QPushButton("Salvar CSV...")
            csv_btn.setToolTip(
                "Amostras da captura em CSV para Excel: tilt (fusão e só acelerômetro) e "
                "velocidade do giro no tilt."
                + ("" if app_version.TILT_ONLY else " Também a velocidade e o ângulo do pan.")
            )
            csv_btn.clicked.connect(on_save_csv)
            layout.addWidget(csv_btn)

        close_btn = QPushButton("Fechar")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)

    def _on_save(self) -> None:
        self._save_requested = True
        self.accept()

    @property
    def save_requested(self) -> bool:
        return self._save_requested
