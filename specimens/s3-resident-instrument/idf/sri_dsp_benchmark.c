#include "sri_dsp_benchmark.h"
#include "sri_dsp.h"
#include "sri_multistage.h"
#include "sri_measurements.h"
#include "esp_cpu.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <inttypes.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define PI 3.14159265358979323846264338327950288
#define REPETITIONS 33u
#define FFT_POWER_TOLERANCE 2e-6
#define HOT_CAPS (MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT)
#define COLD_CAPS (MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT)
typedef struct {
    uint64_t us[REPETITIONS];
    uint32_t cycles[REPETITIONS];
    unsigned count, cycle_count, migrations, long_delays;
} timing;
static volatile uint32_t witness_checksum;
typedef struct {
    unsigned outputs,valid_fm;
    float frequency_error_sum,frequency_error_squares,envelope_sum;
    bool finite;
} demod_result;
static sri_sample_meta metadata(uint64_t first,unsigned count) {
    sri_sample_meta m;memset(&m,0,sizeof(m));m.first_index=first;m.count=(uint16_t)count;
    m.sample_rate_hz=125000;m.flags=SRI_FLAG_SYNTHETIC;m.generation=1;m.epoch=1;m.config_id=2;
    return m;
}
static int8_t quantize(double x) {
    long n=lround(x);return (int8_t)(n>127?127:n< -128?-128:n);
}
static void fixture(sri_iq8 *x,unsigned n,unsigned fixture_id) {
    uint32_t random=0x86a51u+fixture_id;
    for(unsigned k=0;k<n;++k) {
        double a=2*PI*k/n;
        if(fixture_id==0)x[k]=(sri_iq8){quantize(89*cos(7*a)),quantize(89*sin(7*a))};
        else if(fixture_id==1)x[k]=(sri_iq8){quantize(61*cos(7*a)+24*cos(17.25*a)),quantize(61*sin(7*a)-24*sin(17.25*a))};
        else if(fixture_id==2){random=1664525u*random+1013904223u;x[k].i=(int8_t)(random>>24);random=1664525u*random+1013904223u;x[k].q=(int8_t)(random>>24);}
        else x[k]=(sri_iq8){k&1?INT8_MIN:INT8_MAX,k&2?INT8_MAX:INT8_MIN};
    }
}
static double independent_dft(const sri_iq8 *x,unsigned n,unsigned bin,sri_window window) {
    double re=0,im=0,sum=0;
    for(unsigned j=0;j<n;++j) {
        double w=window==SRI_WINDOW_RECT?1.0:0.5-0.5*cos(2*PI*j/n);
        double a=-2*PI*j*bin/n,ci=cos(a),cq=sin(a);
        double xi=w*x[j].i/128.0,xq=w*x[j].q/128.0;
        re+=xi*ci-xq*cq;im+=xq*ci+xi*cq;sum+=w;
    }
    return (re*re+im*im)/(sum*sum);
}
static bool spectrum_sink(void *context,const sri_spectrum_result *r) {
    (void)context;witness_checksum=(witness_checksum^r->codes[r->peak_bin])*16777619u;return true;
}
static bool channel_sink(void *context,const sri_channel_result *r) {
    int16_t iq[2];sri_channel_iq16(r,iq,NULL);
    witness_checksum=(witness_checksum^(uint16_t)iq[0])*16777619u;
    witness_checksum=(witness_checksum^(uint16_t)iq[1])*16777619u;
    if(context) {
        demod_result *result=context;++result->outputs;
        if(!isfinite(r->i)||!isfinite(r->q)||!isfinite(r->envelope)||
           r->envelope<0||!isfinite(r->fm_hz)){result->finite=false;return false;}
        result->envelope_sum+=r->envelope;
        if(r->fm_valid) {
            float error=r->fm_hz-244.140625f;
            result->frequency_error_sum+=error;
            result->frequency_error_squares+=error*error;++result->valid_fm;
        }
    }
    return true;
}
static int compare64(const void *a,const void *b){uint64_t x=*(const uint64_t*)a,y=*(const uint64_t*)b;return x<y?-1:x>y?1:0;}
static int compare32(const void *a,const void *b){uint32_t x=*(const uint32_t*)a,y=*(const uint32_t*)b;return x<y?-1:x>y?1:0;}
static void add_timing(timing *t,int64_t start,uint32_t cycles,int core) {
    uint32_t after=esp_cpu_get_cycle_count();int after_core=esp_cpu_get_core_id();
    t->us[t->count++]=(uint64_t)(esp_timer_get_time()-start);
    if(core!=after_core)++t->migrations;
    else if(t->us[t->count-1]>=UINT64_C(1000000))++t->long_delays;
    else t->cycles[t->cycle_count++]=after-cycles;
}
static void print_timing(const char *kernel,unsigned n,unsigned channels,unsigned factor,
                         size_t workspace,timing *t) {
    qsort(t->us,t->count,sizeof(t->us[0]),compare64);
    qsort(t->cycles,t->cycle_count,sizeof(t->cycles[0]),compare32);
    uint64_t sum=0;for(unsigned k=0;k<t->count;++k)sum+=t->us[k];
    printf("SRI_BENCH {\"kind\":\"timing\",\"status\":\"OBSERVED\",\"source\":\"generated\",\"kernel\":\"%s\",\"fft_size\":%u,\"channels\":%u,\"decimation\":%u,\"repetitions\":%u,\"workspace_bytes\":%zu,\"sum_us\":%" PRIu64 ",\"p50_us\":%" PRIu64 ",\"p95_us\":%" PRIu64 ",\"p99_us\":%" PRIu64 ",\"max_us\":%" PRIu64 ",\"cycle_valid_repetitions\":%u,\"cycle_core_migrations\":%u,\"cycle_long_delays\":%u,\"warmup_repetitions\":0,\"p50_cycles\":%" PRIu32 ",\"p95_cycles\":%" PRIu32 ",\"max_cycles\":%" PRIu32 "}\n",
        kernel,n,channels,factor,t->count,workspace,sum,t->us[t->count/2],
        t->us[t->count*95/100],t->us[t->count*99/100],t->us[t->count-1],
        t->cycle_count,t->migrations,t->long_delays,t->cycle_count?t->cycles[t->cycle_count/2]:0,
        t->cycle_count?t->cycles[t->cycle_count*95/100]:0,t->cycle_count?t->cycles[t->cycle_count-1]:0);
}
static bool compression_boundaries(void) {
    unsigned comparisons=0,differences=0,maximum_delta=0,ideal_mismatches=0;
    const uint32_t special[]={0,UINT32_C(0x80000000),1,UINT32_C(0x007fffff),
        UINT32_C(0x00800000),UINT32_C(0x7f7fffff),UINT32_C(0x7f800000),
        UINT32_C(0xff800000),UINT32_C(0x7fc00001),UINT32_C(0xffc00001),UINT32_C(0xbf800000)};
    for(unsigned transition=0;transition<=255;++transition) {
        uint32_t center=0;
        if(transition) {
            double db=((double)transition-0.5)*104.0/255.0-100.0;
            float value=(float)pow(10.0,db/10.0);memcpy(&center,&value,sizeof(center));
        }
        unsigned count=transition?33u:(unsigned)(sizeof(special)/sizeof(special[0]));
        for(unsigned j=0;j<count;++j) {
            uint32_t bits=transition?center-16u+j:special[j];float value;memcpy(&value,&bits,sizeof(value));
            unsigned a=sri_power_code(value),b=sri_power_code_threshold(value),ideal=0;
            unsigned delta=a>b?a-b:b-a;if(delta>maximum_delta)maximum_delta=delta;
            if(delta)++differences;
            if(value>0) {
                if(isinf(value))ideal=255;
                else {
                    double code=(10.0*log10((double)value)+100.0)*(255.0/104.0);
                    ideal=code<=0?0u:code>=255?255u:(unsigned)floor(code+0.5);
                }
            }
            if(b!=ideal)++ideal_mismatches;
            ++comparisons;
        }
        if((transition&15u)==15u)vTaskDelay(1);
    }
    bool okay=maximum_delta<=1 && ideal_mismatches==0;
    printf("SRI_BENCH {\"kind\":\"power_compression_numerical\",\"status\":\"%s\",\"source\":\"generated-scalar-boundary-powers\",\"comparisons\":%u,\"reference_code_differences\":%u,\"maximum_reference_delta_codes\":%u,\"max_allowed_reference_delta_codes\":1,\"independent_quantizer_mismatches\":%u,\"threshold_table_bytes\":1020}\n",
        okay?"PASS":"FAIL",comparisons,differences,maximum_delta,ideal_mismatches);
    return okay;
}
static bool fft_size(unsigned n,sri_iq8 *input) {
    sri_spectrum_config portable={n,n,1,SRI_WINDOW_HANN,NULL,NULL};
    sri_spectrum_config optimized=portable;optimized.backend=sri_fft_esp;
    size_t portable_bytes=sri_spectrum_workspace_size(&portable),esp_bytes=sri_spectrum_workspace_size(&optimized);
    size_t free_before=heap_caps_get_free_size(HOT_CAPS);
    void *pw=heap_caps_aligned_alloc(16,portable_bytes,HOT_CAPS);
    void *ew=heap_caps_aligned_alloc(16,esp_bytes,HOT_CAPS);
    sri_spectrum *ps=heap_caps_calloc(1,sizeof(*ps),HOT_CAPS),*es=heap_caps_calloc(1,sizeof(*es),HOT_CAPS);
    if(!pw||!ew||!ps||!es) {
        printf("SRI_BENCH {\"kind\":\"fft\",\"status\":\"ALLOCATION_REFUSED\",\"fft_size\":%u,\"requested_workspace_bytes\":%zu,\"internal_free_before\":%zu}\n",n,portable_bytes+esp_bytes,free_before);
        free(pw);free(ew);free(ps);free(es);return false;
    }
    size_t free_allocated=heap_caps_get_free_size(HOT_CAPS);bool okay=true;
    double max_backend_error=0,max_dft_error=0;unsigned compared=0,dft_bins=0;
    for(unsigned w=0;w<2&&okay;++w)for(unsigned f=0;f<4&&okay;++f) {
        portable.window=optimized.window=(sri_window)w;
        if(!sri_spectrum_init(ps,&portable,pw,portable_bytes)||!sri_spectrum_init(es,&optimized,ew,esp_bytes)){okay=false;break;}
        fixture(input,n,f);sri_sample_meta m=metadata(0,n);
        if(sri_spectrum_feed(ps,&m,input,spectrum_sink,NULL)!=SRI_DSP_OK ||
           sri_spectrum_feed(es,&m,input,spectrum_sink,NULL)!=SRI_DSP_OK){okay=false;break;}
        for(unsigned k=0;k<n;++k) {
            double e=fabs((double)ps->sum[k]-es->sum[k]);if(e>max_backend_error)max_backend_error=e;
            if(!isfinite(ps->sum[k])||!isfinite(es->sum[k])||e>FFT_POWER_TOLERANCE){okay=false;}
            ++compared;
        }
        const unsigned bins[]={0,1,7,n/2,n-11,n-1};
        for(unsigned k=0;k<sizeof(bins)/sizeof(bins[0]);++k) {
            double ref=independent_dft(input,n,bins[k],(sri_window)w);
            double e=fmax(fabs(ref-ps->sum[bins[k]]),fabs(ref-es->sum[bins[k]]));
            if(e>max_dft_error)max_dft_error=e;
            if(!isfinite(ref)||e>FFT_POWER_TOLERANCE){okay=false;}
            ++dft_bins;
        }
        vTaskDelay(1);
    }
    printf("SRI_BENCH {\"kind\":\"fft_numerical\",\"status\":\"%s\",\"fft_size\":%u,\"full_backend_bin_comparisons\":%u,\"independent_dft_bins\":%u,\"max_backend_power_error\":%.12g,\"max_dft_power_error\":%.12g,\"max_allowed_abs_power_error\":%.12g,\"portable_workspace_bytes\":%zu,\"esp_workspace_bytes\":%zu,\"state_bytes_each\":%zu,\"internal_free_before\":%zu,\"internal_free_allocated\":%zu}\n",
        okay?"PASS":"FAIL",n,compared,dft_bins,max_backend_error,max_dft_error,FFT_POWER_TOLERANCE,portable_bytes,esp_bytes,sizeof(*ps),free_before,free_allocated);
    if(okay) {
        fixture(input,n,0);
        for(unsigned backend=0;backend<2&&okay;++backend) {
            timing t;memset(&t,0,sizeof(t));
            for(unsigned rep=0;rep<REPETITIONS;++rep) {
                float *data=backend?es->work:ps->work;
                for(unsigned k=0;k<n;++k){float scale=ps->window[k]/128.0f;data[2*k]=input[k].i*scale;data[2*k+1]=input[k].q*scale;}
                int core=esp_cpu_get_core_id();int64_t start=esp_timer_get_time();uint32_t cycles=esp_cpu_get_cycle_count();
                bool pass=backend?sri_fft_esp(NULL,data,n):sri_fft_portable_inplace(data,n,ps->twiddle);
                add_timing(&t,start,cycles,core);if(!pass){okay=false;break;}
                witness_checksum^=(uint32_t)fabsf(data[14]);if((rep&7u)==7u)vTaskDelay(1);
            }
            if(okay)print_timing(backend?"ESP-DSP-FFT-natural-order":"portable-cached-FFT-natural-order",n,0,0,backend?esp_bytes:portable_bytes,&t);
        }
    }
    if(okay) {
        sri_band_config band={0,n,0,0.99f};sri_band_measurement measured;
        timing t;memset(&t,0,sizeof(t));
        for(unsigned rep=0;rep<REPETITIONS;++rep) {
            int core=esp_cpu_get_core_id();int64_t start=esp_timer_get_time();uint32_t cycles=esp_cpu_get_cycle_count();
            bool pass=sri_band_measure(ps->sum,n,125000,&band,&measured);
            add_timing(&t,start,cycles,core);if(!pass){okay=false;break;}
            witness_checksum^=measured.peak_bin;if((rep&7u)==7u)vTaskDelay(1);
        }
        if(okay)print_timing("band-measurement-full-range",n,0,0,0,&t);
    }
    if(okay) {
        /* Both encoders see the same actual two-tone spectrum. Preparation,
         * FFT and the witness checksum are outside the compression interval. */
        portable.window=SRI_WINDOW_HANN;fixture(input,n,1);
        sri_sample_meta m=metadata(0,n);
        if(!sri_spectrum_init(ps,&portable,pw,portable_bytes)||
           sri_spectrum_feed(ps,&m,input,spectrum_sink,NULL)!=SRI_DSP_OK)okay=false;
    }
    if(okay) {
        timing t[2];memset(t,0,sizeof(t));
        for(unsigned rep=0;rep<REPETITIONS;++rep) {
            for(unsigned order=0;order<2;++order) {
                unsigned backend=(order+rep)&1u;uint8_t *codes=backend?es->codes:ps->codes;
                int core=esp_cpu_get_core_id();int64_t start=esp_timer_get_time();uint32_t cycles=esp_cpu_get_cycle_count();
                if(backend)for(unsigned k=0;k<n;++k)codes[k]=sri_power_code_threshold(ps->sum[k]);
                else for(unsigned k=0;k<n;++k)codes[k]=sri_power_code(ps->sum[k]);
                add_timing(&t[backend],start,cycles,core);
                for(unsigned k=0;k<n;++k)witness_checksum=(witness_checksum^codes[k])*16777619u;
            }
            if((rep&7u)==7u)vTaskDelay(1);
        }
        print_timing("power-compression-log10f-two-tone",n,0,0,n,&t[0]);
        print_timing("power-compression-threshold-binary32-two-tone",n,0,0,n,&t[1]);
    }
    free(pw);free(ew);free(ps);free(es);return okay;
}
static bool channels(sri_iq8 *input,unsigned channels_count,sri_channel_backend backend,
                      unsigned factor,bool demodulate) {
    unsigned stages=factor==8?1u:factor==64?3u:2u;
    sri_channel *single=NULL;sri_multistage *multi=NULL;void *workspace[4]={NULL,NULL,NULL,NULL};
    size_t total_bytes=0;bool okay=true;
    if(stages==1)single=heap_caps_calloc(channels_count,sizeof(*single),HOT_CAPS);
    else multi=heap_caps_calloc(channels_count,sizeof(*multi),HOT_CAPS);
    if((stages==1&&!single)||(stages!=1&&!multi))okay=false;
    for(unsigned k=0;k<channels_count&&okay;++k) {
        float center=demodulate?9765.625f:10000.0f+5000.0f*(float)k;
        sri_channel_config c={125000,center,8,129,0,backend,demodulate};
        sri_multistage_config m={125000,c.center_hz,2,{4,4,0},{33,65,0},{0,0,0},backend,demodulate};
        if(factor==32){m.decimation[1]=8;m.taps[1]=129;}
        if(factor==64){m.stages=3;m.decimation[2]=4;m.taps[1]=33;m.taps[2]=65;}
        size_t bytes=stages==1?sri_channel_workspace_size(&c):sri_multistage_workspace_size(&m);
        workspace[k]=heap_caps_aligned_alloc(16,bytes,HOT_CAPS);total_bytes+=bytes;
        if(!workspace[k]||(stages==1?!sri_channel_init(&single[k],&c,workspace[k],bytes):!sri_multistage_init(&multi[k],&m,workspace[k],bytes)))okay=false;
    }
    if(!okay)printf("SRI_BENCH {\"kind\":\"channel\",\"status\":\"ALLOCATION_REFUSED\",\"channels\":%u,\"stages\":%u,\"requested_workspace_bytes\":%zu}\n",channels_count,stages,total_bytes);
    else {
        timing t;memset(&t,0,sizeof(t));fixture(input,512,1);
        demod_result checked;memset(&checked,0,sizeof(checked));checked.finite=true;
        if(demodulate)for(unsigned k=0;k<512;++k) {
            double angle=2*PI*41*k/512;
            input[k]=(sri_iq8){quantize(89*cos(angle)),quantize(89*sin(angle))};
        }
        for(unsigned rep=0;rep<REPETITIONS&&okay;++rep) {
            sri_sample_meta m=metadata((uint64_t)rep*512,512);
            int core=esp_cpu_get_core_id();int64_t start=esp_timer_get_time();uint32_t cycles=esp_cpu_get_cycle_count();
            for(unsigned k=0;k<channels_count;++k) {
                void *sink_context=demodulate?&checked:NULL;
                sri_dsp_status result=stages==1?sri_channel_feed(&single[k],&m,input,channel_sink,sink_context):sri_multistage_feed(&multi[k],&m,input,channel_sink,sink_context);
                if(result!=SRI_DSP_OK)okay=false;
            }
            add_timing(&t,start,cycles,core);if((rep&3u)==3u)vTaskDelay(1);
        }
        const char *names[2][4]={{"channel-F32-512-inputs","channel-Q15-512-inputs","channel-F32-symmetric-512-inputs","channel-Q15-symmetric-512-inputs"},{"cascade-F32-512-inputs","cascade-Q15-512-inputs","cascade-F32-symmetric-512-inputs","cascade-Q15-symmetric-512-inputs"}};
        const char *demod_names[4]={"AMFM-F32-checked-sink-512-inputs","AMFM-Q15-checked-sink-512-inputs","AMFM-F32-symmetric-checked-sink-512-inputs","AMFM-Q15-symmetric-checked-sink-512-inputs"};
        if(okay)print_timing(demodulate?demod_names[(unsigned)backend]:names[stages==1?0:1][(unsigned)backend],0,channels_count,factor,total_bytes,&t);
        if(demodulate) {
            float mean_error=checked.valid_fm?checked.frequency_error_sum/(float)checked.valid_fm:0;
            float rms_error=checked.valid_fm?sqrtf(checked.frequency_error_squares/(float)checked.valid_fm):0;
            float envelope=checked.outputs?checked.envelope_sum/(float)checked.outputs:0;
            bool pass=checked.finite&&checked.valid_fm>100u&&fabsf(mean_error)<1.0f&&
                rms_error<5.0f&&fabsf(envelope-89.0f/128.0f)<0.01f;
            if(!pass)okay=false;
            printf("SRI_BENCH {\"kind\":\"amfm_numerical\",\"status\":\"%s\",\"source\":\"generated-periodic-IQ8-tone\",\"backend\":%u,\"decimation\":%u,\"outputs\":%u,\"valid_fm\":%u,\"expected_offset_hz\":244.140625,\"mean_frequency_error_hz\":%.9g,\"rms_frequency_error_hz\":%.9g,\"mean_envelope\":%.9g,\"max_allowed_mean_error_hz\":1,\"max_allowed_rms_error_hz\":5,\"max_allowed_mean_envelope_error\":0.01,\"rf_calibration\":false}\n",
                pass?"PASS":"FAIL",(unsigned)backend,factor,checked.outputs,checked.valid_fm,
                (double)mean_error,(double)rms_error,(double)envelope);
        }
    }
    for(unsigned k=0;k<4;++k){free(workspace[k]);}
    free(single);free(multi);return okay;
}
bool sri_dsp_benchmark_run(void) {
    size_t initial_internal=heap_caps_get_free_size(HOT_CAPS),initial_psram=heap_caps_get_free_size(COLD_CAPS);
    bool local_minimum=heap_caps_monitor_local_minimum_free_size_start()==ESP_OK;
    bool owns_dsp=sri_fft_esp_init(SRI_FFT_MAX);
    bool okay=owns_dsp;
    size_t dsp_internal=heap_caps_get_free_size(HOT_CAPS),dsp_psram=heap_caps_get_free_size(COLD_CAPS);
    sri_iq8 *input=heap_caps_aligned_alloc(16,SRI_FFT_MAX*sizeof(sri_iq8),HOT_CAPS);
    if(!okay||!input)printf("SRI_BENCH {\"kind\":\"admission\",\"status\":\"%s\",\"initial_internal_free\":%zu,\"initial_psram_free\":%zu}\n",!okay?"ESP_DSP_INIT_REFUSED":"INPUT_ALLOCATION_REFUSED",initial_internal,initial_psram);
    if(okay&&input) {
        if(!compression_boundaries())okay=false;
        for(unsigned n=SRI_FFT_MIN;n<=SRI_FFT_MAX;n*=2)if(!fft_size(n,input))okay=false;
        for(unsigned factor=8;factor<=64;factor*=2)for(unsigned backend=0;backend<4;++backend) {
            if(!channels(input,1,(sri_channel_backend)backend,factor,false))okay=false;
            if(!channels(input,4,(sri_channel_backend)backend,factor,false))okay=false;
            vTaskDelay(1);
        }
        for(unsigned factor=16;factor<=32;factor*=2)for(unsigned backend=0;backend<4;++backend) {
            if(!channels(input,1,(sri_channel_backend)backend,factor,true))okay=false;
            vTaskDelay(1);
        }
    } else okay=false;
    size_t min_internal=heap_caps_get_minimum_free_size(HOT_CAPS),min_psram=heap_caps_get_minimum_free_size(COLD_CAPS);
    free(input);if(owns_dsp)sri_fft_esp_deinit();
    printf("SRI_BENCH {\"kind\":\"summary\",\"status\":\"%s\",\"source\":\"generated\",\"radio_enabled\":false,\"fft_max\":%u,\"initial_internal_free\":%zu,\"initial_psram_free\":%zu,\"after_dsp_init_internal_free\":%zu,\"after_dsp_init_psram_free\":%zu,\"minimum_internal_free\":%zu,\"minimum_psram_free\":%zu,\"minimum_scope\":\"%s\",\"final_internal_free\":%zu,\"final_psram_free\":%zu,\"checksum\":%" PRIu32 "}\n",
        okay?"PASS":"FAIL",SRI_FFT_MAX,initial_internal,initial_psram,dsp_internal,dsp_psram,min_internal,min_psram,local_minimum?"this-finite-benchmark":"global-since-boot",heap_caps_get_free_size(HOT_CAPS),heap_caps_get_free_size(COLD_CAPS),witness_checksum);
    if(local_minimum)heap_caps_monitor_local_minimum_free_size_stop();
    return okay;
}
