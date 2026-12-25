# The test suites of ps2recomp (CMake + Ninja + LLVM-MinGW, ctest) and of toa-recomp (pytest) on this Windows machine, the merge gate of docs/platforms.md.
#
#   powershell -File check.ps1 [-Root ROOT] [-Jobs 4] [-Fresh] [-Arm11]
#
# ROOT defaults to %USERPROFILE%\w\toa; the repositories are in ROOT\src (what box.sh sync sends). The build folder is ROOT\b-ps2check (kept between runs
# so that only what changed is rebuilt; -Fresh deletes it). With -Arm11 the ctest suite of tools\arm11 (the 3DS runtime, build folder ROOT\b-arm11check) runs too.
# Exit code: 0 when every suite passes. Output ends with the ctest and pytest summary lines.
param([string]$Root = (Join-Path $env:USERPROFILE 'w\toa'), [int]$Jobs = 4, [switch]$Fresh, [switch]$Arm11)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'env.ps1') -Root $Root
$env:CXX = ''
$src = Join-Path $Root 'src'
$build = Join-Path $Root 'b-ps2check'
if ($Fresh -and (Test-Path $build)) { Remove-Item -Recurse -Force $build }
& cmake -S (Join-Path $src 'ps2recomp') -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ -DPS2RT_FETCH_SDL=ON
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& cmake --build $build -j $Jobs
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Push-Location $build
& ctest -j $Jobs --timeout 900 --output-on-failure
$ctest = $LASTEXITCODE
Pop-Location
Push-Location (Join-Path $src 'toa-recomp')
& python -m pytest -q tests
$py = $LASTEXITCODE
Pop-Location
$arm = 0
if ($Arm11) {
    $abuild = Join-Path $Root 'b-arm11check'
    if ($Fresh -and (Test-Path $abuild)) { Remove-Item -Recurse -Force $abuild }
    & cmake -S (Join-Path $src 'tools\arm11') -B $abuild -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ -DARM11_BUILD_TESTS=ON -DARM11_FETCH_SDL=ON
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    & cmake --build $abuild -j $Jobs
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    Push-Location $abuild
    & ctest -j $Jobs --timeout 900 --output-on-failure
    $arm = $LASTEXITCODE
    Pop-Location
    Write-Output "check: arm11 ctest exit $arm"
}
Write-Output "check: ctest exit $ctest, pytest exit $py"
if ($ctest -or $py -or $arm) { exit 1 }
