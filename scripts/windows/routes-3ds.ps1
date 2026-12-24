# The 3DS route on the real desktop, per release: new game, bedroom, terrace, hall, save in slot 1 of an empty save folder (frame-timed scripts of
# config\3ds-input\), then a second process on the same folder: title, Continue, Load. Screenshots are the runner's own (--window-screenshot) plus the
# desktop's (play.ps1). Run through win-console.ps1 (box.sh start).
#
#   routes-3ds.ps1 -Releases 3ds-us,3ds-eu,3ds-jp [-Root ROOT] [-ContinueOnly]   (-ContinueOnly: the saves folder is kept, only the second process runs)
param([string[]]$Releases = @('3ds-us'), [string]$Root = (Join-Path $env:USERPROFILE 'w\toa'), [switch]$ContinueOnly)
$ErrorActionPreference = 'Stop'
$Releases = @($Releases | % { $_ -split ',' })   # -File passes "a,b" as one string
$in = Join-Path $Root 'config\3ds-input'
foreach ($rel in $Releases) {
    $data = Join-Path $Root "data\$rel"
    $saves = Join-Path $data 'saves'
    if (-not $ContinueOnly) { Remove-Item $saves -Recurse -Force -ErrorAction SilentlyContinue }
    $o = Join-Path $Root "out\$rel-save"; $c = Join-Path $Root "out\$rel-continue"
    New-Item -ItemType Directory -Force $o, $c | Out-Null
    Remove-Item "$c\*.png" -ErrorAction SilentlyContinue   # the stop-file of an older run must not end this one
    if (-not $ContinueOnly) { Remove-Item "$o\*.png" -ErrorAction SilentlyContinue }
    $scripts = ('new-game', 'leave-bedroom', 'to-save-point', 'save' | % { "--script `"$in\$_.txt`"" }) -join ' '
    if (-not $ContinueOnly) {
    & (Join-Path $PSScriptRoot 'play.ps1') -Data $data -Label "$rel-save" -Root $Root -Seconds 2400 -ShotEvery 120 -StopAfterFile "$o\saved.png" `
        -RunArgs "$scripts --window-screenshot 3500f `"$o\title.png`" --window-screenshot 18000f `"$o\bedroom.png`" --window-screenshot 65500f `"$o\hall.png`" --window-screenshot 67000f `"$o\hall-2.png`" --window-screenshot 68500f `"$o\hall-3.png`" --window-screenshot 71500f `"$o\saved.png`""
    }
    "files in saves:"; Get-ChildItem $saves -Recurse | % { '  ' + $_.FullName.Substring($saves.Length) + ' ' + $_.Length }
    & (Join-Path $PSScriptRoot 'play.ps1') -Data $data -Label "$rel-continue" -Root $Root -Seconds 900 -ShotEvery 60 -StopAfterFile "$c\loaded.png" `
        -RunArgs "--script `"$in\continue.txt`" --window-screenshot 5500f `"$c\load-list.png`" --window-screenshot 13000f `"$c\loaded.png`""
}
