@echo off
setlocal
chcp 65001 >nul
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0repair\Rollback-MotionTestFixes.ps1"
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
