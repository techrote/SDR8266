#include "sri_multistage.h"
#include "sri_fir_kernels.h"
#include <math.h>
#include <string.h>
#define SRI_PI 3.14159265358979323846264338327950288
static size_t align16(size_t n) { return (n + 15u) & ~(size_t)15u; }
static void *take(unsigned char **p, size_t n) {
    void *result = *p; *p += align16(n); return result;
}
static sri_channel_config first_config(const sri_multistage_config *c) {
    sri_channel_config first = {c->sample_rate_hz, c->center_hz, c->decimation[0],
        c->taps[0], c->cutoff[0], c->backend, false};
    return first;
}
static bool valid(const sri_multistage_config *c) {
    if (!c || !c->stages || c->stages > SRI_MULTISTAGE_MAX) return false;
    sri_channel_config first = first_config(c);
    if (!sri_channel_workspace_size(&first)) return false;
    uint64_t product = 1;
    for (unsigned k = 0; k < c->stages; ++k) {
        if (!c->decimation[k] || c->decimation[k] > 64u ||
            c->taps[k] < 3u || c->taps[k] > SRI_FIR_MAX_TAPS ||
            !(c->taps[k] & 1u) || !isfinite(c->cutoff[k]) ||
            c->cutoff[k] < 0 || c->cutoff[k] >= 0.5 / c->decimation[k]) return false;
        product *= c->decimation[k];
        if (product > 4096u) return false;
    }
    return true;
}
static size_t stage_bytes(unsigned taps, sri_channel_backend backend) {
    return align16(taps * sizeof(float)) + align16(2u * taps * sizeof(float)) +
        (sri_channel_backend_fixed(backend) ? align16(taps * sizeof(int32_t)) : 0u);
}
size_t sri_multistage_workspace_size(const sri_multistage_config *c) {
    if (!valid(c)) return 0;
    sri_channel_config first = first_config(c);
    size_t bytes = sri_channel_workspace_size(&first);
    for (unsigned k = 1; k < c->stages; ++k) bytes += stage_bytes(c->taps[k], c->backend);
    return bytes;
}
static void initialize_stage(sri_fir_stage *s, unsigned factor, unsigned taps,
                              float cutoff, sri_channel_backend backend,
                              unsigned char **workspace) {
    s->factor = factor; s->taps = taps;
    s->coefficients = take(workspace, taps * sizeof(float));
    if (!sri_channel_backend_fixed(backend)) s->history = take(workspace, 2u * taps * sizeof(float));
    else {
        s->q_history = take(workspace, 2u * taps * sizeof(int32_t));
        s->q_coefficients = take(workspace, taps * sizeof(int32_t));
    }
    double fc = cutoff ? cutoff : (double)(0.4f / (float)factor), sum = 0;
    for (unsigned k = 0; k < taps; ++k) {
        int m = (int)k - (int)(taps / 2u);
        double sinc = m ? sin(2 * SRI_PI * fc * m) / (SRI_PI * m) : 2 * fc;
        double w = 0.54 - 0.46 * cos(2 * SRI_PI * k / (taps - 1u));
        s->coefficients[k] = (float)(sinc * w); sum += sinc * w;
    }
    int64_t qsum = 0;
    for (unsigned k = 0; k < taps; ++k) {
        s->coefficients[k] = (float)(s->coefficients[k] / sum);
        if (sri_channel_backend_symmetric(backend) && k > taps / 2u)
            s->coefficients[k] = s->coefficients[taps - 1u - k];
        if (s->q_coefficients) {
            s->q_coefficients[k] = (int32_t)lround(s->coefficients[k] * 32768.0);
            qsum += s->q_coefficients[k];
        }
    }
    if (s->q_coefficients) s->q_coefficients[taps / 2u] += (int32_t)(32768 - qsum);
}
bool sri_multistage_init(sri_multistage *s, const sri_multistage_config *c,
                         void *workspace, size_t bytes) {
    if (!s) return false;
    memset(s, 0, sizeof(*s));
    size_t needed = sri_multistage_workspace_size(c);
    if (!needed || !workspace || ((uintptr_t)workspace & 15u) || bytes < needed) return false;
    memset(workspace, 0, needed);
    s->config = *c;
    sri_channel_config first = first_config(c);
    size_t first_bytes = sri_channel_workspace_size(&first);
    if (!sri_channel_init(&s->first, &first, workspace, first_bytes)) return false;
    unsigned char *p = (unsigned char *)workspace + first_bytes;
    s->total_decimation = c->decimation[0];
    s->group_delay = c->taps[0] / 2u;
    for (unsigned k = 1; k < c->stages; ++k) {
        initialize_stage(&s->later[k - 1u], c->decimation[k], c->taps[k],
            c->cutoff[k], c->backend, &p);
        s->group_delay += s->total_decimation * (c->taps[k] / 2u);
        s->total_decimation *= c->decimation[k];
    }
    s->fm_scale = (float)(c->sample_rate_hz / (2.0 * SRI_PI * s->total_decimation));
    return true;
}
void sri_multistage_reset(sri_multistage *s) {
    if (!s || !s->first.coefficients) return;
    sri_channel_reset(&s->first);
    for (unsigned k = 1; k < s->config.stages; ++k) {
        sri_fir_stage *stage = &s->later[k - 1u];
        stage->position = stage->filled = stage->decimation_phase = 0; stage->seen = 0;
        if (stage->history) memset(stage->history, 0, 2u * stage->taps * sizeof(float));
        if (stage->q_history) memset(stage->q_history, 0, 2u * stage->taps * sizeof(int32_t));
    }
    s->previous_valid = false;
    s->sink = NULL; s->sink_context = NULL;
}
static int32_t roundq(int64_t x) {
    return (int32_t)(x >= 0 ? (x + 16384) / 32768 : -((-x + 16384) / 32768));
}
static bool stage_sample(sri_fir_stage *s, float *i, float *q, bool symmetric) {
    unsigned pos = s->position, taps = s->taps;
    if (s->history) { s->history[2u * pos] = *i; s->history[2u * pos + 1u] = *q; }
    else {
        s->q_history[2u * pos] = (int32_t)lroundf(*i * 32768.0f);
        s->q_history[2u * pos + 1u] = (int32_t)lroundf(*q * 32768.0f);
    }
    if (++s->position == taps) s->position = 0;
    if (s->filled < taps) ++s->filled;
    ++s->seen;
    bool output_phase = s->decimation_phase == 0;
    if (++s->decimation_phase == s->factor) s->decimation_phase = 0;
    if (s->filled < taps || !output_phase) return false;
    if (s->history) {
        float out[2];
        if (symmetric) sri_fir_f32_symmetric(s->coefficients,s->history,taps,s->position,out);
        else sri_fir_f32_direct(s->coefficients,s->history,taps,s->position,out);
        *i = out[0]; *q = out[1];
    } else {
        int64_t out[2];
        if (symmetric) sri_fir_q15_symmetric(s->q_coefficients,s->q_history,taps,s->position,out);
        else sri_fir_q15_direct(s->q_coefficients,s->q_history,taps,s->position,out);
        *i = (float)roundq(out[0]) / 32768.0f; *q = (float)roundq(out[1]) / 32768.0f;
    }
    return true;
}
static bool pass_first(void *context, const sri_channel_result *first) {
    sri_multistage *s = context;
    float i = first->i, q = first->q;
    for (unsigned k = 1; k < s->config.stages; ++k) {
        if (!stage_sample(&s->later[k - 1u], &i, &q,
                          sri_channel_backend_symmetric(s->config.backend))) return true;
    }
    sri_channel_result result = *first;
    result.i = i; result.q = q;
    result.group_delay = s->group_delay; result.stride = s->total_decimation;
    result.center_index = result.input_index - s->group_delay;
    result.fm_valid = false; result.envelope = result.fm_hz = 0;
    if (s->config.demodulate) {
        float power = i * i + q * q;
        result.envelope = sqrtf(power);
        if (s->previous_valid && power > 1e-20f) {
            float re = i * s->previous_i + q * s->previous_q;
            float im = q * s->previous_i - i * s->previous_q;
            result.fm_hz = atan2f(im, re) * s->fm_scale;
            result.fm_valid = true;
        }
        s->previous_i = i; s->previous_q = q; s->previous_valid = power > 1e-20f;
    }
    ++s->outputs;
    if (s->sink && s->sink(s->sink_context, &result)) ++s->accepted; else ++s->rejected;
    return true; /* Intermediate value was accepted even if final export refused. */
}
sri_dsp_status sri_multistage_feed(sri_multistage *s, const sri_sample_meta *m,
                                    const sri_iq8 *x, sri_channel_sink sink, void *context) {
    if (!s || !s->first.coefficients) return SRI_DSP_INVALID;
    s->sink = sink; s->sink_context = context;
    sri_dsp_status result = sri_channel_feed(&s->first, m, x, pass_first, s);
    s->sink = NULL; s->sink_context = NULL;
    return result;
}
