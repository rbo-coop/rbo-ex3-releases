"""Cross-platform (macOS & Windows) RBO EX3 game-file importer & generic URL downloader.

Helps users import their own original RBO_Ex3.exe (or RBO_Ex3J.exe) + DATA/ folder into ./Game:
  1. Download from any direct .zip or .7z URL pasted by the user (nothing hardcoded)
  2. Import a local .zip or .7z archive
  3. Copy from a local unzipped folder

Exits 0 once Game/ contains valid RBO_Ex3.exe + DATA/, or 1 if cancelled/failed.
"""
from __future__ import annotations

import argparse
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAME_DIR = ROOT / "Game"


def has_game_files(directory: Path) -> bool:
    if not directory.is_dir():
        return False
    has_exe = (directory / "RBO_Ex3.exe").is_file() or (directory / "RBO_Ex3J.exe").is_file()
    data_dir = directory / "DATA"
    return has_exe and data_dir.is_dir() and any(data_dir.iterdir())


def find_existing_game() -> Path | None:
    env = os.getenv("RBO_GAME_DIR", "").strip()
    cands = [Path(env)] if env else []
    cands += [
        ROOT / "outputs/Ragnarok Battle Offline.app/Contents/Resources/Game",
        ROOT / "Game",
        ROOT,
        ROOT / "outputs/Game",
    ]
    for d in cands:
        if has_game_files(d):
            return d
    return None


def _find_game_root(base: Path, depth: int = 0) -> Path | None:
    if depth > 4 or not base.is_dir():
        return None
    # Case-insensitive check for RBO_Ex3.exe / RBO_Ex3J.exe + DATA/
    entries = list(base.iterdir())
    exe_match = next((e for e in entries if e.is_file() and e.name.lower() in ("rbo_ex3.exe", "rbo_ex3j.exe")), None)
    data_match = next((e for e in entries if e.is_dir() and e.name.lower() == "data"), None)
    if exe_match and data_match:
        return base
    for e in entries:
        if e.is_dir():
            found = _find_game_root(e, depth + 1)
            if found is not None:
                return found
    return None


def _detect_archive_kind(path: Path) -> str:
    with path.open("rb") as f:
        magic = f.read(6)
    if magic == b"7z\xbc\xaf\x27\x1c":
        return "7z"
    if magic[:2] == b"PK":
        return "zip"
    suf = path.suffix.lower()
    if suf == ".7z":
        return "7z"
    if suf == ".zip":
        return "zip"
    raise RuntimeError("Unsupported archive format (expected .zip or .7z).")


def _install_from_folder(
    src_root: Path,
    dst_dir: Path,
    progress_cb=None,
    cancel_ev: threading.Event | None = None,
    delete_after_unpack: bool = False,
) -> None:
    found = _find_game_root(src_root, 0)
    if found is None:
        import rbo_unpacker
        if rbo_unpacker.has_installers(src_root):
            rbo_unpacker.install_from_installer_tree(
                src_root,
                dst_dir,
                progress_cb=progress_cb,
                cancel_ev=cancel_ev,
                delete_after_unpack=delete_after_unpack,
            )
            return
        raise RuntimeError(
            "Could not find RBO_Ex3.exe (or RBO_Ex3J.exe) + DATA/ or RBO installers inside the selected files."
        )
    dst_dir.mkdir(parents=True, exist_ok=True)
    # Normalize top-level exe & DATA casing cleanly
    for item in found.iterdir():
        if cancel_ev and cancel_ev.is_set():
            raise RuntimeError("Cancelled.")
        low = item.name.lower()
        target_name = (
            "RBO_Ex3.exe" if low == "rbo_ex3.exe"
            else ("RBO_Ex3J.exe" if low == "rbo_ex3j.exe"
                  else ("DATA" if low == "data" else item.name))
        )
        target = dst_dir / target_name
        if progress_cb:
            progress_cb(f"Installing {target_name}...", None)
        if item.is_dir():
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(item, target)
        elif item.is_file():
            shutil.copy2(item, target)
    if not has_game_files(dst_dir):
        raise RuntimeError("Installed files are incomplete (missing RBO_Ex3.exe or DATA/).")


def _find_7z_extractor() -> tuple[str, list[str]] | None:
    # Prefer fast native 7-Zip binaries
    candidates = [
        "7zz", "7z", "7za",
        "/opt/homebrew/bin/7zz", "/opt/homebrew/bin/7z", "/usr/local/bin/7z",
        r"C:\Program Files\7-Zip\7z.exe",
        r"C:\Program Files (x86)\7-Zip\7z.exe",
    ]
    for cand in candidates:
        exe = shutil.which(cand) if not os.path.isabs(cand) else (cand if Path(cand).is_file() else None)
        if exe:
            return ("7z", [exe])
    # macOS bsdtar / Windows 11 libarchive tar support .7z natively
    for tar_name in ("bsdtar", "tar"):
        exe = shutil.which(tar_name)
        if exe:
            try:
                ver = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=5)
                if "libarchive" in (ver.stdout + ver.stderr).lower():
                    return ("tar", [exe])
            except Exception:
                pass
    return None


def extract_archive(
    archive_path: Path,
    dst_dir: Path,
    progress_cb=None,
    cancel_ev: threading.Event | None = None,
    delete_archive_after_extract: bool = False,
) -> None:
    kind = _detect_archive_kind(archive_path)
    tmp_parent = dst_dir.parent if dst_dir.parent.is_dir() else Path(tempfile.gettempdir())
    with tempfile.TemporaryDirectory(prefix="rbo-extract-", dir=str(tmp_parent)) as tmp_s:
        tmp = Path(tmp_s)
        if kind == "zip":
            with zipfile.ZipFile(archive_path, "r") as zf:
                infos = zf.infolist()
                total = max(1, len(infos))
                for idx, info in enumerate(infos):
                    if cancel_ev and cancel_ev.is_set():
                        raise RuntimeError("Cancelled.")
                    clean = info.filename.replace("\\", "/").lstrip("/")
                    if ".." in clean.split("/") or not clean:
                        continue
                    out = tmp / clean
                    if info.is_dir():
                        out.mkdir(parents=True, exist_ok=True)
                    else:
                        out.parent.mkdir(parents=True, exist_ok=True)
                        if progress_cb and (idx % 4 == 0 or idx == total - 1):
                            progress_cb(f"Extracting {out.name}...", (idx + 1) / total)
                        with zf.open(info, "r") as src, out.open("wb") as dst:
                            shutil.copyfileobj(src, dst, 1024 * 256)
        else:
            if progress_cb:
                progress_cb("Extracting .7z archive (this may take a minute)...", None)
            tool = _find_7z_extractor()
            extracted = False
            tool_err = ""
            if tool is not None:
                mode, cmd = tool
                if mode == "7z":
                    full_cmd = cmd + ["x", "-y", f"-o{tmp}", str(archive_path)]
                else:
                    full_cmd = cmd + ["-xf", str(archive_path), "-C", str(tmp)]
                proc = subprocess.Popen(full_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                while proc.poll() is None:
                    if cancel_ev and cancel_ev.is_set():
                        proc.terminate()
                        raise RuntimeError("Cancelled.")
                    try:
                        proc.wait(timeout=0.3)
                    except subprocess.TimeoutExpired:
                        pass
                if proc.returncode == 0:
                    extracted = True
                else:
                    tool_err = (proc.stderr.read().decode("utf-8", "replace") if proc.stderr else "").strip()
                    # Clear partial output before trying fallback extractor
                    for child in list(tmp.iterdir()):
                        if child.is_dir():
                            shutil.rmtree(child, ignore_errors=True)
                        else:
                            child.unlink(missing_ok=True)
            if not extracted:
                try:
                    import py7zr
                except ImportError:
                    if progress_cb:
                        progress_cb("Installing py7zr to extract .7z archive...", None)
                    r = subprocess.run([sys.executable, "-m", "pip", "install", "py7zr"], capture_output=True, text=True)
                    if r.returncode != 0:
                        detail = f" ({tool_err})" if tool_err else ""
                        raise RuntimeError(f"Could not extract .7z{detail}. Install 7-Zip or py7zr and retry.")
                    import py7zr
                with py7zr.SevenZipFile(archive_path, mode="r") as z:
                    z.extractall(path=tmp)

        if delete_archive_after_extract:
            try:
                archive_path.unlink(missing_ok=True)
            except OSError:
                pass
        if cancel_ev and cancel_ev.is_set():
            raise RuntimeError("Cancelled.")
        _install_from_folder(tmp, dst_dir, progress_cb=progress_cb, cancel_ev=cancel_ev, delete_after_unpack=True)


def _ssl_context() -> ssl.SSLContext:
    ca = ROOT / "online" / "cacert.pem"
    if ca.is_file():
        return ssl.create_default_context(cafile=str(ca))
    return ssl.create_default_context()


def download_and_install(url: str, dst_dir: Path, progress_cb=None, cancel_ev: threading.Event | None = None) -> None:
    url = url.strip()
    if not (url.startswith("https://") or url.startswith("http://")):
        raise RuntimeError("Please enter a valid http:// or https:// URL to a .zip or .7z archive.")
    tmp_parent = dst_dir.parent if dst_dir.parent.is_dir() else Path(tempfile.gettempdir())
    with tempfile.TemporaryDirectory(prefix="rbo-dl-", dir=str(tmp_parent)) as tmp_s:
        suffix = ".7z" if ".7z" in url.lower().split("?")[0] else ".zip"
        archive_path = Path(tmp_s) / f"download{suffix}"
        req = urllib.request.Request(url, headers={"User-Agent": "RBO-EX3-Setup/1.0"})
        if progress_cb:
            progress_cb("Connecting to server...", None)
        with urllib.request.urlopen(req, timeout=45, context=_ssl_context()) as resp:
            total_hdr = resp.headers.get("Content-Length")
            total = int(total_hdr) if (total_hdr and total_hdr.isdigit()) else 0
            done = 0
            with archive_path.open("wb") as out:
                while True:
                    if cancel_ev and cancel_ev.is_set():
                        raise RuntimeError("Download cancelled.")
                    chunk = resp.read(1024 * 256)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    if progress_cb:
                        mb_done = done / (1024 * 1024)
                        if total > 0:
                            mb_tot = total / (1024 * 1024)
                            pct = min(1.0, done / total)
                            progress_cb(f"Downloading... {mb_done:.1f} / {mb_tot:.1f} MB ({pct * 100:.0f}%)", pct)
                        else:
                            progress_cb(f"Downloading... {mb_done:.1f} MB", None)
        extract_archive(
            archive_path,
            dst_dir,
            progress_cb=progress_cb,
            cancel_ev=cancel_ev,
            delete_archive_after_extract=True,
        )


def run_gui(dst_dir: Path) -> int:
    import tkinter as tk
    from tkinter import filedialog, ttk

    result = {"ok": False}
    cancel_ev = threading.Event()
    busy = {"flag": False}

    root = tk.Tk()
    root.title("RBO EX3 — Game Files Setup")
    root.geometry("620x380")
    root.minsize(560, 350)
    root.configure(bg="#181114")

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("Gold.Horizontal.TProgressbar", troughcolor="#2a1e22", background="#e8b852", bordercolor="#5a4228")

    frame = tk.Frame(root, bg="#181114", padx=24, pady=20)
    frame.pack(fill="both", expand=True)

    tk.Label(
        frame, text="Ragnarok Battle Offline EX3 — Setup",
        font=("Georgia", 17, "bold"), fg="#ffd482", bg="#181114",
    ).pack(anchor="w")

    tk.Label(
        frame,
        text="Import your original RBO_Ex3.exe + DATA folder from a direct .zip / .7z URL, local archive, or folder.",
        font=("Helvetica", 11), fg="#e8dcc8", bg="#181114", wraplength=560, justify="left",
    ).pack(anchor="w", pady=(6, 14))

    tk.Label(
        frame, text="Direct archive URL (.zip or .7z):",
        font=("Helvetica", 10, "bold"), fg="#d8c39e", bg="#181114",
    ).pack(anchor="w")

    url_row = tk.Frame(frame, bg="#181114")
    url_row.pack(fill="x", pady=(4, 14))

    url_var = tk.StringVar()
    url_entry = tk.Entry(
        url_row, textvariable=url_var, bg="#281d20", fg="#fff4de",
        insertbackground="#ffd482", relief="flat", highlightthickness=1,
        highlightbackground="#7c5d3a", highlightcolor="#ffd482", font=("Helvetica", 11),
    )
    url_entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))

    dl_btn = tk.Button(
        url_row, text="Download & Install", bg="#e8b852", fg="#1a110a",
        activebackground="#ffd478", relief="flat", font=("Helvetica", 11, "bold"), padx=14, pady=5,
    )
    dl_btn.pack(side="right")

    or_row = tk.Frame(frame, bg="#181114")
    or_row.pack(fill="x", pady=(2, 14))

    arch_btn = tk.Button(
        or_row, text="Import Local Archive (.zip / .7z)", bg="#352528", fg="#fae6c0",
        activebackground="#4c353a", relief="flat", font=("Helvetica", 11), padx=14, pady=7,
    )
    arch_btn.pack(side="left", fill="x", expand=True, padx=(0, 8))

    folder_btn = tk.Button(
        or_row, text="Select Existing RBO Folder", bg="#352528", fg="#fae6c0",
        activebackground="#4c353a", relief="flat", font=("Helvetica", 11), padx=14, pady=7,
    )
    folder_btn.pack(side="left", fill="x", expand=True)

    pbar = ttk.Progressbar(frame, style="Gold.Horizontal.TProgressbar", mode="determinate", maximum=100)
    pbar.pack(fill="x", pady=(6, 8))

    status_var = tk.StringVar(value=f"Target folder: {dst_dir}")
    status_lbl = tk.Label(
        frame, textvariable=status_var, font=("Helvetica", 10),
        fg="#c8bca8", bg="#181114", wraplength=560, justify="left",
    )
    status_lbl.pack(anchor="w")

    bottom_row = tk.Frame(frame, bg="#181114")
    bottom_row.pack(side="bottom", fill="x", pady=(10, 0))
    cancel_btn = tk.Button(
        bottom_row, text="Close", bg="#2a1e22", fg="#d8c39e",
        activebackground="#402d32", relief="flat", font=("Helvetica", 10), padx=14, pady=5,
    )
    cancel_btn.pack(side="right")

    def set_controls(enabled: bool):
        st = "normal" if enabled else "disabled"
        url_entry.configure(state=st)
        dl_btn.configure(state=st)
        arch_btn.configure(state=st)
        folder_btn.configure(state=st)
        cancel_btn.configure(text="Close" if enabled else "Cancel")

    def on_progress(msg: str, frac: float | None):
        def _upd():
            status_lbl.configure(fg="#e8dcc8")
            status_var.set(msg)
            if frac is None:
                if str(pbar.cget("mode")) != "indeterminate":
                    pbar.configure(mode="indeterminate")
                    pbar.start(12)
            else:
                if str(pbar.cget("mode")) != "determinate":
                    pbar.stop()
                    pbar.configure(mode="determinate")
                pbar["value"] = max(0.0, min(100.0, frac * 100.0))
        root.after(0, _upd)

    def run_task(fn):
        if busy["flag"]:
            return
        busy["flag"] = True
        cancel_ev.clear()
        set_controls(False)

        def worker():
            try:
                fn()
                result["ok"] = True
                root.after(0, lambda: (pbar.stop(), root.destroy()))
            except Exception as e:
                err_msg = str(e)
                def _fail():
                    pbar.stop()
                    pbar.configure(mode="determinate")
                    pbar["value"] = 0
                    status_lbl.configure(fg="#ff8a7a")
                    status_var.set(f"Error: {err_msg}")
                    busy["flag"] = False
                    set_controls(True)
                root.after(0, _fail)

        threading.Thread(target=worker, daemon=True).start()

    dl_btn.configure(command=lambda: run_task(lambda: download_and_install(url_var.get(), dst_dir, on_progress, cancel_ev)))

    def pick_archive():
        path = filedialog.askopenfilename(
            title="Select RBO EX3 Archive (.zip or .7z)",
            filetypes=[("Archives", "*.zip *.7z"), ("All files", "*.*")],
        )
        if path:
            run_task(lambda: extract_archive(Path(path), dst_dir, on_progress, cancel_ev))

    def pick_folder():
        path = filedialog.askdirectory(title="Select RBO EX3 Folder (with RBO_Ex3.exe + DATA or Installers)")
        if path:
            run_task(lambda: _install_from_folder(Path(path), dst_dir, on_progress, cancel_ev))

    def on_cancel():
        if busy["flag"]:
            cancel_ev.set()
            status_var.set("Cancelling...")
        else:
            root.destroy()

    arch_btn.configure(command=pick_archive)
    folder_btn.configure(command=pick_folder)
    cancel_btn.configure(command=on_cancel)
    root.protocol("WM_DELETE_WINDOW", on_cancel)
    root.mainloop()
    return 0 if result["ok"] else 1


def run_cli(dst_dir: Path) -> int:
    print("=== RBO EX3 — Game Files Setup ===")
    print(f"Destination: {dst_dir}")
    print("Paste a direct .zip / .7z URL, a local archive path, or a local RBO folder path (blank to cancel):")
    src = input("> ").strip().strip('"').strip("'")
    if not src:
        return 1

    def prog(msg, frac):
        print(f"\r{msg:<72}", end="" if frac is not None else "\n", flush=True)

    try:
        if src.startswith("http://") or src.startswith("https://"):
            download_and_install(src, dst_dir, prog)
        else:
            p = Path(src).expanduser().resolve()
            if p.is_dir():
                _install_from_folder(p, dst_dir, prog)
            elif p.is_file():
                extract_archive(p, dst_dir, prog)
            else:
                raise RuntimeError(f"Path not found: {p}")
        print("\nGame files installed successfully!")
        return 0
    except Exception as e:
        print(f"\nSetup failed: {e}")
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Import or download RBO EX3 game files into ./Game")
    parser.add_argument("--dest", default=str(GAME_DIR), help="Destination Game directory")
    parser.add_argument("--url", default="", help="Optional direct .zip/.7z URL to download non-interactively")
    parser.add_argument("--archive", default="", help="Optional local .zip/.7z archive path")
    parser.add_argument("--folder", default="", help="Optional local game folder path")
    parser.add_argument("--cli", action="store_true", help="Force terminal mode")
    args = parser.parse_args()

    dst = Path(args.dest).resolve()
    if args.url:
        download_and_install(args.url, dst, lambda m, f: print(m, flush=True))
        return 0
    if args.archive:
        extract_archive(Path(args.archive).expanduser().resolve(), dst, lambda m, f: print(m, flush=True))
        return 0
    if args.folder:
        _install_from_folder(Path(args.folder).expanduser().resolve(), dst, lambda m, f: print(m, flush=True))
        return 0

    if not args.cli:
        try:
            return run_gui(dst)
        except Exception:
            pass
    return run_cli(dst)


if __name__ == "__main__":
    raise SystemExit(main())
