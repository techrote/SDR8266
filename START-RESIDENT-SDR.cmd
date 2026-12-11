@echo off
setlocal
cd /d "%~dp0"
if exist "runtime\python.exe" goto embedded
where py >nul 2>nul
if not errorlevel 1 goto py
where python >nul 2>nul
if not errorlevel 1 goto python
echo This source checkout needs Python 3.10 or later.
echo The complete Windows evaluator archive includes its own runtime.
pause
exit /b 1
:embedded
"runtime\python.exe" -I "tools\s3_resident_workbench.py" %*
exit /b %errorlevel%
:py
py -3 "tools\s3_resident_workbench.py" %*
exit /b %errorlevel%
:python
python "tools\s3_resident_workbench.py" %*
exit /b %errorlevel%
