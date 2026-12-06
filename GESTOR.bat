@echo off
rem Gestor de llicencies d'activitats: prepara l'entorn (la primera vegada) i obre el programa.
rem   GESTOR.bat            obre el gestor al navegador (http://localhost:8765)
rem   GESTOR.bat importar   importacio inicial (mostra l'informe i pregunta abans d'escriure)
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem L'entorn va a %USERPROFILE% i no a %LOCALAPPDATA%: el Python de la Microsoft Store redirigeix
rem %LOCALAPPDATA% a una altra carpeta i aleshores no es troba el python.exe de l'entorn.
set "ENTORN=%USERPROFILE%\.gestor-llicencies"
set "PY=%ENTORN%\.venv\Scripts\python.exe"
set PYTHONDONTWRITEBYTECODE=1
set PYTHONIOENCODING=utf-8
if not exist "%PY%" (
  echo Preparant l'entorn de Python a %ENTORN% ^(nomes la primera vegada^)...
  py -3 -m venv "%ENTORN%\.venv" 2>nul || python -m venv "%ENTORN%\.venv"
)
if not exist "%PY%" (
  echo No s'ha pogut crear l'entorn: cal Python 3.10 o posterior instal.lat.
  pause
  exit /b 1
)
fc /b requirements.txt "%ENTORN%\requirements.txt" >nul 2>&1
if errorlevel 1 (
  echo Instal.lant les dependencies...
  "%PY%" -m pip install -q --disable-pip-version-check -r requirements.txt || (pause & exit /b 1)
  copy /y requirements.txt "%ENTORN%\requirements.txt" >nul
)
if /i "%~1"=="importar" (
  "%PY%" importar.py
  pause
  exit /b
)
start "" http://localhost:8765
"%PY%" app.py
if errorlevel 1 pause
