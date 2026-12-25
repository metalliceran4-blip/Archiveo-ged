@echo off
setlocal
cd /d "%~dp0"
title Signature d'Archiveo
rem ============================================================
rem  Signe l'application et l'installateur avec VOTRE certificat de signature de code.
rem  Prerequis : un certificat (.pfx) obtenu aupres d'une autorite de certification,
rem  et l'outil signtool (Windows SDK). Sans signature, Windows peut afficher un avertissement SmartScreen.
rem  Renseignez les 2 variables ci-dessous (ou definissez-les avant de lancer ce script).
rem ============================================================
if "%PFX%"=="" set "PFX=C:\chemin\vers\certificat.pfx"
if "%PFX_PASS%"=="" set "PFX_PASS=mot_de_passe_du_certificat"
set "TS=http://timestamp.digicert.com"
where signtool >nul 2>nul
if errorlevel 1 (
  echo signtool est introuvable. Installez le Windows SDK ^(composant "Outils de signature"^) puis relancez.
  pause & exit /b 1
)
if not exist "%PFX%" (
  echo Certificat introuvable : %PFX%
  pause & exit /b 1
)
for %%F in ("Archiveo_Application\Archiveo.exe" "Archiveo_Setup_*.exe") do (
  if exist "%%~F" (
    echo Signature de %%~F ...
    signtool sign /f "%PFX%" /p "%PFX_PASS%" /fd SHA256 /tr %TS% /td SHA256 /d "Archiveo" "%%~F"
  )
)
echo Verification :
for %%F in ("Archiveo_Application\Archiveo.exe" "Archiveo_Setup_*.exe") do if exist "%%~F" signtool verify /pa "%%~F"
pause
