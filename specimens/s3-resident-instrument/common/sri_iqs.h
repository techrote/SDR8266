/* Strict replay of pinned ESP-SDR IQS1 streams; no RF control or allocation. */
#ifndef SRI_IQS_H
#define SRI_IQS_H
#include "sri_types.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#define SRI_IQS_HEADER_BYTES 24u
#define SRI_IQS_MAX_PAIRS 512u
#define SRI_IQS_MAX_FRAME_BYTES (SRI_IQS_HEADER_BYTES+2u*SRI_IQS_MAX_PAIRS+4u)
typedef enum {
    SRI_IQS_OK=0, SRI_IQS_NEED_MORE, SRI_IQS_BACKPRESSURE,
    SRI_IQS_INVALID, SRI_IQS_CRC, SRI_IQS_UNSUPPORTED,
    SRI_IQS_REORDERED, SRI_IQS_CONFIG_CHANGE, SRI_IQS_TRUNCATED,
    SRI_IQS_EPOCH_OVERFLOW
} sri_iqs_status;
typedef struct {
    uint32_t sequence;
    uint64_t first_index;
    uint16_t count, decimation;
    uint8_t bits, flags, gain, shift;
} sri_iqs_frame;
typedef struct {
    uint32_t generation, epoch, config_id, sample_rate_hz;
    /* IQS1 contains no timestamp or absolute calibrated rate. The caller
     * supplies a source-bound nominal rate, never one guessed from decimation.
     * Reprocessing is labelled REPLAY; physical origin belongs in provenance. */
} sri_iqs_config;
typedef bool (*sri_iqs_sink)(void *,const sri_sample_meta *,
                              const sri_iq8 *,const sri_iqs_frame *);
typedef struct {
    uint64_t accepted_frames, accepted_samples, sample_gaps, missing_samples;
    uint64_t sequence_gaps, missing_records, acquisition_gap_flags, raw_drop_flags;
    uint64_t gain_changes, sink_refusals;
} sri_iqs_stats;
typedef struct {
    sri_iqs_config config;
    sri_iqs_stats stats;
    sri_iqs_frame previous;
    uint64_t next_index;
    uint32_t current_epoch; /* accepted contiguous segment; config.epoch is initial */
    uint8_t bytes[SRI_IQS_MAX_FRAME_BYTES];
    sri_iq8 samples[SRI_IQS_MAX_PAIRS];
    size_t fill, wanted;
    sri_iqs_status fault;
    bool started, finished;
} sri_iqs_reader;
bool sri_iqs_init(sri_iqs_reader *,const sri_iqs_config *);
/* Strict single frame: caller may pass a prefix or several concatenated
 * frames. On OK, frame_bytes identifies the first frame only. No resync scan:
 * discarded/reordered records must be reported, never hidden by searching. */
sri_iqs_status sri_iqs_decode_frame(const uint8_t *,size_t,sri_iqs_frame *,
                                   const uint8_t **payload,size_t *frame_bytes);
/* Streaming parser. consumed includes bytes retained by this reader, including
 * a complete frame refused by the sink. Retry with zero bytes to offer it
 * again. Sink false must mean no consumption/side effects. Pointers are borrowed.
 * All original IQ8 values and absolute first indices are preserved. IQS1 has
 * no epoch field: config.epoch names the first replay segment. A later explicit
 * gap advances current_epoch only after sink acceptance; wrap is refused. */
sri_iqs_status sri_iqs_feed(sri_iqs_reader *,const uint8_t *,size_t,size_t *consumed,
                           sri_iqs_sink,void *);
sri_iqs_status sri_iqs_finish(sri_iqs_reader *); /* reject partial final frame */
const char *sri_iqs_status_name(sri_iqs_status);
#endif
