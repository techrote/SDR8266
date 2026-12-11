/* Independent double logarithm and monotone IEEE-bit populations. This test
 * never includes the production threshold table or regenerates its values. */
#include "sri_dsp.h"
#include <float.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdalign.h>
#define CHECK(c) do{if(!(c)){fprintf(stderr,"FAIL %s:%d: %s\n",__FILE__,__LINE__,#c);exit(1);}}while(0)
#define POPULATION 1048576u
static unsigned comparisons,different_reference_codes,maximum_reference_delta;
static unsigned stream_rows,stream_bins;
static float from_bits(uint32_t bits){float value;memcpy(&value,&bits,sizeof(value));return value;}
static uint32_t to_bits(float value){uint32_t bits;memcpy(&bits,&value,sizeof(bits));return bits;}
static unsigned independent_code(float power) {
    if(!(power>0))return 0;
    if(isinf(power))return 255;
    double code=(10.0*log10((double)power)+100.0)*(255.0/104.0);
    if(code<=0)return 0;
    if(code>=255)return 255;
    return (unsigned)floor(code+0.5);
}
static unsigned check_value(float power) {
    unsigned fast=sri_power_code_threshold(power),reference=sri_power_code(power);
    unsigned delta=fast>reference?fast-reference:reference-fast;
    if(delta)++different_reference_codes;
    if(delta>maximum_reference_delta)maximum_reference_delta=delta;
    CHECK(delta<=1 && fast==independent_code(power));++comparisons;return fast;
}
static void boundaries(void) {
    const uint32_t special[]={0,UINT32_C(0x80000000),1,UINT32_C(0x007fffff),
        UINT32_C(0x00800000),UINT32_C(0x7f7fffff),UINT32_C(0x7f800000),
        UINT32_C(0xff800000),UINT32_C(0x7fc00001),UINT32_C(0xffc00001),UINT32_C(0xbf800000)};
    for(unsigned k=0;k<sizeof(special)/sizeof(special[0]);++k)(void)check_value(from_bits(special[k]));
    for(unsigned code=1;code<=255;++code) {
        double db=((double)code-0.5)*104.0/255.0-100.0;
        uint32_t center=to_bits((float)pow(10.0,db/10.0));
        unsigned previous=0;
        for(unsigned offset=0;offset<33;++offset) {
            unsigned value=check_value(from_bits(center-16u+offset));
            CHECK(value>=previous);previous=value;
        }
    }
}
static void holdouts(void) {
    uint32_t state=UINT32_C(0x002ca6b7);
    for(unsigned k=0;k<POPULATION;++k) {
        state^=state<<13;state^=state>>17;state^=state<<5;
        (void)check_value(from_bits(state));
    }
    unsigned previous=0;
    for(unsigned k=0;k<=POPULATION;++k) {
        uint32_t bits=(uint32_t)((UINT64_C(0x7f7fffff)*k)/POPULATION);
        unsigned value=check_value(from_bits(bits));CHECK(value>=previous);previous=value;
    }
}
typedef struct {
    uint64_t first,end,sequence;
    unsigned n;float power[SRI_FFT_MAX];uint8_t codes[SRI_FFT_MAX];
} saved_row;
typedef struct {saved_row rows[16];unsigned saved,checked;bool reference;} stream_context;
static stream_context context;
static alignas(16) unsigned char workspace[2][23*SRI_FFT_MAX];
static sri_iq8 samples[8192];
static bool sink(void *opaque,const sri_spectrum_result *r) {
    stream_context *s=opaque;
    if(s->reference) {
        CHECK(s->saved<16);saved_row *row=&s->rows[s->saved++];row->n=r->fft_size;
        row->first=r->meta.first_index;row->end=r->end_index;row->sequence=r->sequence;
        memcpy(row->power,r->power,r->fft_size*sizeof(float));memcpy(row->codes,r->codes,r->fft_size);
    } else {
        CHECK(s->checked<s->saved);const saved_row *row=&s->rows[s->checked++];
        CHECK(row->n==r->fft_size && row->first==r->meta.first_index &&
            row->end==r->end_index && row->sequence==r->sequence);
        CHECK(memcmp(row->power,r->power,r->fft_size*sizeof(float))==0);
        for(unsigned k=0;k<r->fft_size;++k) {
            int delta=(int)row->codes[k]-(int)r->codes[k];CHECK(delta>=-1 && delta<=1);
            CHECK(r->codes[k]==sri_power_code_threshold(r->power[k]));++stream_bins;
        }
        ++stream_rows;
    }
    return true;
}
static void streamed_spectra(void) {
    for(unsigned k=0;k<8192;++k) {
        double a=6.2831853071795864769*47*k/1024,b=6.2831853071795864769*81.25*k/1024;
        samples[k]=(sri_iq8){(int8_t)lround(80*cos(a)+14*cos(b)),(int8_t)lround(80*sin(a)+14*sin(b))};
    }
    CHECK(!sri_spectrum_set_power_backend(NULL,SRI_POWER_THRESHOLDS));
    for(unsigned n=64;n<=SRI_FFT_MAX;n*=2) {
        sri_spectrum_config config={n,n/2u,2,SRI_WINDOW_HANN,NULL,NULL};sri_spectrum state[2];
        memset(state,0,sizeof(state));CHECK(!sri_spectrum_set_power_backend(&state[0],SRI_POWER_THRESHOLDS));
        for(unsigned backend=0;backend<2;++backend) {
            CHECK(sri_spectrum_init(&state[backend],&config,workspace[backend],sizeof(workspace[backend])));
            CHECK(state[backend].power_backend==SRI_POWER_LOG10);
            CHECK(!sri_spectrum_set_power_backend(&state[backend],(sri_power_backend)7));
            CHECK(sri_spectrum_set_power_backend(&state[backend],(sri_power_backend)backend));
        }
        unsigned offset=0,part=0;const unsigned parts[]={1,31,257,13,512,63,7};
        while(offset<8192) {
            unsigned count=parts[part++%7];if(count>8192-offset)count=8192-offset;
            sri_sample_meta m;memset(&m,0,sizeof(m));m.first_index=offset;m.count=(uint16_t)count;
            m.sample_rate_hz=125000;m.generation=m.epoch=1;m.flags=SRI_FLAG_SYNTHETIC;
            context.saved=context.checked=0;context.reference=true;
            CHECK(sri_spectrum_feed(&state[0],&m,samples+offset,sink,&context)==SRI_DSP_OK);
            context.reference=false;
            CHECK(sri_spectrum_feed(&state[1],&m,samples+offset,sink,&context)==SRI_DSP_OK);
            CHECK(context.checked==context.saved);
            CHECK(!sri_spectrum_set_power_backend(&state[0],SRI_POWER_THRESHOLDS));
            CHECK(!sri_spectrum_set_power_backend(&state[1],SRI_POWER_LOG10));
            CHECK(state[0].power_backend==SRI_POWER_LOG10 && state[1].power_backend==SRI_POWER_THRESHOLDS);
            offset+=count;
        }
        sri_spectrum_reset(&state[1]);CHECK(state[1].power_backend==SRI_POWER_THRESHOLDS);
        CHECK(sri_spectrum_set_power_backend(&state[1],SRI_POWER_LOG10));
    }
}
int main(void) {
    boundaries();holdouts();streamed_spectra();
    printf("{\"status\":\"PASS\",\"evidence_kind\":\"native-power-compression-boundaries-and-holdouts\",\"target_execution\":false,\"scalar_comparisons\":%u,\"reference_code_differences\":%u,\"maximum_reference_delta_codes\":%u,\"independent_double_quantizer_mismatches\":0,\"stream_rows\":%u,\"stream_bins\":%u,\"power_arrays_bit_identical\":true,\"threshold_table_bytes\":1020}\n",comparisons,different_reference_codes,maximum_reference_delta,stream_rows,stream_bins);
    return 0;
}
