# The test suites of ps2recomp (CMake + Ninja + LLVM-MinGW, ctest) and of toa-recomp (pytest) on this Windows machine, the merge gate of docs/platforms.md.
#
#   powershell -File check.ps1 [-Root ROOT] [-Jobs 4] [-Fresh]
#
# ROOT defaults to %USERPROFILE%\w\toa; the repositories are in ROOT\src (what box.sh sync sends). The build folder is ROOT\b-ps2check (kept between runs
# so that only what changed is rebuilt; -Fresh deletes it). Exit code: 0 when both suites pass. Output ends with the ctest and pytest summary lines.
param([string]$Root = (Join-Path $env:USERPROFILE 'w\toa'), [int]$Jobs = 4, [switch]$Fresh)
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
Write-Output "check: ctest exit $ctest, pytest exit $py"
if ($ctest -or $py) { exit 1 }
