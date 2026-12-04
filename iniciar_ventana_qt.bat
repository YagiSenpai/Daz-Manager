@echo off
setlocal
set PYTHONUTF8=1
cd /d "%~dp0"

python -c "import PySide6" >nul 2>nul
if errorlevel 1 (
    echo PySide6 no esta instalado.
    echo Instala la interfaz con:
    echo     python -m pip install -r requirements-gui.txt
    echo.
    pause
    exit /b 1
)

start "" pythonw "%~dp0daz_manager_qt.py"
endlocal
