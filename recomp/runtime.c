#include "cpu.h"
#include <stdlib.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#define EX3_EXPORT __declspec(dllexport)
#else
#include <sys/mman.h>
#include <unistd.h>
#define EX3_EXPORT
#endif

BlockFn dispatch_table[CODE_SIZE];
static int dispatch_ready = 0;

EX3_EXPORT CPU *cpu_new(void) {
    if (!dispatch_ready) {
        init_dispatch();
        dispatch_ready = 1;
    }
    CPU *c = (CPU *)calloc(1, sizeof(CPU));
    if (!c) return NULL;
#ifdef _WIN32
    c->ram = (uint8_t *)VirtualAlloc(NULL, 0x100000000ULL, MEM_RESERVE, PAGE_NOACCESS);
    if (!c->ram) { free(c); return NULL; }
    SYSTEM_INFO si; GetSystemInfo(&si);
    uint64_t ps = (uint64_t)si.dwPageSize;
    uint64_t fs_lo = 0x7ffdf000ULL & ~(ps - 1);
    VirtualAlloc(c->ram + fs_lo, (SIZE_T)ps, MEM_COMMIT, PAGE_READWRITE);
#else
#ifndef MAP_NORESERVE
#define MAP_NORESERVE 0
#endif
    c->ram = (uint8_t *)mmap(NULL, 0x100000000ULL, PROT_NONE, MAP_PRIVATE | MAP_ANON | MAP_NORESERVE, -1, 0);
    if (c->ram == MAP_FAILED) {
        free(c);
        return NULL;
    }
    long ps = sysconf(_SC_PAGESIZE);
    uint64_t fs_lo = 0x7ffdf000ULL & ~(uint64_t)(ps - 1);
    mprotect(c->ram + fs_lo, (size_t)ps, PROT_READ | PROT_WRITE);
#endif
    c->fpu_cw = 0x027fu;
    c->top = 0;
    c->fs_base = 0x7ffdf000u;
    w32(c, c->fs_base + 0x18, c->fs_base); // self pointer
    return c;
}

EX3_EXPORT void cpu_free(CPU *c) {
    if (!c) return;
#ifdef _WIN32
    if (c->ram) VirtualFree(c->ram, 0, MEM_RELEASE);
#else
    if (c->ram && c->ram != MAP_FAILED) munmap(c->ram, 0x100000000ULL);
#endif
    free(c);
}

EX3_EXPORT int cpu_mem_map(CPU *c, uint32_t addr, uint32_t size) {
    if (!size) return 0;
#ifdef _WIN32
    SYSTEM_INFO si; GetSystemInfo(&si);
    uint64_t ps = (uint64_t)si.dwPageSize;
    uint64_t lo = (uint64_t)addr & ~(ps - 1);
    uint64_t hi = ((uint64_t)addr + (uint64_t)size + ps - 1) & ~(ps - 1);
    if (hi > 0x100000000ULL) hi = 0x100000000ULL;
    return VirtualAlloc(c->ram + lo, (SIZE_T)(hi - lo), MEM_COMMIT, PAGE_READWRITE) ? 0 : -1;
#else
    uint64_t ps = (uint64_t)sysconf(_SC_PAGESIZE);
    uint64_t lo = (uint64_t)addr & ~(ps - 1);
    uint64_t hi = ((uint64_t)addr + (uint64_t)size + ps - 1) & ~(ps - 1);
    if (hi > 0x100000000ULL) hi = 0x100000000ULL;
    return mprotect(c->ram + lo, (size_t)(hi - lo), PROT_READ | PROT_WRITE);
#endif
}

EX3_EXPORT void cpu_mem_write(CPU *c, uint32_t addr, const uint8_t *src, uint32_t size) {
    if (size) memcpy(c->ram + addr, src, size);
}

EX3_EXPORT void cpu_mem_read(CPU *c, uint32_t addr, uint8_t *dst, uint32_t size) {
    if (size) memcpy(dst, c->ram + addr, size);
}

EX3_EXPORT void *cpu_mem_ptr(CPU *c, uint32_t addr) {
    return c->ram + addr;
}

EX3_EXPORT uint32_t cpu_add_hook(CPU *c, uint32_t begin, uint32_t end, uint32_t id) {
    if (c->hook_count >= MAX_HOOKS) return 0;
    c->hooks[c->hook_count++] = (HookRange){begin, end, id};
    if (begin < CODE_BASE + CODE_SIZE && end >= CODE_BASE) {
        uint32_t lo = begin > CODE_BASE ? begin : CODE_BASE;
        uint32_t hi = end < CODE_BASE + CODE_SIZE - 1 ? end : CODE_BASE + CODE_SIZE - 1;
        for (uint32_t a = lo; a <= hi; a++) {
            uint32_t off = a - CODE_BASE;
            c->hook_bits[off >> 3] |= (uint8_t)(1u << (off & 7));
        }
    }
    return id;
}

EX3_EXPORT void cpu_stop(CPU *c) {
    c->stop_requested = 1;
}

// Run until stop_addr, a registered code hook, stop_requested, or error.
// Returns exit_reason: 0=stop_addr, 1=hook, 2=missing_target, 3=unimpl, 4=stop_requested.
EX3_EXPORT uint32_t cpu_run(CPU *c, uint32_t start, uint32_t stop_addr, uint32_t skip_hook) {
    c->eip = start;
    c->stop_addr = stop_addr;
    c->exit_reason = 0;
    c->stop_requested = 0;
    c->skip_hook_once = skip_hook;

    for (;;) {
        uint32_t pc = c->eip;
        if (pc == stop_addr) {
            c->exit_reason = 0;
            return 0;
        }
        if (c->stop_requested) {
            c->exit_reason = 4;
            return 4;
        }
        if (!c->skip_hook_once) {
            for (uint32_t i = 0; i < c->hook_count; i++) {
                if (pc >= c->hooks[i].begin && pc <= c->hooks[i].end) {
                    c->exit_reason = 1;
                    c->hit_hook_id = c->hooks[i].id;
                    return 1;
                }
            }
        } else {
            c->skip_hook_once = 0;
        }
        if (pc < CODE_BASE || pc >= CODE_BASE + CODE_SIZE) {
            c->exit_reason = 2;
            return 2;
        }
        BlockFn fn = dispatch_table[pc - CODE_BASE];
        if (!fn) {
            c->exit_reason = 2;
            return 2;
        }
        fn(c);
        if (c->exit_reason) return c->exit_reason;
    }
}
