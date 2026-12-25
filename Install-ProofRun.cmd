@echo off
setlocal
if defined PYTHON goto supplied
where py.exe >nul 2>nul
if errorlevel 1 goto fallback
for %%V in (3.14 3.13 3.12 3.11) do (
    py.exe -%%V -I -V >nul 2>nul
    if not errorlevel 1 (
        set "PR_VERSION=%%V"
        goto selected
    )
)
:fallback
python.exe -I "%~dp0install.py" %*
exit /b %errorlevel%
:selected
py.exe -%PR_VERSION% -I "%~dp0install.py" %*
exit /b %errorlevel%
:supplied
"%PYTHON%" -I "%~dp0install.py" %*
exit /b %errorlevel%
