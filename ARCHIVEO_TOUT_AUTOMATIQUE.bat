@echo off
setlocal enableextensions
cd /d "%~dp0"
title Archiveo - TOUT AUTOMATIQUE (compte, depot, installateur)
chcp 65001 >nul 2>nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
if not exist "Journal_Automatique" mkdir "Journal_Automatique"
set "BOOT=%~dp0Journal_Automatique\demarrage.log"
echo [%date% %time%] Demarrage de ARCHIVEO_TOUT_AUTOMATIQUE.bat dans %~dp0 > "%BOOT%"
echo ============================================================
echo   ARCHIVEO : tout automatique, de A a Z
echo   Compte GitHub  ^>  depot  ^>  publication  ^>  installateur
echo   Journal : %~dp0Journal_Automatique\Tout_Automatique_dernier.log
echo   Seule action demandee : autoriser la connexion GitHub dans le navigateur.
echo ============================================================
echo.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if defined PY %PY% --version >nul 2>nul || set "PY="
if defined PY goto pyok

echo Python est absent : installation automatique (winget, gratuit)...
echo [%date% %time%] Python absent : installation winget >> "%BOOT%"
where winget >nul 2>nul
if errorlevel 1 goto nowinget
winget install --id Python.Python.3.12 -e --silent --accept-package-agreements --accept-source-agreements >> "%BOOT%" 2>&1
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set PY="%LocalAppData%\Programs\Python\Python312\python.exe"
if not defined PY if exist "%ProgramFiles%\Python312\python.exe" set PY="%ProgramFiles%\Python312\python.exe"
if not defined PY goto nopython
:pyok
echo [%date% %time%] Python : %PY% >> "%BOOT%"
%PY% "%~dp0outils\tout_automatique.py" %*
set "RC=%errorlevel%"
echo [%date% %time%] Fin, code %RC% >> "%BOOT%"
echo.
if "%RC%"=="0" (echo TERMINE SANS ERREUR.) else (echo TERMINE AVEC DES ERREURS : le journal s'est ouvert, envoyez-le pour correction.)
echo Journal : %~dp0Journal_Automatique\Tout_Automatique_dernier.log
echo.
pause
exit /b %RC%

:nowinget
echo ERREUR : winget est absent. Installez Python 3.12 (https://www.python.org/downloads/, option Add to PATH) puis relancez ce fichier.
echo [%date% %time%] ERREUR : winget absent >> "%BOOT%"
start "" "https://www.python.org/downloads/"
pause
exit /b 1

:nopython
echo ERREUR : Python n'a pas pu etre installe automatiquement. Installez Python 3.12 (option Add to PATH) puis relancez ce fichier.
echo [%date% %time%] ERREUR : Python introuvable apres installation >> "%BOOT%"
start "" "https://www.python.org/downloads/"
pause
exit /b 1
