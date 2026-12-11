#include "../common/sri_cooperative.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static void fill(int8_t *x,unsigned count,unsigned seed) {
    for(unsigned i=0;i<count*2u;i++){uint8_t b=(uint8_t)(seed+17*i);memcpy(x+i,&b,1);}
}
static void oracle(const int8_t *x,unsigned count,int64_t *si,int64_t *sq,uint64_t *power,uint64_t *clips) {
    for(unsigned i=0;i<count;i++) {
        int a=x[2*i],b=x[2*i+1];*si+=a;*sq+=b;*power+=(uint64_t)(a*a+b*b);
        *clips+=(a==-128||a==127)+(b==-128||b==127);
    }
}
int main(void) {
    sri_cooperative s;int8_t x[1024];fill(x,512,0);
    assert(!sri_coop_begin(NULL,1)&&!sri_coop_begin(&s,0));
    assert(sri_coop_begin(&s,7));
    sri_atomic_store(&s.head,UINT32_MAX-1);sri_atomic_store(&s.tail,UINT32_MAX-1);
    assert(sri_coop_offer(&s,UINT64_C(1000000000000),x,512,0));
    assert(sri_coop_offer(&s,UINT64_C(1000000000512),x,512,2));
    assert(!sri_coop_offer(&s,UINT64_C(1000000001024),x,512,0));
    assert(sri_coop_service(&s,999)==32);
    assert(sri_coop_pending(&s)==2);
    while(sri_coop_pending(&s))assert(sri_coop_service(&s,17)>0);
    assert(sri_coop_offer(&s,UINT64_C(1000000001600),x,123,1));
    assert(!sri_coop_offer(&s,UINT64_C(1000000001600),x,123,0));
    assert(!sri_coop_offer(&s,UINT64_MAX,x,1,0));
    sri_coop_finish(&s);assert(sri_coop_accounting_valid(&s));
    assert(s.producer.offered_samples==512*3u+123&&s.consumer.samples==512*2u+123);
    assert(s.producer.refused_samples==512&&s.producer.source_missing_samples==64);
    assert(s.consumer.missing_samples==576&&s.consumer.index_gaps==1);
    assert(s.producer.raw_drop_flags==1&&s.producer.acquisition_gap_flags==1);
    assert(s.producer.invalid_frames==2&&s.producer.high_water_blocks==2);
    int64_t si=0,sq=0;uint64_t power=0,clips=0;
    oracle(x,512,&si,&sq,&power,&clips);oracle(x,512,&si,&sq,&power,&clips);
    oracle(x,123,&si,&sq,&power,&clips);
    assert(s.consumer.sum_i==si&&s.consumer.sum_q==sq&&s.consumer.sum_power==power&&s.consumer.clipped_components==clips);
    assert(!sri_coop_offer(&s,1723,x,1,0));
    assert(sri_coop_begin(&s,8)&&s.producer.offered_samples==0&&s.consumer.samples==0);
    int8_t extreme[]={-128,-128,127,127,0,0};
    assert(sri_coop_offer(&s,0,extreme,3,0));sri_coop_finish(&s);
    assert(s.consumer.peak_power==32768&&s.consumer.sum_power==65026&&s.consumer.clipped_components==4);
    assert(sri_coop_accounting_valid(&s));
    puts("Cooperative observation PASS: bounded slices, queue refusal, exact moments, extremes, index/sequence wrap and lifecycle");
    return 0;
}
