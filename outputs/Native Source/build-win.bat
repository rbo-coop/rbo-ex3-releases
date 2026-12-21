@echo off
setlocal
cd /d "%~dp0\..\.."
if not exist "work\lan60" mkdir "work\lan60"

where clang >nul 2>&1
if %errorlevel%==0 (
  echo Building with clang...
  clang -O3 -ffast-math -shared "outputs\Native Source\EX3Raster.c" -o "work\raster.dll" || exit /b 1
  clang -O2 -shared "outputs\Native Source\EX3WindowWin.c" -luser32 -lgdi32 -lwinmm -o "work\ex3window.dll" || exit /b 1
  clang -O2 -municode -mwindows "outputs\Native Source\RBOEX3LauncherWin.c" -luser32 -lshell32 -o "RBO EX3.exe" || exit /b 1
  copy /Y "work\ex3window.dll" "work\lan60\ex3window.dll" >nul
  exit /b 0
)

where gcc >nul 2>&1
if %errorlevel%==0 (
  echo Building with gcc...
  gcc -O3 -ffast-math -shared "outputs\Native Source\EX3Raster.c" -o "work\raster.dll" || exit /b 1
  gcc -O2 -shared "outputs\Native Source\EX3WindowWin.c" -luser32 -lgdi32 -lwinmm -o "work\ex3window.dll" || exit /b 1
  gcc -O2 -municode -mwindows "outputs\Native Source\RBOEX3LauncherWin.c" -luser32 -lshell32 -o "RBO EX3.exe" || exit /b 1
  copy /Y "work\ex3window.dll" "work\lan60\ex3window.dll" >nul
  exit /b 0
)

where cl >nul 2>&1
if %errorlevel%==0 (
  echo Building with MSVC cl...
  cl /nologo /O2 /LD "outputs\Native Source\EX3Raster.c" /Fe:"work\raster.dll" || exit /b 1
  cl /nologo /O2 /LD "outputs\Native Source\EX3WindowWin.c" user32.lib gdi32.lib winmm.lib /Fe:"work\ex3window.dll" || exit /b 1
  cl /nologo /O2 "outputs\Native Source\RBOEX3LauncherWin.c" user32.lib shell32.lib /link /SUBSYSTEM:WINDOWS /OUT:"RBO EX3.exe" || exit /b 1
  copy /Y "work\ex3window.dll" "work\lan60\ex3window.dll" >nul
  exit /b 0
)

echo No C compiler found (install LLVM/clang, MinGW-w64 gcc, or Visual Studio Build Tools).
exit /b 1
