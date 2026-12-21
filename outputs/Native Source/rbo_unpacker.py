#!/usr/bin/env python3
"""Streaming unpacker for original Ragnarok Battle Offline installers.

Supports:
  - Clickteam Install Creator (e.g. RBO_INSTALL.exe)
  - Inno Setup 5.1.x (e.g. RBOex1setup.exe, RBOex2setup.exe, RBOex3setup.exe)
  - Optional English patch overlay (extracted folder, .zip, or .rar via callback/bsdtar)

Pure Python standard library only (zlib, bz2, lzma, hashlib, struct) so it runs
identically on macOS, Windows, and Android (Chaquopy Python 3.11) with low RAM
usage (< 40 MB peak even on 489 MB .PAC files).
"""

from __future__ import annotations

import bz2
import hashlib
import lzma
import os
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import zipfile
import zlib
from pathlib import Path
from typing import Callable

CHUNK_SIZE = 256 * 1024  # 256 KB streaming chunks


def _check_cancel(cancel_ev: threading.Event | Callable[[], bool] | None) -> None:
    if cancel_ev is None:
        return
    if callable(cancel_ev):
        if cancel_ev():
            raise RuntimeError("Cancelled.")
    elif cancel_ev.is_set():
        raise RuntimeError("Cancelled.")


def _pe_overlay_offset(f) -> int:
    f.seek(0)
    mz = f.read(64)
    if len(mz) < 64 or mz[:2] != b"MZ":
        return 0
    pe_off = struct.unpack_from("<I", mz, 0x3C)[0]
    f.seek(pe_off)
    pe = f.read(24)
    if len(pe) < 24 or pe[:4] != b"PE\x00\x00":
        return 0
    n_sec = struct.unpack_from("<H", pe, 6)[0]
    opt_sz = struct.unpack_from("<H", pe, 20)[0]
    f.seek(pe_off + 24 + opt_sz)
    end_of_pe = 0
    for _ in range(n_sec):
        sec = f.read(40)
        if len(sec) < 40:
            break
        raw_sz, raw_ptr = struct.unpack_from("<II", sec, 16)
        end_of_pe = max(end_of_pe, raw_ptr + raw_sz)
    return end_of_pe


def detect_installer_kind(path: Path) -> str | None:
    """Return 'clickteam', 'inno', or None for an executable file."""
    if not path.is_file() or path.suffix.lower() != ".exe":
        return None
    try:
        sz = path.stat().st_size
        if sz < 1024 * 1024:  # Real RBO installers are 80-450 MB
            return None
        with path.open("rb") as f:
            ov_off = _pe_overlay_offset(f)
            if ov_off <= 0 or ov_off >= sz:
                return None
            f.seek(ov_off)
            head = f.read(4096)
            if b"wwgT" in head:
                return "clickteam"
            if head.startswith(b"zlb\x1a"):
                f.seek(max(0, sz - 2 * 1024 * 1024))
                tail = f.read()
                if b"Inno Setup Setup Data" in tail:
                    return "inno"
            # Fallback: check tail for Inno Setup Setup Data even if overlay offset differs
            f.seek(max(0, sz - 2 * 1024 * 1024))
            if b"Inno Setup Setup Data" in f.read():
                return "inno"
    except OSError:
        return None
    return None


def _normalize_rel_path(rel: str) -> str | None:
    """Normalize an installer relative path and filter to required game files."""
    clean = rel.replace("\\", "/").strip("/")
    if not clean or ".." in clean.split("/"):
        return None
    parts = clean.split("/")
    top_low = parts[0].lower()

    # Keep everything inside DATA/ (normalized to uppercase DATA/)
    if top_low == "data":
        # Skip dummy placeholder files if a real file isn't needed, or keep harmlessly
        return "/".join(["DATA"] + parts[1:])

    # Keep root RBO EX3 executable & INI (skip manuals, uninstaller, configs, older exes)
    if len(parts) == 1:
        low = parts[0].lower()
        if low == "rbo_ex3.exe":
            return "RBO_Ex3.exe"
        if low == "rbo_ex3j.exe":
            return "RBO_Ex3J.exe"
        if low in ("rbo_ex3.ini", "rbo.ini"):
            return parts[0]
    return None


# ==============================================================================
# Clickteam Install Creator unpacker (e.g. RBO_INSTALL.exe)
# ==============================================================================

def _parse_clickteam_index(f) -> tuple[int, list[tuple[str, int, int, int]]]:
    ov_off = _pe_overlay_offset(f)
    f.seek(ov_off)
    probe = f.read(4096)
    magic_rel = probe.find(b"wwgT")
    if magic_rel < 0:
        raise RuntimeError("Clickteam Install Creator header not found.")
    pos = ov_off + magic_rel + 6

    tbl_bytes = None
    data_base = None
    file_sz = f.seek(0, os.SEEK_END)
    for _ in range(64):
        if pos + 8 > file_sz:
            break
        f.seek(pos)
        hdr = f.read(8)
        if len(hdr) < 8:
            break
        cid, _cflag, csize = struct.unpack("<HHI", hdr)
        if cid == 0x143A:
            raw = f.read(csize)
            usz, method = struct.unpack_from("<IB", raw, 0)
            if method == 0:
                tbl_bytes = raw[5:5 + usz]
            elif method == 1:
                tbl_bytes = zlib.decompress(raw[5:])
            elif method == 2:
                tbl_bytes = bz2.decompress(raw[5:])
            else:
                raise RuntimeError(f"Unsupported Clickteam table compression method {method}")
        elif cid == 0x7F7F:
            data_base = pos + 8
            break
        pos += 8 + csize

    if tbl_bytes is None or data_base is None:
        raise RuntimeError("Incomplete Clickteam installer (missing file table or payload).")

    num_files = struct.unpack_from("<I", tbl_bytes, 0)[0]
    off = 4
    entries: list[tuple[str, int, int, int]] = []
    for idx in range(num_files):
        if off + 4 > len(tbl_bytes):
            break
        esize = struct.unpack_from("<I", tbl_bytes, off)[0]
        if esize == 0 or off + esize > len(tbl_bytes):
            break
        rec = tbl_bytes[off:off + esize]
        off += esize
        if idx == 0 or esize < 66:
            continue
        crc_exp, usz_exp, data_off = struct.unpack_from("<III", rec, 20)
        name_end = rec.find(0, 64)
        if name_end <= 64:
            continue
        raw_name = rec[64:name_end].decode("cp932", "replace")
        norm = _normalize_rel_path(raw_name)
        if norm is not None:
            entries.append((norm, crc_exp, usz_exp, data_off))
    return data_base, entries


def unpack_clickteam_installer(
    exe_path: Path,
    dst_dir: Path,
    progress_cb: Callable[[str, float | None], None] | None = None,
    cancel_ev: threading.Event | Callable[[], bool] | None = None,
    base_bytes: int = 0,
    total_bytes: int = 0,
) -> int:
    """Stream-extract required game files from a Clickteam Install Creator .exe."""
    written_total = 0
    with exe_path.open("rb") as f:
        data_base, entries = _parse_clickteam_index(f)
        if not entries:
            raise RuntimeError(f"No game files found inside {exe_path.name}.")
        if total_bytes <= 0:
            total_bytes = sum(e[2] for e in entries) or 1
        last_ui = 0.0

        for rel, _crc_exp, usz_exp, data_off in entries:
            _check_cancel(cancel_ev)
            out_path = dst_dir / rel
            out_path.parent.mkdir(parents=True, exist_ok=True)
            f.seek(data_base + data_off)
            hdr5 = f.read(5)
            if len(hdr5) < 5:
                raise RuntimeError(f"Truncated payload for {rel} in {exe_path.name}")
            method = hdr5[4]

            if progress_cb:
                frac = min(1.0, (base_bytes + written_total) / max(1, total_bytes))
                progress_cb(f"Unpacking {out_path.name}...", frac)
                last_ui = time.monotonic()

            file_written = 0
            with out_path.open("wb") as out:
                if method == 0:
                    rem = usz_exp
                    while rem > 0:
                        _check_cancel(cancel_ev)
                        buf = f.read(min(CHUNK_SIZE, rem))
                        if not buf:
                            break
                        out.write(buf)
                        n = len(buf)
                        rem -= n
                        file_written += n
                        written_total += n
                        now = time.monotonic()
                        if progress_cb and (now - last_ui >= 0.2):
                            last_ui = now
                            mb_f = file_written / (1024 * 1024)
                            mb_t = usz_exp / (1024 * 1024)
                            frac = min(1.0, (base_bytes + written_total) / max(1, total_bytes))
                            progress_cb(f"Unpacking {out_path.name} ({mb_f:.0f} / {mb_t:.0f} MB)...", frac)
                elif method in (1, 2):
                    dec = zlib.decompressobj() if method == 1 else bz2.BZ2Decompressor()
                    while not dec.eof:
                        _check_cancel(cancel_ev)
                        raw_chunk = f.read(CHUNK_SIZE)
                        if not raw_chunk:
                            break
                        out_chunk = dec.decompress(raw_chunk)
                        if out_chunk:
                            out.write(out_chunk)
                            n = len(out_chunk)
                            file_written += n
                            written_total += n
                            now = time.monotonic()
                            if progress_cb and (now - last_ui >= 0.2):
                                last_ui = now
                                mb_f = file_written / (1024 * 1024)
                                mb_t = usz_exp / (1024 * 1024)
                                frac = min(1.0, (base_bytes + written_total) / max(1, total_bytes))
                                progress_cb(f"Unpacking {out_path.name} ({mb_f:.0f} / {mb_t:.0f} MB)...", frac)
                    if method == 1:
                        tail = dec.flush()
                        if tail:
                            out.write(tail)
                            file_written += len(tail)
                            written_total += len(tail)
                else:
                    raise RuntimeError(f"Unsupported compression method {method} for {rel}")

            if usz_exp > 0 and file_written != usz_exp:
                raise RuntimeError(f"Size mismatch unpacking {rel}: got {file_written}, expected {usz_exp}")
    return written_total


# ==============================================================================
# Inno Setup 5.1.x unpacker (e.g. RBOex1setup.exe, RBOex2setup.exe, RBOex3setup.exe)
# ==============================================================================

def _read_inno_block(f) -> bytes:
    hdr = f.read(9)
    if len(hdr) < 9:
        raise RuntimeError("Truncated Inno Setup metadata block.")
    _crc, stored_sz, comp = struct.unpack("<IIB", hdr)
    raw = bytearray()
    rem = stored_sz
    while rem > 0:
        if len(f.read(4)) < 4:
            raise RuntimeError("Truncated Inno Setup metadata chunk CRC.")
        rem -= 4
        take = min(4096, rem)
        chunk = f.read(take)
        if len(chunk) < take:
            raise RuntimeError("Truncated Inno Setup metadata chunk.")
        raw.extend(chunk)
        rem -= take
    if not comp:
        return bytes(raw)
    if raw[:2] in (b"x\x9c", b"x\xda", b"x\x01"):
        return zlib.decompress(bytes(raw))
    p0 = raw[0]
    lc = p0 % 9
    pb = (p0 // 9) // 5
    lp = (p0 // 9) % 5
    dict_sz = struct.unpack_from("<I", raw, 1)[0]
    return lzma.LZMADecompressor(
        lzma.FORMAT_RAW,
        filters=[{"id": lzma.FILTER_LZMA1, "lc": lc, "lp": lp, "pb": pb, "dict_size": dict_sz}],
    ).decompress(bytes(raw[5:]))


def _inno_unfilter_call_opt(buf: bytearray) -> None:
    """Inverse of Inno Setup 5.x TransformCallInstructions (x86 E8/E9 filter)."""
    n = len(buf)
    i = 0
    limit = n - 5
    while i <= limit:
        op = buf[i]
        if op == 0xE8 or op == 0xE9:
            val = struct.unpack_from("<I", buf, i + 1)[0]
            struct.pack_into("<I", buf, i + 1, (val - (i + 5)) & 0xFFFFFFFF)
            i += 5
        else:
            i += 1


def _parse_inno_index(f) -> tuple[int, list[tuple[str, int, int, int, int, bytes, int]]]:
    file_sz = f.seek(0, os.SEEK_END)
    ov_off = _pe_overlay_offset(f)

    # Locate data_base (first 'zlb\x1a' stream) via SetupLdrOffsetTable or PE overlay
    data_base = None
    f.seek(0)
    head = f.read(min(file_sz, max(ov_off + 4096, 0x40000)))
    tbl_idx = head.find(b"rDlPtS\xcd\xe6\xd7\x7b")
    if tbl_idx >= 0 and tbl_idx + 44 <= len(head):
        _ver, _tot, _off_exe, _usz_exe, _crc_exe, off0, off1, _crc_tbl = struct.unpack_from("<8I", head, tbl_idx + 12)
        data_base = off1
    else:
        off0 = None

    if data_base is None:
        z_idx = head.find(b"zlb\x1a", max(0, ov_off - 4096))
        if z_idx >= 0:
            data_base = z_idx
        else:
            raise RuntimeError("Could not find Inno Setup data stream offset.")

    if off0 is None:
        scan_start = max(0, file_sz - 2 * 1024 * 1024)
        f.seek(scan_start)
        tail = f.read()
        rel_idx = tail.find(b"Inno Setup Setup Data")
        if rel_idx < 0:
            raise RuntimeError("Could not find Inno Setup Setup Data header.")
        off0 = scan_start + rel_idx

    f.seek(off0)
    ver_raw = f.read(64)
    if not ver_raw.startswith(b"Inno Setup Setup Data"):
        raise RuntimeError("Invalid Inno Setup Setup Data header.")

    blk1 = _read_inno_block(f)
    blk2 = _read_inno_block(f)

    if len(blk2) == 0 or len(blk2) % 69 != 0:
        raise RuntimeError(f"Unsupported Inno Setup location table size ({len(blk2)} bytes).")

    nlocs = len(blk2) // 69
    locs: list[tuple[int, int, int, int, bytes, int]] = []
    for i in range(nlocs):
        rec = blk2[i * 69:(i + 1) * 69]
        _fs, _ls, start_off, sub_off, orig_sz, chunk_csz, md5, _ts, _fvm, _fvl, flags = struct.unpack(
            "<iiIQQQ16sQIIB", rec
        )
        locs.append((start_off, sub_off, orig_sz, chunk_csz, md5, flags))

    # Map DestName -> LocationEntry by parsing TSetupFileEntry records in blk1.
    # Each TSetupFileEntry has 9 length-prefixed strings (SourceFilename, DestName,
    # InstallFontName, Components, Tasks, Languages, Check, AfterInstall, BeforeInstall)
    # followed by 43 fixed bytes where LocationEntry (int32) is at offset +20.
    loc_to_dest: dict[int, str] = {}
    search_pos = 0
    while True:
        j = blk1.find(b"{app}\\", search_pos)
        if j < 4:
            break
        slen = struct.unpack_from("<I", blk1, j - 4)[0]
        if slen <= 6 or j + slen > len(blk1):
            search_pos = j + 6
            continue
        dest_raw = blk1[j:j + slen].decode("cp932", "replace")
        # Walk the remaining 7 length-prefixed strings after DestName
        p = j + slen
        ok = True
        for _ in range(7):
            if p + 4 > len(blk1):
                ok = False
                break
            l = struct.unpack_from("<I", blk1, p)[0]
            if l > 4096 or p + 4 + l > len(blk1):
                ok = False
                break
            p += 4 + l
        if ok and p + 24 <= len(blk1):
            loc_idx = struct.unpack_from("<i", blk1, p + 20)[0]
            if 0 <= loc_idx < nlocs and loc_idx not in loc_to_dest:
                # Verify SourceFilename (4B before j-4) is plausible (typically 0)
                if j >= 8 and struct.unpack_from("<I", blk1, j - 8)[0] < 512:
                    loc_to_dest[loc_idx] = dest_raw
        search_pos = j + slen

    entries: list[tuple[str, int, int, int, int, bytes, int]] = []
    for loc_idx, dest_raw in sorted(loc_to_dest.items()):
        rel = dest_raw[6:] if dest_raw.lower().startswith("{app}\\") else dest_raw
        norm = _normalize_rel_path(rel)
        if norm is not None:
            start_off, sub_off, orig_sz, chunk_csz, md5, flags = locs[loc_idx]
            entries.append((norm, start_off, sub_off, orig_sz, chunk_csz, md5, flags))
    return data_base, entries


def unpack_inno_installer(
    exe_path: Path,
    dst_dir: Path,
    progress_cb: Callable[[str, float | None], None] | None = None,
    cancel_ev: threading.Event | Callable[[], bool] | None = None,
    base_bytes: int = 0,
    total_bytes: int = 0,
) -> int:
    """Stream-extract required game files from an Inno Setup 5.1.x installer."""
    written_total = 0
    with exe_path.open("rb") as f:
        data_base, entries = _parse_inno_index(f)
        if not entries:
            raise RuntimeError(f"No game files found inside {exe_path.name}.")
        if total_bytes <= 0:
            total_bytes = sum(e[3] for e in entries) or 1
        last_ui = 0.0

        for rel, start_off, sub_off, orig_sz, chunk_csz, md5_exp, flags in entries:
            _check_cancel(cancel_ev)
            out_path = dst_dir / rel
            out_path.parent.mkdir(parents=True, exist_ok=True)

            if progress_cb:
                frac = min(1.0, (base_bytes + written_total) / max(1, total_bytes))
                progress_cb(f"Unpacking {out_path.name}...", frac)
                last_ui = time.monotonic()

            f.seek(data_base + start_off)
            magic = f.read(4)
            if magic != b"zlb\x1a":
                raise RuntimeError(f"Unexpected Inno chunk magic {magic!r} for {rel} in {exe_path.name}")

            comp_rem = chunk_csz - 4
            if comp_rem <= 0:
                raise RuntimeError(f"Invalid Inno chunk size for {rel}")

            # Peek stream header (zlib vs raw LZMA1)
            hdr5 = f.read(min(5, comp_rem))
            comp_rem -= len(hdr5)
            is_zlib = hdr5[:2] in (b"x\x9c", b"x\xda", b"x\x01")
            if is_zlib:
                dec = zlib.decompressobj()
                first_out = dec.decompress(hdr5)
            else:
                if len(hdr5) < 5:
                    raise RuntimeError(f"Truncated LZMA1 properties for {rel}")
                p0 = hdr5[0]
                lc = p0 % 9
                pb = (p0 // 9) // 5
                lp = (p0 // 9) % 5
                dict_sz = struct.unpack_from("<I", hdr5, 1)[0]
                dec = lzma.LZMADecompressor(
                    lzma.FORMAT_RAW,
                    filters=[{"id": lzma.FILTER_LZMA1, "lc": lc, "lp": lp, "pb": pb, "dict_size": dict_sz}],
                )
                first_out = b""

            call_opt = bool(flags & 0x10)
            mem_buf = bytearray() if call_opt else None
            hasher = hashlib.md5()
            to_skip = sub_off
            rem_out = orig_sz
            file_written = 0

            def _consume(data: bytes, out_fp) -> None:
                nonlocal to_skip, rem_out, file_written, written_total, last_ui
                if not data or rem_out <= 0:
                    return
                if to_skip > 0:
                    if len(data) <= to_skip:
                        to_skip -= len(data)
                        return
                    data = data[to_skip:]
                    to_skip = 0
                if len(data) > rem_out:
                    data = data[:rem_out]
                if mem_buf is not None:
                    mem_buf.extend(data)
                else:
                    out_fp.write(data)
                    hasher.update(data)
                n = len(data)
                rem_out -= n
                file_written += n
                written_total += n
                now = time.monotonic()
                if progress_cb and (now - last_ui >= 0.2):
                    last_ui = now
                    mb_f = file_written / (1024 * 1024)
                    mb_t = orig_sz / (1024 * 1024)
                    frac = min(1.0, (base_bytes + written_total) / max(1, total_bytes))
                    progress_cb(f"Unpacking {out_path.name} ({mb_f:.0f} / {mb_t:.0f} MB)...", frac)

            if call_opt:
                _consume(first_out, None)
                while rem_out > 0 and comp_rem > 0 and not dec.eof:
                    _check_cancel(cancel_ev)
                    raw_c = f.read(min(CHUNK_SIZE, comp_rem))
                    if not raw_c:
                        break
                    comp_rem -= len(raw_c)
                    _consume(dec.decompress(raw_c), None)
                if is_zlib and rem_out > 0:
                    _consume(dec.flush(), None)
                _inno_unfilter_call_opt(mem_buf)
                hasher.update(mem_buf)
                out_path.write_bytes(mem_buf)
            else:
                with out_path.open("wb") as out_fp:
                    _consume(first_out, out_fp)
                    while rem_out > 0 and comp_rem > 0 and not dec.eof:
                        _check_cancel(cancel_ev)
                        raw_c = f.read(min(CHUNK_SIZE, comp_rem))
                        if not raw_c:
                            break
                        comp_rem -= len(raw_c)
                        _consume(dec.decompress(raw_c), out_fp)
                    if is_zlib and rem_out > 0:
                        _consume(dec.flush(), out_fp)

            if file_written != orig_sz:
                raise RuntimeError(f"Size mismatch unpacking {rel}: got {file_written}, expected {orig_sz}")
            if md5_exp != b"\x00" * 16 and hasher.digest() != md5_exp:
                raise RuntimeError(f"MD5 mismatch unpacking {rel} from {exe_path.name}")
    return written_total


# ==============================================================================
# Discovery + full multi-installer orchestration
# ==============================================================================

def find_installers(src_root: Path) -> list[tuple[str, Path]]:
    """Find and order all supported RBO installer executables under src_root."""
    found: list[tuple[str, Path]] = []
    for root, dirs, files in os.walk(src_root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__MACOSX"]
        for fn in files:
            if not fn.lower().endswith(".exe"):
                continue
            p = Path(root) / fn
            kind = detect_installer_kind(p)
            if kind is not None:
                found.append((kind, p))

    def _sort_key(item: tuple[str, Path]) -> tuple[int, str]:
        kind, p = item
        low = p.name.lower()
        if kind == "clickteam" or "install" in low:
            return (0, low)
        if "ex1" in low:
            return (1, low)
        if "ex2" in low:
            return (2, low)
        if "ex3" in low:
            return (3, low)
        return (4, low)

    found.sort(key=_sort_key)
    return found


def has_installers(src_root: Path) -> bool:
    return bool(find_installers(src_root))


def _overlay_tree(patch_root: Path, dst_dir: Path) -> None:
    """Overlay an extracted English patch folder (DATA/ + RBO_Ex3.exe) onto dst_dir."""
    # Find the deepest folder containing DATA/ or RBO_Ex3.exe
    candidates = [patch_root] + [p for p in patch_root.rglob("*") if p.is_dir()]
    best = None
    for cand in candidates:
        names = {c.name.lower(): c for c in cand.iterdir()}
        if "data" in names or "rbo_ex3.exe" in names:
            best = cand
            break
    if best is None:
        return

    for item in best.iterdir():
        low = item.name.lower()
        if low == "data" and item.is_dir():
            for sub in item.rglob("*"):
                if sub.is_file():
                    rel = sub.relative_to(item)
                    target = dst_dir / "DATA" / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(sub, target)
        elif low == "rbo_ex3.exe" and item.is_file():
            # Preserve original JP executable as RBO_Ex3J.exe before overlaying EN exe
            orig = dst_dir / "RBO_Ex3.exe"
            jp_backup = dst_dir / "RBO_Ex3J.exe"
            if orig.is_file() and not jp_backup.exists():
                shutil.copy2(orig, jp_backup)
            shutil.copy2(item, orig)


def _apply_optional_english_patch(
    src_root: Path,
    dst_dir: Path,
    progress_cb: Callable[[str, float | None], None] | None = None,
    rar_extractor: Callable[[Path, Path], None] | None = None,
) -> None:
    """Best-effort application of an English patch archive/folder if present."""
    patch_files: list[Path] = []
    for root, dirs, files in os.walk(src_root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__MACOSX"]
        for fn in files:
            low = fn.lower()
            if "english" in low and (low.endswith(".rar") or low.endswith(".zip")):
                patch_files.append(Path(root) / fn)
    if not patch_files:
        return

    patch_path = patch_files[0]
    if progress_cb:
        progress_cb(f"Applying {patch_path.name}...", 0.98)

    tmp_parent = dst_dir.parent if dst_dir.parent.is_dir() else Path(tempfile.gettempdir())
    with tempfile.TemporaryDirectory(prefix="rbo-patch-", dir=str(tmp_parent)) as tmp_s:
        tmp = Path(tmp_s)
        try:
            if patch_path.suffix.lower() == ".zip":
                with zipfile.ZipFile(patch_path, "r") as zf:
                    zf.extractall(tmp)
                _overlay_tree(tmp, dst_dir)
                return
            if rar_extractor is not None:
                rar_extractor(patch_path, tmp)
                _overlay_tree(tmp, dst_dir)
                return
            # Desktop CLI fallback for .rar (bsdtar on macOS/Windows 11, 7z, unrar)
            for cmd in (
                ["bsdtar", "-xf", str(patch_path), "-C", str(tmp)],
                ["tar", "-xf", str(patch_path), "-C", str(tmp)],
                ["7zz", "x", "-y", f"-o{tmp}", str(patch_path)],
                ["7z", "x", "-y", f"-o{tmp}", str(patch_path)],
                ["unrar", "x", "-y", str(patch_path), str(tmp) + os.sep],
            ):
                exe = shutil.which(cmd[0])
                if not exe:
                    continue
                r = subprocess.run([exe] + cmd[1:], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if r.returncode == 0:
                    _overlay_tree(tmp, dst_dir)
                    return
        except Exception as exc:
            # English patch is strictly optional; base JP EX3 works natively with ex3ui!
            try:
                print(f"[rbo_unpacker] optional English patch skipped: {exc}", flush=True)
            except Exception:
                pass


def install_from_installer_tree(
    src_root: Path,
    dst_dir: Path,
    progress_cb: Callable[[str, float | None], None] | None = None,
    cancel_ev: threading.Event | Callable[[], bool] | None = None,
    delete_after_unpack: bool = False,
    rar_extractor: Callable[[Path, Path], None] | None = None,
) -> None:
    """Unpack all discovered RBO installers under src_root into dst_dir."""
    installers = find_installers(src_root)
    if not installers:
        raise RuntimeError(
            "Archive does not contain RBO_Ex3.exe + DATA/ or RBO installer executables."
        )

    dst_dir.mkdir(parents=True, exist_ok=True)

    # Pre-calculate exact total uncompressed byte count for smooth 0-100% progress
    total_bytes = 0
    for kind, exe_path in installers:
        try:
            with exe_path.open("rb") as f:
                if kind == "clickteam":
                    _, entries = _parse_clickteam_index(f)
                    total_bytes += sum(e[2] for e in entries)
                else:
                    _, entries = _parse_inno_index(f)
                    total_bytes += sum(e[3] for e in entries)
        except Exception:
            pass
    if total_bytes <= 0:
        total_bytes = 1

    done_bytes = 0
    for idx, (kind, exe_path) in enumerate(installers, 1):
        _check_cancel(cancel_ev)
        if progress_cb:
            progress_cb(
                f"Unpacking installer {idx}/{len(installers)}: {exe_path.name}...",
                min(0.97, done_bytes / total_bytes),
            )
        if kind == "clickteam":
            done_bytes += unpack_clickteam_installer(
                exe_path, dst_dir,
                progress_cb=progress_cb, cancel_ev=cancel_ev,
                base_bytes=done_bytes, total_bytes=total_bytes,
            )
        else:
            done_bytes += unpack_inno_installer(
                exe_path, dst_dir,
                progress_cb=progress_cb, cancel_ev=cancel_ev,
                base_bytes=done_bytes, total_bytes=total_bytes,
            )
        if delete_after_unpack:
            try:
                exe_path.unlink(missing_ok=True)
            except OSError:
                pass

    _apply_optional_english_patch(src_root, dst_dir, progress_cb=progress_cb, rar_extractor=rar_extractor)

    has_exe = (dst_dir / "RBO_Ex3.exe").is_file() or (dst_dir / "RBO_Ex3J.exe").is_file()
    has_data = (dst_dir / "DATA").is_dir()
    if not (has_exe and has_data):
        raise RuntimeError(
            "Installers unpacked, but RBO_Ex3.exe or DATA/ is still missing (make sure EX3 setup is included)."
        )
