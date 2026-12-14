@echo off
REM ==========================================================================
REM  Akkorderkennung - Build-Skript fuer das Windows-Programm
REM  Waehlt eine passende Python-Version, legt .venv an, installiert alle
REM  Pakete und baut mit PyInstaller den Ordner dist\Akkorderkennung\
REM  (darin Akkorderkennung.exe). Der erste Build dauert wegen PyTorch einige Minuten.
REM ==========================================================================
setlocal EnableExtensions
cd /d "%~dp0"
chcp 65001 >nul

echo.
echo  === Akkorderkennung - Build ===
echo.

REM --- Python finden: bevorzugt 3.13, dann 3.12, 3.14 und 3.15 ---
set "PY="
where py >nul 2>nul
if errorlevel 1 goto nolauncher
for %%V in (3.13 3.12 3.14 3.15) do (
    if not defined PY (
        py -%%V -c "import sys" >nul 2>nul && set "PY=py -%%V"
    )
)
:nolauncher
if not defined PY set "PY=python"

%PY% --version >nul 2>nul
if errorlevel 1 goto nopython

set "PYVER="
for /f %%v in ('%PY% -c "import sys;print(sys.version_info[0]*100+sys.version_info[1])"') do set "PYVER=%%v"
if not defined PYVER goto nopython
if %PYVER% LSS 312 goto badversion
if %PYVER% GTR 315 goto badversion
echo  Verwende: %PY%
%PY% --version

REM --- Virtuelle Umgebung (neu, wenn sie zu einer anderen Python-Version gehoert) ---
if exist ".venv\Scripts\python.exe" (
    set "VENVVER="
    for /f %%v in ('.venv\Scripts\python.exe -c "import sys;print(sys.version_info[0]*100+sys.version_info[1])"') do set "VENVVER=%%v"
)
if exist ".venv\Scripts\python.exe" (
    if not "%VENVVER%"=="%PYVER%" (
        echo  Vorhandene .venv gehoert zu einer anderen Python-Version - wird neu erstellt.
        rmdir /s /q ".venv"
    )
)
if not exist ".venv\Scripts\python.exe" (
    echo.
    echo  [1/3] Erstelle virtuelle Umgebung .venv ...
    %PY% -m venv .venv
    if errorlevel 1 goto error
) else (
    echo  [1/3] Virtuelle Umgebung .venv vorhanden.
)
call ".venv\Scripts\activate.bat"
if errorlevel 1 goto error

echo.
echo  [2/3] Installiere Pakete aus requirements-app.txt (beim ersten Mal einige Minuten) ...
python -m pip install --upgrade pip
python -m pip uninstall -y pygame >nul 2>nul
python -m pip install --only-binary=:all: -r requirements-app.txt
if errorlevel 1 goto piperror
python -m pip install --only-binary=:all: --no-deps "lv-chordia>=1.1"
if errorlevel 1 goto piperror

REM --- Laufendes Programm beenden, sonst ist der alte Ordner gesperrt ---
tasklist /FI "IMAGENAME eq Akkorderkennung.exe" 2>nul | find /I "Akkorderkennung.exe" >nul
if errorlevel 1 goto notrunning
echo.
echo  Akkorderkennung ist noch geoeffnet und sperrt den alten Build.
choice /C JN /M "  Soll das Skript das Programm jetzt beenden? J = beenden, N = Build abbrechen"
if errorlevel 2 goto aborted
taskkill /F /T /IM Akkorderkennung.exe >nul 2>nul
timeout /t 3 /nobreak >nul
:notrunning

echo.
echo  [3/3] Baue mit PyInstaller ...
pyinstaller --noconfirm --clean Akkorderkennung.spec
if errorlevel 1 goto error

echo.
echo  ==========================================================
echo   Fertig!  Das Programm liegt hier:
echo   %cd%\dist\Akkorderkennung\Akkorderkennung.exe
echo   Den ganzen Ordner dist\Akkorderkennung kannst du an einen
echo   beliebigen Ort kopieren; eine Verknuepfung auf die .exe
echo   auf den Desktop legen genuegt zum Starten.
echo  ==========================================================
echo.
pause
exit /b 0

:nopython
echo.
echo  FEHLER: Python wurde nicht gefunden.
echo  Bitte Python 3.13 von https://www.python.org/downloads/ installieren
echo  und bei der Installation "Add python.exe to PATH" anhaken.
echo.
pause
exit /b 1

:badversion
echo.
echo  FEHLER: Gefunden wurde Python %PYVER:~0,1%.%PYVER:~1% - unterstuetzt sind 3.12 bis 3.15.
echo.
pause
exit /b 1

:piperror
echo.
echo  FEHLER beim Installieren der Pakete. Internetverbindung pruefen und erneut starten.
echo.
pause
exit /b 1

:aborted
echo.
echo  Build abgebrochen.
pause
exit /b 1

:error
echo.
echo  FEHLER beim Build - siehe Meldungen oben.
echo.
pause
exit /b 1
