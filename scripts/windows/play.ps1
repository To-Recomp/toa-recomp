# Starts a prepared instance on the real desktop (run it through win-console.ps1 / box.sh start) and watches it like a person would:
# the window, the sound level of the speakers, screenshots of the screen, how it ends. Results in ROOT\out\LABEL\.
#
#   play.ps1 -Data DIR -Label NAME [-Root ROOT] [-RunArgs 'ARGS FOR THE RUNNER'] [-Seconds 120] [-ShotEvery 30] [-Env 'A=1;B=2'] [-StopAfterFile FILE]
#
# -Seconds is the limit; -StopAfterFile ends the run 3 s after FILE appears (the runner's last screenshot of a route), so a route does not wait for its limit.
#
# The program and its base arguments are prepare.json's `run` (what toa-start runs); RunArgs follow them, so `--script FILE` is a
# route from config\ps2-input or config\3ds-input. Files: run.log (the runner's stderr and stdout), samples.csv (seconds, peak level of the
# default playback device, window titles and sizes), screen-N.png (desktop), result.txt (exit code, or `killed at the end`).
param([Parameter(Mandatory)][string]$Data, [Parameter(Mandatory)][string]$Label, [string]$Root = (Join-Path $env:USERPROFILE 'w\toa'),
      [string]$RunArgs = '', [double]$Seconds = 120, [double]$ShotEvery = 30, [string]$Env = '', [string]$StopAfterFile = '')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'desktop.ps1')
$out = Join-Path $Root "out\$Label"; New-Item -ItemType Directory -Force $out | Out-Null
$state = Get-Content (Join-Path $Data 'prepare.json') -Raw | ConvertFrom-Json
$program = Join-Path $Data $state.run.program
$list = @($state.run.args) + $(if ($RunArgs) { [regex]::Matches($RunArgs, '"[^"]*"|\S+') | % { $_.Value.Trim('"') } } else { @() })
foreach ($kv in ($Env -split ';' | ? { $_ })) { $k, $v = $kv -split '=', 2; Set-Item "env:$k" $v }
New-Item -ItemType Directory -Force (Join-Path $Data 'saves') | Out-Null
$quoted = ($list | % { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
"start $program $quoted" | Set-Content "$out\command.txt"
$p = Start-Process -FilePath $program -ArgumentList $quoted -WorkingDirectory $Data -PassThru -RedirectStandardError "$out\run.log" -RedirectStandardOutput "$out\run.out"
$t = [Diagnostics.Stopwatch]::StartNew(); $shot = 0; $stopped = $false; $nextShot = [Math]::Min(15, $ShotEvery); "seconds,peak,windows" | Set-Content "$out\samples.csv"
while (-not $p.HasExited -and $t.Elapsed.TotalSeconds -lt $Seconds) {
    Start-Sleep -Milliseconds 250
    $s = [int]($t.Elapsed.TotalSeconds * 4) / 4
    $w = (Get-GameWindows $p.Id) -join ' | '
    "{0:N2},{1:N4},{2}" -f $t.Elapsed.TotalSeconds, (Get-AudioPeak), $w | Add-Content "$out\samples.csv"
    if ($StopAfterFile -and (Test-Path $StopAfterFile) -and ((Get-Date) - (Get-Item $StopAfterFile).LastWriteTime).TotalSeconds -gt 3) { $stopped = $true; break }
    if ($t.Elapsed.TotalSeconds -ge $nextShot) { $shot++; Save-Screen "$out\screen-$shot.png"; $nextShot += $ShotEvery }
}
Save-Screen "$out\screen-end.png"
if ($p.HasExited) { "exit=$($p.ExitCode) after $([int]$t.Elapsed.TotalSeconds) s" | Set-Content "$out\result.txt" }
else { Stop-Process -Id $p.Id -Force; $(if ($stopped) { "stopped after $StopAfterFile appeared, at $([int]$t.Elapsed.TotalSeconds) s" } else { "killed at the end ($Seconds s)" }) | Set-Content "$out\result.txt" }
Get-Content "$out\result.txt"
