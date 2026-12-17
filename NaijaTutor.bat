@echo off
setlocal EnableExtensions

REM ===================================================================
REM  NaijaTutor AI - double-click to set up (first time) and start.
REM  Needs Python 3.11-3.14 and Node.js installed (with "Add to PATH").
REM  Keep this window open while you use the app. Close it to stop.
REM ===================================================================

cd /d "%~dp0" || goto :fail_folder
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"

echo.
echo  NaijaTutor AI
echo  -------------
echo.

where python >nul 2>&1 || goto :no_python
where node >nul 2>&1 || goto :no_node

if exist ".venv\Scripts\python.exe" goto :check_installed

echo [1/3] First-time setup: creating a private Python folder...
python -m venv .venv || goto :fail_setup

:check_installed
".venv\Scripts\python.exe" -c "import deeptutor_cli.main" >nul 2>&1 && goto :configure

echo [2/3] Installing the app. This downloads a lot and can take 10-30 minutes.
echo       Please wait and keep the internet connected...
".venv\Scripts\python.exe" -m pip install --upgrade pip || goto :fail_setup
".venv\Scripts\python.exe" -m pip install -r requirements\full.txt || goto :fail_setup
".venv\Scripts\python.exe" -m pip install -e . --no-deps || goto :fail_setup

:configure
REM Turn on accounts and logins (needed for NaijaTutor).
".venv\Scripts\python.exe" -c "import json,pathlib;p=pathlib.Path('data/user/settings/auth.json');p.parent.mkdir(parents=True,exist_ok=True);d=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {'version':1,'username':'admin','password_hash':'','token_expire_hours':24,'cookie_secure':False,'private_login_hosts':[]};d['enabled']=True;p.write_text(json.dumps(d,indent=2),encoding='utf-8')" || goto :fail_setup

REM NaijaTutor settings for running on this computer only.
set "NAIJATUTOR_ENABLED=true"
if not defined NAIJATUTOR_PUBLIC_URL set "NAIJATUTOR_PUBLIC_URL=http://localhost:3782"

echo [3/3] Starting NaijaTutor AI. The first start also builds the website,
echo       which can take several more minutes. Your browser opens when ready.
echo.
echo  First time?  Go to  http://localhost:3782/register  to create the ADMIN account.
echo  Students:    http://localhost:3782/signup   then   http://localhost:3782/naija
echo.
".venv\Scripts\python.exe" -m deeptutor_cli.main start %*
set "EXIT_CODE=%ERRORLEVEL%"
goto :done

:no_python
echo ERROR: Python was not found.
echo Install it from python.org and tick "Add python.exe to PATH", then restart the computer.
set "EXIT_CODE=1"
goto :done

:no_node
echo ERROR: Node.js was not found.
echo Install the LTS version from nodejs.org, then restart the computer.
set "EXIT_CODE=1"
goto :done

:fail_folder
echo ERROR: Could not open the NaijaTutor folder.
set "EXIT_CODE=1"
goto :done

:fail_setup
echo.
echo ERROR: Setup stopped. Check your internet connection and double-click this file again.
echo If it keeps failing, copy the red text above and send it for help.
set "EXIT_CODE=1"

:done
echo.
if not "%EXIT_CODE%"=="0" echo NaijaTutor AI stopped (code %EXIT_CODE%).
pause
exit /b %EXIT_CODE%
