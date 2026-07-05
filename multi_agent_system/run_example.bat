@echo off
REM ===========================================================================
REM run_example.bat - run the 8-agent video-game build demo.
REM Activates the venv (if present) then launches the orchestrator.
REM ===========================================================================
setlocal
cd /d "%~dp0.."

if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
) else (
    echo [WARN] No venv found. Running with system Python.
    echo        Run multi_agent_system\setup_venv.bat first to create one.
)

python -m multi_agent_system.examples.run_game_dev
set EXITCODE=%ERRORLEVEL%

echo.
echo ===========================================================================
if "%EXITCODE%"=="0" (
    echo Game built. Play it with:  python workspace\game_project\main.py
) else (
    echo The demo exited with code %EXITCODE%.
)
echo ===========================================================================

if exist "venv\Scripts\deactivate.bat" call venv\Scripts\deactivate.bat
endlocal
pause
