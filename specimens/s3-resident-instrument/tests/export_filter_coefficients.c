/* Finite native coefficient export from the actual production initializers.
 * Linear coefficient responses do not model runtime rounding or RF fidelity. */
#include "sri_dsp.h"
#include "sri_multistage.h"
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdalign.h>
#ifndef SRI_SOURCE_COMMIT
#define SRI_SOURCE_COMMIT "UNBOUND"
#endif
#ifndef SRI_SOURCE_DIRTY
#define SRI_SOURCE_DIRTY 1
#endif
#define CHECK(c) do{if(!(c)){fprintf(stderr,"Coefficient initialization refused at line%d\n",__LINE__);exit(1);}}while(0)
typedef struct {
    const char *name;
    unsigned stages,factor[3],taps[3];
    bool retained_weak;
} candidate;
static const candidate candidates[]={
    {"single-8",1,{8,0,0},{129,0,0},false},
    {"single-16",1,{16,0,0},{129,0,0},true},
    {"single-32",1,{32,0,0},{129,0,0},true},
    {"cascade-4x4",2,{4,4,0},{33,65,0},false},
    {"cascade-4x8",2,{4,8,0},{33,129,0},false},
    {"cascade-4x4x4",3,{4,4,4},{33,33,65},false},
};
static alignas(16) unsigned char workspace[16384];
static void stage(unsigned taps,unsigned factor,const float *coefficients,const int32_t *quantized) {
    printf("{\"decimation\":%u,\"taps\":%u,\"cutoff_cycles_per_stage_input\":%.9g,\"float_coefficients\":[",
        factor,taps,(double)(0.4f/(float)factor));
    for(unsigned k=0;k<taps;++k)printf("%s%.9g",k?",":"",(double)coefficients[k]);
    printf("],\"q15_coefficients\":");
    if(!quantized)printf("null");
    else {
        printf("[");for(unsigned k=0;k<taps;++k)printf("%s%" PRId32,k?",":"",quantized[k]);printf("]");
    }
    printf("}");
}
int main(void) {
    printf("{\"schema\":\"sri-filter-coefficients/1\",\"classification\":\"NATIVE_PRODUCTION_INITIALIZERS\","
        "\"source_commit\":\"%s\",\"source_dirty\":%s,\"target_execution\":false,\"profiles\":[",
        SRI_SOURCE_COMMIT,SRI_SOURCE_DIRTY?"true":"false");
    unsigned profile=0;
    for(unsigned choice=0;choice<sizeof(candidates)/sizeof(candidates[0]);++choice)
        for(unsigned fixed=0;fixed<2;++fixed) {
            const candidate *item=&candidates[choice];sri_channel one={0};sri_multistage many={0};
            sri_channel_backend backend=fixed?SRI_CHANNEL_Q15:SRI_CHANNEL_F32;
            size_t bytes,state_bytes;unsigned total=1,delay=0;double macs=0;
            for(unsigned s=0;s<item->stages;++s){delay+=total*(item->taps[s]/2u);total*=item->factor[s];macs+=(double)item->taps[s]/total;}
            if(item->stages==1) {
                sri_channel_config c={125000,0,item->factor[0],item->taps[0],0,backend,false};
                bytes=sri_channel_workspace_size(&c);state_bytes=sizeof(one);
                CHECK(sri_channel_init(&one,&c,workspace,sizeof(workspace)));
            } else {
                sri_multistage_config c={125000,0,item->stages,
                    {item->factor[0],item->factor[1],item->factor[2]},
                    {item->taps[0],item->taps[1],item->taps[2]},{0,0,0},backend,false};
                bytes=sri_multistage_workspace_size(&c);state_bytes=sizeof(many);
                CHECK(sri_multistage_init(&many,&c,workspace,sizeof(workspace)));
                CHECK(many.total_decimation==total && many.group_delay==delay);
            }
            printf("%s{\"name\":\"%s\",\"backend\":\"%s\",\"retained_weak_alternative\":%s,"
                "\"sample_rate_hz\":125000,\"nco_center_hz\":0,\"total_decimation\":%u,"
                "\"group_delay_input_samples\":%u,\"workspace_bytes\":%zu,\"native_state_bytes\":%zu,"
                "\"complex_fir_macs_per_input\":%.9g,\"stages\":[",
                profile++?",":"",item->name,fixed?"q15":"float",item->retained_weak?"true":"false",
                total,delay,bytes,state_bytes,macs);
            for(unsigned s=0;s<item->stages;++s) {
                if(s)printf(",");
                if(item->stages==1)stage(item->taps[s],item->factor[s],one.coefficients,one.q_coefficients);
                else if(!s)stage(item->taps[s],item->factor[s],many.first.coefficients,many.first.q_coefficients);
                else stage(item->taps[s],item->factor[s],many.later[s-1u].coefficients,many.later[s-1u].q_coefficients);
            }
            printf("]}");
        }
    printf("]}\n");return 0;
}
