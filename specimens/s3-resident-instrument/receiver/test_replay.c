/* Runs the actual post-stop adapter against deterministic SDK policy shims.
 * It establishes lifecycle/refusal semantics, not S3 timing or memory peaks. */
#include "sri_rx_replay.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct {void *allocation;size_t bytes;unsigned domain;} allocation_header;
static size_t live[2],total[2]={262144,2097152};
static unsigned allocation_calls,fail_allocation,transport_mode;
static uint64_t clock_us;
static uint8_t output[1024*1024];static size_t output_bytes;
int64_t esp_timer_get_time(void){clock_us+=5;return (int64_t)clock_us;}
void vTaskDelay(unsigned ticks){clock_us+=(uint64_t)ticks*1000;}
bool esp_psram_is_initialized(void){return true;}
size_t esp_psram_get_size(void){return 2097152;}
size_t heap_caps_get_free_size(unsigned caps){unsigned d=(caps&4u)?1u:0u;return total[d]-live[d];}
void *heap_caps_aligned_alloc(size_t alignment,size_t bytes,unsigned caps) {
    allocation_calls++;unsigned d=(caps&4u)?1u:0u;
    if(allocation_calls==fail_allocation||bytes>total[d]-live[d])return NULL;
    if(alignment<16)alignment=16;
    void *raw=malloc(bytes+alignment+sizeof(allocation_header));assert(raw);
    uintptr_t value=((uintptr_t)raw+sizeof(allocation_header)+alignment-1)&~(uintptr_t)(alignment-1);
    allocation_header *h=(allocation_header *)value-1;
    *h=(allocation_header){raw,bytes,d};live[d]+=bytes;return (void *)value;
}
void *heap_caps_calloc(size_t count,size_t bytes,unsigned caps) {
    void *p=heap_caps_aligned_alloc(16,count*bytes,caps);if(p)memset(p,0,count*bytes);return p;
}
void sri_test_free(void *p) {
    if(!p)return;
    allocation_header *h=(allocation_header *)p-1;
    assert(live[h->domain]>=h->bytes);live[h->domain]-=h->bytes;free(h->allocation);
}
static size_t write_bytes(void *unused,const uint8_t *p,size_t n) {
    (void)unused;
    if(transport_mode==1|| (transport_mode==2&&output_bytes>=50))return 0;
    if(transport_mode==3)return n+1;
    if(n>37)n=37;
    if(transport_mode==2&&n>50-output_bytes)n=50-output_bytes;
    assert(output_bytes+n<=sizeof(output));memcpy(output+output_bytes,p,n);output_bytes+=n;return n;
}
static uint32_t fixture_crc(const uint8_t *p,size_t n) {
    uint32_t c=~0u;while(n--){c^=*p++;for(unsigned k=0;k<8;k++)c=(c>>1)^((c&1)?0xedb88320u:0);}
    return ~c;
}
static size_t fixtures(uint8_t *p,unsigned blocks) {
    const size_t n=1052;
    for(unsigned b=0;b<blocks;b++) {
        uint8_t *f=p+b*n;memset(f,0,n);memcpy(f,"IQS1",4);
        sri_put_u32(f+4,b);sri_put_u64(f+8,UINT64_C(1000000000000)+b*512u);
        sri_put_u16(f+16,512);f[18]=8;sri_put_u16(f+20,128);f[22]=7;f[23]=7;
        for(unsigned j=0;j<512;j++) {
            int amplitude=b>=12&&b<18?100:3;
            int i=(j&2)?-amplitude:amplitude,q=(j&1)?-amplitude:amplitude;
            f[24+j*2]=(uint8_t)(int8_t)i;f[25+j*2]=(uint8_t)(int8_t)q;
        }
        sri_put_u32(f+n-4,fixture_crc(f,n-4));
    }
    return n*blocks;
}
static void reset(unsigned failure,unsigned mode) {
    assert(!live[0]&&!live[1]);allocation_calls=0;fail_allocation=failure;
    transport_mode=mode;clock_us=0;output_bytes=0;
}
static unsigned validate_records(void) {
    size_t at=0;unsigned records=0;uint32_t sequence[SRI_LANE_COUNT]={0};
    while(at<output_bytes) {
        sri_record_header h;const uint8_t *payload=NULL;
        assert(sri_wire_header_decode(output+at,output_bytes-at,&h));
        size_t n=SRI_WIRE_HEADER_BYTES+h.payload_bytes;
        assert(n<=output_bytes-at&&sri_wire_decode(output+at,n,&h,&payload));
        assert(h.generation==12&&(h.flags&SRI_SOURCE_FLAGS)==SRI_FLAG_REPLAY);
        assert(h.first_index>=UINT64_C(1000000000000)&&h.timestamp_us==0);
        assert(h.sequence==sequence[sri_record_lane(h.kind)]++);
        at+=n;records++;
    }
    return records;
}
int main(void) {
    uint8_t *input=malloc(1052*40),*saved=malloc(1052*40);assert(input&&saved);
    size_t bytes=fixtures(input,40);memcpy(saved,input,bytes);
    sri_profile profiles[]={SRI_PROFILE_SPECTRAL_FAST,SRI_PROFILE_CHANNEL,SRI_PROFILE_EVENT,SRI_PROFILE_HYBRID};
    for(unsigned p=0;p<4;p++) {
        reset(0,0);sri_rx_replay_report r;
        bool ok=sri_rx_replay_run(input,bytes,profiles[p],12,0x12345678,write_bytes,NULL,&r);
        if(!ok)fprintf(stderr,"profile=%u input=%s processed=%llu frames=%llu alloc=%u transport=%u process=%u deadline=%u hot=%u cold=%u accepted=%llu\n",
            (unsigned)profiles[p],sri_iqs_status_name(r.input_status),(unsigned long long)r.processed_samples,
            (unsigned long long)r.original_iqs_frames,r.allocation_refused,r.transport_incomplete,
            r.process_failed,r.deadline_exceeded,r.hot_bytes,r.cold_bytes,(unsigned long long)r.accepted_records);
        assert(ok);
        assert(r.completed&&r.processed_samples==40*512&&r.original_iqs_frames==40);
        assert(!r.transport_incomplete&&!r.deadline_exceeded&&!r.process_failed);
        assert(r.accepted_bytes==output_bytes&&validate_records()==r.accepted_records);
        assert(r.internal_before==r.internal_after&&r.psram_before==r.psram_after);
        assert(!memcmp(input,saved,bytes));
    }
    for(unsigned f=1;f<=3;f++) {
        reset(f,0);sri_rx_replay_report r;
        assert(!sri_rx_replay_run(input,bytes,SRI_PROFILE_HYBRID,12,7,write_bytes,NULL,&r));
        assert(r.allocation_refused&&!r.completed&&!live[0]&&!live[1]&&!output_bytes);
    }
    for(unsigned mode=1;mode<=3;mode++) {
        reset(0,mode);sri_rx_replay_report r;
        assert(!sri_rx_replay_run(input,bytes,SRI_PROFILE_HYBRID,12,7,write_bytes,NULL,&r));
        assert(!r.completed&&r.transport_incomplete&&!live[0]&&!live[1]);
        if(mode!=3)assert(r.deadline_exceeded&&clock_us<16000000);
        if(mode==2)assert(r.accepted_bytes==50&&output_bytes==50);
        assert(!memcmp(input,saved,bytes));
    }
    reset(0,0);sri_rx_replay_report r;input[24]^=1;
    assert(!sri_rx_replay_run(input,bytes,SRI_PROFILE_HYBRID,12,7,write_bytes,NULL,&r));
    assert(r.input_status==SRI_IQS_CRC&&!r.processed_samples&&!live[0]&&!live[1]);
    free(saved);free(input);
    puts("Post-stop graph PASS: 4 real profiles, original IQS identity, source CRC, domain cleanup, allocation refusal, stalled/partial/invalid transport; timing=HOST_SHIM_ONLY");
    return 0;
}
