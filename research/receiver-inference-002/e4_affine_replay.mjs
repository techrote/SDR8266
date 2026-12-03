import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { decode } from './core.mjs';
import { preambleReceiver } from '../../tools/research_estimator_dsp.mjs';
import { AFFINE_METHOD, countPerRecordRescues, preambleAffineReceiver } from './e4_affine.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const labRoot = path.resolve(here, '../..');
const EXPECTED_REVISION = 'c3bc9bcd3965abac5e473c1eeee44645ece54b03';
const EXPECTED_GAIN_PROFILE = 'sp8esa-rf0-vga0';
const GROUPS = ['evening_failure_0', 'evening_failure_1', 'evening_failure_2'];

function sha256(bytes) {
  return createHash('sha256').update(bytes).digest('hex');
}

function canonicalTextSha256(bytes) {
  return sha256(Buffer.from(bytes.toString('utf8').replace(/\r\n/g, '\n'), 'utf8'));
}

function safeRead(root, relativePath, expectedHash) {
  if (path.isAbsolute(relativePath) || relativePath.split(/[\\/]/).includes('..')) {
    throw new Error(`source path must stay within donor root: ${relativePath}`);
  }
  const rootPath = path.resolve(root);
  const absolute = path.resolve(rootPath, relativePath);
  const relative = path.relative(rootPath, absolute);
  if (relative.startsWith('..') || path.isAbsolute(relative)) throw new Error(`source path escape: ${relativePath}`);
  const bytes = fs.readFileSync(absolute);
  if (sha256(bytes) !== expectedHash.toLowerCase()) throw new Error(`SHA-256 mismatch: ${relativePath}`);
  return bytes;
}

function close(a, b) {
  return Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a), Math.abs(b));
}

function stableCompare(actual, expected, location = '$') {
  if (typeof actual === 'number' && typeof expected === 'number') {
    if (!close(actual, expected)) throw new Error(`numeric receipt mismatch at ${location}`);
    return;
  }
  if (actual === null || expected === null || typeof actual !== 'object' || typeof expected !== 'object') {
    if (actual !== expected) throw new Error(`receipt mismatch at ${location}`);
    return;
  }
  const actualKeys = Object.keys(actual).sort();
  const expectedKeys = Object.keys(expected).sort();
  if (JSON.stringify(actualKeys) !== JSON.stringify(expectedKeys)) throw new Error(`receipt shape mismatch at ${location}`);
  for (const key of actualKeys) stableCompare(actual[key], expected[key], `${location}.${key}`);
}

function pickCaptureMetadata(capture) {
  const rx = capture.firmware ?? {};
  const tx = capture.transmission_control?.firmware ?? {};
  const preparation = capture.receiver_preparation ?? {};
  return {
    receiver_firmware_version: rx.version ?? null,
    iq_estimator_mode_reported: rx.iq_estimator_mode ?? capture.iq_estimator_mode ?? null,
    startup_info_radio_state: rx.radio ?? null,
    startup_info_gain_state: rx.rx_gain_state ?? null,
    startup_info_default_profile: rx.rx_gain_capture_profile ?? null,
    requested_gain_profile: capture.receiver_gain_profile_requested ?? null,
    prepared_before_capture: capture.receiver_prepared_before_capture ?? null,
    capture_preparation: {
      gain_profile: preparation.gain_profile ?? null,
      readback_verified: preparation.readback_verified ?? null,
      rf_gain_code: preparation.rf_gain_code ?? null,
      vga_gain_code: preparation.vga_gain_code ?? null,
    },
    transmitter_firmware_version_recorded: tx.version ?? null,
  };
}

function summarize(rows, model, role) {
  const selected = rows.filter((row) => row.role === role);
  return {
    records: selected.length,
    header_accepted: selected.filter((row) => row[model].header_accepted).length,
    crc_valid_after_single_lock: selected.filter((row) => row[model].crc_valid_after_single_lock).length,
    exact_expected_tail_with_accepted_header: selected.filter((row) => row[model].expected_tail_match).length,
    exact_expected_frame_with_accepted_header: selected.filter((row) => row[model].exact_frame_match).length,
  };
}

function analyze(synthesisRoot, esp8266Root) {
  const archiveBytes = fs.readFileSync(path.join(here, 'archive.json'));
  const archive = JSON.parse(archiveBytes.toString('utf8'));
  const inputManifestPath = path.join(labRoot, 'evidence/derived/sdr-renaissance-001/dsp-inputs.json');
  const inputManifestBytes = fs.readFileSync(inputManifestPath);
  const inputManifest = JSON.parse(inputManifestBytes.toString('utf8'));
  if (inputManifest.source_commit !== EXPECTED_REVISION) throw new Error('unexpected DSP input source revision');

  const archiveRows = archive.records.filter((row) => row.format === 'e4u32' && GROUPS.includes(row.group));
  const inputs = inputManifest.receivers.filter((row) => GROUPS.includes(row.label));
  if (archiveRows.length !== 18 || inputs.length !== 18) throw new Error('expected exactly 18 evening E4 records');
  const archiveByPath = new Map(archiveRows.map((row) => [row.path, row]));
  if (archiveByPath.size !== archiveRows.length) throw new Error('duplicate archive path');

  const roots = { synthesis: synthesisRoot, esp8266: esp8266Root };
  const records = inputs.map((input) => {
    const archived = archiveByPath.get(input.path);
    if (!archived) throw new Error(`DSP input absent from E4 archive: ${input.path}`);
    const archiveRole = input.role === 'baseline' ? 'off' : input.role;
    if (archived.revision !== EXPECTED_REVISION || archived.root !== 'synthesis'
      || archived.group !== input.label || archived.role !== archiveRole
      || archived.count !== input.sample_count || archived.sha256.toLowerCase() !== input.sha256.toLowerCase()
      || !close(archived.reportedSampleRate, input.sample_rate)) {
      throw new Error(`archive/DSP input metadata mismatch: ${input.path}`);
    }
    if (!/^[0-9a-f]{10}$/i.test(input.expected)) throw new Error(`invalid expected frame: ${input.path}`);
    const dataBytes = safeRead(roots[archived.root], archived.path, archived.sha256);
    const samples = decode(dataBytes, 'e4u32');
    if (samples.length !== archived.count) throw new Error(`E4 sample-count mismatch: ${input.path}`);

    const captureBytes = safeRead(roots[archived.root], input.capture, input.capture_receipt_sha256);
    const capture = JSON.parse(captureBytes.toString('utf8'));
    const e4 = capture.e4_series;
    if (!e4 || e4.raw_sha256.toLowerCase() !== archived.sha256.toLowerCase()
      || e4.sample_count !== archived.count || !close(e4.sample_rate_hz_derived, input.sample_rate)) {
      throw new Error(`capture sidecar/E4 identity mismatch: ${input.path}`);
    }
    const preparation = capture.receiver_preparation;
    if (capture.receiver_prepared_before_capture !== true
      || capture.receiver_gain_profile_requested !== EXPECTED_GAIN_PROFILE
      || preparation?.gain_profile !== EXPECTED_GAIN_PROFILE
      || preparation?.readback_verified !== true
      || preparation.rf_gain_code !== 0 || preparation.vga_gain_code !== 0) {
      throw new Error(`capture gain-preparation readback mismatch: ${input.path}`);
    }
    const configuredFrame = capture.transmission_control?.configuration?.frame_hex;
    if (input.role === 'active' && configuredFrame && configuredFrame.toLowerCase() !== input.expected.toLowerCase()) {
      throw new Error(`active expected-frame metadata mismatch: ${input.path}`);
    }

    const fixed = preambleReceiver(samples, input.sample_rate);
    const affine = preambleAffineReceiver(samples, input.sample_rate);
    const score = (receiver) => ({
      ...receiver,
      expected_tail_match: !!receiver.header_accepted
        && receiver.tail_hex?.toLowerCase() === input.expected.slice(4).toLowerCase(),
      exact_frame_match: !!receiver.header_accepted
        && receiver.decoded_hex?.toLowerCase() === input.expected.toLowerCase()
        && !!receiver.crc_valid_after_single_lock,
    });
    return {
      group: input.label,
      pair: archived.pair,
      role: archiveRole,
      revision: archived.revision,
      path: archived.path,
      sha256: archived.sha256,
      sample_count: archived.count,
      reported_cadence_hz: input.sample_rate,
      expected_frame_used_for_post_lock_scoring_only: input.expected.toLowerCase(),
      capture_sidecar: input.capture,
      capture_sidecar_sha256: input.capture_receipt_sha256,
      recorded_configuration: pickCaptureMetadata(capture),
      fixed_clock_header_only: score(fixed),
      affine_clock_header_only: score(affine),
    };
  }).sort((a, b) => {
    if (a.group !== b.group) return a.group < b.group ? -1 : 1;
    if (a.pair !== b.pair) return a.pair < b.pair ? -1 : 1;
    return a.role === b.role ? 0 : a.role === 'active' ? -1 : 1;
  });

  const expectedPairs = new Map();
  for (const row of records) {
    const key = `${row.group}\n${row.pair}`;
    if (!expectedPairs.has(key)) expectedPairs.set(key, []);
    expectedPairs.get(key).push(row);
  }
  if (expectedPairs.size !== 9) throw new Error('expected exactly nine matched evening pairs');
  const pairs = [];
  for (const [key, members] of expectedPairs) {
    const active = members.find((row) => row.role === 'active');
    const off = members.find((row) => row.role === 'off');
    if (members.length !== 2 || !active || !off || active.expected_frame_used_for_post_lock_scoring_only !== off.expected_frame_used_for_post_lock_scoring_only) {
      throw new Error(`invalid active/off pair: ${key.replace('\n', ':')}`);
    }
    pairs.push({
      group: active.group,
      pair: active.pair,
      baseline_active_tail_recovered: active.fixed_clock_header_only.expected_tail_match,
      affine_active_tail_recovered: active.affine_clock_header_only.expected_tail_match,
      baseline_active_exact_frame_recovered: active.fixed_clock_header_only.exact_frame_match,
      affine_active_exact_frame_recovered: active.affine_clock_header_only.exact_frame_match,
      affine_new_active_exact_frame_recovery: active.affine_clock_header_only.exact_frame_match
        && !active.fixed_clock_header_only.exact_frame_match,
      baseline_off_crc_valid_false_accept: off.fixed_clock_header_only.crc_valid_after_single_lock,
      affine_off_crc_valid_false_accept: off.affine_clock_header_only.crc_valid_after_single_lock,
      affine_off_expected_tail_match: off.affine_clock_header_only.expected_tail_match,
    });
  }

  const groupSummary = GROUPS.map((group) => {
    const rows = records.filter((row) => row.group === group);
    const groupPairs = pairs.filter((row) => row.group === group);
    return {
      group,
      matched_pairs: groupPairs.length,
      fixed_clock: {
        active: summarize(rows, 'fixed_clock_header_only', 'active'),
        off: summarize(rows, 'fixed_clock_header_only', 'off'),
      },
      affine_clock: {
        active: summarize(rows, 'affine_clock_header_only', 'active'),
        off: summarize(rows, 'affine_clock_header_only', 'off'),
      },
      affine_new_active_exact_frame_recoveries: groupPairs.filter((row) => row.affine_new_active_exact_frame_recovery).length,
      matched_off_crc_valid_false_accepts: groupPairs.filter((row) => row.affine_off_crc_valid_false_accept).length,
    };
  });
  const baselineActiveExactFrameRecoveries = records.filter((row) => row.role === 'active'
    && row.fixed_clock_header_only.exact_frame_match).length;
  const affineActiveExactFrameRecoveries = records.filter((row) => row.role === 'active'
    && row.affine_clock_header_only.exact_frame_match).length;
  const affineOffCrcValid = records.filter((row) => row.role === 'off'
    && row.affine_clock_header_only.crc_valid_after_single_lock).length;
  const newAffineExactFrameRecoveries = countPerRecordRescues(pairs.map((row) => ({
    baseline: row.baseline_active_exact_frame_recovered,
    candidate: row.affine_active_exact_frame_recovered,
  })));

  const algorithmPath = path.join(here, 'e4_affine.mjs');
  const replayPath = path.join(here, 'e4_affine_replay.mjs');
  const baselinePath = path.resolve(here, '../../tools/research_estimator_dsp.mjs');
  const methodPath = path.join(here, 'E4-AFFINE-METHOD.md');
  const sourceIdentity = (file) => ({
    path: path.relative(labRoot, file).replaceAll(path.sep, '/'),
    sha256: canonicalTextSha256(fs.readFileSync(file)),
  });
  return {
    schema: 'sdr8266-e4-affine-clock-replay-v1',
    claim_class: 'RETROSPECTIVE_DESCRIPTIVE_SENSITIVITY',
    physical_operations: 'NOT_RUN',
    hardware_accessed: false,
    radio_emission: false,
    inputs: {
      synthesis_revision: EXPECTED_REVISION,
      archive_manifest: { path: 'research/receiver-inference-002/archive.json', sha256: canonicalTextSha256(archiveBytes) },
      decoder_input_manifest: {
        path: 'evidence/derived/sdr-renaissance-001/dsp-inputs.json',
        sha256: canonicalTextSha256(inputManifestBytes),
      },
      groups: GROUPS,
      records: records.length,
      matched_pairs: pairs.length,
    },
    method: {
      ...AFFINE_METHOD,
      baseline: 'preamble-only-1: 61 constant periods, one header correlation lock, one tail/CRC decode',
      nominal_period_source: 'per-record reported E4 cadence multiplied by 30 ms; derived, not calibrated RF timing',
      training: 'known 16-bit 55 D3 header only; Pearson correlation and midpoint mark/space threshold',
      tail_decision: 'symbols 16..39 decoded once after the selected header-only fit is frozen',
      off_control: 'identical full search on each matched source-off capture; labels and expected frame excluded from fitting',
      group_handling: 'three evening firmware/configuration strata remain separate; descriptive counts only',
      stopping_rule: 'one frozen 21-point affine grid, one replay; no result-driven retuning',
    },
    source_files: [sourceIdentity(methodPath), sourceIdentity(baselinePath), sourceIdentity(algorithmPath), sourceIdentity(replayPath)],
    decision: {
      criterion: 'at least one per-record active exact-frame rescue over fixed baseline (accepted header, expected full frame, valid CRC), and zero matched-off CRC-valid accepts',
      outcome: newAffineExactFrameRecoveries > 0 && affineOffCrcValid === 0 ? 'PASS' : 'FAIL',
      broader_timing_cause: 'INCONCLUSIVE',
      baseline_active_exact_frame_recoveries: baselineActiveExactFrameRecoveries,
      affine_active_exact_frame_recoveries: affineActiveExactFrameRecoveries,
      additional_affine_active_exact_frame_recoveries: newAffineExactFrameRecoveries,
      affine_matched_off_crc_valid_candidates: affineOffCrcValid,
    },
    groups: groupSummary,
    pairs,
    records,
  };
}

function main(args) {
  if (args.length !== 3 && args.length !== 5) {
    throw new Error('usage: node e4_affine_replay.mjs OUTPUT.json SYNTHESIS_ROOT ESP8266_ROOT [--verify EXPECTED.json]');
  }
  const [output, synthesisRoot, esp8266Root, flag, verifyPath] = args;
  if (args.length === 5 && flag !== '--verify') throw new Error('expected --verify EXPECTED.json');
  const receipt = analyze(synthesisRoot, esp8266Root);
  if (verifyPath) {
    const expected = JSON.parse(fs.readFileSync(path.resolve(labRoot, verifyPath), 'utf8'));
    stableCompare(receipt, expected);
  }
  const destination = path.resolve(labRoot, output);
  fs.mkdirSync(path.dirname(destination), { recursive: true });
  fs.writeFileSync(destination, `${JSON.stringify(receipt, null, 2)}\n`, { encoding: 'utf8', flag: 'wx' });
  console.log(`Wrote ${receipt.records.length} source-verified E4 records to ${path.relative(labRoot, destination)}`);
}

if (process.argv[1] && pathToFileURL(path.resolve(process.argv[1])).href === import.meta.url) {
  main(process.argv.slice(2));
}
