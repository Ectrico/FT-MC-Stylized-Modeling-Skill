@echo off
setlocal
set PYTHONUTF8=1
where python >nul 2>&1
if errorlevel 1 (
  py -3 "%~dp0install.py"
) else (
  python "%~dp0install.py"
)
if errorlevel 1 (
  echo Installation failed. Check Python 3.10+ and the message above.
) else (
  echo Restart Codex and use $minecraft-weapon
)
pause
