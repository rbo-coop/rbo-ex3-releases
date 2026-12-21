"""Static x86-32 (Intel syntax from llvm-objdump) -> C recompiler for RBO_Ex3.exe."""
from __future__ import annotations

import os
import re
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXE_PATH = ROOT / "outputs/Ragnarok Battle Offline.app/Contents/Resources/Game/RBO_Ex3.exe"
PSEUDO_PATH = ROOT / "outputs/Native Source/Ex3.pseudo.c"
HOST_PATH = ROOT / "outputs/Native Source/ex3host.py"
DIS_PATH = Path("/tmp/rbo_dis.txt")
GEN_DIR = ROOT / "recomp/gen"

CODE_BASE = 0x401000
CODE_END = 0x485E45
NUM_CHUNKS = 16

REG32 = {"eax", "ecx", "edx", "ebx", "esp", "ebp", "esi", "edi"}
REG16 = {"ax": "eax", "cx": "ecx", "dx": "edx", "bx": "ebx", "sp": "esp", "bp": "ebp", "si": "esi", "di": "edi"}
REG8_LO = {"al": "eax", "cl": "ecx", "dl": "edx", "bl": "ebx"}
REG8_HI = {"ah": "eax", "ch": "ecx", "dh": "edx", "bh": "ebx"}
SIZE_MAP = {"byte": 1, "word": 2, "dword": 4, "qword": 8, "tbyte": 10, "xmmword": 16}

COND_MAP = {
    "e": "cpu->zf", "z": "cpu->zf",
    "ne": "!cpu->zf", "nz": "!cpu->zf",
    "b": "cpu->cf", "nae": "cpu->cf", "c": "cpu->cf",
    "nb": "!cpu->cf", "ae": "!cpu->cf", "nc": "!cpu->cf",
    "be": "(cpu->cf || cpu->zf)", "na": "(cpu->cf || cpu->zf)",
    "a": "(!cpu->cf && !cpu->zf)", "nbe": "(!cpu->cf && !cpu->zf)",
    "l": "(cpu->sf != cpu->of)", "nge": "(cpu->sf != cpu->of)",
    "ge": "(cpu->sf == cpu->of)", "nl": "(cpu->sf == cpu->of)",
    "le": "(cpu->zf || (cpu->sf != cpu->of))", "ng": "(cpu->zf || (cpu->sf != cpu->of))",
    "g": "(!cpu->zf && (cpu->sf == cpu->of))", "nle": "(!cpu->zf && (cpu->sf == cpu->of))",
    "s": "cpu->sf", "ns": "!cpu->sf",
    "o": "cpu->of", "no": "!cpu->of",
    "p": "cpu->pf", "pe": "cpu->pf",
    "np": "!cpu->pf", "po": "!cpu->pf",
}


def load_exe_image() -> tuple[bytes, int, list[tuple[int, int, bytes]]]:
    sys.path.insert(0, str(ROOT / "work/cpu"))
    import pefile
    raw = EXE_PATH.read_bytes()
    pe = pefile.PE(data=raw)
    base = pe.OPTIONAL_HEADER.ImageBase
    secs = []
    for s in pe.sections:
        va = base + s.VirtualAddress
        secs.append((va, va + s.Misc_VirtualSize, s.get_data()))
    return raw, base + pe.OPTIONAL_HEADER.AddressOfEntryPoint, secs


def read_va_u32(secs, va: int) -> int | None:
    for start, end, data in secs:
        if start <= va <= start + len(data) - 4:
            return struct.unpack_from("<I", data, va - start)[0]
    return None


def parse_objdump_lines(text: str, insns: dict[int, tuple[int, str, str, str]], stop_on_bad: bool = False) -> None:
    line_re = re.compile(r"^\s*([0-9a-f]+):\s+((?:[0-9a-f]{2}\s+)+)\s*(.*)$")
    last_addr = None
    for line in text.splitlines():
        m = line_re.match(line)
        if not m:
            continue
        addr = int(m.group(1), 16)
        nbytes = len(m.group(2).split())
        rest = m.group(3).strip()
        if not rest:
            if last_addr is not None and last_addr in insns:
                nx, pf, mn, op = insns[last_addr]
                insns[last_addr] = (nx + nbytes, pf, mn, op)
            continue
        if rest[0] in "0123456789":
            if stop_on_bad:
                break
            continue
        rest = re.sub(r"\s*<[^>]*>\s*$", "", rest).strip()
        rest = re.sub(r"\s*#.*$", "", rest).strip()
        parts = rest.split(None, 1)
        if not parts:
            continue
        mnem = parts[0].lower()
        ops = parts[1].strip() if len(parts) > 1 else ""
        prefix = ""
        while mnem in ("rep", "repe", "repz", "repne", "repnz", "lock", "data16", "addr16", "notrack"):
            if mnem in ("rep", "repe", "repz"):
                prefix = "rep"
            elif mnem in ("repne", "repnz"):
                prefix = "repne"
            if not ops:
                break
            p2 = ops.split(None, 1)
            mnem = p2[0].lower()
            ops = p2[1].strip() if len(p2) > 1 else ""
        insns[addr] = (addr + nbytes, prefix, mnem, ops)
        last_addr = addr


def parse_disasm() -> dict[int, tuple[int, str, str, str]]:
    if not DIS_PATH.is_file():
        print("Running xcrun objdump...")
        with DIS_PATH.open("w") as f:
            subprocess.run(["xcrun", "objdump", "-d", "-M", "intel", str(EXE_PATH)], stdout=f, check=True)
    insns: dict[int, tuple[int, str, str, str]] = {}
    parse_objdump_lines(DIS_PATH.read_text(), insns)
    return insns


def disasm_missing(insns: dict[int, tuple[int, str, str, str]], addrs: set[int]) -> int:
    missing = sorted(a for a in addrs if CODE_BASE <= a < CODE_END and a not in insns)
    if not missing:
        return 0
    added = 0
    for a in missing:
        if a in insns:
            continue
        r = subprocess.run(
            ["xcrun", "objdump", "-d", "-M", "intel", f"--start-address=0x{a:x}", f"--stop-address=0x{min(a + 0x400, CODE_END):x}", str(EXE_PATH)],
            capture_output=True, text=True,
        )
        before = len(insns)
        parse_objdump_lines(r.stdout, insns, stop_on_bad=True)
        added += len(insns) - before
    return added


def collect_seeds(insns, entry_point: int, secs) -> set[int]:
    seeds: set[int] = {entry_point, CODE_BASE}
    wanted: set[int] = set()
    if PSEUDO_PATH.is_file():
        for m in re.finditer(r"\bFUN_(004[0-8][0-9a-fA-F]{4})\b", PSEUDO_PATH.read_text()):
            wanted.add(int(m.group(1), 16))
    if HOST_PATH.is_file():
        for m in re.finditer(r"\b0x(4[0-8][0-9a-fA-F]{4})\b", HOST_PATH.read_text()):
            wanted.add(int(m.group(1), 16))
    # Direct call targets and callback pointers (push/mov imm32 into .text)
    for addr, (nxt, pfx, mnem, ops) in list(insns.items()):
        if mnem == "call" and ops.startswith("0x"):
            try:
                t = int(ops, 16)
                if CODE_BASE <= t < CODE_END:
                    wanted.add(t)
            except ValueError:
                pass
        elif mnem in ("push", "mov"):
            for m in re.finditer(r"\b0x(4[0-8][0-9a-fA-F]{4})\b", ops):
                t = int(m.group(1), 16)
                if CODE_BASE <= t < CODE_END and t in insns:
                    _, _, tmn, _ = insns[t]
                    if tmn in ("push", "sub", "mov", "xor", "jmp", "cmp", "test", "lea", "fld", "ret", "fild", "movsx", "movzx"):
                        wanted.add(t)
    added = disasm_missing(insns, wanted)
    if added:
        print(f"Disassembled {added} additional instructions at misaligned targets")
    for a in wanted:
        if a in insns:
            seeds.add(a)
    # Scan .rdata and .data for 4-byte code pointers (vtables / callbacks)
    for start, end, data in secs:
        if start == CODE_BASE:
            continue
        for off in range(0, len(data) - 3, 4):
            val = struct.unpack_from("<I", data, off)[0]
            if CODE_BASE <= val < CODE_END and val in insns:
                # Only trust pointer if it lands on a typical prologue or known insn
                _, _, mn, _ = insns[val]
                if mn in ("push", "sub", "mov", "xor", "jmp", "cmp", "test", "lea", "fld", "ret", "eax"):
                    seeds.add(val)
    return seeds


def discover_jump_table(secs, insns, ops: str, f_start: int, f_end: int) -> list[int]:
    # Matches patterns like: dword ptr [eax*4 + 0x401234] or dword ptr [4*eax + 0x401234]
    m = re.search(r"\+\s*(0x[0-9a-fA-F]+)\s*\]", ops)
    if not m or ("*4" not in ops and "4*" not in ops):
        return []
    table = int(m.group(1), 16)
    targets = []
    for i in range(256):
        t = read_va_u32(secs, table + i * 4)
        if t is None or not (CODE_BASE <= t < CODE_END) or t not in insns:
            break
        # Stop if target leaves function region (for .text switch tables) unless reasonable
        if table >= f_start and table < f_end and not (f_start <= t < f_end):
            break
        targets.append(t)
    return targets


def build_functions(insns, seeds: set[int], secs) -> tuple[list[tuple[int, set[int], set[int]]], dict[int, int]]:
    seeds = set(seeds)
    for _pass in range(8):
        sorted_seeds = sorted(seeds)
        funcs = []
        addr_to_fn: dict[int, int] = {}
        extra_entries: set[int] = set()

        for idx, f_start in enumerate(sorted_seeds):
            f_end = sorted_seeds[idx + 1] if idx + 1 < len(sorted_seeds) else CODE_END
            visited: set[int] = set()
            labels: set[int] = {f_start}
            stack = [f_start]
            while stack:
                cur = stack.pop()
                if cur in visited or cur not in insns or not (f_start <= cur < f_end):
                    continue
                visited.add(cur)
                nxt, pfx, mnem, ops = insns[cur]
                if mnem in ("ret", "retf", "iretd", "hlt", "int3"):
                    continue
                if mnem == "jmp":
                    if ops.startswith("0x"):
                        t = int(ops, 16)
                        if f_start <= t < f_end and t in insns:
                            labels.add(t)
                            stack.append(t)
                        elif CODE_BASE <= t < CODE_END:
                            extra_entries.add(t)
                    else:
                        for t in discover_jump_table(secs, insns, ops, f_start, f_end):
                            if f_start <= t < f_end:
                                labels.add(t)
                                stack.append(t)
                            else:
                                extra_entries.add(t)
                    continue
                if (mnem.startswith("j") and mnem[1:] in COND_MAP) or mnem in ("jecxz", "loop", "loope", "loopne"):
                    if ops.startswith("0x"):
                        t = int(ops, 16)
                        if f_start <= t < f_end and t in insns:
                            labels.add(t)
                            stack.append(t)
                        elif CODE_BASE <= t < CODE_END:
                            extra_entries.add(t)
                    if f_start <= nxt < f_end:
                        stack.append(nxt)
                    continue
                if mnem == "call":
                    if ops.startswith("0x"):
                        try:
                            ct = int(ops, 16)
                            if CODE_BASE <= ct < CODE_END:
                                extra_entries.add(ct)
                        except ValueError:
                            pass
                    if f_start <= nxt < f_end and nxt in insns:
                        labels.add(nxt)
                        stack.append(nxt)
                    elif CODE_BASE <= nxt < CODE_END:
                        extra_entries.add(nxt)
                    continue
                if f_start <= nxt < f_end:
                    stack.append(nxt)
                elif CODE_BASE <= nxt < CODE_END:
                    extra_entries.add(nxt)
            if visited:
                funcs.append((f_start, visited, labels))
                for a in visited:
                    addr_to_fn[a] = f_start
        disasm_missing(insns, extra_entries)
        new_seeds = {a for a in extra_entries if a in insns and a not in seeds}
        if not new_seeds:
            break
        seeds |= new_seeds
    return funcs, addr_to_fn


def split_ops(ops: str) -> list[str]:
    if not ops:
        return []
    out, cur, depth = [], [], 0
    for ch in ops:
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        if ch == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if cur:
        out.append("".join(cur).strip())
    return out


def infer_size(op: str) -> int:
    op = op.strip()
    if op in REG32:
        return 4
    if op in REG16:
        return 2
    if op in REG8_LO or op in REG8_HI:
        return 1
    m = re.match(r"^(byte|word|dword|qword|tbyte|xmmword)\s+ptr\b", op)
    if m:
        return SIZE_MAP[m.group(1)]
    return 0


def parse_mem_addr(op: str) -> str:
    seg = ""
    if "fs:" in op:
        seg = "cpu->fs_base + "
    m = re.search(r"\[([^\]]+)\]", op)
    assert m, f"Bad mem op: {op}"
    expr = m.group(1).strip()
    # Replace register names with cpu->reg
    expr = re.sub(r"\b(e[abcd]x|e[sd]i|e[sb]p)\b", lambda mm: f"cpu->{mm.group(1)}", expr)
    # Append u to hex literals
    expr = re.sub(r"\b0x([0-9a-fA-F]+)\b", lambda mm: f"0x{mm.group(1)}u", expr)
    return f"(uint32_t)({seg}{expr})"


def is_mem(op: str) -> bool:
    return "[" in op


def is_imm(op: str) -> bool:
    return bool(re.fullmatch(r"-?(?:0x[0-9a-fA-F]+|\d+)", op.strip()))


def fmt_imm(op: str, size: int = 4) -> str:
    v = int(op.strip(), 0)
    mask = {1: 0xFF, 2: 0xFFFF, 4: 0xFFFFFFFF}[size]
    return f"0x{v & mask:x}u"


def st_idx(op: str) -> int:
    op = op.strip()
    if op == "st":
        return 0
    m = re.fullmatch(r"st\((\d)\)", op)
    assert m, f"Bad st op: {op}"
    return int(m.group(1))


def read_op(op: str, size: int) -> str:
    op = op.strip()
    if op in REG32:
        return f"cpu->{op}"
    if op in REG16:
        return f"GET_16(cpu->{REG16[op]})"
    if op in REG8_LO:
        return f"GET_LO8(cpu->{REG8_LO[op]})"
    if op in REG8_HI:
        return f"GET_HI8(cpu->{REG8_HI[op]})"
    if is_mem(op):
        a = parse_mem_addr(op)
        return {1: f"r8(cpu, {a})", 2: f"r16(cpu, {a})", 4: f"r32(cpu, {a})", 8: f"r64(cpu, {a})"}[size]
    if is_imm(op):
        return fmt_imm(op, size)
    raise ValueError(f"read_op: {op!r} sz={size}")


def write_op(op: str, val: str, size: int) -> str:
    op = op.strip()
    if op in REG32:
        return f"cpu->{op} = {val};"
    if op in REG16:
        return f"SET_16(cpu->{REG16[op]}, {val});"
    if op in REG8_LO:
        return f"SET_LO8(cpu->{REG8_LO[op]}, {val});"
    if op in REG8_HI:
        return f"SET_HI8(cpu->{REG8_HI[op]}, {val});"
    if is_mem(op):
        a = parse_mem_addr(op)
        return {1: f"w8(cpu, {a}, {val});", 2: f"w16(cpu, {a}, {val});", 4: f"w32(cpu, {a}, {val});", 8: f"w64(cpu, {a}, {val});"}[size]
    raise ValueError(f"write_op: {op!r} sz={size}")


def read_fpu_mem(op: str) -> str:
    sz = infer_size(op)
    a = parse_mem_addr(op)
    if sz == 4:
        return f"(double)rf32(cpu, {a})"
    if sz == 8:
        return f"rf64(cpu, {a})"
    if sz == 10:
        return f"rf80(cpu, {a})"
    raise ValueError(f"read_fpu_mem: {op}")


def read_int_mem_as_double(op: str) -> str:
    sz = infer_size(op)
    a = parse_mem_addr(op)
    if sz == 2:
        return f"(double)(int16_t)r16(cpu, {a})"
    if sz == 4:
        return f"(double)(int32_t)r32(cpu, {a})"
    if sz == 8:
        return f"(double)(int64_t)r64(cpu, {a})"
    raise ValueError(f"read_int_mem: {op}")


def lift_insn(addr: int, nxt: int, pfx: str, mnem: str, ops_str: str, f_start: int, f_end: int, unimpl_counts: dict, fn_starts: set[int]) -> str:
    ops = split_ops(ops_str)
    try:
        if mnem in ("nop", "wait", "fwait", "fnclex", "fclex", "fninit", "finit", "prefetcht0", "prefetcht1", "prefetcht2", "prefetchnta"):
            return ""
        if mnem == "int3":
            return f"cpu->exit_reason = 3; cpu->unimpl_eip = 0x{addr:x}u; cpu->unimpl_msg = \"int3\"; return;"
        if mnem == "clc":
            return "cpu->cf = 0;"
        if mnem == "stc":
            return "cpu->cf = 1;"
        if mnem == "cmc":
            return "cpu->cf ^= 1u;"
        if mnem == "cld":
            return "cpu->df = 0;"
        if mnem == "std":
            return "cpu->df = 1;"
        if mnem == "cdq":
            return "cpu->edx = ((int32_t)cpu->eax < 0) ? 0xffffffffu : 0u;"
        if mnem == "cwde":
            return "cpu->eax = (uint32_t)(int32_t)(int16_t)GET_16(cpu->eax);"
        if mnem == "cbw":
            return "SET_16(cpu->eax, (uint16_t)(int16_t)(int8_t)GET_LO8(cpu->eax));"
        if mnem == "cwd":
            return "SET_16(cpu->edx, ((int16_t)GET_16(cpu->eax) < 0) ? 0xffffu : 0u);"
        if mnem == "leave":
            return "cpu->esp = cpu->ebp; cpu->ebp = pop32(cpu);"
        if mnem == "pushfd":
            return "push32(cpu, eflags_read(cpu));"
        if mnem == "popfd":
            return "eflags_write(cpu, pop32(cpu));"
        if mnem == "pushal":
            return "{ uint32_t _t = cpu->esp; push32(cpu, cpu->eax); push32(cpu, cpu->ecx); push32(cpu, cpu->edx); push32(cpu, cpu->ebx); push32(cpu, _t); push32(cpu, cpu->ebp); push32(cpu, cpu->esi); push32(cpu, cpu->edi); }"
        if mnem == "popal":
            return "{ cpu->edi = pop32(cpu); cpu->esi = pop32(cpu); cpu->ebp = pop32(cpu); (void)pop32(cpu); cpu->ebx = pop32(cpu); cpu->edx = pop32(cpu); cpu->ecx = pop32(cpu); cpu->eax = pop32(cpu); }"
        if mnem == "lahf":
            return "SET_HI8(cpu->eax, (uint8_t)(eflags_read(cpu) & 0xffu));"
        if mnem == "sahf":
            return "{ uint8_t _a = GET_HI8(cpu->eax); cpu->sf = (_a>>7)&1u; cpu->zf = (_a>>6)&1u; cpu->af = (_a>>4)&1u; cpu->pf = (_a>>2)&1u; cpu->cf = _a&1u; }"
        if mnem == "xlatb":
            return "SET_LO8(cpu->eax, r8(cpu, cpu->ebx + GET_LO8(cpu->eax)));"
        if mnem == "bswap":
            r = ops[0]
            return f"cpu->{r} = __builtin_bswap32(cpu->{r});"

        # Control flow
        if mnem == "ret":
            adj = int(ops[0], 0) if ops else 0
            return f"cpu->eip = pop32(cpu); cpu->esp += 0x{adj:x}u; return;"
        if mnem == "call":
            if is_imm(ops[0]):
                t = int(ops[0], 0)
                if t in fn_starts:
                    return f"push32(cpu, 0x{nxt:x}u); cpu->eip = 0x{t:x}u; if (__builtin_expect(!is_code_hooked(cpu, 0x{t:x}u), 1)) {{ fn_{t:x}(cpu); if (__builtin_expect(cpu->exit_reason || cpu->eip != 0x{nxt:x}u, 0)) return; }} else return;"
                return f"push32(cpu, 0x{nxt:x}u); cpu->eip = 0x{t:x}u; return;"
            return f"{{ uint32_t _t = {read_op(ops[0], 4)}; push32(cpu, 0x{nxt:x}u); cpu->eip = _t; return; }}"
        if mnem == "jmp":
            if is_imm(ops[0]):
                t = int(ops[0], 0)
                if f_start <= t < f_end:
                    return f"goto L_{t:x};"
                return f"cpu->eip = 0x{t:x}u; return;"
            return f"cpu->eip = {read_op(ops[0], 4)}; return;"
        if mnem.startswith("j") and mnem[1:] in COND_MAP:
            cond = COND_MAP[mnem[1:]]
            t = int(ops[0], 0)
            if f_start <= t < f_end:
                return f"if ({cond}) goto L_{t:x};"
            return f"if ({cond}) {{ cpu->eip = 0x{t:x}u; return; }}"
        if mnem == "jecxz":
            t = int(ops[0], 0)
            dst = f"goto L_{t:x};" if f_start <= t < f_end else f"{{ cpu->eip = 0x{t:x}u; return; }}"
            return f"if (cpu->ecx == 0) {dst}"
        if mnem in ("loop", "loope", "loopne"):
            t = int(ops[0], 0)
            extra = "" if mnem == "loop" else (" && cpu->zf" if mnem == "loope" else " && !cpu->zf")
            dst = f"goto L_{t:x};" if f_start <= t < f_end else f"{{ cpu->eip = 0x{t:x}u; return; }}"
            return f"if (--cpu->ecx != 0{extra}) {dst}"

        # setcc
        if mnem.startswith("set") and mnem[3:] in COND_MAP:
            return write_op(ops[0], f"({COND_MAP[mnem[3:]]} ? 1u : 0u)", 1)
        if mnem.startswith("cmov") and mnem[4:] in COND_MAP:
            sz = infer_size(ops[0]) or infer_size(ops[1]) or 4
            return f"if ({COND_MAP[mnem[4:]]}) {{ {write_op(ops[0], read_op(ops[1], sz), sz)} }}"

        # Stack
        if mnem == "push":
            if ops[0] in ("fs", "ds", "es", "ss", "cs", "gs"):
                return "push32(cpu, 0);"
            sz = infer_size(ops[0]) or 4
            if sz == 2:
                return f"push16(cpu, {read_op(ops[0], 2)});"
            return f"push32(cpu, {read_op(ops[0], 4)});"
        if mnem == "pop":
            if ops[0] in ("fs", "ds", "es", "ss", "cs", "gs"):
                return "(void)pop32(cpu);"
            sz = infer_size(ops[0]) or 4
            if sz == 2:
                return write_op(ops[0], "pop16(cpu)", 2)
            return write_op(ops[0], "pop32(cpu)", 4)

        # Data movement
        if mnem == "mov":
            if ops[0] in ("fs", "ds", "es", "ss", "cs", "gs") or ops[1] in ("fs", "ds", "es", "ss", "cs", "gs"):
                return ""
            sz = infer_size(ops[0]) or infer_size(ops[1]) or 4
            return write_op(ops[0], read_op(ops[1], sz), sz)
        if mnem == "movzx":
            dsz = infer_size(ops[0]) or 4
            ssz = infer_size(ops[1]) or 1
            return write_op(ops[0], f"(uint32_t){read_op(ops[1], ssz)}", dsz)
        if mnem == "movsx":
            dsz = infer_size(ops[0]) or 4
            ssz = infer_size(ops[1]) or 1
            cast = {1: "(int8_t)", 2: "(int16_t)"}[ssz]
            return write_op(ops[0], f"(uint32_t)(int32_t){cast}{read_op(ops[1], ssz)}", dsz)
        if mnem == "lea":
            sz = infer_size(ops[0]) or 4
            return write_op(ops[0], parse_mem_addr(ops[1]), sz)
        if mnem == "xchg":
            sz = infer_size(ops[0]) or infer_size(ops[1]) or 4
            ty = {1: "uint8_t", 2: "uint16_t", 4: "uint32_t"}[sz]
            return f"{{ {ty} _a = {read_op(ops[0], sz)}, _b = {read_op(ops[1], sz)}; {write_op(ops[0], '_b', sz)} {write_op(ops[1], '_a', sz)} }}"

        # String ops
        if mnem in ("movsb", "movsw", "movsd"):
            sz = {"b": 1, "w": 2, "d": 4}[mnem[-1]]
            step = f"int32_t _d = cpu->df ? -{sz} : {sz};"
            body = f"w{sz*8}(cpu, cpu->edi, r{sz*8}(cpu, cpu->esi)); cpu->esi += _d; cpu->edi += _d;"
            if pfx == "rep":
                return f"{{ {step} while (cpu->ecx) {{ {body} cpu->ecx--; }} }}"
            return f"{{ {step} {body} }}"
        if mnem in ("stosb", "stosw", "stosd"):
            sz = {"b": 1, "w": 2, "d": 4}[mnem[-1]]
            val = {1: "GET_LO8(cpu->eax)", 2: "GET_16(cpu->eax)", 4: "cpu->eax"}[sz]
            step = f"int32_t _d = cpu->df ? -{sz} : {sz};"
            body = f"w{sz*8}(cpu, cpu->edi, {val}); cpu->edi += _d;"
            if pfx == "rep":
                return f"{{ {step} while (cpu->ecx) {{ {body} cpu->ecx--; }} }}"
            return f"{{ {step} {body} }}"
        if mnem in ("lodsb", "lodsw", "lodsd"):
            sz = {"b": 1, "w": 2, "d": 4}[mnem[-1]]
            w = {1: "SET_LO8(cpu->eax, r8(cpu, cpu->esi));", 2: "SET_16(cpu->eax, r16(cpu, cpu->esi));", 4: "cpu->eax = r32(cpu, cpu->esi);"}[sz]
            step = f"int32_t _d = cpu->df ? -{sz} : {sz};"
            body = f"{w} cpu->esi += _d;"
            if pfx == "rep":
                return f"{{ {step} while (cpu->ecx) {{ {body} cpu->ecx--; }} }}"
            return f"{{ {step} {body} }}"
        if mnem in ("scasb", "scasw", "scasd"):
            sz = {"b": 1, "w": 2, "d": 4}[mnem[-1]]
            val = {1: "GET_LO8(cpu->eax)", 2: "GET_16(cpu->eax)", 4: "cpu->eax"}[sz]
            step = f"int32_t _d = cpu->df ? -{sz} : {sz};"
            body = f"(void)op_sub{sz*8}(cpu, {val}, r{sz*8}(cpu, cpu->edi), 0); cpu->edi += _d;"
            if pfx == "repne":
                return f"{{ {step} while (cpu->ecx) {{ {body} cpu->ecx--; if (cpu->zf) break; }} }}"
            if pfx == "rep":
                return f"{{ {step} while (cpu->ecx) {{ {body} cpu->ecx--; if (!cpu->zf) break; }} }}"
            return f"{{ {step} {body} }}"
        if mnem in ("cmpsb", "cmpsw", "cmpsd"):
            sz = {"b": 1, "w": 2, "d": 4}[mnem[-1]]
            step = f"int32_t _d = cpu->df ? -{sz} : {sz};"
            body = f"(void)op_sub{sz*8}(cpu, r{sz*8}(cpu, cpu->esi), r{sz*8}(cpu, cpu->edi), 0); cpu->esi += _d; cpu->edi += _d;"
            if pfx == "rep":
                return f"{{ {step} while (cpu->ecx) {{ {body} cpu->ecx--; if (!cpu->zf) break; }} }}"
            if pfx == "repne":
                return f"{{ {step} while (cpu->ecx) {{ {body} cpu->ecx--; if (cpu->zf) break; }} }}"
            return f"{{ {step} {body} }}"

        # ALU binary
        if mnem in ("add", "adc", "sub", "sbb"):
            sz = infer_size(ops[0]) or infer_size(ops[1]) or 4
            fn = "op_add" if mnem in ("add", "adc") else "op_sub"
            ci = "cpu->cf" if mnem in ("adc", "sbb") else "0"
            ty = {1: "uint8_t", 2: "uint16_t", 4: "uint32_t"}[sz]
            if is_mem(ops[0]):
                a = parse_mem_addr(ops[0])
                return f"{{ uint32_t _a = {a}; w{sz*8}(cpu, _a, {fn}{sz*8}(cpu, r{sz*8}(cpu, _a), {read_op(ops[1], sz)}, {ci})); }}"
            return write_op(ops[0], f"{fn}{sz*8}(cpu, {read_op(ops[0], sz)}, {read_op(ops[1], sz)}, {ci})", sz)
        if mnem == "cmp":
            sz = infer_size(ops[0]) or infer_size(ops[1]) or 4
            return f"(void)op_sub{sz*8}(cpu, {read_op(ops[0], sz)}, {read_op(ops[1], sz)}, 0);"
        if mnem == "test":
            sz = infer_size(ops[0]) or infer_size(ops[1]) or 4
            return f"(void)set_logic{sz*8}(cpu, {read_op(ops[0], sz)} & {read_op(ops[1], sz)});"
        if mnem in ("and", "or", "xor"):
            sz = infer_size(ops[0]) or infer_size(ops[1]) or 4
            sym = {"and": "&", "or": "|", "xor": "^"}[mnem]
            if is_mem(ops[0]):
                a = parse_mem_addr(ops[0])
                return f"{{ uint32_t _a = {a}; w{sz*8}(cpu, _a, set_logic{sz*8}(cpu, r{sz*8}(cpu, _a) {sym} {read_op(ops[1], sz)})); }}"
            return write_op(ops[0], f"set_logic{sz*8}(cpu, {read_op(ops[0], sz)} {sym} {read_op(ops[1], sz)})", sz)
        if mnem in ("inc", "dec"):
            sz = infer_size(ops[0]) or 4
            if is_mem(ops[0]):
                a = parse_mem_addr(ops[0])
                return f"{{ uint32_t _a = {a}; w{sz*8}(cpu, _a, op_{mnem}{sz*8}(cpu, r{sz*8}(cpu, _a))); }}"
            return write_op(ops[0], f"op_{mnem}{sz*8}(cpu, {read_op(ops[0], sz)})", sz)
        if mnem == "neg":
            sz = infer_size(ops[0]) or 4
            if is_mem(ops[0]):
                a = parse_mem_addr(ops[0])
                return f"{{ uint32_t _a = {a}; uint32_t _v = r{sz*8}(cpu, _a); w{sz*8}(cpu, _a, op_sub{sz*8}(cpu, 0, _v, 0)); cpu->cf = (_v != 0); }}"
            return f"{{ uint32_t _v = {read_op(ops[0], sz)}; {write_op(ops[0], f'op_sub{sz*8}(cpu, 0, _v, 0)', sz)} cpu->cf = (_v != 0); }}"
        if mnem == "not":
            sz = infer_size(ops[0]) or 4
            return write_op(ops[0], f"~{read_op(ops[0], sz)}", sz)

        # Shifts & rotates
        if mnem in ("shl", "sal", "shr", "sar", "rol", "ror", "rcl", "rcr"):
            fn = "shl" if mnem == "sal" else mnem
            sz = infer_size(ops[0]) or 4
            if len(ops) == 1:
                cnt = "1u"
            else:
                cnt = "GET_LO8(cpu->ecx)" if ops[1] == "cl" else fmt_imm(ops[1], 1)
            if fn in ("rcl", "rcr") and sz != 4:
                raise ValueError("rcl/rcr non-32")
            if is_mem(ops[0]):
                a = parse_mem_addr(ops[0])
                return f"{{ uint32_t _a = {a}; w{sz*8}(cpu, _a, op_{fn}{sz*8}(cpu, r{sz*8}(cpu, _a), {cnt})); }}"
            return write_op(ops[0], f"op_{fn}{sz*8}(cpu, {read_op(ops[0], sz)}, {cnt})", sz)
        if mnem in ("shld", "shrd"):
            cnt = "GET_LO8(cpu->ecx)" if ops[2] == "cl" else fmt_imm(ops[2], 1)
            return write_op(ops[0], f"op_{mnem}32(cpu, {read_op(ops[0], 4)}, {read_op(ops[1], 4)}, {cnt})", 4)

        # Mul / Div
        if mnem == "mul":
            sz = infer_size(ops[0]) or 4
            if sz == 4:
                return f"{{ uint64_t _r = (uint64_t)cpu->eax * {read_op(ops[0], 4)}; cpu->eax = (uint32_t)_r; cpu->edx = (uint32_t)(_r >> 32); cpu->cf = cpu->of = (cpu->edx != 0); }}"
            if sz == 2:
                return f"{{ uint32_t _r = (uint32_t)GET_16(cpu->eax) * {read_op(ops[0], 2)}; SET_16(cpu->eax, _r); SET_16(cpu->edx, _r >> 16); cpu->cf = cpu->of = ((_r >> 16) != 0); }}"
            if sz == 1:
                return f"{{ uint16_t _r = (uint16_t)GET_LO8(cpu->eax) * {read_op(ops[0], 1)}; SET_16(cpu->eax, _r); cpu->cf = cpu->of = ((_r >> 8) != 0); }}"
        if mnem == "imul":
            if len(ops) == 1:
                sz = infer_size(ops[0]) or 4
                if sz == 4:
                    return f"{{ int64_t _r = (int64_t)(int32_t)cpu->eax * (int32_t){read_op(ops[0], 4)}; cpu->eax = (uint32_t)_r; cpu->edx = (uint32_t)(_r >> 32); cpu->cf = cpu->of = (_r != (int64_t)(int32_t)cpu->eax); }}"
                if sz == 2:
                    return f"{{ int32_t _r = (int32_t)(int16_t)GET_16(cpu->eax) * (int16_t){read_op(ops[0], 2)}; SET_16(cpu->eax, _r); SET_16(cpu->edx, _r >> 16); cpu->cf = cpu->of = (_r != (int32_t)(int16_t)_r); }}"
                if sz == 1:
                    return f"{{ int16_t _r = (int16_t)(int8_t)GET_LO8(cpu->eax) * (int8_t){read_op(ops[0], 1)}; SET_16(cpu->eax, _r); cpu->cf = cpu->of = (_r != (int16_t)(int8_t)_r); }}"
            elif len(ops) == 2:
                sz = infer_size(ops[0]) or 4
                if sz == 4:
                    return f"{{ int64_t _r = (int64_t)(int32_t){read_op(ops[0], 4)} * (int32_t){read_op(ops[1], 4)}; {write_op(ops[0], '(uint32_t)_r', 4)} cpu->cf = cpu->of = (_r != (int64_t)(int32_t)_r); }}"
                if sz == 2:
                    return f"{{ int32_t _r = (int32_t)(int16_t){read_op(ops[0], 2)} * (int16_t){read_op(ops[1], 2)}; {write_op(ops[0], '(uint16_t)_r', 2)} cpu->cf = cpu->of = (_r != (int32_t)(int16_t)_r); }}"
            elif len(ops) == 3:
                sz = infer_size(ops[0]) or 4
                if sz == 4:
                    return f"{{ int64_t _r = (int64_t)(int32_t){read_op(ops[1], 4)} * (int32_t){fmt_imm(ops[2], 4)}; {write_op(ops[0], '(uint32_t)_r', 4)} cpu->cf = cpu->of = (_r != (int64_t)(int32_t)_r); }}"
                if sz == 2:
                    return f"{{ int32_t _r = (int32_t)(int16_t){read_op(ops[1], 2)} * (int16_t){fmt_imm(ops[2], 2)}; {write_op(ops[0], '(uint16_t)_r', 2)} cpu->cf = cpu->of = (_r != (int32_t)(int16_t)_r); }}"
        if mnem == "div":
            sz = infer_size(ops[0]) or 4
            if sz == 4:
                return f"{{ uint64_t _n = ((uint64_t)cpu->edx << 32) | cpu->eax; uint32_t _d = {read_op(ops[0], 4)}; if (!_d) {{ cpu->exit_reason = 3; cpu->unimpl_eip = 0x{addr:x}u; cpu->unimpl_msg = \"div0\"; return; }} cpu->eax = (uint32_t)(_n / _d); cpu->edx = (uint32_t)(_n % _d); }}"
            if sz == 2:
                return f"{{ uint32_t _n = ((uint32_t)GET_16(cpu->edx) << 16) | GET_16(cpu->eax); uint16_t _d = {read_op(ops[0], 2)}; SET_16(cpu->eax, _n / _d); SET_16(cpu->edx, _n % _d); }}"
            if sz == 1:
                return f"{{ uint16_t _n = GET_16(cpu->eax); uint8_t _d = {read_op(ops[0], 1)}; SET_LO8(cpu->eax, _n / _d); SET_HI8(cpu->eax, _n % _d); }}"
        if mnem == "idiv":
            sz = infer_size(ops[0]) or 4
            if sz == 4:
                return f"{{ int64_t _n = ((int64_t)(int32_t)cpu->edx << 32) | cpu->eax; int32_t _d = (int32_t){read_op(ops[0], 4)}; if (!_d) {{ cpu->exit_reason = 3; cpu->unimpl_eip = 0x{addr:x}u; cpu->unimpl_msg = \"idiv0\"; return; }} cpu->eax = (uint32_t)(_n / _d); cpu->edx = (uint32_t)(_n % _d); }}"
            if sz == 2:
                return f"{{ int32_t _n = ((int32_t)(int16_t)GET_16(cpu->edx) << 16) | GET_16(cpu->eax); int16_t _d = (int16_t){read_op(ops[0], 2)}; SET_16(cpu->eax, _n / _d); SET_16(cpu->edx, _n % _d); }}"
            if sz == 1:
                return f"{{ int16_t _n = (int16_t)GET_16(cpu->eax); int8_t _d = (int8_t){read_op(ops[0], 1)}; SET_LO8(cpu->eax, _n / _d); SET_HI8(cpu->eax, _n % _d); }}"

        # x87 FPU
        if mnem == "fldz":
            return "fpu_push(cpu, 0.0);"
        if mnem == "fld1":
            return "fpu_push(cpu, 1.0);"
        if mnem == "fldpi":
            return "fpu_push(cpu, 3.14159265358979323846);"
        if mnem == "fldl2e":
            return "fpu_push(cpu, 1.44269504088896340736);"
        if mnem == "fldlg2":
            return "fpu_push(cpu, 0.30102999566398119521);"
        if mnem == "fldln2":
            return "fpu_push(cpu, 0.69314718055994530942);"
        if mnem == "fld":
            if is_mem(ops[0]):
                return f"fpu_push(cpu, {read_fpu_mem(ops[0])});"
            return f"{{ double _v = ST({st_idx(ops[0])}); fpu_push(cpu, _v); }}"
        if mnem == "fild":
            return f"fpu_push(cpu, {read_int_mem_as_double(ops[0])});"
        if mnem in ("fst", "fstp"):
            pop = mnem == "fstp"
            if is_mem(ops[0]):
                sz = infer_size(ops[0])
                a = parse_mem_addr(ops[0])
                val = "fpu_pop(cpu)" if pop else "ST(0)"
                if sz == 4:
                    return f"wf32(cpu, {a}, (float){val});"
                if sz == 8:
                    return f"wf64(cpu, {a}, {val});"
                if sz == 10:
                    return f"wf80(cpu, {a}, {val});"
            else:
                i = st_idx(ops[0])
                if pop:
                    return f"{{ double _v = ST(0); ST({i}) = _v; (void)fpu_pop(cpu); }}"
                return f"ST({i}) = ST(0);"
        if mnem in ("fist", "fistp", "fisttp"):
            sz = infer_size(ops[0])
            a = parse_mem_addr(ops[0])
            pop = mnem != "fist"
            rnd = "trunc" if mnem == "fisttp" else "fpu_round"
            val = "fpu_pop(cpu)" if pop else "ST(0)"
            fn = f"trunc({val})" if mnem == "fisttp" else f"fpu_round(cpu, {val})"
            if sz == 2:
                return f"w16(cpu, {a}, (uint16_t)(int16_t){fn});"
            if sz == 4:
                return f"w32(cpu, {a}, (uint32_t)(int32_t){fn});"
            if sz == 8:
                return f"w64(cpu, {a}, (uint64_t)(int64_t){fn});"
        if mnem == "fxch":
            i = st_idx(ops[0]) if ops else 1
            return f"{{ double _t = ST(0); ST(0) = ST({i}); ST({i}) = _t; }}"
        if mnem == "fchs":
            return "ST(0) = -ST(0);"
        if mnem == "fabs":
            return "ST(0) = fabs(ST(0));"
        if mnem == "fsqrt":
            return "ST(0) = sqrt(ST(0));"
        if mnem == "fsin":
            return "ST(0) = sin(ST(0));"
        if mnem == "fcos":
            return "ST(0) = cos(ST(0));"
        if mnem == "fptan":
            return "ST(0) = tan(ST(0)); fpu_push(cpu, 1.0);"
        if mnem == "fpatan":
            return "{ double _x = fpu_pop(cpu); ST(0) = atan2(ST(0), _x); }"
        if mnem == "f2xm1":
            return "ST(0) = exp2(ST(0)) - 1.0;"
        if mnem == "fscale":
            return "ST(0) = ldexp(ST(0), (int)trunc(ST(1)));"
        if mnem == "fyl2x":
            return "{ double _x = fpu_pop(cpu); ST(0) = ST(0) * log2(_x); }"
        if mnem == "fprem":
            return "ST(0) = fmod(ST(0), ST(1)); cpu->fpu_sw &= ~0x0400u;"
        if mnem == "fprem1":
            return "ST(0) = remainder(ST(0), ST(1)); cpu->fpu_sw &= ~0x0400u;"
        if mnem == "frndint":
            return "ST(0) = fpu_round(cpu, ST(0));"
        if mnem in ("fadd", "faddp", "fsub", "fsubp", "fsubr", "fsubrp", "fmul", "fmulp", "fdiv", "fdivp", "fdivr", "fdivrp"):
            pop = mnem.endswith("p")
            base_op = mnem[:-1] if pop else mnem
            if len(ops) == 0:
                di, si = 1, 0
            elif len(ops) == 1:
                if is_mem(ops[0]):
                    v = read_fpu_mem(ops[0])
                    if base_op == "fadd": return f"ST(0) += {v};"
                    if base_op == "fsub": return f"ST(0) -= {v};"
                    if base_op == "fsubr": return f"ST(0) = ({v}) - ST(0);"
                    if base_op == "fmul": return f"ST(0) *= {v};"
                    if base_op == "fdiv": return f"ST(0) /= {v};"
                    if base_op == "fdivr": return f"ST(0) = ({v}) / ST(0);"
                di, si = st_idx(ops[0]), 0
            else:
                di, si = st_idx(ops[0]), st_idx(ops[1])
            p = " (void)fpu_pop(cpu);" if pop else ""
            if base_op == "fadd": return f"ST({di}) = ST({di}) + ST({si});{p}"
            if base_op == "fsub": return f"ST({di}) = ST({di}) - ST({si});{p}"
            if base_op == "fsubr": return f"ST({di}) = ST({si}) - ST({di});{p}"
            if base_op == "fmul": return f"ST({di}) = ST({di}) * ST({si});{p}"
            if base_op == "fdiv": return f"ST({di}) = ST({di}) / ST({si});{p}"
            if base_op == "fdivr": return f"ST({di}) = ST({si}) / ST({di});{p}"
        if mnem in ("fiadd", "fisub", "fisubr", "fimul", "fidiv", "fidivr"):
            v = read_int_mem_as_double(ops[0])
            if mnem == "fiadd": return f"ST(0) += {v};"
            if mnem == "fisub": return f"ST(0) -= {v};"
            if mnem == "fisubr": return f"ST(0) = ({v}) - ST(0);"
            if mnem == "fimul": return f"ST(0) *= {v};"
            if mnem == "fidiv": return f"ST(0) /= {v};"
            if mnem == "fidivr": return f"ST(0) = ({v}) / ST(0);"
        if mnem in ("fcom", "fcomp", "fcompp", "fucom", "fucomp", "fucompp"):
            pops = 2 if mnem.endswith("pp") else (1 if mnem.endswith("p") else 0)
            if not ops:
                rhs = "ST(1)"
            elif is_mem(ops[0]):
                rhs = read_fpu_mem(ops[0])
            else:
                rhs = f"ST({st_idx(ops[0])})"
            p = " (void)fpu_pop(cpu);" * pops
            return f"fpu_cmp(cpu, ST(0), {rhs});{p}"
        if mnem in ("ficom", "ficomp"):
            p = " (void)fpu_pop(cpu);" if mnem.endswith("p") else ""
            return f"fpu_cmp(cpu, ST(0), {read_int_mem_as_double(ops[0])});{p}"
        if mnem == "ftst":
            return "fpu_cmp(cpu, ST(0), 0.0);"
        if mnem == "fxam":
            return "{ double _v = ST(0); cpu->fpu_sw &= ~0x4700u; if (signbit(_v)) cpu->fpu_sw |= 0x0200u; if (isnan(_v)) cpu->fpu_sw |= 0x0100u; else if (isinf(_v)) cpu->fpu_sw |= 0x0500u; else if (_v == 0.0) cpu->fpu_sw |= 0x4000u; else cpu->fpu_sw |= 0x0400u; }"
        if mnem in ("fnstsw", "fstsw"):
            return write_op(ops[0], "fpu_sw_read(cpu)", 2)
        if mnem in ("fnstcw", "fstcw"):
            return write_op(ops[0], "cpu->fpu_cw", 2)
        if mnem == "fldcw":
            return f"cpu->fpu_cw = {read_op(ops[0], 2)};"
        if mnem == "fcmovb":
            return f"if (cpu->cf) ST(0) = ST({st_idx(ops[1])});"
        if mnem == "fcmove":
            return f"if (cpu->zf) ST(0) = ST({st_idx(ops[1])});"
        if mnem == "fcmovbe":
            return f"if (cpu->cf || cpu->zf) ST(0) = ST({st_idx(ops[1])});"
        if mnem == "fcmovnb":
            return f"if (!cpu->cf) ST(0) = ST({st_idx(ops[1])});"
        if mnem == "fcmovne":
            return f"if (!cpu->zf) ST(0) = ST({st_idx(ops[1])});"
        if mnem == "fcmovnbe":
            return f"if (!cpu->cf && !cpu->zf) ST(0) = ST({st_idx(ops[1])});"
        if mnem in ("fnsave", "fsave", "frstor", "fnstenv", "fldenv"):
            return ""
    except Exception:
        pass

    unimpl_counts[mnem] = unimpl_counts.get(mnem, 0) + 1
    esc = f"{mnem} {ops_str}".replace("\\", "\\\\").replace('"', '\\"')
    return f'cpu->exit_reason = 3; cpu->unimpl_eip = 0x{addr:x}u; cpu->unimpl_msg = "{esc}"; return;'


def main() -> None:
    t0 = time.perf_counter()
    _, entry_point, secs = load_exe_image()
    insns = parse_disasm()
    print(f"Parsed {len(insns)} instructions in {time.perf_counter()-t0:.2f}s")
    seeds = collect_seeds(insns, entry_point, secs)
    funcs, addr_to_fn = build_functions(insns, seeds, secs)
    print(f"Built {len(funcs)} functions ({len(addr_to_fn)} reachable instructions)")

    GEN_DIR.mkdir(parents=True, exist_ok=True)
    for old in GEN_DIR.glob("*.c"):
        old.unlink()

    unimpl: dict[str, int] = {}
    sorted_starts = [f[0] for f in funcs]
    fn_starts_set = set(sorted_starts)
    decls = ['#pragma once\n#include "../cpu.h"\n']
    dispatch_entries: list[tuple[int, int]] = []

    chunk_size = (len(funcs) + NUM_CHUNKS - 1) // NUM_CHUNKS
    for ci in range(NUM_CHUNKS):
        sub = funcs[ci * chunk_size : (ci + 1) * chunk_size]
        lines = ['#include "decls.h"\n']
        for fi, (f_start, visited, labels) in enumerate(sub):
            g_idx = ci * chunk_size + fi
            f_end = sorted_starts[g_idx + 1] if g_idx + 1 < len(sorted_starts) else CODE_END
            sorted_addrs = sorted(visited)
            for ai, addr in enumerate(sorted_addrs):
                nxt, pfx, mnem, ops_str = insns[addr]
                if mnem not in ("ret", "retf", "iretd", "hlt", "int3", "jmp", "call"):
                    if nxt in visited and ai + 1 < len(sorted_addrs) and sorted_addrs[ai + 1] != nxt:
                        labels.add(nxt)
            decls.append(f"void fn_{f_start:x}(CPU *cpu);\n")
            lines.append(f"void fn_{f_start:x}(CPU *cpu) {{\n")
            if len(labels) == 1 and f_start in labels:
                lines.append(f"  goto L_{f_start:x};\n")
            else:
                lines.append("  switch (cpu->eip) {\n")
                for lb in sorted(labels):
                    lines.append(f"    case 0x{lb:x}u: goto L_{lb:x};\n")
                lines.append("    default: cpu->exit_reason = 2; return;\n  }\n")
            for lb in labels:
                dispatch_entries.append((lb, f_start))

            for ai, addr in enumerate(sorted_addrs):
                nxt, pfx, mnem, ops_str = insns[addr]
                if addr in labels:
                    lines.append(f"L_{addr:x}:;\n")
                stmt = lift_insn(addr, nxt, pfx, mnem, ops_str, f_start, f_end, unimpl, fn_starts_set)
                if stmt:
                    lines.append(f"  {stmt}\n")
                # If instruction falls through outside visited range, bounce back to trampoline
                if mnem not in ("ret", "retf", "iretd", "hlt", "int3", "jmp", "call"):
                    if nxt not in visited:
                        lines.append(f"  cpu->eip = 0x{nxt:x}u; return;\n")
                    elif ai + 1 < len(sorted_addrs) and sorted_addrs[ai + 1] != nxt:
                        lines.append(f"  goto L_{nxt:x};\n")
            lines.append("}\n")
        (GEN_DIR / f"chunk_{ci:02d}.c").write_text("".join(lines))

    (GEN_DIR / "decls.h").write_text("".join(decls))
    dlines = ['#include "decls.h"\n\nvoid init_dispatch(void) {\n']
    for lb, f_start in dispatch_entries:
        if CODE_BASE <= lb < CODE_BASE + 0x085000:
            dlines.append(f"  dispatch_table[0x{lb - CODE_BASE:x}u] = fn_{f_start:x};\n")
    dlines.append("}\n")
    (GEN_DIR / "dispatch.c").write_text("".join(dlines))

    print(f"Wrote {NUM_CHUNKS} chunks + dispatch.c ({len(dispatch_entries)} dispatch entries) in {time.perf_counter()-t0:.2f}s")
    if unimpl:
        top = sorted(unimpl.items(), key=lambda kv: -kv[1])[:25]
        print(f"Unimplemented mnemonics ({sum(unimpl.values())} insns across {len(unimpl)} ops): {top}")
    else:
        print("ZERO unimplemented mnemonics!")


if __name__ == "__main__":
    main()
