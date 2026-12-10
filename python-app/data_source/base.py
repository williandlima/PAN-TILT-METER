"""Interface comum de fonte de dados de ângulo.

Tanto o modo simulado quanto os modos reais (Modbus RTU via USB, BLE)
implementam esta interface, permitindo trocar a fonte sem alterar o resto
do app (UI, rastreamento de limites, histórico e relatório).
"""
from __future__ import annotations

import dataclasses
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable

# Faixa física do eixo de inclinação (-60 a +60 graus), usada para
# clamping/validação.
ANGLE_MIN_DEG = -60.0
ANGLE_MAX_DEG = 60.0

# Limite do azimute (pan). Espelha PAN_MIN_DEG/PAN_MAX_DEG de
# firmware/src/Config.h: não é a faixa mecânica, é a trava do integrador e o
# teto do protocolo (int16 × 100 = ±327,67°). A faixa que a simulação percorre
# é PAN_SIM_TRAVEL_DEG.
PAN_MIN_DEG = -320.0
PAN_MAX_DEG = 320.0
PAN_SIM_TRAVEL_DEG = 90.0


@dataclass(frozen=True)
class AngleReading:
    """Uma leitura dos eixos do inclinômetro.

    `pan_deg` é opcional: fica `None` quando a fonte não fornece azimute —
    caso de um ESP32 com firmware anterior à v1.2.0, que não expõe o
    registrador/characteristic de pan. Todo o resto do app (limites,
    histórico, relatório) trata `None` como "este eixo não foi medido" e
    simplesmente o ignora, em vez de assumir zero.
    """

    angle_deg: float
    timestamp: float  # segundos desde epoch (time.time())
    pan_deg: float | None = None

    # Só preenchido em capturas do Modo Vibração: a velocidade angular bruta
    # do eixo de azimute, como o firmware a envia (`pan_deg` é a integral
    # dela). Guardar as duas não é redundância — a análise espectral do
    # azimute precisa da taxa, cujo ruído é branco, enquanto os gráficos e as
    # estatísticas no tempo precisam do ângulo. Ver `limits.vibration_stats`.
    pan_rate_dps: float | None = None

    # Só em capturas do Modo Vibração com firmware >= 1.7.0: a velocidade
    # angular em torno do eixo do TILT (giroscópio) e o ângulo de tilt só
    # pelo acelerômetro. Com os dois, `angle_deg` passa a ser a FUSÃO: o
    # acelerômetro dá a parte lenta (e o zero calibrado), o giro a parte
    # rápida — o acelerômetro sozinho confunde aceleração lateral (translação
    # do mastro, tranco do motor) com inclinação. Ver
    # `limits.vibration_stats.fuse_tilt`.
    tilt_rate_dps: float | None = None
    tilt_accel_deg: float | None = None

    # Extremos medidos pelo próprio firmware desde a última calibração/reset,
    # a partir da v1.5.0. Ficam `None` com firmware mais antigo, e aí o app
    # calcula os extremos por conta própria a partir das leituras (ver
    # `limits.limit_tracker`).
    #
    # Por que o firmware faz isso melhor que o app: ele amostra a 100 Hz,
    # enquanto o app só recebe leituras a 4-5 Hz (poll Modbus de 250 ms,
    # notify BLE de 200 ms) e ainda por cima recebe o valor suavizado para a
    # tela. Uma rajada de vento real de 2° durando meio segundo chegava aqui
    # como 0,78°; medida no firmware, chega como 1,76°. Ver o bloco
    # ANGLE_PEAK_* em firmware/src/Config.h.
    angle_min_deg: float | None = None
    angle_max_deg: float | None = None
    pan_min_deg: float | None = None
    pan_max_deg: float | None = None


class VibrationReadings(list):
    """Lista das amostras de uma captura do Modo Vibração, com os dados da
    captura que não cabem em cada amostra. É uma `list` comum para todo o
    resto do app (relatório, histórico, CSV)."""

    rate_hz: float = 0.0              # taxa REAL (medida pelo firmware >= 1.7.0)
    requested_rate_hz: float = 0.0    # o que foi pedido no diálogo
    repeated_samples: int = 0         # quadros de lixo substituídos pelo anterior
    firmware_rate_measured: bool = False


def strip_pan(reading: AngleReading) -> AngleReading:
    """A mesma leitura sem nada do azimute — usado pelo app só de
    inclinação (app_version.TILT_ONLY): o firmware manda o pan, o app o
    descarta na entrada, e todo o resto (tela, histórico, relatórios, CSV) já
    trata pan `None` como "eixo não medido"."""
    return dataclasses.replace(reading, pan_deg=None, pan_rate_dps=None, pan_min_deg=None, pan_max_deg=None)


def strip_pan_capture(readings: list[AngleReading]) -> list[AngleReading]:
    """`strip_pan` numa captura do Modo Vibração, mantendo os dados da
    captura (taxa real, amostras repetidas) quando ela é uma VibrationReadings."""
    out = VibrationReadings(strip_pan(r) for r in readings)
    for attr in ("rate_hz", "requested_rate_hz", "repeated_samples", "firmware_rate_measured"):
        if hasattr(readings, attr):
            setattr(out, attr, getattr(readings, attr))
    return out


# Motivo do erro da captura (firmware >= 1.7.0: VibrationCapture::Error).
VIBRATION_ERROR_MESSAGES = {
    1: "parâmetros inválidos (duração ou taxa zero).",
    2: "o ESP32 não conseguiu esvaziar a memória do sensor a tempo e perdeu amostras. Repita a captura.",
    3: "o sensor parou de enviar dados (reiniciou ou não responde). Verifique a ligação e repita.",
    4: "falha de comunicação com o sensor no meio da captura. Repita a captura.",
}


def vibration_error_message(code: int | None) -> str:
    base = "Firmware reportou erro durante a captura de vibração"
    detail = VIBRATION_ERROR_MESSAGES.get(code or 0)
    return f"{base}: {detail}" if detail else f"{base}."


def build_vibration_readings(
    angles_deg: list[float],
    pan_rates_dps: list[float] | None,
    rate_hz: float,
    t_start: float,
    tilt_rates_dps: list[float] | None = None,
    requested_rate_hz: float | None = None,
    repeated_samples: int = 0,
    rate_measured: bool = False,
) -> VibrationReadings:
    """Monta as amostras de uma captura de vibração a partir das séries
    brutas de cada eixo, usada pelas três fontes de dados.

    `rate_hz` é a taxa REAL da captura: com firmware >= 1.7.0 ela vem medida
    do próprio ESP32 (o relógio do sensor erra ~1%), e é dela que saem os
    instantes das amostras — e, portanto, todas as frequências do espectro.

    `pan_rates_dps` são **velocidades angulares** (graus/s), como o firmware
    as envia, e são convertidas aqui para variação angular — ver
    `limits.vibration_stats.pan_rates_to_angles`. Passe `None` (ou uma lista
    de tamanho diferente do eixo de tilt) quando o firmware conectado não
    fornecer o eixo de azimute: as amostras saem com `pan_deg` nulo.

    `tilt_rates_dps` (firmware >= 1.7.0): velocidade angular do giro em torno
    do eixo do tilt. Com ela, `angle_deg` vira a fusão giro + acelerômetro
    (`fuse_tilt`) e o ângulo só do acelerômetro fica em `tilt_accel_deg`.
    """
    # Import local para `data_source` não depender de numpy quando só as
    # leituras contínuas forem usadas, e para não amarrar a ordem de import
    # entre os pacotes `data_source` e `limits`.
    from limits.vibration_stats import fuse_tilt, pan_rates_to_angles

    n = len(angles_deg)
    pan_angles: list[float] | None = None
    if pan_rates_dps is not None and len(pan_rates_dps) == n:
        pan_angles = pan_rates_to_angles(pan_rates_dps, rate_hz)
    has_gyro_tilt = tilt_rates_dps is not None and len(tilt_rates_dps) == n and n > 1
    tilt = fuse_tilt(angles_deg, tilt_rates_dps, rate_hz) if has_gyro_tilt else list(angles_deg)

    out = VibrationReadings(
        AngleReading(
            angle_deg=tilt[i],
            timestamp=t_start + i / rate_hz,
            pan_deg=pan_angles[i] if pan_angles is not None else None,
            pan_rate_dps=pan_rates_dps[i] if pan_angles is not None else None,
            tilt_rate_dps=tilt_rates_dps[i] if has_gyro_tilt else None,
            tilt_accel_deg=angles_deg[i] if has_gyro_tilt else None,
        )
        for i in range(n)
    )
    out.rate_hz = float(rate_hz)
    out.requested_rate_hz = float(requested_rate_hz if requested_rate_hz is not None else rate_hz)
    out.repeated_samples = int(repeated_samples)
    out.firmware_rate_measured = bool(rate_measured)
    return out


# Firmware mais antigo que isto funciona, mas sem correções importantes
# (pan travando, Modo Vibração via USB) — a tela avisa para regravar.
MIN_RECOMMENDED_FIRMWARE = (1, 6, 6)


def firmware_outdated(version: str | None) -> bool:
    """True se `version` ("1.6.1") for mais antiga que MIN_RECOMMENDED_FIRMWARE."""
    if not version:
        return False
    try:
        parts = tuple(int(p) for p in version.split("."))
    except ValueError:
        return False
    return parts < MIN_RECOMMENDED_FIRMWARE


ReadingCallback = Callable[[AngleReading], None]
ErrorCallback = Callable[[str], None]
# Percentual 0-100 e, opcionalmente, o rótulo da fase atual. A captura tem
# duas fases de duração comparável em taxas altas — amostrar e depois
# transferir as amostras do ESP32 — e sem o rótulo a segunda parecia
# travamento: a barra ficava cravada em 100% por dezenas de segundos.
VibrationProgressCallback = Callable[..., None]
VibrationDoneCallback = Callable[[list[AngleReading] | None, str | None], None]  # amostras, erro


class IAngleDataSource(ABC):
    """Fonte de leituras de ângulo, entregues via callback em thread própria."""

    @abstractmethod
    def start(self, on_reading: ReadingCallback, on_error: ErrorCallback | None = None) -> None:
        """Inicia a leitura em background e passa a chamar on_reading periodicamente."""

    @abstractmethod
    def stop(self) -> None:
        """Para a leitura em background. Deve ser seguro chamar mesmo se não iniciado."""

    @property
    @abstractmethod
    def label(self) -> str:
        """Nome curto exibido na UI (ex: 'Simulação' ou 'USB/Modbus RTU')."""

    @property
    def firmware_version(self) -> str | None:
        """Versão do firmware do ESP32 conectado ("1.6.6"), lida ao conectar;
        `None` enquanto não foi lida, ou se a fonte não tem firmware
        (simulação)."""
        return None

    @property
    def supports_calibration(self) -> bool:
        """Indica se esta fonte suporta `calibrate()`. Por padrão, não."""
        return False

    def calibrate(self) -> None:
        """Zera os dois eixos (tilt e pan) na posição atual.

        É uma ação só, de propósito: o firmware zera tilt e pan juntos no
        mesmo comando (`COIL_CALIBRATE`/`CHAR_CALIBRATE_UUID`), então a UI
        expõe um único botão "Calibrar".

        Chamada de forma síncrona (bloqueante) pelo chamador; fontes que
        suportam calibração devem sobrescrever este método. Levanta
        `NotImplementedError` se a fonte não suportar.
        """
        raise NotImplementedError("Esta fonte de dados não suporta calibração.")

    @property
    def supports_peak_reset(self) -> bool:
        """Indica se esta fonte mede os extremos no dispositivo e portanto
        precisa que `reset_peaks()` seja chamado junto com o reset local dos
        limites. Por padrão, não — nesse caso os extremos são calculados no
        app e zerá-los ali basta."""
        return False

    def reset_peaks(self) -> None:
        """Manda o dispositivo esquecer os extremos, sem mexer no zero.

        Diferente de `calibrate()`, que move a referência dos dois eixos.
        Chamada de forma síncrona (bloqueante) pelo chamador. No-op por
        padrão, para o botão de reset da UI funcionar igual em qualquer fonte.
        """
        return

    @property
    def supports_vibration_capture(self) -> bool:
        """Indica se esta fonte suporta captura de vibração em alta taxa
        (`start_vibration_capture`). Por padrão, não."""
        return False

    def start_vibration_capture(
        self,
        duration_s: float,
        rate_hz: float,
        on_progress: VibrationProgressCallback,
        on_done: VibrationDoneCallback,
    ) -> None:
        """Inicia uma captura de amostras em alta taxa por `duration_s`
        segundos, a ~`rate_hz` amostras/s — usada para caracterizar
        vibração/variação angular (ex: efeito de vento em um mastro), que a
        leitura contínua normal (poll a cada ~250ms) não consegue captar.

        Não bloqueante: roda em background e chama `on_progress(percentual)`
        periodicamente e `on_done(amostras, erro)` ao final — `amostras` é
        `None` e `erro` descreve a falha (ou cancelamento) em caso de erro.
        Fontes que suportam devem sobrescrever este método. Levanta
        `NotImplementedError` se a fonte não suportar.
        """
        raise NotImplementedError("Esta fonte de dados não suporta captura de vibração.")

    def stop_vibration_capture(self) -> None:
        """Cancela uma captura de vibração em andamento, se houver. Seguro
        chamar mesmo sem captura em andamento. No-op por padrão."""
        return
