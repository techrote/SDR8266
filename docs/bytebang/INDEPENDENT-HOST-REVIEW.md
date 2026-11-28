# Independent host delivery and visual review

Review date: **2026-11-28**. Reviewer: the television/DSP specialist, reviewing
the principal agent's package, CLI, TUI and generated visual deliverables.

## Review outcome and scope

The inspected visuals show three distinguishable animated firmware algorithms
after independent software decoding. The portable host package can be created
from a clean source fixture, extracted without Git metadata or an ESP SDK, and
used to render, verify, replay and capture through the actual CLI and TUI.

These are **native host and model results**. They do not establish board
execution, output-pin timing, analogue signal quality, RF or physical television
reception. The package still requires Python and the pinned host dependencies;
it is not a dependency-free Windows executable.

The inspected visual files came from `dist/qualification-local-001/previews`.
That qualification receipt reports source base
`beeea433ca48be26b314eec179984bafdbf99eab` with **dirty=true**, and 90 passing
native/model cases. Therefore this visual inspection is provisional working-tree
evidence. The later published source is
`bdc7d4b5280a2ef777583fd167e2090c0d0b65bc`, tree
`b31c602ec500f067a1004217d9709f5629186fc6`; final hosted qualification and artifact
manifests must bind the release deliverables to their actual final revision.
The provisional image hashes below allow a direct comparison with those later
artifacts rather than silently promoting an earlier run.

## Actual visual inspection

The reviewer opened the nine-scene reconstructed PNG and decoded frames 0, 3,
7 and 11 from each of the three actual GIFs. A contact sheet was used to inspect
their visual progression. No generated illustration substituted for a waveform
reconstruction.

| Visual | Observed content | Assessment |
|---|---|---|
| PLASMA firmware GIF | Broad soft luminance fields and bright intersections move between frames. | Clear gradual animation and a distinct visual family. |
| GATE firmware GIF | Nested rectangular perspective structures change size/contrast around a central vanishing region. | Clear temporal change, distinct from smooth fields. |
| KALEIDO firmware GIF | Fine mirrored contours deform across the image, forming intersecting curved and diamond-like structures. | Distinct high-detail geometry; contour texture remains visible after reconstruction. |
| Host gallery | All nine labelled monochrome scenes are legible; the test card retains intensity steps and checkerboard structure. | Useful scene overview with no missing or blank tile. |
| TRAILS and PHOSPHOR gallery tiles | Related soft persistence/glow appearances in the sampled frame. | They share an aesthetic; this single-frame gallery is not evidence of their full animation histories. |

The host and embedded algorithms are independent implementations. For example,
the host GATE includes checkerboard perspective while the embedded specimen
emphasizes concentric rectangles. The matching scene names identify visual
families, not a claim of identical source pixels.

Each GIF contains **12 distinct decoded images**, with every frame declaring
40 ms duration. This is a 25-frame/s preview playback rate and a 480 ms loop,
not measured board throughput. Differences were checked after decoding the GIF
to grayscale pixels, so the evidence does not rely solely on different packed
waveform hashes.

| GIF | Distinct decoded frames | Consecutive mean absolute pixel change | Consecutive changed pixel fraction |
|---|---:|---:|---:|
| PLASMA | 12 / 12 | 2.87–2.99 LSB | 81.76–82.50% |
| GATE | 12 / 12 | 32.67–50.20 LSB | 87.18–91.20% |
| KALEIDO | 12 / 12 | 4.47–4.76 LSB | 90.57–91.23% |

These change statistics confirm animation; they are not subjective image-quality
scores or a signal-fidelity measurement. One-bit reconstruction texture remains
visible in some gradients and fine structures.

### Provisional visual artifact identities

| File | Bytes | SHA-256 |
|---|---:|---|
| `host-scenes-reconstructed.png` | 191414 | `7d9931e01206f8ad7017ecbcea2625e92986320912b1c36bf5280f3d20be5ab6` |
| `firmware-plasma-decoded.gif` | 554902 | `f9a559595bba5f0aad61e4d2c140384b44777d83c427bb63ee782b95aba13ea0` |
| `firmware-gate-decoded.gif` | 488102 | `a7442e8205e63200ae8f080cecf46a723911981f30a8e6810f4ad460961e64b5` |
| `firmware-kaleido-decoded.gif` | 669070 | `c4663d36c96d34b5f13d7fa2fe02bd70a07c963a67555de32d4bced760a9498d` |

## Portable package verification

`tests/bytebang/test_packaging.py` adds five meaningful regression cases. The
package tests create a temporary, clean Git repository containing the actual
toolkit source and the actual packaging script, then invoke that script. This
permits local pre-commit testing without weakening the real clean-source gate.
The temporary repository has its own explicitly recorded source identity.

| Case | Verified behaviour |
|---|---|
| Embedded source receipt | Declared commit/tree survive extraction, but `dirty` remains unknown and extracted file integrity is explicitly `NOT_CHECKED`. |
| Malformed embedded receipt | Invalid JSON, wrong object type and incomplete/malformed SHA fields produce unknown provenance without an uncaught attribute error. |
| Unrelated enclosing Git repository | The enclosing repository's real commit cannot be mistaken for the extracted toolkit's source. |
| Dirty-source packaging | An uncommitted tracked-source edit is rejected before a delivery directory is created. |
| Actual extracted ZIP execution | Archive hash/source receipt, expected files, relative paths and absence of Git/SDK/build directories are checked; actual render, verify, replay and TUI capture execute from the extracted package with `PYTHONPATH` removed. |

The extracted-package case independently verifies that replayed PNG pixels
equal the PNG generated from the original decoded capture. It also checks that
the TUI reports the captured TAL/GATE settings and creates its replay receipt.
No device is opened during any package test.

Executed focused result on the available Linux host:

```text
PYTHONPATH=python python3 -m unittest discover -s tests/bytebang -p 'test_packaging.py' -v
Ran 5 tests in 0.846s
OK
```

The same tests are intended for hosted Windows and Linux. A local Linux pass is
not substituted for the hosted Windows result; the final CI report supplies
those platform-specific conclusions.

### Colour CLI follow-up

The usable host interface now also exposes `chroma` and `palette` commands.
Four focused end-to-end tests in `test_cli_colour.py` passed in 1.359 seconds:

- PAL and TAL colour lines are saved as integrity-checked packed captures, then
  decoded from those actual saved bytes into source/decoded RGB strips and a
  numerical experiment receipt.
- The known 40 Mbit/s distributed-PDM PAL burst failure retains the source image,
  packed capture and a `NO_BURST` receipt. It does not fabricate a decoded image.
- False-colour palette application explicitly reports `HOST_ONLY_FALSE_COLOUR`
  and no added signal chrominance. The source waveform SHA-256 remains unchanged.
- Invalid colour pixel apertures and existing output directories are rejected.

Example finite model commands:

```bash
python tools/bytebang.py chroma --mode pal --sample-rate 80000000 --encoder sigma-delta --output dist/chroma-pal
python tools/bytebang.py chroma --mode tal-phase --sample-rate 20000000 --output dist/chroma-tal
python tools/bytebang.py chroma --mode pal --sample-rate 40000000 --encoder pdm --output dist/chroma-negative
```

`ACQUIRED` reports recovered colour coefficients rather than a fidelity PASS.
The conventional PAL output remains a single-line model with the full-colour
framing and physical limitations described in `DSP.md`.

## Review findings and corrections

The independent review identified and the principal agent corrected these
delivery risks:

- **Custom TAL replay geometry:** the TUI initially ignored the explicit custom
  receiver configuration. An 80-microsecond line/repeated-raster fixture differed
  from correctly configured replay by 70.65 LSB RMS despite synchronization lock.
  The TUI now passes the configuration and exposes the detected/declared settings.
- **Serial admission order:** the CLI initially opened a port before rejecting a
  run missing its authorization flag or expected chip/backend. Run admission and
  evidence-destination reservation now precede opening a port.
- **Embedded provenance:** a source receipt initially implied clean extracted
  files without checking their contents. It now clearly distinguishes declared
  package source from unverified extracted-file integrity, and excludes unrelated
  enclosing Git repositories.
- **Package source consistency:** the packager initially recorded a dirty tree
  but still allowed it to become a delivery archive. Host and firmware delivery
  packaging now require a clean checkout; the new test preserves this gate.

No remaining blocking defect was found in this review scope. Physical output
qualification and full conventional PAL colour framing remain separate gaps,
documented in the main DSP and hardware reports.
