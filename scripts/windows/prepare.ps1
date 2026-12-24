# toa-prepare on this Windows machine with the portable tools of setup-toolchain.ps1 (clang++ from LLVM-MinGW, Ninja, CMake).
#
#   powershell -File prepare.ps1 -Image IMG -Data DIR [-Root ROOT] [-Jobs 6] [-Src ROOT\src] [-Extra '--resume']
#
# ROOT defaults to %USERPROFILE%\w\toa; the repositories (toa-recomp, ps2recomp, tools) are in ROOT\src (what
# scripts/windows/sync.sh sends). Exit code and output are toa-prepare's. The SDL source is fetched on the first run (--sdl fetch).
param([Parameter(Mandatory)][string]$Image, [Parameter(Mandatory)][string]$Data, [string]$Root = (Join-Path $env:USERPROFILE 'w\toa'),
      [int]$Jobs = 6, [string]$Extra = '', [string]$Release = '')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'env.ps1') -Root $Root
$env:CXX = ''
$prep = Join-Path $Root 'src\toa-recomp\packaging\toa-prepare'
$a = @($prep, $Image, '--data', $Data, '--sdl', 'fetch', '--cxx', 'clang++', '--jobs', $Jobs)
if ($Release) { $a += @('--release', $Release) }
if ($Extra) { $a += $Extra.Split(' ') }
& python @a
exit $LASTEXITCODE
