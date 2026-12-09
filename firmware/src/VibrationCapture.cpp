#include "VibrationCapture.h"

#include <Arduino.h>
#include <math.h>

void VibrationCapture::requestStart(uint16_t durationS, uint16_t rateHz) {
    _pendingDurationS = durationS;
    _pendingRateHz = rateHz;
    _startPending = true;
}

uint32_t VibrationCapture::nominalMilliHz() const {
    return (static_cast<uint32_t>(Mpu6050::FIFO_SAMPLE_RATE_HZ) * 1000UL + _decimation / 2) / _decimation;
}

bool VibrationCapture::start(uint16_t durationS, uint16_t rateHz) {
    if (_status == Status::Capturing) {
        return false;  // já em andamento
    }
    if (durationS == 0 || rateHz == 0) {
        _error = Error::InvalidParams;
        _status = Status::Error;
        return false;
    }
    if (rateHz > VIBRATION_MAX_RATE_HZ) {
        rateHz = VIBRATION_MAX_RATE_HZ;
    }
    // A FIFO amostra a 1 kHz; a taxa pedida vira 1 a cada N amostras, com N
    // inteiro o mais próximo possível (300 Hz -> N = 3 -> 333,3 Hz). A taxa
    // efetiva é a que vai para o app (rateMilliHz), nunca a pedida.
    uint32_t n = (Mpu6050::FIFO_SAMPLE_RATE_HZ + rateHz / 2) / rateHz;
    _decimation = static_cast<uint16_t>(n < 1 ? 1 : n);

    uint32_t requested =
        (static_cast<uint32_t>(durationS) * Mpu6050::FIFO_SAMPLE_RATE_HZ + _decimation / 2) / _decimation;
    _totalSamples = static_cast<uint16_t>(requested > VIBRATION_MAX_SAMPLES ? VIBRATION_MAX_SAMPLES : requested);
    if (_totalSamples == 0) {
        _error = Error::InvalidParams;
        _status = Status::Error;
        return false;
    }

    // Abre a banda do filtro interno do sensor conforme a taxa efetiva: em
    // taxa alta, manter os 21Hz da leitura contínua apagaria justamente o
    // que a taxa alta foi feita para medir (ver Mpu6050::setDlpfForSampleRate).
    const uint16_t effectiveHz = static_cast<uint16_t>(Mpu6050::FIFO_SAMPLE_RATE_HZ / _decimation);
    _mpu.setDlpfForSampleRate(effectiveHz);

    _sampleCount = 0;
    _progressPercent = 0;
    _repeated = 0;
    _phase = 0;
    _chipSamples = 0;
    _haveFirstDrain = false;
    _lastTilt = _lastPan = _lastTiltRate = 0;
    _hasPrevPanRate = false;
    _error = Error::None;
    _rateMilliHz = nominalMilliHz();
    _startUs = micros();
    _lastDataUs = _startUs;
    // O pan passa a andar com as amostras da FIFO JÁ AQUI, antes do primeiro
    // esvaziamento: ligado no loop (como na 1.7.1 inicial), as amostras do
    // primeiro esvaziamento eram jogadas fora e o pan ainda lia os
    // registradores com o filtro aberto nessa iteração (revisão).
    _pan.setCaptureHold(true);
    if (!_mpu.startFifo()) {
        fail(Error::BusError);
        return false;
    }
    _status = Status::Capturing;
    return true;
}

void VibrationCapture::fail(Error error) {
    _mpu.stopFifo();
    _mpu.restoreDefaultDlpf();
    _pan.setCaptureHold(false);
    _error = error;
    _status = Status::Error;
}

void VibrationCapture::finish() {
    _mpu.stopFifo();
    // Devolve a banda estreita para a leitura contínua, que precisa de
    // estabilidade e não de banda.
    _mpu.restoreDefaultDlpf();
    _pan.setCaptureHold(false);
    // Taxa real: amostras do chip entre o primeiro e o último esvaziamento
    // da FIFO, sobre o tempo do cristal do ESP32 entre eles. Cada esvaziamento
    // pega tudo o que o chip produziu até ali, então os dois extremos têm o
    // mesmo atraso (menos de uma amostra) e ele se cancela.
    const uint32_t spanUs = _lastDrainUs - _firstDrainUs;
    const uint32_t chip = _lastDrainChip - _firstDrainChip;
    if (_haveFirstDrain && spanUs >= 500000UL && chip > 0) {
        const double chipHz = static_cast<double>(chip) * 1e6 / static_cast<double>(spanUs);
        _rateMilliHz = static_cast<uint32_t>(lround(chipHz * 1000.0 / _decimation));
    } else {
        _rateMilliHz = nominalMilliHz();
    }
    _progressPercent = 100;
    _status = Status::Ready;
}

void VibrationCapture::store(const Mpu6050::RawMotion &m) {
    const uint16_t i = _sampleCount;
    if (m.plausible) {
        float angleDeg, tiltRateDps;
        bool rateOk;
        _sensor.vibrationSample(m.ax, m.ay, m.az, m.gx, m.gy, m.gz, angleDeg, tiltRateDps, rateOk);
        _lastTilt = toInt16(angleDeg * ANGLE_SCALE);
        const float panRate = _pan.vibrationRateDps(m.ax, m.ay, m.az, m.gx, m.gy, m.gz);
        _lastPan = toInt16(panRate * PAN_RATE_SCALE);
        // O pan da leitura contínua anda com ESTAS amostras durante a captura
        // (ver PanSensor::setCaptureHold): trapézio, no período nominal.
        const float dtS = static_cast<float>(_decimation) / Mpu6050::FIFO_SAMPLE_RATE_HZ;
        if (_hasPrevPanRate) {
            _pan.addCaptureDeltaDeg(0.5f * (_prevPanRate + panRate) * dtS);
        }
        _prevPanRate = panRate;
        _hasPrevPanRate = true;
        // Sem eixo de tilt definido (vertical no eixo X) repete o anterior.
        if (rateOk) {
            _lastTiltRate = toInt16(tiltRateDps * PAN_RATE_SCALE);
        }
    } else {
        _repeated = static_cast<uint16_t>(_repeated + 1);  // quadro de lixo: repete a amostra anterior
    }
    _buffer[i] = _lastTilt;
    _panBuffer[i] = _lastPan;
    _tiltRateBuffer[i] = _lastTiltRate;
    _sampleCount = static_cast<uint16_t>(i + 1);
}

void VibrationCapture::update() {
    if (_startPending) {
        _startPending = false;
        start(_pendingDurationS, _pendingRateHz);
    }
    if (_status != Status::Capturing) {
        return;
    }

    // Esvazia a FIFO inteira (no máximo ~85 amostras, 85 ms a 1 kHz), em
    // pedaços. Basta o loop passar aqui a cada poucos ms.
    // Instante da contagem: tomado ANTES de esvaziar, que é quando a FIFO
    // tinha as amostras contadas. Tomado depois (como na 1.7.0), o primeiro
    // esvaziamento — o maior, com o que acumulou desde startFifo — levava
    // mais tempo que os outros e o atraso não se cancelava (revisão).
    const uint32_t drainUs = micros();
    constexpr int kBatch = 16;
    Mpu6050::RawMotion batch[kBatch];
    bool gotAny = false;
    while (_status == Status::Capturing) {
        const int n = _mpu.readFifo(batch, kBatch);
        if (n == Mpu6050::FIFO_OVERFLOW) {
            fail(Error::FifoOverflow);
            return;
        }
        if (n == Mpu6050::FIFO_BUS_ERROR) {
            fail(Error::BusError);
            return;
        }
        if (n <= 0) {
            break;
        }
        gotAny = true;
        for (int k = 0; k < n && _sampleCount < _totalSamples; k++) {
            if (_phase == 0) {
                store(batch[k]);
            }
            _phase = static_cast<uint16_t>(_phase + 1 >= _decimation ? 0 : _phase + 1);
        }
        _chipSamples += static_cast<uint32_t>(n);
        if (_sampleCount >= _totalSamples || n < kBatch) {
            break;
        }
    }

    const uint32_t now = micros();
    if (gotAny) {
        if (!_haveFirstDrain) {
            _haveFirstDrain = true;
            _firstDrainUs = drainUs;
            _firstDrainChip = _chipSamples;
        }
        _lastDrainUs = drainUs;
        _lastDrainChip = _chipSamples;
        _lastDataUs = now;
    } else if (now - _lastDataUs > VIBRATION_STALL_TIMEOUT_US) {
        fail(Error::SensorStalled);
        return;
    }

    _progressPercent = static_cast<uint8_t>((static_cast<uint32_t>(_sampleCount) * 100) / _totalSamples);
    if (_sampleCount >= _totalSamples) {
        finish();
    }
}

int16_t VibrationCapture::toInt16(float scaledValue) {
    long raw = lroundf(scaledValue);
    if (raw > 32767) raw = 32767;
    if (raw < -32768) raw = -32768;
    return static_cast<int16_t>(raw);
}

int16_t VibrationCapture::sampleAt(uint16_t index) const {
    return index < _sampleCount ? _buffer[index] : 0;
}

int16_t VibrationCapture::panSampleAt(uint16_t index) const {
    return index < _sampleCount ? _panBuffer[index] : 0;
}

int16_t VibrationCapture::tiltRateSampleAt(uint16_t index) const {
    return index < _sampleCount ? _tiltRateBuffer[index] : 0;
}
