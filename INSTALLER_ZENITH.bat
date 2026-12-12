@echo off
cd /d "%~dp0"
echo Installation de ZENITH GESTION...
py -3 -m venv .venv
if errorlevel 1 goto error
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto error
echo.
echo Installation terminee.
echo Pour lancer sans garder une fenetre de commande ouverte, double-cliquez sur windows\start_zenith_hidden.vbs.
echo L'application sera accessible sur ce PC : http://127.0.0.1:5000
echo Depuis le meme reseau local : http://ADRESSE-IP-DU-PC-CENTRAL:5000
pause
exit /b 0
:error
echo Echec de l'installation. Verifiez Python et votre connexion Internet.
pause
exit /b 1
