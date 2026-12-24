# Installs the portable build tools the Windows runs of toa-prepare use, into one folder, without an installer and
# without touching the system (no PATH, no registry): LLVM-MinGW (clang++, libc++, windres), CMake, Ninja and an embeddable
# Python. Run from any PowerShell (an SSH session is enough); needs network once. Idempotent: a tool already there stays.
#
#   powershell -File setup-toolchain.ps1 [-Root C:\Users\me\w\toa]
#
# Then `. .\env.ps1 -Root ROOT` (or env.cmd) puts them on PATH for that shell only. Versions are pinned here; change them here.
param([string]$Root = (Join-Path $env:USERPROFILE 'w\toa'))
$ProgressPreference = 'SilentlyContinue'; $ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force "$Root\dl" | Out-Null
function Get-Tool($Url, $Name, $Dir) {
    if (Test-Path "$Root\$Dir") { "have $Dir"; return }
    Invoke-WebRequest $Url -OutFile "$Root\dl\$Name"
    Expand-Archive "$Root\dl\$Name" -DestinationPath "$Root\$Dir" -Force
    "installed $Dir"
}
Get-Tool 'https://github.com/mstorsjo/llvm-mingw/releases/download/20261215/llvm-mingw-20261215-ucrt-x86_64.zip' llvm.zip llvm
Get-Tool 'https://github.com/Kitware/CMake/releases/download/v4.5.2/cmake-4.5.2-windows-x86_64.zip' cmake.zip cmake
Get-Tool 'https://github.com/ninja-build/ninja/releases/download/v1.13.2/ninja-win.zip' ninja.zip ninja
Get-Tool 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip' py.zip py
