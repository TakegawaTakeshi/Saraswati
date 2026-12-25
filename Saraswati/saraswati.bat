@echo off
setlocal
set "APP_DIR=%~dp0"
if "%~1"=="" (
  python "%APP_DIR%saraswati.py" start --open
) else (
  python "%APP_DIR%saraswati.py" %*
)
