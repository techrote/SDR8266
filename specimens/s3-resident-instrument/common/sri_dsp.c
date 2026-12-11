#include "sri_dsp.h"
#include "sri_fir_kernels.h"
#include "sri_power_thresholds.h"
#include <float.h>
#include <limits.h>
#include <math.h>
#include <string.h>

#define SRI_PI 3.14159265358979323846264338327950288
#define SRI_TURN 4294967296.0

_Static_assert(sizeof(sri_iq8) == 2, "IQ8 layout must remain two bytes");
_Static_assert(sizeof(float) == sizeof(int32_t), "Workspaces require 32-bit float");
_Static_assert(FLT_RADIX == 2 && FLT_MANT_DIG == 24 && FLT_MAX_EXP == 128,
               "Threshold compression requires IEEE binary32");
static size_t aligned_size(size_t n) { return (n + 15u) & ~(size_t)15u; }
static void *take_space(unsigned char **cursor, size_t bytes) {
    void *p = *cursor;
    *cursor += aligned_size(bytes);
    return p;
}
bool sri_fft_valid_size(unsigned n) {
    return n >= SRI_FFT_MIN && n <= SRI_FFT_MAX && (n & (n - 1u)) == 0;
}
static bool spectrum_config_valid(const sri_spectrum_config *c) {
    return c && sri_fft_valid_size(c->fft_size) && c->hop_size &&
        c->hop_size <= c->fft_size && c->averages && c->averages <= 1024u &&
        (c->window == SRI_WINDOW_HANN || c->window == SRI_WINDOW_RECT);
}
size_t sri_spectrum_workspace_size(const sri_spectrum_config *c) {
    if (!spectrum_config_valid(c)) return 0;
    size_t n = c->fft_size;
    return aligned_size(n * sizeof(sri_iq8)) + aligned_size(n * sizeof(float)) +
        (c->backend ? 0u : aligned_size(n * sizeof(float))) + aligned_size(2u * n * sizeof(float)) +
        aligned_size(n * sizeof(float)) + aligned_size(n);
}
bool sri_spectrum_init(sri_spectrum *s, const sri_spectrum_config *c,
                       void *workspace, size_t bytes) {
    if (!s) return false;
    memset(s, 0, sizeof(*s));
    size_t need = sri_spectrum_workspace_size(c);
    if (!need || !workspace || ((uintptr_t)workspace & 15u) || bytes < need) return false;
    s->config = *c;
    memset(workspace, 0, need);
    unsigned char *p = workspace;
    unsigned n = c->fft_size;
    s->ring = take_space(&p, n * sizeof(sri_iq8));
    s->window = take_space(&p, n * sizeof(float));
    s->twiddle = c->backend ? NULL : take_space(&p, n * sizeof(float));
    s->work = take_space(&p, 2u * n * sizeof(float));
    s->sum = take_space(&p, n * sizeof(float));
    s->codes = take_space(&p, n);
    double total = 0.0, squares = 0.0;
    for (unsigned k = 0; k < n; ++k) {
        double w = c->window == SRI_WINDOW_RECT ? 1.0 : 0.5 - 0.5 * cos(2.0 * SRI_PI * k / n);
        s->window[k] = (float)w;
        total += w;
        squares += w * w;
    }
    for (unsigned k = 0; s->twiddle && k < n / 2u; ++k) {
        s->twiddle[2u * k] = (float)cos(-2.0 * SRI_PI * k / n);
        s->twiddle[2u * k + 1u] = (float)sin(-2.0 * SRI_PI * k / n);
    }
    s->normalization = (float)(total * total);
    s->enbw = (float)(n * squares / (total * total));
    return true;
}
bool sri_spectrum_set_power_backend(sri_spectrum *s,sri_power_backend backend) {
    if(!s||!s->ring||s->started||
       (backend!=SRI_POWER_LOG10 && backend!=SRI_POWER_THRESHOLDS))return false;
    s->power_backend=backend;return true;
}
void sri_spectrum_reset(sri_spectrum *s) {
    if (!s || !s->ring) return;
    s->ring_pos = s->filled = s->since_window = s->average_count = 0;
    s->started = s->faulted = s->ended = false;
    s->next_index = s->average_first = 0;
    memset(&s->origin, 0, sizeof(s->origin));
    memset(s->sum, 0, s->config.fft_size * sizeof(float));
}
uint8_t sri_power_code(float power) {
    if (!(power > 0.0f)) return 0;
    if (!isfinite(power)) return 255;
    float code = (10.0f * log10f(power) + 100.0f) * (255.0f / 104.0f);
    if (code <= 0.0f) return 0;
    if (code >= 255.0f) return 255;
    return (uint8_t)floorf(code + 0.5f);
}
uint8_t sri_power_code_threshold(float power) {
    if(!(power>0.0f))return 0;
    /* C union representation access avoids a target out-of-line memcpy.
     * Keep the access through the union, never an aliasing pointer cast. */
    const union { float power; uint32_t bits; } representation={power};
    uint32_t bits=representation.bits;
    unsigned lower=0,upper=255;
    while(lower<upper) {
        unsigned middle=lower+(upper-lower)/2u;
        if(bits>=sri_power_threshold_bits[middle])lower=middle+1u;
        else upper=middle;
    }
    return (uint8_t)lower;
}
bool sri_fft_portable_inplace(float *a, unsigned n, const float *twiddle) {
    if (!a || !twiddle || !sri_fft_valid_size(n)) return false;
    for (unsigned i = 1, j = 0; i < n; ++i) {
        unsigned bit = n >> 1;
        while (j & bit) { j ^= bit; bit >>= 1; }
        j ^= bit;
        if (i < j) {
            float r = a[2u * i], q = a[2u * i + 1u];
            a[2u * i] = a[2u * j]; a[2u * i + 1u] = a[2u * j + 1u];
            a[2u * j] = r; a[2u * j + 1u] = q;
        }
    }
    for (unsigned length = 2; length <= n; length <<= 1) {
        unsigned half = length / 2u, step = n / length;
        for (unsigned base = 0; base < n; base += length) {
            for (unsigned j = 0; j < half; ++j) {
                unsigned i = base + j, k = i + half;
                float wr = twiddle[2u * j * step], wi = twiddle[2u * j * step + 1u];
                float re = wr * a[2u * k] - wi * a[2u * k + 1u];
                float im = wr * a[2u * k + 1u] + wi * a[2u * k];
                float u = a[2u * i], v = a[2u * i + 1u];
                a[2u * i] = u + re; a[2u * i + 1u] = v + im;
                a[2u * k] = u - re; a[2u * k + 1u] = v - im;
            }
        }
    }
    return true;
}
static bool identity_equal(const sri_sample_meta *a, const sri_sample_meta *b) {
    return a->generation == b->generation && a->epoch == b->epoch &&
        a->config_id == b->config_id && a->sample_rate_hz == b->sample_rate_hz &&
        (a->flags & SRI_SOURCE_FLAGS) == (b->flags & SRI_SOURCE_FLAGS);
}
static sri_dsp_status feed_valid(const sri_sample_meta *m, const sri_iq8 *x) {
    if (!m || !x || !m->count || !m->sample_rate_hz || !sri_source_flag_valid(m->flags)) return SRI_DSP_INVALID;
    if (m->first_index > UINT64_MAX - m->count) return SRI_DSP_INDEX_OVERFLOW;
    return SRI_DSP_OK;
}
static uint64_t sample_timestamp(const sri_sample_meta *origin, uint64_t index) {
    if ((!origin->timestamp_us && !(origin->flags & SRI_FLAG_SYNTHETIC)) ||
        index < origin->first_index) return 0;
    uint64_t delta = index - origin->first_index;
    uint64_t seconds = delta / origin->sample_rate_hz;
    uint64_t fraction = (delta % origin->sample_rate_hz) * UINT64_C(1000000) / origin->sample_rate_hz;
    if (origin->timestamp_us > UINT64_MAX - fraction) return 0;
    if (seconds > (UINT64_MAX - origin->timestamp_us - fraction) / UINT64_C(1000000)) return 0;
    return origin->timestamp_us + seconds * UINT64_C(1000000) + fraction;
}
static bool spectrum_window(sri_spectrum *s, sri_spectrum_sink sink, void *context) {
    unsigned n = s->config.fft_size;
    unsigned pos = s->ring_pos;
    for (unsigned k = 0; k < n; ++k) {
        float scale = s->window[k] * (1.0f / 128.0f);
        s->work[2u * k] = s->ring[pos].i * scale;
        s->work[2u * k + 1u] = s->ring[pos].q * scale;
        if (++pos == n) pos = 0;
    }
    if (s->config.backend) {
        if (!s->config.backend(s->config.backend_context, s->work, n)) return false;
    } else if (!sri_fft_portable_inplace(s->work, n, s->twiddle)) return false;
    if (s->average_count == 0) {
        s->average_first = s->next_index - n;
        memset(s->sum, 0, n * sizeof(float));
    }
    float reciprocal = 1.0f / s->normalization;
    for (unsigned k = 0; k < n; ++k) {
        float re = s->work[2u * k], im = s->work[2u * k + 1u];
        float power = (re * re + im * im) * reciprocal;
        if (!isfinite(power)) return false;
        s->sum[k] += power;
    }
    ++s->windows;
    if (++s->average_count != s->config.averages) return true;
    sri_spectrum_result result;
    memset(&result, 0, sizeof(result));
    result.meta = s->origin;
    result.meta.first_index = s->average_first;
    result.meta.timestamp_us = sample_timestamp(&s->origin, s->average_first);
    result.meta.count = (uint16_t)n;
    result.meta.flags &= SRI_SOURCE_FLAGS;
    result.end_index = s->next_index;
    result.sequence = s->observations++;
    result.fft_size = n;
    result.hop_size = s->config.hop_size;
    result.averages = s->config.averages;
    result.equivalent_noise_bandwidth_bins = s->enbw;
    result.power = s->sum; result.codes = s->codes;
    reciprocal = 1.0f / (float)s->average_count;
    for (unsigned k = 0; k < n; ++k) {
        float power = s->sum[k] *= reciprocal;
        s->codes[k] = s->power_backend==SRI_POWER_THRESHOLDS?
            sri_power_code_threshold(power):sri_power_code(power);
        result.total_power += power;
        if (power > result.peak_power) { result.peak_power = power; result.peak_bin = k; }
    }
    if (sink && sink(context, &result)) ++s->accepted; else ++s->rejected;
    s->average_count = 0;
    return true;
}
sri_dsp_status sri_spectrum_feed(sri_spectrum *s, const sri_sample_meta *m,
                                  const sri_iq8 *x, sri_spectrum_sink sink, void *context) {
    if (!s || !s->ring) return SRI_DSP_INVALID;
    sri_dsp_status status = feed_valid(m, x);
    if (status != SRI_DSP_OK) { ++s->refused_feeds; return status; }
    if (s->faulted) { ++s->refused_feeds; return SRI_DSP_BACKEND_FAILURE; }
    if (s->started && (s->ended || m->first_index != s->next_index ||
        (m->flags & SRI_FLAG_GAP_BEFORE) || !identity_equal(&s->origin, m))) {
        ++s->refused_feeds; return SRI_DSP_DISCONTINUITY;
    }
    if (!s->started) { s->origin = *m; s->next_index = m->first_index; s->started = true; }
    unsigned n = s->config.fft_size;
    for (unsigned k = 0; k < m->count; ++k) {
        s->ring[s->ring_pos] = x[k];
        if (++s->ring_pos == n) s->ring_pos = 0;
        ++s->next_index;
        bool ready = false;
        if (s->filled < n) { if (++s->filled == n) ready = true; }
        else if (++s->since_window == s->config.hop_size) ready = true;
        if (ready) {
            s->since_window = 0;
            if (!spectrum_window(s, sink, context)) {
                ++s->backend_failures; s->faulted = true; return SRI_DSP_BACKEND_FAILURE;
            }
        }
    }
    s->ended = (m->flags & SRI_FLAG_END_EPOCH) != 0;
    return SRI_DSP_OK;
}

static bool channel_config_valid(const sri_channel_config *c) {
    if (!c || !c->sample_rate_hz || !isfinite(c->center_hz) ||
        fabs((double)c->center_hz) > c->sample_rate_hz * 0.5 ||
        !c->decimation || c->decimation > 64u || c->taps < 3u ||
        c->taps > SRI_FIR_MAX_TAPS || !(c->taps & 1u) ||
        !sri_channel_backend_valid(c->backend)) return false;
    return isfinite(c->cutoff) && c->cutoff >= 0.0f && c->cutoff < 0.5 / c->decimation;
}
size_t sri_channel_workspace_size(const sri_channel_config *c) {
    if (!channel_config_valid(c)) return 0;
    size_t n = c->taps;
    return aligned_size(n * sizeof(float)) + aligned_size(2u * n * sizeof(float)) +
        (sri_channel_backend_fixed(c->backend) ? aligned_size(n * sizeof(int32_t)) : 0u);
}
bool sri_channel_init(sri_channel *s, const sri_channel_config *c, void *workspace, size_t bytes) {
    if (!s) return false;
    memset(s, 0, sizeof(*s));
    size_t need = sri_channel_workspace_size(c);
    if (!need || !workspace || ((uintptr_t)workspace & 15u) || bytes < need) return false;
    s->config = *c;
    if (!s->config.cutoff) s->config.cutoff = 0.40f / (float)c->decimation;
    memset(workspace, 0, need);
    unsigned char *p = workspace;
    s->coefficients = take_space(&p, c->taps * sizeof(float));
    if (!sri_channel_backend_fixed(c->backend)) s->history = take_space(&p, 2u * c->taps * sizeof(float));
    else {
        s->q_history = take_space(&p, 2u * c->taps * sizeof(int32_t));
        s->q_coefficients = take_space(&p, c->taps * sizeof(int32_t));
    }
    double sum = 0.0, cutoff = s->config.cutoff;
    for (unsigned k = 0; k < c->taps; ++k) {
        int m = (int)k - (int)(c->taps / 2u);
        double sinc = m ? sin(2.0 * SRI_PI * cutoff * m) / (SRI_PI * m) : 2.0 * cutoff;
        double w = 0.54 - 0.46 * cos(2.0 * SRI_PI * k / (c->taps - 1u));
        s->coefficients[k] = (float)(sinc * w);
        sum += sinc * w;
    }
    int64_t quantized_sum = 0;
    for (unsigned k = 0; k < c->taps; ++k) {
        s->coefficients[k] = (float)(s->coefficients[k] / sum);
        if (sri_channel_backend_symmetric(c->backend) && k > c->taps / 2u)
            s->coefficients[k] = s->coefficients[c->taps - 1u - k];
        if (s->q_coefficients) {
            s->q_coefficients[k] = (int32_t)lround((double)s->coefficients[k] * 32768.0);
            quantized_sum += s->q_coefficients[k];
        }
    }
    /* Keep exact unity DC gain in the quantized FIR without losing symmetry. */
    if (s->q_coefficients) s->q_coefficients[c->taps / 2u] += (int32_t)(32768 - quantized_sum);
    int64_t signed_step = llround(-(double)c->center_hz * SRI_TURN / c->sample_rate_hz);
    s->phase_step = (uint32_t)signed_step;
    double radians = 2.0 * SRI_PI * (double)signed_step / SRI_TURN;
    s->step_i = (float)cos(radians); s->step_q = (float)sin(radians);
    s->fm_scale = (float)(c->sample_rate_hz / (2.0 * SRI_PI * c->decimation));
    return true;
}
void sri_channel_reset(sri_channel *s) {
    if (!s || !s->coefficients) return;
    s->history_pos = s->filled = s->decimation_phase = 0;
    s->started = s->previous_valid = s->ended = false;
    s->next_index = s->seen = 0;
    s->phase = 0; s->oscillator_i = 1.0f; s->oscillator_q = 0.0f;
    memset(&s->origin, 0, sizeof(s->origin));
    if (s->history) memset(s->history, 0, 2u * s->config.taps * sizeof(float));
    if (s->q_history) memset(s->q_history, 0, 2u * s->config.taps * sizeof(int32_t));
}
static int32_t round_q15(int64_t x) {
    return (int32_t)(x >= 0 ? (x + 16384) / 32768 : -((-x + 16384) / 32768));
}
static void oscillator_reanchor(sri_channel *s) {
    double angle = 2.0 * SRI_PI * s->phase / SRI_TURN;
    s->oscillator_i = (float)cos(angle); s->oscillator_q = (float)sin(angle);
}
static void channel_sample(sri_channel *s, sri_iq8 input, uint64_t index,
                           sri_channel_sink sink, void *context) {
    unsigned p = s->history_pos, taps = s->config.taps;
    float oi = s->oscillator_i, oq = s->oscillator_q;
    if (!sri_channel_backend_fixed(s->config.backend)) {
        float i = input.i * (1.0f / 128.0f), q = input.q * (1.0f / 128.0f);
        s->history[2u * p] = i * oi - q * oq;
        s->history[2u * p + 1u] = q * oi + i * oq;
    } else {
        int32_t ci = (int32_t)lroundf(oi * 32768.0f), cq = (int32_t)lroundf(oq * 32768.0f);
        int32_t i = (int32_t)input.i * 256, q = (int32_t)input.q * 256;
        s->q_history[2u * p] = round_q15((int64_t)i * ci - (int64_t)q * cq);
        s->q_history[2u * p + 1u] = round_q15((int64_t)q * ci + (int64_t)i * cq);
    }
    s->history_pos = p + 1u == taps ? 0u : p + 1u;
    if (s->filled < taps) ++s->filled;
    s->phase += s->phase_step;
    s->oscillator_i = oi * s->step_i - oq * s->step_q;
    s->oscillator_q = oq * s->step_i + oi * s->step_q;
    ++s->seen;
    bool output_phase = s->decimation_phase == 0;
    if (++s->decimation_phase == s->config.decimation) s->decimation_phase = 0;
    /* Bound recurrence drift; use the integer accumulator, never accumulated
     * floating-point time. Exact partitioning does not affect this cadence. */
    if ((s->seen & 511u) == 0) oscillator_reanchor(s);
    if (s->filled < taps || !output_phase) return;
    sri_channel_result result;
    memset(&result, 0, sizeof(result));
    result.input_index = index;
    result.group_delay = taps / 2u;
    result.center_index = index - result.group_delay;
    result.stride = s->config.decimation;
    result.epoch = s->origin.epoch; result.generation = s->origin.generation;
    bool symmetric = sri_channel_backend_symmetric(s->config.backend);
    if (!sri_channel_backend_fixed(s->config.backend)) {
        float out[2];
        if (symmetric) sri_fir_f32_symmetric(s->coefficients,s->history,taps,s->history_pos,out);
        else sri_fir_f32_direct(s->coefficients,s->history,taps,s->history_pos,out);
        result.i = out[0]; result.q = out[1];
    } else {
        int64_t out[2];
        if (symmetric) sri_fir_q15_symmetric(s->q_coefficients,s->q_history,taps,s->history_pos,out);
        else sri_fir_q15_direct(s->q_coefficients,s->q_history,taps,s->history_pos,out);
        result.i = (float)round_q15(out[0]) * (1.0f / 32768.0f);
        result.q = (float)round_q15(out[1]) * (1.0f / 32768.0f);
    }
    if (s->config.demodulate) {
        float power = result.i * result.i + result.q * result.q;
        result.envelope = sqrtf(power);
        if (s->previous_valid && power > 1e-20f) {
            float re = result.i * s->previous_i + result.q * s->previous_q;
            float im = result.q * s->previous_i - result.i * s->previous_q;
            result.fm_hz = atan2f(im, re) * s->fm_scale;
            result.fm_valid = true;
        }
        s->previous_i = result.i; s->previous_q = result.q;
        s->previous_valid = power > 1e-20f;
    }
    ++s->outputs;
    if (sink && sink(context, &result)) ++s->accepted; else ++s->rejected;
}
sri_dsp_status sri_channel_feed(sri_channel *s, const sri_sample_meta *m,
                                 const sri_iq8 *x, sri_channel_sink sink, void *context) {
    if (!s || !s->coefficients) return SRI_DSP_INVALID;
    sri_dsp_status status = feed_valid(m, x);
    if (status != SRI_DSP_OK) { ++s->refused_feeds; return status; }
    if (m->sample_rate_hz != s->config.sample_rate_hz) { ++s->refused_feeds; return SRI_DSP_INVALID; }
    if (s->started && (s->ended || m->first_index != s->next_index ||
        (m->flags & SRI_FLAG_GAP_BEFORE) || !identity_equal(&s->origin, m))) {
        ++s->refused_feeds; return SRI_DSP_DISCONTINUITY;
    }
    if (!s->started) {
        s->origin = *m; s->next_index = m->first_index; s->started = true;
        s->phase = (uint32_t)m->first_index * s->phase_step;
        oscillator_reanchor(s);
    }
    for (unsigned k = 0; k < m->count; ++k) channel_sample(s, x[k], s->next_index++, sink, context);
    s->ended = (m->flags & SRI_FLAG_END_EPOCH) != 0;
    return SRI_DSP_OK;
}
void sri_channel_iq16(const sri_channel_result *value, int16_t out[2], uint64_t *clipped) {
    if (!value || !out) return;
    const float v[2] = { value->i, value->q };
    for (unsigned k = 0; k < 2; ++k) {
        double scaled = (double)v[k] * 32768.0;
        if (!isfinite(scaled)) { out[k] = 0; if (clipped) ++*clipped; }
        else if (scaled > 32767.0) { out[k] = INT16_MAX; if (clipped) ++*clipped; }
        else if (scaled < -32768.0) { out[k] = INT16_MIN; if (clipped) ++*clipped; }
        else out[k] = (int16_t)lround(scaled);
    }
}
