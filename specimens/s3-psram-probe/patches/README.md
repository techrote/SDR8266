# Pinned ESP-IDF GDMA diagnostic patches

These radio-disabled diagnostics instrument the ESP-IDF asynchronous GDMA
memory-copy driver for the SDR8266 S3 PSRAM investigation. The v0.8 patch adds
callback counters, v0.9 preserves ISR raw/masked status, and v1.0 adds a
best-effort S3 descriptor-engine snapshot.

## Source pin and patch identity

- ESP-IDF base commit: `b774170ff46c393eeb5e495ea37936038d3f4f4f` (ESP-IDF 5.5.5).
- Patch file: `idf-5.5.5-async-memcpy-gdma-debug.patch`.
- Patch SHA-256: `9DE4BA30E156B1BBC634E2842F69B94C9E29BD665EAA75AA43C6AD1E6C007D4D`.
- The base hashes below are SHA-256 values of the committed Git blob bytes. The
  patched hashes are SHA-256 values of the patched source text after normalizing
  Windows CRLF checkout endings to LF. This makes them comparable to the
  committed base blob hashes and avoids hashing checkout-specific line endings.
- Patch is based on these committed source-file SHA-256 values:

| Base source at pinned commit | SHA-256 |
|---|---|
| `components/esp_hw_support/dma/async_memcpy_gdma.c` | `8CB719FC412DA92A59EC88261940FB41488F08D952287BF94B7B322718C37ED3` |
| `components/esp_hw_support/dma/esp_async_memcpy.c` | `9594F3B76DA02B847A330D4C797895815EEB586029948C930A9A7EEDB2420FD1` |
| `components/esp_hw_support/dma/esp_async_memcpy_priv.h` | `10B708C6038B362A74519C4AF938CC68BAEE68D7A09E369F5315E0041621BA32` |
| `components/esp_hw_support/include/esp_async_memcpy.h` | `72738D0C4CC2996BD3355351E2F235B484C50E99ECCCFBAD9F66D18DE1C2B0E1` |

The corresponding patched file SHA-256 values are:

| Patched source | SHA-256 |
|---|---|
| `components/esp_hw_support/dma/async_memcpy_gdma.c` | `EE10CDEC1AE6D10AA2D11ACC7BFE58A84807C2017E201BF57AB3ECFC05F6DD1E` |
| `components/esp_hw_support/dma/esp_async_memcpy.c` | `23C90B44688E4DFC5FBBA2B8749C59564252AE6A0FFABEF67A4BE66D504E8DC3` |
| `components/esp_hw_support/dma/esp_async_memcpy_priv.h` | `0DA7B2E8EC15112E906BE571778FBDC4010BFEDC53F4E7C3B68261CB2D2EA2D9` |
| `components/esp_hw_support/include/esp_async_memcpy.h` (unchanged) | `72738D0C4CC2996BD3355351E2F235B484C50E99ECCCFBAD9F66D18DE1C2B0E1` |
| `components/esp_hw_support/include/esp_async_memcpy_debug.h` (new) | `B5CD892B4C43F79D7346616273388CE624EFE4CA90E076212F9379EAF2AEB85E` |

## Diagnostics added

Include `esp_async_memcpy_debug.h` and call:

```c
esp_async_memcpy_gdma_debug_stats_t stats;
esp_err_t err = esp_async_memcpy_gdma_get_debug_stats(handle, &stats);
```

The v0.8 callback-only API uses a per-handle lock. The v0.9 and v1.0 variants
also perform task-time MMIO reads and must only be called from task context
while the handle is alive. The original v0.9 header comment that described the
getter as ISR-safe was too broad; the v1.0 header corrects it. Every snapshot is
best effort, can race with the ISR or engine, and is not a transfer barrier.

The structure reports:

- RX normal and abnormal EOF callback counts, the last RX EOF descriptor
  address, and last RX EOF flags.
- RX descriptor-error count.
- TX EOF count and last TX EOF descriptor address.
- TX descriptor-error count.
- RX and TX `gdma_start()` attempt/failure counts and last return codes.
- Successful and failed FSM compare-and-swap counts for `IDLE → RUN_WAIT` and
  `RUN → IDLE_WAIT`, the intervening/final FSM transition counts, and current
  FSM state. `fsm_state` values are `0=IDLE_WAIT`, `1=IDLE`, `2=RUN_WAIT`, and
  `3=RUN`.

The v0.8 public GDMA callback API reports RX EOF flags as normal/abnormal EOF; the
`abnormal_eof` flag is not by itself proof of a GDMA engine fault. Descriptor
error callbacks receive no error descriptor data from ESP-IDF, so the patch can
count those callbacks but cannot identify the failing descriptor. This patch
does not preserve the raw GDMA interrupt-register bitmask.

Existing transfer sequencing, descriptors, and completion flow are unchanged.
The patch enables additional RX descriptor-error and TX EOF/descriptor-error
interrupt callbacks and counts their events. That adds small ISR work and can
perturb timing; interpret the physical result accordingly. No ISR callback
prints or performs recovery actions.

## v0.9 raw-status patch

- Patch: [`idf-5.5.5-async-memcpy-gdma-raw-status.patch`](idf-5.5.5-async-memcpy-gdma-raw-status.patch).
- Manifest: [`gdma-raw-status-manifest.json`](gdma-raw-status-manifest.json).
- Patch SHA-256: `37F24611B0134100A55E22DA1F3CAFD522CE7EBEE90428873D496DF9E3C9D619`.
- Build profile: `s3-quad-psram-copybench-0.9.0-gdma-raw-status`.
- Image SHA-256: `813806E99211DD4613ECD7D2F80687602BBDED411E15D1281D4DB336894CECFD`.
- Physical evidence: [S3-B v0.9 retry](../../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v0.9-gdma-raw-status-retry1/).

The RX ISR already reads and clears raw status and now passes both raw and
masked masks to registered callbacks. The TX ISR preserves its existing masked
dispatch/clear behavior and separately records the raw mask. The specimen
counts EOF/error bit co-occurrence in each callback and samples pending status
from task context. A pending sample is not an event-history substitute.

## v1.0 freeze-frame patch and corrected v1.0.1 build

- Patch: [`idf-5.5.5-async-memcpy-gdma-freeze-frame.patch`](idf-5.5.5-async-memcpy-gdma-freeze-frame.patch).
- Manifest: [`gdma-freeze-frame-manifest.json`](gdma-freeze-frame-manifest.json).
- Patch SHA-256: `2EBA38F71FEB2B01A80C6DFA5C21A0A15A2ADEDD5CDB43E467C92AF46AE6B7A8`.
- Build profile: `s3-quad-psram-copybench-1.0.1-gdma-freeze-frame`.
- Image SHA-256: `B0C4995F5A779D71150524DFECC5A485E653E0730F5E6E2DA47A8FC01BC9B74C`.
- Physical evidence: first post-flash checks got `SAFEINFO` and `VERSION` but
  no `CAPS`; both IQTEL2 baseline restores passed radio-off verification. The
  flasher now verifies copybench candidates using the benchmark runner's exact
  `SAFEINFO` + `INFO` exchange, including profile, radio state and PSRAM size.
  The corrected v1.0.1 run then reached the DMA test, reproduced the timeout,
  and restored the baseline. See the [CAPS handshake receipts](../../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.0.1-caps-probe1/)
  and [physical freeze-frame run](../../../evidence/physical/auxiliary/s3-psram-copybench-20261130-frame-backlog2-v1.0.1-info-verify1/).

This S3-only extension adds current RX/TX link-list heads, prefetched
descriptor cursors, descriptor-FSM idle/park bits and both
`gdma_link_mount_buffers()` results to the v0.9 snapshot. It does not stop the
engine or inspect mutable descriptor words. These fields are sampled from task
context while the transfer may still be active, so they are diagnostic clues,
not a coherent hardware freeze. The v1.0.1 driver patch synchronizes the
active-transaction pointer, copies its metadata under the existing spin lock,
and clears it when the transaction returns to the idle pool. Its measured
timeout remains inconclusive as to the underlying GDMA cause.

## Applying and building

Apply the patch only to a separate checkout/worktree at the exact base commit;
do not patch the canonical installed ESP-IDF tree. Example:

```powershell
git -C C:/Users/_/.codex/esp-idf-v5.5.5 worktree add --detach C:/path/to/esp-idf-gdma-diag b774170ff46c393eeb5e495ea37936038d3f4f4f
git -C C:/path/to/esp-idf-gdma-diag apply C:/path/to/SDR8266/specimens/s3-psram-probe/patches/idf-5.5.5-async-memcpy-gdma-debug.patch
git -C C:/path/to/esp-idf-gdma-diag diff --check
```

Build in a distinct build directory. The build receipt records the base IDF
commit, patch SHA-256, patched source SHA-256 values, application source hashes,
`sdkconfig` hash and final image SHA-256. Neither instrumented candidate
enables radio initialization or sends RF commands.
