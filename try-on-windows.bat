@echo off
cd /d "%~dp0"
where py >nul 2>nul && (py -3 spin.py --fake --open & goto end)
where python >nul 2>nul && (python spin.py --fake --open & goto end)
echo Python is not installed. Get it from python.org, then run this again.
:end
pause
