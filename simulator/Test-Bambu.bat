@echo off
rem Runs the Bambu Lab printer simulator. Double-click it, or run it with options, e.g.:
rem   Test-Bambu.bat --serve
rem   Test-Bambu.bat --cleanup
setlocal
title Bambu Lab printer simulator

rem Find Python: the copy bundled with Spoolman first, then any installed Python.
set "PY="
if exist "%~dp0..\python\python.exe" set PY="%~dp0..\python\python.exe"
if not defined PY if exist "%ProgramFiles%\Spoolman\python\python.exe" set PY="%ProgramFiles%\Spoolman\python\python.exe"
if not defined PY (where py >nul 2>nul && set "PY=py -3")
if not defined PY (where python >nul 2>nul && set "PY=python")
if not defined PY (
    echo Python was not found. Install Spoolman for Windows on this PC, or install Python from
    echo https://www.python.org/downloads/ and run this again.
    pause
    exit /b 1
)

if not "%~1"=="" (
    %PY% "%~dp0bambu_simulator.py" %*
    goto done
)

echo.
echo  BAMBU LAB PRINTER SIMULATOR
echo  ===========================
echo  Pretends to be four Bambu Lab printers (P1S, A1, P2S and H2D) with AMS units.
echo  They print for about 2 minutes, then it checks that Spoolman recorded every gram
echo  on the right spool. Test data is clearly labelled and can be removed.
echo.
echo   1  Quick test (recommended) - nothing to set up
echo   2  Test the bridge inside the Spoolman service - you add the simulated
echo      printers to the Bambu Lab printer settings first (instructions follow)
echo.
set "MODE=1"
set /p "MODE= Choose 1 or 2 [1]: "
echo.
if "%MODE%"=="2" (
    %PY% "%~dp0bambu_simulator.py" --serve
) else (
    %PY% "%~dp0bambu_simulator.py"
)
echo.
set "CLEAN=n"
set /p "CLEAN= Remove the simulator's test spools from Spoolman now? [y/N]: "
if /i "%CLEAN%"=="y" %PY% "%~dp0bambu_simulator.py" --cleanup --yes

:done
echo.
pause
