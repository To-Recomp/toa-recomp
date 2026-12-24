# Runs a command line on this Windows machine detached from the SSH session (OpenSSH ends every process of a session when it closes),
# as a one-shot scheduled task of the current user (S4U: no password, no desktop), working folder ROOT. Output in ROOT\logs\NAME.log,
# `exit=CODE` in ROOT\logs\NAME.done when it ends. Used by box.sh; the task is deleted when the command ends.
#
#   powershell -File detach.ps1 -Name NAME -CommandB64 BASE64 (or -Command 'powershell -File win\prepare.ps1 ...') [-Root ROOT]
param([Parameter(Mandatory)][string]$Name, [string]$Command = '', [string]$CommandB64 = '', [string]$Root = (Join-Path $env:USERPROFILE 'w\toa'))
$ErrorActionPreference = 'Stop'
if ($CommandB64) { $Command = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($CommandB64)) }   # base64: no quoting through ssh and PowerShell
$logs = Join-Path $Root 'logs'; New-Item -ItemType Directory -Force $logs | Out-Null
$log = Join-Path $logs "$Name.log"; $done = Join-Path $logs "$Name.done"; $cmd = Join-Path $logs "$Name.cmd"
Remove-Item $log, $done -ErrorAction SilentlyContinue
@(
  '@echo off', "set USERPROFILE=$env:USERPROFILE", "set TOA=$Root", "cd /d `"$Root`"",
  "($Command) > `"$log`" 2>&1", "echo exit=%errorlevel% > `"$done`""
) | Set-Content -Encoding ascii $cmd
$task = "Toa-$Name"
$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c `"$cmd`""
$principal = New-ScheduledTaskPrincipal -UserId (whoami) -LogonType S4U
$settings = New-ScheduledTaskSettingsSet -Priority 5 -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $task -Action $action -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $task
# the task is not needed once it runs; the command goes on (a task that ends is removed by the next detach of the same name or by `box.sh clean`)
"started $Name"
