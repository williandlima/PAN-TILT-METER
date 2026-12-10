"""Identidade desta versão do app desktop.

Existe para permitir manter **duas versões instaladas ao mesmo tempo** na
mesma máquina, para comparação:

- **versão 1** (branch `v1-inclinacao`, firmware 1.1.1): mede só a inclinação;
- **versão 2** (esta, na `main`): mede inclinação e azimute — e, desde a
  2.5.0, gera também o app **só de inclinação** a partir do mesmo código
  (ver APP_MODEL abaixo).

Como as duas se separam: cada uma tem seu próprio nome, sua própria pasta de
instalação, seu próprio `AppId` no Inno Setup (é ele que faz o Windows tratar
uma instalação como *upgrade* da outra, em vez de app separado) e sua própria
pasta de dados. Trocar de versão é uma questão de fazer checkout da branch
correspondente e reconstruir.

Manter em sincronia com `windows/Inclinometro.iss`, que precisa dos mesmos
valores mas não consegue importar Python.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_VERSION = "2.5.0"

# ---------------------------------------------------------------- modelo
# O mesmo código gera DOIS apps (2.5.0+):
#
# - "2eixos" (padrão): inclinação (tilt) e azimute (pan) — o app de sempre;
# - "inclinacao": SÓ a inclinação, como no início do projeto. Mesmo firmware
#   (1.7.1+), mesma placa: o app simplesmente ignora o pan — não mostra, não
#   grava, não põe em relatório nem em CSV.
#
# Cada modelo tem nome, pasta de dados, executável e instalador próprios
# (AppId diferente no Inno Setup), então os dois podem ficar instalados ao
# mesmo tempo sem misturar histórico.
#
# Como o modelo é escolhido, em ordem:
# 1. `app_model_build.py` (gerado pelo build do executável — ver
#    windows/Inclinometro.spec e build_exe.bat com INCLINOMETRO_MODELO);
# 2. variável de ambiente INCLINOMETRO_MODELO (ex.: run_inclinacao.bat, e o
#    `--inclinacao` de main.py, que só a define);
# 3. "2eixos".
MODEL_2AXES = "2eixos"
MODEL_TILT = "inclinacao"


def _detect_model() -> str:
    try:
        from app_model_build import APP_MODEL as built  # type: ignore[import-not-found]
    except ImportError:
        built = None
    model = (built or os.environ.get("INCLINOMETRO_MODELO") or MODEL_2AXES).strip().lower()
    return MODEL_TILT if model in (MODEL_TILT, "inclinação", "tilt") else MODEL_2AXES


APP_MODEL = _detect_model()

# True no app só de inclinação. Os módulos leem `app_version.TILT_ONLY` na
# hora de usar (e não `from app_version import TILT_ONLY`), para os testes
# poderem trocar o modelo sem recarregar tudo.
TILT_ONLY = APP_MODEL == MODEL_TILT

# Nome exibido na janela principal (título e cabeçalho da tela).
#
# Diferente de APP_VARIANT abaixo (que continua "2Eixos" no app de 2 eixos —
# usado só para identificar arquivos/pastas internos e não deve mudar, sob
# risco de o app parar de achar o histórico já salvo) e do nome do instalador
# Windows (`windows/Inclinometro.iss`, MyAppName, usado nos atalhos/Menu
# Iniciar/Painel de Controle), este é só o texto amigável mostrado dentro do
# próprio app.
APP_NAME = "Inclinômetro Avibras Aeroco" + (" — Inclinação" if TILT_ONLY else "")

# Sufixo usado em nomes de pasta/arquivo. Sem acento nem espaço de propósito.
APP_VARIANT = "Inclinacao" if TILT_ONLY else "2Eixos"


def user_data_dir() -> Path:
    """Pasta onde esta versão guarda dados que ela mesma escreve (o banco de
    histórico).

    Rodando a partir do código-fonte, fica ao lado do projeto — prático para
    desenvolvimento. Já instalado (executável do PyInstaller), o app mora em
    Program Files, onde um usuário **sem privilégio de administrador não pode
    escrever**: gravar o banco ali falharia. Então vai para a pasta de dados
    do próprio usuário, com o nome da variante no caminho — o que também
    mantém separados os históricos das duas versões instaladas lado a lado.
    """
    if getattr(sys, "frozen", False):
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        root = Path(base) if base else Path.home() / ".local" / "share"
        directory = root / f"Inclinometro{APP_VARIANT}"
        directory.mkdir(parents=True, exist_ok=True)
        return directory
    return Path(__file__).resolve().parent
