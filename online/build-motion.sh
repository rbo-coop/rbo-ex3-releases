#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
clang -O3 -arch arm64 -ffp-contract=off -dynamiclib -Iwork/cpu/unicorn/include online/motion.c work/cpu/unicorn/lib/libunicorn.2.dylib -Wl,-rpath,@loader_path/../cpu/unicorn/lib -o work/lan60/motion.next.dylib
mv work/lan60/motion.next.dylib work/lan60/motion.dylib
