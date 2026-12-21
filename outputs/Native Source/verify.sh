#!/bin/bash
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
swiftc -module-cache-path "${TMPDIR:-/tmp}/rbo-modules" StageReader.swift Waves.swift ScriptVM.swift Verify.swift -o "$tmp/check"
"$tmp/check" "${1:-$HOME/Downloads/RAGNAROK BATTLE OFFLINE/DATA/Script}" "${2:-SetLoadCharaList}"
