@echo off
REM Gera um executavel Windows autonomo do Inclinometro (nao precisa de
REM Python instalado no computador de destino). Rode windows\install.bat
REM primeiro. Precisa ser executado em uma maquina Windows.

cd /d "%~dp0.."

REM Modelo: "build_exe.bat inclinacao" gera o app SO DE INCLINACAO
REM (InclinometroInclinacao.exe); sem argumento, o de 2 eixos.
set INCLINOMETRO_MODELO=2eixos
set APP_EXE=Inclinometro2Eixos
if /I "%~1"=="inclinacao" (
    set INCLINOMETRO_MODELO=inclinacao
    set APP_EXE=InclinometroInclinacao
)

if not exist ".venv\Scripts\activate.bat" (
    echo [ERRO] Ambiente virtual nao encontrado.
    echo Execute primeiro "windows\install.bat".
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat

echo Instalando PyInstaller...
pip install -r windows\requirements-build.txt -c windows\constraints.txt
if errorlevel 1 (
    pause
    exit /b 1
)

echo.
echo Gerando executavel autonomo (isso pode levar alguns minutos)...
pyinstaller --noconfirm windows\Inclinometro.spec
if errorlevel 1 (
    if /I not "%~2"=="nopause" pause
    exit /b 1
)

echo.
echo ============================================
echo  Executavel gerado em: dist\%APP_EXE%\%APP_EXE%.exe
echo.
echo  A pasta "dist\%APP_EXE%" inteira pode ser copiada
echo  para qualquer computador Windows (10/11, 64 bits),
echo  mesmo sem Python instalado.
echo ============================================
if /I not "%~2"=="nopause" pause
