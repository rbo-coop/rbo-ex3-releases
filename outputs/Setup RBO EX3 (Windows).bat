@echo off
setlocal
cd /d "%~dp0\.."

echo === RBO EX3 — Windows Setup ===
where py >nul 2>&1
if %errorlevel%==0 (
  set "SYS_PY=py -3"
) else (
  set "SYS_PY=python"
)

if not exist "work\lanenv\Scripts\python.exe" (
  echo Creating Python environment...
  %SYS_PY% -m venv work\lanenv || goto err
)

echo Installing Python packages...
work\lanenv\Scripts\python.exe -m pip install --upgrade pip || goto err
work\lanenv\Scripts\python.exe -m pip install pefile unicorn -r online\requirements-lan.txt || goto err

if not exist "work\ex3window.dll" (
  echo Building Windows native DLLs...
  call "outputs\Native Source\build-win.bat" || goto err
)

if not exist "Game" mkdir "Game"
if not exist "Game\RBO_Ex3.exe" if not exist "Game\RBO_Ex3J.exe" (
  echo Launching game-files importer (URL, .zip/.7z archive, or folder)...
  work\lanenv\Scripts\python.exe "outputs\Native Source\game_setup.py" --dest "%CD%\Game"
)
echo.
echo === Setup Complete ===
echo Double-click "RBO EX3.exe" or "outputs\Launch RBO EX3 (Windows).bat" to play!
pause
exit /b 0

:err
echo.
echo Setup failed. Make sure Python 3.11+ (64-bit) is installed.
pause
exit /b 1
