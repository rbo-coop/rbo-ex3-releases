#pragma once
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <math.h>
#include <stdio.h>

#define CODE_BASE 0x401000u
#define CODE_SIZE 0x085000u
#define MAX_HOOKS 64

typedef struct {
    uint32_t begin;
    uint32_t end;
    uint32_t id;
} HookRange;

typedef struct CPU {
    uint8_t *ram;
    uint32_t eax, ecx, edx, ebx, esp, ebp, esi, edi, eip;
    uint32_t cf, pf, af, zf, sf, of, df;
    double st[8];
    int32_t top;
    uint16_t fpu_sw;
    uint16_t fpu_cw;
    uint32_t fs_base;
    uint32_t stop_addr;
    uint32_t exit_reason;   // 0=running/stop, 1=hook, 2=unmapped_code, 3=unimpl, 4=stopped
    uint32_t hit_hook_id;
    uint32_t unimpl_eip;
    uint32_t stop_requested;
    const char *unimpl_msg;
    uint32_t hook_count;
    HookRange hooks[MAX_HOOKS];
    uint64_t steps;
    uint32_t last_hook_eip;
    uint32_t skip_hook_once;
    uint8_t hook_bits[CODE_SIZE >> 3];
} CPU;

static inline int is_code_hooked(const CPU *c, uint32_t pc) {
    uint32_t off = pc - CODE_BASE;
    if (off >= CODE_SIZE) return 1;
    return (c->hook_bits[off >> 3] >> (off & 7)) & 1;
}

typedef void (*BlockFn)(CPU *cpu);
extern BlockFn dispatch_table[CODE_SIZE];
void init_dispatch(void);

// Safe unaligned guest RAM access (compiles to single ldr/str on ARM64).
static inline uint8_t  r8 (CPU *c, uint32_t a) { return c->ram[a]; }
static inline uint16_t r16(CPU *c, uint32_t a) { uint16_t v; memcpy(&v, c->ram + a, 2); return v; }
static inline uint32_t r32(CPU *c, uint32_t a) { uint32_t v; memcpy(&v, c->ram + a, 4); return v; }
static inline uint64_t r64(CPU *c, uint32_t a) { uint64_t v; memcpy(&v, c->ram + a, 8); return v; }
static inline float    rf32(CPU *c, uint32_t a){ float v;    memcpy(&v, c->ram + a, 4); return v; }
static inline double   rf64(CPU *c, uint32_t a){ double v;   memcpy(&v, c->ram + a, 8); return v; }
static inline double   rf80(CPU *c, uint32_t a){
    uint64_t mant = r64(c, a);
    uint16_t se = r16(c, a + 8);
    int sign = (se >> 15) & 1;
    int exp = se & 0x7fff;
    double v;
    if (exp == 0 && mant == 0) v = 0.0;
    else if (exp == 0x7fff) v = (mant & 0x7fffffffffffffffULL) ? NAN : INFINITY;
    else v = ldexp((double)mant, exp - 16383 - 63);
    return sign ? -v : v;
}

static inline void w8 (CPU *c, uint32_t a, uint8_t v)  { c->ram[a] = v; }
static inline void w16(CPU *c, uint32_t a, uint16_t v) { memcpy(c->ram + a, &v, 2); }
static inline void w32(CPU *c, uint32_t a, uint32_t v) { memcpy(c->ram + a, &v, 4); }
static inline void w64(CPU *c, uint32_t a, uint64_t v) { memcpy(c->ram + a, &v, 8); }
static inline void wf32(CPU *c, uint32_t a, float v)   { memcpy(c->ram + a, &v, 4); }
static inline void wf64(CPU *c, uint32_t a, double v)  { memcpy(c->ram + a, &v, 8); }
static inline void wf80(CPU *c, uint32_t a, double v)  {
    uint16_t sign = signbit(v) ? 0x8000u : 0u;
    double av = fabs(v);
    uint64_t mant = 0; uint16_t se = sign;
    if (isnan(av)) { se |= 0x7fffu; mant = 0xc000000000000000ULL; }
    else if (isinf(av)) { se |= 0x7fffu; mant = 0x8000000000000000ULL; }
    else if (av > 0.0) {
        int e = 0;
        double f = frexp(av, &e); // 0.5 <= f < 1.0
        mant = (uint64_t)ldexp(f, 64);
        int be = e - 1 + 16383;
        if (be < 0) { mant = 0; be = 0; }
        else if (be > 0x7fff) { be = 0x7fff; mant = 0x8000000000000000ULL; }
        se |= (uint16_t)be;
    }
    w64(c, a, mant); w16(c, a + 8, se);
}

// 8-bit / 16-bit sub-register helpers
#define GET_LO8(r)     ((uint8_t)((r) & 0xffu))
#define GET_HI8(r)     ((uint8_t)(((r) >> 8) & 0xffu))
#define GET_16(r)      ((uint16_t)((r) & 0xffffu))
#define SET_LO8(r, v)  ((r) = ((r) & 0xffffff00u) | ((uint8_t)(v)))
#define SET_HI8(r, v)  ((r) = ((r) & 0xffff00ffu) | ((uint32_t)((uint8_t)(v)) << 8))
#define SET_16(r, v)   ((r) = ((r) & 0xffff0000u) | ((uint16_t)(v)))

static inline void push32(CPU *c, uint32_t v) { c->esp -= 4; w32(c, c->esp, v); }
static inline uint32_t pop32(CPU *c) { uint32_t v = r32(c, c->esp); c->esp += 4; return v; }
static inline void push16(CPU *c, uint16_t v) { c->esp -= 2; w16(c, c->esp, v); }
static inline uint16_t pop16(CPU *c) { uint16_t v = r16(c, c->esp); c->esp += 2; return v; }

static inline uint32_t parity8(uint8_t x) {
    return (0x9669u >> ((x ^ (x >> 4)) & 0xfu)) & 1u;
}

static inline uint32_t eflags_read(CPU *c) {
    return 0x202u
        | (c->cf ? 1u : 0u)
        | (c->pf ? 4u : 0u)
        | (c->af ? 16u : 0u)
        | (c->zf ? 64u : 0u)
        | (c->sf ? 128u : 0u)
        | (c->df ? 1024u : 0u)
        | (c->of ? 2048u : 0u);
}

static inline void eflags_write(CPU *c, uint32_t f) {
    c->cf = (f >> 0) & 1u;
    c->pf = (f >> 2) & 1u;
    c->af = (f >> 4) & 1u;
    c->zf = (f >> 6) & 1u;
    c->sf = (f >> 7) & 1u;
    c->df = (f >> 10) & 1u;
    c->of = (f >> 11) & 1u;
}

// Arithmetic & flag helpers
static inline uint8_t op_add8(CPU *c, uint8_t a, uint8_t b, uint32_t ci) {
    uint32_t r = (uint32_t)a + b + ci;
    uint8_t res = (uint8_t)r;
    c->cf = r > 0xffu;
    c->of = ((~(a ^ b) & (a ^ res)) >> 7) & 1u;
    c->af = (((a ^ b ^ res) >> 4) & 1u);
    c->zf = (res == 0);
    c->sf = (res >> 7) & 1u;
    c->pf = parity8(res);
    return res;
}
static inline uint16_t op_add16(CPU *c, uint16_t a, uint16_t b, uint32_t ci) {
    uint32_t r = (uint32_t)a + b + ci;
    uint16_t res = (uint16_t)r;
    c->cf = r > 0xffffu;
    c->of = ((~(a ^ b) & (a ^ res)) >> 15) & 1u;
    c->af = (((a ^ b ^ res) >> 4) & 1u);
    c->zf = (res == 0);
    c->sf = (res >> 15) & 1u;
    c->pf = parity8((uint8_t)res);
    return res;
}
static inline uint32_t op_add32(CPU *c, uint32_t a, uint32_t b, uint32_t ci) {
    uint64_t r = (uint64_t)a + b + ci;
    uint32_t res = (uint32_t)r;
    c->cf = r > 0xffffffffULL;
    c->of = ((~(a ^ b) & (a ^ res)) >> 31) & 1u;
    c->af = (((a ^ b ^ res) >> 4) & 1u);
    c->zf = (res == 0);
    c->sf = (res >> 31) & 1u;
    c->pf = parity8((uint8_t)res);
    return res;
}
static inline uint8_t op_sub8(CPU *c, uint8_t a, uint8_t b, uint32_t ci) {
    uint32_t r = (uint32_t)a - b - ci;
    uint8_t res = (uint8_t)r;
    c->cf = (uint32_t)a < (uint32_t)b + ci;
    c->of = (((a ^ b) & (a ^ res)) >> 7) & 1u;
    c->af = (((a ^ b ^ res) >> 4) & 1u);
    c->zf = (res == 0);
    c->sf = (res >> 7) & 1u;
    c->pf = parity8(res);
    return res;
}
static inline uint16_t op_sub16(CPU *c, uint16_t a, uint16_t b, uint32_t ci) {
    uint32_t r = (uint32_t)a - b - ci;
    uint16_t res = (uint16_t)r;
    c->cf = (uint32_t)a < (uint32_t)b + ci;
    c->of = (((a ^ b) & (a ^ res)) >> 15) & 1u;
    c->af = (((a ^ b ^ res) >> 4) & 1u);
    c->zf = (res == 0);
    c->sf = (res >> 15) & 1u;
    c->pf = parity8((uint8_t)res);
    return res;
}
static inline uint32_t op_sub32(CPU *c, uint32_t a, uint32_t b, uint32_t ci) {
    uint64_t r = (uint64_t)a - b - ci;
    uint32_t res = (uint32_t)r;
    c->cf = (uint64_t)a < (uint64_t)b + ci;
    c->of = (((a ^ b) & (a ^ res)) >> 31) & 1u;
    c->af = (((a ^ b ^ res) >> 4) & 1u);
    c->zf = (res == 0);
    c->sf = (res >> 31) & 1u;
    c->pf = parity8((uint8_t)res);
    return res;
}
static inline uint8_t  op_inc8 (CPU *c, uint8_t a)  { uint32_t cf = c->cf; uint8_t r = op_add8(c, a, 1, 0); c->cf = cf; return r; }
static inline uint16_t op_inc16(CPU *c, uint16_t a) { uint32_t cf = c->cf; uint16_t r = op_add16(c, a, 1, 0); c->cf = cf; return r; }
static inline uint32_t op_inc32(CPU *c, uint32_t a) { uint32_t cf = c->cf; uint32_t r = op_add32(c, a, 1, 0); c->cf = cf; return r; }
static inline uint8_t  op_dec8 (CPU *c, uint8_t a)  { uint32_t cf = c->cf; uint8_t r = op_sub8(c, a, 1, 0); c->cf = cf; return r; }
static inline uint16_t op_dec16(CPU *c, uint16_t a) { uint32_t cf = c->cf; uint16_t r = op_sub16(c, a, 1, 0); c->cf = cf; return r; }
static inline uint32_t op_dec32(CPU *c, uint32_t a) { uint32_t cf = c->cf; uint32_t r = op_sub32(c, a, 1, 0); c->cf = cf; return r; }

static inline uint8_t  set_logic8 (CPU *c, uint8_t r)  { c->cf = 0; c->of = 0; c->zf = (r == 0); c->sf = (r >> 7) & 1u;  c->pf = parity8(r); return r; }
static inline uint16_t set_logic16(CPU *c, uint16_t r) { c->cf = 0; c->of = 0; c->zf = (r == 0); c->sf = (r >> 15) & 1u; c->pf = parity8((uint8_t)r); return r; }
static inline uint32_t set_logic32(CPU *c, uint32_t r) { c->cf = 0; c->of = 0; c->zf = (r == 0); c->sf = (r >> 31) & 1u; c->pf = parity8((uint8_t)r); return r; }

static inline uint8_t op_shl8(CPU *c, uint8_t a, uint32_t cnt) {
    cnt &= 31; if (!cnt) return a;
    c->cf = (cnt <= 8) ? ((a >> (8 - cnt)) & 1u) : 0;
    uint8_t r = (cnt < 8) ? (uint8_t)(a << cnt) : 0;
    if (cnt == 1) c->of = ((r >> 7) & 1u) ^ c->cf;
    c->zf = (r == 0); c->sf = (r >> 7) & 1u; c->pf = parity8(r);
    return r;
}
static inline uint16_t op_shl16(CPU *c, uint16_t a, uint32_t cnt) {
    cnt &= 31; if (!cnt) return a;
    c->cf = (cnt <= 16) ? ((a >> (16 - cnt)) & 1u) : 0;
    uint16_t r = (cnt < 16) ? (uint16_t)(a << cnt) : 0;
    if (cnt == 1) c->of = ((r >> 15) & 1u) ^ c->cf;
    c->zf = (r == 0); c->sf = (r >> 15) & 1u; c->pf = parity8((uint8_t)r);
    return r;
}
static inline uint32_t op_shl32(CPU *c, uint32_t a, uint32_t cnt) {
    cnt &= 31; if (!cnt) return a;
    c->cf = (a >> (32 - cnt)) & 1u;
    uint32_t r = a << cnt;
    if (cnt == 1) c->of = ((r >> 31) & 1u) ^ c->cf;
    c->zf = (r == 0); c->sf = (r >> 31) & 1u; c->pf = parity8((uint8_t)r);
    return r;
}
static inline uint8_t op_shr8(CPU *c, uint8_t a, uint32_t cnt) {
    cnt &= 31; if (!cnt) return a;
    c->cf = (cnt <= 8) ? ((a >> (cnt - 1)) & 1u) : 0;
    uint8_t r = (cnt < 8) ? (uint8_t)(a >> cnt) : 0;
    if (cnt == 1) c->of = (a >> 7) & 1u;
    c->zf = (r == 0); c->sf = (r >> 7) & 1u; c->pf = parity8(r);
    return r;
}
static inline uint16_t op_shr16(CPU *c, uint16_t a, uint32_t cnt) {
    cnt &= 31; if (!cnt) return a;
    c->cf = (cnt <= 16) ? ((a >> (cnt - 1)) & 1u) : 0;
    uint16_t r = (cnt < 16) ? (uint16_t)(a >> cnt) : 0;
    if (cnt == 1) c->of = (a >> 15) & 1u;
    c->zf = (r == 0); c->sf = (r >> 15) & 1u; c->pf = parity8((uint8_t)r);
    return r;
}
static inline uint32_t op_shr32(CPU *c, uint32_t a, uint32_t cnt) {
    cnt &= 31; if (!cnt) return a;
    c->cf = (a >> (cnt - 1)) & 1u;
    uint32_t r = a >> cnt;
    if (cnt == 1) c->of = (a >> 31) & 1u;
    c->zf = (r == 0); c->sf = (r >> 31) & 1u; c->pf = parity8((uint8_t)r);
    return r;
}
static inline uint8_t op_sar8(CPU *c, uint8_t a, uint32_t cnt) {
    cnt &= 31; if (!cnt) return a;
    int8_t sa = (int8_t)a;
    c->cf = (cnt < 8) ? ((sa >> (cnt - 1)) & 1) : ((sa >> 7) & 1);
    uint8_t r = (cnt < 8) ? (uint8_t)(sa >> cnt) : (uint8_t)(sa < 0 ? -1 : 0);
    if (cnt == 1) c->of = 0;
    c->zf = (r == 0); c->sf = (r >> 7) & 1u; c->pf = parity8(r);
    return r;
}
static inline uint16_t op_sar16(CPU *c, uint16_t a, uint32_t cnt) {
    cnt &= 31; if (!cnt) return a;
    int16_t sa = (int16_t)a;
    c->cf = (cnt < 16) ? ((sa >> (cnt - 1)) & 1) : ((sa >> 15) & 1);
    uint16_t r = (cnt < 16) ? (uint16_t)(sa >> cnt) : (uint16_t)(sa < 0 ? -1 : 0);
    if (cnt == 1) c->of = 0;
    c->zf = (r == 0); c->sf = (r >> 15) & 1u; c->pf = parity8((uint8_t)r);
    return r;
}
static inline uint32_t op_sar32(CPU *c, uint32_t a, uint32_t cnt) {
    cnt &= 31; if (!cnt) return a;
    int32_t sa = (int32_t)a;
    c->cf = (sa >> (cnt - 1)) & 1;
    uint32_t r = (uint32_t)(sa >> cnt);
    if (cnt == 1) c->of = 0;
    c->zf = (r == 0); c->sf = (r >> 31) & 1u; c->pf = parity8((uint8_t)r);
    return r;
}
static inline uint32_t op_rol32(CPU *c, uint32_t a, uint32_t cnt) {
    cnt &= 31; if (!cnt) return a;
    uint32_t r = (a << cnt) | (a >> (32 - cnt));
    c->cf = r & 1u;
    if (cnt == 1) c->of = ((r >> 31) & 1u) ^ c->cf;
    return r;
}
static inline uint32_t op_ror32(CPU *c, uint32_t a, uint32_t cnt) {
    cnt &= 31; if (!cnt) return a;
    uint32_t r = (a >> cnt) | (a << (32 - cnt));
    c->cf = (r >> 31) & 1u;
    if (cnt == 1) c->of = ((r >> 31) & 1u) ^ ((r >> 30) & 1u);
    return r;
}
static inline uint16_t op_rol16(CPU *c, uint16_t a, uint32_t cnt) {
    cnt &= 15; if (!cnt) return a;
    uint16_t r = (uint16_t)((a << cnt) | (a >> (16 - cnt)));
    c->cf = r & 1u;
    if (cnt == 1) c->of = ((r >> 15) & 1u) ^ c->cf;
    return r;
}
static inline uint16_t op_ror16(CPU *c, uint16_t a, uint32_t cnt) {
    cnt &= 15; if (!cnt) return a;
    uint16_t r = (uint16_t)((a >> cnt) | (a << (16 - cnt)));
    c->cf = (r >> 15) & 1u;
    if (cnt == 1) c->of = ((r >> 15) & 1u) ^ ((r >> 14) & 1u);
    return r;
}
static inline uint8_t op_rol8(CPU *c, uint8_t a, uint32_t cnt) {
    cnt &= 7; if (!cnt) return a;
    uint8_t r = (uint8_t)((a << cnt) | (a >> (8 - cnt)));
    c->cf = r & 1u;
    if (cnt == 1) c->of = ((r >> 7) & 1u) ^ c->cf;
    return r;
}
static inline uint8_t op_ror8(CPU *c, uint8_t a, uint32_t cnt) {
    cnt &= 7; if (!cnt) return a;
    uint8_t r = (uint8_t)((a >> cnt) | (a << (8 - cnt)));
    c->cf = (r >> 7) & 1u;
    if (cnt == 1) c->of = ((r >> 7) & 1u) ^ ((r >> 6) & 1u);
    return r;
}
static inline uint32_t op_shld32(CPU *c, uint32_t a, uint32_t b, uint32_t cnt) {
    cnt &= 31; if (!cnt) return a;
    c->cf = (a >> (32 - cnt)) & 1u;
    uint32_t r = (a << cnt) | (b >> (32 - cnt));
    if (cnt == 1) c->of = ((r >> 31) & 1u) ^ c->cf;
    c->zf = (r == 0); c->sf = (r >> 31) & 1u; c->pf = parity8((uint8_t)r);
    return r;
}
static inline uint32_t op_shrd32(CPU *c, uint32_t a, uint32_t b, uint32_t cnt) {
    cnt &= 31; if (!cnt) return a;
    c->cf = (a >> (cnt - 1)) & 1u;
    uint32_t r = (a >> cnt) | (b << (32 - cnt));
    if (cnt == 1) c->of = ((r >> 31) & 1u) ^ ((a >> 31) & 1u);
    c->zf = (r == 0); c->sf = (r >> 31) & 1u; c->pf = parity8((uint8_t)r);
    return r;
}
static inline uint32_t op_rcl32(CPU *c, uint32_t a, uint32_t cnt) {
    cnt = (cnt & 31);
    while (cnt--) {
        uint32_t nc = (a >> 31) & 1u;
        a = (a << 1) | c->cf;
        c->cf = nc;
    }
    return a;
}
static inline uint32_t op_rcr32(CPU *c, uint32_t a, uint32_t cnt) {
    cnt = (cnt & 31);
    while (cnt--) {
        uint32_t nc = a & 1u;
        a = (a >> 1) | (c->cf << 31);
        c->cf = nc;
    }
    return a;
}

// x87 FPU helpers
#define ST(i) (cpu->st[(cpu->top + (i)) & 7])
static inline void fpu_push(CPU *c, double v) { c->top = (c->top - 1) & 7; c->st[c->top] = v; }
static inline double fpu_pop(CPU *c) { double v = c->st[c->top]; c->top = (c->top + 1) & 7; return v; }
static inline void fpu_cmp(CPU *c, double a, double b) {
    c->fpu_sw &= (uint16_t)~0x4700u;
    if (isnan(a) || isnan(b)) c->fpu_sw |= 0x4500u;
    else if (a < b) c->fpu_sw |= 0x0100u;
    else if (a == b) c->fpu_sw |= 0x4000u;
}
static inline double fpu_round(CPU *c, double x) {
    switch ((c->fpu_cw >> 10) & 3) {
        case 1: return floor(x);
        case 2: return ceil(x);
        case 3: return trunc(x);
        default: return rint(x);
    }
}
static inline uint16_t fpu_sw_read(CPU *c) {
    return (uint16_t)((c->fpu_sw & ~0x3800u) | ((uint16_t)(c->top & 7) << 11));
}
