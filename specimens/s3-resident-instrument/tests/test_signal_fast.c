#include "sri_signal_fast.h"
#include <assert.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

/* Invert the retained generator's bijective 32-bit hash. Thus every possible
 * 16-bit noise code is tested, rather than trusting random coverage. */
static uint32_t inverse_mix(uint32_t x) {
    x^=x>>16;x*=0x43021123u;x^=(x>>15)^(x>>30);x*=0x1d69e2a5u;return x^(x>>16);
}
static void compare(const sri_signal_fast *s,uint32_t seed,uint32_t rate,uint64_t first,unsigned count) {
    sri_iq8 expected[512],actual[512];assert(count<=512);
    sri_signal_generate(s->kind,seed,rate,first,expected,count);
    assert(sri_signal_fast_generate(s,seed,rate,first,actual,count));
    if(memcmp(expected,actual,count*sizeof(*actual))) {
        fprintf(stderr,"generator mismatch kind=%u seed=%u first=%" PRIu64 " count=%u\n",
            (unsigned)s->kind,seed,first,count);
        assert(false);
    }
}
int main(void) {
    sri_signal_fast s;uint64_t exhaustive=0,partitioned=0;
    const uint32_t rate=125000;
    for(unsigned k=0;k<2;k++) {
        sri_signal_kind kind=k?SRI_SIGNAL_MULTITONE:SRI_SIGNAL_EVENT;
        assert(sri_signal_fast_init(&s,kind));
        for(unsigned level=0;level<(k?1u:2u);level++)for(unsigned phase=0;phase<25;phase++) {
            uint64_t first=(level?rate/4u:0u)+phase;
            for(unsigned u=0;u<65536;u++) {
                uint32_t h=u|(u<<16),seed=inverse_mix(h)^(uint32_t)first^(uint32_t)(first>>32);
                compare(&s,seed,rate,first,1);exhaustive++;
            }
        }
        const uint32_t rates[]={1,19,1000,32000,64000,125000,250000,500000,UINT32_MAX};
        for(unsigned r=0;r<sizeof(rates)/sizeof(rates[0]);r++) {
            const uint64_t starts[]={0,UINT64_C(9007199254741013),UINT64_MAX-32768};
            for(unsigned a=0;a<3;a++) {
                uint64_t first=starts[a];unsigned done=0;
                const unsigned partitions[]={1,7,31,512,3,127,256};unsigned p=0;
                while(done<32768) {
                    unsigned count=partitions[p++%7];if(count>32768-done)count=32768-done;
                    compare(&s,8266u+rates[r],rates[r],first+done,count);
                    done+=count;partitioned+=count;
                }
            }
        }
    }
    sri_iq8 out={7,8};assert(!sri_signal_fast_init(NULL,SRI_SIGNAL_EVENT));
    assert(!sri_signal_fast_init(&s,SRI_SIGNAL_NOISE));
    assert(sri_signal_fast_init(&s,SRI_SIGNAL_EVENT));
    assert(!sri_signal_fast_generate(&s,1,0,0,&out,1));
    assert(!sri_signal_fast_generate(&s,1,rate,UINT64_MAX,&out,2));
    assert(out.i==7&&out.q==8);
    printf("{\"status\":\"PASS\",\"scope\":\"byte-identical-generated-source\","
        "\"exhaustive_noise_pairs\":%" PRIu64 ",\"partitioned_pairs\":%" PRIu64 ","
        "\"maximum_code_delta\":0,\"lookup_state_bytes\":%zu,\"target_execution\":false}\n",
        exhaustive,partitioned,sizeof(s));
    return 0;
}
