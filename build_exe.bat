@echo off
setlocal
cd /d "%~dp0"
title Compilation Archiveo
set "ROOT=%~dp0"
set "OUT=%ROOT%Archiveo_Application"
echo ============================================================
echo   Compilation d'Archiveo
echo   Resultat final : dossier "Archiveo_Application"
echo ============================================================

set "PY="
where py >nul 2>nul && set "PY=py -3"
if defined ARCHIVEO_PY set "PY=%ARCHIVEO_PY%"
if defined PY goto pyok
where python >nul 2>nul && set "PY=python"
if not defined PY goto nopython
:pyok
%PY% --version >nul 2>nul
if errorlevel 1 goto nopython
echo Python detecte :
%PY% --version

%PY% -m pip install --upgrade pip
%PY% -m pip install -r "%ROOT%requirements.txt"
if errorlevel 1 goto depfail

rem --- adresse des mises a jour (depot GitHub de ce dossier) : integree au logiciel compile
%PY% "%ROOT%outils\github_setup.py" --adresse

rem --- IA : telechargement des modeles OCR (une seule fois, ils sont ensuite integres au logiciel)
echo Preparation de l'IA OCR (RapidOCR)...
%PY% "%ROOT%outils\preparer_ia.py"
if errorlevel 1 echo AVERTISSEMENT : IA non preparee. Le logiciel utilisera Tesseract, ou telechargera les modeles IA au premier usage.

rem --- donnees OCR en francais (embarquees dans le logiciel)
if exist "%ROOT%assets\tessdata\fra.traineddata" goto ocrok
mkdir "%ROOT%assets\tessdata" 2>nul
echo Telechargement du francais pour l'OCR (environ 4 Mo)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $f='%ROOT%assets\tessdata\fra.traineddata'; try { Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/tesseract-ocr/tessdata_best/raw/main/fra.traineddata' -OutFile $f; if ((Get-Item $f).Length -lt 500000) { Remove-Item $f; exit 1 }; exit 0 } catch { if (Test-Path $f) { Remove-Item $f }; exit 1 }"
if errorlevel 1 echo AVERTISSEMENT : telechargement OCR impossible. Le logiciel proposera de le telecharger au premier lancement.
:ocrok

rem --- nettoyage des anciennes compilations (evite de lancer le mauvais exe)
if exist "%ROOT%build" rmdir /s /q "%ROOT%build"
if exist "%ROOT%dist" rmdir /s /q "%ROOT%dist"
if exist "%ROOT%_build" rmdir /s /q "%ROOT%_build"
if exist "%ROOT%_dist" rmdir /s /q "%ROOT%_dist"
if exist "%OUT%" rmdir /s /q "%OUT%"
if exist "%OUT%" goto locked

%PY% -m PyInstaller --noconfirm --clean --onedir --windowed --name Archiveo --distpath "%ROOT%_dist" --workpath "%ROOT%_build" --specpath "%ROOT%_build" --icon "%ROOT%assets\icon.ico" --add-data "%ROOT%assets;assets" --collect-all rapidocr --collect-all onnxruntime --collect-all zeroconf --hidden-import win32com.client --hidden-import pythoncom --hidden-import pywintypes --hidden-import cryptography.hazmat.primitives.ciphers.aead --hidden-import cryptography.exceptions --exclude-module tkinter --exclude-module scipy --exclude-module pandas --exclude-module matplotlib --exclude-module IPython --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtSql --exclude-module PySide6.QtTest --exclude-module PySide6.QtCharts --exclude-module PySide6.QtPdf --exclude-module PySide6.QtDesigner "%ROOT%main.py"
if errorlevel 1 goto fail

move "%ROOT%_dist\Archiveo" "%OUT%" >nul
if errorlevel 1 goto fail
if exist "%ROOT%_build" rmdir /s /q "%ROOT%_build"
if exist "%ROOT%_dist" rmdir /s /q "%ROOT%_dist"
if exist "%ROOT%build" rmdir /s /q "%ROOT%build"
if exist "%ROOT%dist" rmdir /s /q "%ROOT%dist"

rem --- verification : la DLL Python doit etre presente
dir /b "%OUT%\_internal\python3*.dll" >nul 2>nul
if errorlevel 1 goto baddll

rem --- allegement
set "P=%OUT%\_internal\PySide6"
if exist "%P%\opengl32sw.dll" del /q "%P%\opengl32sw.dll"
if exist "%P%\translations" rmdir /s /q "%P%\translations"
if exist "%P%\qml" rmdir /s /q "%P%\qml"
del /q "%P%\Qt6Quick*.dll" 2>nul
del /q "%P%\Qt6Qml*.dll" 2>nul
del /q "%P%\Qt6Pdf*.dll" 2>nul
del /q "%P%\Qt6VirtualKeyboard*.dll" 2>nul
del /q "%P%\Qt63D*.dll" 2>nul
del /q "%P%\Qt6WebEngine*.dll" 2>nul

rem --- arborescence finale
mkdir "%OUT%\Data\Base" 2>nul
mkdir "%OUT%\Data\Bibliotheque" 2>nul
mkdir "%OUT%\Data\Config" 2>nul
mkdir "%OUT%\Data\Journaux" 2>nul
mkdir "%OUT%\Data\Mises_a_jour" 2>nul
mkdir "%OUT%\Data\Sauvegardes" 2>nul
mkdir "%OUT%\Data\Temp" 2>nul
mkdir "%OUT%\Data\Originaux" 2>nul
copy /y "%ROOT%README.md" "%OUT%\" >nul
copy /y "%ROOT%CHANGELOG.md" "%OUT%\" >nul
echo [%date% %time%] Compilation terminee > "%OUT%\Archiveo.log"

echo.
echo ============================================================
echo   TERMINE
echo   Votre logiciel : %OUT%\Archiveo.exe
powershell -NoProfile -Command "'  Taille du dossier : {0:N1} Mo' -f ((Get-ChildItem '%OUT%' -Recurse | Measure-Object Length -Sum).Sum/1MB)"
if exist "%OUT%\_internal\assets\tessdata\fra.traineddata" (echo   OCR Tesseract francais : inclus) else (echo   OCR Tesseract francais : a telecharger au premier lancement)
dir /b /s "%OUT%\_internal\rapidocr\models\*.onnx" >nul 2>nul && (echo   OCR IA : modeles inclus) || (echo   OCR IA : modeles a telecharger au premier usage)
echo   Journal : %OUT%\Archiveo.log
echo   Installateur Windows : creer_installateur.bat
echo ============================================================
if not defined NOPAUSE echo Lancement d'Archiveo...
if not defined NOPAUSE start "" "%OUT%\Archiveo.exe"
if not defined NOPAUSE pause
exit /b 0

:nopython
echo.
echo ERREUR : Python est introuvable.
echo 1. Installez Python 3.12 ou 3.13 : https://www.python.org/downloads/
echo 2. Cochez "Add python.exe to PATH" pendant l'installation.
echo 3. Si Windows ouvre le Microsoft Store en tapant "python", desactivez
echo    Parametres ^> Applications ^> Parametres avances ^>
echo    Alias d'execution d'application ^> "python.exe".
echo 4. Fermez cette fenetre, rouvrez-la, puis relancez build_exe.bat
if not defined NOPAUSE pause
exit /b 1

:depfail
echo.
echo ERREUR : installation des dependances impossible.
echo Si votre Python est tres recent (3.14 ou plus), installez Python 3.12 ou 3.13
echo puis relancez ce script : certaines bibliotheques n'ont pas toujours de version prete.
if not defined NOPAUSE pause
exit /b 1

:locked
echo.
echo ERREUR : impossible de remplacer le dossier "Archiveo_Application".
echo Fermez Archiveo (et l'Explorateur dans ce dossier) puis relancez.
if not defined NOPAUSE pause
exit /b 1

:baddll
echo.
echo ERREUR : la DLL Python est absente du resultat. Compilation incomplete.
echo Verifiez l'antivirus (exclusion du dossier) puis relancez build_exe.bat.
if not defined NOPAUSE pause
exit /b 1

:fail
echo.
echo ERREUR pendant la compilation. Lisez les messages ci-dessus.
if not defined NOPAUSE pause
exit /b 1
