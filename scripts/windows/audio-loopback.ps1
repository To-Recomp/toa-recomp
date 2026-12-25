# Does sound leave a process on this machine? A WASAPI loopback capture of the default playback device (audio.ps1) while a 440 Hz tone is played through
# WASAPI shared mode by this process, and again while Media.SoundPlayer plays one; next to it Windows' own endpoint meter, the audio sessions and the services.
#   audio-loopback.ps1 [-Device N]    N: an active playback device by index (default: the default device)
# Run through win-console.ps1 (box.sh start) to test the console session, or directly over SSH to test session 0.
param([int]$Device = -1)
. (Join-Path $PSScriptRoot 'audio.ps1')
Set-AudioDevice $Device
. (Join-Path $PSScriptRoot 'desktop.ps1')
"active playback devices: " + (Get-AudioDeviceCount)
"session: $([Diagnostics.Process]::GetCurrentProcess().SessionId), user: $env:USERNAME"
"default endpoint: " + (Get-AudioEndpoint)
"volumes:"; Get-AudioVolumes
"audio services: " + ((Get-Service Audiosrv, AudioEndpointBuilder | % { "$($_.Name)=$($_.Status)" }) -join ' ')
"sessions before: "; Get-AudioSessions
Start-Loopback; Start-Sleep -Milliseconds 1200
"loopback, silence:        " + (Read-Loopback)
$meter = 0; $job = [powershell]::Create().AddScript({ [Wasapi]::Tone(2.5, 440) }).BeginInvoke()
1..20 | % { $meter = [Math]::Max($meter, (Get-AudioPeak)); Start-Sleep -Milliseconds 100 }
"sessions while the WASAPI tone plays:"; Get-AudioSessions
"loopback, WASAPI tone:    " + (Read-Loopback) + "   (endpoint meter peak $meter)"
try { $job.AsyncWaitHandle.WaitOne(5000) | Out-Null } catch { }
Start-Sleep -Milliseconds 500; $null = Read-Loopback
$wav = Join-Path $env:TEMP 'toa-tone.wav'
$n = 44100 * 2; $ms = New-Object IO.MemoryStream; $w = New-Object IO.BinaryWriter $ms
$w.Write([Text.Encoding]::ASCII.GetBytes('RIFF')); $w.Write([int](36 + $n * 2)); $w.Write([Text.Encoding]::ASCII.GetBytes('WAVEfmt ')); $w.Write([int]16)
$w.Write([int16]1); $w.Write([int16]1); $w.Write([int]44100); $w.Write([int]88200); $w.Write([int16]2); $w.Write([int16]16)
$w.Write([Text.Encoding]::ASCII.GetBytes('data')); $w.Write([int]($n * 2))
for ($i = 0; $i -lt $n; $i++) { $w.Write([int16](12000 * [Math]::Sin(2 * [Math]::PI * 440 * $i / 44100))) }
$w.Flush(); [IO.File]::WriteAllBytes($wav, $ms.ToArray())
$sp = New-Object Media.SoundPlayer $wav; $sp.Play(); Start-Sleep -Milliseconds 2200
"loopback, SoundPlayer:    " + (Read-Loopback)
Stop-Loopback
