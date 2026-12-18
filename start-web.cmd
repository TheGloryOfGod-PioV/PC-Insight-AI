@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Create the Python environment first. See README.md.
    pause
    popd
    exit /b 1
)
".venv\Scripts\python.exe" -B -X utf8 launcher.py --open
if errorlevel 1 pause
popd
endlocal
