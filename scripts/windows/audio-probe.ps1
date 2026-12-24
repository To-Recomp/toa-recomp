# Does the sound meter of desktop.ps1 see sound on this machine? Plays a Windows system sound (a known source) on the default device and
# prints the highest peak level seen during it, and during silence before it. Run through win-console.ps1 (box.sh start).
. (Join-Path $PSScriptRoot 'desktop.ps1')
$silent = 0; 1..10 | % { $silent = [Math]::Max($silent, (Get-AudioPeak)); Start-Sleep -Milliseconds 100 }
# a 440 Hz tone of 2 s, 16-bit mono, written here: no dependence on which system sounds exist
$wav = Join-Path $env:TEMP 'toa-tone.wav'
$n = 44100 * 2; $ms = New-Object IO.MemoryStream; $w = New-Object IO.BinaryWriter $ms
$w.Write([Text.Encoding]::ASCII.GetBytes('RIFF')); $w.Write([int](36 + $n * 2)); $w.Write([Text.Encoding]::ASCII.GetBytes('WAVEfmt ')); $w.Write([int]16)
$w.Write([int16]1); $w.Write([int16]1); $w.Write([int]44100); $w.Write([int]88200); $w.Write([int16]2); $w.Write([int16]16)
$w.Write([Text.Encoding]::ASCII.GetBytes('data')); $w.Write([int]($n * 2))
for ($i = 0; $i -lt $n; $i++) { $w.Write([int16](12000 * [Math]::Sin(2 * [Math]::PI * 440 * $i / 44100))) }
$w.Flush(); [IO.File]::WriteAllBytes($wav, $ms.ToArray())
$sp = New-Object Media.SoundPlayer $wav; $sp.Play()
$loud = 0; $all = ''; 1..30 | % { $loud = [Math]::Max($loud, (Get-AudioPeak)); if ($_ -eq 10) { $all = Get-AudioPeaks }; Start-Sleep -Milliseconds 100 }
"devices while playing: $all"
"silence peak {0:N4}, playing a 440 Hz tone: peak {1:N4}" -f $silent, $loud
"pads: " + ((Get-Pads) -join ', ')
"volumes: "; Get-AudioVolumes
"audio services: " + ((Get-Service Audiosrv, AudioEndpointBuilder | % { "$($_.Name)=$($_.Status)" }) -join ' ')
"audiodg: " + ((Get-Process audiodg -ErrorAction SilentlyContinue | % { "pid $($_.Id) session $($_.SessionId)" }) -join ', ')
