@echo off
rem MAPro: instala o que falta, uma vez, e liga a tela local. Tudo gratis.
cd /d %~dp0
if not exist .venv (
  python -m venv .venv
  .venv\Scripts\pip install playwright
  .venv\Scripts\playwright install chromium
)
echo MAPro ligando. Abra http://127.0.0.1:8765 no navegador. Ctrl+C desliga.
.venv\Scripts\python gleads.py
pause
