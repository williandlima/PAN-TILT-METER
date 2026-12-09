"""Teste de ponta a ponta do Modo Vibração via BLE: firmware REAL simulado
(fw_sim) <-> BleakClient falso <-> código REAL do app (captura, retransmissão,
decodificação e análise espectral)."""
import asyncio, random, subprocess, sys, time
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python-app"))
from data_source.ble_source import BleAngleSource
from limits.vibration_stats import analyze_axis, capture_rate_hz
from limits.limit_tracker import TILT_AXIS, PAN_AXIS
from tools.diagnostico_pan import parse_diagnostics

DATA_UUIDS = {"6e6e0006-3c17-4a2e-8f4b-1a2b3c4d5e6f", "6e6e0009-3c17-4a2e-8f4b-1a2b3c4d5e6f",
              "6e6e000e-3c17-4a2e-8f4b-1a2b3c4d5e6f"}


class FakeBleakClient:
    """Imita a BleakClient: characteristic inexistente dá o mesmo erro do bleak."""

    def __init__(self, exe, drop_rate=0.0, seed=1, mtu=23, extra_env=None):
        env = dict(os.environ, BLE_MTU=str(mtu))
        env.pop("BLE_CCCD_OFF", None)
        env.pop("PAN_STILL", None)
        env.update(extra_env or {})
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
        self.max_packet = 0
        self.callbacks, self.drop_rate, self.rng = {}, drop_rate, random.Random(seed)
        self.dropped = self.delivered = 0
        self.chars = set(self._cmd("LIST")[0].split()[1:])
        if env.get("BLE_CCCD_OFF"):
            # Como o Android 2.5.0: não assina o giro do tilt.
            self.chars.discard("6e6e000e-3c17-4a2e-8f4b-1a2b3c4d5e6f")

    def _cmd(self, line, until=None):
        self.p.stdin.write(line + "\n"); self.p.stdin.flush()
        out = []
        while True:
            l = self.p.stdout.readline().rstrip("\n")
            out.append(l)
            if until is None or l == until:
                return out

    def _check(self, uuid):
        if uuid not in self.chars:
            raise Exception(f"Characteristic {uuid} was not found!")

    async def start_notify(self, uuid, cb):
        self._check(uuid); self.callbacks[uuid] = cb

    async def stop_notify(self, uuid):
        self.callbacks.pop(uuid, None)

    async def write_gatt_char(self, uuid, data, response=True):
        self._check(uuid); self._cmd(f"WRITE {uuid} {bytes(data).hex()}")

    async def read_gatt_char(self, uuid):
        self._check(uuid); return bytearray.fromhex(self._cmd(f"READ {uuid}")[0].split()[1])

    def run(self, ms):
        for l in self._cmd(f"RUN {ms}", until="END")[:-1]:
            _, uuid, h = l.split(" ", 2) if l.count(" ") == 2 else (*l.split(" "), "")
            cb = self.callbacks.get(uuid)
            if cb is None:
                continue
            if uuid in DATA_UUIDS and self.rng.random() < self.drop_rate:
                self.dropped += 1; continue  # pacote perdido no rádio
            self.delivered += 1
            if uuid in DATA_UUIDS:
                self.max_packet = max(self.max_packet, len(h) // 2)
            cb(None, bytearray.fromhex(h))

    def close(self):
        self.p.stdin.write("QUIT\n"); self.p.stdin.flush(); self.p.wait()


async def capture(exe, duration_s, rate_hz, drop_rate=0.0, mtu=23, extra_env=None):
    client = FakeBleakClient(exe, drop_rate, mtu=mtu, extra_env=extra_env)
    client.run(2000)  # boot: ZUPT do pan estabelece o bias
    src = BleAngleSource("sim"); src._client = client
    result = {}
    stop = asyncio.Event()

    async def pump():
        while not stop.is_set():
            client.run(20)            # 20 ms de tempo simulado do firmware
            await asyncio.sleep(0)

    def on_done(readings, err):
        result["readings"], result["err"] = readings, err

    # Pan da leitura contínua antes e depois da captura: com o motor do PTU
    # vibrando a 137 Hz e o filtro do sensor aberto durante a captura, o pan
    # não pode andar (o movimento real de pan aqui é ±0,07° em torno de 0).
    pan_char = "6e6e0008-3c17-4a2e-8f4b-1a2b3c4d5e6f"

    async def read_pan():
        raw = await client.read_gatt_char(pan_char)
        return int.from_bytes(bytes(raw[:2]), "little", signed=True) / 100.0

    result["pan_before"] = await read_pan()
    t0 = time.monotonic()
    pump_task = asyncio.create_task(pump())
    await src._run_vibration_capture_async(duration_s, rate_hz, lambda *a: None, on_done)
    stop.set(); await pump_task
    client.run(5000)  # 5 s depois: janelas parado/movimento voltaram
    result["pan_after"] = await read_pan()
    pk = bytes(await client.read_gatt_char("6e6e000c-3c17-4a2e-8f4b-1a2b3c4d5e6f"))
    result["pan_min"], result["pan_max"] = (int.from_bytes(pk[i:i + 2], "little", signed=True) / 100.0 for i in (4, 6))
    client.close()
    return result, client, time.monotonic() - t0


# Relógio do sensor emulado em fw_sim (mock/FifoMock.h): 0,7% rápido.
CHIP_HZ = 1007.0


def report(title, result, client, wall, rate_req):
    print(f"\n=== {title} ===")
    if result.get("err"):
        print(f"  ERRO: {result['err']}")
        return False
    r = result["readings"]
    rate = capture_rate_hz(r)
    expected_rate = CHIP_HZ / max(1, round(1000 / rate_req))
    tilt = analyze_axis(r, rate, TILT_AXIS).stats
    pan = analyze_axis(r, rate, PAN_AXIS).stats
    accel_only = [x.tilt_accel_deg for x in r]
    print(f"  amostras: {len(r)}  taxa real: {rate:.3f} Hz (esperado {expected_rate:.3f}; pedida {rate_req})  "
          f"pacotes entregues/perdidos: {client.delivered}/{client.dropped}, maior pacote {client.max_packet} B  "
          f"({wall:.1f}s de parede)")
    peaks = ", ".join(f"{p.freq_hz:.2f} Hz {p.amplitude_deg:.3f}°" for p in tilt.peaks)
    print(f"  tilt ({tilt.method}): {peaks}  (esperado só 3,000 Hz, 0,5000°)")
    print(f"  aceleração lateral: {tilt.lateral_accel_rms_mg:.1f} mg RMS (translação de 12 Hz: ~7,4 mg)")
    print(f"  pan : {pan.dominant_freq_hz:.3f} Hz, amplitude {pan.dominant_amplitude_deg:.4f}°  (esperado 4,500 Hz, {2.0/(2*3.14159265*4.5):.4f}°)")
    n_expected = min(10000, round(DUR * 1000 / max(1, round(1000 / rate_req))))
    false_12hz = [p for p in tilt.peaks if abs(p.freq_hz - 12.0) < 0.3 and p.amplitude_deg > 0.05]
    ok = (len(r) == n_expected and abs(rate - expected_rate) < 0.002 * expected_rate
          and None not in accel_only
          and abs(tilt.dominant_freq_hz - 3.0) < 0.02 and abs(tilt.dominant_amplitude_deg - 0.5) < 0.02
          and not false_12hz and 5.0 < tilt.lateral_accel_rms_mg < 12.0
          and abs(pan.dominant_freq_hz - 4.5) < 0.02 and abs(pan.dominant_amplitude_deg - 0.0707) < 0.005)
    print("  RESULTADO:", "OK" if ok else "FALHOU")
    return ok


DUR = 10
ALL_UUIDS = {f"6e6e00{n}-3c17-4a2e-8f4b-1a2b3c4d5e6f" for n in ("02", "03", "04", "05", "06", "07", "08", "09", "0a", "0b", "0c", "0d", "0e")}


async def main():
    exe = sys.argv[1]
    client = FakeBleakClient(exe)
    missing = ALL_UUIDS - client.chars
    version = await client.read_gatt_char("6e6e0007-3c17-4a2e-8f4b-1a2b3c4d5e6f") if not missing else b"??"
    diag_ok = True
    if not missing:
        # Diagnóstico do pan, decodificado pelo MESMO parser da ferramenta de campo.
        client.run(5000)
        d = parse_diagnostics(await client.read_gatt_char("6e6e000d-3c17-4a2e-8f4b-1a2b3c4d5e6f"))
        diag_ok = (d["bias_pronto"] == 1 and abs(d["bias_gy"] - 3.0) < 0.2 and abs(d["bias_gz"] + 2.0) < 0.2
                   and 450 <= d["amostras"] <= 510 and d["falhas_i2c"] == 0)
        print(f"diagnóstico do pan: bias gy={d['bias_gy']:.3f} gz={d['bias_gz']:.3f} (esperado 3,0/-2,0), "
              f"amostras={d['amostras']}, pronto={d['bias_pronto']}  {'OK' if diag_ok else 'FALHOU'}")
    client.close()
    print(f"characteristics registrados: {len(client.chars)}/{len(ALL_UUIDS)}"
          + (f"  FALTANDO: {sorted(missing)}" if missing else "  OK"))
    ok = not missing and diag_ok
    if not missing:
        code = version[0] | (version[1] << 8)
        print(f"versão do firmware lida via BLE: {code // 10000}.{(code // 100) % 100}.{code % 100}")
    for rate, drop, mtu in ((1000, 0.0, 247), (1000, 0.05, 247), (1000, 0.30, 247), (1000, 0.05, 23), (300, 0.05, 185)):
        r, c, w = await capture(exe, DUR, rate, drop_rate=drop, mtu=mtu)
        ok &= report(f"{rate} amostras/s / {DUR} s, {drop:.0%} dos pacotes perdidos, MTU {mtu}", r, c, w, rate)
    # Pan da leitura contínua com o eixo PARADO e o motor do PTU vibrando a
    # 137 Hz (só aparece com o filtro do sensor aberto, isto é, durante a
    # captura). Na 1.7.0 o pan andava durante a captura e seguia errado depois
    # (teste no PTU); desde a 1.7.1 ele anda com as amostras da FIFO e o
    # resíduo de um eixo parado é descontado (PanSensor::setCaptureHold).
    print("\n=== pan da leitura contínua: eixo parado, motor do PTU vibrando durante a captura ===")
    for rate in (1000, 500, 250):
        r, c, w = await capture(exe, DUR, rate, mtu=247, extra_env={"PAN_STILL": "1"})
        drift = abs(r["pan_after"] - r["pan_before"])
        good = not r.get("err") and drift < 0.05 and max(abs(r["pan_min"]), abs(r["pan_max"])) < 0.06
        print(f"  {rate}/s: {r['pan_before']:+.2f}° antes, {r['pan_after']:+.2f}° 5 s depois, "
              f"mín/máx {r['pan_min']:+.2f}°/{r['pan_max']:+.2f}°  "
              f"{'OK' if good else 'FALHOU'}" + (f"  ERRO: {r['err']}" if r.get("err") else ""))
        ok &= good
    # App que não assina o giro do tilt (Android 2.5.0): o firmware não manda
    # esse canal, e a captura sai com tilt e pan.
    r, c, w = await capture(exe, DUR, 1000, mtu=23, extra_env={"BLE_CCCD_OFF": "1"})
    good = not r.get("err") and len(r["readings"]) == 10000
    print(f"\n=== app sem o canal do giro do tilt: {'OK' if good else 'FALHOU'} "
          f"({c.delivered} pacotes)" + (f" ERRO: {r['err']}" if r.get('err') else ""))
    ok &= good
    print("\nVIBRAÇÃO BLE: TUDO OK" if ok else "\nVIBRAÇÃO BLE: HOUVE FALHA")
    sys.exit(0 if ok else 1)

asyncio.run(main())
