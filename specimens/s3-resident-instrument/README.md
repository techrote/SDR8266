# S3 Resident Signal Processing Renaissance 002

**Experimental research / Draft / HOLD.** This independently buildable specimen
extends PR #25 at `5c583e74bfbd2381949a2be40b580195bcdc2028`. The ordinary
application has no Wi-Fi or RF initialization. No physical execution, flashing,
radio operation, mainline merge, or release promotion is part of this campaign.

## Implementation contract

Acquisition source → bounded ownership → resident processing → compact
observations and retained events → independently bounded export lanes → offline
interactive workbench. Generated, archived replay and physical provenance remain
distinct throughout sample metadata and records. Gaps, export refusal and
lifecycle changes have explicit accounting.

The production kernels live in `common/`; the embedded task adapter in `idf/`;
the ESP-IDF entry point and selectable profiles in `main/`. The host driver uses
the same C processing graph. Existing `s3-sustained-pipeline` numerical references
are preserved. The ESP8266 IQ_EST investigations are unchanged.

## Source and evidence intake

See `INTAKE.json` for refreshed source identities and `RECOVERY-INDEX.json` for
resumable progress. The intake re-executed the predecessor native queue, FFT,
direct DFT, FIR, trigger and resident partition checks and its nine Python tests.
The shared executor does not support LeakSanitizer's ptrace requirements; native
checks used AddressSanitizer and UndefinedBehaviorSanitizer with leak detection
disabled. This is not a target-runtime result.

PR #21's later synthesis corrects the historical hybrid queue crossing count:
**7/10**, rather than 8/10, exceeded **16,384 bytes**. The finite 10/10 zero-drop
result remains a single-board burst-tolerance observation; later queue growth
does not support indefinitely sustainable raw USB delivery.

## Intended selectable applications

| Profile | Resident workload |
| --- | --- |
| RAW-REFERENCE | Unmodified IQ8 framed export and loss accounting |
| SPECTRAL-FAST | Short FFT, cached coefficients and compact averaged spectra |
| SPECTRAL-HIRES | Longer FFT with independently selectable hop/averaging |
| CHANNEL | Complex frequency translation and filtered rate reduction |
| MULTICHANNEL | Multiple independent selected channels |
| EVENT | Adaptive observation and bounded pre/post-trigger retention |
| HYBRID | Compact spectrum concurrent with selective raw retention |
| DIAGNOSTIC | Independent numerical witness and finite target timing |

The final candidate report will distinguish implemented and qualified profiles
from experiments. No throughput is inferred from desktop timing.

## Dependencies

Pinned ESP-IDF `b774170ff46c393eeb5e495ea37936038d3f4f4f` (5.5.5) and
ESP-DSP `a53a0756833c045311ea1d79a2badf495cdfde4c` match the predecessor.
The retained receiver's ESP-SDR pin is
`3ab3b65bb62f2d9427ee33c2c3b627427e729294`; it is not linked into the ordinary
radio-disabled applications. Notices and exact build/source/configuration
receipts accompany produced firmware artifacts.
