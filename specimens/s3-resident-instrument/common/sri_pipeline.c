#include "sri_pipeline.h"
#include <string.h>

static bool power_two(uint32_t n) { return n && !(n & (n - 1u)); }
static void occupancy_record(sri_acq_queue *q,uint32_t used) {
    unsigned bin=0;
    if(used) {bin=1;while(bin<9&&used>(1u<<(bin-1u)))++bin;}
    q->producer.occupancy_histogram[bin]++;
}
static bool metadata_valid(const sri_acq_queue *q, const sri_sample_meta *m) {
    if (!m || !m->count || m->count > q->block_pairs || m->generation != q->generation ||
        !m->sample_rate_hz || !sri_source_flag_valid(m->flags) ||
        m->first_index > UINT64_MAX - m->count) return false;
    if (!q->have_identity) return true;
    if (m->flags & SRI_FLAG_GAP_BEFORE) {
        if (m->epoch != q->epoch) return true;
        return !q->ended && m->first_index >= q->next_index &&
               m->config_id == q->config_id && m->sample_rate_hz == q->sample_rate_hz &&
               (m->flags & SRI_SOURCE_FLAGS) == q->source_flags;
    }
    return !q->ended && m->epoch == q->epoch && m->first_index == q->next_index &&
           m->config_id == q->config_id && m->sample_rate_hz == q->sample_rate_hz &&
           (m->flags & SRI_SOURCE_FLAGS) == q->source_flags;
}
static void source_advance(sri_acq_queue *q, const sri_sample_meta *m) {
    if (m->flags & SRI_FLAG_GAP_BEFORE) q->producer.explicit_discontinuities++;
    q->have_identity = true;
    q->next_index = m->first_index + m->count;
    q->epoch = m->epoch; q->config_id = m->config_id;
    q->sample_rate_hz = m->sample_rate_hz;
    q->source_flags = (uint16_t)(m->flags & SRI_SOURCE_FLAGS);
    q->ended = (m->flags & SRI_FLAG_END_EPOCH) != 0;
}
bool sri_acq_init(sri_acq_queue *q, sri_sample_slot *slots, uint32_t capacity,
                  uint32_t block_pairs, uint32_t generation) {
    if (!q || !slots || !power_two(capacity) || capacity > SRI_ACQ_MAX_SLOTS ||
        !block_pairs || block_pairs > SRI_ACQ_MAX_PAIRS || !generation) return false;
    for (uint32_t i=0; i<capacity; ++i) {
        if (!slots[i].samples) return false;
        for (uint32_t j=0; j<i; ++j) if (slots[i].samples == slots[j].samples) return false;
    }
    memset(q, 0, sizeof(*q));
    q->slots=slots; q->capacity=capacity; q->block_pairs=block_pairs; q->generation=generation;
    sri_atomic_store(&q->head, 0); sri_atomic_store(&q->tail, 0);
    return true;
}
uint32_t sri_acq_occupancy(const sri_acq_queue *q) {
    if (!q || !q->capacity) return 0;
    uint32_t tail=sri_atomic_load(&q->tail), head=sri_atomic_load(&q->head);
    uint32_t used=head-tail;
    return used <= q->capacity ? used : q->capacity;
}
sri_iq8 *sri_acq_borrow(sri_acq_queue *q, uint32_t generation, sri_lease *lease) {
    if (!q || !lease || generation != q->generation || q->producer_borrowed || !q->capacity) return NULL;
    uint32_t head=sri_atomic_load(&q->head), tail=sri_atomic_load(&q->tail);
    if (head-tail >= q->capacity) return NULL;
    q->producer_borrowed=true;
    *lease=(sri_lease){generation,head};
    return q->slots[head & (q->capacity-1u)].samples;
}
bool sri_acq_commit(sri_acq_queue *q, sri_lease lease, const sri_sample_meta *meta) {
    if (!q || !q->producer_borrowed || lease.generation != q->generation ||
        lease.cursor != sri_atomic_load(&q->head)) return false;
    if (!metadata_valid(q,meta)) {
        q->producer.refused_metadata++;
        return false;
    }
    q->producer.offered_blocks++; q->producer.offered_samples+=meta->count;
    sri_sample_slot *slot=&q->slots[lease.cursor & (q->capacity-1u)];
    slot->meta=*meta;
    if (q->gap_pending) slot->meta.flags|=SRI_FLAG_GAP_BEFORE;
    q->gap_pending=false;
    source_advance(q,meta);
    q->producer.published_blocks++; q->producer.published_samples+=meta->count;
    uint32_t used=(lease.cursor+1u)-sri_atomic_load(&q->tail);
    if (used>q->producer.high_water_blocks) q->producer.high_water_blocks=used;
    occupancy_record(q,used);
    q->producer_borrowed=false;
    sri_atomic_store(&q->head,lease.cursor+1u);
    return true;
}
bool sri_acq_cancel(sri_acq_queue *q, sri_lease lease) {
    if (!q || !q->producer_borrowed || lease.generation != q->generation ||
        lease.cursor != sri_atomic_load(&q->head)) return false;
    q->producer_borrowed=false; q->producer.producer_cancels++; return true;
}
bool sri_acq_note_drop(sri_acq_queue *q, const sri_sample_meta *meta) {
    if (!q || q->producer_borrowed || !metadata_valid(q,meta)) {
        if(q) q->producer.refused_metadata++;
        return false;
    }
    q->producer.offered_blocks++; q->producer.offered_samples+=meta->count;
    q->producer.refused_full++; q->producer.dropped_samples+=meta->count;
    occupancy_record(q,sri_acq_occupancy(q));
    source_advance(q,meta); q->gap_pending=true; return true;
}
bool sri_acq_offer(sri_acq_queue *q, const sri_sample_meta *meta, const sri_iq8 *x) {
    if (!q || !x || q->producer_borrowed || !metadata_valid(q,meta)) {
        if(q) q->producer.refused_metadata++;
        return false;
    }
    sri_lease lease;
    sri_iq8 *dst=sri_acq_borrow(q,meta->generation,&lease);
    if (!dst) { (void)sri_acq_note_drop(q,meta); return false; }
    memcpy(dst,x,(size_t)meta->count*sizeof(*dst));
    q->producer.copied_bytes+=(uint64_t)meta->count*sizeof(*dst);
    return sri_acq_commit(q,lease,meta);
}
const sri_sample_slot *sri_acq_peek(sri_acq_queue *q, uint32_t generation, sri_lease *lease) {
    if (!q || !lease || !q->capacity || generation != q->generation || q->consumer_borrowed) return NULL;
    uint32_t tail=sri_atomic_load(&q->tail), head=sri_atomic_load(&q->head);
    if (head == tail) return NULL;
    q->consumer_borrowed=true;
    *lease=(sri_lease){generation,tail};
    return &q->slots[tail & (q->capacity-1u)];
}
bool sri_acq_release(sri_acq_queue *q, sri_lease lease) {
    if (!q || !q->consumer_borrowed || lease.generation != q->generation ||
        lease.cursor != sri_atomic_load(&q->tail)) {
        if(q) q->consumer.stale_releases++;
        return false;
    }
    q->consumer.consumed_samples+=q->slots[lease.cursor & (q->capacity-1u)].meta.count;
    q->consumer.consumed_blocks++; q->consumer_borrowed=false;
    sri_atomic_store(&q->tail,lease.cursor+1u); return true;
}
bool sri_acq_accounting_valid(const sri_acq_queue *q) {
    if (!q || !q->capacity) return false;
    uint32_t used=sri_atomic_load(&q->head)-sri_atomic_load(&q->tail);
    uint64_t pending_samples=0,occupancy_count=0;
    for(unsigned i=0;i<10;++i) occupancy_count+=q->producer.occupancy_histogram[i];
    if (used>q->capacity) return false;
    uint32_t tail=sri_atomic_load(&q->tail);
    for(uint32_t i=0;i<used;++i) pending_samples+=q->slots[(tail+i)&(q->capacity-1u)].meta.count;
    return occupancy_count==q->producer.offered_blocks &&
           q->producer.offered_blocks==q->producer.published_blocks+q->producer.refused_full &&
           q->producer.published_blocks==q->consumer.consumed_blocks+used &&
           q->producer.offered_samples==q->producer.published_samples+q->producer.dropped_samples &&
           q->producer.published_samples==q->consumer.consumed_samples+pending_samples;
}
