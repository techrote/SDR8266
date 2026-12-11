#include "sri_measurements.h"
#include "sri_dsp.h"
#include <math.h>
#include <string.h>

typedef struct {float sum,correction;} compensated_sum;
static void accumulate(compensated_sum *s,float value) {
    float y=value-s->correction,t=s->sum+y;
    s->correction=(t-s->sum)-y;s->sum=t;
}
static bool valid_geometry(unsigned n,uint32_t rate) {
    return sri_fft_valid_size(n) && rate>0 && rate<=1000000u;
}
bool sri_band_region_hz(unsigned n,uint32_t rate,float low,float high,
                         unsigned *first,unsigned *count) {
    if(first)*first=0;
    if(count)*count=0;
    if(!first||!count||!valid_geometry(n,rate)||!isfinite(low)||!isfinite(high)||
       low>=high||(double)low<-(double)rate/2||(double)high>(double)rate/2)return false;
    double a=ceil((double)low*n/rate+(double)n/2);
    double b=ceil((double)high*n/rate+(double)n/2);
    if(a<0||b>(double)n||a>=b)return false;
    *first=(unsigned)a;*count=(unsigned)(b-a);return true;
}
bool sri_band_measure(const float *power,unsigned n,uint32_t rate,
                        const sri_band_config *c,sri_band_measurement *out) {
    if(!out)return false;
    memset(out,0,sizeof(*out));
    if(!power||!c||!valid_geometry(n,rate)||c->first_shifted_bin>=n||
       !c->bin_count||c->bin_count>n-c->first_shifted_bin||
       !isfinite(c->noise_floor_power)||c->noise_floor_power<0||
       !isfinite(c->occupied_fraction)||c->occupied_fraction<=0||c->occupied_fraction>1)return false;
    sri_band_measurement value;memset(&value,0,sizeof(value));
    value.selected_bins=c->bin_count;value.bin_width_hz=(float)rate/(float)n;
    unsigned end=c->first_shifted_bin+c->bin_count;
    value.peak_shifted_bin=c->first_shifted_bin;
    value.peak_bin=c->first_shifted_bin^(n/2u);
    compensated_sum raw={0,0},excess={0,0},moment={0,0};
    /* Region-centered moments keep magnitude smaller without a division per
     * bin. A second pass computes variance about the measured centroid. */
    float anchor=0.5f*(float)(c->first_shifted_bin+end-1u);
    for(unsigned j=c->first_shifted_bin;j<end;++j) {
        unsigned k=j^(n/2u);float p=power[k];
        if(!isfinite(p)||p<0)return false;
        accumulate(&raw,p);
        if(p>value.peak_power){value.peak_power=p;value.peak_bin=k;value.peak_shifted_bin=j;}
        /* Both operands are finite/nonnegative here. This conditional retains
         * positive excess exactly without a per-bin libm maximum call. */
        float w=p>c->noise_floor_power?p-c->noise_floor_power:0.0f;
        accumulate(&excess,w);accumulate(&moment,w*((float)j-anchor));
    }
    if(!isfinite(raw.sum)||!isfinite(excess.sum)||!isfinite(moment.sum))return false;
    value.band_power=raw.sum;value.excess_power=excess.sum;
    value.peak_hz=((float)value.peak_shifted_bin-(float)n/2)*value.bin_width_hz;
    if(excess.sum<=0){*out=value;return true;}
    value.signal_present=true;
    float centroid=anchor+moment.sum/excess.sum;
    value.centroid_hz=(centroid-(float)n/2)*value.bin_width_hz;
    float low=0.5f*(1.0f-c->occupied_fraction)*excess.sum;
    float high=0.5f*(1.0f+c->occupied_fraction)*excess.sum;
    bool complete_support=c->occupied_fraction==1.0f;
    bool have_low=false,have_high=false;
    compensated_sum cumulative={0,0},variance={0,0};
    for(unsigned j=c->first_shifted_bin;j<end;++j) {
        float p=power[j^(n/2u)];
        float w=p>c->noise_floor_power?p-c->noise_floor_power:0.0f;
        if(w<=0)continue;
        float delta=(float)j-centroid;
        accumulate(&variance,w*delta*delta);accumulate(&cumulative,w);
        if(!have_low&&(complete_support||cumulative.sum>=low)){
            value.occupied_first_shifted_bin=j;have_low=true;
        }
        /* At 100%, even a positive tail below the accumulator's ULP belongs
         * to the interval. Quantiles of a rounded sum would lose that tail. */
        if(complete_support||(!have_high&&cumulative.sum>=high)){
            value.occupied_last_shifted_bin=j;have_high=true;
        }
    }
    if(!have_low||!have_high||!isfinite(variance.sum)||variance.sum<0)return false;
    value.rms_spread_hz=sqrtf(variance.sum/excess.sum)*value.bin_width_hz;
    value.occupied_low_hz=((float)value.occupied_first_shifted_bin-(float)n/2)*value.bin_width_hz;
    value.occupied_high_hz=((float)value.occupied_last_shifted_bin-(float)n/2)*value.bin_width_hz;
    value.occupied_width_hz=(float)(value.occupied_last_shifted_bin-value.occupied_first_shifted_bin+1u)*value.bin_width_hz;
    value.spans_nyquist_seam=value.occupied_first_shifted_bin==0 &&
        value.occupied_last_shifted_bin==n-1u;
    if(!isfinite(value.centroid_hz)||!isfinite(value.rms_spread_hz))return false;
    *out=value;return true;
}
