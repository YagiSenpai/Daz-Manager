@echo off
setlocal
set PYTHONUTF8=1
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    set "PY=python"
    set "PYW=pythonw"
) else (
    set "PY=py -3"
    set "PYW=pyw -3"
)

%PY% -c "import PySide6" >nul 2>nul
if errorlevel 1 (
    echo Instalando PySide6 Essentials para Daz Manager...
    %PY% -m pip install --user -r "%~dp0requirements-gui.txt"
    if errorlevel 1 (
        echo.
        echo No se pudo instalar PySide6. Revisa Python y tu conexion.
        pause
        exit /b 1
    )
)

start "" %PYW% "%~dp0daz_manager_qt.py"
endlocal
