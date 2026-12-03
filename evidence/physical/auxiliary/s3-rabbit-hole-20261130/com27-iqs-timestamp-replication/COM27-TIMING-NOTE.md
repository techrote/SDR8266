# COM27 IQS host-completion timing replication — 2026-11-30

**Result: PASS for capture integrity; host-arrival timing is bursty and cannot serve as per-frame sample time.** This is a single 4.5 s source-off receive run on the second owner ESP32-S3 at COM27.

COM27 was independently confirmed as the active ESP32-S3 USB Serial/JTAG endpoint. Before switching firmware, `metal info` reported the owner `s3-metal-snapshot` profile, SDK v5.5.5, `init_mode=none`, `initialized=false`, `direct_rx_enabled=false`, `wifi_driver_initialized=false`, `nvs_enabled=false`, `rx_ready=false`, and `continuous_capture=false`. The safe-RX S3 app was written and verified app-only at `0x10000`; no bootloader or partition region was written. Safe-RX SHA-256: `89BB302C13A34E5AE9E382CF5232A20CF1691AF2E3D9CF2458D49311F3D4FBA7`.

The run used `RX IQS 4500 128 8 6`, 2,000,000 host line setting, native USB Serial/JTAG, 8-bit interleaved signed I/Q, and nominal 125,000 complex pairs/s. No RF source was connected or commanded, and no TX command was issued. Host completion time was sampled with `perf_counter_ns` after each complete frame CRC had been read.

The stream contained 1,099 frames and 562,594 pairs. Independent raw-stream reparse found zero CRC errors, sequence gaps, sample-index gaps, nonzero flags, or configuration errors. Sample coverage was continuous from index 0 through 562,593; the device reported zero dropped or abandoned frames, followed by `RXIDLE` and the exact radio-off `SAFEINFO` response.

There were 1,098 adjacent host-completion intervals. **815 (74.23%) were shorter than the nominal duration of the next frame**. Gaps ranged from 0.4284 ms to 19.1145 ms, with median 0.7184 ms; the median frame duration was 4.096 ms. A naive host-arrival interval model implies a maximum 3.6676 ms overlap and 2,778.6704 ms summed overlap across the run. The continuous sample-index timeline demonstrates that these overlaps describe host delivery/processing timing, not overlapping samples. The result independently repeats the timestamp burstiness observed on COM16; arrival times must not be used as RF-window boundaries without a separately validated sample-time mapping. This does not isolate whether buffering, USB packet delivery, OS scheduling, or host parsing dominates.

COM27 was restored using the exact owner-held WiDAC application image, SHA-256 `9E1BB61D6FB107BDC756C5140B5EF43FB833DEF62D39EFC3917B736C8442C39D`, again app-only at `0x10000` with esptool verification. Post-restore `metal info` matched the owner snapshot source digest and confirmed radio initialization, direct RX, Wi-Fi driver, NVS, RX readiness, and continuous capture were all disabled. No unique hardware identifier is included.

## Artifacts

- [`com27-timing-receipt.json`](com27-timing-receipt.json) — run, integrity, timing, and restoration summary.
- [`com27-iqs.iqs`](com27-iqs.iqs) — raw IQS frames.
- [`com27-frame-timing.csv`](com27-frame-timing.csv) — per-frame host completion times and derived adjacent intervals.
- [`com27-post-restoration-status.json`](com27-post-restoration-status.json) — sanitized owner-image status checks.
- [`com27-safe-rx-app-write.log`](com27-safe-rx-app-write.log) and [`com27-owner-widac-restore.log`](com27-owner-widac-restore.log) — sanitized esptool write/verify logs.
