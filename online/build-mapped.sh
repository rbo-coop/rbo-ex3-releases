#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
clang -O3 -arch arm64 -ffp-contract=off -dynamiclib -Iwork/cpu/unicorn/include -I"outputs/Native Source" online/mapped.c work/cpu/unicorn/lib/libunicorn.2.dylib -Wl,-rpath,@loader_path/../cpu/unicorn/lib -o work/lan60/mapped.next.dylib
mv work/lan60/mapped.next.dylib work/lan60/mapped.dylib
