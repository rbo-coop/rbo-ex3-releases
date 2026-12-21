# Auto-Update Guide (macOS & Windows)

Updates are distributed through **GitHub Releases** and verified with **SHA-256** checksums before anything is installed. Players are prompted before downloading, and user saves are always preserved (`work/characters`, `work/stage-clears`, `work/savedata`, `work/lan`, `update.json`, and `outputs/Ragnarok Battle Offline.app`).

> **Note for Windows guests:** Friends joining a Mac host in Chrome always get the latest web client automatically (`Cache-Control: no-store`) with no download needed. The Windows updater script (`Launch RBO EX3 (Windows).bat`) is ready for standalone Windows bundles/launchers once you upload a `windows` release zip.

## 1. One-time setup

Edit `update.json` in the project root and set your GitHub repository:

```json
{
  "repo": "your-username/your-repo",
  "auto_check": true,
  "timeout_seconds": 6
}
```

(While `repo` is empty, the updater skips checks immediately with no popup.)

## 2. Publishing a release

Run from the project root:

```bash
python3 "outputs/Native Source/build-release.py" \
  --version 1.0.1 \
  --repo your-username/your-repo \
  --notes "Added online chat, FPS counter, and 120 FPS HD."
```

This creates `dist/rbo-ex3-1.0.1-mac.zip`, `dist/rbo-ex3-1.0.1-windows.zip`, and `dist/manifest.json` (and updates `VERSION`).

Create a GitHub Release tagged **`v1.0.1`** and upload all three files from `dist/`.

## 3. How players update

- **macOS:** Launching **RBO EX3 Live.app** checks automatically on startup and prompts before updating (then re-signs the app and relaunches). Players can also double-click **Update RBO EX3.command** to check manually.
- **Windows:** Running **Launch RBO EX3 (Windows).bat** checks automatically, prompts with a Windows dialog, applies the update via a temporary detached `.bat` helper (avoiding locked-file errors), and relaunches.
