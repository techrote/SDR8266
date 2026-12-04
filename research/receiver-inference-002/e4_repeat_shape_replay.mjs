import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { decode } from './core.mjs';
import { normalizePayloadTail, analyzeRepeatedShape } from './repeat_shape.mjs';
import { preambleReceiver } from '../../tools/research_estimator_dsp.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const labRoot = path.resolve(here, '../..');
const EXPECTED_REVISION = 'c3bc9bcd3965abac5e473c1eeee44645ece54b03';
const EXPECTED_GROUP = 'randomized_matrix';
const EXPECTED_GAIN_PROFILE = 'sp8esa-rf0-vga0';
const PROFILE_FRAMES = new Map([
  [0, '55d301a5f5'],
  [1, '55d3023c0c'],
  [2, '55d3039646'],
]);
const RECEIVER_OPTIONS = { aperture: 0.6, minimumScore: 0.65, clockRange: 0.03, clockSteps: 61 };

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

function close(left, right, tolerance = 1e-9) {
  return Number.isFinite(left) && Number.isFinite(right)
    && Math.abs(left - right) <= tolerance * Math.max(1, Math.abs(left), Math.abs(right));
}

function stableValue(value) {
  if (Array.isArray(value)) return value.map(stableValue);
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.keys(value).sort().map((key) => [key, stableValue(value[key])]));
  }
  return value;
}

function stableCompare(actual, expected) {
  if (JSON.stringify(stableValue(actual)) !== JSON.stringify(stableValue(expected))) {
    throw new Error('verified replay differs from committed receipt');
  }
}

function blockFromPath(filePath) {
  const match = /block0([1-3])-frame([0-2])-/i.exec(filePath);
  if (!match) throw new Error(`randomized matrix path lacks a valid block/profile: ${filePath}`);
  return { block: Number(match[1]), filenameProfile: Number(match[2]) };
}

function checkCaptureMetadata(capture, input, block, archiveRole) {
  const e4 = capture.e4_series;
  if (!e4 || e4.raw_sha256.toLowerCase() !== input.sha256.toLowerCase()
    || e4.sample_count !== input.sample_count || !close(e4.sample_rate_hz_derived, input.sample_rate)
    || e4.sample_stride !== 4) {
    throw new Error(`capture sidecar/E4 identity mismatch: ${input.path}`);
  }
  if (capture.receiver_prepared_before_capture !== true
    || capture.receiver_gain_profile_requested !== EXPECTED_GAIN_PROFILE
    || capture.receiver_preparation?.gain_profile !== EXPECTED_GAIN_PROFILE
    || capture.receiver_preparation?.readback_verified !== true
    || capture.receiver_preparation.rf_gain_code !== 0
    || capture.receiver_preparation.vga_gain_code !== 0) {
    throw new Error(`capture receiver preparation mismatch: ${input.path}`);
  }
  if (archiveRole === 'active') {
    const control = capture.transmission_control;
    const config = control?.configuration;
    if (!config || config.frame_profile_id !== input.profile
      || config.frame_hex?.toLowerCase() !== input.expected.toLowerCase()
      || !control.frame_complete_verified || !control.start_verified || !control.stop_verified
      || control.final_info?.radio !== 'off' || control.final_info?.shutdown_checks_passed !== true) {
      throw new Error(`active source metadata mismatch or unsafe final state: ${input.path}`);
    }
  } else if (capture.transmitter_state_verified_off !== true || capture.firmware?.radio !== 'off') {
    throw new Error(`source-off control was not verified: ${input.path}`);
  }
  if (block < 1 || block > 3) throw new Error(`invalid block ${block}`);
}

function analyze(synthesisRoot) {
  const archivePath = path.join(here, 'archive.json');
  const archiveBytes = fs.readFileSync(archivePath);
  const archive = JSON.parse(archiveBytes.toString('utf8'));
  const inputManifestPath = path.join(labRoot, 'evidence/derived/sdr-renaissance-001/dsp-inputs.json');
  const inputManifestBytes = fs.readFileSync(inputManifestPath);
  const inputManifest = JSON.parse(inputManifestBytes.toString('utf8'));
  if (inputManifest.source_commit !== EXPECTED_REVISION
    || JSON.stringify(inputManifest.receiver_options) !== JSON.stringify(RECEIVER_OPTIONS)) {
    throw new Error('DSP input manifest revision or preamble receiver options changed');
  }

  const archiveRows = archive.records.filter((row) => row.format === 'e4u32' && row.group === EXPECTED_GROUP);
  const inputs = inputManifest.receivers.filter((row) => row.label === EXPECTED_GROUP);
  if (archiveRows.length !== 18 || inputs.length !== 18) throw new Error('expected exactly 18 randomized-matrix E4 records');
  const archiveByPath = new Map(archiveRows.map((row) => [row.path, row]));
  if (archiveByPath.size !== archiveRows.length) throw new Error('duplicate randomized-matrix archive path');

  const normalizedRecords = [];
  const records = [];
  const cells = new Map();
  for (const input of inputs) {
    const archived = archiveByPath.get(input.path);
    const archiveRole = input.role === 'baseline' ? 'off' : input.role;
    const { block, filenameProfile } = blockFromPath(input.path);
    if (!archived || !PROFILE_FRAMES.has(input.profile)
      || input.expected.toLowerCase() !== PROFILE_FRAMES.get(input.profile)
      || filenameProfile !== input.profile
      || archived.revision !== EXPECTED_REVISION || archived.root !== 'synthesis'
      || archived.group !== EXPECTED_GROUP || archived.role !== archiveRole
      || archived.count !== input.sample_count || archived.sha256.toLowerCase() !== input.sha256.toLowerCase()
      || !close(archived.reportedSampleRate, input.sample_rate)
      || !archived.pair.includes(`block0${block}-frame${input.profile}-`)) {
      throw new Error(`archive/DSP input metadata mismatch: ${input.path}`);
    }
    const bytes = safeRead(synthesisRoot, archived.path, archived.sha256);
    const samples = decode(bytes, archived.format);
    if (samples.length !== archived.count) throw new Error(`E4 sample-count mismatch: ${input.path}`);
    const captureBytes = safeRead(synthesisRoot, input.capture, input.capture_receipt_sha256);
    const capture = JSON.parse(captureBytes.toString('utf8'));
    checkCaptureMetadata(capture, input, block, archiveRole);

    const receiver = preambleReceiver(samples, input.sample_rate, RECEIVER_OPTIONS);
    if (!Array.isArray(receiver.levels) || receiver.levels.length !== 40
      || !Number.isFinite(receiver.frame_start_sample) || !Number.isFinite(receiver.period_samples)) {
      throw new Error(`header-only alignment did not produce a complete 40-symbol frame: ${input.path}`);
    }
    const tail = normalizePayloadTail(receiver.levels, receiver.threshold, receiver.mark_minus_space);
    const role = archiveRole === 'active' ? 'active' : 'off';
    const cellKey = `${block}:${input.profile}`;
    if (!cells.has(cellKey)) cells.set(cellKey, []);
    cells.get(cellKey).push({ role, pair: archived.pair });
    normalizedRecords.push({ block, profile: input.profile, role, tail });
    records.push({
      block,
      profile: input.profile,
      role,
      path: archived.path,
      sha256: archived.sha256.toLowerCase(),
      sample_count: archived.count,
      sample_rate_hz_reported: input.sample_rate,
      capture_sidecar: input.capture,
      capture_sidecar_sha256: input.capture_receipt_sha256.toLowerCase(),
      header_fit: {
        candidates: receiver.candidates,
        start_sample: receiver.frame_start_sample,
        period_samples: receiver.period_samples,
        clock_factor: receiver.clock_factor,
        score: receiver.preamble_sync_correlation,
        header_errors: receiver.header_errors,
        accepted: receiver.header_accepted,
        threshold: receiver.threshold,
        mark_minus_space: receiver.mark_minus_space,
      },
    });
  }

  if (cells.size !== 9) throw new Error(`expected all nine block/profile cells; got ${cells.size}`);
  for (const [key, members] of cells) {
    if (members.length !== 2 || members.filter((row) => row.role === 'active').length !== 1
      || members.filter((row) => row.role === 'off').length !== 1
      || members[0].pair !== members[1].pair) {
      throw new Error(`invalid matched active/off cell ${key}`);
    }
  }
  records.sort((left, right) => left.block - right.block || left.profile - right.profile
    || (left.role === right.role ? 0 : left.role === 'active' ? -1 : 1));
  const analysis = analyzeRepeatedShape(normalizedRecords);
  const methodPath = path.join(here, 'E4-REPEAT-SHAPE-METHOD.md');
  const receiverPath = path.resolve(here, '../../tools/research_estimator_dsp.mjs');
  const modulePath = path.join(here, 'repeat_shape.mjs');
  const replayPath = path.join(here, 'e4_repeat_shape_replay.mjs');
  const decoderPath = path.join(here, 'core.mjs');
  const oraclePath = path.resolve(labRoot, 'tests/e4_repeat_shape_oracle.py');
  const sourceIdentity = (file) => ({
    path: path.relative(labRoot, file).replaceAll(path.sep, '/'),
    sha256: canonicalTextSha256(fs.readFileSync(file)),
  });
  return {
    schema: 'sdr8266-e4-repeat-shape-replay-v1',
    claim_class: 'RETROSPECTIVE_DESCRIPTIVE_ONLY',
    physical_operations: 'NOT_RUN',
    hardware_accessed: false,
    radio_emission: false,
    inputs: {
      synthesis_revision: EXPECTED_REVISION,
      archive_manifest: {
        path: 'research/receiver-inference-002/archive.json',
        sha256: canonicalTextSha256(archiveBytes),
      },
      dsp_input_manifest: {
        path: 'evidence/derived/sdr-renaissance-001/dsp-inputs.json',
        sha256: canonicalTextSha256(inputManifestBytes),
      },
      group: EXPECTED_GROUP,
      records: records.length,
      active_records: records.filter((row) => row.role === 'active').length,
      matched_off_records: records.filter((row) => row.role === 'off').length,
      block_profile_cells: cells.size,
    },
    method: {
      alignment: 'one pinned fixed-clock preambleReceiver fit per record; known 16-bit 55 D3 header only; 61 periods across ±3%, 60% aperture',
      feature: '24 payload-symbol aperture means normalized by the same record header threshold and signed mark-minus-space span',
      holdout: 'leave one entire block out; each profile template averages two active tails from the other blocks',
      controls: 'same-block/profile source-off record and both wrong-profile active templates; no payload-assisted alignment',
      interpretation: 'sample-index-derived descriptive shape only; no timing calibration, p-values, binary outcome or receiver/RF claim',
    },
    source_files: [methodPath, receiverPath, decoderPath, modulePath, replayPath, oraclePath].map(sourceIdentity),
    records,
    analysis,
  };
}

function main(args) {
  if (args.length !== 2 && args.length !== 4) {
    throw new Error('usage: node e4_repeat_shape_replay.mjs OUTPUT.json SYNTHESIS_ROOT [--verify EXPECTED.json]');
  }
  const [output, synthesisRoot, flag, verifyPath] = args;
  if (args.length === 4 && flag !== '--verify') throw new Error('expected --verify EXPECTED.json');
  const receipt = analyze(synthesisRoot);
  if (verifyPath) {
    const expected = JSON.parse(fs.readFileSync(path.resolve(labRoot, verifyPath), 'utf8'));
    stableCompare(receipt, expected);
  }
  const destination = path.resolve(labRoot, output);
  fs.mkdirSync(path.dirname(destination), { recursive: true });
  fs.writeFileSync(destination, `${JSON.stringify(receipt, null, 2)}\n`, { encoding: 'utf8', flag: 'wx' });
  console.log(`Wrote ${receipt.records.length} source-verified randomized-matrix E4 records to ${path.relative(labRoot, destination)}`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main(process.argv.slice(2));
}
