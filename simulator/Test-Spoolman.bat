@echo off
rem Runs the Spoolman printer simulator. Double-click it, or run it with options, e.g.:
rem   Test-Spoolman.bat --url http://192.168.1.50:7912 --printers 5 --minutes 10
rem   Test-Spoolman.bat --cleanup
setlocal
title Spoolman printer simulator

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
    %PY% "%~dp0printer_simulator.py" %*
    goto done
)

echo.
echo  SPOOLMAN PRINTER SIMULATOR
echo  ==========================
echo  Pretends to be 3 printers printing for 3 minutes, then checks that Spoolman
echo  recorded everything correctly. Test data is clearly labelled and can be removed.
echo.
echo  Press Enter to test Spoolman on this PC, or type another address,
echo  for example http://192.168.1.50:7912 to test over the network.
echo.
set "URL=http://localhost:7912"
set /p "URL= Spoolman address [http://localhost:7912]: "
echo.
%PY% "%~dp0printer_simulator.py" --url "%URL%"
echo.
set "CLEAN=n"
set /p "CLEAN= Remove the simulator's test spools from Spoolman now? [y/N]: "
if /i "%CLEAN%"=="y" %PY% "%~dp0printer_simulator.py" --url "%URL%" --cleanup --yes

:done
echo.
pause
