@echo off
rem MAPro: um comando so. Instala o que falta e liga a tela local. Tudo gratis.
cd /d %~dp0
if not exist .venv\Scripts\python.exe (
  python -m venv .venv
)
.venv\Scripts\python -c "import playwright" 2>nul
if errorlevel 1 (
  .venv\Scripts\pip install playwright
)
.venv\Scripts\playwright install chromium
echo MAPro ligando. Abra http://127.0.0.1:8765 no navegador. Ctrl+C desliga.
.venv\Scripts\python gleads.py
pause
