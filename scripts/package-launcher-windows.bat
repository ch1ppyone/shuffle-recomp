@echo off
setlocal
set "ROOT=%~dp0.."
set "BUILD=%ROOT%\build-win"
if not defined JOBS set "JOBS=3"
python -m pip install -r "%ROOT%\launcher\requirements.txt" || exit /b 1
cmake -S "%ROOT%" -B "%BUILD%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DDREAM_RENDERER=ON -DDREAM_BUILD_TESTS=OFF -DDREAM_WERROR=ON || exit /b 1
cmake --build "%BUILD%" --target sonicshuffle_boot chdr --parallel %JOBS% || exit /b 1
if not defined CDIRIP (
  call "%ROOT%\scripts\build-cdirip.bat" || exit /b 1
  set "CDIRIP=%ROOT%\.deps\cdirip\cdirip.exe"
)
set "CHDR_DIR=%BUILD%\dreamcomp\engine\third_party\libchdr"
set "CHDR=%CHDR_DIR%\chdr.dll"
if not exist "%CHDR%" set "CHDR=%CHDR_DIR%\libchdr.dll"
python "%ROOT%\launcher\package.py" --game "%BUILD%\game\sonic-shuffle-recomp.exe" --libchdr "%CHDR%" --cdirip "%CDIRIP%" --output "%ROOT%\release-win" %*
exit /b %errorlevel%
