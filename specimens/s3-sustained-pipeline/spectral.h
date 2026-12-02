#pragma once
#include "pipeline.h"
#define LAB_FFT_MAX 512u
#define LAB_FIXTURES 8u
#define LAB_POWER_TOL 0.00001
/* Power is squared coherent complex amplitude, not PSD or calibrated RF power.
   Bins are unshifted: k<N/2 nonnegative, k>=N/2 negative (Nyquist at N/2). */
typedef struct {
    unsigned n;
    uint64_t windows;
    float mean[LAB_FFT_MAX];
} lab_spectral;
bool lab_spectral_init(lab_spectral *s,unsigned n);
bool lab_spectral_add(lab_spectral *s,const float *power);
bool lab_spectral_summary(const lab_spectral *s,unsigned lo,unsigned hi,
                          unsigned *peak,double *band,uint8_t *codes);
/* Code 0: <= -100 dB, code 255: >= +4 dB, rounded linear dB spacing. */
uint8_t lab_quant_power(float power);
bool lab_compare_power(const float *a,const float *b,unsigned n,double *max_error);
/* Deterministic synthetic IQ8 fixtures only. */
bool lab_fixture(lab_iq *x,unsigned n,unsigned fixture);
/* Independent double-precision direct DFT at a single unshifted bin. */
double lab_dft_bin(const lab_iq *x,unsigned n,unsigned k,lab_window_kind kind);
