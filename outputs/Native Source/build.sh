#!/bin/bash
set -eu
cd "$(dirname "$0")"
out="../RBO Native.app/Contents"
mkdir -p "$out/MacOS" "$out/Resources"
cp Info.plist "$out/"
swiftc -O -target arm64-apple-macosx13.0 -module-cache-path "${TMPDIR:-/tmp}/rbo-modules" main.swift -o "$out/MacOS/RBO"
"$out/MacOS/RBO" --pack "${1:-$HOME/Downloads/RAGNAROK BATTLE OFFLINE/DATA}"
codesign --force -s - "../RBO Native.app"
