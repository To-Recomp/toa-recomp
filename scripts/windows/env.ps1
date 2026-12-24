# Puts the portable tools of setup-toolchain.ps1 on PATH for this PowerShell only: `. .\env.ps1 [-Root DIR]`.
# The folders inside the zip files have a version in their name (llvm-mingw-..., cmake-...), found here by their content.
param([string]$Root = (Join-Path $env:USERPROFILE 'w\toa'))
$bins = @()
foreach ($rel in @('llvm', 'cmake', 'ninja', 'py')) {
    $d = Join-Path $Root $rel
    $exe = Get-ChildItem $d -Recurse -Include clang++.exe, cmake.exe, ninja.exe, python.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($exe) { $bins += $exe.DirectoryName }
}
$env:PATH = ($bins -join ';') + ';' + $env:PATH
