@echo off
setlocal
cd /d "%~dp0"

if not exist "app.py" (
    echo App files are missing from this folder.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto setup_failed
)

if not exist ".venv\Scripts\streamlit.exe" goto install_dependencies
if not exist ".venv\Lib\site-packages\rapidocr" goto install_dependencies
if not exist ".venv\Lib\site-packages\pypdfium2" goto install_dependencies
if not exist ".venv\Lib\site-packages\xlrd" goto install_dependencies
if not exist ".venv\Scripts\msvcp140.dll" goto install_dependencies
goto start_app

:install_dependencies
.venv\Scripts\python.exe -m pip install -e ".[dev]"
if errorlevel 1 goto setup_failed

:start_app
.venv\Scripts\streamlit.exe run app.py --server.address=127.0.0.1
if errorlevel 1 goto app_failed
exit /b 0

:setup_failed
echo Dependency setup failed. Install Python 3.12 or newer and try again.
pause
exit /b 1

:app_failed
echo The app stopped with an error.
pause
exit /b 1
