@echo off
title MAPro
rem MAPro: um arquivo so. Clique duas vezes, ele instala o que falta,
rem liga o coletor e volta para a pagina consultar. Sem compactado.
set "MAPRO_DIR=%LOCALAPPDATA%\MAPro"
if not exist "%MAPRO_DIR%" mkdir "%MAPRO_DIR%"
echo Preparando o MAPro...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$base='https://raw.githubusercontent.com/gazzire/MAPro/main/'; $dir=$env:LOCALAPPDATA+'\MAPro'; foreach($f in 'gleads.py','mapro_crm.py','mapro_fontes.py','mapro_regras.py','requirements.txt'){ Invoke-WebRequest -UseBasicParsing ($base+$f) -OutFile (Join-Path $dir $f) }"
if errorlevel 1 goto erro
set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY python --version >nul 2>nul && set "PY=python"
if not defined PY (
  echo Instalando o que falta...
  winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
  if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
)
if not defined PY goto erro
cd /d "%MAPRO_DIR%"
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if errorlevel 1 goto erro
".venv\Scripts\python.exe" -c "import playwright" >nul 2>nul
if errorlevel 1 ".venv\Scripts\python.exe" -m pip install --quiet playwright
if errorlevel 1 goto erro
".venv\Scripts\python.exe" -m playwright install chromium >nul 2>nul
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8765/api/saude -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
if errorlevel 1 start "MAPro coletor" /min ".venv\Scripts\python.exe" gleads.py
powershell -NoProfile -Command "for($i=0;$i -lt 30;$i++){ try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8765/api/saude -TimeoutSec 2 | Out-Null; exit 0 } catch { Start-Sleep -Seconds 1 } }; exit 1"
if errorlevel 1 goto erro
echo Pronto. Voltando para a pagina consultar...
start "" "https://gazzire.github.io/MAPro/"
exit /b 0
:erro
echo Nao consegui preparar o MAPro. Confira a internet e clique duas vezes de novo.
pause
exit /b 1
