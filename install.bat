@echo off
rem Resona - made by aeliok - (c) aeliok, all rights reserved.
rem Alternative to Resona-Setup.exe: installs everything with winget (Python, FFmpeg, Deno, WebView2),
rem sets up the libraries in a local .venv folder, creates a Desktop shortcut with the icon and starts the app.
setlocal EnableExtensions
cd /d "%~dp0"
title Resona - automatic setup
echo.
echo  Resona - made by aeliok
echo  Installing everything Resona needs. This takes a few minutes, please keep this window open.
echo.

where winget >nul 2>nul || (echo winget not found: update "App Installer" from the Microsoft Store, or use Resona-Setup.exe instead. & goto :err)

echo [1/4] Python...
python -c "import sys; assert (3,10)<=sys.version_info[:2]<=(3,12)" >nul 2>nul || winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
echo [2/4] FFmpeg and Deno...
where ffmpeg >nul 2>nul || winget install -e --id Gyan.FFmpeg --silent --accept-package-agreements --accept-source-agreements
where deno >nul 2>nul || winget install -e --id DenoLand.Deno --silent --accept-package-agreements --accept-source-agreements
echo [3/4] WebView2...
winget install -e --id Microsoft.EdgeWebView2Runtime --silent --accept-package-agreements --accept-source-agreements >nul 2>nul

rem Reload PATH from the registry (no need to reopen the terminal)
for /f "usebackq delims=" %%p in (`powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path','Machine')+';'+[Environment]::GetEnvironmentVariable('Path','User')"`) do set "PATH=%%p;%PATH%"

set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -c "import venv" >nul 2>nul || (echo Python not detected: close this window and run the file again. & goto :err)
where ffmpeg >nul 2>nul || (echo FFmpeg not detected: close this window and run the file again. & goto :err)

echo [4/4] Python libraries...
if not exist ".venv\Scripts\pythonw.exe" "%PY%" -m venv .venv || goto :err
".venv\Scripts\python.exe" -m pip install --upgrade --disable-pip-version-check --no-warn-script-location -r requirements.txt || goto :err

powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Resona.lnk'); $s.TargetPath='%CD%\.venv\Scripts\pythonw.exe'; $s.Arguments='\"%CD%\app.py\"'; $s.WorkingDirectory='%CD%'; $s.IconLocation='%CD%\icon.ico'; $s.Save()" >nul 2>nul

echo.
echo Done! A "Resona" shortcut is now on your Desktop. Starting the app...
start "" ".venv\Scripts\pythonw.exe" "%CD%\app.py"
timeout /t 4 >nul
exit /b 0

:err
echo.
echo Setup failed. Check your internet connection and try again.
pause
exit /b 1
