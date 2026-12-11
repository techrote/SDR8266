@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 tools\s3_resident_workbench.py
  exit /b %errorlevel%
)
where python >nul 2>nul
if not errorlevel 1 (
  python tools\s3_resident_workbench.py
  exit /b %errorlevel%
)
echo Python 3.10 or later is required. No pip packages are needed for the workbench.
echo Install Python from python.org, then run this launcher again.
pause
exit /b 1
