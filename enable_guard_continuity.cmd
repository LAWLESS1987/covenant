@echo off
setlocal
if "%~1"=="" (
  echo Usage: "%~nx0" expected-computer-name
  exit /b 1
)
if /i "%COMPUTERNAME%" neq "%~1" (
  echo Run this on the specified computer.
  pause
  exit /b 1
)
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $t=Get-ScheduledTask -TaskPath '\' -TaskName CovenantGuard; if(-not @($t.Triggers | Where-Object Enabled).Count -or $t.State -eq 'Disabled'){throw 'CovenantGuard requires an enabled scheduled trigger.'}; $s=$t.Settings; $s.StartWhenAvailable=$true;$s.DisallowStartIfOnBatteries=$false; $s.StopIfGoingOnBatteries=$false; $s.ExecutionTimeLimit='PT10M';  Set-ScheduledTask -TaskPath '\' -TaskName CovenantGuard -Settings $s | Out-Null; $v=(Get-ScheduledTask -TaskPath '\' -TaskName CovenantGuard).Settings; if(-not $v.StartWhenAvailable -or $v.DisallowStartIfOnBatteries -or $v.StopIfGoingOnBatteries -or $v.ExecutionTimeLimit -ne 'PT10M'){throw 'Readback failed'}; Start-ScheduledTask -TaskPath '\' -TaskName CovenantGuard"
if errorlevel 1 goto failed
powercfg /change standby-timeout-ac 0 || goto failed
powercfg /change hibernate-timeout-ac 0 || goto failed
for %%S in (STANDBYIDLE HIBERNATEIDLE) do (
  powercfg /query SCHEME_CURRENT SUB_SLEEP %%S | findstr /i /r /c:"Current AC Power Setting Index: 0x00000000" >nul || goto failed
)
echo Verified AC settings, battery eligibility, missed-run recovery and guard time limit. CovenantGuard was asked to run.
pause
exit /b 0
:failed
echo Setup incomplete. Check the error above and run as administrator on the intended computer.
pause
exit /b 1
