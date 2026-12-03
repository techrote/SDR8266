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
const EXPECTED_ARCHIVE_SHA256 = 'cb67f9a2b9359741f4b96e444f620e729443bbc264f4f95dcd6ed9c173f27464';
const EXPECTED_INPUTS_SHA256 = '9e5fb26852bf0c69894a33800a045dd8b8b1138e6de9b4be06a1a9cd7d7a1889';
const EXPECTED_PREREG_SHA256 = '94b1b70278f1ca011f18c7480e67a87e5e1e8d5771bd46f54e09b5ab470f3663';
const PROFILE_FRAMES = new Map([
  [0, '55d301a5f5'],
  [1, '55d3023c0c'],
  [2, '55d3039646'],
]);
const RECEIVER_OPTIONS = { aperture: 0.6, minimumScore: 0.65, clockRange: 0.03, clockSteps: 61 };
const BLOCKS = [1, 2, 3];
const PROFILES = [0, 1, 2];
const BASE_RECEIPT_REL = 'research/receiver-inference-002/e4-repeat-shape-receipt.json';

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

function stableCompare(actual, expected, label) {
  if (JSON.stringify(stableValue(actual)) !== JSON.stringify(stableValue(expected))) {
    throw new Error(`${label} differs from the pinned source receipt`);
  }
}

function blockFromPath(filePath) {
  const match = /block0([1-3])-frame([0-2])-/.exec(filePath);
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

function mean(values) {
  if (values.length === 0 || !values.every(Number.isFinite)) throw new Error('cannot average empty/non-finite scores');
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function median(values) {
  if (values.length === 0 || !values.every(Number.isFinite)) throw new Error('cannot median empty/non-finite scores');
  const sorted = values.slice().sort((a, b) => a - b);
  const middle = sorted.length >> 1;
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function pearson(left, right) {
  if (left.length !== right.length || left.length < 2) throw new Error('Pearson input length mismatch');
  const leftMean = mean(left);
  const rightMean = mean(right);
  let leftEnergy = 0;
  let rightEnergy = 0;
  let crossEnergy = 0;
  for (let index = 0; index < left.length; index++) {
    const a = left[index] - leftMean;
    const b = right[index] - rightMean;
    leftEnergy += a * a;
    rightEnergy += b * b;
    crossEnergy += a * b;
  }
  const denominator = Math.sqrt(leftEnergy * rightEnergy);
  if (!(denominator > 0)) throw new Error('degenerate Pearson input');
  return Math.max(-1, Math.min(1, crossEnergy / denominator));
}

function permutations(values) {
  if (values.length === 0) return [[]];
  return values.flatMap((value, index) => permutations(values.filter((_, i) => i !== index))
    .map((rest) => [value, ...rest]));
}

function enumerateAllocations() {
  const perBlock = permutations(PROFILES);
  const allocations = [];
  for (const block1 of perBlock) {
    for (const block2 of perBlock) {
      for (const block3 of perBlock) allocations.push([block1, block2, block3]);
    }
  }
  return allocations;
}

function analyzeAllocation(cells, labelsByBlock) {
  const profileTemplates = new Map();
  for (const heldOutBlock of BLOCKS) {
    const templates = new Map();
    for (const label of PROFILES) {
      const training = [];
      for (const block of BLOCKS.filter((candidate) => candidate !== heldOutBlock)) {
        for (let slot = 0; slot < 3; slot++) {
          if (labelsByBlock[block - 1][slot] === label) {
            const pair = cells.get(`${block}:${slot}`);
            if (!pair?.active || !pair?.off) throw new Error(`missing training pair for block ${block}, slot ${slot}`);
            training.push(pair.active.tail);
          }
        }
      }
      if (training.length !== 2) throw new Error(`label ${label} has ${training.length} training tails`);
      templates.set(label, Array.from({ length: 24 }, (_, index) =>
        (training[0][index] + training[1][index]) / 2));
    }
    profileTemplates.set(heldOutBlock, templates);
  }

  const folds = [];
  for (const block of BLOCKS) {
    for (let slot = 0; slot < 3; slot++) {
      const pair = cells.get(`${block}:${slot}`);
      if (!pair?.active || !pair?.off) throw new Error(`missing held-out pair for block ${block}, slot ${slot}`);
      const assignedLabel = labelsByBlock[block - 1][slot];
      const templates = profileTemplates.get(block);
      const scoreMargins = (record) => {
        const correlations = PROFILES.map((label) => ({ label, correlation: pearson(record.tail, templates.get(label)) }));
        const own = correlations.find((row) => row.label === assignedLabel).correlation;
        const wrong = Math.max(...correlations.filter((row) => row.label !== assignedLabel).map((row) => row.correlation));
        return { correlations, own, wrong, margin: own - wrong };
      };
      const active = scoreMargins(pair.active);
      const off = scoreMargins(pair.off);
      folds.push({
        held_out_block: block,
        acquisition_slot: slot,
        observed_frame_profile: pair.profile,
        assigned_profile_label: assignedLabel,
        active: {
          correlations_by_label: active.correlations,
          own_label_correlation: active.own,
          best_wrong_label_correlation: active.wrong,
          profile_margin: active.margin,
        },
        matched_off: {
          correlations_by_label: off.correlations,
          own_label_correlation: off.own,
          best_wrong_label_correlation: off.wrong,
          profile_margin: off.margin,
        },
      });
    }
  }
  const activeMargins = folds.map((row) => row.active.profile_margin);
  const offMargins = folds.map((row) => row.matched_off.profile_margin);
  return {
    statistic: mean(activeMargins) - mean(offMargins),
    active_margin_mean: mean(activeMargins),
    active_margin_median: median(activeMargins),
    active_positive_margins: activeMargins.filter((value) => value > 0).length,
    off_margin_mean: mean(offMargins),
    off_margin_median: median(offMargins),
    off_positive_margins: offMargins.filter((value) => value > 0).length,
    fold_results: folds,
  };
}

function verifyBaseReceipt(records) {
  const receiptPath = path.join(labRoot, BASE_RECEIPT_REL);
  const receiptBytes = fs.readFileSync(receiptPath);
  const receipt = JSON.parse(receiptBytes.toString('utf8'));
  const receiptRecords = new Map(receipt.records.map((record) => [`${record.block}:${record.profile}:${record.role}`, record]));
  if (receiptRecords.size !== 18) throw new Error('pinned repeat-shape receipt does not contain 18 unique records');
  for (const record of records) {
    const expected = receiptRecords.get(`${record.block}:${record.profile}:${record.role}`);
    if (!expected) throw new Error(`record missing from prior repeat-shape receipt: ${record.path}`);
    stableCompare({
      path: record.path,
      sha256: record.sha256,
      sample_count: record.sample_count,
      capture_sidecar: record.capture_sidecar,
      capture_sidecar_sha256: record.capture_sidecar_sha256,
      header_fit: record.header_fit,
    }, {
      path: expected.path,
      sha256: expected.sha256,
      sample_count: expected.sample_count,
      capture_sidecar: expected.capture_sidecar,
      capture_sidecar_sha256: expected.capture_sidecar_sha256,
      header_fit: expected.header_fit,
    }, `header fit/input identity for ${record.path}`);
  }
  const oldAnalysis = analyzeRepeatedShape(records.map((row) => ({
    block: row.block,
    profile: row.profile,
    role: row.role,
    tail: row.tail,
  })));
  stableCompare(oldAnalysis, receipt.analysis, 'existing repeated-shape analysis');
  return { receipt, receiptBytes };
}

function analyze(synthesisRoot) {
  const archivePath = path.join(here, 'archive.json');
  const archiveBytes = fs.readFileSync(archivePath);
  const archive = JSON.parse(archiveBytes.toString('utf8'));
  const inputManifestPath = path.join(labRoot, 'evidence/derived/sdr-renaissance-001/dsp-inputs.json');
  const inputManifestBytes = fs.readFileSync(inputManifestPath);
  const inputManifest = JSON.parse(inputManifestBytes.toString('utf8'));
  const preregPath = path.join(labRoot, 'evidence/physical/link/ask-profile-matrix-preregistration-20261129T2210Z.json');
  const preregBytes = fs.readFileSync(preregPath);
  const prereg = JSON.parse(preregBytes.toString('utf8'));
  if (canonicalTextSha256(archiveBytes) !== EXPECTED_ARCHIVE_SHA256
    || canonicalTextSha256(inputManifestBytes) !== EXPECTED_INPUTS_SHA256
    || canonicalTextSha256(preregBytes) !== EXPECTED_PREREG_SHA256) {
    throw new Error('an archive, DSP input or preregistration manifest hash differs from the pinned identity');
  }
  if (inputManifest.source_commit !== EXPECTED_REVISION
    || JSON.stringify(inputManifest.receiver_options) !== JSON.stringify(RECEIVER_OPTIONS)) {
    throw new Error('DSP input manifest revision or preamble receiver options changed');
  }
  const blockProfileOrder = prereg.schedule?.block_profile_order;
  if (prereg.schedule?.random_seed !== 82661129
    || JSON.stringify(blockProfileOrder) !== JSON.stringify([[1, 2, 0], [0, 2, 1], [2, 1, 0]])) {
    throw new Error('the observed allocation differs from the pinned preregistered block order');
  }

  const archiveRows = archive.records.filter((row) => row.format === 'e4u32' && row.group === EXPECTED_GROUP);
  const inputs = inputManifest.receivers.filter((row) => row.label === EXPECTED_GROUP);
  if (archiveRows.length !== 18 || inputs.length !== 18) throw new Error('expected exactly 18 randomized-matrix E4 records');
  const archiveByPath = new Map(archiveRows.map((row) => [row.path, row]));
  if (archiveByPath.size !== archiveRows.length) throw new Error('duplicate randomized-matrix archive path');

  const cells = new Map();
  const records = [];
  for (const input of inputs) {
    const archived = archiveByPath.get(input.path);
    const archiveRole = input.role === 'baseline' ? 'off' : input.role;
    const { block, filenameProfile } = blockFromPath(input.path);
    const observedOrder = blockProfileOrder[block - 1];
    const slot = observedOrder.indexOf(input.profile);
    if (!archived || !PROFILE_FRAMES.has(input.profile)
      || input.expected.toLowerCase() !== PROFILE_FRAMES.get(input.profile)
      || filenameProfile !== input.profile || slot < 0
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
      || !receiver.levels.every(Number.isFinite)
      || !Number.isFinite(receiver.frame_start_sample) || !Number.isFinite(receiver.period_samples)) {
      throw new Error(`header-only alignment did not produce a complete 40-symbol frame: ${input.path}`);
    }
    const tail = normalizePayloadTail(receiver.levels, receiver.threshold, receiver.mark_minus_space);
    const role = archiveRole === 'active' ? 'active' : 'off';
    const record = {
      block,
      slot,
      profile: input.profile,
      role,
      path: archived.path,
      sha256: archived.sha256.toLowerCase(),
      sample_count: archived.count,
      sample_rate_hz_reported: input.sample_rate,
      capture_sidecar: input.capture,
      capture_sidecar_sha256: input.capture_receipt_sha256.toLowerCase(),
      tail,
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
    };
    const key = `${block}:${slot}`;
    if (!cells.has(key)) cells.set(key, { profile: input.profile });
    const pair = cells.get(key);
    if (pair.profile !== input.profile || pair[role]) throw new Error(`duplicate/mismatched randomized cell ${key}`);
    pair[role] = record;
    records.push(record);
  }
  if (cells.size !== 9 || [...cells.values()].some((pair) => !pair.active || !pair.off)) {
    throw new Error('the matrix does not contain nine complete matched active/off cells');
  }
  for (const [key, pair] of cells) {
    if (pair.active.capture_sidecar === pair.off.capture_sidecar) throw new Error(`active/off sidecars are not distinct: ${key}`);
  }
  records.sort((left, right) => left.block - right.block || left.slot - right.slot
    || (left.role === right.role ? 0 : left.role === 'active' ? -1 : 1));
  const base = verifyBaseReceipt(records);
  const allocations = enumerateAllocations();
  if (allocations.length !== 216 || new Set(allocations.map((row) => JSON.stringify(row))).size !== 216) {
    throw new Error('exact allocation space must contain 216 unique assignments');
  }
  const observedAllocation = blockProfileOrder;
  const observedKey = JSON.stringify(observedAllocation);
  const allocationRows = allocations.map((labelsByBlock) => ({
    labels_by_block_slot: labelsByBlock,
    ...analyzeAllocation(cells, labelsByBlock),
  }));
  const observed = allocationRows.find((row) => JSON.stringify(row.labels_by_block_slot) === observedKey);
  if (!observed) throw new Error('observed preregistered assignment missing from exact allocation space');
  const tolerance = 1e-12;
  const lowerCount = allocationRows.filter((row) => row.statistic < observed.statistic - tolerance).length;
  const tieCount = allocationRows.filter((row) => Math.abs(row.statistic - observed.statistic) <= tolerance).length;
  const greaterCount = allocationRows.filter((row) => row.statistic > observed.statistic + tolerance).length;
  const rankMin = lowerCount + 1;
  const rankMax = lowerCount + tieCount;
  const compactDistributionRows = allocationRows.map((row) => ({
    labels_by_block_slot: row.labels_by_block_slot,
    statistic: row.statistic,
    active_margin_mean: row.active_margin_mean,
    off_margin_mean: row.off_margin_mean,
    active_positive_margins: row.active_positive_margins,
    off_positive_margins: row.off_positive_margins,
  }));

  const sourceIdentity = (relativePath) => {
    const absolute = path.join(labRoot, relativePath);
    return { path: relativePath.replaceAll(path.sep, '/'), sha256: canonicalTextSha256(fs.readFileSync(absolute)) };
  };
  const sourceFiles = [
    'research/receiver-inference-002/E4-RANDOMIZATION-METHOD.md',
    'research/receiver-inference-002/E4-REPEAT-SHAPE-METHOD.md',
    'research/receiver-inference-002/e4_randomization_replay.mjs',
    'research/receiver-inference-002/e4_repeat_shape_replay.mjs',
    'research/receiver-inference-002/repeat_shape.mjs',
    'research/receiver-inference-002/core.mjs',
    'research/receiver-inference-002/e4_randomization_oracle.py',
    'tools/research_estimator_dsp.mjs',
    'tests/e4_repeat_shape_oracle.py',
  ].map(sourceIdentity);
  const matrixCells = [...cells.entries()].map(([key, pair]) => ({
    block: Number(key.split(':')[0]),
    acquisition_slot: Number(key.split(':')[1]),
    observed_profile: pair.profile,
    active_path: pair.active.path,
    active_sha256: pair.active.sha256,
    matched_off_path: pair.off.path,
    matched_off_sha256: pair.off.sha256,
  })).sort((left, right) => left.block - right.block || left.acquisition_slot - right.acquisition_slot);
  return {
    schema: 'sdr8266-e4-profile-label-randomization-audit-v1',
    claim_class: 'RETROSPECTIVE_EXPLORATORY',
    physical_operations: 'NOT_RUN',
    hardware_accessed: false,
    radio_emission: false,
    inputs: {
      synthesis_revision: EXPECTED_REVISION,
      archive_manifest: { path: 'research/receiver-inference-002/archive.json', sha256: canonicalTextSha256(archiveBytes) },
      dsp_input_manifest: { path: 'evidence/derived/sdr-renaissance-001/dsp-inputs.json', sha256: canonicalTextSha256(inputManifestBytes) },
      preregistration: { path: 'evidence/physical/link/ask-profile-matrix-preregistration-20261129T2210Z.json', sha256: canonicalTextSha256(preregBytes) },
      group: EXPECTED_GROUP,
      records: records.length,
      active_records: records.filter((row) => row.role === 'active').length,
      matched_off_records: records.filter((row) => row.role === 'off').length,
      matched_cells: cells.size,
      allocation_space: 'all 6^3 = 216 within-block profile-label permutations; each active/off pair remains together',
      observed_labels_by_block_slot: observedAllocation,
      base_repeat_shape_receipt_sha256: canonicalTextSha256(base.receiptBytes),
    },
    method: {
      alignment: 'one pinned fixed-clock preambleReceiver fit per record; known 16-bit 55 D3 header only; 61 periods across ±3%, 60% aperture',
      feature: '24 payload-symbol aperture means normalized by the same record header threshold and signed mark-minus-space span',
      held_out_scoring: 'leave one entire block out; each assigned-profile template averages two active tails from the other blocks; score both active and matched-off records against own and both wrong templates',
      statistic: 'mean(active own-label correlation minus best-wrong-label correlation) minus mean(matched-off own-label correlation minus best-wrong-label correlation), nine pairs',
      enumeration: 'lexicographic Cartesian product of the six permutations of labels 0,1,2 for each block; observed allocation is the preregistered block_profile_order',
      rank: 'ascending exact rank interval with ties within 1e-12 reported; rank describes this enumerated distribution and is not a p-value',
      interpretation: 'post hoc exploratory analysis on a retrospective profile-shape archive; no prospective confirmation, physical calibration, payload, RF or coherent-I/Q claim',
    },
    source_files: sourceFiles,
    matrix_cells: matrixCells,
    prior_repeat_shape_validation: {
      result: 'PASS',
      receipt: BASE_RECEIPT_REL,
      record_fits_and_hashes_match: true,
      original_nine_fold_replay_matches: true,
    },
    observed_allocation_result: observed,
    exact_distribution: {
      assignments: allocationRows.length,
      statistic_min: Math.min(...allocationRows.map((row) => row.statistic)),
      statistic_max: Math.max(...allocationRows.map((row) => row.statistic)),
      observed_rank_min: rankMin,
      observed_rank_max: rankMax,
      observed_tie_count: tieCount,
      strictly_lower_count: lowerCount,
      strictly_greater_count: greaterCount,
      rank_tolerance: tolerance,
      rows: compactDistributionRows,
    },
    off_control: {
      records: 9,
      mean_profile_margin: observed.off_margin_mean,
      median_profile_margin: observed.off_margin_median,
      positive_profile_margins: observed.off_positive_margins,
      observed_off_margins_by_fold: observed.fold_results.map((row) => ({
        block: row.held_out_block,
        acquisition_slot: row.acquisition_slot,
        assigned_profile_label: row.assigned_profile_label,
        profile_margin: row.matched_off.profile_margin,
      })),
      result: 'DESCRIPTIVE',
    },
    cautions: [
      'This statistic was selected after the repeated-shape outcome was known; the exact allocation rank is exploratory and not an inferential p-value.',
      'Three blocks per profile and nine active/off pairs provide only a small retrospective sample.',
      'The analysis is limited to an uncalibrated, header-aligned sample-index sequence and does not establish RF demodulation, coherent I/Q, payload recovery or a receiver transfer function.',
    ],
  };
}

export function selfTest() {
  let checks = 0;
  const check = (condition, message) => {
    checks++;
    if (!condition) throw new Error(message);
  };
  const perms = permutations(PROFILES);
  const allocations = enumerateAllocations();
  check(perms.length === 6, 'three labels have six within-block permutations');
  check(allocations.length === 216, 'three blocks have exactly 216 joint allocations');
  check(new Set(allocations.map((row) => JSON.stringify(row))).size === 216, 'allocation enumeration is unique');
  check(JSON.stringify(allocations[0]) === JSON.stringify([[0, 1, 2], [0, 1, 2], [0, 1, 2]]), 'enumeration begins with the identity allocation');
  const sine = (frequency, phase = 0) => Array.from({ length: 24 }, (_, index) => Math.sin(2 * Math.PI * frequency * index / 24 + phase));
  const profileTails = [sine(1), sine(2), sine(4)];
  const cells = new Map();
  for (const block of BLOCKS) {
    for (let slot = 0; slot < 3; slot++) {
      const profile = [1, 2, 0][slot];
      const active = profileTails[profile].map((value) => value + block * 1e-5);
      const off = sine(3, block * 1e-4 + slot * 1e-4);
      cells.set(`${block}:${slot}`, {
        profile,
        active: { tail: active },
        off: { tail: off },
      });
    }
  }
  const result = analyzeAllocation(cells, [[1, 2, 0], [1, 2, 0], [1, 2, 0]]);
  check(result.fold_results.length === 9, 'every held-out cell has active and matched-off scores');
  check(result.fold_results.every((row) => row.active.correlations_by_label.length === 3
    && row.matched_off.correlations_by_label.length === 3), 'every score uses all three templates');
  check(result.active_positive_margins === 9, 'active profile templates distinguish synthetic profile shapes');
  check(Number.isFinite(result.statistic), 'active-minus-off statistic is finite');
  const incomplete = new Map(cells);
  incomplete.delete('3:2');
  let rejected = false;
  try {
    analyzeAllocation(incomplete, [[1, 2, 0], [1, 2, 0], [1, 2, 0]]);
  } catch {
    rejected = true;
  }
  check(rejected, 'an incomplete active/off matrix fails closed');
  return { status: 'PASS', checks };
}

function main(args) {
  if (args.length === 1 && args[0] === '--self-test') {
    console.log(JSON.stringify(selfTest()));
    return;
  }
  if (args.length !== 2 && args.length !== 4) {
    throw new Error('usage: node e4_randomization_replay.mjs OUTPUT.json SYNTHESIS_ROOT [--verify EXPECTED.json] | --self-test');
  }
  const [output, synthesisRoot, flag, verifyPath] = args;
  if (args.length === 4 && flag !== '--verify') throw new Error('expected --verify EXPECTED.json');
  const receipt = analyze(synthesisRoot);
  if (verifyPath) {
    const expected = JSON.parse(fs.readFileSync(path.resolve(labRoot, verifyPath), 'utf8'));
    stableCompare(receipt, expected, 'randomization replay');
  }
  const destination = path.resolve(labRoot, output);
  fs.mkdirSync(path.dirname(destination), { recursive: true });
  fs.writeFileSync(destination, `${JSON.stringify(receipt, null, 2)}\n`, { encoding: 'utf8', flag: 'wx' });
  console.log(`Wrote a source-verified ${receipt.exact_distribution.assignments}-assignment E4 label audit to ${path.relative(labRoot, destination)}`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main(process.argv.slice(2));
}
