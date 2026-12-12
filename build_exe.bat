@echo off
rem Builds dist\BinDay.exe as ONE file, with everything in music-preset\ embedded inside it.
rem Needs: pip install -r requirements.txt pyinstaller
cd /d "%~dp0"
set DATA=
if exist music-preset set DATA=--add-data "%~dp0music-preset;music-preset"
python -m PyInstaller --noconfirm --clean --onefile --windowed --name BinDay --distpath dist --workpath build --specpath build --paths . --collect-all panda3d --collect-all direct --collect-submodules game %DATA% main.py
if errorlevel 1 exit /b 1
echo.
echo Done: dist\BinDay.exe
