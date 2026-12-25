@echo off
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY set "PY=python"
set /p D=Dossier de test (Entree = dossier Corpus a cote du logiciel) : 
if "%D%"=="" (%PY% outils\tester_corpus.py) else (%PY% outils\tester_corpus.py "%D%")
pause
