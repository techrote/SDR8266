/* Native-only comparative laboratory. These times are never S3 estimates. */
#define _POSIX_C_SOURCE 200809L
#include "sri_dsp.h"
#include "sri_multistage.h"
#include "sri_measurements.h"
#include "../../s3-sustained-pipeline/pipeline.h"
#include <math.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdalign.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <time.h>
#endif
#define BLOCK 512u
#define WARMUP 32u
#define ITERATIONS 512u
#define CHECK(c) do{if(!(c)){fprintf(stderr,"FAIL bench:%d: %s\n",__LINE__,#c);exit(1);}}while(0)
static alignas(16) unsigned char work[4][65536];
static sri_iq8 x[BLOCK];
static lab_iq old_x[BLOCK];
static float old_work[1024],old_power[512];
static uint64_t times[ITERATIONS],payload,observations;
static volatile uint32_t checksum;
static bool measurement_enabled;
static uint64_t now_ns(void) {
#ifdef _WIN32
    LARGE_INTEGER ticks,frequency;QueryPerformanceCounter(&ticks);QueryPerformanceFrequency(&frequency);
    uint64_t a=(uint64_t)ticks.QuadPart,b=(uint64_t)frequency.QuadPart;
    return (a/b)*UINT64_C(1000000000)+(a%b)*UINT64_C(1000000000)/b;
#else
    struct timespec t;CHECK(clock_gettime(CLOCK_MONOTONIC,&t)==0);
    return (uint64_t)t.tv_sec*UINT64_C(1000000000)+(uint64_t)t.tv_nsec;
#endif
}
static int compare_time(const void *a,const void *b){uint64_t x=*(const uint64_t*)a,y=*(const uint64_t*)b;return x<y?-1:x>y?1:0;}
static bool spectrum_sink(void *context,const sri_spectrum_result *r) {
    (void)context;payload+=r->fft_size;++observations;
    if(measurement_enabled) {
        sri_band_config c={0,r->fft_size,0,0.99f};sri_band_measurement m;
        CHECK(sri_band_measure(r->power,r->fft_size,r->meta.sample_rate_hz,&c,&m));
        checksum^=(uint32_t)(m.occupied_width_hz*16);
    }
    for(unsigned k=0;k<r->fft_size;++k)checksum=(checksum^r->codes[k])*16777619u;
    return true;
}
static bool channel_sink(void *context,const sri_channel_result *r) {
    (void)context;int16_t iq[2];sri_channel_iq16(r,iq,NULL);
    checksum=(checksum^(uint16_t)iq[0])*16777619u;checksum=(checksum^(uint16_t)iq[1])*16777619u;
    payload+=4;++observations;return true;
}
static sri_sample_meta metadata(uint32_t rate,unsigned block) {
    sri_sample_meta m;memset(&m,0,sizeof(m));m.first_index=(uint64_t)block*BLOCK;m.count=BLOCK;
    m.sample_rate_hz=rate;m.flags=SRI_FLAG_SYNTHETIC;m.epoch=1;m.generation=1;return m;
}
static void report(const char *profile,uint32_t rate,unsigned n,unsigned hop,unsigned averages,
                    unsigned channels,unsigned factor,size_t workspace,size_t state,
                    uint64_t bytes,uint64_t rows) {
    uint64_t sum=0;for(unsigned j=0;j<ITERATIONS;++j)sum+=times[j];
    qsort(times,ITERATIONS,sizeof(times[0]),compare_time);
    double input=(double)ITERATIONS*BLOCK;
    printf("{\"scope\":\"native-host-timing-not-S3\",\"profile\":\"%s\",\"nominal_workload_rate_hz\":%" PRIu32 ",\"input_samples\":%.0f,\"fft_size\":%u,\"hop\":%u,\"averages\":%u,\"channels\":%u,\"decimation\":%u,\"workspace_required_bytes\":%zu,\"state_bytes\":%zu,\"produced_payload_bytes\":%" PRIu64 ",\"output_records\":%" PRIu64 ",\"raw_payload_bytes\":%.0f,\"sum_processing_ns\":%" PRIu64 ",\"host_samples_per_second\":%.9g,\"block_samples\":512,\"p50_ns\":%" PRIu64 ",\"p95_ns\":%" PRIu64 ",\"p99_ns\":%" PRIu64 ",\"max_ns\":%" PRIu64 "}\n",
        profile,rate,input,n,hop,averages,channels,factor,workspace,state,bytes,rows,2*input,sum,
        input*1e9/(double)sum,times[ITERATIONS/2],times[(ITERATIONS*95)/100],times[(ITERATIONS*99)/100],times[ITERATIONS-1]);
}
static void benchmark_spectrum(uint32_t rate,unsigned n,unsigned overlap,unsigned averages,bool measure,sri_power_backend compressor) {
    measurement_enabled=measure;
    sri_spectrum_config c={n,n>>overlap,averages,SRI_WINDOW_HANN,NULL,NULL};sri_spectrum s;
    CHECK(sri_spectrum_init(&s,&c,work[0],sizeof(work[0])));
    CHECK(sri_spectrum_set_power_backend(&s,compressor));payload=observations=0;
    uint64_t before_payload=0,before_rows=0;
    for(unsigned j=0;j<WARMUP+ITERATIONS;++j) {
        sri_sample_meta m=metadata(rate,j);uint64_t start=now_ns();
        CHECK(sri_spectrum_feed(&s,&m,x,spectrum_sink,NULL)==SRI_DSP_OK);
        uint64_t elapsed=now_ns()-start;
        if(j>=WARMUP)times[j-WARMUP]=elapsed;else{before_payload=payload;before_rows=observations;}
    }
    const char *label=compressor==SRI_POWER_THRESHOLDS?
        (measure?"spectrum-with-band-measurements-threshold":"cached-spectrum-threshold"):
        (measure?"spectrum-with-band-measurements":"cached-spectrum");
    report(label,rate,n,c.hop_size,c.averages,0,0,sri_spectrum_workspace_size(&c),sizeof(s),payload-before_payload,observations-before_rows);
}
static void benchmark_channel(uint32_t rate,unsigned channels,sri_channel_backend backend,bool multi) {
    sri_channel cstate[4];sri_multistage mstate[4];size_t bytes=0,state=0;
    for(unsigned k=0;k<channels;++k) {
        float frequency=(float)rate*(0.08f+0.04f*(float)k);
        if(multi) {
            sri_multistage_config c={rate,frequency,3,{4,4,4},{33,33,65},{0,0,0},backend,false};
            CHECK(sri_multistage_init(&mstate[k],&c,work[k],sizeof(work[k])));bytes+=sri_multistage_workspace_size(&c);state+=sizeof(mstate[k]);
        }else {
            sri_channel_config c={rate,frequency,8,129,0,backend,false};
            CHECK(sri_channel_init(&cstate[k],&c,work[k],sizeof(work[k])));bytes+=sri_channel_workspace_size(&c);state+=sizeof(cstate[k]);
        }
    }
    payload=observations=0;uint64_t before_payload=0,before_rows=0;
    for(unsigned j=0;j<WARMUP+ITERATIONS;++j) {
        sri_sample_meta m=metadata(rate,j);uint64_t start=now_ns();
        for(unsigned k=0;k<channels;++k) {
            if(multi)CHECK(sri_multistage_feed(&mstate[k],&m,x,channel_sink,NULL)==SRI_DSP_OK);
            else CHECK(sri_channel_feed(&cstate[k],&m,x,channel_sink,NULL)==SRI_DSP_OK);
        }
        uint64_t elapsed=now_ns()-start;
        if(j>=WARMUP)times[j-WARMUP]=elapsed;else{before_payload=payload;before_rows=observations;}
    }
    const char *names[2][4]={{"channel-F32","channel-Q15","channel-F32-symmetric","channel-Q15-symmetric"},{"multistage-F32","multistage-Q15","multistage-F32-symmetric","multistage-Q15-symmetric"}};
    report(names[multi?1:0][(unsigned)backend],rate,0,0,0,channels,multi?64:8,bytes,state,payload-before_payload,observations-before_rows);
}
static void predecessor(unsigned n) {
    for(unsigned j=0;j<WARMUP+ITERATIONS;++j) {
        uint64_t start=now_ns();
        for(unsigned offset=0;offset<BLOCK;offset+=n) {
            CHECK(lab_fft(old_x+offset,n,old_work,old_power));
            checksum^=(uint32_t)(old_power[7]*1000000.0f);
        }
        uint64_t elapsed=now_ns()-start;if(j>=WARMUP)times[j-WARMUP]=elapsed;
    }
    report("predecessor-FFT-only-no-compression",125000,n,n,1,0,0,(3u*n)*sizeof(float),0,0,(ITERATIONS*BLOCK)/n);
}
int main(void) {
    for(unsigned j=0;j<BLOCK;++j) {
        double a=6.2831853071795864769*17*j/BLOCK;
        x[j]=(sri_iq8){(int8_t)lround(90*cos(a)),(int8_t)lround(90*sin(a))};
        old_x[j]=(lab_iq){x[j].i,x[j].q};
    }
    predecessor(128);predecessor(512);
    const uint32_t rates[]={32000,64000,125000,250000,500000};
    for(unsigned k=0;k<5;++k) {
        benchmark_spectrum(rates[k],128,0,16,false,SRI_POWER_LOG10);
        benchmark_spectrum(rates[k],512,0,16,false,SRI_POWER_LOG10);
        benchmark_spectrum(rates[k],2048,1,8,false,SRI_POWER_LOG10);
        benchmark_spectrum(rates[k],128,0,16,true,SRI_POWER_LOG10);
        benchmark_spectrum(rates[k],512,0,16,true,SRI_POWER_LOG10);
        benchmark_spectrum(rates[k],2048,1,8,true,SRI_POWER_LOG10);
        benchmark_spectrum(rates[k],128,0,16,false,SRI_POWER_THRESHOLDS);
        benchmark_spectrum(rates[k],512,0,16,false,SRI_POWER_THRESHOLDS);
        benchmark_spectrum(rates[k],2048,1,8,false,SRI_POWER_THRESHOLDS);
        benchmark_spectrum(rates[k],128,0,16,true,SRI_POWER_THRESHOLDS);
        benchmark_spectrum(rates[k],512,0,16,true,SRI_POWER_THRESHOLDS);
        benchmark_spectrum(rates[k],2048,1,8,true,SRI_POWER_THRESHOLDS);
        benchmark_channel(rates[k],1,SRI_CHANNEL_F32,false);
        benchmark_channel(rates[k],1,SRI_CHANNEL_Q15,false);
        benchmark_channel(rates[k],4,SRI_CHANNEL_F32,false);
        benchmark_channel(rates[k],1,SRI_CHANNEL_F32,true);
        benchmark_channel(rates[k],1,SRI_CHANNEL_Q15,true);
        benchmark_channel(rates[k],4,SRI_CHANNEL_F32,true);
        benchmark_channel(rates[k],1,SRI_CHANNEL_F32_SYMMETRIC,false);
        benchmark_channel(rates[k],1,SRI_CHANNEL_Q15_SYMMETRIC,false);
        benchmark_channel(rates[k],4,SRI_CHANNEL_F32_SYMMETRIC,false);
        benchmark_channel(rates[k],1,SRI_CHANNEL_F32_SYMMETRIC,true);
        benchmark_channel(rates[k],1,SRI_CHANNEL_Q15_SYMMETRIC,true);
        benchmark_channel(rates[k],4,SRI_CHANNEL_F32_SYMMETRIC,true);
    }
    fprintf(stderr,"Completed finite native DSP benchmarks; checksum=%" PRIu32 "\n",checksum);
    return 0;
}
