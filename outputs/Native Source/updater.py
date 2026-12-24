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
    "modifiers.ini",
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


def _win_msgbox(title: str, message: str, flags: int) -> int:
    import ctypes
    user32 = ctypes.windll.user32
    # MB_TOPMOST (0x40000) | MB_SETFOREGROUND (0x10000)
    return int(user32.MessageBoxW(None, str(message), str(title), int(flags) | 0x50000))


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
        try:
            # MB_YESNO (0x04) | MB_ICONINFORMATION (0x40); IDYES == 6
            return _win_msgbox(title, message, 0x04 | 0x40) == 6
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
        try:
            # MB_OK (0x00) | MB_ICONINFORMATION (0x40)
            _win_msgbox(title, message, 0x40)
        except Exception:
            pass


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


def build_windows_apply_script(
    work_dir: Path,
    staging: Path,
    root: Path,
    new_version: str,
    relaunch: str | None,
    my_pid: int,
    parent_pid: int,
) -> str:
    """Generate a self-contained detached Python updater helper for Windows.

    Avoids PowerShell (`powershell -ExecutionPolicy Bypass -WindowStyle Hidden -File %TEMP%\\...ps1`),
    which Windows Defender / third-party AV / Group Policy frequently block silently.
    """
    cfg = {
        "work_dir": str(work_dir),
        "staging": str(staging),
        "root": str(root),
        "new_ver": new_version.strip(),
        "relaunch": str(relaunch) if relaunch else "",
        "wait_pids": [int(my_pid), int(parent_pid)],
    }
    cfg_json = json.dumps(cfg)
    return f'''# -*- coding: utf-8 -*-
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

CFG = json.loads({cfg_json!r})
WORK_DIR = Path(CFG["work_dir"])
STAGING = Path(CFG["staging"])
ROOT = Path(CFG["root"])
NEW_VER = CFG["new_ver"]
RELAUNCH = CFG["relaunch"]
WAIT_PIDS = [p for p in CFG["wait_pids"] if p and p > 0 and p != os.getpid()]
LOG_FILE = ROOT / "work" / "updater.log"


def log(line: str) -> None:
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\\n")
    except Exception:
        pass


def msgbox(title: str, text: str, flags: int = 0x30) -> None:
    try:
        if os.name == "nt":
            ctypes.windll.user32.MessageBoxW(None, text, title, flags | 0x50000)
    except Exception:
        pass


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    try:
        kernel32 = ctypes.windll.kernel32
        h = kernel32.OpenProcess(0x00100000, False, int(pid))
        if not h:
            return False
        try:
            res = kernel32.WaitForSingleObject(h, 0)
            return res == 0x00000102
        finally:
            kernel32.CloseHandle(h)
    except Exception:
        return False


def exe_running(exe_name: str) -> bool:
    if os.name != "nt":
        return False
    try:
        kernel32 = ctypes.windll.kernel32
        snap = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
        if snap in (0, -1, 0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
            return False
        try:
            class PROCESSENTRY32W(ctypes.Structure):
                _fields_ = [
                    ("dwSize", ctypes.c_uint32),
                    ("cntUsage", ctypes.c_uint32),
                    ("th32ProcessID", ctypes.c_uint32),
                    ("th32DefaultHeapID", ctypes.c_void_p),
                    ("th32ModuleID", ctypes.c_uint32),
                    ("cntThreads", ctypes.c_uint32),
                    ("th32ParentProcessID", ctypes.c_uint32),
                    ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", ctypes.c_uint32),
                    ("szExeFile", ctypes.c_wchar * 260),
                ]
            pe = PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            target = exe_name.lower()
            ok = kernel32.Process32FirstW(snap, ctypes.byref(pe))
            while ok:
                if pe.szExeFile.lower() == target:
                    return True
                ok = kernel32.Process32NextW(snap, ctypes.byref(pe))
            return False
        finally:
            kernel32.CloseHandle(snap)
    except Exception:
        return False


def main() -> int:
    log(f"[updater] Python helper pid={{os.getpid()}} applying {{NEW_VER}} from '{{STAGING}}' to '{{ROOT}}' (waiting on PIDs {{WAIT_PIDS}})")
    for _ in range(40):
        alive = any(pid_alive(p) for p in WAIT_PIDS)
        if not alive and exe_running("RBO EX3.exe"):
            alive = True
        if not alive:
            break
        time.sleep(0.5)
    time.sleep(0.4)

    for old in ROOT.rglob("*.updold"):
        try:
            if old.is_file():
                old.unlink()
        except Exception:
            pass

    files = [p for p in sorted(STAGING.rglob("*")) if p.is_file()]
    log(f"[updater] staging='{{STAGING}}' files={{len(files)}}")
    copied = 0
    failed = []
    for src in files:
        rel = src.relative_to(STAGING)
        if rel.as_posix().lower() == "version":
            continue
        dst = ROOT / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        ok = False
        last_err = ""
        for attempt in range(1, 16):
            try:
                shutil.copy2(src, dst)
                ok = True
                break
            except Exception as exc:
                last_err = str(exc)
                if attempt == 4 and dst.exists():
                    try:
                        backup = dst.with_name(dst.name + ".updold")
                        if backup.exists():
                            try:
                                backup.unlink()
                            except Exception:
                                pass
                        dst.replace(backup)
                        shutil.copy2(src, dst)
                        ok = True
                        break
                    except Exception as exc2:
                        last_err = str(exc2)
                time.sleep(0.35)
        if ok:
            copied += 1
        else:
            failed.append(f"{{rel.as_posix()}} ({{last_err}})")
            log(f"[updater] FAILED {{rel.as_posix()}} : {{last_err}}")

    log(f"[updater] copied={{copied}} failed={{len(failed)}}")
    if not failed and copied > 0:
        (ROOT / "VERSION").write_text(NEW_VER + "\\n", encoding="utf-8")
        log(f"[updater] wrote VERSION={{NEW_VER}}")
    else:
        first_err = failed[0] if failed else "No files were copied."
        msg = (
            f"RBO EX3 could not finish updating to {{NEW_VER}} ({{len(failed)}} file(s) blocked).\\r\\n\\r\\n"
            f"{{first_err}}\\r\\n\\r\\n"
            "Close any other RBO EX3 windows and make sure the game folder is writable (see work\\\\updater.log)."
        )
        msgbox("RBO EX3 - Update Failed", msg, 0x30)

    shutil.rmtree(WORK_DIR, ignore_errors=True)

    if RELAUNCH and Path(RELAUNCH).is_file():
        env = os.environ.copy()
        env["RBO_SKIP_UPDATE"] = "1"
        for attempt in range(1, 4):
            if exe_running("RBO EX3.exe"):
                log("[updater] RBO EX3 already running; skipping duplicate launch")
                break
            time.sleep(0.5 * attempt)
            try:
                log(f"[updater] relaunch attempt {{attempt}} : {{RELAUNCH}}")
                if os.name == "nt":
                    subprocess.Popen(
                        [RELAUNCH],
                        cwd=str(ROOT),
                        env=env,
                        close_fds=True,
                        creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)
                        | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
                    )
                else:
                    subprocess.Popen([RELAUNCH], cwd=str(ROOT), env=env, close_fds=True)
                log("[updater] relaunch started")
                break
            except Exception as exc:
                log(f"[updater] relaunch attempt {{attempt}} failed: {{exc}}")
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Exception:
        log("[updater] FATAL helper exception:\\n" + traceback.format_exc())
        msgbox("RBO EX3 - Update Failed", "Updater encountered an error. See work\\\\updater.log.", 0x10)
        rc = 1
    try:
        os.remove(__file__)
    except Exception:
        pass
    raise SystemExit(rc)
'''


def _windows_python_helper_exe() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "python.exe":
        pyw = exe.with_name("pythonw.exe")
        if pyw.is_file():
            return str(pyw)
    return str(exe)


def spawn_windows_apply(work_dir: Path, staging: Path, root: Path, new_version: str, relaunch: str | None) -> None:
    work_dir = work_dir.resolve()
    staging = staging.resolve()
    root = root.resolve()
    helper = Path(tempfile.gettempdir()).resolve() / f"rbo-ex3-apply-{os.getpid()}.py"
    my_pid = os.getpid()
    parent_pid = os.getppid() if hasattr(os, "getppid") else 0
    script = build_windows_apply_script(work_dir, staging, root, new_version, relaunch, my_pid, parent_pid)
    helper.write_text(script, encoding="utf-8")
    py_exe = _windows_python_helper_exe()
    log_path = root / "work" / "updater.log"
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            f"[updater] spawning Python helper '{helper}' via '{py_exe}' for {new_version} (root='{root}', staging='{staging}', relaunch='{relaunch or ''}')\n",
            encoding="utf-8",
        )
    except Exception:
        pass
    cmd = [py_exe, str(helper)]
    use_pyw = Path(py_exe).name.lower() == "pythonw.exe"
    if use_pyw:
        base_flags = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
    else:
        base_flags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
    breakaway = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
    err_fp = None
    try:
        err_fp = log_path.open("ab")
    except Exception:
        err_fp = None
    try:
        try:
            subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=err_fp if err_fp is not None else subprocess.DEVNULL,
                creationflags=base_flags | breakaway,
                close_fds=True,
            )
        except OSError:
            subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=err_fp if err_fp is not None else subprocess.DEVNULL,
                creationflags=base_flags,
                close_fds=True,
            )
    finally:
        if err_fp is not None:
            try:
                err_fp.close()
            except Exception:
                pass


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
        try:
            (root / "work").mkdir(parents=True, exist_ok=True)
            (root / "work" / "updater.log").write_text(f"[updater] Update failed: {exc}\n", encoding="utf-8")
        except Exception:
            pass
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
