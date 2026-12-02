#include "spectral.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
static lab_iq samples[512];
static float work[1024],power[512],first[512];
static lab_spectral avg;
static uint8_t codes[512];
int main(void){
    double maxerr=0;unsigned long comparisons=0;
    for(unsigned n=128;n<=512;n*=4){
        for(unsigned w=0;w<2;w++){
            assert(lab_spectral_init(&avg,n));
            for(unsigned f=0;f<LAB_FIXTURES;f++){
                assert(lab_fixture(samples,n,f));
                assert(lab_fft_select(samples,n,work,power,(lab_window_kind)w));
                for(unsigned k=0;k<n;k++){
                    double ref=lab_dft_bin(samples,n,k,(lab_window_kind)w);
                    double err=fabs(ref-power[k]);assert(isfinite(ref)&&err<LAB_POWER_TOL);
                    if(err>maxerr)maxerr=err;
                    comparisons++;
                }
                if(f==0)memcpy(first,power,n*sizeof(float));
                assert(lab_spectral_add(&avg,power));
                if(f==1)for(unsigned k=0;k<n;k++)assert(fabs(avg.mean[k]-(first[k]+power[k])/2.0)<LAB_POWER_TOL);
                if(f==2||f==6){
                    unsigned peak=0;for(unsigned k=1;k<n;k++)if(power[k]>power[peak])peak=k;
                    assert(peak==(f==2?17:n-11));
                }
            }
            unsigned peak;double band;
            assert(lab_spectral_summary(&avg,0,n/8,&peak,&band,codes));
            assert(avg.windows==LAB_FIXTURES&&peak<n&&isfinite(band)&&band>=0);
            power[0]=NAN;assert(!lab_spectral_add(&avg,power)&&avg.windows==LAB_FIXTURES);
            assert(!lab_spectral_summary(&avg,n,0,&peak,&band,codes));
            assert(!lab_compare_power(power,first,n,&maxerr));
        }
    }
    assert(!lab_fixture(samples,127,0)&&!lab_fixture(samples,128,LAB_FIXTURES));
    assert(!lab_fft_select(samples,128,work,power,(lab_window_kind)2));
    assert(lab_quant_power(0)==0&&lab_quant_power(100)==255&&lab_quant_power(1)==245);
    printf("PASS spectral fixtures: %lu full-bin direct DFT comparisons, max abs error %.9g\n",comparisons,maxerr);
    return 0;
}
