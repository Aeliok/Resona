@echo off
rem Resona - controllo automatico. Doppio clic: controlla librerie, WebView2, cassaforte, rete e test del backend.
rem Con "Controllo-Windows.bat --finestra" apre anche una finestra di prova.
cd /d "%~dp0"
where python >nul 2>nul && (set PY=python) || (set PY=py)
%PY% tests\windows_check.py %*
echo.
echo Risultato salvato in Controllo-Windows.txt
pause
