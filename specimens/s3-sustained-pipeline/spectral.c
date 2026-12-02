#include "spectral.h"
#include <math.h>
#include <string.h>
#define PI 3.14159265358979323846
bool lab_spectral_init(lab_spectral *s,unsigned n) {
    if(!s)return false;
    memset(s,0,sizeof(*s));
    if(!lab_valid_fft(n))return false;
    s->n=n;return true;
}
bool lab_spectral_add(lab_spectral *s,const float *power) {
    if(!s||!power||!lab_valid_fft(s->n)||s->windows==UINT64_MAX)return false;
    for(unsigned k=0;k<s->n;k++)if(!isfinite(power[k])||power[k]<0)return false;
    s->windows++;
    for(unsigned k=0;k<s->n;k++)s->mean[k]+=(float)(((double)power[k]-s->mean[k])/(double)s->windows);
    return true;
}
uint8_t lab_quant_power(float p) {
    if(!isfinite(p)||p<=0)return 0;
    double db=10.0*log10((double)p);
    if(db<=-100)return 0;
    if(db>=4)return 255;
    return (uint8_t)lround((db+100)*255.0/104.0);
}
bool lab_spectral_summary(const lab_spectral *s,unsigned lo,unsigned hi,
                          unsigned *peak,double *band,uint8_t *codes) {
    if(!s||!peak||!band||!codes||!s->windows||!lab_valid_fft(s->n)||lo>=hi||hi>s->n)return false;
    *peak=0;*band=0;
    for(unsigned k=0;k<s->n;k++){
        if(s->mean[k]>s->mean[*peak])*peak=k;
        if(k>=lo&&k<hi)*band+=s->mean[k];
        codes[k]=lab_quant_power(s->mean[k]);
    }
    return true;
}
bool lab_compare_power(const float *a,const float *b,unsigned n,double *max_error) {
    if(!a||!b||!max_error||!lab_valid_fft(n))return false;
    for(unsigned k=0;k<n;k++){
        if(!isfinite(a[k])||!isfinite(b[k])||a[k]<0||b[k]<0)return false;
        double e=fabs((double)a[k]-b[k]);
        if(e>*max_error)*max_error=e;
    }
    return *max_error<=LAB_POWER_TOL;
}
bool lab_fixture(lab_iq *x,unsigned n,unsigned fixture) {
    if(!x||!lab_valid_fft(n)||fixture>=LAB_FIXTURES)return false;
    uint32_t rng=0x8b3981cfu;
    for(unsigned j=0;j<n;j++){
        double a=2*PI*j/n, i=0,q=0;
        switch(fixture){
        case 0: if(j==n/3){i=127;q=-128;}break;
        case 1: i=37;q=-61;break;
        case 2: i=82*cos(17*a);q=82*sin(17*a);break;
        case 3: i=90*cos(17.375*a);q=90*sin(17.375*a);break;
        case 4: i=45*cos(7*a)+35*cos(29*a);q=45*sin(7*a)+35*sin(29*a);break;
        case 5:
            rng=rng*1664525u+1013904223u;i=(int)(rng>>24)-128;
            rng=rng*1664525u+1013904223u;q=(int)(rng>>24)-128;break;
        case 6: i=72*cos(-11*a);q=72*sin(-11*a);break;
        case 7: i=j%2?-128:127;q=j%4<2?-128:127;break;
        }
        x[j]=(lab_iq){(int8_t)lround(i),(int8_t)lround(q)};
    }
    return true;
}
double lab_dft_bin(const lab_iq *x,unsigned n,unsigned k,lab_window_kind kind) {
    if(!x||!lab_valid_fft(n)||k>=n||(kind!=LAB_HANN&&kind!=LAB_RECT))return NAN;
    double re=0,im=0,sum=0;
    for(unsigned j=0;j<n;j++){
        double w=kind==LAB_RECT?1:0.5-0.5*cos(2*PI*j/n);
        double a=-2*PI*k*j/n,c=cos(a),s=sin(a);
        sum+=w;
        re+=w*(x[j].i*c-x[j].q*s)/128.0;
        im+=w*(x[j].i*s+x[j].q*c)/128.0;
    }
    return (re*re+im*im)/(sum*sum);
}
