"""Estatísticas de uma captura de vibração: pico-a-pico, desvio padrão, RMS
e espectro de frequência (FFT) a partir das amostras registradas em alta
taxa. Independente da fonte de dados, como o restante de `limits/`.

O pipeline da FFT (`compute_fft` + `find_dominant_peak`) segue práticas
padrão de análise espectral para deixar o resultado mais confiável e claro:

1. **Remoção de tendência linear** (não só a média): uma deriva lenta
   durante a captura (ex: pequeno movimento real, drift térmico) apareceria
   como energia falsa perto de 0 Hz se só a média fosse removida.
2. **Janela de Hann** antes da FFT: sem janela (retangular, implícita), o
   espectro sofre "vazamento" (spectral leakage) — a energia de uma
   frequência real se espalha pelos bins vizinhos, borrando picos e criando
   lóbulos secundários. A amplitude é corrigida pelo ganho coerente da
   janela para o valor em graus continuar fisicamente correto.
3. **Zero-padding até a próxima potência de 2**: interpola o espectro para
   uma curva mais suave (mesma técnica usada no app Android, que precisa
   disso pela FFT radix-2) — não aumenta a resolução real (que continua
   sendo 1/duração), só deixa o gráfico mais legível.
4. **Amplitude de um lado só (single-sided) corrigida**: os bins não-DC e
   não-Nyquist são dobrados, para o valor reportado bater com a amplitude
   física real da oscilação (antes, o valor cru da FFT subestimava a
   amplitude pela metade).
5. **Frequência e amplitude dominantes com interpolação parabólica em dB**:
   em vez de só o bin de pico (limitado à resolução rate_hz/n), ajusta uma
   parábola nos 3 pontos ao redor do pico. O ajuste é feito sobre a
   magnitude em decibéis porque o lóbulo principal da janela de Hann é
   quase gaussiano, e gaussiana em escala log é exatamente parábola — isso
   corrige tanto a frequência quanto a **perda de amplitude por scalloping**
   (o zero-padding do passo 3 faz o tom cair entre bins, e o bin de pico
   sozinho chega a subestimar a amplitude em 12,5%).
6. **SNR mínimo contra o piso de ruído LOCAL**: só reporta uma frequência
   dominante se o pico for significativamente mais alto que o ruído à sua
   volta — evita apontar "frequência dominante" num sinal que é só ruído
   aleatório. O piso é medido numa janela em torno do pico, e não no
   espectro inteiro, porque no eixo de azimute o ruído não é branco (ver
   abaixo) e uma mediana global daria falso positivo garantido.

O firmware manda o eixo de **azimute como velocidade angular** (graus/s),
não como ângulo, porque o ângulo de pan é obtido por integração com ZUPT e o
ZUPT apaga de propósito o que integra enquanto o eixo está parado — que é
justamente a condição de um ensaio de vibração.

Por isso o azimute guarda as DUAS séries: `pan_rates_to_angles` produz o
ângulo, usado nos gráficos no tempo e nas estatísticas (desvio padrão, RMS,
pico a pico), e a taxa original fica em `pan_rate_dps`, usada na detecção do
pico dominante. Não é redundância: o passo 6 supõe piso de ruído plano, e o
ruído do giroscópio só é branco na taxa — no ângulo integrado ele vira
passeio aleatório (1/f²) e a detecção acusaria pico em ruído puro. Ver
`analyze_axis`.

Desde o firmware 1.7.0 o **tilt** também tem o giroscópio (`tilt_rate_dps`),
e o ângulo analisado passa a ser a fusão dos dois (`fuse_tilt`): o
acelerômetro não distingue inclinação de aceleração lateral — num mastro que
balança, a ponta translada além de girar, e a aceleração dessa translação
aparece como inclinação falsa (a 2 Hz, num mastro de 10 m, maior que a
rotação verdadeira). O giro só vê rotação; o acelerômetro fica com a parte
lenta e com a referência ao zero calibrado. A diferença entre os dois é
reportada como "aceleração lateral" (`lateral_accel_rms_mg`).

Além do pico dominante, cada eixo traz os até 3 maiores picos confiáveis
(`peaks`), o RMS por faixa de frequência (`bands`, por Parseval) e o RMS da
velocidade angular — o que a taxa de 1000 amostras/s passou a permitir ver.
"""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from limits.limit_tracker import PAN_AXIS, TILT_AXIS

if TYPE_CHECKING:
    from data_source.base import AngleReading

# Abaixo dessa frequência não é considerado pico dominante — evita que
# deriva lenta residual (não totalmente removida pelo detrend) ou o
# lóbulo da janela ao redor de 0 Hz seja confundido com vibração real.
MIN_PEAK_FREQ_HZ = 0.15

# Margem de segurança (dB) somada ao limiar teórico de SNR — ver
# `_min_snr_db_for_bins`.
_SNR_SAFETY_MARGIN_DB = 8.0

# Piso absoluto: mesmo com poucos bins (limiar teórico baixo), nunca aceita
# um pico com menos que isso de SNR.
_SNR_FLOOR_DB = 6.0

# Janela usada para medir o piso de ruído em torno do pico (ver
# `find_dominant_peak`): uma fração do espectro, com um mínimo absoluto para
# a mediana continuar estatisticamente significativa em capturas curtas.
_NOISE_WINDOW_DIVISOR = 16
_NOISE_WINDOW_MIN_BINS = 16

# Frequência de cruzamento da fusão giro + acelerômetro do tilt (ver
# `fuse_tilt`): abaixo dela vale o acelerômetro, acima o giro. Baixa o
# bastante para o balanço de mastro (1-5 Hz) e qualquer vibração ficarem
# inteiros com o giro (a 1 Hz o acelerômetro pesa menos de 1%), alta o
# bastante para o desvio residual do giro em poucos segundos não aparecer.
FUSION_CROSSOVER_HZ = 0.3

# Faixas do RMS por frequência (Hz). A última vai até Nyquist; faixas acima
# de Nyquist não aparecem.
BAND_EDGES_HZ = (0.0, 1.0, 5.0, 20.0, 100.0)

# Quantos picos confiáveis listar por eixo, e a largura (em resoluções reais
# de frequência, 1/duração) apagada em volta de cada pico já encontrado antes
# de procurar o próximo — o lóbulo principal da janela de Hann tem ±2.
MAX_PEAKS = 3
_PEAK_EXCLUSION_RESOLUTIONS = 3.0


@dataclass(frozen=True)
class VibrationStats:
    n_samples: int
    duration_s: float
    mean_deg: float
    std_dev_deg: float
    rms_deg: float
    peak_to_peak_deg: float
    min_deg: float
    max_deg: float
    dominant_freq_hz: float | None = None
    dominant_amplitude_deg: float | None = None
    dominant_snr_db: float | None = None
    # 1.7.0 (firmware) / 2.5.0 (app):
    # RMS da velocidade angular (°/s), da série já sem a média; None se o
    # eixo não tem giro (tilt de firmware antigo).
    rate_rms_dps: float | None = None
    # Até MAX_PEAKS picos confiáveis, do maior para o menor (o 1º é o
    # dominante).
    peaks: tuple["DominantPeak", ...] = ()
    # (início Hz, fim Hz, RMS °) por faixa — ver BAND_EDGES_HZ.
    bands: tuple[tuple[float, float, float], ...] = ()
    # Só no tilt com giro: RMS da diferença acelerômetro - fusão, convertida
    # em aceleração lateral (mg). Inclui o ruído do acelerômetro (~5 mg RMS
    # na banda de 184 Hz).
    lateral_accel_rms_mg: float | None = None
    # Como o ângulo foi obtido: "giroscópio + acelerômetro", "acelerômetro"
    # ou "giroscópio".
    method: str = ""


@dataclass(frozen=True)
class DominantPeak:
    freq_hz: float
    amplitude_deg: float
    snr_db: float


def capture_rate_hz(readings: list["AngleReading"], fallback: float = 0.0) -> float:
    """Taxa REAL de uma captura, a partir dos instantes das amostras (que as
    fontes de dados montam com a taxa medida pelo firmware >= 1.7.0). Usar
    esta, e nunca a taxa pedida no diálogo: o firmware arredonda o pedido
    para 1000/N amostras/s, e o relógio do sensor erra ~1%."""
    rate = getattr(readings, "rate_hz", 0.0) or 0.0
    if rate > 0:
        return float(rate)
    if len(readings) > 1:
        span = readings[-1].timestamp - readings[0].timestamp
        if span > 0:
            return (len(readings) - 1) / span
    return float(fallback)


def dlpf_bandwidth_hz(rate_hz: float, legacy: bool = False) -> float:
    """Banda do filtro interno do MPU6050 durante a captura (espelha
    Mpu6050::setDlpfForSampleRate do firmware 1.7.0): o que vibra acima dela
    chega atenuado. O firmware escolhe pela taxa NOMINAL 1000/N; aqui chega a
    taxa REAL medida (o relógio do sensor erra ~1%), então ela é levada de
    volta à nominal antes de comparar — 100/s medidos como 99,4 Hz davam o
    filtro de 10 Hz em vez de 21 (revisão).

    `legacy`: captura de firmware anterior à 1.7.0 (sem taxa medida), que
    usava 21 Hz abaixo de 200/s, 44 até 400/s e 94 acima."""
    if legacy:
        return 94.0 if rate_hz >= 400 else 44.0 if rate_hz >= 200 else 21.0
    if rate_hz <= 0:
        return 5.0
    nominal = 1000.0 / max(1, round(1000.0 / rate_hz))
    if nominal >= 1000:
        return 184.0
    if nominal >= 400:
        return 94.0
    if nominal >= 200:
        return 44.0
    if nominal >= 100:
        return 21.0
    if nominal >= 50:
        return 10.0
    return 5.0


def fuse_tilt(
    accel_deg: list[float], rate_dps: list[float], rate_hz: float, crossover_hz: float = FUSION_CROSSOVER_HZ
) -> list[float]:
    """Ângulo de tilt pela fusão acelerômetro + giroscópio, em fase zero.

    `g` = integral do giro (sem a média, que é o bias); `d` = acelerômetro -
    `g`. O resultado é `g + LP(d)`: as frequências baixas vêm do
    acelerômetro (inclusive a média, relativa ao zero calibrado), as altas do
    giro, e a soma dos pesos é exatamente 1 em toda frequência (filtro
    complementar). O passa-baixa é aplicado pela FFT, com resposta real
    1/(1+(f/fc)^4) — sem atraso de fase, o que um filtro em tempo real não
    consegue —, sobre o sinal espelhado, para a emenda da FFT não criar um
    degrau.
    """
    a = np.asarray(accel_deg, dtype=float)
    n = len(a)
    if n < 2:
        return [float(v) for v in a]
    w = np.asarray(rate_dps, dtype=float)
    dt = 1.0 / rate_hz
    w0 = w - w.mean()
    g = np.concatenate(([0.0], np.cumsum((w0[:-1] + w0[1:]) * 0.5 * dt)))
    d = a - g
    ext = np.concatenate((d, d[::-1]))
    f = np.fft.rfftfreq(len(ext), d=dt)
    h = 1.0 / (1.0 + (f / crossover_hz) ** 4)
    lp = np.fft.irfft(np.fft.rfft(ext) * h, n=len(ext))[:n]
    return [float(v) for v in g + lp]


def band_rms(values: np.ndarray, rate_hz: float, edges: tuple[float, ...] = BAND_EDGES_HZ) -> tuple[tuple[float, float, float], ...]:
    """RMS da série (sem a tendência linear) em cada faixa de frequência, por
    Parseval sobre a FFT com janela de Hann normalizada pela ENERGIA da
    janela: a soma dos quadrados das faixas fica igual à variância (para um
    sinal estacionário). Sem janela, um tom que não fecha um número inteiro
    de ciclos na captura vaza para as faixas vizinhas (medido: 18% de um tom
    de 1,3 Hz numa captura de 5 s aparecia abaixo de 1 Hz); com Hann o
    vazamento fica a ±2 bins do tom."""
    n = len(values)
    if n < 4:
        return ()
    x = np.arange(n, dtype=float)
    slope, intercept = np.polyfit(x, values, 1)
    detrended = values - (slope * x + intercept)
    window = np.hanning(n)
    spec = np.fft.rfft(detrended * window)
    freqs = np.fft.rfftfreq(n, d=1.0 / rate_hz)
    power = np.abs(spec) ** 2 / (n * float(np.sum(window ** 2)))
    power[1:] *= 2.0
    if n % 2 == 0:
        power[-1] /= 2.0  # o bin de Nyquist não tem par
    nyquist = rate_hz / 2.0
    bounds = [e for e in edges if e < nyquist] + [nyquist]
    out = []
    for lo, hi in zip(bounds[:-1], bounds[1:]):
        upper = (freqs <= hi) if hi >= nyquist else (freqs < hi)
        lower = (freqs >= lo) if lo > 0 else (freqs > 0)  # DC fora: é a média
        mask = lower & upper
        out.append((float(lo), float(hi), float(math.sqrt(power[mask].sum()))))
    return tuple(out)


def pan_rates_to_angles(rates_dps: list[float], rate_hz: float) -> list[float]:
    """Converte a série de velocidade angular do pan (graus/s) na variação
    angular correspondente (graus).

    O firmware envia o eixo de pan como TAXA, não como ângulo — ver
    `firmware/src/VibrationCapture.h`. Aqui ela é integrada (regra do
    trapézio) e a tendência linear resultante é removida.

    A remoção da tendência não é cosmética: o bias residual do giroscópio é
    uma constante somada à taxa, e integrar uma constante dá exatamente uma
    rampa linear. Tirar a reta ajustada elimina esse termo por construção, e
    o que sobra é a oscilação em torno da posição média — que é o que o
    ensaio de vibração quer medir. É também por isso que integrar no tempo
    aqui é tão bom quanto integrar no domínio da frequência: o único termo
    que a integração amplificaria de forma problemática é justamente o que a
    reta remove.
    """
    n = len(rates_dps)
    if n == 0:
        return []
    rates = np.asarray(rates_dps, dtype=float)
    dt = 1.0 / rate_hz

    # Trapézio cumulativo, começando em zero.
    angles = np.concatenate(([0.0], np.cumsum((rates[:-1] + rates[1:]) * 0.5 * dt))) if n > 1 else np.zeros(1)

    if n > 1:
        x = np.arange(n, dtype=float)
        slope, intercept = np.polyfit(x, angles, 1)
        angles = angles - (slope * x + intercept)
    return [float(v) for v in angles]


def _axis_values(readings: list["AngleReading"], axis: str) -> np.ndarray:
    """Série numérica do eixo pedido. Levanta erro se o eixo não foi medido —
    quem chama deve checar antes (ver `has_pan_samples`)."""
    if axis == PAN_AXIS:
        if any(r.pan_deg is None for r in readings):
            raise ValueError("Captura sem amostras do eixo de azimute.")
        return np.array([r.pan_deg for r in readings], dtype=float)
    return np.array([r.angle_deg for r in readings], dtype=float)


def has_pan_samples(readings: list["AngleReading"]) -> bool:
    """True se a captura tem o eixo de azimute em todas as amostras."""
    return bool(readings) and all(r.pan_deg is not None for r in readings)


def compute_stats(readings: list["AngleReading"], axis: str = TILT_AXIS) -> VibrationStats:
    if not readings:
        raise ValueError("Nenhuma amostra na captura.")
    values = _axis_values(readings, axis)
    duration = readings[-1].timestamp - readings[0].timestamp
    return VibrationStats(
        n_samples=len(readings),
        duration_s=duration,
        mean_deg=float(values.mean()),
        std_dev_deg=float(values.std()),
        rms_deg=float(np.sqrt(np.mean(values ** 2))),
        peak_to_peak_deg=float(values.max() - values.min()),
        min_deg=float(values.min()),
        max_deg=float(values.max()),
    )


def _next_pow2(n: int) -> int:
    return 1 if n <= 1 else 1 << (n - 1).bit_length()


def _spectrum(values: np.ndarray, rate_hz: float) -> tuple[np.ndarray, np.ndarray]:
    """Espectro de amplitude de um lado só de uma série qualquer, com os
    passos 1-4 do pipeline descrito no topo do módulo. A unidade da saída é a
    mesma da entrada (graus, ou graus/s no caso da taxa do azimute)."""
    n = len(values)

    x = np.arange(n, dtype=float)
    slope, intercept = np.polyfit(x, values, 1)
    detrended = values - (slope * x + intercept)

    window = np.hanning(n) if n > 1 else np.ones(n)
    coherent_gain = window.mean() if n > 1 else 1.0
    windowed = detrended * window

    n_fft = _next_pow2(n)
    spectrum = np.fft.rfft(windowed, n=n_fft)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / rate_hz)

    magnitude = np.abs(spectrum) / (n * coherent_gain)
    if len(magnitude) > 2:
        magnitude[1:-1] *= 2.0  # single-sided: dobra tudo, exceto DC e Nyquist
    return freqs, magnitude


def _pan_rates(readings: list["AngleReading"]) -> np.ndarray:
    if any(r.pan_rate_dps is None for r in readings):
        raise ValueError("Captura sem a velocidade angular do eixo de azimute.")
    return np.array([r.pan_rate_dps for r in readings], dtype=float)


def _rate_spectrum_to_angle(freqs: np.ndarray, rate_magnitudes: np.ndarray) -> np.ndarray:
    """Converte um espectro de velocidade angular (graus/s) no espectro de
    amplitude angular correspondente (graus): uma oscilação de amplitude A em
    `f` tem velocidade de amplitude `A*2*pi*f`, logo `A = R(f) / (2*pi*f)`.

    O bin de 0 Hz vira zero — ali a divisão explodiria, e é justamente onde
    mora o bias do giroscópio, que não é vibração."""
    angle = np.zeros_like(rate_magnitudes)
    nonzero = freqs > 0
    angle[nonzero] = rate_magnitudes[nonzero] / (2.0 * np.pi * freqs[nonzero])
    return angle


def compute_fft(
    readings: list["AngleReading"], rate_hz: float, axis: str = TILT_AXIS
) -> tuple[np.ndarray, np.ndarray]:
    """Retorna `(frequências_hz, amplitude_graus)` do espectro da variação
    angular — amplitude de um lado só, corrigida pela janela, já pronta pra
    ler diretamente como a amplitude física da oscilação naquela frequência
    (ver notas do módulo sobre o pipeline completo).

    No eixo de azimute o espectro é calculado a partir da VELOCIDADE angular
    e depois convertido para amplitude angular — ver `analyze_axis`."""
    if not readings:
        raise ValueError("Nenhuma amostra na captura.")
    if axis == PAN_AXIS:
        freqs, rate_magnitudes = _spectrum(_pan_rates(readings), rate_hz)
        return freqs, _rate_spectrum_to_angle(freqs, rate_magnitudes)
    return _spectrum(_axis_values(readings, axis), rate_hz)


def _min_snr_db_for_bins(num_bins: int) -> float:
    """Limiar de SNR mínimo, ajustado pelo número de bins pesquisados.

    Sob ruído puro (sem vibração periódica real), a magnitude de cada bin
    da FFT segue aproximadamente uma distribuição de Rayleigh i.i.d.. Quanto
    mais bins são pesquisados, maior a chance de que o maior deles pareça
    "alto" só por acaso (estatística de valores extremos) — um limiar fixo
    de poucos dB gera falso positivo com sinais de centenas/milhares de
    bins. O valor esperado do máximo de `M` amostras Rayleigh i.i.d. fica
    ~10*log10(ln(M)/ln(2)) dB acima da mediana; somamos uma margem de
    segurança fixa por cima disso.
    """
    m = max(int(num_bins), 2)
    theoretical_db = 10.0 * math.log10(math.log(m) / math.log(2))
    return max(_SNR_FLOOR_DB, theoretical_db + _SNR_SAFETY_MARGIN_DB)


def find_dominant_peak(
    freqs: np.ndarray,
    magnitudes: np.ndarray,
    min_freq_hz: float = MIN_PEAK_FREQ_HZ,
    min_snr_db: float | None = None,
) -> DominantPeak | None:
    """Identifica a frequência dominante do espectro, com refinamento
    sub-bin (interpolação parabólica) e um teste de confiança (SNR contra o
    piso de ruído). Retorna `None` se nenhum pico for confiável — ou seja, o
    sinal é compatível com ruído, sem vibração periódica clara."""
    if len(freqs) < 3:
        return None

    start_idx = int(np.searchsorted(freqs, min_freq_hz))
    if start_idx >= len(magnitudes) - 1:
        return None

    search = magnitudes[start_idx:]
    if min_snr_db is None:
        min_snr_db = _min_snr_db_for_bins(len(search))
    peak_idx = start_idx + int(np.argmax(search))

    freq_step = freqs[1] - freqs[0] if len(freqs) > 1 else 0.0
    peak_freq = float(freqs[peak_idx])
    peak_amp = float(magnitudes[peak_idx])
    if start_idx < peak_idx < len(magnitudes) - 1:
        # Interpolação parabólica sobre a magnitude em DECIBÉIS, não sobre a
        # magnitude linear. O lóbulo principal da janela de Hann é quase
        # gaussiano, e uma gaussiana em escala logarítmica é exatamente uma
        # parábola — por isso o ajuste em dB acerta o vértice (frequência E
        # amplitude) muito melhor que o ajuste linear.
        #
        # Isso não é refinamento cosmético: o zero-padding até a próxima
        # potência de 2 (passo 3 do pipeline) muda o espaçamento dos bins, de
        # modo que um tom que caía no centro de um bin passa a cair entre
        # bins. Nessa condição a magnitude do bin de pico subestima a
        # amplitude real em até 12,5% (perda de scalloping da janela de
        # Hann), e o ajuste parabólico linear ainda erra até 5,6%. Medido com
        # senóides sintéticas varrendo o deslocamento sub-bin inteiro, o
        # ajuste em dB reduz o erro máximo para 2,9%.
        alpha, beta, gamma = (
            20.0 * math.log10(max(float(magnitudes[i]), 1e-12))
            for i in (peak_idx - 1, peak_idx, peak_idx + 1)
        )
        denom = alpha - 2 * beta + gamma
        if denom != 0:
            p = 0.5 * (alpha - gamma) / denom
            p = max(-1.0, min(1.0, p))
            peak_freq = float(freqs[peak_idx] + p * freq_step)
            peak_amp = float(10.0 ** ((beta - 0.25 * (alpha - gamma) * p) / 20.0))

    # Piso de ruído: mediana do espectro numa JANELA LOCAL em torno do pico,
    # excluindo os bins do próprio pico (a mediana é robusta a outliers, ou
    # seja, ao próprio pico e a eventuais harmônicos).
    #
    # A janela é local, e não o espectro inteiro, porque comparar o pico com
    # a mediana global só é justo se o piso de ruído for PLANO em toda a
    # faixa — e na prática ele não é. O filtro passa-baixa interno do
    # MPU6050 (DLPF) derruba o ruído acima da sua banda de passagem, então
    # num espectro que vai bem além dela a mediana global é puxada para
    # baixo pela região já filtrada, e qualquer ondulação de ruído na parte
    # não filtrada ganha um SNR enorme. Medido com ruído puro filtrado a
    # 500 Hz de amostragem: o piso global dava 49 dB de SNR (falso positivo
    # garantido, contra um limiar de 19 dB), enquanto o piso local dá 10 dB
    # e o pico é corretamente rejeitado.
    half_width = max(_NOISE_WINDOW_MIN_BINS, len(magnitudes) // _NOISE_WINDOW_DIVISOR)
    window_lo = max(start_idx, peak_idx - half_width)
    window_hi = min(len(magnitudes), peak_idx + half_width + 1)
    exclude_lo = max(start_idx, peak_idx - 2)
    exclude_hi = min(len(magnitudes) - 1, peak_idx + 2)
    noise_idx = [i for i in range(window_lo, window_hi) if i < exclude_lo or i > exclude_hi]
    if len(noise_idx) < _NOISE_WINDOW_MIN_BINS:
        # Espectro curto demais para uma janela local: cai para a faixa toda,
        # que é o melhor disponível (e, sendo curta, também é "local").
        noise_idx = [i for i in range(start_idx, len(magnitudes)) if i < exclude_lo or i > exclude_hi]
    noise_floor = float(np.median(magnitudes[noise_idx])) if noise_idx else 0.0

    if noise_floor <= 1e-9:
        snr_db = math.inf
    else:
        snr_db = 20.0 * math.log10(max(peak_amp, 1e-9) / noise_floor)

    if snr_db < min_snr_db:
        return None
    return DominantPeak(freq_hz=peak_freq, amplitude_deg=peak_amp, snr_db=snr_db)


def _whitened_tilt_rate_spectrum(
    readings: list["AngleReading"], freqs: np.ndarray, angle_mags: np.ndarray, rate_hz: float
) -> tuple[np.ndarray, np.ndarray]:
    """Espectro de detecção do tilt com giro, com piso de ruído PLANO.

    No ângulo fundido o ruído é a soma de duas partes: o do acelerômetro
    (branco no ângulo) que passa pelo passa-baixa da fusão, e o do giro
    (branco na taxa) que passa pelo passa-alta. Na escala de taxa (ângulo ×
    2πf) isso deixa uma corcova em volta da frequência de cruzamento, que a
    detecção apontava como pico em ruído puro (5 em 30 capturas, todas entre
    0,18 e 0,30 Hz). Aqui o espectro da taxa é dividido pela forma esperada
    desse ruído, medida na própria captura (mediana de cada sensor numa faixa
    onde ele domina), e reescalado ao nível do giro.

    Devolve (espectro de detecção, forma do ruído): a amplitude de um pico
    achado no espectro de detecção, multiplicada pela forma naquela
    frequência, volta à escala da taxa.
    """
    rate_mags = angle_mags * 2.0 * np.pi * freqs
    accel = np.array([r.tilt_accel_deg for r in readings], dtype=float)
    _, accel_mags = _spectrum(accel, rate_hz)
    nyquist = rate_hz / 2.0
    band = (freqs >= min(5.0, 0.1 * nyquist)) & (freqs <= 0.4 * nyquist)
    if band.sum() < 8:
        return rate_mags, np.ones_like(freqs)
    gyro_level = float(np.median(rate_mags[band]))          # °/s, plano
    accel_level = float(np.median(accel_mags[band]))        # °, plano
    if gyro_level <= 0 or accel_level <= 0:
        return rate_mags, np.ones_like(freqs)
    h = 1.0 / (1.0 + (freqs / FUSION_CROSSOVER_HZ) ** 4)
    expected = np.sqrt((h * accel_level * 2.0 * np.pi * freqs) ** 2 + ((1.0 - h) * gyro_level) ** 2)
    shape = np.where(expected > 0, expected / gyro_level, 1.0)
    shape = np.maximum(shape, 1e-6)
    return rate_mags / shape, shape


def _refine_peak(freqs: np.ndarray, mags: np.ndarray, f0: float, half_hz: float, snr_db: float) -> DominantPeak:
    """Vértice do pico de `mags` mais perto de `f0` (máximo local dentro de
    ±half_hz, depois a mesma interpolação parabólica em dB de
    `find_dominant_peak`)."""
    lo = int(np.searchsorted(freqs, f0 - half_hz))
    hi = int(np.searchsorted(freqs, f0 + half_hz, side="right"))
    lo, hi = max(lo, 1), min(hi, len(mags) - 1)
    if hi <= lo:
        idx = int(np.argmin(np.abs(freqs - f0)))
    else:
        idx = lo + int(np.argmax(mags[lo:hi]))
    freq, amp = float(freqs[idx]), float(mags[idx])
    if 0 < idx < len(mags) - 1:
        a, b, c = (20.0 * math.log10(max(float(mags[i]), 1e-12)) for i in (idx - 1, idx, idx + 1))
        denom = a - 2 * b + c
        if denom != 0:
            p = max(-1.0, min(1.0, 0.5 * (a - c) / denom))
            freq = float(freqs[idx] + p * (freqs[1] - freqs[0]))
            amp = float(10.0 ** ((b - 0.25 * (a - c) * p) / 20.0))
    return DominantPeak(freq_hz=freq, amplitude_deg=amp, snr_db=snr_db)


def has_tilt_gyro(readings: list["AngleReading"]) -> bool:
    """True se a captura tem o giro do tilt (firmware >= 1.7.0) em todas as
    amostras — aí `angle_deg` é a fusão giro + acelerômetro."""
    return bool(readings) and all(getattr(r, "tilt_rate_dps", None) is not None for r in readings)


def find_peaks(
    freqs: np.ndarray, magnitudes: np.ndarray, resolution_hz: float, max_peaks: int = 2 * MAX_PEAKS
) -> list[DominantPeak]:
    """Picos confiáveis do espectro, na ordem em que foram achados (do maior
    para o menor neste espectro): acha o dominante, apaga o lóbulo dele
    (± _PEAK_EXCLUSION_RESOLUTIONS resoluções reais) e procura de novo, cada
    um com o mesmo teste de SNR de `find_dominant_peak`, com o limiar do
    espectro inteiro (fixado na primeira busca, para os picos seguintes não
    ficarem mais fáceis).

    Dois filtros contra pico falso, que só aparecem com o piso de ruído baixo
    do giro: o candidato tem de ser máximo LOCAL no espectro original (a
    encosta do lóbulo de um pico forte, logo depois da faixa apagada, sobe em
    direção a ela e não é pico), e ter pelo menos 1% (-40 dB) do maior.
    """
    original = np.asarray(magnitudes, dtype=float)
    work = original.copy()
    start_idx = int(np.searchsorted(freqs, MIN_PEAK_FREQ_HZ))
    if start_idx >= len(work) - 1:
        return []
    min_snr_db = _min_snr_db_for_bins(max(len(work) - start_idx, 2))
    filler = float(np.median(work[start_idx:]))
    half = _PEAK_EXCLUSION_RESOLUTIONS * resolution_hz
    peaks: list[DominantPeak] = []
    for _ in range(4 * max_peaks):
        if len(peaks) >= max_peaks:
            break
        peak = find_dominant_peak(freqs, work, min_snr_db=min_snr_db)
        if peak is None:
            break
        work[(freqs >= peak.freq_hz - half) & (freqs <= peak.freq_hz + half)] = filler
        idx = int(np.argmin(np.abs(freqs - peak.freq_hz)))
        lo, hi = max(0, idx - 2), min(len(original), idx + 3)
        local_max = original[idx] >= original[lo:hi].max() * 0.999
        strong = not peaks or peak.amplitude_deg >= 0.01 * peaks[0].amplitude_deg
        if local_max and strong:
            peaks.append(peak)
    return peaks


@dataclass(frozen=True)
class AxisAnalysis:
    """Resultado completo da análise de vibração de um eixo."""

    axis: str
    stats: VibrationStats
    freqs: np.ndarray
    magnitudes: np.ndarray


def analyze_axis(
    readings: list["AngleReading"], rate_hz: float, axis: str = TILT_AXIS
) -> AxisAnalysis:
    """Roda o pipeline inteiro (estatísticas + espectro + picos + faixas) num
    eixo de uma captura.

    A diferença entre os eixos está em QUAL espectro alimenta a detecção dos
    picos. `find_dominant_peak` compara o pico com a mediana do espectro em
    volta, o que só é justo se o piso de ruído for plano:

    - **tilt só com acelerômetro** (firmware < 1.7.0): o ruído do
      acelerômetro já é branco no ângulo, então o espectro do ângulo serve
      direto;
    - **azimute**, e **tilt com giro** (fusão, firmware >= 1.7.0): o ruído
      do giroscópio é branco na TAXA. O espectro do ângulo (a integral) tem
      ruído caindo com 1/f — nele qualquer bin de baixa frequência vira um
      "pico". Por isso a detecção roda no espectro da taxa (ângulo × 2πf), e
      só a amplitude do pico encontrado volta para graus. Medido em teste:
      sem isso, ruído puro era apontado como frequência dominante em 100% das
      tentativas.

    O espectro devolvido para os gráficos é sempre em graus.
    """
    stats = compute_stats(readings, axis)
    gyro_tilt = axis != PAN_AXIS and has_tilt_gyro(readings)

    noise_shape = None
    if axis == PAN_AXIS:
        rates = _pan_rates(readings)
        freqs, rate_magnitudes = _spectrum(rates, rate_hz)
        magnitudes = _rate_spectrum_to_angle(freqs, rate_magnitudes)
        method = "giroscópio"
    else:
        freqs, magnitudes = _spectrum(_axis_values(readings, axis), rate_hz)
        if gyro_tilt:
            rates = np.array([r.tilt_rate_dps for r in readings], dtype=float)
            rate_magnitudes, noise_shape = _whitened_tilt_rate_spectrum(readings, freqs, magnitudes, rate_hz)
            method = "giroscópio + acelerômetro"
        else:
            rates = None
            rate_magnitudes = None
            method = "acelerômetro"

    resolution = rate_hz / len(readings) if readings else 0.0
    if rate_magnitudes is not None:
        # A detecção (e o teste de SNR) roda no espectro de taxa; a frequência
        # e a amplitude finais saem do espectro do ÂNGULO em volta do pico. Na
        # escala de taxa o peso 2πf (e a forma do ruído do tilt) inclina o
        # lóbulo e puxa o vértice: um tom de 0,5 Hz saía em 0,54 Hz.
        found = [
            _refine_peak(freqs, magnitudes, p.freq_hz, 1.5 * resolution, p.snr_db)
            for p in find_peaks(freqs, rate_magnitudes, resolution)
            if p.freq_hz > 0
        ]
    else:
        found = find_peaks(freqs, magnitudes, resolution)
    # "Dominante" = a maior AMPLITUDE ANGULAR. Na detecção pela taxa a ordem
    # é a da velocidade (que pesa mais as frequências altas), então reordena.
    peaks = tuple(sorted(found, key=lambda p: p.amplitude_deg, reverse=True)[:MAX_PEAKS])

    values = _axis_values(readings, axis)
    lateral = None
    if gyro_tilt:
        accel = np.array([r.tilt_accel_deg for r in readings], dtype=float)
        diff_mg = 1000.0 * np.sin(np.radians(accel - values))
        diff_mg = diff_mg - diff_mg.mean()
        lateral = float(np.sqrt(np.mean(diff_mg ** 2)))

    stats = dataclasses.replace(
        stats,
        rate_rms_dps=float(np.std(rates)) if rates is not None else None,
        peaks=peaks,
        bands=band_rms(values, rate_hz),
        lateral_accel_rms_mg=lateral,
        method=method,
    )
    if peaks:
        stats = dataclasses.replace(
            stats,
            dominant_freq_hz=peaks[0].freq_hz,
            dominant_amplitude_deg=peaks[0].amplitude_deg,
            dominant_snr_db=peaks[0].snr_db,
        )
    return AxisAnalysis(axis=axis, stats=stats, freqs=freqs, magnitudes=magnitudes)
