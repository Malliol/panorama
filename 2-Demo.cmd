@echo off
cd /d "%~dp0"
set PYTHONHOME=
set PYTHONPATH=
set PY=python
if exist runtime\python.exe set PY=runtime\python.exe
%PY% -s -B main.py --demo
if errorlevel 1 pause
