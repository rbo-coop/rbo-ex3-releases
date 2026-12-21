"""Drop-in Unicorn Uc replacement backed by statically recompiled work/ex3_native.dylib."""
from __future__ import annotations

import ctypes as c, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def _default_dylib() -> Path:
    libdir = os.getenv("EX3_NATIVE_LIBDIR", "").strip()
    if libdir:
        cand = Path(libdir) / "libex3_native.so"
        if cand.is_file():
            return cand
    if sys.platform == "win32":
        return ROOT / "work/ex3_native.dll"
    if sys.platform.startswith("linux"):
        for name in ("work/libex3_native.so", "work/ex3_native.so"):
            if (ROOT / name).is_file():
                return ROOT / name
        return ROOT / "work/libex3_native.so"
    return ROOT / "work/ex3_native.dylib"

DYLIB = _default_dylib()

# Minimal Unicorn-compatible constants (so Unicorn doesn't even need to be imported!).
UC_ARCH_X86 = 4
UC_MODE_32 = 4
UC_PROT_ALL = 7
UC_HOOK_CODE = 16
UC_HOOK_MEM_READ_UNMAPPED = 1024
UC_HOOK_MEM_WRITE_UNMAPPED = 2048
UC_HOOK_MEM_FETCH_UNMAPPED = 4096
UC_X86_REG_EAX = 19
UC_X86_REG_EBP = 20
UC_X86_REG_EBX = 21
UC_X86_REG_ECX = 22
UC_X86_REG_EDI = 23
UC_X86_REG_EDX = 24
UC_X86_REG_EIP = 26
UC_X86_REG_ESI = 29
UC_X86_REG_ESP = 30

# Matches the prefix of struct CPU in recomp/cpu.h.
class _CPUHeader(c.Structure):
    _fields_ = [
        ("ram", c.c_void_p),
        ("eax", c.c_uint32),
        ("ecx", c.c_uint32),
        ("edx", c.c_uint32),
        ("ebx", c.c_uint32),
        ("esp", c.c_uint32),
        ("ebp", c.c_uint32),
        ("esi", c.c_uint32),
        ("edi", c.c_uint32),
        ("eip", c.c_uint32),
        ("cf", c.c_uint32),
        ("pf", c.c_uint32),
        ("af", c.c_uint32),
        ("zf", c.c_uint32),
        ("sf", c.c_uint32),
        ("of", c.c_uint32),
        ("df", c.c_uint32),
        ("st", c.c_double * 8),
        ("top", c.c_int32),
        ("fpu_sw", c.c_uint16),
        ("fpu_cw", c.c_uint16),
        ("fs_base", c.c_uint32),
        ("stop_addr", c.c_uint32),
        ("exit_reason", c.c_uint32),
        ("hit_hook_id", c.c_uint32),
        ("unimpl_eip", c.c_uint32),
        ("stop_requested", c.c_uint32),
        ("unimpl_msg", c.c_char_p),
    ]

_REG_ATTR = {
    UC_X86_REG_EAX: "eax",
    UC_X86_REG_ECX: "ecx",
    UC_X86_REG_EDX: "edx",
    UC_X86_REG_EBX: "ebx",
    UC_X86_REG_ESP: "esp",
    UC_X86_REG_EBP: "ebp",
    UC_X86_REG_ESI: "esi",
    UC_X86_REG_EDI: "edi",
    UC_X86_REG_EIP: "eip",
}


class UcError(RuntimeError):
    def __init__(self, errno: int, msg: str = ""):
        self.errno = errno
        super().__init__(msg or f"NativeCPU error {errno}")


class NativeCPU:
    is_native = True
    def __init__(self, arch=UC_ARCH_X86, mode=UC_MODE_32, dylib: Path = DYLIB):
        self._lib = c.CDLL(str(dylib))
        self._lib.cpu_new.restype = c.POINTER(_CPUHeader)
        self._lib.cpu_free.argtypes = [c.POINTER(_CPUHeader)]
        self._lib.cpu_mem_map.argtypes = [c.POINTER(_CPUHeader), c.c_uint32, c.c_uint32]
        self._lib.cpu_mem_map.restype = c.c_int
        self._lib.cpu_mem_write.argtypes = [c.POINTER(_CPUHeader), c.c_uint32, c.c_void_p, c.c_uint32]
        self._lib.cpu_mem_read.argtypes = [c.POINTER(_CPUHeader), c.c_uint32, c.c_void_p, c.c_uint32]
        self._lib.cpu_add_hook.argtypes = [c.POINTER(_CPUHeader), c.c_uint32, c.c_uint32, c.c_uint32]
        self._lib.cpu_add_hook.restype = c.c_uint32
        self._lib.cpu_stop.argtypes = [c.POINTER(_CPUHeader)]
        self._lib.cpu_run.argtypes = [c.POINTER(_CPUHeader), c.c_uint32, c.c_uint32, c.c_uint32]
        self._lib.cpu_run.restype = c.c_uint32

        self._cpu = self._lib.cpu_new()
        if not self._cpu:
            raise MemoryError("cpu_new failed (could not reserve 4 GB guest address space)")
        self._c = self._cpu.contents
        self._ram_base = self._c.ram
        self._hooks: dict[int, tuple] = {}
        self._next_hook = 1
        self._uch = c.c_void_p(c.addressof(self._c))

    def __del__(self):
        if getattr(self, "_cpu", None):
            self._lib.cpu_free(self._cpu)
            self._cpu = None

    def mem_map(self, address: int, size: int, perms: int = UC_PROT_ALL) -> None:
        if self._lib.cpu_mem_map(self._cpu, address & 0xFFFFFFFF, size & 0xFFFFFFFF) != 0:
            raise UcError(1, f"mem_map failed at 0x{address:x} size 0x{size:x}")

    def mem_unmap(self, address: int, size: int) -> None:
        # Leave 16 KB-aligned pages mapped to avoid unmapping adjacent 4 KB surfaces.
        pass

    def mem_write(self, address: int, data) -> None:
        if not data:
            return
        if isinstance(data, bytes):
            c.memmove(self._ram_base + (address & 0xFFFFFFFF), data, len(data))
        elif isinstance(data, bytearray):
            n = len(data)
            c.memmove(self._ram_base + (address & 0xFFFFFFFF), (c.c_char * n).from_buffer(data), n)
        else:
            b = bytes(data)
            c.memmove(self._ram_base + (address & 0xFFFFFFFF), b, len(b))

    def mem_read(self, address: int, size: int) -> bytearray:
        if size <= 0:
            return bytearray()
        return bytearray(c.string_at(self._ram_base + (address & 0xFFFFFFFF), size))

    def read_u32(self, address: int) -> int:
        return c.c_uint32.from_address(self._ram_base + (address & 0xFFFFFFFF)).value

    def write_u32(self, address: int, value: int) -> None:
        c.c_uint32.from_address(self._ram_base + (address & 0xFFFFFFFF)).value = value & 0xFFFFFFFF

    def reg_read(self, reg_id: int) -> int:
        return getattr(self._c, _REG_ATTR[reg_id])

    def reg_write(self, reg_id: int, value: int) -> None:
        setattr(self._c, _REG_ATTR[reg_id], value & 0xFFFFFFFF)

    def hook_add(self, htype: int, callback, user_data=None, begin: int = 1, end: int = 0) -> int:
        if htype & UC_HOOK_CODE:
            hid = self._next_hook
            self._next_hook += 1
            self._hooks[hid] = (callback, user_data)
            self._lib.cpu_add_hook(self._cpu, begin & 0xFFFFFFFF, end & 0xFFFFFFFF, hid)
            return hid
        return 0

    def emu_stop(self) -> None:
        self._lib.cpu_stop(self._cpu)

    def ctl_flush_tb(self) -> None:
        pass

    def hook_del(self, hid: int) -> None:
        self._hooks.pop(hid, None)

    def emu_start(self, begin: int, until: int, timeout: int = 0, count: int = 0) -> None:
        cpu = self._cpu.contents
        run = self._lib.cpu_run
        cptr = self._cpu
        hooks = self._hooks
        pc = begin & 0xFFFFFFFF
        stop = until & 0xFFFFFFFF
        skip = 0
        while True:
            reason = run(cptr, pc, stop, skip)
            skip = 0
            if reason == 0 or reason == 4:
                return
            if reason == 1:
                cur_pc = cpu.eip
                cb, ud = hooks[cpu.hit_hook_id]
                cb(self, cur_pc, 0, ud)
                if cpu.stop_requested:
                    return
                pc = cpu.eip
                if pc == cur_pc:
                    # Hook did not redirect EIP: execute the original instruction once without re-triggering hook.
                    skip = 1
                continue
            if reason == 2:
                raise UcError(2, f"Missing dispatch target at EIP=0x{cpu.eip:x} ESP=0x{cpu.esp:x}")
            if reason == 3:
                msg = cpu.unimpl_msg.decode("utf-8", "replace") if cpu.unimpl_msg else "unimpl"
                raise UcError(3, f"Unimplemented/fault at EIP=0x{cpu.unimpl_eip:x}: {msg}")
