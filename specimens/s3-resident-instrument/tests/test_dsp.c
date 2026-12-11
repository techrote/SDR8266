/* Independent numerical oracles for the production C implementation.
 * Host execution is not ESP32-S3 throughput or physical RF qualification. */
#include "sri_dsp.h"
#include <float.h>
#include <inttypes.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdalign.h>

#define PI 3.14159265358979323846264338327950288
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); exit(1); } } while (0)
static double max_dft_error, max_channel_error, max_q15_error;
static uint64_t dft_bins, channel_samples, partition_pairs, assertions;
static alignas(16) unsigned char spectrum_memory[2][65536];
static alignas(16) unsigned char channel_memory[2][4096];
static sri_iq8 input[16384];
static sri_sample_meta meta(uint64_t first, unsigned n) {
    sri_sample_meta m;
    memset(&m, 0, sizeof(m));
    m.first_index = first; m.timestamp_us = 1234567;
    m.generation = 7; m.epoch = 3; m.config_id = 12;
    m.sample_rate_hz = 125000; m.count = (uint16_t)n; m.flags = SRI_FLAG_SYNTHETIC;
    return m;
}
static int8_t quantize(double x) {
    long code = lround(x);
    return (int8_t)(code > 127 ? 127 : code < -128 ? -128 : code);
}
static uint32_t random_state;
static uint32_t random_u32(void) {
    random_state = random_state * 1664525u + 1013904223u;
    return random_state;
}
static void fixture(unsigned count, unsigned n, unsigned kind) {
    random_state = 0x5b19u + kind;
    for (unsigned i = 0; i < count; ++i) {
        double t = 2.0 * PI * i / n;
        if (kind == 0) input[i] = (sri_iq8){ quantize(80 * cos(7 * t) + 21 * cos(19.25 * t)), quantize(80 * sin(7 * t) - 21 * sin(19.25 * t)) };
        else if (kind == 1) input[i] = (sri_iq8){ (int8_t)(random_u32() >> 24), (int8_t)(random_u32() >> 24) };
        else if (kind == 2) input[i] = (sri_iq8){ (i & 1u) ? INT8_MAX : INT8_MIN, (i & 2u) ? INT8_MIN : INT8_MAX };
        else input[i] = (sri_iq8){ quantize(73 * cos(0.00013 * i * i)), quantize(73 * sin(0.00013 * i * i)) };
    }
}
/* Direct DFT and window generation use no implementation helpers/tables. */
static double direct_power(const sri_iq8 *x, unsigned n, unsigned bin, sri_window window) {
    double re = 0, im = 0, sum = 0;
    for (unsigned j = 0; j < n; ++j) {
        double w = window == SRI_WINDOW_RECT ? 1.0 : 0.5 - 0.5 * cos(2.0 * PI * j / n);
        double angle = -2.0 * PI * j * bin / n, c = cos(angle), s = sin(angle);
        double xi = w * x[j].i / 128.0, xq = w * x[j].q / 128.0;
        re += xi * c - xq * s; im += xq * c + xi * s; sum += w;
    }
    return (re * re + im * im) / (sum * sum);
}
typedef struct { sri_spectrum_config config; uint64_t origin; unsigned calls; } dft_context;
static bool check_dft(void *opaque, const sri_spectrum_result *r) {
    dft_context *c = opaque;
    unsigned offset = (unsigned)(r->meta.first_index - c->origin);
    CHECK(r->fft_size == c->config.fft_size);
    CHECK(r->end_index - r->meta.first_index == r->fft_size + (r->averages - 1u) * r->hop_size);
    CHECK(r->sequence == c->calls);
    CHECK(r->meta.generation == 7 && r->meta.epoch == 3 && r->meta.config_id == 12);
    CHECK(fabs(r->equivalent_noise_bandwidth_bins - (c->config.window == SRI_WINDOW_RECT ? 1.0 : 1.5)) < 1e-6);
    for (unsigned k = 0; k < r->fft_size; ++k) {
        double reference = 0;
        for (unsigned a = 0; a < r->averages; ++a) reference += direct_power(input + offset + a * r->hop_size, r->fft_size, k, c->config.window);
        reference /= r->averages;
        double error = fabs(reference - r->power[k]);
        if (error > max_dft_error) max_dft_error = error;
        CHECK(error < 2e-6);
        CHECK(isfinite(r->power[k]) && r->power[k] >= 0);
        ++dft_bins;
    }
    ++c->calls;
    return true;
}
static void spectrum_oracles(void) {
    for (unsigned n = SRI_FFT_MIN; n <= SRI_FFT_MAX; n <<= 1) {
        for (unsigned w = 0; w < 2; ++w) {
            sri_spectrum_config config = {n, n, 1, (sri_window)w, NULL, NULL};
            for (unsigned f = 0; f < 4; ++f) {
                fixture(n, n, f);
                sri_spectrum state;
                CHECK(sri_spectrum_init(&state, &config, spectrum_memory[0], sizeof(spectrum_memory[0])));
                dft_context context = {config, 9000, 0};
                sri_sample_meta m = meta(context.origin, n);
                CHECK(sri_spectrum_feed(&state, &m, input, check_dft, &context) == SRI_DSP_OK);
                CHECK(context.calls == 1 && state.accepted == 1 && state.windows == 1);
                ++assertions;
            }
        }
    }
    sri_spectrum_config config = {128, 37, 5, SRI_WINDOW_HANN, NULL, NULL};
    fixture(1879, 128, 3);
    sri_spectrum state;
    CHECK(sri_spectrum_init(&state, &config, spectrum_memory[0], sizeof(spectrum_memory[0])));
    dft_context context = {config, 1000, 0};
    sri_sample_meta m = meta(context.origin, 1879);
    CHECK(sri_spectrum_feed(&state, &m, input, check_dft, &context) == SRI_DSP_OK);
    CHECK(context.calls == 9 && state.windows == 48);
    ++assertions;
}

static bool independent_fft(void *opaque, float *data, unsigned n) {
    unsigned *calls = opaque; ++*calls;
    CHECK(((uintptr_t)data & 15u) == 0);
    double out[2 * SRI_FFT_MAX];
    for (unsigned k = 0; k < n; ++k) {
        double re = 0, im = 0;
        for (unsigned j = 0; j < n; ++j) {
            double angle = -2 * PI * j * k / n;
            re += data[2*j] * cos(angle) - data[2*j+1] * sin(angle);
            im += data[2*j+1] * cos(angle) + data[2*j] * sin(angle);
        }
        out[2*k] = re; out[2*k+1] = im;
    }
    for (unsigned k = 0; k < 2*n; ++k) data[k] = (float)out[k];
    return true;
}
static void external_backend_oracle(void) {
    unsigned calls = 0;
    sri_spectrum_config c = {128,64,2,SRI_WINDOW_HANN,NULL,NULL};
    size_t portable_bytes = sri_spectrum_workspace_size(&c);
    c.backend = independent_fft; c.backend_context = &calls;
    CHECK(sri_spectrum_workspace_size(&c) + 128 * sizeof(float) == portable_bytes);
    sri_spectrum s;
    CHECK(sri_spectrum_init(&s,&c,spectrum_memory[0],sizeof(spectrum_memory[0])));
    CHECK(s.twiddle == NULL);
    fixture(512,128,1);
    dft_context context = {c,0,0}; sri_sample_meta m = meta(0,512);
    CHECK(sri_spectrum_feed(&s,&m,input,check_dft,&context) == SRI_DSP_OK);
    CHECK(calls == 7 && context.calls == 3 && s.windows == calls);
    ++assertions;
}

typedef struct { unsigned count; uint64_t first[128], end[128]; float power[128][512]; } spectrum_capture;
static bool save_spectrum(void *opaque, const sri_spectrum_result *r) {
    spectrum_capture *c = opaque;
    CHECK(c->count < 128 && r->fft_size <= 512);
    c->first[c->count] = r->meta.first_index;
    c->end[c->count] = r->end_index;
    memcpy(c->power[c->count], r->power, r->fft_size * sizeof(float));
    ++c->count;
    return true;
}
static bool refuse_spectrum(void *opaque, const sri_spectrum_result *r) { (void)opaque; (void)r; return false; }
static bool fail_fft(void *opaque, float *data, unsigned n) { (void)opaque; (void)data; (void)n; return false; }
static bool nan_fft(void *opaque, float *data, unsigned n) { (void)opaque; (void)n; data[0] = NAN; return true; }
static void spectrum_partition_and_refusal(void) {
    const unsigned parts[] = {1, 7, 512, 19, 83, 301};
    for (unsigned n = 64; n <= 512; n <<= 1) {
        for (unsigned overlap = 0; overlap < 3; ++overlap) {
            sri_spectrum_config config = {n, n >> overlap, 3, SRI_WINDOW_HANN, NULL, NULL};
            sri_spectrum states[2];
            spectrum_capture *a = calloc(1, sizeof(*a)), *b = calloc(1, sizeof(*b));
            CHECK(a && b);
            fixture(4096, n, 1);
            CHECK(sri_spectrum_init(&states[0], &config, spectrum_memory[0], sizeof(spectrum_memory[0])));
            CHECK(sri_spectrum_init(&states[1], &config, spectrum_memory[1], sizeof(spectrum_memory[1])));
            sri_sample_meta m = meta(UINT64_C(1) << 40, 4096);
            CHECK(sri_spectrum_feed(&states[0], &m, input, save_spectrum, a) == SRI_DSP_OK);
            unsigned offset = 0, part = 0;
            while (offset < 4096) {
                unsigned count = parts[part++ % (sizeof(parts) / sizeof(parts[0]))];
                if (count > 4096 - offset) count = 4096 - offset;
                m = meta((UINT64_C(1) << 40) + offset, count);
                CHECK(sri_spectrum_feed(&states[1], &m, input + offset, save_spectrum, b) == SRI_DSP_OK);
                offset += count;
            }
            CHECK(a->count == b->count);
            for (unsigned j = 0; j < a->count; ++j) {
                CHECK(a->first[j] == b->first[j] && a->end[j] == b->end[j]);
                CHECK(memcmp(a->power[j], b->power[j], n * sizeof(float)) == 0);
            }
            ++partition_pairs; free(a); free(b);
        }
    }
    sri_spectrum state;
    sri_spectrum_config c = {64, 64, 1, SRI_WINDOW_RECT, NULL, NULL};
    size_t size = sri_spectrum_workspace_size(&c);
    CHECK(!sri_spectrum_init(&state, &c, spectrum_memory[0] + 1, size));
    CHECK(!sri_spectrum_init(&state, &c, spectrum_memory[0], size - 1));
    CHECK(sri_spectrum_init(&state, &c, spectrum_memory[0], size));
    sri_sample_meta m = meta(0, 64);
    CHECK(sri_spectrum_feed(&state, &m, input, refuse_spectrum, NULL) == SRI_DSP_OK);
    CHECK(state.rejected == 1 && state.accepted == 0);
    uint64_t next = state.next_index;
    m.first_index = 65;
    CHECK(sri_spectrum_feed(&state, &m, input, NULL, NULL) == SRI_DSP_DISCONTINUITY);
    CHECK(state.next_index == next);
    m.first_index = 64; m.epoch++;
    CHECK(sri_spectrum_feed(&state, &m, input, NULL, NULL) == SRI_DSP_DISCONTINUITY);
    m.epoch--; m.flags |= SRI_FLAG_GAP_BEFORE;
    CHECK(sri_spectrum_feed(&state, &m, input, NULL, NULL) == SRI_DSP_DISCONTINUITY);
    m.flags = SRI_FLAG_SYNTHETIC | SRI_FLAG_END_EPOCH;
    CHECK(sri_spectrum_feed(&state, &m, input, NULL, NULL) == SRI_DSP_OK);
    m.first_index = 128; m.flags = SRI_FLAG_SYNTHETIC;
    CHECK(sri_spectrum_feed(&state, &m, input, NULL, NULL) == SRI_DSP_DISCONTINUITY);
    sri_spectrum_reset(&state);
    m.first_index = UINT64_MAX - 63;
    CHECK(sri_spectrum_feed(&state, &m, input, NULL, NULL) == SRI_DSP_INDEX_OVERFLOW);
    m.first_index = UINT64_MAX - 64;
    CHECK(sri_spectrum_feed(&state, &m, input, NULL, NULL) == SRI_DSP_OK);
    CHECK(state.next_index == UINT64_MAX);
    c.backend = fail_fft;
    CHECK(sri_spectrum_init(&state, &c, spectrum_memory[0], size));
    m = meta(0, 64);
    CHECK(sri_spectrum_feed(&state, &m, input, NULL, NULL) == SRI_DSP_BACKEND_FAILURE);
    CHECK(state.faulted && state.backend_failures == 1);
    m.first_index = 64;
    CHECK(sri_spectrum_feed(&state, &m, input, NULL, NULL) == SRI_DSP_BACKEND_FAILURE);
    c.backend = nan_fft;
    CHECK(sri_spectrum_init(&state, &c, spectrum_memory[0], size));
    m = meta(0, 64);
    CHECK(sri_spectrum_feed(&state, &m, input, NULL, NULL) == SRI_DSP_BACKEND_FAILURE);
    CHECK(sri_power_code(0) == 0 && sri_power_code(1) == 245 && sri_power_code(INFINITY) == 255);
    assertions += 20;
}

typedef struct {uint64_t expected[3];unsigned count;} timestamp_context;
static bool check_timestamp(void *context,const sri_spectrum_result *r) {
    timestamp_context *c=context;CHECK(c->count<3);
    CHECK(r->meta.first_index==1000u+128u*c->count);
    CHECK(r->meta.timestamp_us==c->expected[c->count]);++c->count;return true;
}
static void spectrum_timestamps(void) {
    const uint16_t sources[]={SRI_FLAG_SYNTHETIC,SRI_FLAG_REPLAY,SRI_FLAG_PHYSICAL};
    for(unsigned source=0;source<3;++source)for(unsigned anchor=0;anchor<3;++anchor) {
        sri_spectrum_config c={128,128,1,SRI_WINDOW_HANN,NULL,NULL};sri_spectrum s;
        CHECK(sri_spectrum_init(&s,&c,spectrum_memory[0],sizeof(spectrum_memory[0])));
        timestamp_context result={{0,0,0},0};sri_sample_meta m=meta(1000,384);
        m.flags=sources[source];m.timestamp_us=anchor==0?0:anchor==1?7000:UINT64_MAX-1024;
        if(anchor==0 && source==0){result.expected[1]=1024;result.expected[2]=2048;}
        if(anchor==1){result.expected[0]=7000;result.expected[1]=8024;result.expected[2]=9048;}
        if(anchor==2){result.expected[0]=UINT64_MAX-1024;result.expected[1]=UINT64_MAX;result.expected[2]=0;}
        CHECK(sri_spectrum_feed(&s,&m,input,check_timestamp,&result)==SRI_DSP_OK);
        CHECK(result.count==3);++assertions;
    }
}

typedef struct { sri_channel_config config; uint64_t origin; unsigned calls; bool fixed; } channel_oracle_context;
static void independent_coefficients(const sri_channel_config *c, double *h) {
    double sum = 0, cutoff = c->cutoff ? c->cutoff : (double)(0.40f / (float)c->decimation);
    for (unsigned k = 0; k < c->taps; ++k) {
        int m = (int)k - (int)c->taps / 2;
        h[k] = (m ? sin(2 * PI * cutoff * m) / (PI * m) : 2 * cutoff) *
            (0.54 - 0.46 * cos(2 * PI * k / (c->taps - 1u)));
        sum += h[k];
    }
    for (unsigned k = 0; k < c->taps; ++k) h[k] /= sum;
}
static bool check_channel_oracle(void *opaque, const sri_channel_result *r) {
    channel_oracle_context *ctx = opaque;
    const sri_channel_config *c = &ctx->config;
    unsigned end = (unsigned)(r->input_index - ctx->origin);
    double h[SRI_FIR_MAX_TAPS], ri = 0, rq = 0;
    independent_coefficients(c, h);
    uint32_t tuning = (uint32_t)llround(-(double)c->center_hz * 4294967296.0 / c->sample_rate_hz);
    for (unsigned k = 0; k < c->taps; ++k) {
        uint64_t index = r->input_index - k;
        uint32_t phase = (uint32_t)index * tuning;
        double angle = 2 * PI * phase / 4294967296.0;
        double oi = cos(angle), oq = sin(angle);
        double xi = input[end - k].i / 128.0, xq = input[end - k].q / 128.0;
        ri += h[k] * (xi * oi - xq * oq); rq += h[k] * (xq * oi + xi * oq);
    }
    double error = fmax(fabs(ri - r->i), fabs(rq - r->q));
    if (ctx->fixed) { if (error > max_q15_error) max_q15_error = error; CHECK(error < 0.0008); }
    else { if (error > max_channel_error) max_channel_error = error; CHECK(error < 0.00004); }
    CHECK(r->center_index + r->group_delay == r->input_index);
    CHECK((end % c->decimation) == 0 && end >= c->taps - 1u);
    CHECK(r->epoch == 3 && r->generation == 7 && r->stride == c->decimation);
    if (c->demodulate) CHECK(fabs(r->envelope - hypot(r->i, r->q)) < 2e-7);
    ++ctx->calls; ++channel_samples;
    return true;
}
static void channel_oracles(void) {
    const unsigned factors[] = {2, 4, 8, 16};
    const float centers[] = {0, 3400.25f, -27000.0f};
    for (unsigned backend = 0; backend < 4; ++backend) {
        for (unsigned d = 0; d < 4; ++d) {
            for (unsigned f = 0; f < 3; ++f) {
                sri_channel_config c = {125000, centers[f], factors[d], factors[d] < 8 ? 65 : 129, 0, (sri_channel_backend)backend, true};
                sri_channel state;
                CHECK(sri_channel_init(&state, &c, channel_memory[0], sizeof(channel_memory[0])));
                fixture(2048, 512, f);
                uint64_t origin = (UINT64_C(1) << 40) + 65473;
                channel_oracle_context ctx = {c, origin, 0, (backend & 1u) != 0};
                unsigned offset = 0;
                const unsigned sizes[] = {1, 13, 97, 511, 129};
                unsigned p = 0;
                while (offset < 2048) {
                    unsigned n = sizes[p++ % 5]; if (n > 2048 - offset) n = 2048 - offset;
                    sri_sample_meta m = meta(origin + offset, n);
                    CHECK(sri_channel_feed(&state, &m, input + offset, check_channel_oracle, &ctx) == SRI_DSP_OK);
                    offset += n;
                }
                CHECK(ctx.calls == state.outputs && state.accepted == state.outputs);
                ++assertions;
            }
        }
    }
}
typedef struct { unsigned count; sri_channel_result values[8192]; } channel_capture;
static bool save_channel(void *opaque, const sri_channel_result *r) {
    channel_capture *c = opaque; CHECK(c->count < 8192); c->values[c->count++] = *r; return true;
}
static bool refuse_channel(void *opaque, const sri_channel_result *r) { (void)opaque; (void)r; return false; }
static void channel_partitions_and_demod(void) {
    for (unsigned backend = 0; backend < 4; ++backend) {
        sri_channel_config c = {125000, 18000, 4, 65, 0, (sri_channel_backend)backend, true};
        sri_channel s[2];
        channel_capture *a = calloc(1, sizeof(*a)), *b = calloc(1, sizeof(*b));
        CHECK(a && b);
        for (unsigned j = 0; j < 4096; ++j) {
            double angle = 2 * PI * 18800.0 * j / c.sample_rate_hz;
            input[j] = (sri_iq8){quantize(86 * cos(angle)), quantize(86 * sin(angle))};
        }
        CHECK(sri_channel_init(&s[0], &c, channel_memory[0], sizeof(channel_memory[0])));
        CHECK(sri_channel_init(&s[1], &c, channel_memory[1], sizeof(channel_memory[1])));
        sri_sample_meta m = meta(0, 4096);
        CHECK(sri_channel_feed(&s[0], &m, input, save_channel, a) == SRI_DSP_OK);
        for (unsigned offset = 0; offset < 4096;) {
            unsigned n = (offset % 271) + 1; if (n > 4096 - offset) n = 4096 - offset;
            m = meta(offset, n);
            CHECK(sri_channel_feed(&s[1], &m, input + offset, save_channel, b) == SRI_DSP_OK);
            offset += n;
        }
        CHECK(a->count == b->count);
        CHECK(memcmp(a->values, b->values, a->count * sizeof(a->values[0])) == 0);
        double frequency = 0, envelope = 0;
        unsigned valid = 0;
        for (unsigned j = 0; j < a->count; ++j) if (a->values[j].fm_valid) {
            frequency += a->values[j].fm_hz; envelope += a->values[j].envelope; ++valid;
        }
        CHECK(valid > 500 && fabs(frequency / valid - 800.0) < 0.2);
        CHECK(fabs(envelope / valid - 86.0 / 128.0) < 0.01);
        m = meta(5000, 1);
        CHECK(sri_channel_feed(&s[0], &m, input, NULL, NULL) == SRI_DSP_DISCONTINUITY);
        m = meta(4096, 1); m.generation++;
        CHECK(sri_channel_feed(&s[0], &m, input, NULL, NULL) == SRI_DSP_DISCONTINUITY);
        sri_channel_reset(&s[0]);
        m = meta(5000, 128);
        CHECK(sri_channel_feed(&s[0], &m, input, refuse_channel, NULL) == SRI_DSP_OK);
        CHECK(s[0].rejected > 0);
        ++partition_pairs; free(a); free(b);
    }
    sri_channel_result sample; memset(&sample, 0, sizeof(sample));
    sample.i = 2; sample.q = -2;
    uint64_t clipped = 0; int16_t output[2];
    sri_channel_iq16(&sample, output, &clipped);
    CHECK(output[0] == INT16_MAX && output[1] == INT16_MIN && clipped == 2);
    sample.i = NAN; sample.q = 0.5f;
    sri_channel_iq16(&sample, output, &clipped);
    CHECK(output[0] == 0 && output[1] == 16384 && clipped == 3);
    assertions += 8;
}
static double response(const double *h, unsigned n, double f) {
    double i = 0, q = 0;
    for (unsigned k = 0; k < n; ++k) { i += h[k] * cos(2 * PI * f * k); q += h[k] * sin(2 * PI * f * k); }
    return hypot(i, q);
}
static void filter_report(void) {
    printf("\"filter_responses\":[");
    for (unsigned d = 2; d <= 16; d <<= 1) {
        sri_channel_config c = {125000, 0, d, d < 8 ? 65 : 129, 0, SRI_CHANNEL_F32, false};
        double h[SRI_FIR_MAX_TAPS]; independent_coefficients(&c, h);
        double pass = response(h, c.taps, 0.2 / d), edge = response(h, c.taps, 0.5 / d);
        double worst_stop = 0;
        for (unsigned k = 0; k <= 4096; ++k) {
            double f = 0.5 / d + (0.5 - 0.5 / d) * k / 4096;
            double v = response(h, c.taps, f); if (v > worst_stop) worst_stop = v;
        }
        CHECK(fabs(response(h, c.taps, 0) - 1) < 1e-12);
        CHECK(pass > 0.97 && pass < 1.03);
        if (d <= 8) CHECK(20 * log10(worst_stop) < -40.0);
        printf("%s{\"decimation\":%u,\"taps\":%u,\"pass_at_0p2_over_D_db\":%.9g,\"nyquist_edge_db\":%.9g,\"worst_stop_db\":%.9g}", d == 2 ? "" : ",", d, c.taps, 20 * log10(pass), 20 * log10(edge), 20 * log10(worst_stop));
    }
    printf("]");
}
int main(void) {
    spectrum_oracles(); external_backend_oracle(); spectrum_partition_and_refusal(); spectrum_timestamps();
    channel_oracles(); channel_partitions_and_demod();
    printf("{\"status\":\"PASS\",\"evidence_kind\":\"native-production-C-independent-oracles\",\"target_execution\":false,\"dft_bins\":%" PRIu64 ",\"max_dft_power_error\":%.12g,\"channel_oracle_samples\":%" PRIu64 ",\"max_f32_channel_error\":%.12g,\"max_q15_channel_error\":%.12g,\"partition_comparisons\":%" PRIu64 ",\"case_groups\":%" PRIu64 ",", dft_bins, max_dft_error, channel_samples, max_channel_error, max_q15_error, partition_pairs, assertions);
    filter_report(); puts("}");
    return 0;
}
