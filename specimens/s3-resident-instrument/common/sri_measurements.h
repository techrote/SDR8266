#ifndef SRI_MEASUREMENTS_H
#define SRI_MEASUREMENTS_H
#include <stdbool.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Regions are contiguous in FFT-shifted order: shifted bin 0 is -Fs/2,
 * shifted N/2 is DC. The source power array remains in ordinary FFT order.
 * Noise subtraction is max(power - noise_floor_power, 0) independently per
 * bin. The floor must use the same coherent-amplitude-squared units as power.
 * occupied_fraction is in (0,1], normally 0.90 or 0.99. */
typedef struct {
    unsigned first_shifted_bin, bin_count;
    float noise_floor_power, occupied_fraction;
} sri_band_config;
typedef struct {
    unsigned selected_bins, peak_bin, peak_shifted_bin;
    unsigned occupied_first_shifted_bin, occupied_last_shifted_bin;
    float bin_width_hz, band_power, excess_power, peak_power;
    float peak_hz, centroid_hz, rms_spread_hz;
    float occupied_low_hz, occupied_high_hz, occupied_width_hz;
    bool signal_present, spans_nyquist_seam;
} sri_band_measurement;
/* Select bin centers within [low_hz,high_hz), bounded by [-Fs/2,Fs/2].
 * An empty selection is refused. No allocation and no transform occur. */
bool sri_band_region_hz(unsigned fft_size,uint32_t sample_rate_hz,
                         float low_hz,float high_hz,
                         unsigned *first_shifted_bin,unsigned *bin_count);
/* Two bounded passes over the selected bins, caller-owned output, no state.
 * Returns false for invalid geometry, nonfinite/negative selected power, or
 * arithmetic overflow; output is then zeroed. A valid quiet band returns true
 * with signal_present=false and zero excess-derived frequency measurements.
 *
 * Centroid and RMS spread use excess power. The occupied interval is equal-
 * tailed, with low/high reported at bin centers. Width includes both endpoint
 * bins: (last-first+1)*Fs/N. It can therefore be nonzero for a single bin and
 * at occupied_fraction=1 includes every positive excess-power bin, even when
 * a weak tail is below the floating accumulator's resolution. The interval
 * differs by one bin from high_hz-low_hz. It describes the windowed/averaged
 * spectral observation, not a calibrated RF occupied-bandwidth measurement.
 * band_power is a coherent-normalized bin sum, not PSD or calibrated energy.
 * Regions crossing the Nyquist seam must be measured separately. When an
 * occupied interval touches both extreme shifted bins, spans_nyquist_seam
 * is set: centroid and width remain linear and must not be interpreted as
 * the circular center/width of a narrow signal wrapping across the seam. */
bool sri_band_measure(const float *power,unsigned fft_size,uint32_t sample_rate_hz,
                        const sri_band_config *config,sri_band_measurement *out);
#ifdef __cplusplus
}
#endif
#endif
