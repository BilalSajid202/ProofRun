@echo off
setlocal
where py.exe >nul 2>nul
if errorlevel 1 (
    python.exe -I "%~dp0install.py" %*
) else (
    py.exe -3 -I "%~dp0install.py" %*
)
exit /b %errorlevel%
