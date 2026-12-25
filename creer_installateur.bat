@echo off
setlocal
cd /d "%~dp0"
title Creation de l'installateur Archiveo
set "ROOT=%~dp0"
echo ============================================================
echo   Creation de l'installateur Windows (Setup.exe) d'Archiveo
echo ============================================================

set "PY="
where py >nul 2>nul && set "PY=py -3"
if defined PY goto pyok
where python >nul 2>nul && set "PY=python"
if not defined PY goto nopython
:pyok

echo.
echo [1/3] Compilation du logiciel...
set "NOPAUSE=1"
call "%ROOT%build_exe.bat"
if errorlevel 1 goto fail
if not exist "%ROOT%Archiveo_Application\Archiveo.exe" goto fail

echo.
echo [2/3] Recherche d'Inno Setup...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if defined ISCC goto haveiscc
echo Inno Setup absent : installation automatique via winget (gratuit)...
winget install --id JRSoftware.InnoSetup -e --silent --accept-package-agreements --accept-source-agreements
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC goto noinno
:haveiscc
echo Inno Setup : %ISCC%

echo.
echo [3/3] Creation de Setup.exe...
set "VER=0.0.0"
for /f %%v in ('%PY% "%ROOT%outils\version.py"') do set "VER=%%v"
"%ISCC%" /Qp /DMyVersion=%VER% "%ROOT%installer.iss"
if errorlevel 1 goto fail

echo.
echo ============================================================
echo   INSTALLATEUR PRET :
echo   %ROOT%installateur\Archiveo_Setup_%VER%.exe
echo ============================================================
explorer "%ROOT%installateur"
pause
exit /b 0

:nopython
echo.
echo ERREUR : Python est introuvable (Python 3.12 ou 3.13, option Add to PATH).
pause
exit /b 1

:noinno
echo.
echo ERREUR : Inno Setup n'a pas pu etre installe automatiquement.
echo Installez-le puis relancez ce script : https://jrsoftware.org/isdl.php
start "" "https://jrsoftware.org/isdl.php"
pause
exit /b 1

:fail
echo.
echo ERREUR : creation de l'installateur interrompue. Lisez les messages ci-dessus.
pause
exit /b 1
