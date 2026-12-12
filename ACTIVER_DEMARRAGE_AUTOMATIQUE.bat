@echo off
cd /d "%~dp0"
echo Activation du demarrage automatique de ZENITH GESTION...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\INSTALLER_SERVEUR_ZENITH.ps1"
if errorlevel 1 (
  echo.
  echo Echec de l'activation. Verifiez les droits Windows et l'installation.
  pause
  exit /b 1
)
echo.
echo Demarrage automatique et sauvegarde quotidienne configures.
pause
