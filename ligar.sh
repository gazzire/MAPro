#!/usr/bin/env bash
# MAPro: instala o que falta, uma vez, e liga a tela local. Tudo grátis.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install playwright
  .venv/bin/playwright install chromium
fi
echo "MAPro ligando. Abra http://127.0.0.1:8765 no navegador. Ctrl+C desliga."
exec .venv/bin/python gleads.py
