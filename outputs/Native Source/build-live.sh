#!/bin/bash
set -eu
cd "$(dirname "$0")"
bash build-math.sh
app="../RBO EX3 Live.app"
mkdir -p "$app/Contents/MacOS"
clang -arch arm64 -O3 -dynamiclib EX3Raster.c -o ../../work/raster.dylib
clang -arch arm64 -O2 -fobjc-arc -framework Cocoa -framework AudioToolbox -framework GameController -framework Metal -framework QuartzCore -dynamiclib EX3Window.m -o ../../work/ex3window.dylib
sed 's/local.rbo.native/local.rbo.ex3live/;s/RBO Native/RBO EX3 Live/' Info.plist > "$app/Contents/Info.plist"
cat >"$app/Contents/MacOS/RBO" <<'RUN'
#!/bin/bash
set -eu
cd "$(dirname "$0")/../../../.."
export PYTHONPATH="$PWD/work/cpu"
export EX3_LIVE=play
unset PYTHONOPTIMIZE
exec >work/live-session.log 2>&1
while true; do
 result=0
 /opt/homebrew/bin/python3 -u 'outputs/Native Source/ex3host.py' || result=$?
 if [[ $result != 73 ]]; then exit "$result"; fi
done
RUN
chmod +x "$app/Contents/MacOS/RBO"
codesign --force -s - "$app"
codesign --verify --strict "$app"
