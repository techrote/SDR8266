/* Generated IQ8 weak-target/alias-blocker holdout. No RF claim. */
#include "sri_multistage.h"
#include <math.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdalign.h>
#define PI 3.14159265358979323846264338327950288
#define LENGTH 65536u
#define CHECK(c) do {if(!(c)){fprintf(stderr,"FAIL %s:%d: %s\n",__FILE__,__LINE__,#c);exit(1);}}while(0)
static alignas(16) unsigned char workspace[8192];
static sri_iq8 samples[512];
typedef struct {double frequency,re,im;unsigned samples;} projection;
static bool project(void *context,const sri_channel_result *r) {
    projection *p=context;
    double angle=-2*PI*p->frequency*(double)r->center_index/125000.0;
    p->re+=r->i*cos(angle)-r->q*sin(angle);
    p->im+=r->q*cos(angle)+r->i*sin(angle);
    ++p->samples;return true;
}
static int8_t quantize(double x){long n=lround(x);return (int8_t)(n>127?127:n< -128?-128:n);}
static projection run(unsigned profile,sri_channel_backend backend,unsigned population,double phase) {
    static const unsigned factors[]={8,16,32,64};
    sri_channel_config single={125000,10000,8,129,0,backend,false};
    sri_multistage_config multi={125000,10000,2,{4,4,0},{33,65,0},{0,0,0},single.backend,false};
    if(profile==2){multi.decimation[1]=8;multi.taps[1]=129;}
    if(profile==3){multi.stages=3;multi.decimation[2]=4;multi.taps[1]=33;multi.taps[2]=65;}
    sri_channel a;sri_multistage b;
    if(profile==0)CHECK(sri_channel_init(&a,&single,workspace,sizeof(workspace)));
    else CHECK(sri_multistage_init(&b,&multi,workspace,sizeof(workspace)));
    double desired=125000.0/(16.0*factors[profile]),blocker=125000.0/factors[profile]+desired;
    projection p={desired,0,0,0};
    for(unsigned first=0;first<LENGTH;first+=512) {
        for(unsigned k=0;k<512;++k) {
            double n=first+k,pa=2*PI*(10000+desired)*n/125000.0+phase;
            double pb=2*PI*(10000+blocker)*n/125000.0-phase;
            double aamp=population==1?0:6,bamp=population==0?0:100;
            samples[k]=(sri_iq8){quantize(aamp*cos(pa)+bamp*cos(pb)),quantize(aamp*sin(pa)+bamp*sin(pb))};
        }
        sri_sample_meta m;memset(&m,0,sizeof(m));m.first_index=first;m.count=512;
        m.sample_rate_hz=125000;m.flags=SRI_FLAG_SYNTHETIC;m.generation=1;m.epoch=1;
        sri_dsp_status status=profile==0?sri_channel_feed(&a,&m,samples,project,&p):sri_multistage_feed(&b,&m,samples,project,&p);
        CHECK(status==SRI_DSP_OK);
    }
    CHECK(p.samples>900);p.re/=p.samples;p.im/=p.samples;return p;
}
int main(void) {
    const unsigned factors[]={8,16,32,64};
    const double phases[]={0.31,1.23};
    printf("{\"status\":\"PASS\",\"source\":\"generated-IQ8-weak-target-alias-blocker\",\"rf_claim\":false,\"input_pairs_per_population\":65536,\"target_amplitude_codes\":6,\"blocker_amplitude_codes\":100,\"cases\":[");
    for(unsigned backend=0;backend<4;++backend)for(unsigned profile=0;profile<4;++profile)for(unsigned ph=0;ph<2;++ph) {
        projection wanted=run(profile,(sri_channel_backend)backend,0,phases[ph]);
        projection blocker=run(profile,(sri_channel_backend)backend,1,phases[ph]);
        projection mixture=run(profile,(sri_channel_backend)backend,2,phases[ph]);
        double wanted_amp=hypot(wanted.re,wanted.im),blocked_amp=hypot(blocker.re,blocker.im);
        double gain=wanted_amp/(6.0/128.0),rejection=20*log10(fmax(blocked_amp,1e-30)/(100.0/128.0));
        double mixture_error=hypot(mixture.re-wanted.re,mixture.im-wanted.im);
        CHECK(gain>0.94 && gain<1.06);
        CHECK(rejection < -35);
        CHECK(mixture_error < 0.005);
        printf("%s{\"backend\":\"%s\",\"factor\":%u,\"holdout_phase_radians\":%.9g,\"desired_hz\":%.9g,\"projected_target_gain\":%.9g,\"projected_blocker_rejection_db\":%.9g,\"mixture_complex_error_vs_target_only\":%.9g,\"output_samples\":%u}",backend||profile||ph?",":"",backend==0?"F32":backend==1?"Q15":backend==2?"F32-symmetric":"Q15-symmetric",factors[profile],phases[ph],wanted.frequency,gain,rejection,mixture_error,wanted.samples);
    }
    puts("]}");return 0;
}
