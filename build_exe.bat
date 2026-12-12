@echo off
rem Builds dist\BinDay\BinDay.exe (needs: pip install -r requirements.txt pyinstaller)
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean --onedir --windowed --name BinDay --distpath dist --workpath build --specpath build --paths . --collect-all panda3d --collect-all direct --collect-submodules game main.py
if errorlevel 1 exit /b 1
if exist music-preset xcopy /E /I /Y music-preset dist\BinDay\music-preset >nul
echo.
echo Done: dist\BinDay\BinDay.exe
