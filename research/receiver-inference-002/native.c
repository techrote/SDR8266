/* Offline scalar numerical reference; no device or transport dependencies. */
#include <stddef.h>
#include <stdint.h>
#include <math.h>

/* Causal zero-padded box filter. x and y must not alias. */
int ri_box(const float *x, float *y, size_t n, size_t width) {
    if (!x || !y || x == y || !n || !width || width > 1048576u) return -1;
    for (size_t i = 0; i < n; ++i) if (!isfinite(x[i])) return -2;
    double sum = 0.0;
    for (size_t i = 0; i < n; ++i) {
        sum += x[i];
        if (i >= width) sum -= x[i-width];
        y[i] = (float)(sum / (double)width);
    }
    return 0;
}

/* Q15 inputs and coefficients, Q30 exact output, no rounding or saturation.
   At most 256 taps: |sum| <= 256 * 32768^2 = 2^38. */
int ri_fir_q15(const int16_t *x, const int16_t *h, int64_t *y,
               size_t n, size_t taps) {
    if (!x || !h || !y || !n || !taps || taps > 256u) return -1;
    for (size_t i = 0; i < n; ++i) {
        int64_t sum = 0;
        size_t used = i < taps-1 ? i+1 : taps;
        for (size_t j = 0; j < used; ++j)
            sum += (int64_t)x[i-j] * (int64_t)h[j];
        y[i] = sum;
    }
    return 0;
}
