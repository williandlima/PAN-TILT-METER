// Simulador host do firmware REAL (main.cpp + BleServer + VibrationCapture +
// sensores), com MPU6050 e lib BLE falsos. Protocolo linha-a-linha em stdin:
//   LIST | READ <uuid> | WRITE <uuid> <hex> | RUN <ms> | QUIT
#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <iostream>
#include <random>
#include <sstream>
#include <string>
#include "Arduino.h"
#include "Config.h"
#include "Mpu6050.h"
#include "BLEMock.h"

uint64_t g_now_us = 0;
HardwareSerial Serial;
std::vector<BLEService *> g_services;
std::function<void(BLECharacteristic *)> g_onNotify;
void setup();
void loop();

// ---- MPU6050 falso: tilt 3,0 Hz (+-0,5 grau), pan 4,5 Hz (+-2 graus/s), bias de fabrica.
// Mais uma ACELERAÇÃO LATERAL de 12 Hz (translação, sem girar nada), que o
// acelerômetro confunde com ±LIN_DEG de inclinação e o giro não vê: o app
// tem de separar uma da outra (1.7.0, fuse_tilt em vibration_stats.py).
static const double TILT_HZ = 3.0, TILT_AMP_DEG = 0.5, PAN_HZ = 4.5;
static double PAN_AMP_DPS = 2.0;  // PAN_STILL=1: eixo de pan parado (teste do pan durante a captura)
static const double LIN_HZ = 12.0, LIN_DEG = 0.6;
static const double BGX = 1.5, BGY = 3.0, BGZ = -2.0;
static std::mt19937 rng(7);
static std::normal_distribution<double> nz(0.0, 0.02);
static double tNow() { return g_now_us / 1e6; }
// Sensibilidade do acelerômetro abaixo do nominal, assimétrica entre
// inclinação positiva e negativa (ver TILT_SCALE_CORRECTION_NEG/_POS em
// Config.h): a oscilação real é TILT_AMP_DEG, mas o sensor "vê" uma
// amplitude menor — a correção do firmware restaura a amplitude verdadeira.
static double tiltRadAt(double t) {
    double trueDeg = TILT_AMP_DEG * sin(2 * M_PI * TILT_HZ * t);
    // Ângulo bruto do sensor: sentido conforme a montagem (TILT_DIRECTION_SIGN).
    double rawDeg = TILT_DIRECTION_SIGN * trueDeg;
    double scale = rawDeg >= 0 ? TILT_SCALE_CORRECTION_POS : TILT_SCALE_CORRECTION_NEG;
    return (rawDeg / scale) * M_PI / 180;
}
// Vibração do motor de passo do PTU (137 Hz, ±40°/s no eixo de pan) que o
// filtro de 21 Hz do sensor apaga, mas que passa quando a captura abre o
// filtro (setDlpfForSampleRate >= 200/s): é o que fazia o pan errar durante
// e depois da captura na 1.7.0 (revisão / teste no PTU).
static bool g_dlpfOpen = false;
static const double MOTOR_HZ = 137.0, MOTOR_DPS = 40.0;
static void mockMotionAt(double t, float m[6]) {
    const double th = tiltRadAt(t);
    const double lin = tan(LIN_DEG * M_PI / 180) * sin(2 * M_PI * LIN_HZ * t);
    m[0] = 0; m[1] = sin(th) + lin + nz(rng) * 0.01; m[2] = cos(th);
    // PAN_SENSOR_SCALE: sensibilidade do giroscópio ~3% abaixo do nominal
    // (ver PAN_SCALE_CORRECTION em Config.h, calibrado em bancada na 1.6.9).
    const double userRate = sin(2 * M_PI * PAN_HZ * t);  // sinal do giro do usuário
    const double PAN_SENSOR_SCALE = 1.0 / (PAN_SCALE_CORRECTION * (1.0 + (userRate >= 0 ? PAN_SCALE_ASYM : -PAN_SCALE_ASYM)));
    const double w = PAN_DIRECTION_SIGN * PAN_AMP_DPS * PAN_SENSOR_SCALE * sin(2 * M_PI * PAN_HZ * t);
    // Giro do tilt: a rotação VERDADEIRA em torno do eixo X (o giro não tem
    // o erro de escala do acelerômetro), no sentido do ângulo bruto.
    const double tiltRate = TILT_DIRECTION_SIGN * TILT_AMP_DEG * 2 * M_PI * TILT_HZ * cos(2 * M_PI * TILT_HZ * t);
    const double motor = g_dlpfOpen ? MOTOR_DPS * sin(2 * M_PI * MOTOR_HZ * t) : 0.0;
    m[3] = tiltRate + BGX + nz(rng); m[4] = (w + motor) * sin(th) + BGY + nz(rng); m[5] = (w + motor) * cos(th) + BGZ + nz(rng);
}
bool Mpu6050::begin() { return true; }
void Mpu6050::maintain() {}
bool Mpu6050::readAccelG(float &ax, float &ay, float &az) {
    float m[6]; mockMotionAt(tNow(), m); ax = m[0]; ay = m[1]; az = m[2]; return true;
}
bool Mpu6050::readMotion(float &ax, float &ay, float &az, float &gx, float &gy, float &gz) {
    float m[6]; mockMotionAt(tNow(), m);
    ax = m[0]; ay = m[1]; az = m[2]; gx = m[3]; gy = m[4]; gz = m[5];
    return true;
}
#include "FifoMock.h"
bool Mpu6050::setDlpfForSampleRate(uint16_t rate) { g_dlpfOpen = rate >= 200; return true; }
bool Mpu6050::restoreDefaultDlpf() { g_dlpfOpen = false; return true; }
bool Mpu6050::writeRegister(uint8_t, uint8_t) { return true; }

static std::string hex(const std::string &b) { static const char *h = "0123456789abcdef"; std::string o; for (unsigned char c : b) { o += h[c >> 4]; o += h[c & 15]; } return o; }
static std::string unhex(const std::string &s) { std::string o; for (size_t i = 0; i + 1 < s.size(); i += 2) o += (char)std::stoi(s.substr(i, 2), nullptr, 16); return o; }
static BLECharacteristic *find(const std::string &u) {
    for (auto *s : g_services) for (auto *c : s->chars) if (c->uuid == u && c->registered) return c;
    return nullptr;
}

int main() {
    if (getenv("BLE_MTU")) g_peerMtu = (uint16_t)atoi(getenv("BLE_MTU"));
    if (getenv("BLE_CCCD_OFF")) g_cccdNotify = false;  // app que não assina (Android)
    if (getenv("PAN_STILL")) PAN_AMP_DPS = 0.0;
    g_onNotify = [](BLECharacteristic *c) { printf("N %s %s\n", c->uuid.c_str(), hex(c->value).c_str()); };
    setup();
    std::string line;
    while (std::getline(std::cin, line)) {
        std::istringstream in(line); std::string cmd, uuid, data; in >> cmd >> uuid >> data;
        if (cmd == "LIST") {
            printf("CHARS");
            for (auto *s : g_services) for (auto *c : s->chars) if (c->registered) printf(" %s", c->uuid.c_str());
            printf("\n");
        } else if (cmd == "READ") {
            auto *c = find(uuid); if (c) printf("VAL %s\n", hex(c->value).c_str()); else printf("ERR notfound\n");
        } else if (cmd == "WRITE") {
            auto *c = find(uuid);
            if (!c) printf("ERR notfound\n");
            else { c->value = unhex(data); if (c->cb) c->cb->onWrite(c); printf("OK\n"); }
        } else if (cmd == "RUN") {
            uint64_t end = g_now_us + (uint64_t)std::stoul(uuid) * 1000;
            while (g_now_us < end) { loop(); g_now_us += 100; }  // loop() a cada 100 us
            printf("END\n");
        } else if (cmd == "QUIT") break;
        fflush(stdout);
    }
}
