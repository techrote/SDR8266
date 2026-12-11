/* Internal FIR kernels. Oldest history sample is at ring index first.
 * Symmetric paths require bit-identical mirrored coefficients. Init establishes
 * that contract for the explicitly selected symmetric backends. */
#ifndef SRI_FIR_KERNELS_H
#define SRI_FIR_KERNELS_H
#include <stdint.h>
static inline void sri_fir_f32_direct(const float *coeff,const float *history,
                                      unsigned taps,unsigned first,float out[2]) {
    float ai=0,aq=0;unsigned j=first;
    for(unsigned k=0;k<taps;++k) {
        ai+=coeff[k]*history[2u*j];aq+=coeff[k]*history[2u*j+1u];
        if(++j==taps)j=0;
    }
    out[0]=ai;out[1]=aq;
}
static inline void sri_fir_f32_symmetric(const float *coeff,const float *history,
                                         unsigned taps,unsigned first,float out[2]) {
    float ai=0,aq=0;unsigned left=first,right=first?first-1u:taps-1u;
    unsigned half=taps/2u;
    for(unsigned k=0;k<half;++k) {
        ai+=coeff[k]*(history[2u*left]+history[2u*right]);
        aq+=coeff[k]*(history[2u*left+1u]+history[2u*right+1u]);
        if(++left==taps)left=0;
        right=right?right-1u:taps-1u;
    }
    out[0]=ai+coeff[half]*history[2u*left];
    out[1]=aq+coeff[half]*history[2u*left+1u];
}
static inline void sri_fir_q15_direct(const int32_t *coeff,const int32_t *history,
                                      unsigned taps,unsigned first,int64_t out[2]) {
    int64_t ai=0,aq=0;unsigned j=first;
    for(unsigned k=0;k<taps;++k) {
        ai+=(int64_t)coeff[k]*history[2u*j];aq+=(int64_t)coeff[k]*history[2u*j+1u];
        if(++j==taps)j=0;
    }
    out[0]=ai;out[1]=aq;
}
static inline void sri_fir_q15_symmetric(const int32_t *coeff,const int32_t *history,
                                         unsigned taps,unsigned first,int64_t out[2]) {
    int64_t ai=0,aq=0;unsigned left=first,right=first?first-1u:taps-1u;
    unsigned half=taps/2u;
    for(unsigned k=0;k<half;++k) {
        /* Widen before addition: even an extreme int32 history pair is safe. */
        ai+=(int64_t)coeff[k]*((int64_t)history[2u*left]+history[2u*right]);
        aq+=(int64_t)coeff[k]*((int64_t)history[2u*left+1u]+history[2u*right+1u]);
        if(++left==taps)left=0;
        right=right?right-1u:taps-1u;
    }
    out[0]=ai+(int64_t)coeff[half]*history[2u*left];
    out[1]=aq+(int64_t)coeff[half]*history[2u*left+1u];
}
#endif
