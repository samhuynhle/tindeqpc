@echo off
SET VENV_PYTHON=%~dp0..\.venv\Scripts\python.exe

if not exist "%VENV_PYTHON%" (
    SET VENV_PYTHON=python
)

"%VENV_PYTHON%" "%~dp0src\scan_ble.py" %*
