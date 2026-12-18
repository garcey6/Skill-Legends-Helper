@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
title XuanJi Helper

set "PYTHON_EXE=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
set "PYTHON_ARGS="
if not exist "%PYTHON_EXE%" goto try_py
"%PYTHON_EXE%" -c "import numpy, PIL, tkinter" >nul 2>nul
if not errorlevel 1 goto launch

:try_py
set "PYTHON_EXE=py"
set "PYTHON_ARGS=-3"
%PYTHON_EXE% %PYTHON_ARGS% -c "import numpy, PIL, tkinter" >nul 2>nul
if not errorlevel 1 goto launch

set "PYTHON_EXE=python"
set "PYTHON_ARGS="
%PYTHON_EXE% %PYTHON_ARGS% -c "import numpy, PIL, tkinter" >nul 2>nul
if not errorlevel 1 goto launch

echo.
echo Python with numpy / Pillow / tkinter was not found.
echo Install Python 3.10+ and run:
echo    python -m pip install -r requirements.txt
echo.
pause
exit /b 1

:launch
"%PYTHON_EXE%" %PYTHON_ARGS% -c "import pathlib,sys,subprocess; subprocess.Popen([str(pathlib.Path(sys.executable).with_name('pythonw.exe')), 'agent.py', '--port', '8777'])"
if errorlevel 1 "%PYTHON_EXE%" %PYTHON_ARGS% agent.py --port 8777
endlocal
