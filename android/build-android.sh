#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

VERSION="$(tr -d '[:space:]' < VERSION)"
export JAVA_HOME="${JAVA_HOME:-/Library/Java/JavaVirtualMachines/jdk-17.jdk/Contents/Home}"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
export ANDROID_SDK_ROOT="$ANDROID_HOME"

NDK_DIR="${ANDROID_NDK_HOME:-$(ls -d "$ANDROID_HOME"/ndk/* 2>/dev/null | sort -V | tail -n 1)}"
if [ -z "$NDK_DIR" ] || [ ! -d "$NDK_DIR" ]; then
  echo "ERROR: Android NDK not found under $ANDROID_HOME/ndk" >&2
  exit 1
fi

HOST_TAG="darwin-x86_64"
[ "$(uname -s)" = "Linux" ] && HOST_TAG="linux-x86_64"
CC="$NDK_DIR/toolchains/llvm/prebuilt/$HOST_TAG/bin/aarch64-linux-android26-clang"

mkdir -p work/android_arm64 work/android_obj dist
echo "==> Compiling Android ARM64 native libraries..."
"$CC" -O3 -ffast-math -fPIC -shared -Wl,-z,max-page-size=16384 -Wall -Wno-unused-parameter \
  "outputs/Native Source/EX3Raster.c" -lm -o work/android_arm64/libraster.so
"$CC" -O3 -fPIC -shared -Wl,-z,max-page-size=16384 -Wall -Wextra -Wno-unused-parameter \
  "outputs/Native Source/EX3WindowAndroid.c" -landroid -laaudio -llog -lm -o work/android_arm64/libex3window.so

if [ ! -f work/android_arm64/libex3_native.so ] || [ recomp/runtime.c -nt work/android_arm64/libex3_native.so ]; then
  if [ -d recomp/gen ] && ls recomp/gen/chunk_*.c >/dev/null 2>&1; then
    echo "==> Compiling libex3_native.so (arm64-v8a)..."
    rm -f work/android_obj/*.o
    srcs=(recomp/runtime.c recomp/gen/dispatch.c recomp/gen/chunk_*.c)
    printf '%s\n' "${srcs[@]}" | xargs -P 8 -I{} sh -c '
      CC="'"$CC"'"
      f="$1"
      base="$(basename "$f" .c)"
      "$CC" -O3 -fPIC -Wno-unused-label -Wno-unused-variable -Wno-parentheses-equality -Irecomp -c "$f" -o "work/android_obj/${base}.o"
    ' _ {}
    "$CC" -O3 -shared -Wl,-z,max-page-size=16384 work/android_obj/*.o -lm -o work/android_arm64/libex3_native.so
  else
    echo "ERROR: work/android_arm64/libex3_native.so missing and recomp/gen/*.c not present." >&2
    exit 1
  fi
fi

# Generate persistent local release signing keystore (gitignored) so APK updates keep the same signature
if [ ! -f android/release.jks ]; then
  echo "==> Creating Android release signing keystore (android/release.jks)..."
  "$JAVA_HOME/bin/keytool" -genkeypair -v \
    -keystore android/release.jks \
    -storepass "${RBO_ANDROID_STORE_PASS:-rboex3release}" \
    -keypass "${RBO_ANDROID_KEY_PASS:-rboex3release}" \
    -alias "${RBO_ANDROID_KEY_ALIAS:-rboex3}" \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=RBO EX3, OU=Community, O=rbo-coop, L=Prontera, C=US"
fi

echo "sdk.dir=$ANDROID_HOME" > android/local.properties

# Ensure Gradle 8.7 distribution is available
GRADLE_BIN=""
if [ -x android/gradlew ]; then
  GRADLE_BIN="./gradlew"
else
  GRADLE_DIST="$HOME/.gradle/rbo-gradle-8.7/gradle-8.7/bin/gradle"
  if [ ! -x "$GRADLE_DIST" ]; then
    echo "==> Downloading Gradle 8.7..."
    mkdir -p "$HOME/.gradle/rbo-gradle-8.7"
    curl -fsSL https://services.gradle.org/distributions/gradle-8.7-bin.zip -o /tmp/gradle-8.7-bin.zip
    unzip -q -o /tmp/gradle-8.7-bin.zip -d "$HOME/.gradle/rbo-gradle-8.7"
    rm -f /tmp/gradle-8.7-bin.zip
  fi
  GRADLE_BIN="$GRADLE_DIST"
fi

echo "==> Building RBO EX3 v${VERSION} Android Release APK..."
(cd android && "$GRADLE_BIN" --no-daemon assembleRelease)

APK_SRC="android/app/build/outputs/apk/release/app-release.apk"
APK_DST="dist/rbo-ex3-${VERSION}-android.apk"
cp "$APK_SRC" "$APK_DST"
ls -lh "$APK_DST"
shasum -a 256 "$APK_DST"
