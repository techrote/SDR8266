/* Independent double-precision distribution oracle and analytically derived
 * tone populations. Production measurement uses bounded float accumulation. */
#include "sri_measurements.h"
#include "sri_dsp.h"
#include <float.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdalign.h>
#define PI 3.14159265358979323846264338327950288
#define CHECK(c) do {if(!(c)){fprintf(stderr,"FAIL %s:%d: %s\n",__FILE__,__LINE__,#c);exit(1);}}while(0)
static float power[SRI_FFT_MAX];
static unsigned cases,fft_populations;
static double maximum_centroid_bins,maximum_rms_bins,maximum_sum_relative,maximum_width_bins;
static void oracle(unsigned n,uint32_t rate,const sri_band_config *c) {
    sri_band_measurement r;CHECK(sri_band_measure(power,n,rate,c,&r));
    double raw=0,total=0,first_moment=0,variance=0,cumulative=0;
    unsigned peak=c->first_shifted_bin,lo=0,hi=0;bool have_low=false,have_high=false;
    for(unsigned j=c->first_shifted_bin;j<c->first_shifted_bin+c->bin_count;++j) {
        unsigned k=(j+n/2)%n;double p=power[k],w=fmax(p-c->noise_floor_power,0.0);
        raw+=p;total+=w;first_moment+=w*(double)j;
        if(p>power[(peak+n/2)%n])peak=j;
    }
    CHECK(r.selected_bins==c->bin_count && r.peak_shifted_bin==peak);
    double sum_error=fabs((double)r.band_power-raw)/fmax(raw,1e-30);
    if(sum_error>maximum_sum_relative)maximum_sum_relative=sum_error;
    CHECK(sum_error<2e-6);
    CHECK(fabs((double)r.excess_power-total)<2e-6*fmax(total,1e-20));
    if(total==0){CHECK(!r.signal_present && r.occupied_width_hz==0);++cases;return;}
    CHECK(r.signal_present);
    double centroid=first_moment/total;
    double lower=(1.0-(double)c->occupied_fraction)*total/2;
    double upper=(1.0+(double)c->occupied_fraction)*total/2;
    for(unsigned j=c->first_shifted_bin;j<c->first_shifted_bin+c->bin_count;++j) {
        double w=fmax((double)power[(j+n/2)%n]-c->noise_floor_power,0.0);
        variance+=w*((double)j-centroid)*((double)j-centroid);
        cumulative+=w;
        if(w>0&&!have_low&&cumulative>=lower){lo=j;have_low=true;}
        if(w>0&&(c->occupied_fraction==1||(!have_high&&cumulative>=upper))){hi=j;have_high=true;}
    }
    double df=(double)rate/n;
    double ce=fabs((double)r.centroid_hz/df-(centroid-(double)n/2));
    double re=fabs((double)r.rms_spread_hz/df-sqrt(variance/total));
    if(ce>maximum_centroid_bins)maximum_centroid_bins=ce;
    if(re>maximum_rms_bins)maximum_rms_bins=re;
    CHECK(ce<0.0003 && re<0.0003);
    CHECK(r.occupied_first_shifted_bin==lo && r.occupied_last_shifted_bin==hi);
    double we=fabs((double)r.occupied_width_hz/df-(hi-lo+1));
    if(we>maximum_width_bins)maximum_width_bins=we;
    CHECK(we<0.0002);
    ++cases;
}
static void analytic_cases(void) {
    unsigned n=1024;uint32_t fs=131072;sri_band_config c={0,n,0,0.99f};
    sri_band_measurement r;memset(power,0,sizeof(power));power[17]=0.5f;
    oracle(n,fs,&c);CHECK(sri_band_measure(power,n,fs,&c,&r));
    CHECK(r.centroid_hz==2176 && r.rms_spread_hz==0 && r.occupied_width_hz==128);
    memset(power,0,sizeof(power));power[n-5]=1;power[5]=3;
    oracle(n,fs,&c);CHECK(sri_band_measure(power,n,fs,&c,&r));
    CHECK(r.centroid_hz==320 && fabs(r.rms_spread_hz-128*sqrt(18.75))<1e-4);
    CHECK(r.occupied_width_hz==1408);
    for(unsigned k=0;k<n;++k)power[k]=0.125f;
    for(int k=-10;k<=10;++k)power[(unsigned)(k+(int)n)%n]+=0.25f;
    c.noise_floor_power=0.125f;c.occupied_fraction=0.90f;
    oracle(n,fs,&c);CHECK(sri_band_measure(power,n,fs,&c,&r));
    CHECK(r.centroid_hz==0 && r.occupied_width_hz==19*128);
    c.occupied_fraction=0.99f;oracle(n,fs,&c);
    c.noise_floor_power=0.5f;oracle(n,fs,&c);
    memset(power,0,sizeof(power));power[n/2]=1;power[n/2-1]=4;power[n/2-2]=1;
    c.noise_floor_power=0;oracle(n,fs,&c);
    CHECK(sri_band_measure(power,n,fs,&c,&r) && r.spans_nyquist_seam);
    CHECK(r.occupied_width_hz==(float)fs); /* Explicitly linear, not circular. */
}
static void distribution_cases(void) {
    uint32_t rng=0x002d5u;
    for(unsigned n=64;n<=2048;n*=2)for(unsigned fixture=0;fixture<16;++fixture) {
        for(unsigned k=0;k<n;++k) {
            rng=1664525u*rng+1013904223u;
            /* Uniform, sparse and high-dynamic-range distributions differ
             * from the analytic development examples. */
            float v=(float)(rng>>8)*(1.0f/16777216.0f);
            power[k]=fixture%3==0?v:fixture%3==1?(k%7?0:v):expf(-20*v);
        }
        sri_band_config c={fixture%4?n/8:0,fixture%4?n/2:n,
            fixture%2?0.005f:0,fixture%3==0?1.0f:fixture%3==1?0.9f:0.99f};
        oracle(n,125000,&c);
    }
}
static void complete_support_cases(void) {
    /* Analytic support oracle: no finite-precision summation decides a 100%
     * endpoint. Weak tails may be far below both float and double ULPs. */
    const float weak[]={1e-10f,1e-20f,1e-30f};
    for(unsigned n=64;n<=2048;n*=2)for(unsigned level=0;level<3;++level)
        for(unsigned reverse=0;reverse<2;++reverse) {
            memset(power,0,sizeof(power));
            unsigned lo=n/4u+1u,hi=3u*n/4u-1u;
            power[(lo+n/2u)%n]=reverse?weak[level]:1.0f;
            power[(hi+n/2u)%n]=reverse?1.0f:weak[level];
            sri_band_config c={n/4u,n/2u,0,1};sri_band_measurement r;
            CHECK(sri_band_measure(power,n,131072,&c,&r));
            CHECK(r.signal_present && r.occupied_first_shifted_bin==lo &&
                r.occupied_last_shifted_bin==hi);
            CHECK(r.occupied_width_hz==(float)(hi-lo+1u)*(131072.0f/(float)n));
            ++cases;
        }
}
static void validation(void) {
    unsigned first=99,count=99;
    CHECK(sri_band_region_hz(128,128000,-5000,5000,&first,&count));
    CHECK(first==59 && count==10);
    CHECK(sri_band_region_hz(128,128000,-64000,64000,&first,&count));
    CHECK(first==0 && count==128);
    CHECK(!sri_band_region_hz(128,128000,1,999,&first,&count) && first==0 && count==0);
    CHECK(!sri_band_region_hz(128,128000,-64001,1000,&first,&count));
    CHECK(!sri_band_region_hz(128,128000,0,0,&first,&count));
    CHECK(!sri_band_region_hz(128,128000,NAN,1000,&first,&count));
    sri_band_config c={0,128,0,0.99f};sri_band_measurement r,zero;memset(&zero,0,sizeof(zero));
    memset(power,0,sizeof(power));power[0]=NAN;memset(&r,255,sizeof(r));
    CHECK(!sri_band_measure(power,128,128000,&c,&r)&&memcmp(&r,&zero,sizeof(r))==0);
    power[0]=-1;CHECK(!sri_band_measure(power,128,128000,&c,&r));
    power[0]=INFINITY;CHECK(!sri_band_measure(power,128,128000,&c,&r));
    for(unsigned k=0;k<128;++k)power[k]=FLT_MAX;
    CHECK(!sri_band_measure(power,128,128000,&c,&r));
    memset(power,0,sizeof(power));c.bin_count=129;CHECK(!sri_band_measure(power,128,128000,&c,&r));
    c.bin_count=128;c.occupied_fraction=0;CHECK(!sri_band_measure(power,128,128000,&c,&r));
    c.occupied_fraction=1.01f;CHECK(!sri_band_measure(power,128,128000,&c,&r));
    c.occupied_fraction=0.99f;c.noise_floor_power=-1;CHECK(!sri_band_measure(power,128,128000,&c,&r));
    c.noise_floor_power=0;CHECK(!sri_band_measure(power,127,128000,&c,&r));
    CHECK(!sri_band_measure(power,128,0,&c,&r));cases+=18;
}
static alignas(16) unsigned char fft_memory[23*SRI_FFT_MAX];
static sri_iq8 input[1024];
typedef struct {unsigned windows;bool weak;} spectrum_context;
static bool spectrum_result(void *opaque,const sri_spectrum_result *s) {
    spectrum_context *ctx=opaque;sri_band_config c={0,s->fft_size,0,0.99f};sri_band_measurement r;
    CHECK(sri_band_measure(s->power,s->fft_size,131072,&c,&r));
    if(!ctx->weak) {
        CHECK(fabs(r.centroid_hz/128.0-17)<0.01);
        CHECK(r.occupied_width_hz==(s->equivalent_noise_bandwidth_bins>1?384.0f:128.0f));
    } else {
        CHECK(fabs(r.centroid_hz/128.0-(36.0*17+10000.0*24)/10036.0)<0.03);
        c.first_shifted_bin=512+14;c.bin_count=7;
        CHECK(sri_band_measure(s->power,s->fft_size,131072,&c,&r));
        CHECK(fabs(r.centroid_hz/128.0-17)<0.03);
    }
    ++ctx->windows;++fft_populations;return true;
}
static void generated_spectra(void) {
    for(unsigned window=0;window<2;++window)for(unsigned weak=0;weak<2;++weak) {
        for(unsigned k=0;k<1024;++k) {
            double a=2*PI*17*k/1024,b=2*PI*24*k/1024;
            input[k].i=(int8_t)lround((weak?6:90)*cos(a)+(weak?100:0)*cos(b));
            input[k].q=(int8_t)lround((weak?6:90)*sin(a)+(weak?100:0)*sin(b));
        }
        sri_spectrum_config c={1024,1024,1,(sri_window)window,NULL,NULL};sri_spectrum s;
        CHECK(sri_spectrum_init(&s,&c,fft_memory,sizeof(fft_memory)));
        sri_sample_meta m;memset(&m,0,sizeof(m));m.sample_rate_hz=131072;m.count=1024;m.flags=SRI_FLAG_SYNTHETIC;
        spectrum_context ctx={0,weak!=0};
        CHECK(sri_spectrum_feed(&s,&m,input,spectrum_result,&ctx)==SRI_DSP_OK && ctx.windows==1);
    }
}
int main(void) {
    analytic_cases();distribution_cases();complete_support_cases();validation();generated_spectra();
    printf("{\"status\":\"PASS\",\"evidence_kind\":\"native-bin-resolved-spectral-measurements\",\"target_execution\":false,\"rf_calibration\":false,\"distribution_and_validation_cases\":%u,\"generated_fft_populations\":%u,\"maximum_centroid_error_bins\":%.12g,\"maximum_rms_error_bins\":%.12g,\"maximum_width_float_error_bins\":%.12g,\"maximum_band_sum_relative_error\":%.12g}\n",cases,fft_populations,maximum_centroid_bins,maximum_rms_bins,maximum_width_bins,maximum_sum_relative);
    return 0;
}
