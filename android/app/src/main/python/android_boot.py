"""Android Chaquopy entrypoint for RBO EX3."""
import gc
import os
import sys
import traceback
from pathlib import Path


def launch(root_dir: str, game_dir: str, work_dir: str, native_libdir: str) -> str:
    """Configure environment paths and run RBO EX3's ex3host.py live loop."""
    try:
        os.environ["EX3_LIVE"] = "play"
        os.environ["EX3_ANDROID"] = "1"
        os.environ["EX3_NATIVE"] = "1"
        os.environ["EX3_FPS"] = "60"  # Smooth 60 FPS on mobile displays
        os.environ["EX3_ROOT_DIR"] = root_dir
        os.environ["RBO_GAME_DIR"] = game_dir
        os.environ["EX3_WORK_DIR"] = work_dir
        os.environ["EX3_NATIVE_LIBDIR"] = native_libdir

        Path(work_dir).mkdir(parents=True, exist_ok=True)
        os.chdir(root_dir)

        native_src = str(Path(root_dir) / "outputs" / "Native Source")
        for p in (native_src, root_dir):
            if p not in sys.path:
                sys.path.insert(0, p)

        script = str(Path(native_src) / "ex3host.py")
        sys.argv = [script]
        compiled = compile(Path(script).read_text(encoding="utf-8"), script, "exec")
        reused_win = None
        while True:
            scope = {"__file__": script, "__name__": "__main__"}
            if reused_win is not None:
                scope["_reused_window"] = reused_win
            try:
                exec(compiled, scope)
                return "OK"
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
                if code == 73:
                    # Return to Title: stop BGM, reset input/battle flags, free CPU, and restart cleanly.
                    os.environ["LAN_RETURN_TITLE"] = "1"
                    reused_win = scope.get("window") or reused_win
                    if reused_win is not None:
                        try:
                            reused_win.stopCue(-2)
                            reused_win.stopCue(-1)
                            if hasattr(reused_win, "nameEntry"):
                                reused_win.nameEntry(0)
                            if hasattr(reused_win, "setFpsVisible"):
                                reused_win.setFpsVisible(1)
                            if hasattr(reused_win, "setBattleState"):
                                reused_win.setBattleState(0)
                        except Exception:
                            pass
                    scope.clear()
                    gc.collect()
                    continue
                return f"EXIT:{code}"
    except BaseException:
        tb = traceback.format_exc()
        try:
            (Path(work_dir) / "android-crash.log").write_text(tb, encoding="utf-8")
        except Exception:
            pass
        print(tb, flush=True)
        return "ERR:" + tb


def unpack_installers(root_dir: str, src_dir: str, dst_dir: str, callbacks) -> str:
    """Unpack original Clickteam/Inno RBO installers inside src_dir into dst_dir."""
    try:
        native_src = str(Path(root_dir) / "outputs" / "Native Source")
        if native_src not in sys.path:
            sys.path.insert(0, native_src)
        import rbo_unpacker

        def on_progress(msg: str, frac):
            pct = -1 if frac is None else max(0, min(100, int(frac * 100)))
            callbacks.onProgress(msg, pct)

        def is_cancelled() -> bool:
            return bool(callbacks.isCancelled())

        def extract_rar(rar_path: Path, out_dir: Path) -> None:
            callbacks.extractRar(str(rar_path), str(out_dir))

        rbo_unpacker.install_from_installer_tree(
            Path(src_dir),
            Path(dst_dir),
            progress_cb=on_progress,
            cancel_ev=is_cancelled,
            delete_after_unpack=True,
            rar_extractor=extract_rar,
        )
        return "OK"
    except BaseException as e:
        return "ERR:" + str(e)
