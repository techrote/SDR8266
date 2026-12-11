#ifndef SRI_RX_REPLAY_H
#define SRI_RX_REPLAY_H
#include "sri_graph.h"
#include "sri_iqs.h"
#include "sri_wire.h"
typedef struct {
    bool completed, transport_incomplete, allocation_refused, deadline_exceeded, process_failed;
    sri_iqs_status input_status;
    uint64_t processed_samples, accepted_records, accepted_bytes, refused_records, elapsed_us;
    uint32_t hot_bytes, cold_bytes, state_bytes;
    size_t internal_before, internal_after, psram_before, psram_after;
    uint32_t source_config_id, generation;
    uint64_t original_iqs_frames, missing_samples;
} sri_rx_replay_report;
/* Called only after existing spool finalization proves radio teardown and all
 * original guards. The borrowed spool remains immutable and READY for later
 * export. This operation starts no receiver, FreeRTOS task, or acquisition. */
bool sri_rx_replay_run(const uint8_t *iqs,size_t bytes,sri_profile profile,
    uint32_t generation,uint32_t source_config_id,sri_transport_write write,
    void *transport_context,sri_rx_replay_report *report);
#endif
