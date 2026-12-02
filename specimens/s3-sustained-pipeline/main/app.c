/* Radio-disabled synthetic specimen. No Wi-Fi, PHY, RF commands or flashing. */
#include "pipeline.h"
#include "spectral.h"
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include <inttypes.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#if LAB_MODE==3 || LAB_MODE==4
#include "dsps_fft2r.h"
#endif
#define PI 3.14159265358979323846
#define BLOCKS 256
static lab_block input;
static lab_decimator decim;
static lab_trigger trigger;

#if LAB_MODE==3 || LAB_MODE==4
static float work[1024], powers[512];
static float dsp_work[1024] __attribute__((aligned(16)));
static float dsp_powers[512];
static lab_spectral avg;
static uint8_t compact[512];
static lab_iq fixture[512];
static uint64_t portable_us,dsp_us,compact_rows,compact_bytes;
static unsigned fixture_bins;
static double fixture_error;
static uint32_t compact_checksum;
#endif
static uint64_t energy, processing_us, copy_us, output_pairs, processed;
static unsigned windows, max_q15;
static double max_dsp_err;
static lab_iq preview[LAB_BLOCK];
static unsigned preview_count;
static uint64_t preview_first;
static bool failed;
static unsigned fft_n(void) {return LAB_MODE==3?128:512;}
#if LAB_MODE==3 || LAB_MODE==4
static bool esp_fft(const lab_iq *x,unsigned n,lab_window_kind kind) {
    float norm=lab_window_select(x,n,dsp_work,kind);
    if(!norm||dsps_fft2r_fc32(dsp_work,(int)n)!=ESP_OK||
       dsps_bit_rev2r_fc32(dsp_work,(int)n)!=ESP_OK)return false;
    lab_power(dsp_work,n,norm,dsp_powers);return true;
}
static bool qualify_fixtures(unsigned n){
    for(unsigned w=0;w<2;w++)for(unsigned f=0;f<LAB_FIXTURES;f++){
        if(!lab_fixture(fixture,n,f)||!lab_fft_select(fixture,n,work,powers,(lab_window_kind)w)||
           !esp_fft(fixture,n,(lab_window_kind)w)||!lab_compare_power(powers,dsp_powers,n,&fixture_error))return false;
        unsigned bins[]={0,7,17,29,n/2,n-11,n-1};
        for(unsigned i=0;i<sizeof(bins)/sizeof(bins[0]);i++){
            unsigned k=bins[i];
            double ref=lab_dft_bin(fixture,n,k,(lab_window_kind)w);
            double e=fabs(ref-dsp_powers[k]);
            if(!isfinite(ref)||e>LAB_POWER_TOL)return false;
            if(e>fixture_error)fixture_error=e;
            fixture_bins++;
        }
    }
    return true;
}
#endif
static void process(const lab_block *b) {
    if (LAB_MODE!=0) {
        int64_t start=esp_timer_get_time();
        if (LAB_MODE==3||LAB_MODE==4) {
#if LAB_MODE==3 || LAB_MODE==4
            unsigned n=fft_n();
            for(unsigned off=0;off<LAB_BLOCK;off+=n) {
                int64_t t=esp_timer_get_time();
                if(!lab_fft(b->x+off,n,work,powers)){failed=true;return;}
                portable_us+=(uint64_t)(esp_timer_get_time()-t);
                t=esp_timer_get_time();
                if(!esp_fft(b->x+off,n,LAB_HANN)){failed=true;return;}
                dsp_us+=(uint64_t)(esp_timer_get_time()-t);
                if(!lab_compare_power(powers,dsp_powers,n,&max_dsp_err)||
                   !lab_spectral_add(&avg,dsp_powers)){failed=true;return;}
                windows++;
            }
            if((b->first/LAB_BLOCK+1)%4==0){
                unsigned peak;double band;
                if(!lab_spectral_summary(&avg,0,n/8,&peak,&band,compact)){failed=true;return;}
                compact_rows++;compact_bytes+=n;
                for(unsigned k=0;k<n;k++)compact_checksum=(compact_checksum^compact[k])*16777619u;
            }
#endif
        } else if (LAB_MODE==5) {
            if(b->first!=processed)lab_decim_reset(&decim);
            preview_count=0;
            for(unsigned k=0;k<LAB_BLOCK;k++){
                lab_iq a,c;
                if(lab_decim_feed(&decim,b->x[k],&a,&c)){
                    unsigned e=(unsigned)abs(a.i-c.i),f=(unsigned)abs(a.q-c.q);
                    if(f>e)e=f;
                    if(e>max_q15)max_q15=e;
                    if(!preview_count)preview_first=b->first+k;
                    preview[preview_count++]=c; output_pairs++;
                }
            }
        } else if (LAB_MODE==6) {
            for(unsigned k=0;k<LAB_BLOCK;k++)lab_trigger_feed(&trigger,b->first+k,b->x[k]);
        } else if (LAB_MODE==7) {
            for(unsigned k=0;k<LAB_BLOCK;k++)energy+=(uint64_t)((int)b->x[k].i*b->x[k].i+(int)b->x[k].q*b->x[k].q);
        } else {
            memcpy(preview,b->x,sizeof(b->x));preview_count=LAB_BLOCK;preview_first=b->first;output_pairs+=LAB_BLOCK;
        }
        processing_us+=(uint64_t)(esp_timer_get_time()-start);
    } else {
        memcpy(preview,b->x,sizeof(b->x));preview_count=LAB_BLOCK;preview_first=b->first;output_pairs+=LAB_BLOCK;
    }
    processed=b->first+LAB_BLOCK;
}
void app_main(void) {
    const unsigned capacity=LAB_MODE==2?8:2;
    lab_block *slots[LAB_SLOTS]={0}; lab_queue queue;
    unsigned internal=0,psram=0;
    size_t before_int=heap_caps_get_free_size(MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT);
    size_t before_ext=heap_caps_get_free_size(MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    for(unsigned j=0;j<capacity;j++){
        bool ext=LAB_MODE==2&&j>=2;
        slots[j]=heap_caps_malloc(sizeof(lab_block),(ext?MALLOC_CAP_SPIRAM:MALLOC_CAP_INTERNAL)|MALLOC_CAP_8BIT);
        if(!slots[j]){failed=true;break;}
        if(ext)psram+=sizeof(lab_block);else internal+=sizeof(lab_block);
    }
    if(failed||!lab_queue_init(&queue,slots,capacity)){printf("S3LAB {\"status\":\"ALLOCATION_REFUSED\",\"profile\":\"%s\"}\n",LAB_PROFILE);goto cleanup;}
    if(!lab_decim_init(&decim,4)||!lab_trigger_init(&trigger,100,1000)){printf("S3LAB {\"status\":\"INIT_REFUSED\",\"profile\":\"%s\"}\n",LAB_PROFILE);goto cleanup;}
#if LAB_MODE==3 || LAB_MODE==4
    if(dsps_fft2r_init_fc32(NULL,(int)fft_n())!=ESP_OK){printf("S3LAB {\"status\":\"DSP_INIT_REFUSED\",\"profile\":\"%s\"}\n",LAB_PROFILE);goto cleanup;}
#endif
#if LAB_MODE==3 || LAB_MODE==4
    if(!lab_spectral_init(&avg,fft_n())||!qualify_fixtures(fft_n())){
        printf("S3LAB {\"status\":\"DSP_FIXTURE_FAIL\",\"profile\":\"%s\"}\n",LAB_PROFILE);
        dsps_fft2r_deinit_fc32();goto cleanup;
    }
#endif
    int64_t total_start=esp_timer_get_time();
    for(unsigned j=0;j<BLOCKS&&!failed;j++){
        input.first=(uint64_t)j*LAB_BLOCK;
        for(unsigned k=0;k<LAB_BLOCK;k++){
            uint64_t n=input.first+k; double a=2*PI*17*(n%512)/512;
            int amp=LAB_MODE==6?(n>=2048&&n<2200?80:0):80;
            input.x[k]=(lab_iq){(int8_t)lround(amp*cos(a)),(int8_t)lround(amp*sin(a))};
        }
        int64_t t=LAB_MODE?esp_timer_get_time():0;
        lab_offer(&queue,&input);
        if(LAB_MODE)copy_us+=(uint64_t)(esp_timer_get_time()-t);
        if(LAB_MODE!=2||j%4==3){
            const lab_block *b;
            while((b=lab_peek(&queue))){process(b);lab_release(&queue);if(failed)break;}
        }
    }
    uint64_t total_us=(uint64_t)(esp_timer_get_time()-total_start);
    unsigned peak=0;double band=0;
#if LAB_MODE==3 || LAB_MODE==4
    if(!lab_spectral_summary(&avg,0,fft_n()/8,&peak,&band,compact))failed=true;
#endif
    if(LAB_MODE==6&&trigger.complete){output_pairs=trigger.retained;preview_count=trigger.retained;preview_first=trigger.first;memcpy(preview,trigger.event,preview_count*sizeof(lab_iq));}
    if(max_dsp_err>0.00001f||max_q15>1||queue.offered!=queue.released+queue.dropped+queue.used||queue.dropped||queue.used||(LAB_MODE==6&&!trigger.complete))failed=true;
    printf("S3LAB {\"status\":\"%s\",\"profile\":\"%s\",\"source\":\"synthetic\",\"sample_rate_nominal\":125000,\"offered_blocks\":%" PRIu64 ",\"released_blocks\":%" PRIu64 ",\"dropped_blocks\":%" PRIu64 ",\"pending_blocks\":%u,\"high_water_blocks\":%u,\"copied_bytes\":%" PRIu64 ",\"internal_queue_bytes\":%u,\"psram_queue_bytes\":%u,\"initial_internal_free\":%zu,\"initial_psram_free\":%zu,\"processing_us\":%" PRIu64 ",\"copy_us\":%" PRIu64 ",\"wall_us_including_generation\":%" PRIu64 ",\"timing_enabled\":%s,\"output_pairs\":%" PRIu64 ",\"windows\":%u,\"fft_n\":%u,\"peak_bin\":%u,\"band_power\":%.9g,\"max_esp_dsp_error\":%.9g,\"max_q15_code_delta\":%u,\"energy_code_squared\":%" PRIu64 ",\"trigger_index\":%" PRIu64 "}\n",
        failed?"FAIL":"PASS",LAB_PROFILE,queue.offered,queue.released,queue.dropped,queue.used,queue.high,queue.copied_bytes,internal,psram,before_int,before_ext,processing_us,copy_us,total_us,LAB_MODE?"true":"false",output_pairs,windows,windows?fft_n():0,peak,(double)band,(double)max_dsp_err,max_q15,energy,trigger.trigger);
#if LAB_MODE==3 || LAB_MODE==4
    if(windows){
        printf("S3ROW [");for(unsigned k=0;k<fft_n();k++)printf("%s%.9g",k?",":"",(double)avg.mean[k]);printf("]\n");
        printf("S3DSP {\"fixture_selected_dft_bins\":%u,\"fixture_max_abs_error\":%.9g,\"portable_us\":%" PRIu64 ",\"esp_dsp_us\":%" PRIu64 ",\"resident_state_bytes\":%zu,\"fft_scratch_bytes\":%zu,\"compact_rows_computed\":%" PRIu64 ",\"compact_payload_bytes_computed\":%" PRIu64 ",\"compact_checksum\":%" PRIu32 "}\n",fixture_bins,fixture_error,portable_us,dsp_us,sizeof(avg),sizeof(work)+sizeof(powers)+sizeof(dsp_work)+sizeof(dsp_powers),compact_rows,compact_bytes,compact_checksum);
        printf("S3COMPACT {\"encoding\":\"db-u8-minus100-plus4\",\"hex\":\"");
        for(unsigned k=0;k<fft_n();k++)printf("%02x",(unsigned)compact[k]);
        printf("\"}\n");
    }
#endif
    if(preview_count){printf("S3DATA {\"first_input_index\":%" PRIu64 ",\"stride\":%u,\"pairs\":%u,\"iq8_hex\":\"",preview_first,LAB_MODE==5?4:1,preview_count);
        for(unsigned k=0;k<preview_count;k++)printf("%02x%02x",(unsigned)(uint8_t)preview[k].i,(unsigned)(uint8_t)preview[k].q);
        printf("\"}\n");}
#if LAB_MODE==3 || LAB_MODE==4
    dsps_fft2r_deinit_fc32();
#endif
cleanup:
    for(unsigned j=0;j<capacity;j++)free(slots[j]);
}
