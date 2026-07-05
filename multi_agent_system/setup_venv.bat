@echo off
REM ===========================================================================
REM setup_venv.bat - create a virtual environment and install requirements.
REM Creates the venv at the repository root (one level above this folder).
REM ===========================================================================
setlocal
cd /d "%~dp0.."

echo Creating virtual environment in .\venv ...
python -m venv venv
if errorlevel 1 (
    echo [ERROR] Failed to create venv. Is Python 3.10+ on your PATH?
    exit /b 1
)

echo Activating venv and installing requirements ...
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r multi_agent_system\requirements.txt

echo.
echo Done. The venv is active in this window.
echo   - Run the demo:   run_example.bat  (from multi_agent_system\)
echo   - Deactivate:     deactivate
endlocal
