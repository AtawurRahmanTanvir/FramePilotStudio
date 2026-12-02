@echo off
setlocal
chcp 65001 >nul
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0repair\Apply-MotionTestFixes.ps1"
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" (
  echo Motion test patch did not complete. Review the error above.
) else (
  echo Motion test alignment patch completed.
)
pause
exit /b %RC%
