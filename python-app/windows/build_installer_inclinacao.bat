@echo off
REM Gera o instalador do app SO DE INCLINACAO (sem azimute/pan), o mesmo
REM programa do de 2 eixos com o modelo "inclinacao" (ver APP_MODEL em
REM python-app\app_version.py). Mesmo firmware (1.7.1+), mesma placa.
REM Saida: windows\installer_output\Inclinometro-Inclinacao-Setup-<versao>.exe
call "%~dp0build_installer.bat" inclinacao
