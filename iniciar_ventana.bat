@echo off
set PYTHONUTF8=1
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -c "import tkinterdnd2" >nul 2>nul || py -3 -m pip install --user --quiet tkinterdnd2
    py -3 -c "import PIL" >nul 2>nul || py -3 -m pip install --user --quiet pillow
    start "" pyw -3 "%~dp0daz_manager_gui.py"
) else (
    python -c "import tkinterdnd2" >nul 2>nul || python -m pip install --user --quiet tkinterdnd2
    python -c "import PIL" >nul 2>nul || python -m pip install --user --quiet pillow
    start "" pythonw "%~dp0daz_manager_gui.py"
)
