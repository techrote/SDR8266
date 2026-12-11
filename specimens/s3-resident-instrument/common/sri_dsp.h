/* S3 Resident Instrument: allocation-free DSP, code-normalized observations. */
#ifndef SRI_DSP_H
#define SRI_DSP_H
#include "sri_types.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define SRI_FFT_MIN 64u
#define SRI_FFT_MAX 2048u
#define SRI_FIR_MAX_TAPS 129u
#define SRI_DSP_ALIGNMENT 16u

typedef enum {
    SRI_DSP_OK = 0, SRI_DSP_INVALID, SRI_DSP_DISCONTINUITY,
    SRI_DSP_INDEX_OVERFLOW, SRI_DSP_BACKEND_FAILURE
} sri_dsp_status;
typedef enum { SRI_WINDOW_HANN = 0, SRI_WINDOW_RECT = 1 } sri_window;
typedef enum { SRI_POWER_LOG10 = 0, SRI_POWER_THRESHOLDS = 1 } sri_power_backend;

/* In-place, forward, unnormalized complex FFT. Output must be in natural bin
 * order. A production spectrum executes only the selected implementation. */
typedef bool (*sri_fft_backend)(void *context, float *interleaved, unsigned n);
typedef struct {
    unsigned fft_size, hop_size, averages;
    sri_window window;
    sri_fft_backend backend; /* NULL selects cached-twiddle portable C. */
    void *backend_context;
} sri_spectrum_config;

/* Power is squared coherent complex amplitude, not PSD or calibrated RF power.
 * Bins are unshifted: k<N/2 positive, k>=N/2 negative. A periodic Hann is used.
 * The complete averaging span is [meta.first_index,end_index); successive
 * windows may overlap. timestamp_us is nominal-rate interpolation from the
 * first input block's epoch anchor. A zero anchor is a valid nominal origin
 * for generated input; it means unknown for replay/physical input. Timestamp
 * overflow is reported as zero. This is not a fitted hardware-clock
 * measurement. Pointers are borrowed for the synchronous callback. */
typedef struct {
    sri_sample_meta meta;
    uint64_t end_index, sequence;
    unsigned fft_size, hop_size, averages, peak_bin;
    float peak_power, total_power, equivalent_noise_bandwidth_bins;
    const float *power;
    const uint8_t *codes; /* -100..+4 dB, nearest U8, matching predecessor. */
} sri_spectrum_result;
typedef bool (*sri_spectrum_sink)(void *context, const sri_spectrum_result *result);

typedef struct {
    sri_spectrum_config config;
    sri_sample_meta origin;
    sri_iq8 *ring;
    float *window, *twiddle, *work, *sum;
    uint8_t *codes;
    unsigned ring_pos, filled, since_window, average_count;
    float normalization, enbw;
    uint64_t next_index, average_first, windows, observations;
    uint64_t accepted, rejected, refused_feeds, backend_failures;
    bool started, faulted, ended;
    sri_power_backend power_backend;
} sri_spectrum;

bool sri_fft_valid_size(unsigned n);
/* Direct cached-twiddle kernel for finite diagnostic timing. Twiddle contains
 * N floats (N/2 complex forward roots), as prepared by portable spectrum init. */
bool sri_fft_portable_inplace(float *interleaved, unsigned n, const float *twiddle);
size_t sri_spectrum_workspace_size(const sri_spectrum_config *config);
/* Workspace must be SRI_DSP_ALIGNMENT aligned and remains owned by the caller.
 * Initialization performs all coefficient generation. No feed allocates. */
bool sri_spectrum_init(sri_spectrum *state, const sri_spectrum_config *config,
                       void *workspace, size_t bytes);
/* Optional experimental compressor, selected before the first feed or after
 * explicit reset. Init selects LOG10. Reset preserves this selection. Caller
 * must include it in the instrument's reproducible configuration identity. */
bool sri_spectrum_set_power_backend(sri_spectrum *state,sri_power_backend backend);
/* Reset drops an unfinished window/average, preserving configuration and
 * lifetime counters. Call explicitly at an acquisition epoch discontinuity. */
void sri_spectrum_reset(sri_spectrum *state);
sri_dsp_status sri_spectrum_feed(sri_spectrum *state,
                                  const sri_sample_meta *meta,
                                  const sri_iq8 *samples,
                                  sri_spectrum_sink sink, void *context);
uint8_t sri_power_code(float power);
/* Bounded eight-comparison binary32 threshold search, no log or allocation.
 * Same -100..+4 dB units. Transitions follow the ideal mathematical quantizer;
 * platform log10f rounding can differ by one code at boundary-adjacent powers.
 * NaN/nonpositive -> 0; positive infinity -> 255. 1020 immutable table bytes. */
uint8_t sri_power_code_threshold(float power);

typedef enum {
    SRI_CHANNEL_F32 = 0, SRI_CHANNEL_Q15 = 1,
    SRI_CHANNEL_F32_SYMMETRIC = 2, SRI_CHANNEL_Q15_SYMMETRIC = 3
} sri_channel_backend;
static inline bool sri_channel_backend_valid(sri_channel_backend b) {
    return (unsigned)b <= (unsigned)SRI_CHANNEL_Q15_SYMMETRIC;
}
static inline bool sri_channel_backend_fixed(sri_channel_backend b) {
    return b == SRI_CHANNEL_Q15 || b == SRI_CHANNEL_Q15_SYMMETRIC;
}
static inline bool sri_channel_backend_symmetric(sri_channel_backend b) {
    return b == SRI_CHANNEL_F32_SYMMETRIC || b == SRI_CHANNEL_Q15_SYMMETRIC;
}
typedef struct {
    uint32_t sample_rate_hz;
    float center_hz;
    unsigned decimation, taps;
    /* Cutoff in cycles/input sample, strictly below 0.5/decimation.
     * 0 chooses 0.40/decimation. This is the half-amplitude FIR cutoff. */
    float cutoff;
    /* Symmetric alternatives pair equal FIR coefficients. They retain full
     * state and warmup geometry; float summation order changes. No SIMD or
     * target-speed claim follows from selecting an alternative. */
    sri_channel_backend backend;
    bool demodulate;
} sri_channel_config;
typedef struct {
    uint64_t input_index, center_index;
    uint32_t epoch, generation, stride, group_delay;
    float i, q, envelope, fm_hz;
    bool fm_valid;
} sri_channel_result;
typedef bool (*sri_channel_sink)(void *context, const sri_channel_result *result);
typedef struct {
    sri_channel_config config;
    sri_sample_meta origin;
    float *coefficients, *history;
    int32_t *q_coefficients, *q_history;
    unsigned history_pos, filled, decimation_phase;
    uint32_t phase, phase_step;
    float oscillator_i, oscillator_q, step_i, step_q, previous_i, previous_q;
    float fm_scale;
    uint64_t next_index, seen, outputs, accepted, rejected, refused_feeds;
    bool started, previous_valid, ended;
} sri_channel;

size_t sri_channel_workspace_size(const sri_channel_config *config);
bool sri_channel_init(sri_channel *state, const sri_channel_config *config,
                      void *workspace, size_t bytes);
void sri_channel_reset(sri_channel *state);
sri_dsp_status sri_channel_feed(sri_channel *state,
                                 const sri_sample_meta *meta,
                                 const sri_iq8 *samples,
                                 sri_channel_sink sink, void *context);
/* Export conversion is separate from processing: Q15 FIR preserves int32
 * headroom after mixing. Every saturated I/Q component is counted here. */
void sri_channel_iq16(const sri_channel_result *value, int16_t out[2],
                     uint64_t *clipped_components);

/* IDF-specific adapter is supplied separately in sri_dsp_esp.c. The pinned
 * ESP-DSP FFT table is process-global: init/deinit only with DSP tasks stopped. */
#ifdef ESP_PLATFORM
bool sri_fft_esp_init(unsigned maximum_n);
void sri_fft_esp_deinit(void);
bool sri_fft_esp(void *context, float *interleaved, unsigned n);
#endif

#ifdef __cplusplus
}
#endif
#endif
