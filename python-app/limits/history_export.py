"""Exportação das leituras de uma aquisição para CSV.

Formato pensado para abrir direto no Excel em português: separador ";" e
vírgula decimal, com BOM UTF-8 (sem ele o Excel troca os acentos). O
cabeçalho traz os dados da aquisição em linhas iniciadas por "#", que
ferramentas de análise (pandas `comment="#"`) ignoram.
"""
from __future__ import annotations

import app_version

import csv
import datetime as _dt
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from data_source.base import AngleReading
    from limits.history_store import SessionInfo
    from limits.limit_tracker import LimitEvent


def _num(value: float | None, digits: int = 2) -> str:
    return "" if value is None else f"{value:.{digits}f}".replace(".", ",")


def export_session_csv(
    path: str,
    session: "SessionInfo",
    readings: list["AngleReading"],
    events: list["LimitEvent"] | None = None,
) -> int:
    """Grava o CSV e devolve o número de leituras exportadas."""
    events = events or []
    fmt = lambda ts: _dt.datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M:%S")  # noqa: E731
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        f.write(f"# Inclinometro - aquisicao {session.id}\n")
        f.write(f"# modo: {session.mode}\n")
        f.write(f"# inicio: {fmt(session.started_at)}\n")
        f.write(f"# fim: {fmt(session.ended_at) if session.ended_at else 'em andamento'}\n")
        f.write(f"# app: {session.app_version or '-'}; firmware: {session.firmware_version or '-'}\n")
        for e in events:
            f.write(f"# limite: {e.axis};{e.kind};{_num(e.value_deg)};{fmt(e.reading.timestamp)};{e.source}\n")
        w = csv.writer(f, delimiter=";")
        # App só de inclinação (app_version.TILT_ONLY): sem a coluna do azimute.
        tilt_only = app_version.TILT_ONLY
        w.writerow(["data_hora", "t_s", "inclinacao_graus"] + ([] if tilt_only else ["azimute_graus"]))
        t0 = session.started_at
        for r in readings:
            stamp = _dt.datetime.fromtimestamp(r.timestamp)
            row = [
                stamp.strftime("%d/%m/%Y %H:%M:%S") + f",{stamp.microsecond // 1000:03d}",
                _num(r.timestamp - t0, 3),
                _num(r.angle_deg),
            ]
            if not tilt_only:
                row.append(_num(r.pan_deg))
            w.writerow(row)
    return len(readings)


def export_vibration_csv(path: str, readings: list["AngleReading"], rate_hz: float, info: str = "") -> int:
    """Grava as amostras de uma captura do Modo Vibração e devolve quantas.

    Uma linha por amostra, com as GRANDEZAS CRUAS que o firmware enviou: o
    ângulo de tilt pelo acelerômetro, a velocidade angular do giro no tilt
    (firmware >= 1.7.0) e no pan (°/s), além do tilt usado na análise (a
    fusão giro + acelerômetro, quando há giro) e da integral pura da taxa do
    pan (sem remover tendência). A taxa crua é a que interessa para
    diagnóstico (trancos, vibração do motor): o ângulo integrado esconde se
    um degrau é oscilação ou giro de verdade.
    """
    t0 = readings[0].timestamp if readings else 0.0
    # Integral PURA da taxa (trapézio), sem tirar a tendência: o pan_deg das
    # amostras vem com a reta removida (bom para o relatório de vibração),
    # mas isso transforma um degrau em duas rampas e esconde justamente o
    # que o diagnóstico procura.
    integ: list[float | None] = []
    acc, prev = 0.0, None
    for r in readings:
        if r.pan_rate_dps is None:
            integ.append(None)
            continue
        if prev is not None:
            acc += 0.5 * (prev + r.pan_rate_dps) / rate_hz
        prev = r.pan_rate_dps
        integ.append(acc)
    gyro_tilt = bool(readings) and all(getattr(r, "tilt_rate_dps", None) is not None for r in readings)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        f.write("# Inclinometro - captura do Modo Vibracao\n")
        f.write(f"# taxa: {_num(rate_hz, 3)} Hz; amostras: {len(readings)}\n")
        if gyro_tilt:
            f.write("# tilt_graus = fusao giroscopio + acelerometro (usada na analise); "
                    "tilt_acel_graus = so acelerometro\n")
        if info:
            f.write(f"# {info}\n")
        w = csv.writer(f, delimiter=";")
        header = ["amostra", "t_s", "tilt_graus"]
        if gyro_tilt:
            header += ["tilt_acel_graus", "tilt_giro_graus_s"]
        tilt_only = app_version.TILT_ONLY  # app só de inclinação: sem as colunas do pan
        if not tilt_only:
            header += ["pan_taxa_graus_s", "pan_integrado_graus"]
        w.writerow(header)
        for i, r in enumerate(readings):
            row = [i, _num(r.timestamp - t0, 5), _num(r.angle_deg, 4 if gyro_tilt else 2)]
            if gyro_tilt:
                row += [_num(r.tilt_accel_deg, 2), _num(r.tilt_rate_dps, 2)]
            if not tilt_only:
                row += [_num(r.pan_rate_dps, 2), _num(integ[i], 4)]
            w.writerow(row)
    return len(readings)
