/*
 * Native Win32 window, input, audio mixer, overlay, and online capture backend
 * for RBO EX3 (drop-in ABI match for EX3Window.m + capture.h + chat.h + invite.h).
 * Links only: user32, gdi32, winmm.
 */
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0600
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmsystem.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <math.h>

#define EX3_EXPORT __declspec(dllexport)

#define BASE_W 640
#define BASE_H 480
#define BASE_PIXELS (BASE_W * BASE_H)
#define AUDIO_RATE 22050
#define AUDIO_BLOCK 441
#define MAX_VOICES 64
#define FADE_SLOTS 128
#define PCM_RING_BLOCKS 32

/* ---- Window / Display state ---- */
static HWND g_hwnd = NULL;
static HFONT g_font = NULL;
static HFONT g_font_bold = NULL;
static volatile int g_closed = 0;
static int g_quality = 2; /* 2 = HD 1280x960 default */
static int g_fill = 1;    /* 1 = fill window/screen (no black bars), 0 = 4:3 pillarbox */
static int g_fullscreen = 0;
static DWORD g_saved_style = 0;
static RECT g_saved_rect = {0, 0, 1280, 960};
static int g_online_frames = 0;

/* Persistent offscreen DIBSection backbuffer for fast single-StretchBlt */
static HDC g_mem_dc = NULL;
static HBITMAP g_mem_bmp[2] = {NULL, NULL}; /* 0 = 640x480, 1 = 1280x960 */
static void *g_mem_bits[2] = {NULL, NULL};
static int g_fb_scale = 1;
static int g_fb_ready = 0;
/* Persistent window-sized offscreen backbuffer so overlays never flicker */
static HDC g_bb_dc = NULL;
static HBITMAP g_bb_bmp = NULL;
static HBITMAP g_bb_old = NULL;
static int g_bb_w = 0, g_bb_h = 0;

static void save_window_state(void) {
    FILE *f = fopen("work\\window_state.cfg", "w");
    if (!f) return;
    RECT r = g_fullscreen ? g_saved_rect : (RECT){100, 100, 1380, 820};
    if (!g_fullscreen && g_hwnd && !IsIconic(g_hwnd)) GetWindowRect(g_hwnd, &r);
    if (r.right - r.left < 320 || r.bottom - r.top < 240) {
        r.left = 100; r.top = 100; r.right = 1380; r.bottom = 820;
    }
    fprintf(f, "%d %d %d %ld %ld %ld %ld\n",
            g_fullscreen, g_fill, g_quality, r.left, r.top, r.right, r.bottom);
    fclose(f);
}

static int load_window_state(int *out_fs, RECT *out_rect) {
    FILE *f = fopen("work\\window_state.cfg", "r");
    if (!f) return 0;
    int fs = 0, fill = 1, qual = 2;
    long l = 0, t = 0, r = 0, b = 0;
    int ok = fscanf(f, "%d %d %d %ld %ld %ld %ld", &fs, &fill, &qual, &l, &t, &r, &b) == 7;
    fclose(f);
    if (!ok) return 0;
    g_fill = fill ? 1 : 0;
    (void)qual;
    g_quality = 2;
    *out_fs = fs ? 1 : 0;
    if (r - l >= 320 && b - t >= 240) {
        out_rect->left = l; out_rect->top = t; out_rect->right = r; out_rect->bottom = b;
        return 1;
    }
    return 0;
}

static void ensure_backbuffer(HDC hdc, int cw, int ch) {
    if (g_bb_dc && g_bb_bmp && g_bb_w == cw && g_bb_h == ch) return;
    if (!g_bb_dc) g_bb_dc = CreateCompatibleDC(hdc);
    if (!g_bb_dc) return;
    if (g_bb_bmp) {
        if (g_bb_old) SelectObject(g_bb_dc, g_bb_old);
        DeleteObject(g_bb_bmp);
        g_bb_bmp = NULL;
        g_bb_old = NULL;
    }
    g_bb_bmp = CreateCompatibleBitmap(hdc, cw, ch);
    if (g_bb_bmp) {
        g_bb_old = (HBITMAP)SelectObject(g_bb_dc, g_bb_bmp);
        g_bb_w = cw;
        g_bb_h = ch;
    } else {
        g_bb_w = g_bb_h = 0;
    }
}

static void ensure_dibs(HDC hdc) {
    if (g_mem_dc) return;
    g_mem_dc = CreateCompatibleDC(hdc);
    for (int s = 0; s < 2; s++) {
        int sw = BASE_W * (s + 1), sh = BASE_H * (s + 1);
        BITMAPINFO bmi;
        memset(&bmi, 0, sizeof(bmi));
        bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
        bmi.bmiHeader.biWidth = sw;
        bmi.bmiHeader.biHeight = -sh;
        bmi.bmiHeader.biPlanes = 1;
        bmi.bmiHeader.biBitCount = 32;
        bmi.bmiHeader.biCompression = BI_RGB;
        g_mem_bmp[s] = CreateDIBSection(g_mem_dc, &bmi, DIB_RGB_COLORS, &g_mem_bits[s], NULL, 0);
    }
}

/* FPS counter */
static LARGE_INTEGER g_qpf;
static double now_sec(void) {
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    return g_qpf.QuadPart ? (double)t.QuadPart / (double)g_qpf.QuadPart : 0.0;
}
static double g_fps_t0 = 0.0;
static int g_fps_frames = 0;
static int g_fps_shown = 0;
static int g_fps_visible = 1;

/* ---- Input state ---- */
static int g_keys = 0;
static int g_taps = 0;
static int g_naming = 0;
static int g_direct_name = 0;
static unsigned char g_name_q[32];
static unsigned g_name_head = 0, g_name_tail = 0;

/* ---- Overlays (chat, party status, toast, invite) ---- */
static CRITICAL_SECTION g_ui_cs;
static int g_cs_init = 0;
static char g_party_status[256] = "";
static char g_toast[256] = "";
static double g_toast_until = 0.0;
static char g_chat_lines[8][256];
static int g_chat_count = 0;
static double g_chat_until = 0.0;
static int g_chat_open = 0;
static char g_chat_draft[164] = "";
static int g_chat_draft_len = 0;
static int g_chat_eat_char = 0;
static char g_chat_out[8][256];
static int g_chat_out_head = 0, g_chat_out_tail = 0;
static char g_invite_text[512] = "";
static char g_invite_url[256] = "";
static int g_invite_visible = 0;

static void ensure_cs(void) {
    if (!g_cs_init) {
        InitializeCriticalSection(&g_ui_cs);
        QueryPerformanceFrequency(&g_qpf);
        g_cs_init = 1;
    }
}

/* ---- Online capture ring buffer ---- */
static CRITICAL_SECTION g_cap_cs;
static CONDITION_VARIABLE g_cap_cv;
static int g_cap_init = 0;
static uint32_t g_cap_buf[2][BASE_PIXELS * 4];
static int g_cap_scale[2] = {1, 1};
static int g_cap_idx = 0;
static unsigned g_cap_serial = 0;
static double g_cap_last_t = 0.0;

static int16_t g_pcm_ring[PCM_RING_BLOCKS][AUDIO_BLOCK];
static volatile LONG g_pcm_head = 0;
static volatile LONG g_pcm_tail = 0;

static void ensure_cap(void) {
    if (!g_cap_init) {
        InitializeCriticalSection(&g_cap_cs);
        InitializeConditionVariable(&g_cap_cv);
        g_cap_init = 1;
    }
}

static void push_frame_capture(const void *pixels, int scale) {
    if (!pixels || (scale != 1 && scale != 2)) return;
    ensure_cap();
    double t = now_sec();
    int cur_scale = g_cap_scale[g_cap_idx];
    if (scale == cur_scale && g_cap_serial > 0 && (t - g_cap_last_t) < 0.0155) return;
    int next = 1 - g_cap_idx;
    size_t bytes = (size_t)BASE_PIXELS * (size_t)scale * (size_t)scale * 4u;
    memcpy(g_cap_buf[next], pixels, bytes);
    g_cap_scale[next] = scale;
    EnterCriticalSection(&g_cap_cs);
    g_cap_idx = next;
    g_cap_serial++;
    g_cap_last_t = t;
    WakeAllConditionVariable(&g_cap_cv);
    LeaveCriticalSection(&g_cap_cs);
}

/* ---- Audio mixer (WAV PCM 16-bit mono/stereo -> 22050 Hz mono) ---- */
typedef struct {
    int active;
    int channel;
    int loop;
    int16_t *samples;
    int count;
    int rate;
    int channels;
    double pos;
    float gain;
    /* optional follow-up cue */
    uint8_t *follow_data;
    int follow_len;
} Voice;

typedef struct {
    int kind;
    int channel;
    float cur_cb, target_cb, step_cb;
    int state;
    int stop_when_done;
} Fade;

static CRITICAL_SECTION g_aud_cs;
static int g_aud_init = 0;
static int g_aud_muted = 0;
static Voice g_voices[MAX_VOICES];
static Fade g_fades[FADE_SLOTS];
static HWAVEOUT g_wo = NULL;
static HANDLE g_aud_thread = NULL;
static volatile int g_aud_stop = 0;

/* Incoming mono 22050 Hz PCM ring buffer for native stream guest */
#define IN_PCM_MASK 8191
static int16_t g_in_pcm[8192];
static volatile LONG g_in_pcm_head = 0;
static volatile LONG g_in_pcm_tail = 0;

static void free_voice(Voice *v) {
    if (v->samples) { free(v->samples); v->samples = NULL; }
    if (v->follow_data) { free(v->follow_data); v->follow_data = NULL; }
    v->active = 0;
    v->count = 0;
    v->follow_len = 0;
}

static int decode_wav(const uint8_t *data, int len, int16_t **out_pcm, int *out_frames, int *out_rate, int *out_ch) {
    if (!data || len < 44) return 0;
    if (memcmp(data, "RIFF", 4) != 0 || memcmp(data + 8, "WAVE", 4) != 0) return 0;
    int pos = 12;
    uint16_t fmt = 0, ch = 0, bits = 0;
    uint32_t rate = 0;
    const uint8_t *pcm = NULL;
    int pcm_bytes = 0;
    while (pos + 8 <= len) {
        uint32_t sz;
        memcpy(&sz, data + pos + 4, 4);
        if (pos + 8 + (int)sz > len) break;
        if (memcmp(data + pos, "fmt ", 4) == 0 && sz >= 16) {
            memcpy(&fmt, data + pos + 8, 2);
            memcpy(&ch, data + pos + 10, 2);
            memcpy(&rate, data + pos + 12, 4);
            memcpy(&bits, data + pos + 22, 2);
        } else if (memcmp(data + pos, "data", 4) == 0) {
            pcm = data + pos + 8;
            pcm_bytes = (int)sz;
        }
        pos += 8 + (int)sz + (sz & 1);
    }
    if (!pcm || fmt != 1 || (ch != 1 && ch != 2) || (bits != 8 && bits != 16) || rate < 4000 || rate > 96000) return 0;
    int frames = pcm_bytes / (ch * (bits / 8));
    if (frames <= 0) return 0;
    int16_t *buf = (int16_t *)malloc((size_t)frames * (size_t)ch * sizeof(int16_t));
    if (!buf) return 0;
    if (bits == 16) {
        memcpy(buf, pcm, (size_t)frames * (size_t)ch * 2u);
    } else {
        for (int i = 0; i < frames * ch; i++) buf[i] = (int16_t)(((int)pcm[i] - 128) << 8);
    }
    *out_pcm = buf; *out_frames = frames; *out_rate = (int)rate; *out_ch = (int)ch;
    return 1;
}

static float cb_to_gain(float cb) {
    if (cb >= 0.0f) return 1.0f;
    if (cb <= -9500.0f) return 0.0f;
    float g = powf(10.0f, cb / 2000.0f);
    return g < 0.0f ? 0.0f : (g > 1.0f ? 1.0f : g);
}

static float fade_gain_for(int channel) {
    float g = 1.0f;
    for (int i = 0; i < FADE_SLOTS; i++) {
        if (g_fades[i].state && g_fades[i].channel == channel) {
            g *= cb_to_gain(g_fades[i].cur_cb);
        }
    }
    return g;
}

static float soft_limit(float x) {
    const float knee = 23500.0f;
    const float headroom = 32767.0f - knee;
    if (x > knee) {
        float over = (x - knee) / headroom;
        return knee + headroom * (over / (1.0f + over));
    }
    if (x < -knee) {
        float over = (-x - knee) / headroom;
        return -knee - headroom * (over / (1.0f + over));
    }
    return x;
}

static void mix_block(int16_t *out) {
    float bgm_acc[AUDIO_BLOCK];
    float sfx_acc[AUDIO_BLOCK];
    memset(bgm_acc, 0, sizeof(bgm_acc));
    memset(sfx_acc, 0, sizeof(sfx_acc));
    int active_sfx = 0;
    EnterCriticalSection(&g_aud_cs);
    const float ticks_per_block = (float)AUDIO_BLOCK * 60.0f / (float)AUDIO_RATE;
    for (int i = 0; i < FADE_SLOTS; i++) {
        Fade *f = &g_fades[i];
        if (f->state != 1) continue;
        float next = f->cur_cb + f->step_cb * ticks_per_block;
        int done = 0;
        if (f->step_cb < 0.0f) {
            if (next <= f->target_cb) { next = f->target_cb; done = 1; }
        } else if (f->step_cb > 0.0f) {
            if (next >= f->target_cb) { next = f->target_cb; done = 1; }
        } else {
            next = f->target_cb;
            done = 1;
        }
        if (next > 0.0f) next = 0.0f;
        if (next < -10000.0f) next = -10000.0f;
        f->cur_cb = next;
        if (done) {
            if (f->stop_when_done == 1) {
                for (int vi = 0; vi < MAX_VOICES; vi++) {
                    if (g_voices[vi].active && g_voices[vi].channel == f->channel) {
                        free_voice(&g_voices[vi]);
                    }
                }
                f->state = 0;
                f->cur_cb = 0.0f;
                f->stop_when_done = 0;
            } else {
                f->state = 2;
            }
        }
    }
    for (int vi = 0; vi < MAX_VOICES; vi++) {
        Voice *v = &g_voices[vi];
        if (!v->active || !v->samples) continue;
        float *dst_acc = (v->channel < 0) ? bgm_acc : sfx_acc;
        if (v->channel >= 0) active_sfx++;
        float gain = v->gain * fade_gain_for(v->channel);
        double ratio = (double)v->rate / (double)AUDIO_RATE;
        for (int i = 0; i < AUDIO_BLOCK; i++) {
            int idx = (int)v->pos;
            if (idx >= v->count) {
                if (v->loop) {
                    v->pos -= (double)v->count;
                    idx = (int)v->pos;
                    if (idx < 0 || idx >= v->count) idx = 0;
                } else if (v->follow_data && v->follow_len > 0) {
                    int16_t *np = NULL; int nf = 0, nr = 0, nc = 0;
                    if (decode_wav(v->follow_data, v->follow_len, &np, &nf, &nr, &nc)) {
                        free(v->samples); free(v->follow_data);
                        v->samples = np; v->count = nf; v->rate = nr; v->channels = nc;
                        v->follow_data = NULL; v->follow_len = 0;
                        v->pos = 0.0; v->loop = 1;
                        ratio = (double)v->rate / (double)AUDIO_RATE;
                        idx = 0;
                    } else {
                        free_voice(v);
                        break;
                    }
                } else {
                    free_voice(v);
                    break;
                }
            }
            float s;
            if (v->channels == 1) s = (float)v->samples[idx];
            else s = 0.5f * ((float)v->samples[idx * 2] + (float)v->samples[idx * 2 + 1]);
            dst_acc[i] += s * gain;
            v->pos += ratio;
        }
    }
    LeaveCriticalSection(&g_aud_cs);
    float sfx_scale = (active_sfx > 2) ? (1.0f / sqrtf((float)active_sfx * 0.5f)) : 1.0f;
    float acc[AUDIO_BLOCK];
    for (int i = 0; i < AUDIO_BLOCK; i++) {
        acc[i] = bgm_acc[i] + sfx_acc[i] * sfx_scale;
    }
    if (!g_aud_muted) {
        LONG ih = g_in_pcm_head;
        LONG it = g_in_pcm_tail;
        for (int i = 0; i < AUDIO_BLOCK && ih < it; i++, ih++) {
            acc[i] += (float)g_in_pcm[ih & IN_PCM_MASK];
        }
        InterlockedExchange(&g_in_pcm_head, ih);
    } else {
        InterlockedExchange(&g_in_pcm_head, g_in_pcm_tail);
    }
    for (int i = 0; i < AUDIO_BLOCK; i++) {
        float x = g_aud_muted ? 0.0f : soft_limit(acc[i]);
        if (x > 32767.0f) x = 32767.0f;
        else if (x < -32768.0f) x = -32768.0f;
        out[i] = (int16_t)x;
    }
    /* Push to online PCM ring */
    LONG tail = g_pcm_tail;
    LONG head = g_pcm_head;
    if (tail - head >= PCM_RING_BLOCKS) InterlockedIncrement(&g_pcm_head);
    memcpy(g_pcm_ring[tail & (PCM_RING_BLOCKS - 1)], out, AUDIO_BLOCK * sizeof(int16_t));
    InterlockedIncrement(&g_pcm_tail);
}

EX3_EXPORT void pushStreamPCM(const int16_t *pcm, int count) {
    if (!pcm || count <= 0) return;
    if (count > 4096) count = 4096;
    LONG tail = g_in_pcm_tail;
    LONG head = g_in_pcm_head;
    /* Keep stream audio within ~100ms (2205 samples at 22050 Hz) to avoid drift after jitter. */
    if (tail - head + count > 2205) {
        InterlockedExchange(&g_in_pcm_head, tail + count - 2205);
    }
    for (int i = 0; i < count; i++) {
        g_in_pcm[(tail + i) & IN_PCM_MASK] = pcm[i];
    }
    InterlockedExchange(&g_in_pcm_tail, tail + count);
}

static DWORD WINAPI audio_thread_fn(LPVOID arg) {
    (void)arg;
    WAVEFORMATEX wf;
    memset(&wf, 0, sizeof(wf));
    wf.wFormatTag = WAVE_FORMAT_PCM;
    wf.nChannels = 1;
    wf.nSamplesPerSec = AUDIO_RATE;
    wf.wBitsPerSample = 16;
    wf.nBlockAlign = 2;
    wf.nAvgBytesPerSec = AUDIO_RATE * 2;
    HANDLE ev = CreateEventW(NULL, FALSE, FALSE, NULL);
    int use_wo = (!g_aud_muted && waveOutOpen(&g_wo, WAVE_MAPPER, &wf, (DWORD_PTR)ev, 0, CALLBACK_EVENT) == MMSYSERR_NOERROR);
    enum { NBUF = 4 };
    int16_t bufs[NBUF][AUDIO_BLOCK];
    WAVEHDR hdrs[NBUF];
    memset(hdrs, 0, sizeof(hdrs));
    if (use_wo) {
        for (int i = 0; i < NBUF; i++) {
            memset(bufs[i], 0, sizeof(bufs[i]));
            hdrs[i].lpData = (LPSTR)bufs[i];
            hdrs[i].dwBufferLength = AUDIO_BLOCK * 2;
            waveOutPrepareHeader(g_wo, &hdrs[i], sizeof(WAVEHDR));
            waveOutWrite(g_wo, &hdrs[i], sizeof(WAVEHDR));
        }
        while (!g_aud_stop) {
            WaitForSingleObject(ev, 25);
            for (int i = 0; i < NBUF; i++) {
                if (hdrs[i].dwFlags & WHDR_DONE) {
                    mix_block(bufs[i]);
                    waveOutWrite(g_wo, &hdrs[i], sizeof(WAVEHDR));
                }
            }
        }
        waveOutReset(g_wo);
        for (int i = 0; i < NBUF; i++) waveOutUnprepareHeader(g_wo, &hdrs[i], sizeof(WAVEHDR));
        waveOutClose(g_wo);
        g_wo = NULL;
    } else {
        int16_t tmp[AUDIO_BLOCK];
        while (!g_aud_stop) {
            mix_block(tmp);
            Sleep(20);
        }
    }
    if (ev) CloseHandle(ev);
    return 0;
}

static void ensure_audio(void) {
    if (g_aud_init) return;
    InitializeCriticalSection(&g_aud_cs);
    g_aud_muted = (getenv("EX3_TEST_MUTE") != NULL);
    memset(g_voices, 0, sizeof(g_voices));
    memset(g_fades, 0, sizeof(g_fades));
    for (int i = 0; i < FADE_SLOTS; i++) g_fades[i].cur_cb = 0.0f;
    g_aud_stop = 0;
    g_aud_thread = CreateThread(NULL, 0, audio_thread_fn, NULL, 0, NULL);
    g_aud_init = 1;
}

/* ---- Helpers ---- */
static void copy_to_clipboard(const char *utf8) {
    if (!utf8 || !utf8[0]) return;
    int wlen = MultiByteToWideChar(CP_UTF8, 0, utf8, -1, NULL, 0);
    if (wlen <= 0) return;
    if (!OpenClipboard(g_hwnd)) return;
    EmptyClipboard();
    HGLOBAL hg = GlobalAlloc(GMEM_MOVEABLE, (size_t)wlen * sizeof(wchar_t));
    if (hg) {
        wchar_t *dst = (wchar_t *)GlobalLock(hg);
        if (dst) {
            MultiByteToWideChar(CP_UTF8, 0, utf8, -1, dst, wlen);
            GlobalUnlock(hg);
            SetClipboardData(CF_UNICODETEXT, hg);
        } else {
            GlobalFree(hg);
        }
    }
    CloseClipboard();
}

static void toggle_fullscreen(void) {
    if (!g_hwnd) return;
    if (!g_fullscreen) {
        g_saved_style = (DWORD)GetWindowLongPtrW(g_hwnd, GWL_STYLE);
        GetWindowRect(g_hwnd, &g_saved_rect);
        MONITORINFO mi;
        mi.cbSize = sizeof(mi);
        if (GetMonitorInfoW(MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTONEAREST), &mi)) {
            SetWindowLongPtrW(g_hwnd, GWL_STYLE, g_saved_style & ~(WS_OVERLAPPEDWINDOW));
            SetWindowPos(g_hwnd, HWND_TOP,
                         mi.rcMonitor.left, mi.rcMonitor.top,
                         mi.rcMonitor.right - mi.rcMonitor.left,
                         mi.rcMonitor.bottom - mi.rcMonitor.top,
                         SWP_NOOWNERZORDER | SWP_FRAMECHANGED);
            g_fullscreen = 1;
        }
    } else {
        SetWindowLongPtrW(g_hwnd, GWL_STYLE, g_saved_style);
        SetWindowPos(g_hwnd, NULL,
                     g_saved_rect.left, g_saved_rect.top,
                     g_saved_rect.right - g_saved_rect.left,
                     g_saved_rect.bottom - g_saved_rect.top,
                     SWP_NOZORDER | SWP_NOOWNERZORDER | SWP_FRAMECHANGED);
        g_fullscreen = 0;
    }
    save_window_state();
}

static HBRUSH g_pill_brush = NULL;
static HPEN g_pill_pen = NULL;

static void draw_pill(HDC hdc, int x, int y, const char *utf8, COLORREF fg, HFONT font, int align, int max_w) {
    if (!utf8 || !utf8[0]) return;
    wchar_t wbuf[1024];
    int n = MultiByteToWideChar(CP_UTF8, 0, utf8, -1, wbuf, 1024) - 1;
    if (n <= 0) return;
    HFONT old = (HFONT)SelectObject(hdc, font ? font : g_font);
    RECT rc = {0, 0, max_w > 0 ? max_w : 600, 0};
    DrawTextW(hdc, wbuf, n, &rc, DT_CALCRECT | DT_WORDBREAK | DT_NOPREFIX);
    int w = rc.right - rc.left + 16;
    int h = rc.bottom - rc.top + 8;
    int rx = (align & 1) ? (x - w) : x;
    int ry = (align & 2) ? (y - h) : y;
    if (ry < 8) ry = 8;
    RECT bg = {rx, ry, rx + w, ry + h};
    if (!g_pill_brush) g_pill_brush = CreateSolidBrush(RGB(20, 17, 28));
    if (!g_pill_pen) g_pill_pen = CreatePen(PS_SOLID, 1, RGB(140, 110, 56));
    HBRUSH obr = (HBRUSH)SelectObject(hdc, g_pill_brush);
    HPEN open = (HPEN)SelectObject(hdc, g_pill_pen);
    RoundRect(hdc, bg.left, bg.top, bg.right, bg.bottom, 6, 6);
    SelectObject(hdc, obr); SelectObject(hdc, open);
    SetBkMode(hdc, TRANSPARENT);
    SetTextColor(hdc, fg);
    RECT tr = {rx + 8, ry + 4, rx + w - 8, ry + h - 4};
    DrawTextW(hdc, wbuf, n, &tr, DT_WORDBREAK | DT_NOPREFIX);
    SelectObject(hdc, old);
}

static void paint_window(HDC screen_hdc) {
    RECT cr;
    GetClientRect(g_hwnd, &cr);
    int cw = cr.right - cr.left, ch = cr.bottom - cr.top;
    if (cw <= 0 || ch <= 0) return;
    double t = now_sec();
    int show_fps = (g_fps_visible && g_fps_shown > 0);
    EnterCriticalSection(&g_ui_cs);
    int has_overlay = show_fps || g_party_status[0] ||
        (g_toast[0] && t < g_toast_until) ||
        g_chat_open || (g_chat_count > 0 && t < g_chat_until) ||
        (g_invite_visible && g_invite_text[0]);
    if (!has_overlay && g_fill && g_fb_ready && g_mem_dc) {
        LeaveCriticalSection(&g_ui_cs);
        int si = g_fb_scale - 1;
        int sw = BASE_W * g_fb_scale, sh = BASE_H * g_fb_scale;
        SelectObject(g_mem_dc, g_mem_bmp[si]);
        SetStretchBltMode(screen_hdc, COLORONCOLOR);
        if (cw == sw && ch == sh) {
            BitBlt(screen_hdc, 0, 0, cw, ch, g_mem_dc, 0, 0, SRCCOPY);
        } else {
            StretchBlt(screen_hdc, 0, 0, cw, ch, g_mem_dc, 0, 0, sw, sh, SRCCOPY);
        }
        return;
    }
    LeaveCriticalSection(&g_ui_cs);
    ensure_backbuffer(screen_hdc, cw, ch);
    HDC hdc = (g_bb_dc && g_bb_bmp) ? g_bb_dc : screen_hdc;
    int dx = 0, dy = 0, dw = cw, dh = ch;
    if (!g_fill) {
        /* 4:3 pillarbox/letterbox */
        dh = (cw * 3) / 4;
        if (dh > ch) { dh = ch; dw = (ch * 4) / 3; }
        dx = (cw - dw) / 2; dy = (ch - dh) / 2;
        if (dx > 0) {
            HBRUSH blk = (HBRUSH)GetStockObject(BLACK_BRUSH);
            RECT l = {0, 0, dx, ch}, r = {dx + dw, 0, cw, ch};
            FillRect(hdc, &l, blk); FillRect(hdc, &r, blk);
        }
        if (dy > 0) {
            HBRUSH blk = (HBRUSH)GetStockObject(BLACK_BRUSH);
            RECT t_rc = {0, 0, cw, dy}, b = {0, dy + dh, cw, ch};
            FillRect(hdc, &t_rc, blk); FillRect(hdc, &b, blk);
        }
    }
    if (g_fb_ready && g_mem_dc) {
        int si = g_fb_scale - 1;
        int sw = BASE_W * g_fb_scale, sh = BASE_H * g_fb_scale;
        SelectObject(g_mem_dc, g_mem_bmp[si]);
        SetStretchBltMode(hdc, COLORONCOLOR);
        if (dw == sw && dh == sh) {
            BitBlt(hdc, dx, dy, dw, dh, g_mem_dc, 0, 0, SRCCOPY);
        } else {
            StretchBlt(hdc, dx, dy, dw, dh, g_mem_dc, 0, 0, sw, sh, SRCCOPY);
        }
    } else {
        FillRect(hdc, &cr, (HBRUSH)GetStockObject(BLACK_BRUSH));
    }

    /* FPS pill (top-left outside battle; in battle the HUD renders Modern/Original FPS in place) */
    if (show_fps) {
        char fbuf[32];
        snprintf(fbuf, sizeof(fbuf), "%d FPS", g_fps_shown);
        draw_pill(hdc, dx + 10, dy + 10, fbuf, RGB(242, 224, 178), g_font_bold, 0, 120);
    }
    EnterCriticalSection(&g_ui_cs);
    if (g_party_status[0]) {
        int px = dx + (show_fps ? 92 : 10);
        draw_pill(hdc, px, dy + 10, g_party_status, RGB(242, 196, 100), g_font, 0, dw - (show_fps ? 102 : 20));
    }
    if (g_toast[0] && t < g_toast_until) {
        draw_pill(hdc, dx + 10, dy + 44, g_toast, RGB(255, 220, 130), g_font, 0, dw - 20);
    }
    if (g_chat_open || (g_chat_count > 0 && t < g_chat_until)) {
        char all[2048] = "";
        int off = 0;
        for (int i = 0; i < g_chat_count; i++) {
            off += snprintf(all + off, sizeof(all) - (size_t)off, "%s%s", i ? "\n" : "", g_chat_lines[i]);
            if (off >= (int)sizeof(all) - 1) break;
        }
        if (g_chat_open) {
            snprintf(all + off, sizeof(all) - (size_t)off, "%s> %s_", off ? "\n" : "", g_chat_draft);
        }
        draw_pill(hdc, dx + 10, dy + dh - 16, all, RGB(243, 234, 216), g_font, 2, dw / 2);
    }
    if (g_invite_visible && g_invite_text[0]) {
        char card[640];
        snprintf(card, sizeof(card), "INVITE COPIED\n\n%s\n\nPress Esc or Ctrl+I to close", g_invite_text);
        draw_pill(hdc, dx + dw / 2 - 200, dy + dh / 2 - 70, card, RGB(242, 196, 100), g_font_bold, 0, 400);
    }
    LeaveCriticalSection(&g_ui_cs);
    if (hdc != screen_hdc) {
        BitBlt(screen_hdc, 0, 0, cw, ch, hdc, 0, 0, SRCCOPY);
    }
}

static int g_keymap[12] = {
    VK_RIGHT, VK_LEFT, VK_UP, VK_DOWN,
    'Z', 'X', 'C', 'V',
    'A', 'S', 'D', 'F'
};
static volatile int g_raw_key = -1;

EX3_EXPORT void setKeyMap(const int *codes, int count) {
    if (!codes || count <= 0) return;
    if (count > 12) count = 12;
    for (int i = 0; i < count; i++) {
        if (codes[i] > 0) g_keymap[i] = codes[i];
    }
    g_keys = 0;
}

EX3_EXPORT int popRawKey(void) {
    int k = g_raw_key;
    g_raw_key = -1;
    return k;
}

static int vk_mask(WPARAM vk) {
    if (vk == VK_RETURN) return 16;
    if (vk == VK_ESCAPE) return 0x10000;
    if (vk == VK_F2) return 0x200000;
    for (int i = 0; i < 12; i++) {
        if ((int)vk == g_keymap[i]) return 1 << i;
    }
    if (vk == '2') return 0x80000;
    if (vk == '3') return 0x100000;
    if (vk == 'K') return 0x20000;
    return 0;
}

static LRESULT CALLBACK wnd_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
        case WM_CLOSE:
            g_closed = 1;
            DestroyWindow(hwnd);
            return 0;
        case WM_DESTROY:
            save_window_state();
            AllowSetForegroundWindow(ASFW_ANY);
            g_closed = 1;
            g_aud_stop = 1;
            if (g_aud_thread) {
                WaitForSingleObject(g_aud_thread, 300);
                CloseHandle(g_aud_thread);
                g_aud_thread = NULL;
            }
            return 0;
        case WM_KILLFOCUS:
            g_keys = 0;
            g_taps = 0;
            return 0;
        case WM_SYSCOMMAND:
            if ((wp & 0xfff0) == SC_KEYMENU) return 0;
            break;
        case WM_PAINT: {
            PAINTSTRUCT ps;
            HDC hdc = BeginPaint(hwnd, &ps);
            paint_window(hdc);
            EndPaint(hwnd, &ps);
            return 0;
        }
        case WM_ERASEBKGND:
            return 1;
        case WM_SYSKEYDOWN:
            if (wp == VK_RETURN && (lp & (1 << 29))) { toggle_fullscreen(); return 0; }
            break;
        case WM_KEYDOWN: {
            int ctrl = (GetKeyState(VK_CONTROL) & 0x8000) != 0;
            int repeat = (lp & (1 << 30)) != 0;
            if (wp == VK_F11 && !repeat) { toggle_fullscreen(); return 0; }
            if (ctrl && wp == 'I' && !repeat && g_invite_text[0]) {
                EnterCriticalSection(&g_ui_cs);
                g_invite_visible = !g_invite_visible;
                LeaveCriticalSection(&g_ui_cs);
                if (g_invite_visible && g_invite_url[0]) copy_to_clipboard(g_invite_url);
                InvalidateRect(hwnd, NULL, FALSE);
                return 0;
            }
            if (!g_chat_open && g_invite_visible && wp == VK_ESCAPE && !repeat) {
                EnterCriticalSection(&g_ui_cs);
                g_invite_visible = 0;
                LeaveCriticalSection(&g_ui_cs);
                InvalidateRect(hwnd, NULL, FALSE);
                return 0;
            }
            if (g_naming && g_direct_name) {
                if (wp == VK_ESCAPE && g_name_tail - g_name_head < 32) { g_name_q[g_name_tail++ % 32] = 27; return 0; }
                if (wp == VK_BACK && g_name_tail - g_name_head < 32) { g_name_q[g_name_tail++ % 32] = 8; return 0; }
                if (wp == VK_RETURN && g_name_tail - g_name_head < 32) { g_name_q[g_name_tail++ % 32] = 13; return 0; }
                return 0;
            }
            if (g_chat_open) {
                EnterCriticalSection(&g_ui_cs);
                if (wp == VK_ESCAPE) { g_chat_open = 0; g_chat_draft_len = 0; g_chat_draft[0] = 0; }
                else if (wp == VK_BACK && g_chat_draft_len > 0) { g_chat_draft[--g_chat_draft_len] = 0; }
                else if (wp == VK_RETURN) {
                    if (g_chat_draft_len > 0 && g_chat_out_tail - g_chat_out_head < 8) {
                        strncpy(g_chat_out[g_chat_out_tail % 8], g_chat_draft, 255);
                        g_chat_out[g_chat_out_tail % 8][255] = 0;
                        g_chat_out_tail++;
                    }
                    g_chat_open = 0; g_chat_draft_len = 0; g_chat_draft[0] = 0;
                }
                g_chat_until = now_sec() + 8.0;
                LeaveCriticalSection(&g_ui_cs);
                return 0;
            }
            if (!g_naming && !ctrl && !repeat) {
                g_raw_key = (int)wp;
                if (wp == 'T') {
                    EnterCriticalSection(&g_ui_cs);
                    g_chat_open = 1; g_chat_eat_char = 1; g_chat_draft_len = 0; g_chat_draft[0] = 0; g_chat_until = now_sec() + 8.0;
                    LeaveCriticalSection(&g_ui_cs);
                    g_keys = 0;
                    return 0;
                }
                if (wp == '6' || wp == VK_F6) { g_fill = !g_fill; save_window_state(); InvalidateRect(g_hwnd, NULL, FALSE); }
            }
            int m = vk_mask(wp);
            if (m) { g_keys |= m; if (!repeat) g_taps |= m; return 0; }
            break;
        }
        case WM_KEYUP: {
            int m = vk_mask(wp);
            if (m) { g_keys &= ~m; return 0; }
            break;
        }
        case WM_CHAR: {
            unsigned ch = (unsigned)wp;
            if (ch >= 32 && ch < 127) {
                if (g_naming && g_direct_name) {
                    if (g_name_tail - g_name_head < 32) g_name_q[g_name_tail++ % 32] = (unsigned char)ch;
                    return 0;
                }
                if (g_chat_open) {
                    if (g_chat_eat_char) {
                        g_chat_eat_char = 0;
                        if (ch == 't' || ch == 'T') return 0;
                    }
                    EnterCriticalSection(&g_ui_cs);
                    if (g_chat_draft_len < 160) {
                        g_chat_draft[g_chat_draft_len++] = (char)ch;
                        g_chat_draft[g_chat_draft_len] = 0;
                    }
                    LeaveCriticalSection(&g_ui_cs);
                    return 0;
                }
            }
            break;
        }
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

/* ---- Exported API ---- */
EX3_EXPORT void openWindow(void) {
    ensure_cs();
    timeBeginPeriod(1);
    ensure_audio();
    if (g_hwnd) return;
    SetProcessDPIAware();
    HINSTANCE hi = GetModuleHandleW(NULL);
    WNDCLASSEXW wc;
    memset(&wc, 0, sizeof(wc));
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = wnd_proc;
    wc.hInstance = hi;
    wc.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    wc.lpszClassName = L"RBO_EX3_WINDOW";
    RegisterClassExW(&wc);
    int want_fs = 0;
    RECT saved_r = {0, 0, 0, 0};
    int has_saved = load_window_state(&want_fs, &saved_r);
    int wx = CW_USEDEFAULT, wy = CW_USEDEFAULT, ww, wh;
    if (has_saved && MonitorFromRect(&saved_r, MONITOR_DEFAULTTONULL) != NULL) {
        wx = saved_r.left; wy = saved_r.top;
        ww = saved_r.right - saved_r.left; wh = saved_r.bottom - saved_r.top;
        g_saved_rect = saved_r;
    } else {
        int init_w = 1280, init_h = 720;
        RECT wa;
        if (SystemParametersInfoW(SPI_GETWORKAREA, 0, &wa, 0)) {
            int max_w = ((wa.right - wa.left) * 90) / 100;
            int max_h = ((wa.bottom - wa.top) * 90) / 100;
            if (init_w > max_w) { init_h = (init_h * max_w) / init_w; init_w = max_w; }
            if (init_h > max_h) { init_w = (init_w * max_h) / init_h; init_h = max_h; }
        }
        RECT r = {0, 0, init_w, init_h};
        AdjustWindowRect(&r, WS_OVERLAPPEDWINDOW, FALSE);
        ww = r.right - r.left; wh = r.bottom - r.top;
    }
    g_hwnd = CreateWindowExW(0, L"RBO_EX3_WINDOW", L"RBO EX3", WS_OVERLAPPEDWINDOW,
                             wx, wy, ww, wh,
                             NULL, NULL, hi, NULL);
    g_font = CreateFontW(-14, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE, DEFAULT_CHARSET,
                         OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY,
                         DEFAULT_PITCH | FF_SWISS, L"Segoe UI");
    g_font_bold = CreateFontW(-14, 0, 0, 0, FW_BOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET,
                              OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY,
                              DEFAULT_PITCH | FF_SWISS, L"Segoe UI");
    if (want_fs && !g_fullscreen) toggle_fullscreen();
    ShowWindow(g_hwnd, SW_SHOWNORMAL);
    ShowWindow(g_hwnd, SW_SHOW);
    if (IsIconic(g_hwnd)) ShowWindow(g_hwnd, SW_RESTORE);
    SetWindowPos(g_hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW);
    SetWindowPos(g_hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW);
    SetForegroundWindow(g_hwnd);
    BringWindowToTop(g_hwnd);
    UpdateWindow(g_hwnd);
    g_fps_t0 = now_sec();
    g_fps_frames = 0;
}

EX3_EXPORT void caption(const char *text) {
    if (!g_hwnd) return;
    /* Keep the OS titlebar and Windows taskbar concise instead of showing long control hints. */
    if (text && (strncmp(text, "Save failed", 11) == 0 ||
                 strncmp(text, "Cannot read save", 16) == 0 ||
                 strncmp(text, "Build not saved", 15) == 0)) {
        char buf[128];
        snprintf(buf, sizeof(buf), "RBO EX3 - %.100s", text);
        wchar_t wbuf[128];
        if (MultiByteToWideChar(CP_UTF8, 0, buf, -1, wbuf, 128) > 0) {
            SetWindowTextW(g_hwnd, wbuf);
            return;
        }
    }
    SetWindowTextW(g_hwnd, L"RBO EX3");
}

EX3_EXPORT void presentSized(const void *pixels, int scale) {
    if (!pixels || (scale != 1 && scale != 2)) return;
    if (g_online_frames || g_cap_init) push_frame_capture(pixels, scale);
    g_fps_frames++;
    double t = now_sec();
    if (t - g_fps_t0 >= 0.5) {
        g_fps_shown = (int)((double)g_fps_frames / (t - g_fps_t0) + 0.5);
        g_fps_t0 = t;
        g_fps_frames = 0;
    }
    if (g_hwnd && !g_closed) {
        HDC hdc = GetDC(g_hwnd);
        if (hdc) {
            ensure_dibs(hdc);
            int si = scale - 1;
            if (g_mem_bits[si]) {
                size_t bytes = (size_t)BASE_PIXELS * (size_t)scale * (size_t)scale * 4u;
                memcpy(g_mem_bits[si], pixels, bytes);
                g_fb_scale = scale;
                g_fb_ready = 1;
            }
            paint_window(hdc);
            ReleaseDC(g_hwnd, hdc);
        }
    }
}

EX3_EXPORT void present(const void *pixels) { presentSized(pixels, 1); }
EX3_EXPORT void selectDisplayMode(int mode) { (void)mode; g_quality = 2; }
EX3_EXPORT int battleScale(void) { return 2; }
EX3_EXPORT void setFpsVisible(int visible) { g_fps_visible = visible ? 1 : 0; }
EX3_EXPORT void scheduleOnlineFrames(void) { g_online_frames = 1; (void)g_online_frames; }

EX3_EXPORT void nameEntry(int active) {
    if (active == g_naming) return;
    g_naming = active; g_direct_name = active;
    g_keys = 0; g_name_head = g_name_tail = 0;
}
EX3_EXPORT int typingName(void) { return g_naming && g_direct_name; }
EX3_EXPORT int nextNameKey(void) { return g_name_head == g_name_tail ? 0 : g_name_q[g_name_head++ % 32]; }

/* ---- Gamepad / Controller / Steam Deck (XInput + winmm fallback) ---- */
typedef struct {
    WORD wButtons;
    BYTE bLeftTrigger;
    BYTE bRightTrigger;
    SHORT sThumbLX;
    SHORT sThumbLY;
    SHORT sThumbRX;
    SHORT sThumbRY;
} EX3_XINPUT_GAMEPAD;

typedef struct {
    DWORD dwPacketNumber;
    EX3_XINPUT_GAMEPAD Gamepad;
} EX3_XINPUT_STATE;

typedef DWORD (WINAPI *PFN_XInputGetState)(DWORD, EX3_XINPUT_STATE *);
static PFN_XInputGetState g_xinput_get = NULL;
static int g_xinput_loaded = 0;
static int g_prev_pad0 = 0;
static int g_pad_mode[4] = {0, 0, 0, 0}; /* 0=disconnected, 1=xinput, 2=winmm */
static DWORD g_pad_probe_ms[4] = {0, 0, 0, 0};

static void ensure_xinput(void) {
    if (g_xinput_loaded) return;
    g_xinput_loaded = 1;
    static const char *dlls[] = {"xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"};
    for (int i = 0; i < 3; i++) {
        HMODULE hm = LoadLibraryA(dlls[i]);
        if (hm) {
            g_xinput_get = (PFN_XInputGetState)GetProcAddress(hm, "XInputGetState");
            if (g_xinput_get) return;
        }
    }
}

static int read_gamepad(int idx) {
    if (idx < 0 || idx > 3) return 0;
    ensure_xinput();
    int mode = g_pad_mode[idx];
    if (mode == 0) {
        /* Avoid per-frame XInput/winmm stalls on disconnected slots; re-probe once per second. */
        DWORD now = GetTickCount();
        if (g_pad_probe_ms[idx] && (DWORD)(now - g_pad_probe_ms[idx]) < 1000u) return 0;
        g_pad_probe_ms[idx] = now ? now : 1;
    }
    if (g_xinput_get && (mode == 0 || mode == 1)) {
        EX3_XINPUT_STATE st;
        memset(&st, 0, sizeof(st));
        if (g_xinput_get((DWORD)idx, &st) == 0) {
            g_pad_mode[idx] = 1;
            WORD w = st.Gamepad.wButtons;
            int bits = 0;
            if ((w & 0x0008) || st.Gamepad.sThumbLX > 12500) bits |= 1;
            if ((w & 0x0004) || st.Gamepad.sThumbLX < -12500) bits |= 2;
            if ((w & 0x0001) || st.Gamepad.sThumbLY > 12500) bits |= 4;
            if ((w & 0x0002) || st.Gamepad.sThumbLY < -12500) bits |= 8;
            if (w & 0x1000) bits |= 16;   /* A -> Attack / Confirm */
            if (w & 0x2000) bits |= 32;   /* B -> Strong / Back */
            if (w & 0x4000) bits |= 64;   /* X -> Guard */
            if (w & 0x8000) bits |= 128;  /* Y -> Special / Move Guide */
            if (w & 0x0010) bits |= 256;  /* Start -> Pause */
            if (w & 0x0020) bits |= 128;  /* Back/View -> Special / Move Guide */
            if (w & 0x0100) bits |= 512;  /* LB -> Skill 1 */
            if (w & 0x0200) bits |= 1024; /* RB -> Skill 2 */
            if (st.Gamepad.bLeftTrigger > 100) bits |= 2048;  /* LT -> Skill 3 */
            if (st.Gamepad.bRightTrigger > 100) bits |= 64;   /* RT -> Guard */
            return bits;
        }
        if (mode == 1) { g_pad_mode[idx] = 0; g_pad_probe_ms[idx] = GetTickCount(); return 0; }
    }
    /* DirectInput / generic USB HID fallback via winmm joyGetPosEx */
    if (mode == 0 || mode == 2) {
        JOYINFOEX ji;
        memset(&ji, 0, sizeof(ji));
        ji.dwSize = sizeof(ji);
        ji.dwFlags = JOY_RETURNBUTTONS | JOY_RETURNX | JOY_RETURNY | JOY_RETURNPOV;
        if (joyGetPosEx((UINT)idx, &ji) == JOYERR_NOERROR) {
            g_pad_mode[idx] = 2;
            int bits = 0;
            if (ji.dwXpos > 45000) bits |= 1;
            else if (ji.dwXpos < 20000) bits |= 2;
            if (ji.dwYpos < 20000) bits |= 4;
            else if (ji.dwYpos > 45000) bits |= 8;
            if (ji.dwPOV != 0xFFFF && ji.dwPOV < 36000) {
                DWORD p = ji.dwPOV;
                if (p >= 4500 && p <= 13500) bits |= 1;
                if (p >= 22500 && p <= 31500) bits |= 2;
                if (p <= 4500 || p >= 31500) bits |= 4;
                if (p >= 13500 && p <= 22500) bits |= 8;
            }
            DWORD b = ji.dwButtons;
            if (b & (1u << 0)) bits |= 16;
            if (b & (1u << 1)) bits |= 32;
            if (b & (1u << 2)) bits |= 64;
            if (b & (1u << 3)) bits |= 128;
            if (b & (1u << 4)) bits |= 512;
            if (b & (1u << 5)) bits |= 1024;
            if (b & (1u << 6)) bits |= 2048;
            if (b & (1u << 7)) bits |= 64;
            if (b & (1u << 8)) bits |= 128;
            if (b & (1u << 9)) bits |= 256;
            return bits;
        }
        if (mode == 2) { g_pad_mode[idx] = 0; g_pad_probe_ms[idx] = GetTickCount(); }
    }
    return 0;
}

EX3_EXPORT int pollKeys(void) {
    if (g_closed) return -1;
    g_taps = 0;
    MSG msg;
    while (PeekMessageW(&msg, NULL, 0, 0, PM_REMOVE)) {
        if (msg.message == WM_QUIT) { g_closed = 1; return -1; }
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    if (g_closed) return -1;
    if (g_hwnd && GetForegroundWindow() != g_hwnd) {
        g_keys = 0;
        g_taps = 0;
        g_prev_pad0 = 0;
        return 0;
    }
    if (g_chat_open) return 0;
    int pad = g_naming ? 0 : read_gamepad(0);
    int pad_taps = (pad & ~g_prev_pad0) & 0xff0;
    g_prev_pad0 = pad;
    return g_keys | g_taps | pad | pad_taps;
}

EX3_EXPORT int guestPad(int player) {
    if (player < 1 || player > 2) return 0;
    if (g_hwnd && GetForegroundWindow() != g_hwnd) return 0;
    return read_gamepad(player);
}

EX3_EXPORT int playCue(int channel, const void *data, int length, int loop) {
    ensure_audio();
    if (!data || length <= 0) return 0;
    int16_t *pcm = NULL; int frames = 0, rate = 0, ch = 0;
    if (!decode_wav((const uint8_t *)data, length, &pcm, &frames, &rate, &ch)) return 0;
    EnterCriticalSection(&g_aud_cs);
    int slot = -1;
    if (channel == -1) {
        free_voice(&g_voices[0]); slot = 0;
    } else if (channel == -2) {
        free_voice(&g_voices[1]); slot = 1;
    } else if (channel < 0) {
        for (int i = 2; i < MAX_VOICES; i++) {
            if (g_voices[i].active && g_voices[i].channel == channel) {
                free_voice(&g_voices[i]); slot = i; break;
            }
            if (!g_voices[i].active && slot < 0) slot = i;
        }
        if (slot < 0) { free_voice(&g_voices[2]); slot = 2; }
    } else {
        for (int i = 2; i < MAX_VOICES; i++) {
            if (g_voices[i].active && g_voices[i].channel == channel) {
                free_voice(&g_voices[i]);
                slot = i;
                break;
            }
            if (!g_voices[i].active && slot < 0) slot = i;
        }
        if (slot < 0) {
            int victim = 2;
            double best_p = -1.0;
            for (int i = 2; i < MAX_VOICES; i++) {
                double p = g_voices[i].count > 0 ? g_voices[i].pos / (double)g_voices[i].count : 1.0;
                if (p > best_p) { best_p = p; victim = i; }
            }
            free_voice(&g_voices[victim]);
            slot = victim;
        }
    }
    Voice *v = &g_voices[slot];
    v->active = 1; v->channel = channel; v->loop = loop ? 1 : 0;
    v->samples = pcm; v->count = frames; v->rate = rate; v->channels = ch;
    v->pos = 0.0; v->gain = (channel < 0) ? 0.44f : 0.46f;
    if (channel < 0) {
        for (int i = 0; i < FADE_SLOTS; i++) {
            if (g_fades[i].state && g_fades[i].channel == channel) {
                g_fades[i].state = 0;
                g_fades[i].cur_cb = 0.0f;
                g_fades[i].stop_when_done = 0;
            }
        }
    }
    LeaveCriticalSection(&g_aud_cs);
    return 1;
}

EX3_EXPORT void stopCue(int channel) {
    if (!g_aud_init) return;
    EnterCriticalSection(&g_aud_cs);
    for (int i = 0; i < MAX_VOICES; i++) {
        if (g_voices[i].active && g_voices[i].channel == channel) free_voice(&g_voices[i]);
    }
    if (channel < 0) {
        for (int i = 0; i < FADE_SLOTS; i++) {
            if (g_fades[i].state && g_fades[i].channel == channel) {
                g_fades[i].state = 0;
                g_fades[i].cur_cb = 0.0f;
                g_fades[i].stop_when_done = 0;
            }
        }
    }
    LeaveCriticalSection(&g_aud_cs);
}

EX3_EXPORT void followCue(int channel, const void *data, int length) {
    if (!g_aud_init) return;
    EnterCriticalSection(&g_aud_cs);
    for (int i = 0; i < MAX_VOICES; i++) {
        if (g_voices[i].active && g_voices[i].channel == channel) {
            if (g_voices[i].follow_data) { free(g_voices[i].follow_data); g_voices[i].follow_data = NULL; g_voices[i].follow_len = 0; }
            if (data && length > 0) {
                g_voices[i].follow_data = (uint8_t *)malloc((size_t)length);
                if (g_voices[i].follow_data) { memcpy(g_voices[i].follow_data, data, (size_t)length); g_voices[i].follow_len = length; }
            }
            break;
        }
    }
    LeaveCriticalSection(&g_aud_cs);
}

EX3_EXPORT void cueFadeBind(int slot, int kind, int channel) {
    if (slot < 0 || slot >= FADE_SLOTS) return;
    ensure_audio();
    EnterCriticalSection(&g_aud_cs);
    g_fades[slot].kind = kind;
    g_fades[slot].channel = (kind == 3) ? (channel == 8 ? -2 : -1) : channel;
    g_fades[slot].state = 0;
    g_fades[slot].cur_cb = 0.0f;
    g_fades[slot].target_cb = 0.0f;
    g_fades[slot].step_cb = 0.0f;
    g_fades[slot].stop_when_done = 0;
    LeaveCriticalSection(&g_aud_cs);
}

EX3_EXPORT void cueFadeSet(int slot, int start, int target, int step, int flags) {
    if (slot < 0 || slot >= FADE_SLOTS) return;
    ensure_audio();
    EnterCriticalSection(&g_aud_cs);
    g_fades[slot].cur_cb = (float)start;
    g_fades[slot].target_cb = (float)target;
    g_fades[slot].step_cb = (float)step;
    g_fades[slot].stop_when_done = (flags == 1) ? 1 : 0;
    LeaveCriticalSection(&g_aud_cs);
}

EX3_EXPORT void cueFadeArm(int slot, int state) {
    if (slot < 0 || slot >= FADE_SLOTS) return;
    ensure_audio();
    EnterCriticalSection(&g_aud_cs);
    g_fades[slot].state = state;
    if (!state) {
        g_fades[slot].cur_cb = 0.0f;
        g_fades[slot].stop_when_done = 0;
    }
    LeaveCriticalSection(&g_aud_cs);
}

EX3_EXPORT unsigned freshFrame(void *sd, void *hd, unsigned previous, unsigned *scale) {
    ensure_cap();
    EnterCriticalSection(&g_cap_cs);
    if (g_cap_serial == 0 || g_cap_serial == previous) {
        SleepConditionVariableCS(&g_cap_cv, &g_cap_cs, 80);
    }
    unsigned s = g_cap_serial;
    if (s == 0) {
        if (scale) *scale = 1;
        LeaveCriticalSection(&g_cap_cs);
        return 0;
    }
    int idx = g_cap_idx;
    int sc = g_cap_scale[idx];
    if (scale) *scale = (unsigned)sc;
    if (sc == 1 && sd) {
        memcpy(sd, g_cap_buf[idx], BASE_PIXELS * 4u);
    } else if (sc == 2 && hd) {
        memcpy(hd, g_cap_buf[idx], BASE_PIXELS * 16u);
    } else if (sc == 2 && sd) {
        const uint32_t *src = g_cap_buf[idx];
        uint32_t *dst = (uint32_t *)sd;
        for (int y = 0; y < BASE_H; y++) {
            const uint32_t *srow = src + (size_t)(y * 2) * (BASE_W * 2);
            uint32_t *drow = dst + (size_t)y * BASE_W;
            for (int x = 0; x < BASE_W; x++) drow[x] = srow[x * 2];
        }
        if (scale) *scale = 1;
    }
    LeaveCriticalSection(&g_cap_cs);
    return s;
}

EX3_EXPORT int readPCM(int16_t *out) {
    if (!out) return 0;
    LONG tail = g_pcm_tail;
    LONG head = g_pcm_head;
    if (head >= tail) return 0;
    if (tail - head > 3) {
        head = tail - 1;
        InterlockedExchange(&g_pcm_head, head);
    }
    memcpy(out, g_pcm_ring[head & (PCM_RING_BLOCKS - 1)], AUDIO_BLOCK * sizeof(int16_t));
    InterlockedIncrement(&g_pcm_head);
    return 1;
}

EX3_EXPORT void setPartyStatus(const char *utf8) {
    ensure_cs();
    EnterCriticalSection(&g_ui_cs);
    if (utf8) { strncpy(g_party_status, utf8, sizeof(g_party_status) - 1); g_party_status[sizeof(g_party_status) - 1] = 0; }
    else g_party_status[0] = 0;
    LeaveCriticalSection(&g_ui_cs);
}

EX3_EXPORT void showToast(const char *utf8) {
    ensure_cs();
    EnterCriticalSection(&g_ui_cs);
    if (utf8) { strncpy(g_toast, utf8, sizeof(g_toast) - 1); g_toast[sizeof(g_toast) - 1] = 0; g_toast_until = now_sec() + 3.0; }
    else g_toast[0] = 0;
    LeaveCriticalSection(&g_ui_cs);
}

EX3_EXPORT void pushChat(const char *utf8) {
    if (!utf8 || !utf8[0]) return;
    ensure_cs();
    EnterCriticalSection(&g_ui_cs);
    if (g_chat_count >= 8) {
        memmove(g_chat_lines[0], g_chat_lines[1], 7 * sizeof(g_chat_lines[0]));
        g_chat_count = 7;
    }
    strncpy(g_chat_lines[g_chat_count], utf8, 255);
    g_chat_lines[g_chat_count][255] = 0;
    g_chat_count++;
    g_chat_until = now_sec() + 8.0;
    LeaveCriticalSection(&g_ui_cs);
}

EX3_EXPORT int popChat(char *out, int cap) {
    if (!out || cap <= 1 || !g_cs_init) return 0;
    EnterCriticalSection(&g_ui_cs);
    if (g_chat_out_head >= g_chat_out_tail) { LeaveCriticalSection(&g_ui_cs); return 0; }
    const char *src = g_chat_out[g_chat_out_head % 8];
    int n = (int)strlen(src);
    if (n >= cap) n = cap - 1;
    memcpy(out, src, (size_t)n);
    out[n] = 0;
    g_chat_out_head++;
    LeaveCriticalSection(&g_ui_cs);
    return n;
}

EX3_EXPORT void inviteLAN(const char *link) {
    ensure_cs();
    EnterCriticalSection(&g_ui_cs);
    if (link && link[0]) {
        strncpy(g_invite_text, link, sizeof(g_invite_text) - 1);
        g_invite_text[sizeof(g_invite_text) - 1] = 0;
        const char *nl = strchr(g_invite_text, '\n');
        size_t ulen = nl ? (size_t)(nl - g_invite_text) : strlen(g_invite_text);
        if (ulen >= sizeof(g_invite_url)) ulen = sizeof(g_invite_url) - 1;
        memcpy(g_invite_url, g_invite_text, ulen);
        g_invite_url[ulen] = 0;
        g_invite_visible = 1;
    } else if (link && !link[0]) {
        g_invite_text[0] = 0;
        g_invite_url[0] = 0;
        g_invite_visible = 0;
    } else if (g_invite_text[0]) {
        g_invite_visible = !g_invite_visible;
    }
    int vis = g_invite_visible;
    LeaveCriticalSection(&g_ui_cs);
    if (vis && g_invite_url[0]) copy_to_clipboard(g_invite_url);
}

EX3_EXPORT void lanError(const char *msg) {
    wchar_t wbuf[512] = L"Online error";
    if (msg && msg[0]) MultiByteToWideChar(CP_UTF8, 0, msg, -1, wbuf, 512);
    MessageBoxW(g_hwnd, wbuf, L"RBO EX3", MB_OK | MB_ICONERROR);
}
