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
            "$f = New-Object System.Windows.Forms.Form; $f.TopMost = $true; $f.StartPosition = 'CenterScreen'; "
            f"$r = [System.Windows.Forms.MessageBox]::Show($f, {_ps_quote(message)}, {_ps_quote(title)}, 'YesNo', 'Information'); "
            "$f.Dispose(); "
            "if ($r -eq 'Yes') { exit 0 } else { exit 1 }"
        )
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True,
                text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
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
            "$f = New-Object System.Windows.Forms.Form; $f.TopMost = $true; $f.StartPosition = 'CenterScreen'; "
            f"[void][System.Windows.Forms.MessageBox]::Show($f, {_ps_quote(message)}, {_ps_quote(title)}, 'OK', 'Information'); "
            "$f.Dispose()"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )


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
    ver = new_version.strip()
    relaunch_str = str(relaunch) if relaunch else ""
    return (
        "$ErrorActionPreference = 'Continue'\r\n"
        f"$workDir = {_ps_quote(str(work_dir))}\r\n"
        f"$staging = {_ps_quote(str(staging))}\r\n"
        f"$root = {_ps_quote(str(root))}\r\n"
        f"$newVer = {_ps_quote(ver)}\r\n"
        f"$relaunch = {_ps_quote(relaunch_str)}\r\n"
        f"$waitPids = @({my_pid}, {parent_pid})\r\n"
        "$workSub = Join-Path $root 'work'\r\n"
        "[void][System.IO.Directory]::CreateDirectory($workSub)\r\n"
        "$logFile = Join-Path $workSub 'updater.log'\r\n"
        "function Write-UpdLog([string]$line) { try { [System.IO.File]::AppendAllText($logFile, \"$line`r`n\", (New-Object System.Text.UTF8Encoding($false))) } catch {} }\r\n"
        "[System.IO.File]::WriteAllText($logFile, \"[updater] applying $newVer from '$staging' to '$root' (waiting on PIDs $($waitPids -join ','))`r`n\", (New-Object System.Text.UTF8Encoding($false)))\r\n"
        "for ($i = 0; $i -lt 40; $i++) {\r\n"
        "  $alive = $false\r\n"
        "  foreach ($p in $waitPids) {\r\n"
        "    if ($p -gt 0 -and (Get-Process -Id $p -ErrorAction SilentlyContinue)) { $alive = $true }\r\n"
        "  }\r\n"
        "  if (Get-Process -Name 'RBO EX3' -ErrorAction SilentlyContinue) { $alive = $true }\r\n"
        "  if (-not $alive) { break }\r\n"
        "  Start-Sleep -Milliseconds 500\r\n"
        "}\r\n"
        "Start-Sleep -Milliseconds 400\r\n"
        "Get-ChildItem -LiteralPath $root -Filter '*.updold' -Recurse -Force -ErrorAction SilentlyContinue | ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force -ErrorAction SilentlyContinue }\r\n"
        "$stagingNorm = (Get-Item -LiteralPath $staging).FullName.TrimEnd('\\', '/')\r\n"
        "$failed = New-Object System.Collections.Generic.List[string]\r\n"
        "$copied = 0\r\n"
        "$files = Get-ChildItem -LiteralPath $stagingNorm -File -Recurse -Force\r\n"
        "Write-UpdLog \"[updater] stagingNorm='$stagingNorm' files=$($files.Count)\"\r\n"
        "foreach ($f in $files) {\r\n"
        "  $rel = $f.FullName.Substring($stagingNorm.Length).TrimStart('\\', '/')\r\n"
        "  if ($rel -ieq 'VERSION') { continue }\r\n"
        "  $dst = Join-Path $root $rel\r\n"
        "  $dir = Split-Path -Parent $dst\r\n"
        "  if ($dir -and -not (Test-Path -LiteralPath $dir)) {\r\n"
        "    [void][System.IO.Directory]::CreateDirectory($dir)\r\n"
        "  }\r\n"
        "  $ok = $false\r\n"
        "  $lastErr = ''\r\n"
        "  for ($t = 1; $t -le 15; $t++) {\r\n"
        "    try {\r\n"
        "      [System.IO.File]::Copy($f.FullName, $dst, $true)\r\n"
        "      $ok = $true\r\n"
        "      break\r\n"
        "    } catch {\r\n"
        "      $lastErr = $_.Exception.Message\r\n"
        "      if ($t -eq 4 -and (Test-Path -LiteralPath $dst)) {\r\n"
        "        try {\r\n"
        "          $old = \"$dst.updold\"\r\n"
        "          if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Force -ErrorAction SilentlyContinue }\r\n"
        "          [System.IO.File]::Move($dst, $old)\r\n"
        "          [System.IO.File]::Copy($f.FullName, $dst, $true)\r\n"
        "          $ok = $true\r\n"
        "          break\r\n"
        "        } catch {\r\n"
        "          $lastErr = $_.Exception.Message\r\n"
        "        }\r\n"
        "      }\r\n"
        "      Start-Sleep -Milliseconds 350\r\n"
        "    }\r\n"
        "  }\r\n"
        "  if ($ok) {\r\n"
        "    $copied++\r\n"
        "  } else {\r\n"
        "    $failed.Add(\"$rel ($lastErr)\")\r\n"
        "    Write-UpdLog \"[updater] FAILED $rel : $lastErr\"\r\n"
        "  }\r\n"
        "}\r\n"
        "Write-UpdLog \"[updater] copied=$copied failed=$($failed.Count)\"\r\n"
        "if ($failed.Count -eq 0 -and $copied -gt 0) {\r\n"
        "  [System.IO.File]::WriteAllText((Join-Path $root 'VERSION'), \"$newVer`n\", (New-Object System.Text.UTF8Encoding($false)))\r\n"
        "  Write-UpdLog \"[updater] wrote VERSION=$newVer\"\r\n"
        "} else {\r\n"
        "  try {\r\n"
        "    Add-Type -AssemblyName System.Windows.Forms\r\n"
        "    $firstErr = if ($failed.Count -gt 0) { $failed[0] } else { 'No files were copied.' }\r\n"
        "    $msg = \"RBO EX3 could not finish updating to $newVer ($($failed.Count) file(s) blocked).`r`n`r`n$firstErr`r`n`r`nClose any other RBO EX3 windows and make sure the game folder is writable (see work\\updater.log).\"\r\n"
        "    $form = New-Object System.Windows.Forms.Form; $form.TopMost = $true; $form.StartPosition = 'CenterScreen'\r\n"
        "    [void][System.Windows.Forms.MessageBox]::Show($form, $msg, 'RBO EX3 — Update Failed', 'OK', 'Warning')\r\n"
        "    $form.Dispose()\r\n"
        "  } catch {}\r\n"
        "}\r\n"
        "Remove-Item -LiteralPath $workDir -Recurse -Force -ErrorAction SilentlyContinue\r\n"
        "if ($relaunch -and (Test-Path -LiteralPath $relaunch)) {\r\n"
        "  $env:RBO_SKIP_UPDATE = '1'\r\n"
        "  for ($try = 1; $try -le 3; $try++) {\r\n"
        "    if (Get-Process -Name 'RBO EX3' -ErrorAction SilentlyContinue) {\r\n"
        "      Write-UpdLog \"[updater] RBO EX3 already running; skipping duplicate launch\"\r\n"
        "      break\r\n"
        "    }\r\n"
        "    Start-Sleep -Milliseconds (500 * $try)\r\n"
        "    try {\r\n"
        "      Write-UpdLog \"[updater] relaunch attempt $try : $relaunch\"\r\n"
        "      Start-Process -FilePath $relaunch -WorkingDirectory $root -ErrorAction Stop\r\n"
        "      Write-UpdLog \"[updater] relaunch started\"\r\n"
        "      break\r\n"
        "    } catch {\r\n"
        "      Write-UpdLog \"[updater] relaunch attempt $try failed: $_\"\r\n"
        "    }\r\n"
        "  }\r\n"
        "}\r\n"
        "Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue\r\n"
    )


def spawn_windows_apply(work_dir: Path, staging: Path, root: Path, new_version: str, relaunch: str | None) -> None:
    work_dir = work_dir.resolve()
    staging = staging.resolve()
    root = root.resolve()
    helper = Path(tempfile.gettempdir()).resolve() / f"rbo-ex3-apply-{os.getpid()}.ps1"
    my_pid = os.getpid()
    parent_pid = os.getppid() if hasattr(os, "getppid") else 0
    script = build_windows_apply_script(work_dir, staging, root, new_version, relaunch, my_pid, parent_pid)
    helper.write_text(script, encoding="utf-8-sig")
    try:
        (root / "work").mkdir(parents=True, exist_ok=True)
        (root / "work" / "updater.log").write_text(
            f"[updater] spawning PowerShell helper '{helper}' for {new_version} (root='{root}', staging='{staging}', relaunch='{relaunch or ''}')\n",
            encoding="utf-8",
        )
    except Exception:
        pass
    cmd = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-WindowStyle",
        "Hidden",
        "-File",
        str(helper),
    ]
    base_flags = (
        getattr(subprocess, "DETACHED_PROCESS", 0)
        | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    )
    breakaway = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
    try:
        subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=base_flags | breakaway,
            close_fds=True,
        )
    except OSError:
        subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=base_flags,
            close_fds=True,
        )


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
