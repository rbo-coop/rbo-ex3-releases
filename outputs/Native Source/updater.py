"""Cross-platform (macOS & Windows) auto-updater backed by GitHub Releases.

Exit codes:
  0  - up to date, disabled, skipped, or offline (continue launching normally)
  42 - update applied on macOS/POSIX (caller should re-exec itself)
  43 - deferred Windows updater launched (caller should exit immediately)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION_FILE = ROOT / "VERSION"
CONFIG_FILE = ROOT / "update.json"
USER_AGENT = "RBO-EX3-Updater/1.0"

# Paths (relative to ROOT, POSIX style) that are never overwritten or deleted during an update.
PRESERVE_PREFIXES = (
    "update.json",
    "work/characters",
    "work/stage-clears",
    "work/savedata",
    "work/lan",
    "work/lanenv",
    "work/live-session.log",
    "work/lan60/session.log",
    "work/ui-verify",
    "outputs/Ragnarok Battle Offline.app",
    "outputs/EX3 Pre-HD.o7NyKo",
)


def is_windows() -> bool:
    return sys.platform.startswith("win")


def is_macos() -> bool:
    return sys.platform == "darwin"


def platform_key() -> str:
    if is_macos():
        return "mac"
    if is_windows():
        return "windows"
    return platform.system().lower()


def parse_version(raw: str) -> tuple[int, ...]:
    cleaned = raw.strip().lstrip("vV")
    parts = []
    for token in cleaned.split("."):
        digits = "".join(ch for ch in token if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts or [0])


def read_local_version(root: Path = ROOT) -> str:
    vf = root / "VERSION"
    return vf.read_text(encoding="utf-8").strip() if vf.is_file() else "0.0.0"


DEFAULT_REPO = "rbo-coop/rbo-ex3-releases"

def load_config(root: Path = ROOT) -> dict:
    cf = root / "update.json"
    if not cf.is_file():
        return {"repo": DEFAULT_REPO, "auto_check": True, "timeout_seconds": 6}
    try:
        data = json.loads(cf.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def is_preserved(rel_posix: str) -> bool:
    rel = rel_posix.strip("/")
    for prefix in PRESERVE_PREFIXES:
        if rel == prefix or rel.startswith(prefix + "/"):
            return True
    return False


def http_get(url: str, timeout: float, accept: str | None = None, token: str | None = None) -> bytes:
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def http_download(url: str, dest: Path, timeout: float, token: str | None = None, accept: str | None = None) -> None:
    headers = {"User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=max(timeout, 60.0)) as resp, dest.open("wb") as out:
        shutil.copyfileobj(resp, out, 1024 * 256)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 256), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def fetch_manifest(repo: str, timeout: float, manifest_url: str | None = None, token: str | None = None) -> dict:
    if manifest_url:
        return json.loads(http_get(manifest_url, timeout, token=token).decode("utf-8"))
    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    release = json.loads(
        http_get(api_url, timeout, accept="application/vnd.github+json", token=token).decode("utf-8")
    )
    assets = release.get("assets") or []
    asset = next((a for a in assets if a.get("name") == "manifest.json"), None)
    if not asset:
        raise ValueError("Latest GitHub release is missing manifest.json asset")
    dl_url = asset["url"] if (token and asset.get("url")) else asset.get("browser_download_url")
    if not dl_url:
        raise ValueError("manifest.json asset has no download URL")
    dl_accept = "application/octet-stream" if (token and asset.get("url")) else None
    manifest = json.loads(http_get(dl_url, timeout, accept=dl_accept, token=token).decode("utf-8"))
    if token:
        manifest["_api_assets"] = {a.get("name"): a.get("url") for a in assets if a.get("name") and a.get("url")}
    if "notes" not in manifest and release.get("body"):
        manifest["notes"] = str(release["body"]).strip()[:400]
    return manifest


def _ps_quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def prompt_yes_no(title: str, message: str) -> bool:
    if is_macos():
        script = (
            "on run argv\n"
            "  set r to display dialog (item 2 of argv) with title (item 1 of argv) "
            'buttons {"Later", "Update Now"} default button "Update Now"\n'
            "  return button returned of r\n"
            "end run\n"
        )
        try:
            res = subprocess.run(
                ["osascript", "-e", script, title, message],
                capture_output=True,
                text=True,
            )
            return res.returncode == 0 and res.stdout.strip() == "Update Now"
        except Exception:
            pass
    elif is_windows():
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            f"$r = [System.Windows.Forms.MessageBox]::Show({_ps_quote(message)}, {_ps_quote(title)}, 'YesNo', 'Information'); "
            "if ($r -eq 'Yes') { exit 0 } else { exit 1 }"
        )
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True,
                text=True,
            )
            return res.returncode == 0
        except Exception:
            pass
    if sys.stdin.isatty():
        try:
            ans = input(f"{title}: {message}\nUpdate now? [y/N] ").strip().lower()
            return ans in ("y", "yes")
        except EOFError:
            return False
    return False


def notify(title: str, message: str) -> None:
    print(f"[updater] {title}: {message}", flush=True)
    if is_macos():
        script = (
            "on run argv\n"
            '  display dialog (item 2 of argv) with title (item 1 of argv) buttons {"OK"} default button "OK"\n'
            "end run\n"
        )
        subprocess.run(["osascript", "-e", script, title, message], capture_output=True)
    elif is_windows():
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            f"[void][System.Windows.Forms.MessageBox]::Show({_ps_quote(message)}, {_ps_quote(title)}, 'OK', 'Information')"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)


def safe_extract(archive: Path, dest: Path) -> list[str]:
    extracted: list[str] = []
    dest_resolved = dest.resolve()
    with zipfile.ZipFile(archive, "r") as zf:
        for info in zf.infolist():
            name = info.filename.replace("\\", "/")
            if not name or name.startswith("/") or ".." in Path(name).parts:
                raise ValueError(f"Unsafe path in update archive: {info.filename}")
            if is_preserved(name):
                continue
            target = (dest / name).resolve()
            if dest_resolved not in target.parents and target != dest_resolved:
                raise ValueError(f"Zip slip blocked: {info.filename}")
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 256)
            mode = (info.external_attr >> 16) & 0o777
            if mode and not is_windows():
                os.chmod(target, mode)
            extracted.append(name)
    return extracted


def apply_posix(staging: Path, root: Path, new_version: str) -> None:
    for src in sorted(staging.rglob("*")):
        rel = src.relative_to(staging).as_posix()
        if is_preserved(rel):
            continue
        dst = root / rel
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(dst.name + ".updating")
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    (root / "VERSION").write_text(new_version.strip() + "\n", encoding="utf-8")
    if is_macos():
        for app in (root / "RBO EX3.app", root / "outputs" / "RBO EX3 Live.app"):
            if app.is_dir():
                subprocess.run(["codesign", "--force", "--deep", "-s", "-", str(app)], capture_output=True)


def spawn_windows_apply(work_dir: Path, staging: Path, root: Path, new_version: str, relaunch: str | None) -> None:
    helper = Path(tempfile.gettempdir()) / f"rbo-ex3-apply-{os.getpid()}.bat"
    ver_file = root / "VERSION"
    log_file = root / "work" / "updater.log"
    relaunch_block = ""
    if relaunch:
        relaunch_block = (
            'set "RBO_SKIP_UPDATE=1"\r\n'
            f'echo [updater] relaunching "{relaunch}" >>"{log_file}"\r\n'
            f'start "" /D "{root}" "{relaunch}"\r\n'
            'if errorlevel 1 (\r\n'
            f'  powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath {_ps_quote(str(relaunch))} -WorkingDirectory {_ps_quote(str(root))}" >>"{log_file}" 2>&1\r\n'
            ')\r\n'
        )
    script = (
        "@echo off\r\n"
        "setlocal\r\n"
        f'if not exist "{root / "work"}" mkdir "{root / "work"}" >nul 2>&1\r\n'
        f'echo [updater] applying {new_version.strip()} >"{log_file}"\r\n'
        "for /L %%i in (1,1,15) do (\r\n"
        '  tasklist /FI "IMAGENAME eq RBO EX3.exe" 2>nul | find /I "RBO EX3.exe" >nul\r\n'
        "  if errorlevel 1 goto :ready\r\n"
        "  timeout /t 1 /nobreak >nul\r\n"
        ")\r\n"
        ":ready\r\n"
        f'robocopy "{staging}" "{root}" /E /IS /IT /R:10 /W:1 /NFL /NDL /NJH /NJS /NC /NS /NP >>"{log_file}" 2>&1\r\n'
        "set RC=%errorlevel%\r\n"
        f'echo [updater] robocopy rc=%RC% >>"{log_file}"\r\n'
        f'if %RC% lss 8 echo {new_version.strip()}>"{ver_file}"\r\n'
        f'rmdir /S /Q "{work_dir}" >nul 2>&1\r\n'
        f"{relaunch_block}"
        'del "%~f0" >nul 2>&1\r\n'
    )
    helper.write_text(script, encoding="utf-8")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(["cmd", "/c", str(helper)], creationflags=flags, close_fds=True)


def run(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve() if args.root else ROOT
    config = load_config(root)
    if args.check_only is False and not args.manual and not config.get("auto_check", True):
        return 0
    repo = (args.repo or config.get("repo") or "").strip()
    manifest_url = args.manifest_url or os.getenv("RBO_UPDATE_MANIFEST") or None
    if not repo and not manifest_url:
        if args.manual:
            notify(
                "Auto-Update Not Configured",
                'Set "repo": "owner/repo" in update.json before checking for updates.',
            )
        return 0

    timeout = float(config.get("timeout_seconds") or 6)
    token = (os.getenv("GITHUB_TOKEN") or config.get("token") or "").strip() or None
    local_ver = read_local_version(root)
    try:
        manifest = fetch_manifest(repo, timeout, manifest_url=manifest_url, token=token)
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        print(f"[updater] Check failed: {exc}", flush=True)
        if args.manual:
            notify("Update Check Failed", f"Could not reach update server:\n{exc}")
        return 0

    remote_ver = str(manifest.get("version") or "").strip()
    if not remote_ver or parse_version(remote_ver) <= parse_version(local_ver):
        print(f"[updater] Up to date ({local_ver})", flush=True)
        if args.manual:
            notify("Up to Date", f"RBO EX3 {local_ver} is the latest version.")
        return 0

    plat = args.platform or platform_key()
    platforms = manifest.get("platforms") or {}
    entry = platforms.get(plat)
    if not isinstance(entry, dict) or not entry.get("url") or not entry.get("sha256"):
        print(f"[updater] No release package for platform '{plat}'", flush=True)
        if args.manual:
            notify(
                "Update Available",
                f"Version {remote_ver} is out, but there is no {plat} package in this release.",
            )
        return 0

    if args.check_only:
        print(f"UPDATE_AVAILABLE {local_ver} -> {remote_ver} ({plat})")
        return 0

    notes = str(manifest.get("notes") or "").strip()
    msg = f"A new version of RBO EX3 is available.\n\nCurrent: {local_ver}\nNew: {remote_ver}"
    if notes:
        msg += f"\n\n{notes}"
    if not args.yes and not prompt_yes_no("Update Available", msg):
        print("[updater] User skipped update", flush=True)
        return 0

    work_dir = Path(tempfile.mkdtemp(prefix="rbo-ex3-update-"))
    keep_staging = False
    try:
        archive = work_dir / f"update-{plat}.zip"
        dl_url = entry["url"]
        dl_accept = None
        if token and isinstance(manifest.get("_api_assets"), dict):
            asset_name = dl_url.rsplit("/", 1)[-1]
            if asset_name in manifest["_api_assets"]:
                dl_url = manifest["_api_assets"][asset_name]
                dl_accept = "application/octet-stream"
        print(f"[updater] Downloading {entry['url']} ...", flush=True)
        http_download(dl_url, archive, timeout, token=token, accept=dl_accept)
        actual = sha256_file(archive)
        expected = str(entry["sha256"]).strip().lower()
        if actual != expected:
            raise ValueError(f"SHA-256 mismatch (expected {expected[:12]}..., got {actual[:12]}...)")
        staging = work_dir / "staging"
        staging.mkdir()
        safe_extract(archive, staging)
        if is_windows() and not args.apply_in_place:
            archive.unlink(missing_ok=True)
            keep_staging = True
            spawn_windows_apply(work_dir, staging, root, remote_ver, args.relaunch)
            print(f"[updater] Scheduled Windows update to {remote_ver}", flush=True)
            return 43
        apply_posix(staging, root, remote_ver)
        print(f"[updater] Updated {local_ver} -> {remote_ver}", flush=True)
        if args.manual and not args.yes:
            notify("Update Complete", f"Updated to RBO EX3 {remote_ver}. Please relaunch the game.")
        return 42
    except Exception as exc:
        print(f"[updater] Update failed: {exc}", flush=True)
        if args.manual:
            notify("Update Failed", f"Could not install update:\n{exc}")
        return 0
    finally:
        if not keep_staging:
            shutil.rmtree(work_dir, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="RBO EX3 cross-platform auto-updater")
    parser.add_argument("--root", help="Override installation root directory")
    parser.add_argument("--repo", help="Override GitHub owner/repo")
    parser.add_argument("--manifest-url", help="Fetch manifest.json directly from this URL")
    parser.add_argument("--platform", help="Override platform key (mac/windows)")
    parser.add_argument("--manual", action="store_true", help="Show dialogs for up-to-date/errors")
    parser.add_argument("--check-only", action="store_true", help="Only print whether an update exists")
    parser.add_argument("--yes", action="store_true", help="Install without prompting")
    parser.add_argument("--relaunch", help="Windows: executable/script to launch after applying")
    parser.add_argument("--apply-in-place", action="store_true", help="Force immediate copy (testing)")
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
