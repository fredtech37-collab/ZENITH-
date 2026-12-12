@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (
 echo Lancez d'abord INSTALLER_ZENITH.bat
 pause
 exit /b 1
)
start "" wscript.exe "%~dp0windows\start_zenith_hidden.vbs"
echo ZENITH GESTION est lance en arriere-plan. Cette fenetre peut etre fermee.
timeout /t 3 >nul
