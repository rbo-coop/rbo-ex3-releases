set -eu
cd "$(dirname "$0")"
clang -O3 -arch arm64 -dynamiclib -I../../work/cpu/unicorn/include EX3Math.c ../../work/cpu/unicorn/lib/libunicorn.2.dylib -Wl,-rpath,@loader_path/cpu/unicorn/lib -o ../../work/math.dylib
