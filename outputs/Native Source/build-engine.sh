#!/bin/bash
set -eu
cd "$(dirname "$0")"
out="../RBO EX3 Native.app/Contents"
mkdir -p "$out/MacOS" "$out/Resources/DATA"
if [ ! -e "$out/Resources/DATA/Ex3Disc.pac" ]; then
  base="${1:-$HOME/Downloads/RAGNAROK BATTLE OFFLINE/DATA}"
  cp -cR "$base"/*.[pP][aA][cC] "$base"/{CG,Script,Chara} "$out/Resources/DATA/"
fi
sed 's/local.rbo.native/local.rbo.ex3native/;s/RBO Native/RBO EX3 Native/' Info.plist > "$out/Info.plist"
swiftc -O -module-cache-path "${RBO_CACHE:-$TMPDIR/rbo-modules}" StageReader.swift Assets.swift Campaign.swift Waves.swift ScriptVM.swift Engine/*.swift -o "$out/MacOS/RBO"
codesign --force -s - "../RBO EX3 Native.app"
