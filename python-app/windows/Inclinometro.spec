# -*- mode: python ; coding: utf-8 -*-
# Spec do PyInstaller para gerar um executavel Windows autonomo do
# Inclinometro Avibras Aeroco. Gerar com: windows\build_exe.bat
# (precisa ser executado em uma maquina Windows — o PyInstaller nao
# faz cross-compilacao de Linux/macOS para .exe).

import os
import re

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

block_cipher = None

project_root = os.path.abspath(os.path.join(os.path.dirname(SPEC), ".."))

# Modelo do app (ver APP_MODEL em app_version.py): o mesmo codigo gera o app
# de 2 eixos (padrao) e o app SO DE INCLINACAO. Escolhido pela variavel de
# ambiente INCLINOMETRO_MODELO na hora do build (build_exe.bat inclinacao) e
# gravado num modulo que vai junto no executavel — assim o .exe instalado
# nao depende de variavel nenhuma na maquina do usuario.
_model = os.environ.get("INCLINOMETRO_MODELO", "2eixos").strip().lower()
_tilt_only = _model == "inclinacao"
_model_dir = os.path.join(project_root, "build", "app_model_" + ("inclinacao" if _tilt_only else "2eixos"))
os.makedirs(_model_dir, exist_ok=True)
with open(os.path.join(_model_dir, "app_model_build.py"), "w", encoding="utf-8") as fh:
    fh.write('APP_MODEL = "%s"\n' % ("inclinacao" if _tilt_only else "2eixos"))
APP_EXE = "InclinometroInclinacao" if _tilt_only else "Inclinometro2Eixos"
APP_PRODUCT = "Inclinometro Inclinacao (Avibras Aeroco)" if _tilt_only else "Inclinometro 2 Eixos (Avibras Aeroco)"
APP_DESCRIPTION = "Inclinometro - so inclinacao (tilt)" if _tilt_only else "Inclinometro 2 Eixos (pan-tilt meter)"

a = Analysis(
    [os.path.join(project_root, "main.py")],
    pathex=[project_root, _model_dir],
    binaries=[],
    datas=[
        (os.path.join(project_root, "assets"), "assets"),
    ],
    hiddenimports=[
        "bleak.backends.winrt",
        "pymodbus.client",
        "app_model_build",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    cipher=block_cipher,
    noarchive=False,
)
# Recurso de versao do .exe (Propriedades → Detalhes). Um .exe sem
# fabricante/produto/versao e' um dos sinais que o SmartScreen e os antivirus
# usam para marcar programas PyInstaller como suspeitos.
with open(os.path.join(project_root, "app_version.py"), encoding="utf-8") as fh:
    _ver = re.search(r'APP_VERSION = "([0-9.]+)"', fh.read()).group(1)
_v = tuple(int(x) for x in (_ver.split(".") + ["0", "0", "0"])[:4])
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=_v, prodvers=_v, mask=0x3F, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
    kids=[
        StringFileInfo([StringTable("041604B0", [
            StringStruct("CompanyName", "Avibras Aeroco"),
            StringStruct("FileDescription", APP_DESCRIPTION),
            StringStruct("FileVersion", _ver),
            StringStruct("InternalName", APP_EXE),
            StringStruct("LegalCopyright", "Avibras Aeroco"),
            StringStruct("OriginalFilename", APP_EXE + ".exe"),
            StringStruct("ProductName", APP_PRODUCT),
            StringStruct("ProductVersion", _ver),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0416, 1200])]),
    ],
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_EXE,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # Sem UPX: .exe comprimido com UPX e' o gatilho mais comum de falso
    # positivo de antivirus/SmartScreen em programas PyInstaller.
    upx=False,
    console=False,
    version=version_info,
    icon=os.path.join(project_root, "assets", "logo.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_EXE,
)
