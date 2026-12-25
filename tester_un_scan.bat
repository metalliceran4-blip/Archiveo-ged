@echo off
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY set "PY=python"
set /p F=Glissez un PDF scanne ici puis Entree : 
%PY% outils\tester_un_scan.py %F%
pause
