# Completed continuation — IQ_EST register model

**Superseded as the active task on 2026-12-04.** The source-bound model and
compiler-semantics batch is complete at PR #29's head. The active experimental
continuation is now
[`research/iqest-raw-register-replay-001/CONTINUATION.md`](../iqest-raw-register-replay-001/CONTINUATION.md).
This record remains the durable history for the model batch and its limits.


**Current batch:** exact application-level register-to-output arithmetic for
the receive-only ESP8266 IQ_EST specimen. This is an offline software model;
ROM producer semantics and RF units remain unresolved.

**Checkpoint:** branch `research/iqest-register-model-001`, initially based on
PR #21's `research/sdr-renaissance-synthesis-001` head. The physical Board C
session in PR #28 remains unchanged and blocked at receipt replay; this batch
does not edit that qualified branch. Do not infer Board C E4 semantics from
the model.

**Completed:** read-only producer audit found the exact application registers,
ROM entry addresses, arithmetic and sparse stride. The ROM map has addresses
only; the pinned ROM bodies/prototypes were not found. A separate moment-path
audit does not establish normal I/Q/E4 register meaning. The new reference,
tests and offline receipt cover k=8..12, D=1/4/16, signed shifts, truncation,
saturation, unsigned E4 averaging, stride-four sampling and host normalization.
The latest passive port inventory lists CH340 candidates COM12/21/24/28 and
excluded S3-class COM16/27; the 2026-12-04T13:08:44Z
[`machine receipt`](../../evidence/physical/receiver-inference-002/host-port-inventory-20261204T130844Z.json)
stores no friendly name or full PnP identifier. COM28 is unmatched. No
endpoint was opened and radio state was not observed.

**Completed verification:** commit
`94aec64a77e2544a6ca48e2f0b786dfb70776060` contains the model, 14 new tests,
target compiler probe and workflow gates. The focused model+RX-wire suite
passes 36/36, Python compileall and `git diff --check` pass, the fixed-vector
receipt passes 9/9, and pinned Xtensa GCC compile-time semantics pass 5/5.
Machine receipts are next to `RESULTS.md`. The local full repository suite was
not run.

**Next executable action:** push the clean branch, run exact-head hosted push
and PR qualification plus the offline lab, open a Draft/HOLD child PR against
PR #21, and update issue #1 with run IDs and the unresolved physical boundary.
Then implement the separate opt-in raw-register diagnostic capped at 64 output
records. Its three
uint32 words per raw IQ_EST call cost 768/3,072/12,288 bytes for D=1/4/16. The
estimated D=16 addition raises known static arrays from 41,474 to about 53,762
bytes before stack/heap and transfer temporaries; require a linked SRAM map and
runtime free-heap check before receiver preparation. Keep frames at or below
512-byte payloads and require exact byte count, CRC/sequence, frame-boundary
group alignment and model replay of I/Q/E4/summary outputs. A passing replay
would validate only the application transform from captured register words,
never E4 meaning or RF calibration.

**Hardware state:** no port opened in this batch; this record has no new radio
state observation. Current board roles/firmware from the 11:44Z INFO receipt
are historical and require fresh positive identification immediately before
any later physical work. COM28 is unmatched and remains unopened. COM16/COM27
remain outside scope.
