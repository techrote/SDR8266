#ifndef SRI_WIRE_H
#define SRI_WIRE_H
#include "sri_types.h"
#include "sri_atomic.h"

#define SRI_WIRE_HEADER_BYTES 64u
#define SRI_WIRE_MAX_PAYLOAD 4096u
#define SRI_WIRE_VERSION 1u
#define SRI_EVENT_PREFIX_BYTES 28u
#define SRI_CHANNEL_PREFIX_BYTES 20u
#define SRI_CHANNEL_VALID_PREFIX_BYTES 28u
#define SRI_LANE_COUNT 3u

typedef enum { SRI_RECORD_RAW=1, SRI_RECORD_SPECTRUM=2, SRI_RECORD_CHANNEL=3,
    SRI_RECORD_EVENT=4, SRI_RECORD_STATS=5, SRI_RECORD_EVENT_META=6,
    SRI_RECORD_CONFIG=7, SRI_RECORD_GAP=8 } sri_record_kind;
typedef enum { SRI_ENCODING_IQ8=1, SRI_ENCODING_DB_U8=2, SRI_ENCODING_CF32_LE=3,
    SRI_ENCODING_JSON_UTF8=4, SRI_ENCODING_EVENT_IQ8=5,
    SRI_ENCODING_CHANNEL_F32=6, SRI_ENCODING_CHANNEL_IQ16=7,
    SRI_ENCODING_CHANNEL_F32_VALID=8 } sri_encoding;
typedef enum { SRI_LANE_EVENT=0, SRI_LANE_SUMMARY=1, SRI_LANE_RAW=2 } sri_lane;
typedef struct {
    uint8_t kind;
    uint16_t flags, encoding;
    uint32_t payload_bytes, sequence, generation, epoch, config_id;
    uint64_t first_index, timestamp_us;
    uint32_t sample_rate_hz, stride, sample_count;
} sri_record_header;

void sri_put_u16(uint8_t *p, uint16_t x);
void sri_put_u32(uint8_t *p, uint32_t x);
void sri_put_u64(uint8_t *p, uint64_t x);
uint16_t sri_get_u16(const uint8_t *p);
uint32_t sri_get_u32(const uint8_t *p);
uint64_t sri_get_u64(const uint8_t *p);
uint32_t sri_crc32(uint32_t previous, const void *bytes, size_t count);
uint32_t sri_crc32_reference(uint32_t previous, const void *bytes, size_t count);
bool sri_record_header_valid(const sri_record_header *h);
bool sri_record_payload_valid(const sri_record_header *h, const uint8_t *payload);
bool sri_wire_header_encode(uint8_t out[SRI_WIRE_HEADER_BYTES], const sri_record_header *h,
                            const uint8_t *payload);
bool sri_wire_header_decode(const uint8_t *bytes, size_t count, sri_record_header *h);
bool sri_wire_decode(const uint8_t *bytes, size_t count, sri_record_header *h,
                     const uint8_t **payload);
size_t sri_wire_encode(uint8_t *out, size_t capacity, const sri_record_header *h,
                       const void *payload);
sri_lane sri_record_lane(uint8_t kind);

typedef struct {
    uint64_t offered_records, enqueued_records, refused_records, refused_bytes;
    uint64_t offered_bytes, enqueued_bytes;
    uint32_t high_water_bytes, next_sequence;
    uint64_t occupancy_histogram[32]; /* 0,1,2,3..4,...2^30 bytes */
} sri_export_producer_stats;
typedef struct {
    uint64_t accepted_records, accepted_bytes, zero_writes, invalid_writes;
} sri_export_consumer_stats;
typedef struct {
    uint8_t *bytes;
    uint32_t capacity;
    sri_atomic_u32 head, tail;
    sri_export_producer_stats producer;
    sri_export_consumer_stats consumer;
} sri_export_ring;
typedef struct {
    sri_export_ring lanes[SRI_LANE_COUNT];
    uint32_t generation;
    int active_lane;
    uint32_t active_remaining;
    bool faulted;
    uint64_t invalid_records;
} sri_export;
typedef size_t (*sri_transport_write)(void *context, const uint8_t *bytes, size_t count);
typedef enum { SRI_EXPORT_OK=0, SRI_EXPORT_FULL=1, SRI_EXPORT_INVALID=2,
               SRI_EXPORT_STALE=3 } sri_export_result;

/* One producer and one consumer. Separate rings reserve capacity. */
bool sri_export_init(sri_export *e, uint32_t generation,
    uint8_t *event_bytes, uint32_t event_capacity,
    uint8_t *summary_bytes, uint32_t summary_capacity,
    uint8_t *raw_bytes, uint32_t raw_capacity);
/* Sequence is per lane and increments even on capacity refusal. */
sri_export_result sri_export_emit(sri_export *e, const sri_record_header *h, const void *payload);
/* Bounded service; zero/prefix writes allowed; frames never interleave.
 * Complete-frame priority EVENT > SUMMARY > RAW. */
size_t sri_export_pump(sri_export *e, size_t budget_bytes, sri_transport_write write, void *context);
uint32_t sri_export_occupancy(const sri_export *e, sri_lane lane);
bool sri_export_empty(const sri_export *e);
/* Statistics and this invariant require producer/consumer quiescence. */
bool sri_export_accounting_valid(const sri_export *e);
#endif
