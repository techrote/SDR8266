#ifndef SRI_MULTISTAGE_H
#define SRI_MULTISTAGE_H
#include "sri_dsp.h"
#ifdef __cplusplus
extern "C" {
#endif
#define SRI_MULTISTAGE_MAX 3u
typedef struct {
    uint32_t sample_rate_hz;
    float center_hz;
    unsigned stages;
    unsigned decimation[SRI_MULTISTAGE_MAX], taps[SRI_MULTISTAGE_MAX];
    float cutoff[SRI_MULTISTAGE_MAX]; /* cycles per stage-input sample; 0 = .4/D */
    sri_channel_backend backend;
    bool demodulate;
} sri_multistage_config;
typedef struct {
    unsigned factor, taps, position, filled, decimation_phase;
    uint64_t seen;
    float *coefficients, *history;
    int32_t *q_coefficients, *q_history;
} sri_fir_stage;
typedef struct {
    sri_multistage_config config;
    sri_channel first;
    sri_fir_stage later[SRI_MULTISTAGE_MAX - 1u];
    uint32_t total_decimation, group_delay;
    uint64_t outputs, accepted, rejected;
    float previous_i, previous_q, fm_scale;
    bool previous_valid;
    sri_channel_sink sink;
    void *sink_context;
} sri_multistage;
/* One NCO at original rate, followed by 1..3 FIR/decimation stages.
 * All stages retain complex headroom; no intermediate IQ8 requantization.
 * Group delay is expressed in original input samples. Workspace is aligned
 * to SRI_DSP_ALIGNMENT and caller-owned. One task owns one state instance. */
size_t sri_multistage_workspace_size(const sri_multistage_config *config);
bool sri_multistage_init(sri_multistage *state, const sri_multistage_config *config,
                         void *workspace, size_t bytes);
void sri_multistage_reset(sri_multistage *state);
sri_dsp_status sri_multistage_feed(sri_multistage *state,
                                    const sri_sample_meta *meta,
                                    const sri_iq8 *samples,
                                    sri_channel_sink sink, void *context);
#ifdef __cplusplus
}
#endif
#endif
