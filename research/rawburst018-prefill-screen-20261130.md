# RAW32 0.1.8 prefill-selection screen

**Current disposition (2026-11-30 22:04 UTC):** preregistered, **NOT-RUN**.
The target build, linked memory-map checks, dedicated 0.1.8 hosted workflow
and broader repository Windows/firmware qualification pass on `3474d94`. No
0.1.8 image has been installed in this batch and no source event has been
issued.

## Question and reason for this batch

The screen asks whether the opaque upper 12 bits of 32-bit capture words follow
one of two complementary pre-arm buffer fills, and whether their descriptive
histogram changes between a bounded owned-source event and source-off control.
It does not ask what those upper bits physically represent.

The preceding 0.1.7 six-capture run found 0/2,048 upper-bit matches to its sole
`0x5AA` fill in every capture; every upper value was `0x003`. That run omitted
source-off controls, so it neither established source association nor
determined whether another fill pattern would be retained. A repeated fixed
`0x5AA` sweep would add little; this batch adds the complementary `0xA55`
selection, a full pre-arm readback/CRC, and matched source-off pairs.

## Frozen design

The current exact plan is
[`preregistration-20261130T2200Z.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2200Z.json),
SHA-256 `89D1F15A62A198A5D5BD722CF2E9A4CA90ADCFD2A7C7EDAE0F15EBB6279CB53A`.
The earlier [`preregistration.json`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration.json)
is retained as superseded history: CI exposed a workflow source-hash change,
so it must not be used for installation or acquisition.
It uses four randomized blocks and crosses receivers A/C, selected prefill
`0x5AA`/`0xA55`, and source-off/bounded-active conditions for 32 captures.
Each receiver/prefill pair within a block has adjacent off/on captures, with
pair order counterbalanced. The active arm explicitly starts one fixed Board B
TX 0.1.18 channel-1 event for 30 ms; there are at most sixteen such events.
Source-off controls do not start TX.

Before capture, firmware writes and reads back all 2,048 buffer words. The
host independently checks the sequence-specific marker CRC. Capture payload
count/CRC, guard, unwritten words, overrun, end-of-capture radio-off, source
state, and every stored port/fingerprint are separate integrity gates.

For each capture, the pattern-follow score is the selected-prefill upper-bit
agreement fraction minus agreement with its complement, over all upper bits
and words; it lies in `[-1,+1]`. For each block, receiver and source condition,
the two complementary-prefill scores are averaged. A cell passes only if all
four block scores are `>=0.90`, fails only if all four absolute scores are
`<=0.10`, and otherwise is **INCONCLUSIVE**. The overall pattern gate passes
only if all four receiver/source cells pass and fails only if all four fail.
These are fixed effect gates for a small screen, not power-calibrated
inferential tests.

The paired source-on/off upper-histogram total-variation distances are
descriptive with no inference threshold. Source association, prefill-follow,
and acquisition integrity remain separate dispositions. No RF output,
frequency, sample clock, amplitude, ADC width, or generic complex-I/Q meaning
is inferred.

## Implementation and frozen identities

Source commit
[`efab782`](https://github.com/techrote/SDR8266/commit/efab782f4dd0426c1d8d4bafa7648f3b0a75bf5a)
adds an isolated rawburst 0.1.8 target and host-side install, run, analysis,
restore and independent verification tools. It rejects evidence paths outside
the repository before device operations, binds all implementation files and
the firmware/platform configuration to the target receipt, and checks
identities in each recorded status. Restoration works per board; when the
run-order is absent or incomplete, a fully restored machine is
`RESTORED-UNVERIFIED`, never a full PASS.

The image is 285,472 bytes with SHA-256
`D2CDC9E538B642EFA1B1C656F73BEB8CFE763E126E8391B85FF80BC0F6A533B0`. The
clean-source target receipt is
[`rx-rawburst-raw32-prefill-0.1.8.json`](../evidence/build/rx-rawburst-raw32-prefill-0.1.8.json);
the linked map receipt is
[`rawburst-memory-map-0.1.8-raw32.json`](../evidence/build/rawburst-memory-map-0.1.8-raw32.json).
Both report PASS; the map locates the 8,192-byte capture area at `0x3FFE8000`,
with a 64-byte guard, saved copy and heap placement checks passing.

The fresh 22:00:03 UTC status-only preflight is
[`preflight-20261130T2200Z`](../evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preflight-20261130T2200Z/):

- Board A / COM21: ESP8266EX / 4 MiB, rawburst 0.1.3, 80 MHz / 115200,
  centered, radio off.
- Board B / COM24: ESP8266EX / 4 MiB, TX 0.1.18, 80 MHz / 115200, centered,
  stop checks passed, radio off.
- Board C / COM12: ESP8266EX / 4 MiB, rawburst 0.1.5, 160 MHz / 460800,
  centered, radio off.

COM28 was enumerated as an unassigned CH340 and not opened. No Pico/ESP8285 or
S3 operation occurred. The 661-test repository suite, `compileall`, diff check,
target build and linked-map qualification passed. This remains host/build
evidence, not target execution.

## Execution sequence and recovery

The immutable plan must be committed and pushed before install or any source
event. Immediately before installation, enumerate only CH340 metadata and
require the three registered fingerprints to remain on the registered ports.
Then run the install, 32-capture runner, fixed analyzer, exact A/C restore, and
independent restoration verifier in
[`specimens/rawburst/README.md`](../specimens/rawburst/README.md#raw32-prefill-selection-screen--018).
The runner stops at the first failed gate and performs all-board safe-off.
Preserve partial captures and its run-order on any failure. Restore A to 0.1.3
and C to 0.1.5 using the exact preregistered images; Board B stays on TX 0.1.18
with source off. End with independently identity-bound all-board radio-off
verification.

After this screen is executed and restored, the next physical candidate is a
small source-window overlap check: query Board B's gate again immediately after
the RAW32 header and before draining the payload. Existing code checks the
source before requesting capture, while the target parses, prefill-verifies
and acquires before returning that header. This is a timing hypothesis, not
evidence that any current source pulse missed the acquisition. Keep gate
overlap distinct from sample association and use a small active/sham pilot.
The Board A/B offset-placement crossover remains a later candidate with stale
preflight that must be regenerated. The next offline candidate is a post-hoc
lower-20-bit code-geometry report for validated 0.1.8 captures, reusing the
existing implementation descriptively without changing the registered gates.
