@echo off
setlocal
cd /d "%~dp0"

set "PY_EXE=%~dp0.venv\Scripts\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=python"

"%PY_EXE%" -c "import fastapi,serial,uvicorn,pydantic" >nul 2>&1
if errorlevel 1 (
    echo Installing fastapi, uvicorn, pydantic and pyserial...
    "%PY_EXE%" -m pip install fastapi uvicorn "pydantic>=2" pyserial
    if errorlevel 1 (
        echo Failed to install dependencies.
        exit /b 1
    )
)

"%PY_EXE%" -m uvicorn server_standalone:app --host 127.0.0.1 --port 8000 --workers 1
