# Resident SDR workbench

The workbench runs finite generated or authorized replay populations through the **same production C graph used by the ESP32-S3 profiles**, then presents its framed output. The Python runtime uses only the standard library. The browser does not depend on a CDN.

## Start on Windows

Extract the complete evaluator archive and double-click **START-RESIDENT-SDR.cmd**. The portable Windows archive bundles an official Python runtime and the native C engine; no Python installation or pip setup is needed. The source-only launcher also accepts an existing Python 3.10 or later installation. The launcher starts a loopback-only server and opens the default browser, including Firefox. Keep its console open while using the instrument; Ctrl+C stops the server.

The compiled Windows engine belongs at **native/sri_host.exe** in the extracted archive. For a developer checkout, set SRI_HOST to the built executable or pass --engine:

    python tools/s3_resident_workbench.py --engine build/sri-native/sri_host.exe

Linux uses the same command with the corresponding executable. The default port is chosen automatically. --port and --no-browser are available for development.

The default demonstration generates deterministic transient tone bursts and processes the HYBRID workload. A missing engine produces an explicit refusal; the UI still permits inspection of saved SRI records. It never substitutes a browser simulation for the native computation.

## Work with the instrument

- **Source and workload:** select deterministic generated signals, authorized signed interleaved IQ8 replay, archived IQS1 framed replay, or saved SRI record replay. Generated and replayed data remain conspicuously labelled. A physical source flag in an imported record is shown as a flag, not authenticated physical provenance.
- **Archived IQS1:** import the exact framed file through the production C reader. Original 64-bit indices, sequence wraps, explicit gaps, gain, shift and raw-drop flags are retained. Select a frame directly to inspect its payload; the original download remains the complete IQS1 file. The workbench does not flatten discontinuities into a replacement IQ8 acquisition. The nominal sample rate remains a supplied label because IQS1 does not carry acquisition timestamps.
- **Included campaign examples:** the portable archive includes two untouched historical IQS1 files: a finite hybrid-queue run with no observed gaps, and an internal-queue run with two gaps totaling1024 missing complex pairs. Select the included-example source to process them through the same native reader. The server checks the original SHA-256 and Git blob identity against their bounded provenance before use. Full campaign/source/image identities remain in the receipt; historical port text is provenance and never selects a present device. These are finite single-board historical observations, not a new hardware execution or population reliability result.
- **Spectrum:** change FFT size, overlap and averaging, then run the finite experiment. Drag across the plot to inspect a frequency region. The reported band sum is calculated from quantized compact bins and is labelled accordingly.
- **Waterfall:** scrub individual observations, play the recorded sequence, or click a row. The canvas is shifted to negative/positive frequency order; retained records preserve ordinary unshifted FFT bin order.
- **Selected channels:** transfer a selected region's center to the channel control, choose decimation and the record format, then rerun CHANNEL or MULTICHANNEL. The filter executes in production C. The controls do not retune physical RF hardware.
- **Filter architecture:** compare a single FIR stage with factors 16, 32 or 64 built from multiple resident stages. Set the final-stage tap count, float/Q15 arithmetic, and original-input-normalized cutoff. Symmetric FIR alternatives are separately selectable; their speed must be measured on the actual target. The channel view shows I/Q, envelope, or native FM discrimination when rich records are selected. Compact IQ16 envelope is explicitly derived for display. Encoding8 carries a validity bit for each FM output, so zero-power phase breaks and index discontinuities create plot gaps. Legacy encoding6 is retained and labelled with its more limited first-output validity flag.
- **Compact spectral encoding:** an advanced selector compares reference log10 conversion with the experimental threshold table. Both use the same compact spectral units and preserve native float powers for measurements. The selected backend is retained in native configuration provenance. Target timing must determine whether the threshold candidate is useful; choosing it does not assert an acceleration result.
- **Exact replay identity:** use decimal strings for large origins, supply lifecycle/epoch/source-configuration values, and optionally load a SHA-256-matching provenance JSON. This matches supplied identity to bytes; it does not authenticate the recording device. Generated gaps create separate contiguous raw-inspection segments.
- **Event retention:** inspect generated truth intervals and retained windows. Selecting a complete event opens its original IQ8 bytes in the time and I/Q views. Incomplete record delivery is explicit and cannot be downloaded as padded raw data.
- **Activity and bandwidth:** select periodic resident statistics, inspect16-region occupancy and persistent peak candidates, and compare native selected-band peak, centroid, RMS spread and occupied width. Current records retain maximum and mean regional occupancy over all averaged spectral rows since the last accepted statistics record, preserving brief activity between reports. Older records explicitly show a latest-row snapshot. Peak tracks and bandwidth measurements retain their separate latest-row span. The measurement uses float FFT powers; a separate display-only band sum uses compressed bins. The configured interval determines JSON statistics traffic. A zero-excess result is shown as no detected excess; Nyquist seam intervals warn that a linear centroid/full-span width can misdescribe a wrapped narrow signal.
- **Comparison:** retain the current spectrum as an amber overlay, then change parameters and rerun. The reference preserves its compact bins, original sample identity, source-file hash, byte position in the original record file and preceding matching native configuration. Its visible caption distinguishes the old source from the current observation. Saving a receipt includes the bounded reference snapshot; use Save records for each complete recording.
- **Resources and transport:** inspect native host timing, workspace requirements, lane capacities and refusal counters. Export service budgets and injected stalls are explicit models of servicing, not USB measurements.
- **Save:** export the exact framed records, original IQ8 input, a complete selected event, and the receipt. The common decoder is used for fresh output and reimported records.

The instrument preserves absolute sample indices as decimal strings in JSON and uses integer-relative arithmetic in the browser. Preview limits are labelled; they do not alter the original record counts. IQS replay is bounded to32MiB,4,000,000 pairs and65,536 frames. The frame picker shows the first512 entries; the numeric frame control reaches every accepted frame without creating tens of thousands of DOM options. Unframed generated/IQ8 input remains bounded to262,144 pairs.

Long recordings retain the latest256 statistics records, matching the spectrum preview's recent-observation policy. Statistics retain their original generation, epoch and configuration; displaced display records are counted explicitly. Configuration, explicit gap and event-metadata previews retain their first256 records per kind, and that policy is declared in the decoded receipt. Original framed bytes remain available for download. A decoder preview-storage refusal does not establish embedded capture loss.

## Signal populations and limitations

The analytical generator includes tones, multitone populations, chirps, AM, FM, band-limited noise, transient bursts, intermittent activity, weak signals beside stronger tones, varying frequency offsets, clipping and coarse quantisation. Every input has a seed, algorithm version, configuration and SHA-256 receipt.

The resident energy detector uses finite mean-power decision windows, quiet-start floor initialization, bounded upward floor adaptation, attack/release hysteresis, holdoff and fixed pre/post retention. It is intentionally inexpensive. Whole-band energy can miss weak activity beside a strong continuous carrier; spectral features remain useful in that case. No generated result establishes calibrated RF amplitude, sensitivity, frequency accuracy or waveform fidelity.

Capture buffers are caller supplied. A completed event remains immutable until its whole-event sink accepts it; backpressure does not silently recycle its storage. New events can use other free slots, and a full pool counts missed captures. Gaps and finite end truncate active retention explicitly. Retrigger extension respects a fixed hard capacity. Each chunk carries the original event ID, trigger index, total count, offset and status.

## Reproduce qualification

Native C tests belong in specimens/s3-resident-instrument/tests/observer_test.c. The independent cases cover exact trigger/index/raw-byte expectations, variable input partitions, stalled export, endpoint retrigger extension, capture exhaustion, holdoff, explicit and implicit gaps, allocation refusal, lifecycle ends, uint64 boundaries and spectral persistence.

The Python decoder/server fixture suite:

    python -m unittest tests.test_s3_resident_instrument
    node tests/s3_resident_ui_test.cjs

Actual browser qualification is separate from syntax or helper tests. Development/CI uses the explicitly pinned Playwright version:

    python -m pip install -r specimens/s3-resident-instrument/browser-test-requirements.txt
    python -m playwright install chromium firefox
    python tools/s3_resident_browser_smoke.py --engine native/sri_host.exe --output browser-evidence

On Linux CI, use python -m playwright install --with-deps chromium. --browser firefox supports the owner's preferred browser after installing that browser with Playwright. Browser evidence contains screenshots, executed interactions, served-source hashes, native engine identity when directly launched, and an explicit no-hardware statement. The browser tests exercise an origin above 2^53, an explicit generated sample discontinuity, and a separately generated IQS1 wire fixture with sequence wrap, raw-drop flags and an original-byte download comparison. To test an already running extracted package, supply --server-url http://127.0.0.1:PORT/ instead of --engine. The runner leaves that external server running and records the engine-hash limitation explicitly.

The finite detector laboratory locks one configuration before both development and holdout populations:

    python tools/s3_resident_detection_lab.py --engine native/sri_host.exe --output detection-evidence

It retains every generated input, analytic event intervals, native records, reports, misses, false positives, detection latency distributions and a four-workload export comparison on one declared common input. Its HTML visualization is generated from the recorded measurements. Misses are not converted into a passing sensitivity claim.

A separate candidate comparison uses a fresh, independently implemented analytical generator and three fixed detector alternatives. It selects on development results before starting the holdout population:

    python tools/s3_resident_detector_compare.py --engine native/sri_host.exe --output detector-comparison

The default220 native executions cover eleven recipes, four input partitions and separate development/holdout seeds. The primary temporal score requires a retained trigger inside the declared tone interval. A late trigger on a24-sample pulse can therefore count as a missed interval and an outside-truth event even when the pulse itself was retained. Separate original-byte coverage metrics expose this distinction. Fixed post-trigger windows intentionally need not retain an entire long signal. See [DETECTOR-CANDIDATES.md](DETECTOR-CANDIDATES.md) for the measured tradeoffs and exact development-engine identity. Firmware defaults are unchanged.

## Import saved target evaluation logs

The offline reporter reads an already saved binary log containing SRI2 frames and complete SRI_BENCH / SRI_TARGET JSON lines. It does not open a serial port or start hardware.

    python tools/s3_resident_target_report.py saved-target-log.bin --output target-evidence

For a portable Windows package, use runtime\python.exe instead of python. An optional --receipt path/to/receipt.json and --image path/to/s3_resident_instrument.bin compare the supplied build artifacts with reported source/profile/memory fields. A matching image hash verifies the supplied file; it does not authenticate the image running on a board.

The output directory retains original-log.bin byte for byte, CRC-valid frame extraction, report.json, observations.csv, report.html and a SHA-256 file manifest. Numerical results, kernel timing, service counters, allocation refusals, losses, cleanup state and incomplete delivery remain separate observations. Service timing quantiles are histogram upper bounds; kernel timing rows retain their finite repetition quantiles. Application-start records scope later benchmark identities. Older logs without those announcements retain unknown identity fields.

Sample conservation requires a completed, cleanup-safe `sri-target-service/2` snapshot and exact per-stage sample counts. It checks generated = processed + discarded + queue-dropped + source-rejected + pending, plus every intermediate ownership equation. A refused-block count cannot establish dropped samples when block sizes vary. Legacy, incomplete or still-held task snapshots remain **UNPROVABLE**; a consistent arithmetic result does not authenticate hardware execution. Source-generator variants remain separate report identities.

Here discarded samples belong to input blocks that the graph did not fully complete. An earlier event or observation stage may already have emitted records before a later-stage failure. The reporter preserves the fault even if whole-block arithmetic is consistent; it does not interpret discarded as untouched data or authorize retry.

The parser excludes plausible binary payload regions before interpreting console text, including CRC-failed and truncated frames. It explicitly reports malformed JSON, duplicate keys, nonfinite numbers and incomplete lines. Original source flags remain claims in the saved data; they do not authenticate physical acquisition. Input is bounded to32MiB, a console line to64KiB and accepted telemetry to10,000 records. Existing evidence directories are not overwritten.

Saved post-stop receiver output is supported as a distinct observation type. The importer recognizes `SRI_REPLAY_BEGIN` key/value envelopes, `SRI_REPLAY_END` JSON and cached `SRIRESULT` moments. It preserves capture IDs, lifecycle generations, original-spool byte claims, completion/refusal flags and driver-enqueue counters. Each matched or incomplete envelope produces a separate `receiver-replay-0001.sri` recording containing only its CRC-valid frames; load that file using the workbench's saved-record source. Missing endpoints, mismatched capture IDs and driver/captured-byte differences remain adverse observations. The original whole binary capture is retained and hashed, and receiver reports are never treated as generated target-service records.

    python -m unittest tests.test_s3_resident_target_report

## Evidence boundaries

A native host PASS establishes execution of the selected C implementation on that host. It does not establish ESP32-S3 throughput, real concurrent service, SRAM/PSRAM peaks, USB transport capacity or physical acquisition performance. The ordinary application contains no serial, flashing or radio control.

Live RX requires the separately gated receiver integration and local approval. In particular, the historical receiver's IRQ-disabled acquisition interval cannot be assumed to permit ordinary FreeRTOS task concurrency. Imported physical records do not resolve that limitation.

Disposition remains **Experimental / Draft / HOLD**.

Event delivery completeness is separate from capture coverage. Event rows explicitly report short pre-trigger history and truncated post-trigger retention; complete delivery only means all retained original samples arrived. Waterfall amber lines mark generation, epoch, configuration, input-rate or FFT-size changes. Rows remain ordered recorded observations, each spanning its own full input frequency range; line spacing does not invent elapsed acquisition time.
