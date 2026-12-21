#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
PYTHONPATH=work/cpu /opt/homebrew/bin/python3 -u recomp/lift.py
mkdir -p work/recomp_obj
rm -f work/recomp_obj/*.o
echo "Compiling $(ls recomp/gen/*.c | wc -l | tr -d ' ') chunks + runtime in parallel..."
srcs=(recomp/runtime.c recomp/gen/dispatch.c recomp/gen/chunk_*.c)
printf '%s\n' "${srcs[@]}" | xargs -P 8 -I{} sh -c '
  f="$1"
  base="$(basename "$f" .c)"
  clang -arch arm64 -O3 -mcpu=native -flto=thin -Wno-unused-label -Wno-unused-variable -Wno-parentheses-equality -Irecomp -c "$f" -o "work/recomp_obj/${base}.o"
' _ {}
clang -arch arm64 -O3 -mcpu=native -flto=thin -dynamiclib work/recomp_obj/*.o -lm -o work/ex3_native.dylib
ls -lh work/ex3_native.dylib
