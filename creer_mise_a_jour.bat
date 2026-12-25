@echo off
setlocal
cd /d "%~dp0"
title Creation d'une mise a jour Archiveo
set "PY="
where py >nul 2>nul && set "PY=py -3"
if defined PY goto pyok
where python >nul 2>nul && set "PY=python"
if not defined PY goto nopython
:pyok
echo ============================================================
echo   Creation du paquet de mise a jour (apres build_exe.bat)
echo ============================================================
echo Adresse HTTPS ou sera publie le ZIP (ex: https://monsite.fr/archiveo/)
echo Laissez VIDE si vous publiez update.json et le ZIP dans le meme dossier
echo (site, GitHub Releases, dossier partage ou reseau).
set "BASE="
set /p BASE=Adresse de base : 
%PY% "%~dp0outils\creer_mise_a_jour.py" %BASE%
echo.
echo Fichiers crees dans le dossier "publication". Publiez update.json ET le ZIP.
pause
exit /b 0
:nopython
echo Python est introuvable. Installez Python 3.12 ou 3.13 (option Add to PATH).
pause
exit /b 1
