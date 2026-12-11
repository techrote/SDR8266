#ifndef SRI_OBSERVER_H
#define SRI_OBSERVER_H
/* Allocation-free resident observations and event retention.
 * Caller-owned storage may be separately admitted to SRAM or PSRAM.
 * Callbacks borrow storage synchronously. Power is uncalibrated code squared. */
#include "sri_types.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
#define SRI_OBSERVER_MAX_SLOTS 4u
#define SRI_OBSERVER_REGIONS 16u
#define SRI_OBSERVER_TRACKS 8u
typedef enum { SRI_RETRIGGER_IGNORE=0, SRI_RETRIGGER_EXTEND=1 } sri_retrigger_policy;
enum {
 SRI_EVENT_ENERGY=1u, SRI_EVENT_MANUAL=2u,
 SRI_EVENT_GAP_TRUNCATED=1u<<8, SRI_EVENT_END_TRUNCATED=1u<<9,
 SRI_EVENT_CAPACITY_LIMIT=1u<<10, SRI_EVENT_SHORT_PREHISTORY=1u<<11
};
typedef struct {
 uint32_t window_samples, warmup_windows, attack_windows, release_windows;
 float threshold_ratio, release_ratio, minimum_power, noise_alpha;
 uint32_t pre_samples, post_samples, capture_capacity, holdoff_samples;
 uint8_t capture_slots;
 sri_retrigger_policy retrigger;
 float spectral_ratio;
 uint32_t peak_persistence;
} sri_observer_config;
typedef struct {
 uint64_t event_id, first_index, trigger_index, last_trigger_index;
 uint64_t detection_window_first;
 uint64_t timestamp_us; /* timestamp of input block containing trigger */
 uint32_t generation, epoch, config_id, sample_rate_hz;
 uint32_t count, pre_count, retriggers, flags;
 uint16_t source_flags;
 float trigger_power, noise_power, threshold_power;
 const sri_iq8 *samples;
} sri_event;
/* true accepts whole event; false retains unchanged for later retry.
 * A partial exporter must remember its own event/chunk cursor. */
typedef bool (*sri_event_sink)(void *context,const sri_event *event);
typedef struct {
 uint64_t input_samples, accepted_feeds, refused_feeds;
 uint64_t discontinuities, missing_samples, energy_windows;
 uint64_t detected_edges, started_events, completed_events;
 uint64_t accepted_events, accepted_event_samples, sink_refusals;
 uint64_t missed_no_slot, suppressed_holdoff, ignored_retriggers;
 uint64_t extended_retriggers, truncated_events, id_exhaustion;
 uint64_t spectral_rows;
 uint32_t ready_high_water, active_high_water;
} sri_observer_stats;
typedef struct {
 unsigned bin, consecutive, age;
 bool active;
 float power;
 uint64_t first_index,last_index;
} sri_peak_track;
typedef struct {
 uint64_t first_index,end_index,row; /* end is exclusive */
 uint32_t generation,epoch;
 unsigned fft_size;
 float noise_power,threshold_power,occupied_fraction;
 float region_occupancy[SRI_OBSERVER_REGIONS];
 unsigned peak_bin,persistent_peaks;
 float peak_power;
 sri_peak_track tracks[SRI_OBSERVER_TRACKS];
} sri_spectral_features;
typedef struct {
 sri_event event;
 uint64_t end_index; /* inclusive capture target */
 uint8_t status; /* 0 free, 1 active, 2 ready */
} sri_capture_slot;
typedef struct {
 sri_observer_config config;
 sri_observer_stats stats;
 sri_iq8 *history,*capture_storage;
 size_t history_capacity,capture_storage_pairs,history_head,history_count;
 sri_capture_slot slots[SRI_OBSERVER_MAX_SLOTS];
 int active_slot;
 uint64_t next_index,next_event_id,holdoff_until,window_first,window_energy;
 uint32_t window_count,warmed_windows,above_windows,below_windows;
 uint32_t generation,epoch,config_id,sample_rate_hz,pending_cause;
 uint16_t source_flags;
 float noise_power,last_power,last_threshold;
 bool initialized,started,high,holdoff_valid,segment_ended;
 unsigned spectral_n;
 uint32_t spectral_generation,spectral_epoch;
 uint64_t spectral_last_end,spectral_row;
 float spectral_noise;
 sri_peak_track tracks[SRI_OBSERVER_TRACKS];
} sri_observer;
sri_observer_config sri_observer_defaults(void);
bool sri_observer_config_valid(const sri_observer_config *config);
/* history_pairs >= pre_samples; capture_pairs >= slots*capture_capacity.
 * Buffers must be distinct and live through observer lifetime. */
bool sri_observer_init(sri_observer *observer,const sri_observer_config *config,
 sri_iq8 *history,size_t history_pairs,sri_iq8 *capture,size_t capture_pairs);
/* Partition invariant contiguous feeds. Explicit GAP_BEFORE truncates active
 * capture and begins a segment. Implicit gap/identity changes or index overflow
 * refuse the whole feed. END_EPOCH completes a short active capture. */
bool sri_observer_feed(sri_observer *observer,const sri_sample_meta *meta,
 const sri_iq8 *samples,sri_event_sink sink,void *context);
unsigned sri_observer_drain(sri_observer *observer,sri_event_sink sink,void *context);
void sri_observer_finish(sri_observer *observer,sri_event_sink sink,void *context);
/* Queue MANUAL cause for next sample. Success means queued, not captured. */
bool sri_observer_request(sri_observer *observer,uint32_t cause);
unsigned sri_observer_ready(const sri_observer *observer);
/* Nonnegative coherent power in unshifted FFT bins, end_index exclusive.
 * Features do not inject delayed spectral triggers into old raw samples. */
bool sri_observer_spectrum(sri_observer *observer,const float *power,unsigned n,
 uint64_t first_index,uint64_t end_index,uint32_t generation,uint32_t epoch,
 sri_spectral_features *features);
#ifdef __cplusplus
}
#endif
#endif
