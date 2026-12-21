@echo off
setlocal EnableExtensions
cd /d "%~dp0\.."

set "PY=work\lanenv\Scripts\python.exe"
if not exist "%PY%" (
  where py >nul 2>&1
  if %errorlevel%==0 (
    set "PY=py -3"
  ) else (
    set "PY=python"
  )
)

if not "%RBO_SKIP_UPDATE%"=="1" (
  %PY% "outputs\Native Source\updater.py" --relaunch "%~f0"
  if %errorlevel%==43 exit /b 0
)

if not exist "work\ex3window.dll" (
  echo Missing work\ex3window.dll. Run "outputs\Setup RBO EX3 (Windows).bat" first.
  pause
  exit /b 1
)

set "HAS_GAME="
if exist "Game\RBO_Ex3.exe" set "HAS_GAME=1"
if exist "Game\RBO_Ex3J.exe" set "HAS_GAME=1"
if exist "RBO_Ex3.exe" set "HAS_GAME=1"
if exist "RBO_Ex3J.exe" set "HAS_GAME=1"
if exist "outputs\RBO_Ex3.exe" set "HAS_GAME=1"
if exist "%RBO_GAME_DIR%\RBO_Ex3.exe" set "HAS_GAME=1"
if exist "%RBO_GAME_DIR%\RBO_Ex3J.exe" set "HAS_GAME=1"
if not defined HAS_GAME (
  %PY% "outputs\Native Source\game_setup.py" --dest "%CD%\Game"
  if not exist "Game\RBO_Ex3.exe" if not exist "Game\RBO_Ex3J.exe" (
    exit /b 1
  )
)

set "EX3_LIVE=play"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8:replace"
set "PYTHONOPTIMIZE="
set "LAN_RETURN_TITLE="
set "MODE=%RBO_LAUNCH_MODE%"
if "%MODE%"=="" set "MODE=10"

if not exist "work\lan60" mkdir "work\lan60"

set "NO_STANDBY="

:loop
if "%MODE%"=="11" (
  set "RBO_ONLINE_MODE=lan"
  %PY% -u -m online.host
) else if "%MODE%"=="12" (
  set "RBO_ONLINE_MODE=online"
  %PY% -u -m online.host --online
) else (
  set "RBO_ONLINE_MODE="
  if not "%NO_STANDBY%"=="1" (
    %PY% -u -m online.host --standby
  ) else (
    %PY% -u "outputs\Native Source\ex3host.py"
  )
)
set "RC=%errorlevel%"
if "%RC%"=="77" if "%MODE%"=="10" ( set "NO_STANDBY=1" & goto loop )
if "%RC%"=="73" ( set "LAN_RETURN_TITLE=1" & goto loop )
if "%RC%"=="74" ( set "MODE=11" & set "LAN_RETURN_TITLE=" & goto loop )
if "%RC%"=="75" ( set "MODE=12" & set "LAN_RETURN_TITLE=" & goto loop )
if "%RC%"=="76" ( set "MODE=10" & set "LAN_RETURN_TITLE=" & goto loop )
exit /b %RC%
