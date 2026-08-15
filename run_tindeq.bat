@echo off
REM Launcher script for TindeqPC in Real BLE Hardware Mode
SET VENV_PYTHON=%~dp0..\.venv\Scripts\python.exe

if not exist "%VENV_PYTHON%" (
    SET VENV_PYTHON=python
)

"%VENV_PYTHON%" "%~dp0main.py" %*
