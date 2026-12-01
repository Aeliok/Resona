@echo off
rem Resona: avvia l'app dal sorgente, senza installarla (anteprima per sviluppo).
rem   Avvia-anteprima.bat          ricostruisce ui.html e apre l'app
rem   Avvia-anteprima.bat reset    cancella i dati dell'anteprima (account, impostazioni, cache) e riparte da zero
rem I dati dell'anteprima stanno in .dev-data: non toccano la Resona installata ne' i suoi account.
setlocal
cd /d "%~dp0"
set "DEV=%~dp0.dev-data"
if /i "%~1"=="reset" (
  if exist "%DEV%" rmdir /s /q "%DEV%"
  echo Dati dell'anteprima cancellati.
)
if not exist "%DEV%" mkdir "%DEV%"

rem Python: quello della Resona installata (ha gia' tutte le librerie), altrimenti quello del PC
set "PY=%LOCALAPPDATA%\Resona\python\python.exe"
if not exist "%PY%" set "PY=python"

rem ffmpeg / deno della Resona installata, se ci sono
if exist "%LOCALAPPDATA%\Resona\bin" set "PATH=%LOCALAPPDATA%\Resona\bin;%PATH%"

echo [1/3] Ricostruzione di ui.html...
"%PY%" res\build_ui.py res\ui ui.html
if errorlevel 1 goto :err

echo [2/3] Copia dei file dell'interfaccia in .dev-data...
copy /y ui.html "%DEV%" >nul
copy /y mini.html "%DEV%" >nul
copy /y icon.png "%DEV%" >nul
copy /y icon.ico "%DEV%" >nul

echo [3/3] Avvio di Resona (chiudi la finestra dell'app per tornare qui)...
set "RESONA_HOME=%DEV%"
"%PY%" app.py
if errorlevel 1 goto :err
goto :eof

:err
echo.
echo Qualcosa non ha funzionato (vedi sopra). Se manca una libreria: "%PY%" -m pip install -r requirements.txt
pause
