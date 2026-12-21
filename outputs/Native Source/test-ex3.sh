#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
bash 'outputs/Native Source/build-math.sh'
export PYTHONPATH="$PWD/work/cpu"
unset PYTHONOPTIMIZE
clang -arch arm64 -O2 -dynamiclib 'outputs/Native Source/EX3Raster.c' -o work/raster.dylib
/opt/homebrew/bin/python3 -u 'outputs/Native Source/ex3host.py'
