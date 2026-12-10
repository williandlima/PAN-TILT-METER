"""App desktop SÓ DE INCLINAÇÃO (app_version.TILT_ONLY, 2.5.0+) — sem hardware.

O mesmo código gera dois apps; este teste roda o modelo "inclinacao" (como o
executável gerado com INCLINOMETRO_MODELO=inclinacao) com uma fonte que manda
inclinação E azimute, como o firmware 1.7.1 manda, e confere que o app:

  1. tem nome, pasta de dados e versão do modelo próprios;
  2. não mostra o cartão do azimute nem a resolução do azimute;
  3. descarta o pan na entrada: nada de azimute no histórico;
  4. gera o relatório PDF da aquisição sem nenhuma menção ao azimute;
  5. exporta o CSV da aquisição sem a coluna do azimute;
  6. Modo Vibração: resultado, PDF e CSV só com a inclinação.

E que o modelo de 2 eixos continua igual (pan na tela e nos relatórios).
Ver run.sh. Requer PyQt5 e pdftotext (poppler) para conferir o texto do PDF.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python-app"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["INCLINOMETRO_MODELO"] = "inclinacao"

from PyQt5.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

import app_version  # noqa: E402
import ui.main_window as mw  # noqa: E402
from data_source.base import AngleReading, build_vibration_readings  # noqa: E402
from limits.history_export import export_session_csv, export_vibration_csv  # noqa: E402
from limits.history_store import HistoryStore  # noqa: E402
from limits.limit_tracker import PAN_AXIS, TILT_AXIS  # noqa: E402
from limits.vibration_stats import analyze_axis  # noqa: E402
from report.report_generator import generate_report, generate_vibration_report  # noqa: E402
from ui.settings_dialog import SettingsDialog  # noqa: E402
from ui.vibration_dialog import VibrationResultDialog  # noqa: E402

failures = 0
TMP = tempfile.mkdtemp(prefix="inclinacao_test_")


def check(name: str, ok: bool, detail: str = "") -> None:
    global failures
    print(f"  {'OK    ' if ok else 'FALHOU'} {name}{': ' + detail if detail else ''}")
    if not ok:
        failures += 1


def pump(seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def pdf_text(path: str) -> str | None:
    if not shutil.which("pdftotext"):
        return None
    return subprocess.run(["pdftotext", path, "-"], capture_output=True, text=True).stdout


class FakeBle:
    """Fonte BLE falsa que manda inclinação E azimute (como o firmware 1.7.1)."""

    instances: list["FakeBle"] = []
    label = "Bluetooth BLE (AA:BB:CC:DD:EE:FF)"
    firmware_version = "1.7.1"
    supports_calibration = True
    supports_peak_reset = False
    supports_vibration_capture = False

    def __init__(self, device_address: str = "") -> None:
        self._stop = threading.Event()
        FakeBle.instances.append(self)

    def start(self, on_reading, on_error=None) -> None:
        def run():
            i = 0
            while not self._stop.is_set():
                i += 1
                on_reading(AngleReading(angle_deg=1.0 + 0.1 * (i % 5), timestamp=time.time(), pan_deg=25.0 + i,
                                        angle_min_deg=0.9, angle_max_deg=1.5, pan_min_deg=20.0, pan_max_deg=40.0))
                time.sleep(0.05)
        threading.Thread(target=run, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()


print("=== app só de inclinação (INCLINOMETRO_MODELO=inclinacao) ===")
check("1. modelo, nome e pasta de dados próprios",
      app_version.TILT_ONLY and app_version.APP_VARIANT == "Inclinacao" and "Inclinação" in app_version.APP_NAME,
      f"{app_version.APP_MODEL} / {app_version.APP_VARIANT} / {app_version.APP_NAME}")

mw.BleAngleSource = FakeBle
db = os.path.join(TMP, "h.db")
mw.HistoryStore = lambda: HistoryStore(db)
w = mw.MainWindow()
w.show()
w._settings.mode = "ble"
w._settings.ble_address = "AA:BB:CC:DD:EE:FF"
pump(0.2)
check("2. cartão do azimute escondido, o da inclinação visível",
      not w._axis_widgets[PAN_AXIS]["frame"].isVisible() and w._axis_widgets[TILT_AXIS]["frame"].isVisible())
check("2. título da janela com o modelo", "Inclinação" in w.windowTitle(), w.windowTitle())
sd = SettingsDialog(w._settings, w)
check("2. Configurações sem a resolução do azimute", not sd.pan_resolution_combo.isVisibleTo(sd))

w._start()
pump(1.5)
sid = w._history.current_session_id
w._stop()
readings = w._history.get_readings(sid)
events = w._history.get_limit_events(sid) if hasattr(w._history, "get_limit_events") else []
check("3. leituras gravadas, nenhuma com azimute",
      len(readings) > 5 and all(r.pan_deg is None for r in readings), f"{len(readings)} leituras")
check("3. nenhum evento de limite do azimute", all(e.axis != PAN_AXIS for e in events), f"{len(events)} eventos")
session = w._history.get_session(sid)
check("3. aquisição registra o modelo do app", "só inclinação" in (session.app_version or ""), session.app_version)

pdf = os.path.join(TMP, "aquisicao.pdf")
generate_report(pdf, session, readings, events)
txt = pdf_text(pdf)
check("4. relatório da aquisição sem azimute",
      os.path.getsize(pdf) > 1000 and (txt is None or ("Inclinação" in txt and "zimute" not in txt and "(pan)" not in txt)),
      "" if txt is None else f"{len(txt)} caracteres")

csvp = os.path.join(TMP, "aquisicao.csv")
export_session_csv(csvp, session, readings, events)
header = [ln for ln in open(csvp, encoding="utf-8-sig").read().splitlines() if not ln.startswith("#")][0]
check("5. CSV da aquisição sem a coluna do azimute", header == "data_hora;t_s;inclinacao_graus", header)

# Modo Vibração: captura com tilt, pan e giro do tilt (firmware 1.7.1).
import math  # noqa: E402

fs = 500.0
ts = [i / fs for i in range(2500)]
cap = build_vibration_readings(
    [round(0.3 * math.sin(2 * math.pi * 2.0 * t), 2) for t in ts],
    [round(2.0 * math.cos(2 * math.pi * 4.5 * t), 2) for t in ts],
    fs, time.time(),
    tilt_rates_dps=[round(0.3 * 2 * math.pi * 2.0 * math.cos(2 * math.pi * 2.0 * t), 2) for t in ts],
    rate_measured=True,
)
from data_source.base import strip_pan_capture  # noqa: E402

cap = strip_pan_capture(cap)
check("6. captura: pan descartado, taxa real mantida",
      all(r.pan_deg is None and r.pan_rate_dps is None for r in cap) and cap.rate_hz == fs)
tilt = analyze_axis(cap, fs, TILT_AXIS)
dlg = VibrationResultDialog(tilt.stats, None, w, on_save_csv=lambda: None)
from PyQt5.QtWidgets import QLabel  # noqa: E402

shown = " ".join(lb.text() for lb in dlg.findChildren(QLabel))
check("6. janela de resultado sem o bloco do azimute", "zimute" not in shown and "Inclinação" in shown)
vpdf = os.path.join(TMP, "vibracao.pdf")
generate_vibration_report(vpdf, None, cap, tilt, None, rate_hz=fs, rate_measured=True, firmware_version="1.7.1")
vt = pdf_text(vpdf)
check("6. relatório de vibração sem azimute",
      os.path.getsize(vpdf) > 1000 and (vt is None or ("Inclinação" in vt and "zimute" not in vt)))
vcsv = os.path.join(TMP, "vibracao.csv")
export_vibration_csv(vcsv, cap, fs)
vh = [ln for ln in open(vcsv, encoding="utf-8-sig").read().splitlines() if not ln.startswith("#")][0]
check("6. CSV de vibração sem as colunas do pan", "pan" not in vh and vh.startswith("amostra;t_s;tilt_graus"), vh)

# O modelo de 2 eixos não mudou: mesmas funções com TILT_ONLY desligado.
print("=== modelo de 2 eixos continua igual ===")
app_version.TILT_ONLY = False
pdf2 = os.path.join(TMP, "aquisicao_2eixos.pdf")
both = [AngleReading(angle_deg=1.0, timestamp=time.time() + i, pan_deg=10.0 + i) for i in range(20)]
generate_report(pdf2, None, both, [])
t2 = pdf_text(pdf2)
check("2 eixos: relatório com azimute", t2 is None or "Azimute" in t2)
csv2 = os.path.join(TMP, "aquisicao_2eixos.csv")
export_session_csv(csv2, session, both, [])
h2 = [ln for ln in open(csv2, encoding="utf-8-sig").read().splitlines() if not ln.startswith("#")][0]
check("2 eixos: CSV com a coluna do azimute", h2.endswith(";azimute_graus"), h2)

print("\nAPP SÓ INCLINAÇÃO: TUDO OK" if failures == 0 else f"\nAPP SÓ INCLINAÇÃO: {failures} FALHA(S)")
sys.exit(1 if failures else 0)
