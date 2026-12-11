#ifndef SRI_GRAPH_H
#define SRI_GRAPH_H
#include "sri_dsp.h"
#include "sri_multistage.h"
#include "sri_measurements.h"
#include "sri_observer.h"
#include "sri_wire.h"
#include "sri_pipeline.h"

#define SRI_GRAPH_CHANNELS 4u
#define SRI_CHANNEL_BATCH 64u
#define SRI_GRAPH_JSON_BYTES 4096u

typedef enum {
    SRI_PROFILE_RAW=0, SRI_PROFILE_SPECTRAL_FAST, SRI_PROFILE_SPECTRAL_HIRES,
    SRI_PROFILE_CHANNEL, SRI_PROFILE_MULTICHANNEL, SRI_PROFILE_EVENT,
    SRI_PROFILE_HYBRID, SRI_PROFILE_DIAGNOSTIC, SRI_PROFILE_COUNT
} sri_profile;

typedef struct {
    sri_profile profile;
    uint32_t sample_rate_hz, config_id, acquisition_config_id;
    unsigned fft_size, hop_size, averages;
    sri_window window;
    sri_power_backend power_backend;
    unsigned channels, decimation, taps, stage_count;
    unsigned stage_factors[SRI_MULTISTAGE_MAX];
    float channel_cutoff; /* normalized to original input rate; 0 selects default */
    float centers_hz[SRI_GRAPH_CHANNELS];
    sri_channel_backend channel_backend;
    bool channel_float_export;
    float band_low_hz, band_high_hz; /* both zero selects the full current sample-rate band */
    float occupied_fraction;
    uint32_t stats_every_samples;
    sri_observer_config observer;
    sri_fft_backend fft_backend;
    void *fft_context;
} sri_graph_config;

typedef bool (*sri_graph_sink)(void *, const sri_record_header *, const void *);
typedef struct sri_graph sri_graph;
typedef struct {
    sri_graph *graph;
    unsigned channel;
    sri_sample_meta origin;
    uint64_t first_index;
    unsigned count;
    bool first_fm_invalid;
    uint64_t fm_valid_mask;
    uint8_t *payload; /* caller hot workspace, sized for selected wire format */
    float last_envelope, last_fm_hz;
    bool last_fm_valid;
} sri_graph_channel_output;

typedef struct {
    uint64_t input_samples, input_blocks, refused_blocks, explicit_gaps;
    uint64_t offered_records[9], accepted_records[9], refused_records[9];
    uint64_t offered_bytes[9], accepted_bytes[9];
    uint64_t raw_refused_samples, channel_refused_samples;
    uint64_t channel_outputs, clipped_components, fully_enqueued_events;
    uint64_t partial_event_retries, spectrum_rows, backend_failures;
    uint64_t spectral_interval_rows_discarded_at_gap;
} sri_graph_stats;

typedef struct {
    uint64_t first_index,end_index,rows;
    uint64_t occupied_bins[SRI_OBSERVER_REGIONS];
    uint16_t maximum_bins[SRI_OBSERVER_REGIONS],maximum_total_bins;
    uint32_t generation,epoch;
    unsigned fft_size;
    bool saturated;
} sri_spectral_interval;

struct sri_graph {
    sri_graph_config config;
    sri_graph_sink sink;
    void *sink_context;
    sri_spectrum spectrum;
    sri_channel *channel;
    sri_multistage *multistage;
    sri_graph_channel_output *output;
    sri_observer observer;
    sri_spectral_features features;
    sri_spectral_interval interval;
    sri_band_measurement band_measurement;
    unsigned band_first_shifted_bin,band_bin_count; /* immutable configuration geometry */
    bool band_measurement_valid;
    sri_graph_stats stats;
    sri_sample_meta identity, current;
    uint64_t next_index, next_stats, exporting_event_id;
    uint32_t exporting_generation, exporting_epoch, exporting_offset;
    bool spectral_enabled, channel_enabled, event_enabled, observer_enabled;
    bool initialized, started, finished, finish_started;
    bool config_enqueued, final_stats_enqueued, faulted;
    uint8_t event_payload[SRI_EVENT_PREFIX_BYTES + SRI_ACQ_MAX_PAIRS * 2u];
    char json[SRI_GRAPH_JSON_BYTES];
};

/* Include the acquisition bound without making graph ownership depend on its
 * queue. Feed callers may partition up to 512 input pairs per call. */
const char *sri_profile_name(sri_profile profile);
bool sri_profile_parse(const char *name, sri_profile *profile);
sri_graph_config sri_graph_defaults(sri_profile profile);
bool sri_graph_config_valid(const sri_graph_config *config);
size_t sri_graph_hot_bytes(const sri_graph_config *config);
size_t sri_graph_cold_bytes(const sri_graph_config *config);
size_t sri_graph_config_json(const sri_graph_config *config, char *out, size_t size);
bool sri_graph_init(sri_graph *graph, const sri_graph_config *config,
    void *hot, size_t hot_bytes, void *cold, size_t cold_bytes,
    sri_graph_sink sink, void *sink_context);
bool sri_graph_feed(sri_graph *graph, const sri_sample_meta *meta, const sri_iq8 *samples);
/* Idempotent and bounded: retry until true or the owner drain deadline. false
 * preserves event capture storage and the exact first unqueued event offset. */
bool sri_graph_finish(sri_graph *graph);
size_t sri_graph_stats_json(const sri_graph *graph, char *out, size_t size);
#endif
