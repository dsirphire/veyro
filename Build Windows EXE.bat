@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto fail
python -m PyInstaller --noconfirm --clean --windowed --onedir --name "Pre Dispatch" --add-data "ui;ui" app.py
if errorlevel 1 goto fail
echo Copy complete dist\Pre Dispatch folder.
pause
exit /b 0
:fail
pause
exit /b 1
