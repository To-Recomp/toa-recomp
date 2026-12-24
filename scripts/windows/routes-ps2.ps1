# The PS2 route per release, headless (the deterministic guest clock: the scripts are in guest seconds), from an empty memory card: new game, bedroom,
# courtyard, the first save point, save into slot 1 (config\ps2-input\), then a second process on the same card: title, Continue, Load.
# Screenshots are the runner's (--screenshot). Run through win-console.ps1 or from a plain shell (box.sh run): no window is needed.
#
#   routes-ps2.ps1 -Releases ps2-us,ps2-undub,ps2-jp [-Root ROOT] [-ContinueOnly]
param([string[]]$Releases = @('ps2-us'), [string]$Root = (Join-Path $env:USERPROFILE 'w\toa'), [switch]$ContinueOnly)
$ErrorActionPreference = 'Stop'
$Releases = @($Releases | % { $_ -split ',' })   # -File passes "a,b" as one string
$in = Join-Path $Root 'config\ps2-input'
foreach ($rel in $Releases) {
    $data = Join-Path $Root "data\$rel"
    $jp = if ($rel -eq 'ps2-jp') { '-jp' } else { '' }
    $card = Join-Path $data 'saves\card0.ps2'
    $o = Join-Path $Root "out\$rel-save"; $c = Join-Path $Root "out\$rel-continue"
    New-Item -ItemType Directory -Force $o, $c | Out-Null
    Remove-Item "$o\*.png", "$c\*.png" -ErrorAction SilentlyContinue
    if (-not $ContinueOnly) {
        Remove-Item $card -ErrorAction SilentlyContinue
        $scripts = ("new-game$jp", 'walk', "to-save-point$jp", "save$jp" | % { "--script `"$in\$_.txt`"" }) -join ' '
        & (Join-Path $PSScriptRoot 'play.ps1') -Data $data -Label "$rel-save" -Root $Root -Seconds 14400 -ShotEvery 600 -StopAfterFile "$o\saved.png" `
            -RunArgs "--headless $scripts --screenshot 60 `"$o\movie.png`" --screenshot 400 `"$o\courtyard.png`" --screenshot 750 `"$o\save-point.png`" --screenshot 845 `"$o\saved.png`" --timeout 14000"
    }
    "card: $((Get-Item $card).Length) bytes"
    & (Join-Path $PSScriptRoot 'play.ps1') -Data $data -Label "$rel-continue" -Root $Root -Seconds 5400 -ShotEvery 300 -StopAfterFile "$c\loaded.png" `
        -RunArgs "--headless --script `"$in\continue$jp.txt`" --screenshot 100 `"$c\load-list.png`" --screenshot 150 `"$c\loaded.png`" --timeout 5000"
}
