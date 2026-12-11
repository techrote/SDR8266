#include "../common/sri_iqs.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
/* Independent fixture encoder; deliberately not the production wire helpers. */
static void put(uint8_t *p,uint64_t x,unsigned n) {
    for(unsigned i=0;i<n;i++) {p[i]=(uint8_t)x;x>>=8;}
}
static uint32_t crc(const uint8_t *p,size_t n) {
    uint32_t c=0xffffffffu;
    while(n--) {c^=*p++;for(unsigned j=0;j<8;j++) c=(c>>1)^((c&1)?0xedb88320u:0);}
    return ~c;
}
static size_t frame(uint8_t *p,uint32_t seq,uint64_t first,unsigned count,unsigned flags) {
    memset(p,0,28+2*count);memcpy(p,"IQS1",4);put(p+4,seq,4);put(p+8,first,8);
    put(p+16,count,2);p[18]=8;p[19]=(uint8_t)flags;put(p+20,128,2);p[22]=7;p[23]=7;
    for(unsigned i=0;i<count;i++) {p[24+2*i]=(uint8_t)(first+i);p[25+2*i]=(uint8_t)(255-(first+i));}
    put(p+24+2*count,crc(p,24+2*count),4);return 28+2*count;
}
typedef struct {unsigned refused,calls;uint64_t samples,first,last;uint32_t gaps,last_epoch;} observer;
static bool accept(void *ctx,const sri_sample_meta *m,const sri_iq8 *x,const sri_iqs_frame *f) {
    observer *o=ctx;o->calls++;
    if(o->refused) {o->refused--;return false;}
    assert(m->generation==42&&m->config_id==99&&m->sample_rate_hz==125000);
    assert(m->epoch==(o->samples?o->last_epoch+((m->flags&SRI_FLAG_GAP_BEFORE)?1u:0u):7u));
    assert(m->timestamp_us==0&&(m->flags&SRI_SOURCE_FLAGS)==SRI_FLAG_REPLAY);
    assert(f->first_index==m->first_index&&f->count==m->count&&f->bits==8);
    if(!o->samples)o->first=m->first_index;
    for(unsigned i=0;i<m->count;i++) {
        uint8_t a,b;memcpy(&a,&x[i].i,1);memcpy(&b,&x[i].q,1);
        assert(a==(uint8_t)(m->first_index+i)&&b==(uint8_t)(255-(m->first_index+i)));
    }
    if(m->flags&SRI_FLAG_GAP_BEFORE)o->gaps++;
    o->samples+=m->count;o->last=m->first_index+m->count;o->last_epoch=m->epoch;return true;
}
static sri_iqs_config cfg(void) {return (sri_iqs_config){42,7,99,125000};}
static void partitions(void) {
    uint8_t bytes[4096];size_t n=0;
    n+=frame(bytes+n,UINT32_MAX-1,1000000000000ull,512,0);
    n+=frame(bytes+n,UINT32_MAX,1000000000512ull,256,2);
    n+=frame(bytes+n,0,1000000000768ull,17,0);
    for(unsigned split=1;split<1100;split+=13) {
        sri_iqs_reader r;sri_iqs_config c=cfg();assert(sri_iqs_init(&r,&c));
        observer o={0};size_t at=0;
        while(at<n) {
            size_t k=n-at;if(k>split)k=split;size_t used=0;
            sri_iqs_status s=sri_iqs_feed(&r,bytes+at,k,&used,accept,&o);
            assert(s==SRI_IQS_OK||s==SRI_IQS_NEED_MORE);assert(used==k);at+=used;
        }
        assert(sri_iqs_finish(&r)==SRI_IQS_OK&&o.samples==785&&o.gaps==0);
        assert(r.stats.raw_drop_flags==1&&r.stats.acquisition_gap_flags==0);
        assert(r.stats.missing_samples==0&&r.stats.missing_records==0);
        assert(sri_iqs_feed(&r,NULL,0,&at,accept,&o)==SRI_IQS_INVALID);
        assert(sri_iqs_init(&r,&r.config)&&r.config.generation==42);
    }
}
static void refusal_and_gaps(void) {
    uint8_t bytes[4096];size_t n=frame(bytes,10,55,4,0);
    n+=frame(bytes+n,13,70,3,3);
    sri_iqs_reader r;sri_iqs_config c=cfg();assert(sri_iqs_init(&r,&c));
    observer o={.refused=2};size_t used=0;
    assert(sri_iqs_feed(&r,bytes,n,&used,accept,&o)==SRI_IQS_BACKPRESSURE&&used==36);
    assert(sri_iqs_finish(&r)==SRI_IQS_BACKPRESSURE&&r.stats.accepted_samples==0);
    size_t zero=123;assert(sri_iqs_feed(&r,NULL,0,&zero,accept,&o)==SRI_IQS_BACKPRESSURE&&zero==0);
    assert(sri_iqs_feed(&r,bytes+used,n-used,&zero,accept,&o)==SRI_IQS_OK);
    assert(zero==n-used&&o.samples==7&&o.gaps==1&&o.first==55&&o.last==73&&o.last_epoch==8);
    assert(r.stats.missing_samples==11&&r.stats.missing_records==2);
    assert(r.stats.acquisition_gap_flags==1&&r.stats.raw_drop_flags==1&&r.stats.sink_refusals==2);
    assert(sri_iqs_finish(&r)==SRI_IQS_OK);
}
static void rejected(void) {
    uint8_t b[2048];sri_iqs_config c=cfg();
    for(unsigned which=0;which<9;which++) {
        sri_iqs_reader r;observer o={0};assert(sri_iqs_init(&r,&c));size_t n=frame(b,1,100,8,0),used;
        sri_iqs_status expected=SRI_IQS_INVALID;
        if(which==0)b[0]='X';
        if(which==1){b[24]^=1;expected=SRI_IQS_CRC;}
        if(which==2){b[18]=16;expected=SRI_IQS_UNSUPPORTED;}
        if(which==3){put(b+8,UINT64_MAX-3,8);}
        if(which==4)b[19]=4;
        if(which==5){put(b+16,513,2);}
        if(which==6){put(b+20,127,2);}
        if(which==7)b[23]=25;
        if(which==8){put(b+16,0,2);}
        assert(sri_iqs_feed(&r,b,n,&used,accept,&o)==expected&&o.samples==0);
        assert(sri_iqs_feed(&r,NULL,0,&used,accept,&o)==expected);
    }
    for(unsigned which=0;which<4;which++) {
        sri_iqs_reader r;observer o={0};assert(sri_iqs_init(&r,&c));size_t n=frame(b,1,100,8,0),used;
        assert(sri_iqs_feed(&r,b,n,&used,accept,&o)==SRI_IQS_OK);
        n=frame(b,which==0?1:2,which==1?107:108,8,0);
        if(which==2){put(b+20,256,2);put(b+n-4,crc(b,n-4),4);}
        if(which==3){b[23]=8;put(b+n-4,crc(b,n-4),4);}
        assert(sri_iqs_feed(&r,b,n,&used,accept,&o)==
            (which<2?SRI_IQS_REORDERED:SRI_IQS_CONFIG_CHANGE));
    }
    size_t n=frame(b,0,UINT64_MAX-8,8,0);
    for(size_t cut=1;cut<n;cut++) {
        sri_iqs_reader r;observer o={0};assert(sri_iqs_init(&r,&c));size_t used;
        assert(sri_iqs_feed(&r,b,cut,&used,accept,&o)==SRI_IQS_NEED_MORE&&used==cut);
        assert(sri_iqs_finish(&r)==SRI_IQS_TRUNCATED);
    }
    sri_iqs_frame f;const uint8_t *p;size_t z;
    assert(sri_iqs_decode_frame(b,n,&f,&p,&z)==SRI_IQS_OK&&f.first_index==UINT64_MAX-8&&z==n);
}
static bool count_only(void *ctx,const sri_sample_meta *m,const sri_iq8 *x,const sri_iqs_frame *f) {
    (void)x;(void)f;uint32_t *last=ctx;*last=m->epoch;return true;
}
static void epoch_boundaries(void) {
    uint8_t b[128];sri_iqs_reader r;sri_iqs_config c=cfg();observer o={0};size_t used;
    assert(sri_iqs_init(&r,&c));size_t n=frame(b,0,0,4,0);
    assert(sri_iqs_feed(&r,b,n,&used,accept,&o)==SRI_IQS_OK&&r.current_epoch==7);
    n=frame(b,1,9,4,0);o.refused=3;
    assert(sri_iqs_feed(&r,b,n,&used,accept,&o)==SRI_IQS_BACKPRESSURE&&r.current_epoch==7);
    assert(sri_iqs_feed(&r,NULL,0,&used,accept,&o)==SRI_IQS_BACKPRESSURE&&r.current_epoch==7);
    assert(sri_iqs_feed(&r,NULL,0,&used,accept,&o)==SRI_IQS_BACKPRESSURE&&r.current_epoch==7);
    assert(sri_iqs_feed(&r,NULL,0,&used,accept,&o)==SRI_IQS_OK&&r.current_epoch==8);
    c.epoch=UINT32_MAX;uint32_t seen=0;assert(sri_iqs_init(&r,&c));n=frame(b,0,0,4,0);
    assert(sri_iqs_feed(&r,b,n,&used,count_only,&seen)==SRI_IQS_OK&&seen==UINT32_MAX);
    n=frame(b,1,5,4,0);
    assert(sri_iqs_feed(&r,b,n,&used,count_only,&seen)==SRI_IQS_EPOCH_OVERFLOW);
    assert(r.current_epoch==UINT32_MAX&&r.stats.accepted_frames==1&&r.stats.accepted_samples==4);
}
int main(void) {
    partitions();refusal_and_gaps();rejected();epoch_boundaries();
    puts("IQS replay PASS: partition, original identity, CRC, sequence wrap, explicit gaps, refusal, malformed and truncation");
    return 0;
}
