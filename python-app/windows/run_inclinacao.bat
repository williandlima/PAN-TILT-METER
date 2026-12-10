@echo off
REM Abre o app SO DE INCLINACAO (sem azimute/pan) a partir do codigo-fonte,
REM usando o ambiente virtual criado por windows\install.bat.

cd /d "%~dp0.."

if not exist ".venv\Scripts\activate.bat" (
    echo [ERRO] Ambiente virtual nao encontrado.
    echo Execute primeiro "windows\install.bat".
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat
python main.py --inclinacao

if errorlevel 1 (
    echo.
    echo O programa foi encerrado com um erro ^(mensagem acima^).
    pause
)
