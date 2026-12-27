@echo off
setlocal
set "SRC=%~dp0..\third_party\cdirip"
set "OUT=%~1"
if not defined OUT set "OUT=%~dp0..\.deps\cdirip"
if not exist "%OUT%" mkdir "%OUT%" || exit /b 1
pushd "%OUT%" || exit /b 1
set SOURCES="%SRC%\cdirip.c" "%SRC%\buffer.c" "%SRC%\cdi.c" "%SRC%\common.c" "%SRC%\audio.c"
where cl >nul 2>nul
if errorlevel 1 (
  where gcc >nul 2>nul
  if errorlevel 1 (
    echo Use a Visual Studio x64 developer prompt or install MinGW-w64.
    popd
    exit /b 1
  )
  gcc -O2 -std=gnu99 %SOURCES% -o cdirip.exe -lcomdlg32 -lshell32 -luser32
) else (
  cl /nologo /O2 /std:c11 /D_CRT_SECURE_NO_WARNINGS %SOURCES% /Fecdirip.exe /link comdlg32.lib shell32.lib user32.lib
)
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
