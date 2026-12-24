#!/usr/bin/env bash
# Drives the Windows test machine from Linux (docs/platforms.md, M18-win). SSH alias in $TOA_WIN (default `win`), work folder
# `w/toa` under its home (a relative path: rsync would read `C:\...` as a host name), the repositories next to each other here.
#
#   box.sh setup                         portable toolchain on the machine (once; scripts/windows/setup-toolchain.ps1)
#   box.sh sync                          send toa-recomp, ps2recomp, tools (tracked and untracked files, not .git) and the helper scripts
#   box.sh image NAME FILE               send a game image as img/NAME (rsync, resumable; never committed)
#   box.sh prepare RELEASE IMG [ARGS]    toa-prepare img/IMG into data/RELEASE, detached (log: box.sh log prepare-RELEASE); ARGS go to toa-prepare
#   box.sh run NAME 'CMD'                a detached command line (cmd.exe syntax; %TOA% is the work folder), log and exit status as for log
#   box.sh start LABEL SCRIPT [ARGS]     run SCRIPT (a .ps1 path; %TOA% = work folder) with ARGS (one PowerShell argument line) on the physical console, a real desktop
#                                        (win-console.ps1), detached. E.g. start x '%TOA%\win\play.ps1' '-Data %TOA%\data\3ds-eu -Label x -Root %TOA% -Seconds 60'
#   box.sh log NAME [LINES]              tail of logs/NAME.log, and its exit status when done
#   box.sh get REMOTE LOCAL              copy a file or folder from the machine (relative to w/toa)
#   box.sh sh 'POWERSHELL'               run a PowerShell command (short: the SSH call has no desktop)
#
# Nothing here touches the system: no installer, PATH or registry change, no service; scheduled tasks exist only while a console run lasts.
set -euo pipefail
host="${TOA_WIN:-win}"; here="$(cd "$(dirname "$0")" && pwd)"; repo="$(cd "$here/../.." && pwd)"; work="${TOA_SRC:-$(dirname "$repo")}"
r() { ssh -o ConnectTimeout=20 "$host" "$@"; }
# a detached job: the command line (cmd.exe syntax, %TOA% = the work folder) goes over as base64
job() { r "powershell -File w\\toa\\win\\detach.ps1 -Name $1 -CommandB64 $(printf '%s' "$2" | base64 -w0)"; }
case "${1:-}" in
  setup) scp -q "$here/setup-toolchain.ps1" "$host:setup-toolchain.ps1"; r 'powershell -File setup-toolchain.ps1'; r 'Remove-Item setup-toolchain.ps1' ;;
  sync)
    for d in toa-recomp ps2recomp tools; do
      (cd "$work/$d" && git ls-files -co --exclude-standard -z | rsync -a --from0 --files-from=- -e ssh ./ "$host:w/toa/src/$d/")
    done
    rsync -a -e ssh "$here/" "$host:w/toa/win/" ;;
  image) r 'New-Item -ItemType Directory -Force w/toa/img | Out-Null'; rsync -L --partial --inplace -e ssh "$3" "$host:w/toa/img/$2" ;;
  prepare) rel="$2"; img="$3"; shift 3; extra="$*"
    job prepare-$rel "powershell -File %TOA%\\win\\prepare.ps1 -Image %TOA%\\img\\$img -Data %TOA%\\data\\$rel -Extra \"$extra\"" ;;
  run) name="$2"; shift 2; job "$name" "$*" ;;
  start) label="$2"; script="$3"; shift 3
    job "$label" "powershell -File %TOA%\\win\\win-console.ps1 -Script $script -TimeoutS 3300 -ScriptLineB64 $(printf '%s ' "$*" | base64 -w0)" ;;
  log) n="${3:-20}"; r "Get-Content w\\toa\\logs\\$2.log -Tail $n; if (Test-Path w\\toa\\logs\\$2.done) { Get-Content w\\toa\\logs\\$2.done } else { 'running' }" ;;
  get) rsync -a -e ssh "$host:w/toa/$2" "$3" ;;
  sh) r "$2" ;;
  *) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
