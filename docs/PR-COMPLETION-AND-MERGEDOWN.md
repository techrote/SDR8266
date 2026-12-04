# PR completion and mergedown

**Status:** repository procedure; current snapshot dated 2026-12-04. This
document records review and integration gates. It does not make a Draft/HOLD
PR ready by itself or authorize a merge.

## Default disposition

Draft/HOLD means **not ready to merge**. Passing one workflow, passing an
earlier head, or having an explicit merge request is not enough by itself.
Every applicable check must finish on the exact reviewed head and current
base; the full diff and its scope must be reviewed; all required evidence and
restoration obligations must be complete; and a human must deliberately choose
the merge action.

Never enable auto-merge for these experimental branches. Do not use an admin
bypass to skip failing or missing checks. Do not delete a branch that is the
base of another open PR. If any gate is failed, pending, stale, skipped without
justification, or unclear, keep the PR Draft/HOLD and record the reason.

## Readiness gates

### 1. Scope and lineage

- Confirm the PR's exact head SHA, base branch and base SHA from GitHub and a
  fresh local fetch. Confirm the branch still targets the intended parent.
- Inspect the full diff against that base, not just the last commit. Check
  changed paths, binary additions, generated data, private identifiers,
  firmware changes, and any content inherited through a stacked branch.
- Compare the diff with the campaign's current hardware, software, and
  authorization scope. Historical evidence may be read and retained without
  making its devices current targets. A merge must not silently pull in work
  from a separate campaign.
- Check the branch dependency graph. A child PR can merge into its parent
  branch without merging that parent into its own base. Record exactly which
  edge is being completed.

### 2. Implementation and evidence

- Run the commands required by the relevant method and workflow. Record exact
  tool/runtime versions and PASS, FAIL, INCONCLUSIVE, BLOCKED, or NOT-RUN.
- For frozen research, verify raw source identities, configuration, report,
  sidecar hashes, and independent replay. Keep simulation, host execution,
  target builds, hardware execution, and physical measurement as separate
  evidence classes.
- Preserve negative results and the error mechanism. Never repair a failed
  frozen experiment by changing its threshold or source after seeing its
  holdout result; preregister a new experiment instead.
- Keep secrets, private backups, credentials and unnecessary unique device
  identifiers out of public Git. Link larger evidence bundles by hash and
  durable artifact location.
- State limitations beside the result. A relative receiver response or
  firmware status is not independent RF power, spectral, clock, sensitivity,
  compliance, or calibration evidence.

### 3. Reproducibility and CI

- All required hosted workflows must finish **successfully at the exact PR
  head SHA**, with the intended base SHA unchanged. Check each matrix job, not
  only the parent workflow label.
- Run independent oracles and focused regressions for new scientific logic.
  A hosted build does not prove target execution; a host test does not prove
  physical behavior.
- If a freeze hashes source bytes, pin every hash-bound text path to a
  canonical line ending in `.gitattributes` and test a clean Windows checkout
  with `core.autocrlf=true` plus the hosted Linux checkout. Do not update a
  frozen hash merely to hide a checkout mismatch.
- After any code, documentation, workflow, base, or generated-artifact change,
  confirm the final PR head and rerun every check affected by that change.
  Earlier green runs do not qualify a later head.

### 4. Review, authorization, and PR state

- Review the complete diff and unresolved comments. State the result and any
  residual limitations in the PR body and the parent issue.
- Verify GitHub's current mergeability, required checks, review requirements,
  and protection/ruleset status. Do not assume settings from an earlier
  branch or another PR. If GitHub does not enforce a requirement, enforce it
  manually before merging.
- Obtain explicit owner authorization for the specific PR, exact intended
  target and conditional scope. Permission for one PR does not authorize its
  ancestors, siblings, unrelated PRs, or later changes.
- Convert Draft to Ready only after the gates are satisfied. Keep the PR in
  Draft/HOLD if its base or scope is uncertain.

## Deliberate merge procedure

1. Fetch and record the exact candidate head and base SHA. Confirm neither has
   moved since review; inspect `git diff <base>...<head>` and the PR's current
   mergeability one last time.
2. Confirm every readiness gate above is complete and the conditional owner
   authorization covers this exact PR and target. Immediately before the
   merge, re-read and record both the PR head and base SHAs. Do not merge while
   either branch is being updated; if the base moved during final qualification,
   stop and revalidate against the new base.
3. For a child-to-parent stack merge, prefer a normal merge commit so the
   child history remains visible to downstream PRs. Squash or rebase changes
   ancestry; use either only after checking every dependent branch and
   requalifying the resulting head.
4. Merge manually, bound to the qualified head SHA. For example, after review
   and all green checks:

   ```powershell
   gh pr merge 22 --merge --match-head-commit <qualified-head-sha>
   ```

   Do not add `--auto`, `--admin`, or `--delete-branch` for a stacked
   experimental PR. Use the UI only if it presents the same deliberate,
   exact-head merge.
5. Verify GitHub marks only that PR merged and record the resulting merge
   commit SHA. Inspect the merge commit's parents to confirm its first parent
   is the reviewed base SHA and its second parent is the qualified PR head.
   Verify the parent branch moved as intended, then re-check the parent PR's
   diff, base/head SHAs and CI. A child merge does not complete or authorize
   the parent merge.
6. Update the PR body, the epic and parent issue, `docs/ROADMAP.md`, and
   `docs/EVIDENCE.md` with exact links, result classification, checks, merge
   method/SHA, and remaining gates. Preserve the Draft/HOLD state of every
   unrelated PR.

If a wrong or unsafe merge occurs, stop further integration and preserve the
branch state. Prepare a reviewed revert commit or corrective PR; do not force
reset a shared branch without separate explicit authorization.

## Current PR stack snapshot — 2026-12-04

All ten open PRs in this snapshot are Draft. Arrows mean “merge this child PR
into the branch represented by the parent PR”; they are topology, not
authorization:

```mermaid
flowchart TD
  P25[PR #25 integration] --> P23[PR #23 development]
  P23 --> P20[PR #20 spool preparation]
  P22[PR #22 receiver inference] --> P21[PR #21 synthesis]
  P21 --> P20
  P20 --> P19[PR #19 PSRAM]
  P19 --> P16[PR #16 initial implementation]
  P16 --> MAIN[main]
  P18[PR #18 dual-crystal plan] --> MAIN
  P24[PR #24 waveform] --> P11[PR #11 Bytebang TV]
  P11 --> MAIN
```

| PR | Head branch | Current base branch | Scope note |
|---:|---|---|---|
| #25 | `integration/s3-pipeline-qualification-001` | `development/s3-sustained-sdr-pipeline-001` | Separate S3 campaign |
| #24 | `renaissance/bytebang-waveform-002` | `mission/bytebang-tv-001` | Separate waveform campaign |
| #23 | `development/s3-sustained-sdr-pipeline-001` | `campaign/s3-spool-preparation` | Separate S3 campaign |
| #22 | `research/receiver-inference-002` | `research/sdr-renaissance-synthesis-001` | Current conditional closeout candidate |
| #21 | `research/sdr-renaissance-synthesis-001` | `campaign/s3-spool-preparation` | Parent of #22; remains independent |
| #20 | `campaign/s3-spool-preparation` | `campaign/s3-psram` | Separate S3 campaign |
| #19 | `campaign/s3-psram` | `campaign/initial-implementation` | Separate S3 campaign |
| #18 | `research/c2-dual-xtal-rx-001` | `main` | Separate planning branch |
| #16 | `campaign/initial-implementation` | `main` | Earlier ESP8266 campaign PR |
| #11 | `mission/bytebang-tv-001` | `main` | Separate waveform campaign |

PR #21 and #23 are siblings targeting the same #20 head branch. After either
one changes that base, revalidate the other against the new base before
integration. The #19 base reference also predates the current #16 head in the
2026-12-04 snapshot; reconcile it before any future merge along that path.

The physical campaign scope remains the three positively identified ESP8266
boards. The two ESP32-S3 boards are excluded from operation; the Pico/ESP8285
hybrid remains optional with separate approval boundaries. S3 history in this
branch graph does not authorize device work or merge of an S3 PR.

## RECEIVER-INFERENCE-002 conditional closeout

The owner recorded conditional permission on 2026-12-04 for a **manual merge
of PR #22 only**, after applicable tests and review pass. The approved target
is the then-current `research/sdr-renaissance-synthesis-001` base branch, not
`main`. See [epic #26](https://github.com/techrote/SDR8266/issues/26).

The pre-closeout #22 head `880be7c03f738a4d52cd75e35c72ae405d1e5c36` was a
large stacked PR with 51 commits and 459 changed paths against its base. A
path-name screen found no `s3`, `esp32`,
`esp8285`, `hybrid`, `COM16`, or `COM27` paths in that diff; the screen is not
a substitute for content review. Its base is the head branch of PR #21, whose
own base is in the historical S3 stack. Merging #22 into #21 would complete
only that child-to-parent edge; it would not merge #21, #20, #19, or #16.

The content review classified the 459 paths as 312 evidence, 77 research, 38
tests, 17 Python, 8 tools, 2 workflows, 2 documentation files, and root
metadata. No changed path is under `specimens/`. The branch includes retained
physical Board-A/Board-B E4 holdout captures and guarded host provisioning,
restore, and capture tooling; it must not be summarized as entirely
offline-only. Those existing physical records/tool paths concern the
authorized ESP8266 campaign. The latest timing/aperture/phase batch itself is
synthetic-only and used no board, serial port, seed draw, capture, or RF. The
changed evidence JSON/JSONL contains no chip-ID, MAC, serial-number, USB-serial,
or hardware-ID fields.

That identifier scan covered structured JSON/JSONL fields, not every byte of
the retained raw capture payloads. The diff includes prior ESP8266 E4 sample
payloads; the structured-field scan does not prove that all sample content is
free of unintended ambient signals. This is a retained-evidence review limit,
not a new physical operation in this closeout.

A fresh review of the corrected candidate found 460 changed paths: the same
312 evidence, 77 research, 38 tests, 17 Python, 8 tools, and 2 workflow paths,
now with 3 documentation paths plus root metadata. The delta from the earlier
review is documentation, canonical-line-ending/frozen-result correction, and
whitespace-check handling; it does not change firmware or the guarded physical
operation paths. The exact candidate head, base, and per-job CI disposition are
tracked in epic #26 and must be refreshed there whenever either ref changes.

The physical tool paths require explicit operator commands, exact role/plan
inputs, and selected endpoint/profile checks; their capture and restoration
commands are separate. However, a wrongly mapped compatible CH340 endpoint can
be opened for INFO before the ESP8266 firmware identity check rejects it, and
opening may reset that target. Physical use therefore requires a freshly
verified ESP8266 port map established before invoking these tools. Never pass
COM16, COM27, or an unverified endpoint; no device tool was invoked for this
closeout.

At head `880be7c03f738a4d52cd75e35c72ae405d1e5c36`, Linux CI exposed a
source-identity failure because `specimens/rx/src/main.cpp` lacked an
explicit LF checkout rule. The working-tree bytes differed between Windows
and Linux even though the Git blob was unchanged. The remediation pins that
source to LF and regenerates dependent freezes and results; the corrected
head must still pass all exact-head checks before the conditional merge can
be exercised. A passing test suite does not waive scope review or base/head
reconciliation.

The full-base whitespace check initially treated retained evidence CRLF bytes
as trailing spaces because the repository intentionally marks `evidence/**`
as `-text`. The closeout adds `whitespace=cr-at-eol` to that same rule,
preserving every evidence byte while making the full-diff check meaningful;
it also removes one extra blank line at EOF in the changed holdout provisioner.
The base-to-working-tree `git diff --check` then passes without normalizing
physical evidence.

The authorized child merge completes only PR #22 into PR #21's branch. PR #21
must remain open and Draft/HOLD afterward; its own diff, qualification,
authorization, and any later mergedown are separate gates. Do not mark #21 ready
or merge it as part of this closeout.


## PR #28 - Board C evidence builder and conditional mergedown - 2026-12-04

PR #28 (`research/e4-board-c-session-builder-001`) targets PR #21's
`research/sdr-renaissance-synthesis-001` branch at checkpoint
`091a2c5d335e352c4fa32676c0b267786b6e235e`. At baseline head
`25af3f5bf7282a01483cef31e705c62e9a2346aa`, push qualification
[47324913722](https://github.com/techrote/SDR8266/actions/runs/47324913722), PR
qualification [47324921735](https://github.com/techrote/SDR8266/actions/runs/47324921735),
and Windows/Ubuntu offline lab
[47324921732](https://github.com/techrote/SDR8266/actions/runs/47324921732)
all passed. The next commit adds passive PnP inventory, current sanitized
identity/inventory receipts, and this documentation update; that combined head
must pass its own exact-head checks before PR closeout.

The physical Board C/right session completed 36/36 rows with acquisition
integrity PASS; prepare/restore/postrun checks passed and all original images
were restored with radios off. The pinned physical receipt replay fails at
Board A `restore_classify/verified` because all three classification events
omit required radio-off fields. Session finalization is BLOCKED and scientific
inference is NOT RUN. A separate audit found stale generic CF32 metadata hashes
in all 36 sidecars. Prospective code fixes both defects, but it cannot alter the
frozen historical receipts or authorize a repeat solely to repair the evidence
path. The active continuation and `docs/EVIDENCE.md` link the raw records and
diagnostics.

The new Windows inventory path runs only present-only PnP enumeration and
does not open serial ports or infer board aliases. The 11:44Z v2 receipt records
COM21/12/24/28 as CH340 candidates and COM16/27 as excluded S3-class devices.
An independent review prompted a privacy refinement: v3 parses friendly names
only long enough to extract COM locators and then discards them. Its 12:18Z
receipt records the same six ports without customized names and distinguishes
unopened endpoints from unobserved radio state. The fresh INFO-only receipt
confirms A/B/C and radio-off state. Board B TX-clock readback remains
unavailable. Ceiling/rail/cable geometry remains an unisolated covariate.
Nine focused inventory tests pass. A local full-suite attempt was interrupted
in the existing timing-aperture oracle with no completion summary; exact-head
hosted qualification remains required.

PR #28 and parent PR #21 remain open Draft/HOLD. Existing conditional merge
authorization for PR #22 is specific to #22 and does not authorize #28. After
the final head's exact checks and complete diff review pass, request explicit
owner authorization for a manual child-to-parent merge of PR #28 into PR #21's
current base only. Do not mark it ready, enable auto-merge, or merge any parent
or sibling PR as part of this child closeout.
