#pragma once
// FIFO do MPU6050 emulada para os simuladores que trocam o driver inteiro
// por um MPU falso (fw_sim, modbus_sim, nvs_sim). Incluir DEPOIS de definir
//   static void mockMotionAt(double tS, float m[6]);  // ax ay az (g), gx gy gz (°/s)
// O relógio do chip é g_fifoChipHz — de propósito diferente de 1 kHz (o
// oscilador interno do MPU6050 erra ~1%): o firmware tem de medir a taxa
// real, e o app tem de usá-la, senão o espectro sai deslocado.
#include <algorithm>
#include <cstdlib>
#include "Arduino.h"
#include "Mpu6050.h"

inline double g_fifoChipHz = 1000.0 * (getenv("FIFO_CLOCK_ERR") ? 1.0 + atof(getenv("FIFO_CLOCK_ERR")) : 1.007);
static bool g_fifoOn = false;
static uint64_t g_fifoStartUs = 0, g_fifoDelivered = 0;

bool Mpu6050::startFifo() { g_fifoOn = true; g_fifoStartUs = g_now_us; g_fifoDelivered = 0; return true; }
void Mpu6050::stopFifo() { g_fifoOn = false; }
int Mpu6050::readFifo(RawMotion *out, int maxSamples) {
    if (!g_fifoOn) return 0;
    const uint64_t produced = (uint64_t)((double)(g_now_us - g_fifoStartUs) * 1e-6 * g_fifoChipHz);
    const uint64_t pending = produced - g_fifoDelivered;
    if (pending * 12 > 1024 - 24) return FIFO_OVERFLOW;
    const int n = (int)std::min<uint64_t>(pending, (uint64_t)maxSamples);
    for (int k = 0; k < n; k++) {
        const double t = g_fifoStartUs * 1e-6 + (double)(g_fifoDelivered + k + 1) / g_fifoChipHz;
        float m[6];
        mockMotionAt(t, m);
        out[k] = {m[0], m[1], m[2], m[3], m[4], m[5], true};
    }
    g_fifoDelivered += n;
    return n;
}
