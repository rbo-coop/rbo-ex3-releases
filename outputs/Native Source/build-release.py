"""Package RBO EX3 release zips and manifest.json for GitHub Releases."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

COMMON_PATHS = (
    "VERSION",
    "online",
    "recomp",
    "outputs/Native Source",
    "outputs/RBO_Ex3.exe.imports.json",
    "outputs/RBO_Ex3J.exe.imports.json",
    "outputs/Auto-Update Guide.md",
    "outputs/EX3 Online Guide.md",
    "outputs/EX3 LAN Guide.md",
    "outputs/How to play.md",
)
MAC_ONLY_PATHS = (
    "outputs/RBO EX3 Live.app",
    "outputs/EX3 LAN.app",
    "outputs/EX3 LAN.command",
    "outputs/Update RBO EX3.command",
    "outputs/Setup Online Lobbies.command",
)
WIN_ONLY_PATHS = (
    "outputs/Launch RBO EX3 (Windows).bat",
    "outputs/Setup RBO EX3 (Windows).bat",
)
WIN_RUNTIME_DLLS = (
    "RBO EX3.exe",
    "work/ex3_native.dll",
    "work/raster.dll",
    "work/ex3window.dll",
    "work/lan60/ex3window.dll",
)
MAC_RUNTIME_DYLIBS = (
    "work/ex3_native.dylib",
    "work/raster.dylib",
    "work/ex3window.dylib",
    "work/math.dylib",
    "work/lan60/ex3window.dylib",
    "work/lan60/mapped.dylib",
    "work/lan60/motion.dylib",
)

# Relative work/ translation suffixes and directories safe to include in a release.
WORK_INCLUDE_SUFFIXES = (".EN.bgra", ".EN.fob")
WORK_INCLUDE_DIRS = ("work/lan60/portraits",)

EXCLUDE_PREFIXES = (
    "update.json",
    "modifiers.ini",
    "online/ice.json",
    "online/turn.json",
    "online/lobby.json",
    "work/lan60/create_room.json",
    "work/lan60/relay_hosts",
    "work/lan60/relay_key",
    "work/lan60/relay_key.pub",
    "work/lan60/relay_ask.cmd",
    "work/lan60/relay_ask.sh",
    "work/lan60/cloudflared",
    "work/lan60/cloudflared.exe",
    "dist",
    "recomp/gen",
    "work/characters",
    "work/stage-clears",
    "work/savedata",
    "work/lan",
    "work/lanenv",
    "work/ui-verify",
    "work/live-session.log",
    "work/lan60/session.log",
    "work/window_state.cfg",
    "outputs/Ragnarok Battle Offline.app",
    "outputs/EX3 Pre-HD.o7NyKo",
)
EXCLUDE_NAMES = {".DS_Store", "__pycache__", "Ex3.pseudo.c", "Handlers.pseudo.c"}


def excluded(rel_posix: str, parts: tuple[str, ...]) -> bool:
    if any(p in EXCLUDE_NAMES for p in parts) or rel_posix.endswith(".pyc"):
        return True
    for prefix in EXCLUDE_PREFIXES:
        if rel_posix == prefix or rel_posix.startswith(prefix + "/"):
            return True
    return False


def add_file(zf: zipfile.ZipFile, path: Path, rel_posix: str) -> None:
    st = path.stat()
    info = zipfile.ZipInfo.from_file(path, rel_posix)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = (st.st_mode & 0xFFFF) << 16
    with path.open("rb") as f:
        data = f.read()
    if rel_posix.endswith(".imports.json"):
        import re as _re
        data = _re.sub(rb'"path"\s*:\s*"[^"]*/([^"/]+)"', rb'"path": "\1"', data)
    zf.writestr(info, data)


def build_zip(out_zip: Path, include_mac_binaries: bool) -> str:
    added: set[str] = set()
    roots = COMMON_PATHS + (MAC_ONLY_PATHS if include_mac_binaries else WIN_ONLY_PATHS)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for rel in roots:
            p = ROOT / rel
            if not p.exists():
                continue
            if p.is_file():
                add_file(zf, p, rel)
                added.add(rel)
                continue
            for f in sorted(p.rglob("*")):
                if not f.is_file() or f.is_symlink():
                    continue
                if not include_mac_binaries and f.suffix == ".dylib":
                    continue
                r = f.relative_to(ROOT).as_posix()
                if r in added or excluded(r, f.relative_to(ROOT).parts):
                    continue
                arc = "RBO EX3.app" + r[len("outputs/RBO EX3 Live.app"):] if r.startswith("outputs/RBO EX3 Live.app/") else r
                add_file(zf, f, arc)
                added.add(r)

        if include_mac_binaries:
            for drel in MAC_RUNTIME_DYLIBS:
                f = ROOT / drel
                if f.is_file() and drel not in added:
                    add_file(zf, f, drel)
                    added.add(drel)
        else:
            for drel in WIN_RUNTIME_DLLS:
                f = ROOT / drel
                if f.is_file() and drel not in added:
                    add_file(zf, f, drel)
                    added.add(drel)

        work = ROOT / "work"
        if work.is_dir():
            for f in sorted(work.iterdir()):
                if not f.is_file():
                    continue
                if not any(f.name.endswith(sfx) for sfx in WORK_INCLUDE_SUFFIXES):
                    continue
                r = f.relative_to(ROOT).as_posix()
                if r not in added:
                    add_file(zf, f, r)
                    added.add(r)
            for drel in WORK_INCLUDE_DIRS:
                d = ROOT / drel
                if not d.is_dir():
                    continue
                for f in sorted(d.rglob("*")):
                    if not f.is_file():
                        continue
                    r = f.relative_to(ROOT).as_posix()
                    if r in added or excluded(r, f.relative_to(ROOT).parts):
                        continue
                    add_file(zf, f, r)
                    added.add(r)

    h = hashlib.sha256()
    with out_zip.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 256), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def main() -> int:
    parser = argparse.ArgumentParser(description="Build GitHub Release zips and manifest.json")
    parser.add_argument("--version", required=True, help="Release version, e.g. 1.0.1")
    parser.add_argument("--repo", required=True, help="GitHub repo, e.g. owner/rbo-ex3")
    parser.add_argument("--notes", default="", help="Short release notes shown in update dialog")
    parser.add_argument("--out", default="dist", help="Output directory (relative to root)")
    parser.add_argument("--platforms", nargs="+", default=["mac", "windows"], choices=["mac", "windows", "android"])
    parser.add_argument("--android-apk", default="", help="Optional path to prebuilt Android APK to include in manifest.json")
    args = parser.parse_args()

    out_dir = (ROOT / args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ver = args.version.lstrip("vV")
    tag = f"v{ver}"
    (ROOT / "VERSION").write_text(ver + "\n", encoding="utf-8")

    def sha256_file(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 256), b""):
                h.update(chunk)
        return h.hexdigest().lower()

    platforms: dict[str, dict[str, str]] = {}
    for plat in args.platforms:
        if plat == "android":
            name = f"rbo-ex3-{ver}-android.apk"
            dest = out_dir / name
            if args.android_apk:
                src_apk = Path(args.android_apk).resolve()
                if src_apk != dest:
                    dest.write_bytes(src_apk.read_bytes())
            elif not dest.is_file():
                import subprocess
                subprocess.run([str(ROOT / "android" / "build-android.sh")], check=True, cwd=str(ROOT))
            if not dest.is_file():
                raise FileNotFoundError(f"Expected Android APK at {dest}")
            digest = sha256_file(dest)
            size_mb = dest.stat().st_size / (1024 * 1024)
            url = f"https://github.com/{args.repo}/releases/download/{tag}/{name}"
            platforms["android"] = {"url": url, "sha256": digest}
            print(f"Included {name} ({size_mb:.2f} MiB) sha256={digest}")
            continue
        name = f"rbo-ex3-{ver}-{plat}.zip"
        dest = out_dir / name
        digest = build_zip(dest, include_mac_binaries=(plat == "mac"))
        size_mb = dest.stat().st_size / (1024 * 1024)
        url = f"https://github.com/{args.repo}/releases/download/{tag}/{name}"
        platforms[plat] = {"url": url, "sha256": digest}
        print(f"Built {name} ({size_mb:.2f} MiB) sha256={digest}")

    if "android" not in platforms:
        auto_apk = Path(args.android_apk).resolve() if args.android_apk else (out_dir / f"rbo-ex3-{ver}-android.apk")
        if auto_apk.is_file():
            name = f"rbo-ex3-{ver}-android.apk"
            dest = out_dir / name
            if auto_apk != dest:
                dest.write_bytes(auto_apk.read_bytes())
            digest = sha256_file(dest)
            size_mb = dest.stat().st_size / (1024 * 1024)
            url = f"https://github.com/{args.repo}/releases/download/{tag}/{name}"
            platforms["android"] = {"url": url, "sha256": digest}
            print(f"Included {name} ({size_mb:.2f} MiB) sha256={digest}")

    manifest = {
        "version": args.version.lstrip("vV"),
        "notes": args.notes,
        "platforms": platforms,
    }
    mpath = out_dir / "manifest.json"
    mpath.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {mpath}")
    print(f"Upload all files in {out_dir} to GitHub Release tag {tag}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
