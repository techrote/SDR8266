/* Pinned ESP-DSP adapter. Selection of the AES3 kernel must be established from
 * the actual target compiler definitions and ELF, not from this source alone. */
#include "sri_dsp.h"
#ifdef ESP_PLATFORM
#include "dsps_fft2r.h"
#include "esp_err.h"
static unsigned initialized_max;
bool sri_fft_esp_init(unsigned maximum_n) {
    if (!sri_fft_valid_size(maximum_n) || initialized_max || dsps_fft2r_initialized) return false;
    if (dsps_fft2r_init_fc32(NULL, (int)maximum_n) != ESP_OK) {
        /* The pinned library can allocate its FFT table before a later
         * bit-reversal allocation fails. We own this attempt and release it. */
        dsps_fft2r_deinit_fc32();
        return false;
    }
    initialized_max = maximum_n;
    return true;
}
void sri_fft_esp_deinit(void) {
    if (initialized_max) dsps_fft2r_deinit_fc32();
    initialized_max = 0;
}
bool sri_fft_esp(void *context, float *data, unsigned n) {
    (void)context;
    if (!data || ((uintptr_t)data & 15u) || !sri_fft_valid_size(n) || n > initialized_max) return false;
    return dsps_fft2r_fc32(data, (int)n) == ESP_OK &&
        dsps_bit_rev2r_fc32(data, (int)n) == ESP_OK;
}
#endif
