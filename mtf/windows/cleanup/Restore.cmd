@echo off
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -File "%~dp0Cleanup.ps1" -Restore
set "result=%errorlevel%"
echo Exit code %result% (0 = success)
pause
exit /b %result%
