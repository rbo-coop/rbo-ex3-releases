/*
 * Native Android backend for RBO EX3 (drop-in ABI match for EX3Window.m / EX3WindowWin.c).
 * Uses ANativeWindow for direct RGBA_8888 presentation, AAudio for low-latency 22050 Hz
 * PCM mixing (BGM + loop + fade + SFX), and JNI hooks for touch/gamepad/keyboard controls.
 * Links only: -landroid -laaudio -llog -lm
 */
#include <jni.h>
#include <android/native_window.h>
#include <android/native_window_jni.h>
#include <android/log.h>
#include <aaudio/AAudio.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <math.h>
#include <time.h>

#define EX3_EXPORT __attribute__((visibility("default")))
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, "RBOEX3", __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, "RBOEX3", __VA_ARGS__)

#define BASE_W 640
#define BASE_H 480
#define BASE_PIXELS (BASE_W * BASE_H)
#define AUDIO_RATE 22050
#define AUDIO_BLOCK 441
#define MAX_VOICES 64
#define FADE_SLOTS 128
#define PCM_RING_BLOCKS 32
#define IN_PCM_MASK 8191

static double now_sec(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

/* ---- Surface / Display state ---- */
static pthread_mutex_t g_win_mu = PTHREAD_MUTEX_INITIALIZER;
static ANativeWindow *g_window = NULL;
static uint32_t *g_last_fb = NULL;
static int g_last_scale = 0;
static atomic_int g_closed = 0;
static atomic_int g_quality = 2;     /* 2 = 1280x960 HD default (1 = 640x480 SD toggleable) */
static atomic_int g_fill = 0;        /* 0 = 4:3 pillarbox (leaves clean margins for touch pad!), 1 = fill */
static atomic_int g_fps_visible = 1;
static atomic_int g_in_battle = 0;
static atomic_int g_fps_shown = 0;
static double g_fps_t0 = 0.0;
static int g_fps_frames = 0;
static int g_online_frames = 0;

/* ---- Input state ---- */
static pthread_mutex_t g_in_mu = PTHREAD_MUTEX_INITIALIZER;
static int g_touch_keys = 0;
static int g_pad_keys = 0;
static int g_taps = 0;
static int g_prev_pad = 0;
static int g_raw_key = -1;
static int g_dtap_dir = 0;      /* 1=R, 2=L, 4=U, 8=D */
static int g_dtap_stage = 0;    /* 0=idle, 1=first-tap, 2=neutral-gap, 3=second-tap */
static int g_dtap_frames = 0;
static int g_dtap_hold = 0;     /* kept active while 2x button is held */
static int g_naming = 0;
static int g_direct_name = 0;
static unsigned char g_name_q[64];
static unsigned g_name_head = 0, g_name_tail = 0;

/* ---- Overlay state (read by Kotlin HUD) ---- */
static pthread_mutex_t g_ui_mu = PTHREAD_MUTEX_INITIALIZER;
static char g_party_status[256] = "";
static char g_toast[256] = "";
static double g_toast_until = 0.0;
static char g_chat_lines[8][256];
static int g_chat_count = 0;
static char g_chat_out[8][256];
static int g_chat_out_head = 0, g_chat_out_tail = 0;

/* ---- Online capture ring buffer ---- */
static pthread_mutex_t g_cap_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_cap_cv = PTHREAD_COND_INITIALIZER;
static uint32_t *g_cap_buf[2] = {NULL, NULL};
static int g_cap_scale[2] = {1, 1};
static int g_cap_idx = 0;
static unsigned g_cap_serial = 0;
static double g_cap_last_t = 0.0;

static int16_t g_pcm_ring[PCM_RING_BLOCKS][AUDIO_BLOCK];
static atomic_int g_pcm_head = 0;
static atomic_int g_pcm_tail = 0;

static int16_t g_in_pcm[8192];
static atomic_int g_in_pcm_head = 0;
static atomic_int g_in_pcm_tail = 0;

/* ---- Audio mixer (WAV PCM 8/16-bit mono/stereo -> 22050 Hz mono via AAudio) ---- */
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

static pthread_mutex_t g_aud_mu = PTHREAD_MUTEX_INITIALIZER;
static Voice g_voices[MAX_VOICES];
static Fade g_fades[FADE_SLOTS];
static atomic_int g_aud_muted = 0;
static AAudioStream *g_aa_stream = NULL;
static int16_t g_aa_buf[AUDIO_BLOCK];
static int g_aa_pos = AUDIO_BLOCK;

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
    /* Transparent below ~72% full scale; smooth saturation above to prevent harsh clipping. */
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
    pthread_mutex_lock(&g_aud_mu);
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
    pthread_mutex_unlock(&g_aud_mu);

    float sfx_scale = (active_sfx > 2) ? (1.0f / sqrtf((float)active_sfx * 0.5f)) : 1.0f;
    float acc[AUDIO_BLOCK];
    for (int i = 0; i < AUDIO_BLOCK; i++) {
        acc[i] = bgm_acc[i] + sfx_acc[i] * sfx_scale;
    }

    int muted = atomic_load(&g_aud_muted);
    if (!muted) {
        int ih = atomic_load(&g_in_pcm_head);
        int it = atomic_load(&g_in_pcm_tail);
        for (int i = 0; i < AUDIO_BLOCK && ih < it; i++, ih++) {
            acc[i] += (float)g_in_pcm[ih & IN_PCM_MASK];
        }
        atomic_store(&g_in_pcm_head, ih);
    } else {
        atomic_store(&g_in_pcm_head, atomic_load(&g_in_pcm_tail));
    }

    for (int i = 0; i < AUDIO_BLOCK; i++) {
        float v = muted ? 0.0f : soft_limit(acc[i]);
        if (v > 32767.0f) v = 32767.0f;
        else if (v < -32768.0f) v = -32768.0f;
        out[i] = (int16_t)v;
    }

    int tail = atomic_load(&g_pcm_tail);
    int head = atomic_load(&g_pcm_head);
    if (tail - head < PCM_RING_BLOCKS) {
        memcpy(g_pcm_ring[tail % PCM_RING_BLOCKS], out, sizeof(int16_t) * AUDIO_BLOCK);
        atomic_store(&g_pcm_tail, tail + 1);
    }
}

static aaudio_data_callback_result_t aa_callback(
    AAudioStream *stream, void *userData, void *audioData, int32_t numFrames
) {
    (void)stream; (void)userData;
    int16_t *dst = (int16_t *)audioData;
    int32_t done = 0;
    while (done < numFrames) {
        if (g_aa_pos >= AUDIO_BLOCK) {
            mix_block(g_aa_buf);
            g_aa_pos = 0;
        }
        int32_t avail = AUDIO_BLOCK - g_aa_pos;
        int32_t take = numFrames - done;
        if (take > avail) take = avail;
        memcpy(dst + done, g_aa_buf + g_aa_pos, (size_t)take * sizeof(int16_t));
        g_aa_pos += take;
        done += take;
    }
    return AAUDIO_CALLBACK_RESULT_CONTINUE;
}

static void start_aaudio(void) {
    if (g_aa_stream) return;
    AAudioStreamBuilder *builder = NULL;
    if (AAudio_createStreamBuilder(&builder) != AAUDIO_OK || !builder) return;
    AAudioStreamBuilder_setDirection(builder, AAUDIO_DIRECTION_OUTPUT);
    AAudioStreamBuilder_setSharingMode(builder, AAUDIO_SHARING_MODE_SHARED);
    AAudioStreamBuilder_setPerformanceMode(builder, AAUDIO_PERFORMANCE_MODE_LOW_LATENCY);
    AAudioStreamBuilder_setSampleRate(builder, AUDIO_RATE);
    AAudioStreamBuilder_setChannelCount(builder, 1);
    AAudioStreamBuilder_setFormat(builder, AAUDIO_FORMAT_PCM_I16);
    AAudioStreamBuilder_setDataCallback(builder, aa_callback, NULL);
    AAudioStream *stream = NULL;
    aaudio_result_t r = AAudioStreamBuilder_openStream(builder, &stream);
    AAudioStreamBuilder_delete(builder);
    if (r != AAUDIO_OK || !stream) {
        LOGE("AAudio openStream failed: %d", (int)r);
        return;
    }
    r = AAudioStream_requestStart(stream);
    if (r != AAUDIO_OK) {
        LOGE("AAudio requestStart failed: %d", (int)r);
        AAudioStream_close(stream);
        return;
    }
    g_aa_stream = stream;
    LOGI("AAudio started at %d Hz mono", AUDIO_RATE);
}

static void stop_aaudio(void) {
    if (!g_aa_stream) return;
    AAudioStream_requestStop(g_aa_stream);
    AAudioStream_close(g_aa_stream);
    g_aa_stream = NULL;
}

/* ---- Blit BGRA framebuffer (640x480 or 1280x960) to ANativeWindow (RGBA_8888) ---- */
static int g_win_geo_w = 0, g_win_geo_h = 0;

static void blit_to_window(const uint32_t *src, int scale) {
    pthread_mutex_lock(&g_win_mu);
    ANativeWindow *win = g_window;
    if (!win) {
        pthread_mutex_unlock(&g_win_mu);
        return;
    }
    int sw = BASE_W * scale;
    int sh = BASE_H * scale;
    /* Let Android Hardware SurfaceFlinger scale sw x sh to the SurfaceView at 0% CPU cost! */
    if (g_win_geo_w != sw || g_win_geo_h != sh) {
        ANativeWindow_setBuffersGeometry(win, sw, sh, WINDOW_FORMAT_RGBA_8888);
        g_win_geo_w = sw;
        g_win_geo_h = sh;
    }
    ANativeWindow_Buffer buf;
    if (ANativeWindow_lock(win, &buf, NULL) != 0) {
        pthread_mutex_unlock(&g_win_mu);
        return;
    }
    int dw = buf.width;
    int dh = buf.height;
    int stride = buf.stride;
    uint32_t *dst = (uint32_t *)buf.bits;

    if (dw == sw && dh == sh) {
        /* Fast 1:1 hardware-scaled path: pure linear BGRA -> RGBA_8888 copy! */
        for (int y = 0; y < sh; y++) {
            const uint32_t *srow = src + y * sw;
            uint32_t *drow = dst + y * stride;
            for (int x = 0; x < sw; x++) {
                uint32_t p = srow[x];
                drow[x] = ((p & 0x00FF0000u) >> 16)
                        | ((p & 0x000000FFu) << 16)
                        | (p & 0x0000FF00u)
                        | 0xFF000000u;
            }
        }
    } else if (dw > 0 && dh > 0) {
        int xmap[4096];
        int cw = dw < 4096 ? dw : 4096;
        for (int x = 0; x < cw; x++) xmap[x] = (int)(((int64_t)x * sw) / dw);
        for (int y = 0; y < dh; y++) {
            int sy = (int)(((int64_t)y * sh) / dh);
            const uint32_t *srow = src + sy * sw;
            uint32_t *drow = dst + y * stride;
            for (int x = 0; x < cw; x++) {
                uint32_t p = srow[xmap[x]];
                drow[x] = ((p & 0x00FF0000u) >> 16)
                        | ((p & 0x000000FFu) << 16)
                        | (p & 0x0000FF00u)
                        | 0xFF000000u;
            }
        }
    }

    ANativeWindow_unlockAndPost(win);
    pthread_mutex_unlock(&g_win_mu);
}

static void push_frame_capture(const void *pixels, int scale) {
    if (!pixels || (scale != 1 && scale != 2)) return;
    double t = now_sec();
    size_t bytes = (size_t)BASE_PIXELS * (size_t)scale * (size_t)scale * 4u;
    pthread_mutex_lock(&g_cap_mu);
    if (scale == g_cap_scale[g_cap_idx] && g_cap_serial > 0 && (t - g_cap_last_t) < 0.014) {
        pthread_mutex_unlock(&g_cap_mu);
        return;
    }
    int next = 1 - g_cap_idx;
    if (!g_cap_buf[next]) g_cap_buf[next] = (uint32_t *)malloc(BASE_PIXELS * 4u * 4u);
    if (g_cap_buf[next]) {
        memcpy(g_cap_buf[next], pixels, bytes);
        g_cap_scale[next] = scale;
        g_cap_idx = next;
        g_cap_serial++;
        g_cap_last_t = t;
        pthread_cond_broadcast(&g_cap_cv);
    }
    pthread_mutex_unlock(&g_cap_mu);
}

/* ---- Exported EX3Window ABI ---- */
EX3_EXPORT void openWindow(void) {
    atomic_store(&g_closed, 0);
    g_fps_t0 = now_sec();
    g_fps_frames = 0;
    start_aaudio();
    LOGI("openWindow() ready");
}

EX3_EXPORT void caption(const char *text) {
    if (text) LOGI("caption: %s", text);
}

EX3_EXPORT void presentSized(const void *pixels, int scale) {
    if (!pixels || (scale != 1 && scale != 2)) return;
    if (g_online_frames) push_frame_capture(pixels, scale);
    g_fps_frames++;
    double t = now_sec();
    if (t - g_fps_t0 >= 0.5) {
        atomic_store(&g_fps_shown, (int)((double)g_fps_frames / (t - g_fps_t0) + 0.5));
        g_fps_t0 = t;
        g_fps_frames = 0;
    }
    /* Cache latest frame so surface resize/resume repaints immediately */
    size_t bytes = (size_t)BASE_PIXELS * (size_t)scale * (size_t)scale * 4u;
    pthread_mutex_lock(&g_win_mu);
    if (!g_last_fb) g_last_fb = (uint32_t *)malloc(BASE_PIXELS * 4u * 4u);
    if (g_last_fb) {
        memcpy(g_last_fb, pixels, bytes);
        g_last_scale = scale;
    }
    pthread_mutex_unlock(&g_win_mu);
    blit_to_window((const uint32_t *)pixels, scale);
}

EX3_EXPORT void present(const void *pixels) { presentSized(pixels, 1); }
EX3_EXPORT void selectDisplayMode(int mode) { if (mode >= 0 && mode <= 2) atomic_store(&g_quality, mode); }
EX3_EXPORT int battleScale(void) { return atomic_load(&g_quality) == 2 ? 2 : 1; }
EX3_EXPORT void setFpsVisible(int visible) { atomic_store(&g_fps_visible, visible ? 1 : 0); }
EX3_EXPORT void setBattleState(int active) {
    int v = active ? 1 : 0;
    atomic_store(&g_in_battle, v);
    if (!v) {
        pthread_mutex_lock(&g_in_mu);
        g_dtap_stage = 0;
        g_dtap_frames = 0;
        g_dtap_hold = 0;
        pthread_mutex_unlock(&g_in_mu);
    }
}
EX3_EXPORT void scheduleOnlineFrames(void) { g_online_frames = 1; }

EX3_EXPORT void nameEntry(int active) {
    pthread_mutex_lock(&g_in_mu);
    if (active != g_naming) {
        g_naming = active ? 1 : 0;
        g_direct_name = g_naming;
        g_name_head = g_name_tail = 0;
        if (g_naming) {
            g_touch_keys = 0;
            g_taps = 0;
            g_dtap_stage = 0;
            g_dtap_frames = 0;
            g_dtap_hold = 0;
        }
    }
    pthread_mutex_unlock(&g_in_mu);
}

EX3_EXPORT int typingName(void) {
    pthread_mutex_lock(&g_in_mu);
    int v = (g_naming && g_direct_name) ? 1 : 0;
    pthread_mutex_unlock(&g_in_mu);
    return v;
}

EX3_EXPORT int nextNameKey(void) {
    pthread_mutex_lock(&g_in_mu);
    int ch = (g_name_head == g_name_tail) ? 0 : g_name_q[g_name_head++ % 64];
    pthread_mutex_unlock(&g_in_mu);
    return ch;
}

EX3_EXPORT int pollKeys(void) {
    if (atomic_load(&g_closed)) return -1;
    pthread_mutex_lock(&g_in_mu);
    int pad = g_pad_keys;
    int pad_edges = pad & ~g_prev_pad;
    g_prev_pad = pad;
    int out = g_touch_keys | pad | g_taps | pad_edges;
    g_taps = 0;
    if (g_dtap_stage != 0) {
        out &= ~0x0F;
        if (g_dtap_stage == 1 || g_dtap_stage == 3) {
            out |= g_dtap_dir;
        }
        if (--g_dtap_frames <= 0) {
            if (g_dtap_stage == 1) {
                g_dtap_stage = 2;
                g_dtap_frames = 2;
            } else if (g_dtap_stage == 2) {
                g_dtap_stage = 3;
                g_dtap_frames = 2;
            } else {
                g_dtap_stage = 0;
                g_dtap_frames = 0;
            }
        }
    } else if (g_dtap_hold != 0 && (out & 0x0F) == 0) {
        out |= g_dtap_hold;
    }
    pthread_mutex_unlock(&g_in_mu);
    return out;
}

EX3_EXPORT int guestPad(int player) {
    (void)player;
    return 0;
}

EX3_EXPORT void setKeyMap(const int *codes, int count) { (void)codes; (void)count; }
EX3_EXPORT int popRawKey(void) {
    pthread_mutex_lock(&g_in_mu);
    int k = g_raw_key;
    g_raw_key = -1;
    pthread_mutex_unlock(&g_in_mu);
    return k;
}

EX3_EXPORT void pushStreamPCM(const int16_t *pcm, int count) {
    if (!pcm || count <= 0) return;
    int it = atomic_load(&g_in_pcm_tail);
    int ih = atomic_load(&g_in_pcm_head);
    if (it - ih > 4096) atomic_store(&g_in_pcm_head, it - 1024);
    for (int i = 0; i < count; i++, it++) {
        g_in_pcm[it & IN_PCM_MASK] = pcm[i];
    }
    atomic_store(&g_in_pcm_tail, it);
}

EX3_EXPORT int playCue(int channel, const void *data, int length, int loop) {
    start_aaudio();
    if (!data || length <= 0) return 0;
    int16_t *pcm = NULL;
    int frames = 0, rate = 0, ch = 0;
    if (!decode_wav((const uint8_t *)data, length, &pcm, &frames, &rate, &ch)) return 0;
    pthread_mutex_lock(&g_aud_mu);
    int slot = -1;
    if (channel == -1) {
        free_voice(&g_voices[0]);
        slot = 0;
    } else if (channel == -2) {
        free_voice(&g_voices[1]);
        slot = 1;
    } else if (channel < 0) {
        for (int i = 2; i < MAX_VOICES; i++) {
            if (g_voices[i].active && g_voices[i].channel == channel) {
                free_voice(&g_voices[i]);
                slot = i;
                break;
            }
            if (!g_voices[i].active && slot < 0) slot = i;
        }
        if (slot < 0) { free_voice(&g_voices[2]); slot = 2; }
    } else {
        /* Coalesce rapid re-triggers on the same SFX channel so multi-enemy hits don't stack in-phase. */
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
    memset(v, 0, sizeof(*v));
    v->active = 1;
    v->channel = channel;
    v->loop = loop ? 1 : 0;
    v->samples = pcm;
    v->count = frames;
    v->rate = rate;
    v->channels = ch;
    v->pos = 0.0;
    v->gain = (channel < 0) ? 0.44f : 0.46f;
    if (channel < 0) {
        for (int i = 0; i < FADE_SLOTS; i++) {
            if (g_fades[i].state && g_fades[i].channel == channel) {
                g_fades[i].state = 0;
                g_fades[i].cur_cb = 0.0f;
                g_fades[i].stop_when_done = 0;
            }
        }
    }
    pthread_mutex_unlock(&g_aud_mu);
    return 1;
}

EX3_EXPORT void stopCue(int channel) {
    pthread_mutex_lock(&g_aud_mu);
    for (int i = 0; i < MAX_VOICES; i++) {
        if (g_voices[i].active && g_voices[i].channel == channel) {
            free_voice(&g_voices[i]);
        }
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
    pthread_mutex_unlock(&g_aud_mu);
}

EX3_EXPORT void followCue(int channel, const void *data, int length) {
    uint8_t *copy = NULL;
    if (data && length > 0) {
        copy = (uint8_t *)malloc((size_t)length);
        if (!copy) return;
        memcpy(copy, data, (size_t)length);
    }
    pthread_mutex_lock(&g_aud_mu);
    int attached = 0;
    for (int i = 0; i < MAX_VOICES; i++) {
        if (g_voices[i].active && g_voices[i].channel == channel) {
            if (g_voices[i].follow_data) {
                free(g_voices[i].follow_data);
                g_voices[i].follow_data = NULL;
                g_voices[i].follow_len = 0;
            }
            if (copy) {
                g_voices[i].follow_data = copy;
                g_voices[i].follow_len = length;
                attached = 1;
            }
            break;
        }
    }
    pthread_mutex_unlock(&g_aud_mu);
    if (copy && !attached) free(copy);
}

EX3_EXPORT void cueFadeBind(int slot, int kind, int channel) {
    if (slot < 0 || slot >= FADE_SLOTS) return;
    pthread_mutex_lock(&g_aud_mu);
    g_fades[slot].kind = kind;
    g_fades[slot].channel = (kind == 3) ? (channel == 8 ? -2 : -1) : channel;
    g_fades[slot].state = 0;
    g_fades[slot].cur_cb = 0.0f;
    g_fades[slot].target_cb = 0.0f;
    g_fades[slot].step_cb = 0.0f;
    g_fades[slot].stop_when_done = 0;
    pthread_mutex_unlock(&g_aud_mu);
}

EX3_EXPORT void cueFadeSet(int slot, int start, int target, int step, int flags) {
    if (slot < 0 || slot >= FADE_SLOTS) return;
    pthread_mutex_lock(&g_aud_mu);
    g_fades[slot].cur_cb = (float)start;
    g_fades[slot].target_cb = (float)target;
    g_fades[slot].step_cb = (float)step;
    g_fades[slot].stop_when_done = (flags == 1) ? 1 : 0;
    pthread_mutex_unlock(&g_aud_mu);
}

EX3_EXPORT void cueFadeArm(int slot, int state) {
    if (slot < 0 || slot >= FADE_SLOTS) return;
    pthread_mutex_lock(&g_aud_mu);
    g_fades[slot].state = state;
    if (!state) {
        g_fades[slot].cur_cb = 0.0f;
        g_fades[slot].stop_when_done = 0;
    }
    pthread_mutex_unlock(&g_aud_mu);
}

EX3_EXPORT unsigned freshFrame(void *sd, void *hd, unsigned previous, unsigned *scale) {
    pthread_mutex_lock(&g_cap_mu);
    while (g_cap_serial == previous && !atomic_load(&g_closed)) {
        struct timespec ts;
        clock_gettime(CLOCK_REALTIME, &ts);
        ts.tv_nsec += 50000000L;
        if (ts.tv_nsec >= 1000000000L) { ts.tv_sec++; ts.tv_nsec -= 1000000000L; }
        pthread_cond_timedwait(&g_cap_cv, &g_cap_mu, &ts);
        if (g_cap_serial == previous) {
            pthread_mutex_unlock(&g_cap_mu);
            return previous;
        }
    }
    unsigned ser = g_cap_serial;
    int idx = g_cap_idx;
    int sc = g_cap_scale[idx];
    if (scale) *scale = (unsigned)sc;
    if (g_cap_buf[idx]) {
        if (sc == 2 && hd) memcpy(hd, g_cap_buf[idx], BASE_PIXELS * 16u);
        else if (sd) memcpy(sd, g_cap_buf[idx], BASE_PIXELS * 4u);
    }
    pthread_mutex_unlock(&g_cap_mu);
    return ser;
}

EX3_EXPORT int readPCM(int16_t *out) {
    if (!out) return 0;
    int h = atomic_load(&g_pcm_head);
    int t = atomic_load(&g_pcm_tail);
    if (h >= t) return 0;
    memcpy(out, g_pcm_ring[h % PCM_RING_BLOCKS], sizeof(int16_t) * AUDIO_BLOCK);
    atomic_store(&g_pcm_head, h + 1);
    return AUDIO_BLOCK;
}

EX3_EXPORT void setPartyStatus(const char *utf8) {
    pthread_mutex_lock(&g_ui_mu);
    if (utf8) { strncpy(g_party_status, utf8, 255); g_party_status[255] = 0; }
    else g_party_status[0] = 0;
    pthread_mutex_unlock(&g_ui_mu);
}

EX3_EXPORT void showToast(const char *utf8) {
    pthread_mutex_lock(&g_ui_mu);
    if (utf8 && utf8[0]) {
        strncpy(g_toast, utf8, 255); g_toast[255] = 0;
        g_toast_until = now_sec() + 4.0;
    } else {
        g_toast[0] = 0; g_toast_until = 0.0;
    }
    pthread_mutex_unlock(&g_ui_mu);
}

EX3_EXPORT void pushChat(const char *utf8) {
    if (!utf8 || !utf8[0]) return;
    pthread_mutex_lock(&g_ui_mu);
    if (g_chat_count >= 8) {
        memmove(g_chat_lines[0], g_chat_lines[1], 7 * 256);
        g_chat_count = 7;
    }
    strncpy(g_chat_lines[g_chat_count], utf8, 255);
    g_chat_lines[g_chat_count][255] = 0;
    g_chat_count++;
    pthread_mutex_unlock(&g_ui_mu);
}

EX3_EXPORT int popChat(char *out, int cap) {
    if (!out || cap <= 1) return 0;
    pthread_mutex_lock(&g_ui_mu);
    int n = 0;
    if (g_chat_out_head < g_chat_out_tail) {
        const char *s = g_chat_out[g_chat_out_head++ % 8];
        strncpy(out, s, (size_t)cap - 1);
        out[cap - 1] = 0;
        n = (int)strlen(out);
    }
    pthread_mutex_unlock(&g_ui_mu);
    return n;
}

EX3_EXPORT void inviteLAN(const char *link) { if (link) showToast(link); }
EX3_EXPORT void lanError(const char *msg) { if (msg) showToast(msg); }

/* ---- JNI Bridge for com.rbocoop.ex3.NativeBridge ---- */
JNIEXPORT void JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeSetSurface(JNIEnv *env, jclass cls, jobject surface) {
    (void)cls;
    ANativeWindow *nw = surface ? ANativeWindow_fromSurface(env, surface) : NULL;
    if (nw) {
        ANativeWindow_setBuffersGeometry(nw, 0, 0, WINDOW_FORMAT_RGBA_8888);
    }
    pthread_mutex_lock(&g_win_mu);
    if (g_window) ANativeWindow_release(g_window);
    g_window = nw;
    g_win_geo_w = 0;
    g_win_geo_h = 0;
    uint32_t *cached = g_last_fb;
    int sc = g_last_scale;
    pthread_mutex_unlock(&g_win_mu);
    if (nw && cached && (sc == 1 || sc == 2)) {
        blit_to_window(cached, sc);
    }
}

JNIEXPORT void JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeClearSurface(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    pthread_mutex_lock(&g_win_mu);
    if (g_window) {
        ANativeWindow_release(g_window);
        g_window = NULL;
    }
    g_win_geo_w = 0;
    g_win_geo_h = 0;
    pthread_mutex_unlock(&g_win_mu);
}

JNIEXPORT void JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeSetTouchMask(JNIEnv *env, jclass cls, jint mask) {
    (void)env; (void)cls;
    pthread_mutex_lock(&g_in_mu);
    int added = mask & ~g_touch_keys;
    g_touch_keys = mask;
    g_taps |= added;
    pthread_mutex_unlock(&g_in_mu);
}

JNIEXPORT void JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeSetGamepadMask(JNIEnv *env, jclass cls, jint mask) {
    (void)env; (void)cls;
    pthread_mutex_lock(&g_in_mu);
    g_pad_keys = mask;
    pthread_mutex_unlock(&g_in_mu);
}

JNIEXPORT void JNICALL Java_com_rbocoop_ex3_NativeBridge_nativePulseKey(JNIEnv *env, jclass cls, jint bit) {
    (void)env; (void)cls;
    pthread_mutex_lock(&g_in_mu);
    g_taps |= bit;
    pthread_mutex_unlock(&g_in_mu);
}

JNIEXPORT void JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeTriggerDoubleDir(
    JNIEnv *env, jclass cls, jint dirBit, jint holdWhilePressed
) {
    (void)env; (void)cls;
    /* Automatic double-tap helpers (edge auto-run & tap assist) only run in live combat. */
    if (holdWhilePressed <= 0 && !atomic_load(&g_in_battle)) return;
    int dir = dirBit & 0x0F;
    pthread_mutex_lock(&g_in_mu);
    if (!dir) {
        g_dtap_stage = 0;
        g_dtap_frames = 0;
        g_dtap_hold = 0;
    } else {
        int alreadyHeld = ((g_touch_keys & 0x0F) == dir);
        g_dtap_dir = dir;
        g_dtap_stage = alreadyHeld ? 2 : 1;
        g_dtap_frames = 2;
        g_dtap_hold = (holdWhilePressed > 0) ? dir : 0;
        g_taps &= ~0x0F;
    }
    pthread_mutex_unlock(&g_in_mu);
}

JNIEXPORT jboolean JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeIsInBattle(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    return atomic_load(&g_in_battle) ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT void JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeReleaseDoubleHold(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    pthread_mutex_lock(&g_in_mu);
    g_dtap_hold = 0;
    pthread_mutex_unlock(&g_in_mu);
}

JNIEXPORT void JNICALL Java_com_rbocoop_ex3_NativeBridge_nativePushNameChar(JNIEnv *env, jclass cls, jint ch) {
    (void)env; (void)cls;
    pthread_mutex_lock(&g_in_mu);
    if (g_name_tail - g_name_head < 64) {
        g_name_q[g_name_tail++ % 64] = (unsigned char)(ch & 0xff);
    }
    pthread_mutex_unlock(&g_in_mu);
}

JNIEXPORT jboolean JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeIsTypingName(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    return typingName() ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT void JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeSetFillMode(JNIEnv *env, jclass cls, jint fill) {
    (void)env; (void)cls;
    atomic_store(&g_fill, fill ? 1 : 0);
}

JNIEXPORT jint JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeGetFillMode(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    return atomic_load(&g_fill);
}

JNIEXPORT void JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeSetQuality(JNIEnv *env, jclass cls, jint q) {
    (void)env; (void)cls;
    selectDisplayMode(q);
}

JNIEXPORT jint JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeGetQuality(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    return atomic_load(&g_quality);
}

JNIEXPORT jint JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeGetFps(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    return atomic_load(&g_fps_visible) ? atomic_load(&g_fps_shown) : -1;
}

JNIEXPORT jstring JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeGetToast(JNIEnv *env, jclass cls) {
    (void)cls;
    char copy[256] = "";
    pthread_mutex_lock(&g_ui_mu);
    if (g_toast[0] && now_sec() < g_toast_until) {
        strncpy(copy, g_toast, 255);
    }
    pthread_mutex_unlock(&g_ui_mu);
    return (*env)->NewStringUTF(env, copy);
}

JNIEXPORT void JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeSetAudioMuted(JNIEnv *env, jclass cls, jint muted) {
    (void)env; (void)cls;
    atomic_store(&g_aud_muted, muted ? 1 : 0);
}

JNIEXPORT void JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeRequestClose(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    atomic_store(&g_closed, 1);
    stop_aaudio();
}

JNIEXPORT void JNICALL Java_com_rbocoop_ex3_NativeBridge_nativeResetClose(JNIEnv *env, jclass cls) {
    (void)env; (void)cls;
    atomic_store(&g_closed, 0);
}
