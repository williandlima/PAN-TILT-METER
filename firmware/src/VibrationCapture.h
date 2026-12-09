#pragma once

#include <stdint.h>

#include "AngleSensor.h"
#include "Config.h"
#include "Mpu6050.h"
#include "PanSensor.h"

// Motor de captura de vibração compartilhado pelos dois transportes
// (Modbus RTU e BLE) — amostra os DOIS eixos em alta taxa por um período
// configurável, sem bloquear o loop principal (chamar update() a cada
// iteração do loop()). Contrato: python-app/data_source/modbus_source.py
// e python-app/data_source/ble_source.py.
//
// Desde a 1.7.0 quem marca o tempo é a FIFO do MPU6050 (ver
// Mpu6050::startFifo): o chip amostra a 1 kHz pelo próprio relógio e o loop
// só esvazia o buffer. Até a 1.6.34 cada amostra era lida na hora pelo loop,
// em duas transações I2C separadas (~1 ms entre elas), o que limitava a
// captura a 500 amostras/s e deixava o espaçamento à mercê do BLE/Modbus.
// Agora: até 1000 amostras/s, espaçamento exato, e os três canais de um
// mesmo índice saem do MESMO instante (o mesmo quadro da FIFO).
//
// Três canais, de grandezas DIFERENTES de propósito:
// - tilt: o ângulo relativo à calibração pelo ACELERÔMETRO, graus *
//   ANGLE_SCALE (o mesmo de sempre);
// - pan: a VELOCIDADE ANGULAR em torno da vertical, graus/s * PAN_RATE_SCALE;
// - giro do tilt (1.7.0): a VELOCIDADE ANGULAR em torno do eixo do tilt,
//   graus/s * PAN_RATE_SCALE, no mesmo sentido do ângulo de tilt.
//
// Por que velocidade no pan: o ângulo de pan é obtido por integração com
// ZUPT, e o ZUPT cancela de propósito o que foi integrado enquanto o eixo
// está parado — exatamente a condição de um ensaio de vibração.
//
// Por que o giro do tilt: o acelerômetro não distingue inclinação de
// aceleração lateral. Num mastro que balança, a ponta TRANSLADA além de
// girar, e a aceleração dessa translação aparece no acelerômetro como se
// fosse inclinação — a 2 Hz, num mastro de 10 m, várias vezes maior que a
// rotação verdadeira. O giroscópio só mede rotação. Os apps juntam os dois:
// o acelerômetro dá a parte lenta (e a referência absoluta ao zero
// calibrado), o giro dá a parte rápida (ver python-app/limits/
// vibration_stats.py, fuse_tilt).
class VibrationCapture {
public:
    enum class Status : uint8_t { Idle = 0, Capturing = 1, Ready = 2, Error = 3 };
    // Motivo do Status::Error (registrador REG_VIBRATION_ERROR / byte 2 do
    // status BLE).
    enum class Error : uint8_t {
        None = 0,
        InvalidParams = 1,  // duração ou taxa zero
        FifoOverflow = 2,   // o loop demorou a esvaziar a FIFO: amostras perdidas
        SensorStalled = 3,  // FIFO sem dados (sensor reiniciou ou não responde)
        BusError = 4,       // leitura I2C truncada no meio da FIFO
    };
    // Bits de REG_VIBRATION_CHANNELS / do status BLE.
    static constexpr uint8_t CHANNEL_TILT = 0x01;
    static constexpr uint8_t CHANNEL_PAN = 0x02;
    static constexpr uint8_t CHANNEL_TILT_RATE = 0x04;

    VibrationCapture(AngleSensor &sensor, PanSensor &pan, Mpu6050 &mpu)
        : _sensor(sensor), _pan(pan), _mpu(mpu) {}

    // Inicia uma nova captura. A taxa vira 1000 / N amostras/s (N inteiro,
    // o mais próximo do pedido) e o total é clampado a VIBRATION_MAX_SAMPLES.
    // Retorna false se já houver captura em andamento ou os parâmetros forem
    // inválidos (nesse caso, status vira Error).
    //
    // ATENÇÃO: deve ser chamado a partir do loop principal, nunca de dentro
    // de um callback do BLE — ver requestStart().
    bool start(uint16_t durationS, uint16_t rateHz);

    // Agenda uma captura para ser iniciada na próxima chamada de update().
    // É o que os callbacks do BLE devem usar: eles rodam na task do stack
    // BLE, e start() mexe nos mesmos campos que update() usa no loop
    // principal (contador de amostras, buffers, status) — chamá-lo dali
    // abriria uma corrida entre as duas tasks.
    void requestStart(uint16_t durationS, uint16_t rateHz);

    // Chamar a cada iteração do loop() — esvazia a FIFO do sensor.
    void update();

    Status status() const { return _status; }
    Error error() const { return _error; }
    uint8_t progressPercent() const { return _progressPercent; }
    uint16_t sampleCount() const { return _sampleCount; }
    uint8_t channels() const { return CHANNEL_TILT | CHANNEL_PAN | CHANNEL_TILT_RATE; }

    // Taxa REAL da captura em mHz (válida quando Ready): o relógio da FIFO
    // é o oscilador interno do MPU6050, que erra ~1% — medido aqui contra o
    // cristal do ESP32 (micros()), com erro de ~0,01% numa captura de 10 s.
    // Antes de pronta (ou numa captura curta demais para medir) devolve a
    // taxa nominal.
    uint32_t rateMilliHz() const { return _rateMilliHz; }
    // Amostras cujo quadro na FIFO veio implausível (lixo do barramento) e
    // foram substituídas pela anterior.
    uint16_t repeatedSamples() const { return _repeated; }

    // Amostra de cada canal no índice pedido (int16 com sinal, escalas no
    // cabeçalho). Retornam 0 se o índice ainda não foi capturado.
    int16_t sampleAt(uint16_t index) const;
    int16_t panSampleAt(uint16_t index) const;
    int16_t tiltRateSampleAt(uint16_t index) const;

private:
    AngleSensor &_sensor;
    PanSensor &_pan;
    Mpu6050 &_mpu;
    // volatile: lido pela task do BLE (status/notificação) enquanto o loop
    // principal o escreve.
    volatile Status _status = Status::Idle;
    volatile Error _error = Error::None;
    volatile uint8_t _progressPercent = 0;

    // Pedido de início vindo de outra task, consumido por update().
    volatile bool _startPending = false;
    volatile uint16_t _pendingDurationS = 0;
    volatile uint16_t _pendingRateHz = 0;

    uint16_t _totalSamples = 0;
    volatile uint16_t _sampleCount = 0;
    volatile uint32_t _rateMilliHz = 0;
    volatile uint16_t _repeated = 0;

    // Decimação: guarda 1 de cada _decimation amostras do chip.
    uint16_t _decimation = 1;
    uint16_t _phase = 0;
    // Medição da taxa real: amostras do chip acumuladas e o instante de cada
    // esvaziamento da FIFO (primeiro e último com dados).
    uint32_t _chipSamples = 0;
    bool _haveFirstDrain = false;
    uint32_t _firstDrainUs = 0, _firstDrainChip = 0;
    uint32_t _lastDrainUs = 0, _lastDrainChip = 0;
    uint32_t _startUs = 0;
    uint32_t _lastDataUs = 0;

    void fail(Error error);
    void finish();
    void store(const Mpu6050::RawMotion &m);
    uint32_t nominalMilliHz() const;

    // Arredonda e satura para int16, o formato das amostras no protocolo.
    static int16_t toInt16(float scaledValue);
    // Três buffers de VIBRATION_MAX_SAMPLES int16 = 60 KB de RAM estática.
    // É o maior consumo de memória do firmware — se um dia precisar de
    // capturas mais longas, é aqui que o limite aperta.
    int16_t _buffer[VIBRATION_MAX_SAMPLES];
    int16_t _panBuffer[VIBRATION_MAX_SAMPLES];
    int16_t _tiltRateBuffer[VIBRATION_MAX_SAMPLES];
    // Último valor guardado de cada canal: repetido no lugar de um quadro de
    // lixo da FIFO, para a série não ganhar um salto falso.
    int16_t _lastTilt = 0, _lastPan = 0, _lastTiltRate = 0;
    // Trapézio da taxa de pan entregue ao PanSensor durante a captura.
    float _prevPanRate = 0.0f;
    bool _hasPrevPanRate = false;
};
