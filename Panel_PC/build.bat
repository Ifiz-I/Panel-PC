@echo off
cd /d "%~dp0"
echo === Building / Creando PanelPC.exe ===
taskkill /f /im PanelPC.exe >nul 2>&1
timeout /t 2 /nobreak >nul
set PY=py
%PY% --version >nul 2>&1 || set PY=python
%PY% --version >nul 2>&1 || (echo Python not found / No se encuentra Python. Install it from python.org and tick "Add Python to PATH". & pause & exit /b 1)
%PY% -m pip install --upgrade pip psutil pyinstaller pycaw pillow
%PY% -m PyInstaller --noconfirm --clean --onefile --noconsole --name PanelPC --add-data "panel.html;." --add-data "lang.json;." --hidden-import pycaw --hidden-import comtypes --hidden-import PIL.ImageGrab panel_app.py
if errorlevel 1 (echo Build failed / Ha fallado la creacion del exe. & pause & exit /b 1)
echo.
echo Done / Listo: dist\PanelPC.exe
pause
