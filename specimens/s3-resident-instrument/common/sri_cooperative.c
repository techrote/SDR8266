#include "sri_cooperative.h"
#include <string.h>
bool sri_coop_begin(sri_cooperative *s,uint32_t generation) {
    if(!s||!generation)return false;
    memset(s,0,sizeof(*s));s->generation=generation;
    sri_atomic_store(&s->enabled,1);return true;
}
uint32_t sri_coop_pending(const sri_cooperative *s) {
    if(!s)return 0;
    uint32_t tail=sri_atomic_load(&s->tail),head=sri_atomic_load(&s->head);
    return head-tail;
}
bool sri_coop_offer(sri_cooperative *s,uint64_t first,
                                const int8_t *iq,uint16_t count,uint16_t flags) {
    if(!s||!sri_atomic_load(&s->enabled))return false;
    sri_coop_producer *p=&s->producer;
    if(!iq||!count||count>SRI_COOP_MAX_PAIRS||(flags&~3u)||
       first>UINT64_MAX-count||(p->started&&first<p->next_index)) {
        p->invalid_frames++;return false;
    }
    if(p->started&&first>p->next_index) {
        p->source_index_gaps++;p->source_missing_samples+=first-p->next_index;
    }
    p->next_index=first+count;p->started=true;
    p->offered_frames++;p->offered_samples+=count;
    if(flags&1u)p->acquisition_gap_flags++;
    if(flags&2u)p->raw_drop_flags++;
    uint32_t head=sri_atomic_load(&s->head),tail=sri_atomic_load(&s->tail);
    if(head-tail>=SRI_COOP_SLOTS) {
        p->refused_frames++;p->refused_samples+=count;return false;
    }
    sri_coop_slot *slot=&s->slots[head&(SRI_COOP_SLOTS-1u)];
    slot->first_index=first;slot->count=count;slot->original_flags=flags;
    /* Volatile stores deliberately prevent a compiler-generated memcpy call
     * into flash. The bounded core-1 copy is part of the measured admission
     * cost; it cannot execute a scheduler or touch PSRAM. */
    volatile int8_t *dst=(volatile int8_t *)slot->samples;
    for(unsigned i=0;i<(unsigned)count*2u;i++)dst[i]=iq[i];
    uint32_t used=head+1u-sri_atomic_load(&s->tail);
    if(used>p->high_water_blocks)p->high_water_blocks=used;
    p->accepted_frames++;p->accepted_samples+=count;
    sri_atomic_store(&s->head,head+1u);
    return true;
}
unsigned sri_coop_service(sri_cooperative *s,unsigned max_pairs) {
    if(!s||!max_pairs)return 0;
    if(max_pairs>SRI_COOP_SLICE_PAIRS)max_pairs=SRI_COOP_SLICE_PAIRS;
    sri_coop_consumer *c=&s->consumer;
    unsigned done=0;
    while(done<max_pairs) {
        uint32_t tail=sri_atomic_load(&s->tail),head=sri_atomic_load(&s->head);
        if(head==tail)break;
        sri_coop_slot *slot=&s->slots[tail&(SRI_COOP_SLOTS-1u)];
        if(!c->position) {
            if(!c->started){c->first_index=slot->first_index;c->started=true;}
            else if(slot->first_index>c->end_index) {
                c->index_gaps++;c->missing_samples+=slot->first_index-c->end_index;
            }
        }
        unsigned count=slot->count-c->position;
        if(count>max_pairs-done)count=max_pairs-done;
        for(unsigned k=0;k<count;k++) {
            int32_t i=slot->samples[c->position+k].i,q=slot->samples[c->position+k].q;
            uint32_t power=(uint32_t)(i*i+q*q);
            c->sum_i+=i;c->sum_q+=q;c->sum_power+=power;
            if(power>c->peak_power)c->peak_power=power;
            if(i==-128||i==127)c->clipped_components++;
            if(q==-128||q==127)c->clipped_components++;
        }
        c->position=(uint16_t)(c->position+count);c->samples+=count;done+=count;
        c->end_index=slot->first_index+c->position;
        if(c->position==slot->count) {
            c->position=0;c->frames++;sri_atomic_store(&s->tail,tail+1u);
        }
    }
    if(done)c->slices++;
    return done;
}
void sri_coop_finish(sri_cooperative *s) {
    if(!s)return;
    sri_atomic_store(&s->enabled,0);
    /* At most two frames remain; producer must already be quiescent. */
    for(unsigned i=0;i<SRI_COOP_SLOTS*SRI_COOP_MAX_PAIRS/SRI_COOP_SLICE_PAIRS&&sri_coop_pending(s);i++)
        (void)sri_coop_service(s,SRI_COOP_SLICE_PAIRS);
}
bool sri_coop_accounting_valid(const sri_cooperative *s) {
    if(!s||sri_atomic_load(&s->enabled)||sri_coop_pending(s))return false;
    const sri_coop_producer *p=&s->producer;
    return p->offered_frames==p->accepted_frames+p->refused_frames&&
        p->offered_samples==p->accepted_samples+p->refused_samples&&
        p->accepted_frames==s->consumer.frames&&p->accepted_samples==s->consumer.samples;
}
