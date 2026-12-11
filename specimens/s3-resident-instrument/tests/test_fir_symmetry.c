/* Compare independently selected production paths on identical partitions.
 * Separate test_dsp/test_multistage supply independent double-convolution
 * oracles. This gate specifically checks the changed accumulation order,
 * integer equivalence, and input-index/delay contract. */
#include "sri_multistage.h"
#include "sri_fir_kernels.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdalign.h>
#define LENGTH 8192u
#define CHECK(c) do {if(!(c)){fprintf(stderr,"FAIL %s:%d: %s\n",__FILE__,__LINE__,#c);exit(1);}}while(0)
static alignas(16) unsigned char work[2][8192];
static sri_iq8 input[LENGTH];
static sri_channel_result reference[LENGTH];
static unsigned written,compared,cases,integer_values;
static double max_float_difference;
static bool fixed;
static bool record(void *context,const sri_channel_result *r) {
    (void)context;CHECK(written<LENGTH);reference[written++]=*r;return true;
}
static bool compare(void *context,const sri_channel_result *r) {
    (void)context;CHECK(compared<written);const sri_channel_result *a=&reference[compared++];
    CHECK(r->input_index==a->input_index && r->center_index==a->center_index);
    CHECK(r->group_delay==a->group_delay && r->stride==a->stride);
    double e=fmax(fabs((double)r->i-a->i),fabs((double)r->q-a->q));
    if(fixed){CHECK(e==0);integer_values+=2;}
    else {if(e>max_float_difference)max_float_difference=e;CHECK(e<2e-6);}
    return true;
}
static void production_cases(void) {
    for(unsigned backend=0;backend<2;++backend)for(unsigned profile=0;profile<4;++profile)
    for(unsigned fixture=0;fixture<3;++fixture) {
        uint32_t rng=137+fixture;
        for(unsigned n=0;n<LENGTH;++n) {
            if(fixture==0) input[n]=(sri_iq8){n&1?INT8_MIN:INT8_MAX,n&2?INT8_MAX:INT8_MIN};
            else if(fixture==1) input[n]=(sri_iq8){INT8_MIN,INT8_MIN};
            else {rng=1664525u*rng+1013904223u;input[n].i=(int8_t)(rng>>24);rng=1664525u*rng+1013904223u;input[n].q=(int8_t)(rng>>24);}
        }
        written=compared=0;fixed=backend!=0;
        for(unsigned alternative=0;alternative<2;++alternative) {
            sri_channel_config c={125000,-27123.125f,8,129,0,(sri_channel_backend)(backend+2*alternative),false};
            sri_multistage_config m={125000,c.center_hz,2,{4,4,0},{33,65,0},{0,0,0},c.backend,false};
            if(profile==2){m.decimation[1]=8;m.taps[1]=129;}
            if(profile==3){m.stages=3;m.decimation[2]=4;m.taps[1]=33;m.taps[2]=65;}
            sri_channel s;sri_multistage t;
            if(profile==0)CHECK(sri_channel_init(&s,&c,work[alternative],sizeof(work[0])));
            else CHECK(sri_multistage_init(&t,&m,work[alternative],sizeof(work[0])));
            for(unsigned first=0;first<LENGTH;) {
                unsigned count=first%509+1;if(count>LENGTH-first)count=LENGTH-first;
                sri_sample_meta meta;memset(&meta,0,sizeof(meta));meta.count=(uint16_t)count;
                meta.first_index=(UINT64_C(1)<<42)+371+first;meta.sample_rate_hz=125000;
                meta.epoch=3;meta.generation=7;meta.flags=SRI_FLAG_SYNTHETIC;
                sri_channel_sink sink=alternative?compare:record;
                CHECK((profile==0?sri_channel_feed(&s,&meta,input+first,sink,NULL):
                    sri_multistage_feed(&t,&meta,input+first,sink,NULL))==SRI_DSP_OK);
                first+=count;
            }
        }
        CHECK(compared==written);++cases;
    }
}
static void widened_pair_extremes(void) {
    int32_t h[129],history[258];
    for(unsigned k=0;k<65;++k){h[k]=(int32_t)(k*233u)-7000;h[128-k]=h[k];}
    for(unsigned k=0;k<258;++k)history[k]=(k%3)?INT32_MIN:INT32_MAX;
    for(unsigned first=0;first<129;++first) {
        int64_t reference_sum[2]={0,0},direct[2],paired[2];
        /* Independent modulo-indexed scalar dot product: no paired traversal. */
        for(unsigned k=0;k<129;++k)for(unsigned q=0;q<2;++q)
            reference_sum[q]+=(int64_t)h[k]*history[2*((first+k)%129)+q];
        sri_fir_q15_direct(h,history,129,first,direct);
        sri_fir_q15_symmetric(h,history,129,first,paired);
        CHECK(reference_sum[0]==direct[0] && reference_sum[1]==direct[1]);
        CHECK(reference_sum[0]==paired[0] && reference_sum[1]==paired[1]);
    }
}
int main(void) {
    production_cases();widened_pair_extremes();
    printf("{\"status\":\"PASS\",\"scope\":\"native-selected-symmetric-FIR\",\"target_execution\":false,\"production_cases\":%u,\"q15_components_bit_exact\":%u,\"maximum_float_component_delta\":%.12g,\"int32_extreme_ring_positions\":129}\n",cases,integer_values,max_float_difference);
    return 0;
}
