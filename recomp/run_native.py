"""Launch ex3host.py on 100% native ARM64 (work/ex3_native.dylib), with ZERO Unicorn emulation."""
from __future__ import annotations

import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "outputs/Native Source"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SRC))

from recomp import native_cpu

# Register a tiny shim module so `from unicorn import *` loads NativeCPU without importing Unicorn!
umod = types.ModuleType("unicorn")
for k in ("UC_ARCH_X86", "UC_MODE_32", "UC_PROT_ALL", "UC_HOOK_CODE",
          "UC_HOOK_MEM_READ_UNMAPPED", "UC_HOOK_MEM_WRITE_UNMAPPED", "UC_HOOK_MEM_FETCH_UNMAPPED", "UcError"):
    setattr(umod, k, getattr(native_cpu, k))
umod.Uc = native_cpu.NativeCPU
xmod = types.ModuleType("unicorn.x86_const")
for k in dir(native_cpu):
    if k.startswith("UC_X86_REG_"):
        setattr(xmod, k, getattr(native_cpu, k))
sys.modules["unicorn"] = umod
sys.modules["unicorn.x86_const"] = xmod

path = SRC / "ex3host.py"
code = path.read_text()
# Skip Unicorn-only EX3Math hook (already native ARM64 in ex3_native.dylib!).
old = "  assert mathlib.installMath(u._uch)==0"
if old in code:
    code = code.replace(old, "  pass")
old2 = '  mathlib=c.CDLL(str(work/"math.dylib"))'
if old2 in code:
    code = code.replace(old2, "  pass")
old3 = "  mathlib.installMath.argtypes=[c.c_void_p]"
if old3 in code:
    code = code.replace(old3, "  pass")

os.chdir(ROOT)
exec(compile(code, str(path), "exec"), dict(__file__=str(path), __name__="__main__"))
