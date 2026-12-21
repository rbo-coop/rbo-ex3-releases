# RBO EX3

Native macOS (Apple Silicon), Windows (x86_64), and Android (ARM64) port with HD rendering, modern/original UI toggle, gamepad support, and LAN/Online co-op multiplayer for **Ragnarok Battle Offline EX3**.

- **Latest Release:** https://github.com/rbo-coop/rbo-ex3-releases/releases/latest
- **Join an online lobby in Chrome (no download needed):** https://rbo-ex3-lobby.rbo-coop.workers.dev

## Quick Start

*(Requires your own original `RBO_Ex3.exe` and `DATA` folder. No original game files are included in this repository or its releases.)*

1. Download the latest release for your platform (macOS, Windows, or Android) from the [Releases](https://github.com/rbo-coop/rbo-ex3-releases/releases/latest) page.
2. Copy your own original `RBO_Ex3.exe` and `DATA` folder into the game directory (or import them in the built-in setup screen on first launch).
3. **Run the `RBO EX3` (`RBO_EX3`) you copied to play** — launch `RBO EX3.exe` on Windows, `RBO EX3.app` on macOS, or the **RBO EX3** app on Android.

## Building from Source

- **macOS (Apple Silicon):**
  - Native rasterizer & window/audio dylibs: `bash online/build.sh` and `outputs/Native\ Source/build-live.sh`
- **Windows (x86_64, MinGW-w64):**
  - Built automatically via [`.github/workflows/build-windows.yml`](.github/workflows/build-windows.yml) (`raster.dll`, `ex3window.dll`, `RBO EX3.exe`)
- **Android (ARM64 `arm64-v8a`):**
  - `bash android/build-android.sh` (requires Android NDK & SDK)

## Contributing / Commit Policy

This repository is public for transparency and building from source. Direct commits and pushes to `main` are restricted to repository maintainers only.
