#!/usr/bin/env bash
# MAPro: um comando só. Instala o que falta e liga a tela local. Tudo grátis.
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
if ! .venv/bin/python -c "import playwright" 2>/dev/null; then
  .venv/bin/pip install playwright
fi
.venv/bin/playwright install chromium
echo "MAPro ligando. Abra http://127.0.0.1:8765 no navegador. Ctrl+C desliga."
exec .venv/bin/python gleads.py
