#include "sri_rx_cooperative.h"
#include "esp_cpu.h"
#include "esp_heap_caps.h"
#include <inttypes.h>
#include <stdio.h>

typedef struct {
    sri_cooperative engine;
    uint32_t generation, offer_max_cycles, service_max_cycles;
    uint64_t offer_cycles, service_cycles, capture_us;
    uint32_t capture_status;
    bool finalized;
} sri_rx_state;
/* Only this pointer occupies static DRAM. The allocation remains subject to
 * the predecessor's unchanged internal post-Wi-Fi heap admission checks. */
static sri_rx_state *state;

bool sri_rx_prepare(void) {
    if(!state)state=heap_caps_calloc(1,sizeof(*state),MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT);
    return state!=NULL;
}
bool sri_rx_begin(bool enabled) {
    if(!enabled)return true;
    if(!state||state->generation==UINT32_MAX)return false;
    state->generation++;
    state->offer_max_cycles=state->service_max_cycles=0;
    state->offer_cycles=state->service_cycles=state->capture_us=0;
    state->capture_status=0;state->finalized=false;
    return sri_coop_begin(&state->engine,state->generation);
}
SRI_COOP_HOT void sri_rx_offer(uint64_t first,const int8_t *iq,uint16_t count,uint16_t flags) {
    if(!state||!sri_atomic_load(&state->engine.enabled))return;
    uint32_t t=esp_cpu_get_cycle_count();
    (void)sri_coop_offer(&state->engine,first,iq,count,flags);
    uint32_t dt=esp_cpu_get_cycle_count()-t;
    state->offer_cycles+=dt;
    if(dt>state->offer_max_cycles)state->offer_max_cycles=dt;
}
SRI_COOP_HOT bool sri_rx_pending(void) {
    return state&&sri_atomic_load(&state->engine.enabled)&&sri_coop_pending(&state->engine)!=0;
}
SRI_COOP_HOT uint32_t sri_rx_budget_cycles(void) {
    /* Seed is deliberately an unqualified finite admission estimate, then
     * grow to the measured maximum plus 25%. It is not a WCET guarantee. */
    uint32_t maximum=state?state->service_max_cycles:0;
    if(maximum<8000u)maximum=8000u;
    return maximum+maximum/4u;
}
SRI_COOP_HOT void sri_rx_service(void) {
    if(!state)return;
    uint32_t t=esp_cpu_get_cycle_count();
    (void)sri_coop_service(&state->engine,SRI_COOP_SLICE_PAIRS);
    uint32_t dt=esp_cpu_get_cycle_count()-t;
    state->service_cycles+=dt;
    if(dt>state->service_max_cycles)state->service_max_cycles=dt;
}
void sri_rx_finish(uint32_t status,uint64_t capture_us) {
    if(!state||!sri_atomic_load(&state->engine.enabled))return;
    sri_coop_finish(&state->engine);
    state->capture_status=status;state->capture_us=capture_us;state->finalized=true;
}
size_t sri_rx_result(char *out,size_t cap) {
    if(!out||!cap)return 0;
    if(!state||!state->finalized) {
        int n=snprintf(out,cap,"SRIRESULT {\"state\":\"NOT_RUN\",\"radio_control\":\"none\"}\n");
        return n>0&&(size_t)n<cap?(size_t)n:0;
    }
    const sri_coop_producer *p=&state->engine.producer;
    const sri_coop_consumer *c=&state->engine.consumer;
    int n=snprintf(out,cap,
        "SRIRESULT {\"schema\":\"sri-rx-moments/1\",\"source\":\"physical\","
        "\"processing\":\"cooperative_iq8_moments\",\"raw_export_preserved\":true,"
        "\"generation\":%" PRIu32 ",\"capture_status\":%" PRIu32 ",\"capture_us\":\"%" PRIu64 "\","
        "\"first_index\":\"%" PRIu64 "\",\"end_index\":\"%" PRIu64 "\","
        "\"offered_samples\":\"%" PRIu64 "\",\"processed_samples\":\"%" PRIu64 "\","
        "\"refused_samples\":\"%" PRIu64 "\",\"source_missing_samples\":\"%" PRIu64 "\","
        "\"resident_missing_samples\":\"%" PRIu64 "\",\"raw_drop_flag_frames\":\"%" PRIu64 "\","
        "\"sum_i\":\"%" PRId64 "\",\"sum_q\":\"%" PRId64 "\",\"sum_power_codes\":\"%" PRIu64 "\","
        "\"peak_power_codes\":%" PRIu32 ",\"clipped_components\":\"%" PRIu64 "\","
        "\"queue_high_water\":%" PRIu32 ",\"allocated_internal_bytes\":%u,"
        "\"offer_max_cycles\":%" PRIu32 ",\"service_max_cycles\":%" PRIu32 ","
        "\"offer_cycles\":\"%" PRIu64 "\",\"service_cycles\":\"%" PRIu64 "\","
        "\"accounting_valid\":%s,\"units\":\"uncalibrated_signed_IQ8_codes\"}\n",
        state->generation,state->capture_status,state->capture_us,c->first_index,c->end_index,
        p->offered_samples,c->samples,p->refused_samples,p->source_missing_samples,c->missing_samples,
        p->raw_drop_flags,c->sum_i,c->sum_q,c->sum_power,c->peak_power,c->clipped_components,
        p->high_water_blocks,(unsigned)sizeof(*state),state->offer_max_cycles,state->service_max_cycles,
        state->offer_cycles,state->service_cycles,sri_coop_accounting_valid(&state->engine)?"true":"false");
    return n>0&&(size_t)n<cap?(size_t)n:0;
}
