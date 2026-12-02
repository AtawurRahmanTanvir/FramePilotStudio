@echo off
setlocal
echo ==========================================================
echo       FRAMEPILOT - MOTION PROCESS LIMIT TEST FIX
echo ==========================================================
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0repair\Apply-ProcessLimit-Test-Fix.ps1"
if errorlevel 1 (
  echo.
  echo Patch did not complete. Review the error above.
  pause
  exit /b 1
)
echo.
echo Patch applied. Run the focused test command shown in README_BN.txt.
pause
