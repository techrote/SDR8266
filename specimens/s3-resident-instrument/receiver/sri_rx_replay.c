#include "sri_rx_replay.h"
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "esp_psram.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <stdlib.h>
#include <string.h>

#define HOT_CAPS (MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)
#define COLD_CAPS (MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)
#define REPLAY_DEADLINE_US UINT64_C(15000000)
typedef struct {
    sri_graph graph;
    sri_iqs_reader reader;
    sri_transport_write write;
    void *transport_context;
    sri_rx_replay_report *report;
    uint64_t deadline;
    uint32_t next_sequence[SRI_LANE_COUNT];
    uint8_t frame[SRI_WIRE_HEADER_BYTES+SRI_WIRE_MAX_PAYLOAD];
    bool stopped;
} replay_state;
static uint64_t now_us(void) {return (uint64_t)esp_timer_get_time();}
static bool sink(void *context,const sri_record_header *h,const void *payload) {
    replay_state *s=context;
    sri_record_header assigned=*h;
    assigned.sequence=s->next_sequence[sri_record_lane(h->kind)]++;
    if(s->stopped) {s->report->refused_records++;return false;}
    size_t count=sri_wire_encode(s->frame,sizeof(s->frame),&assigned,payload);
    if(!count) {s->stopped=true;s->report->refused_records++;return false;}
    size_t sent=0;
    while(sent<count&&now_us()<s->deadline) {
        size_t n=s->write(s->transport_context,s->frame+sent,count-sent);
        if(n>count-sent) {s->stopped=true;break;}
        sent+=n;s->report->accepted_bytes+=n;
        if(!n)vTaskDelay(1);
    }
    if(sent!=count) {
        s->report->transport_incomplete=true;s->stopped=true;
        s->report->refused_records++;return false;
    }
    s->report->accepted_records++;return true;
}
static bool input(void *context,const sri_sample_meta *m,const sri_iq8 *x,const sri_iqs_frame *f) {
    replay_state *s=context;(void)f;
    if(s->stopped||now_us()>=s->deadline) {s->stopped=true;return false;}
    /* Wire records identify the selected processing configuration. The
     * original acquisition configuration remains separately bound in the
     * graph CONFIG record; indices/epoch/source flags are unchanged. */
    sri_sample_meta processing=*m;processing.config_id=s->graph.config.config_id;
    bool ok=sri_graph_feed(&s->graph,&processing,x);
    /* A source callback must not return refusal after consuming a block. The
     * graph records export refusal itself; terminate before the next block. */
    if(!ok) {s->stopped=true;s->report->process_failed=true;}
    else s->report->processed_samples+=m->count;
    if((s->graph.stats.input_blocks&15u)==0)vTaskDelay(1);
    return true; /* attempted processing must never be retried as unconsumed */
}
bool sri_rx_replay_run(const uint8_t *iqs,size_t bytes,sri_profile profile,
    uint32_t generation,uint32_t source_config_id,sri_transport_write write,
    void *transport_context,sri_rx_replay_report *r) {
    if(!r)return false;
    memset(r,0,sizeof(*r));r->input_status=SRI_IQS_INVALID;
    r->source_config_id=source_config_id;r->generation=generation;
    if(!iqs||!bytes||bytes>1262400u||!generation||!write||
       (profile!=SRI_PROFILE_SPECTRAL_FAST&&profile!=SRI_PROFILE_CHANNEL&&
        profile!=SRI_PROFILE_EVENT&&profile!=SRI_PROFILE_HYBRID))return false;
    uint64_t start=now_us();
    r->internal_before=heap_caps_get_free_size(HOT_CAPS);
    r->psram_before=heap_caps_get_free_size(COLD_CAPS);
    if(!esp_psram_is_initialized()||esp_psram_get_size()!=2u*1024u*1024u) {
        r->allocation_refused=true;return false;
    }
    sri_graph_config config=sri_graph_defaults(profile);
    config.sample_rate_hz=125000;config.acquisition_config_id=source_config_id;
    config.config_id=0;
    size_t hot_bytes=sri_graph_hot_bytes(&config),cold_bytes=sri_graph_cold_bytes(&config);
    r->hot_bytes=(uint32_t)hot_bytes;r->cold_bytes=(uint32_t)cold_bytes;r->state_bytes=(uint32_t)sizeof(replay_state);
    replay_state *s=heap_caps_calloc(1,sizeof(*s),HOT_CAPS);
    void *hot=heap_caps_aligned_alloc(16,hot_bytes?hot_bytes:16,HOT_CAPS);
    void *cold=heap_caps_aligned_alloc(16,cold_bytes?cold_bytes:16,COLD_CAPS);
    bool result=false;
    if(!s||!hot||!cold||heap_caps_get_free_size(HOT_CAPS)<8192u) {
        r->allocation_refused=true;goto cleanup;
    }
    s->write=write;s->transport_context=transport_context;s->report=r;
    s->deadline=start+REPLAY_DEADLINE_US;
    sri_iqs_config input_config={.generation=generation,.epoch=1,
        .config_id=source_config_id,.sample_rate_hz=125000};
    if(!sri_iqs_init(&s->reader,&input_config)||
       !sri_graph_init(&s->graph,&config,hot,hot_bytes,cold,cold_bytes,sink,s))goto cleanup;
    size_t used=0;
    r->input_status=sri_iqs_feed(&s->reader,iqs,bytes,&used,input,s);
    r->original_iqs_frames=s->reader.stats.accepted_frames;
    r->missing_samples=s->reader.stats.missing_samples;
    if(r->input_status==SRI_IQS_OK&&used==bytes)r->input_status=sri_iqs_finish(&s->reader);
    if(r->input_status==SRI_IQS_OK&&!s->stopped&&now_us()<s->deadline)
        result=sri_graph_finish(&s->graph);
    r->completed=result&&!s->stopped&&r->input_status==SRI_IQS_OK;
cleanup:
    r->deadline_exceeded=now_us()>=start+REPLAY_DEADLINE_US;
    free(cold);free(hot);free(s);
    r->elapsed_us=now_us()-start;
    r->internal_after=heap_caps_get_free_size(HOT_CAPS);
    r->psram_after=heap_caps_get_free_size(COLD_CAPS);
    return r->completed;
}
