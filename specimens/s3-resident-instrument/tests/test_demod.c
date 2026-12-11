/* Analytic generated AM/FM population, with independent filtered-IQ oracle. */
#include "sri_dsp.h"
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdalign.h>
#define PI 3.14159265358979323846264338327950288
#define N 16384u
#define CHECK(c) do { if (!(c)) { fprintf(stderr,"FAIL %s:%d: %s\n",__FILE__,__LINE__,#c); exit(1); } } while(0)
static sri_iq8 x[N];
static double mixed_i[N],mixed_q[N],h[129];
static alignas(16) unsigned char memory[4096];
typedef struct {
    sri_channel_config config;
    double previous_i,previous_q;
    uint64_t previous_center;
    bool previous;
    unsigned count;
    double squared_ideal_fm,squared_envelope,max_ideal_fm,max_oracle_fm,max_oracle_envelope;
} observation;
static void design(double cutoff) {
    double sum=0;
    for(unsigned k=0;k<129;++k){int m=(int)k-64;h[k]=(m?sin(2*PI*cutoff*m)/(PI*m):2*cutoff)*(0.54-0.46*cos(2*PI*k/128));sum+=h[k];}
    for(unsigned k=0;k<129;++k)h[k]/=sum;
}
static bool observe(void *context,const sri_channel_result *r) {
    observation *o=context;
    double re=0,im=0;
    for(unsigned k=0;k<129;++k){re+=h[k]*mixed_i[r->input_index-k];im+=h[k]*mixed_q[r->input_index-k];}
    double ideal_am=80.0/128*(1+0.25*sin(2*PI*50*r->center_index/125000.0));
    double err_am=r->envelope-ideal_am,ref_envelope=hypot(re,im);
    o->squared_envelope+=err_am*err_am;
    double e=fabs(ref_envelope-r->envelope);if(e>o->max_oracle_envelope)o->max_oracle_envelope=e;
    if(o->previous) {
        CHECK(r->fm_valid);
        double exact_fm=atan2(im*o->previous_i-re*o->previous_q,re*o->previous_i+im*o->previous_q)*125000/(2*PI*8);
        double ideal_fm=200+300*125000/(2*PI*25*8)*(sin(2*PI*25*r->center_index/125000.0)-sin(2*PI*25*o->previous_center/125000.0));
        double error=r->fm_hz-ideal_fm;o->squared_ideal_fm+=error*error;
        if(fabs(error)>o->max_ideal_fm)o->max_ideal_fm=fabs(error);
        error=fabs(exact_fm-r->fm_hz);if(error>o->max_oracle_fm)o->max_oracle_fm=error;
    } else CHECK(!r->fm_valid);
    o->previous_i=re;o->previous_q=im;o->previous_center=r->center_index;o->previous=true;++o->count;
    return true;
}
int main(void) {
    const float cutoff[]={0.05f,0.02f,0.01f};
    printf("{\"status\":\"PASS\",\"source\":\"generated-quantized-IQ8-AM-FM\",\"rf_claim\":false,\"cases\":[");
    for(unsigned backend=0;backend<2;++backend)for(unsigned choice=0;choice<3;++choice) {
        sri_channel_config c={125000,18000,8,129,cutoff[choice],(sri_channel_backend)backend,true};
        uint32_t step=(uint32_t)llround(-18000.0*4294967296.0/125000);
        for(unsigned j=0;j<N;++j) {
            double amplitude=80*(1+0.25*sin(2*PI*50*j/125000.0));
            double phase=2*PI*18200*j/125000.0+12*sin(2*PI*25*j/125000.0);
            x[j]=(sri_iq8){(int8_t)lround(amplitude*cos(phase)),(int8_t)lround(amplitude*sin(phase))};
            double a=2*PI*((uint32_t)j*step)/4294967296.0;
            mixed_i[j]=(x[j].i*cos(a)-x[j].q*sin(a))/128.0;
            mixed_q[j]=(x[j].q*cos(a)+x[j].i*sin(a))/128.0;
        }
        design(c.cutoff);sri_channel s;CHECK(sri_channel_init(&s,&c,memory,sizeof(memory)));
        observation o;memset(&o,0,sizeof(o));o.config=c;
        for(unsigned j=0;j<N;j+=256) {
            sri_sample_meta m;memset(&m,0,sizeof(m));m.first_index=j;m.count=256;
            m.sample_rate_hz=125000;m.flags=SRI_FLAG_SYNTHETIC;m.epoch=1;m.generation=1;
            CHECK(sri_channel_feed(&s,&m,x+j,observe,&o)==SRI_DSP_OK);
        }
        double rms=sqrt(o.squared_ideal_fm/(o.count-1)),env=sqrt(o.squared_envelope/o.count);
        CHECK(o.count==2032);
        CHECK(o.max_oracle_fm<(backend?1.0:0.02));
        CHECK(o.max_oracle_envelope<(backend?0.001:0.00002));
        CHECK(rms<(choice==0?4.5:choice==1?1.5:1.0));
        /* Narrowest filter trades lower discriminator noise for amplitude
         * distortion. This result is retained rather than hidden as a PASS. */
        if(choice==2)CHECK(env>0.02 && env<0.04);
        printf("%s{\"backend\":\"%s\",\"cutoff_cycles_per_input\":%.9g,\"output_samples\":%u,\"fm_rms_error_vs_analytic_hz\":%.9g,\"fm_max_error_vs_analytic_hz\":%.9g,\"am_envelope_rms_vs_analytic\":%.9g,\"max_fm_error_vs_filtered_oracle_hz\":%.9g,\"max_envelope_error_vs_filtered_oracle\":%.9g}",backend||choice?",":"",backend?"Q15":"F32",(double)c.cutoff,o.count,rms,o.max_ideal_fm,env,o.max_oracle_fm,o.max_oracle_envelope);
    }
    puts("]}");return 0;
}
