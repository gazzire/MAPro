@echo off
rem MAPro ligado sozinho em segundo plano, toda vez que o Windows abrir.
rem Para desfazer: apague o arquivo mapro.vbs da pasta que abre com shell:startup
cd /d %~dp0
if not exist .venv\Scripts\python.exe python -m venv .venv
.venv\Scripts\python -c "import playwright" 2>nul || .venv\Scripts\pip install playwright
.venv\Scripts\playwright install chromium
set "VBS=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\mapro.vbs"
> "%VBS%" echo Set s = CreateObject("WScript.Shell")
>> "%VBS%" echo s.CurrentDirectory = "%CD%"
>> "%VBS%" echo s.Run """%CD%\.venv\Scripts\pythonw.exe"" gleads.py segundo-plano", 0, False
wscript "%VBS%"
echo Pronto. O MAPro agora liga sozinho. Pode fechar esta janela.
pause
