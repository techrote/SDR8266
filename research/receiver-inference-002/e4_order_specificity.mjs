#!/usr/bin/env node
// Retrospective, hash-bound E4/CF32 bit-order specificity assay.
// This module reads only the fixed Board-A capture bundle; it has no device or
// network APIs. The independent implementation is e4_order_specificity_oracle.py.

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import crypto from 'node:crypto';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const FREEZE_REL = 'research/receiver-inference-002/e4_order_specificity_freeze.json';
const METHOD_REL = 'research/receiver-inference-002/E4-ORDER-SPECIFICITY-METHOD.md';
const SCRIPT_REL = 'research/receiver-inference-002/e4_order_specificity.mjs';
const ORACLE_REL = 'research/receiver-inference-002/e4_order_specificity_oracle.py';
const TEST_REL = 'tests/test_e4_order_specificity.py';

const PROFILE_FRAMES = {
  '0': '55d301a5f5',
  '1': '55d3023c0c',
  '2': '55d3039646',
};
const TRAINING_INDICES = Array.from({ length: 14 }, (_, index) => index + 1);
const TAIL_FIRST = 16;
const TAIL_COUNT = 24;
const APERTURE = 0.6;
const RANK_TOLERANCE = 1e-12;
const EXPECTED_INPUT_PATHS = [
  'research/receiver-inference-002/e4-prospective-holdout-plan.json',
  'evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.final.json',
  'evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.replay-adapter.json',
  'research/receiver-inference-002/e4-prospective-templates.json',
  'evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay-invocation.json',
  'evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay.json',
  'research/receiver-inference-002/e4-holdout-symbol-history-freeze.json',
  'research/receiver-inference-002/e4-holdout-symbol-history-result.json',
];

function fail(message) { throw new Error(message); }
function isObject(value) { return value !== null && typeof value === 'object' && !Array.isArray(value); }
function sha256(bytes) { return crypto.createHash('sha256').update(bytes).digest('hex'); }
function identity(relative) {
  return { path: relative, sha256: sha256(fs.readFileSync(path.join(ROOT, relative))) };
}
function safeRead(relative, expectedHash, label) {
  if (typeof relative !== 'string' || !relative || relative.includes('\\')
      || path.isAbsolute(relative) || path.win32.isAbsolute(relative)
      || relative.split('/').some((part) => !part || part === '.' || part === '..')
      || relative.split('/')[0].includes(':')) {
    fail(`unsafe repository-relative path for ${label}`);
  }
  const rootReal = fs.realpathSync(ROOT);
  const candidate = fs.realpathSync(path.resolve(rootReal, ...relative.split('/')));
  if (!candidate.startsWith(rootReal + path.sep)) fail(`input escapes repository root for ${label}`);
  const bytes = fs.readFileSync(candidate);
  const actual = sha256(bytes);
  if (actual.toLowerCase() !== String(expectedHash).toLowerCase()) {
    fail(`SHA-256 mismatch for ${label}: ${relative}`);
  }
  return bytes;
}
function readJsonBytes(bytes, label) {
  let parsed;
  try { parsed = JSON.parse(bytes.toString('utf8')); }
  catch (error) { fail(`invalid JSON ${label}: ${String(error)}`); }
  if (!isObject(parsed)) fail(`${label} must be a JSON object`);
  return parsed;
}
function readJson(relative, hash, label) {
  return readJsonBytes(safeRead(relative, hash, label), label);
}
function median(values) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}
function mean(values) {
  return values.length ? values.reduce((total, value) => total + value, 0) / values.length : null;
}
function frameBits(hex) {
  if (typeof hex !== 'string' || !/^[0-9a-f]{10}$/i.test(hex)) fail('profile frame must be five bytes of hex');
  const bytes = Buffer.from(hex, 'hex');
  const bits = [];
  for (const byte of bytes) for (let shift = 7; shift >= 0; shift--) bits.push((byte >> shift) & 1);
  return bits;
}
function joinRepositoryRelative(parent, child) {
  if (typeof child !== 'string' || !child || child.includes('\\') || child.startsWith('/')) {
    fail('unsafe sidecar relative path');
  }
  const relative = path.posix.normalize(path.posix.join(path.posix.dirname(parent), child));
  if (relative.startsWith('../') || relative === '..' || relative.startsWith('/')) fail('sidecar path escapes its directory');
  return relative;
}
function decodeU32le(bytes, expectedCount, label) {
  if (bytes.length !== expectedCount * 4) fail(`u32 byte/count mismatch: ${label}`);
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  return Array.from({ length: expectedCount }, (_, index) => view.getUint32(index * 4, true));
}
function decodeCf32(bytes, expectedCount, label) {
  if (bytes.length !== expectedCount * 8) fail(`CF32 byte/count mismatch: ${label}`);
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const re = new Float64Array(expectedCount);
  const im = new Float64Array(expectedCount);
  for (let index = 0; index < expectedCount; index++) {
    re[index] = view.getFloat32(index * 8, true);
    im[index] = view.getFloat32(index * 8 + 4, true);
    if (!Number.isFinite(re[index]) || !Number.isFinite(im[index])) fail(`non-finite CF32 at ${label}:${index}`);
  }
  return { re, im };
}
function apertureMeans(samples, start, period) {
  if (!Number.isInteger(start) || !Number.isFinite(period) || period <= 0) fail('invalid frozen fit start/period');
  const prefix = new Float64Array(samples.length + 1);
  for (let index = 0; index < samples.length; index++) prefix[index + 1] = prefix[index] + samples[index];
  const integral = (position) => {
    const integer = Math.floor(position);
    if (integer < 0 || integer > samples.length) fail('aperture outside sample stream');
    return integer === samples.length
      ? prefix[integer]
      : prefix[integer] + (position - integer) * samples[integer];
  };
  return Array.from({ length: 40 }, (_, symbol) => {
    const low = start + (symbol + (1 - APERTURE) / 2) * period;
    const high = low + APERTURE * period;
    if (low < 0 || high > samples.length) fail(`symbol ${symbol} aperture outside sample stream`);
    return (integral(high) - integral(low)) / (high - low);
  });
}
function fitStaticHeader(levels, bits) {
  const byBit = [[], []];
  for (const index of TRAINING_INDICES) byBit[bits[index]].push(levels[index]);
  if (!byBit[0].length || !byBit[1].length) fail('header training lacks one bit value');
  const mean0 = mean(byBit[0]);
  const mean1 = mean(byBit[1]);
  const intercept = mean0;
  const gain = mean1 - mean0;
  let trainingSse = 0;
  for (const index of TRAINING_INDICES) {
    const residual = levels[index] - (intercept + gain * bits[index]);
    trainingSse += residual * residual;
  }
  if (![intercept, gain, trainingSse].every(Number.isFinite)) fail('non-finite static header fit');
  return { intercept, gain, training_sse: trainingSse, training_symbols: TRAINING_INDICES.length };
}
function rotate(bits, amount) {
  return bits.slice(amount).concat(bits.slice(0, amount));
}
function orderScores(levels, frame, domain) {
  const bits = frameBits(frame);
  if (levels.length !== 40 || bits.length !== 40) fail('expected 40 symbol levels and bits');
  const fit = fitStaticHeader(levels, bits);
  const tailBits = bits.slice(TAIL_FIRST);
  const tailLevels = levels.slice(TAIL_FIRST);
  const sseByRotation = [];
  for (let rotation = 0; rotation < TAIL_COUNT; rotation++) {
    const shifted = rotate(tailBits, rotation);
    let sse = 0;
    for (let index = 0; index < TAIL_COUNT; index++) {
      const residual = tailLevels[index] - (fit.intercept + fit.gain * shifted[index]);
      sse += residual * residual;
    }
    if (!Number.isFinite(sse)) fail(`non-finite SSE for ${domain}, rotation ${rotation}`);
    sseByRotation.push(sse);
  }
  const zeroSse = sseByRotation[0];
  const alternatives = sseByRotation.slice(1);
  const denominator = TAIL_COUNT * fit.gain * fit.gain;
  const medianAlternatives = median(alternatives);
  const minAlternative = Math.min(...alternatives);
  const structureScore = denominator > 0
    ? (medianAlternatives - zeroSse) / denominator
    : null;
  const exactOrderScore = denominator > 0
    ? (minAlternative - zeroSse) / denominator
    : null;
  const tieTolerance = RANK_TOLERANCE * Math.max(1, ...sseByRotation.map(Math.abs));
  const bestRotation = sseByRotation.reduce((best, value, index) => value < sseByRotation[best] ? index : best, 0);
  const zeroRank = 1 + alternatives.filter((value) => value < zeroSse - tieTolerance).length;
  const tiesWithZero = sseByRotation.filter((value) => Math.abs(value - zeroSse) <= tieTolerance).length;
  return {
    header_fit: fit,
    structure_vs_typical_rotation: Number.isFinite(structureScore) ? structureScore : null,
    exact_order_advantage_vs_best_rotation: Number.isFinite(exactOrderScore) ? exactOrderScore : null,
    sse_by_rotation: sseByRotation,
    median_nonzero_rotation_sse: medianAlternatives,
    minimum_nonzero_rotation_sse: minAlternative,
    best_rotation: bestRotation,
    zero_rotation_rank: zeroRank,
    ties_with_zero: tiesWithZero,
    tail_aperture_means: tailLevels,
    tail_bits: tailBits,
    undefined_score_reason: denominator > 0 ? null : 'header-trained bit gain is zero',
  };
}
function metricSummary(rows, domain, metric) {
  const get = (row) => row.observables[domain][metric];
  const summarize = (members) => valueSummary(members, domain, metric);
  const active = rows.filter((row) => row.role === 'active');
  const off = rows.filter((row) => row.role === 'off');
  const pairs = makePairs(rows);
  const differences = pairs.map((pair) => get(pair.active) - get(pair.off)).filter(Number.isFinite);
  return {
    active: summarize(active),
    matched_off_placebo: summarize(off),
    paired_active_minus_off: {
      pairs: pairs.length,
      scored_pairs: differences.length,
      mean: mean(differences),
      median: median(differences),
      active_greater_count: differences.filter((value) => value > 0).length,
      differences,
    },
  };
}
function valueSummary(members, domain, metric) {
  const values = members.map((row) => row.observables[domain][metric]).filter(Number.isFinite);
  return {
    records: members.length,
    scored: values.length,
    mean: mean(values),
    median: median(values),
    positive_count: values.filter((value) => value > 0).length,
    zero_rotation_best_count: members.filter((row) => row.observables[domain].best_rotation === 0).length,
    zero_rotation_rank_one_count: members.filter((row) => row.observables[domain].zero_rotation_rank === 1).length,
  };
}
function makePairs(rows) {
  const grouped = new Map();
  for (const row of rows) {
    if (!grouped.has(row.pair_id)) grouped.set(row.pair_id, []);
    grouped.get(row.pair_id).push(row);
  }
  if (grouped.size !== 18) fail(`expected 18 pairs, found ${grouped.size}`);
  const result = [];
  for (const [pairId, members] of grouped) {
    const active = members.filter((row) => row.role === 'active');
    const off = members.filter((row) => row.role === 'off');
    if (members.length !== 2 || active.length !== 1 || off.length !== 1) fail(`invalid pair ${pairId}`);
    if (active[0].block !== off[0].block || active[0].profile !== off[0].profile
        || active[0].active_first !== off[0].active_first) fail(`active/off pairing mismatch for ${pairId}`);
    result.push({ pair_id: pairId, block: active[0].block, profile: active[0].profile,
      active: active[0], off: off[0] });
  }
  result.sort((left, right) => left.block - right.block || left.profile - right.profile);
  return result;
}
function validateFrozenSources(freeze, freezeHash) {
  if (freeze.schema !== 'sdr8266-e4-order-specificity-freeze-v1'
      || freeze.status !== 'FROZEN_BEFORE_SCORING'
      || freeze.claim_class !== 'RETROSPECTIVE_DESCRIPTIVE_ONLY'
      || freeze.seed_drawn !== false || freeze.physical_operations !== 'NONE') {
    fail('order-specificity freeze schema/status/scope is invalid');
  }
  if (!Array.isArray(freeze.input_artifacts) || !Array.isArray(freeze.analysis_sources)) fail('freeze lacks input/source identities');
  const paths = freeze.input_artifacts.map((entry) => entry.path);
  if (JSON.stringify([...paths].sort()) !== JSON.stringify([...EXPECTED_INPUT_PATHS].sort())) {
    fail('frozen input source set differs from the registered eight artifacts');
  }
  for (const item of freeze.input_artifacts) safeRead(item.path, item.sha256, `frozen input ${item.path}`);
  const expectedSourcePaths = [METHOD_REL, SCRIPT_REL, ORACLE_REL, TEST_REL].sort();
  const sourcePaths = freeze.analysis_sources.map((entry) => entry.path).sort();
  if (JSON.stringify(sourcePaths) !== JSON.stringify(expectedSourcePaths)) fail('frozen analysis source set differs from method/runner/oracle/test');
  for (const item of freeze.analysis_sources) safeRead(item.path, item.sha256, `analysis source ${item.path}`);
  const inputByPath = Object.fromEntries(freeze.input_artifacts.map((item) => [item.path, item.sha256.toLowerCase()]));
  const parentFreezePath = EXPECTED_INPUT_PATHS[6];
  const parentResultPath = EXPECTED_INPUT_PATHS[7];
  const parentFreeze = readJson(parentFreezePath, inputByPath[parentFreezePath], 'one-symbol freeze');
  const parentResult = readJson(parentResultPath, inputByPath[parentResultPath], 'one-symbol result');
  if (parentFreeze.schema !== 'sdr8266-e4-holdout-symbol-history-freeze-v1'
      || parentFreeze.dataset?.records !== 36 || parentResult.schema !== 'sdr8266-e4-holdout-symbol-history-v1') {
    fail('pinned parent history fit artifacts have unexpected identity');
  }
  if (parentResult.inputs?.freeze?.sha256?.toLowerCase() !== inputByPath[parentFreezePath]) {
    fail('one-symbol result is not bound to the frozen history fit artifact');
  }
  if (freeze.dataset?.manifest_sha256?.toLowerCase() !== inputByPath[EXPECTED_INPUT_PATHS[1]]
      || freeze.dataset?.one_symbol_result_sha256?.toLowerCase() !== inputByPath[parentResultPath]) {
    fail('order freeze does not bind the exact capture manifest and existing fits');
  }
  return { parentFreeze, parentResult, freezeHash, inputByPath };
}
function parseDataRow(root, manifestRow, fitRow, profileFrame) {
  const id = manifestRow.capture_id;
  if (fitRow.capture_id !== id || fitRow.role !== manifestRow.role || fitRow.profile !== manifestRow.profile
      || fitRow.block !== manifestRow.block || fitRow.pair_id !== manifestRow.pair_id) fail(`manifest/replay row mismatch for ${id}`);
  const expectedFrame = manifestRow.role === 'active' ? String(manifestRow.expected_frame_hex).toLowerCase() : null;
  if (manifestRow.role === 'active' && expectedFrame !== profileFrame) fail(`active profile/frame mismatch for ${id}`);
  if (manifestRow.role === 'off' && manifestRow.expected_frame_hex !== null) fail(`off row has an expected frame for ${id}`);
  const analysisFrame = String(fitRow.analysis_frame_hex || '').toLowerCase();
  if (analysisFrame !== profileFrame) fail(`fixed analysis frame differs from profile for ${id}`);
  if (manifestRow.role === 'active' && String(fitRow.expected_frame_hex).toLowerCase() !== profileFrame) fail(`replay expected frame mismatch for ${id}`);
  if (manifestRow.role === 'off' && fitRow.expected_frame_hex !== null) fail(`replay labels off row as expected-frame for ${id}`);
  if (fitRow.raw_sha256?.toLowerCase() !== manifestRow.raw?.sha256?.toLowerCase()
      || fitRow.raw_path !== manifestRow.raw?.path) fail(`frozen fit raw identity differs for ${id}`);
  if (!Number.isInteger(fitRow.sample_count) || fitRow.sample_count !== 1024) fail(`unexpected E4 count in fit row ${id}`);
  const fit = fitRow.header_fit;
  if (!isObject(fit) || !Number.isInteger(fit.start_sample) || !Number.isFinite(fit.period_samples)
      || fit.period_samples <= 0 || !Number.isFinite(fit.threshold) || !Number.isFinite(fit.mark_minus_space)) {
    fail(`invalid frozen one-symbol header fit for ${id}`);
  }
  const e4Bytes = safeRead(manifestRow.raw.path, manifestRow.raw.sha256, `E4 raw ${id}`);
  const e4MetaBytes = safeRead(manifestRow.metadata.path, manifestRow.metadata.sha256, `E4 metadata ${id}`);
  const sidecarBytes = safeRead(manifestRow.sidecar.path, manifestRow.sidecar.sha256, `capture sidecar ${id}`);
  const e4Meta = readJsonBytes(e4MetaBytes, `E4 metadata ${id}`);
  const sidecar = readJsonBytes(sidecarBytes, `capture sidecar ${id}`);
  if (e4Meta.format !== 'SDR8266-E4U32-v1' || e4Meta.endianness !== 'little'
      || e4Meta.sample_count !== 1024 || e4Meta.sample_decimation !== 16
      || e4Meta.raw_acquisition_sample_count !== 65536
      || e4Meta.raw_register_reads_represented_by_series !== 65536
      || e4Meta.raw_sha256?.toLowerCase() !== manifestRow.raw.sha256.toLowerCase()) fail(`invalid E4 metadata for ${id}`);
  if (sidecar.e4_series?.raw_file !== path.posix.basename(manifestRow.raw.path)
      || sidecar.e4_series?.raw_sha256?.toLowerCase() !== manifestRow.raw.sha256.toLowerCase()
      || sidecar.e4_series?.metadata_file !== path.posix.basename(manifestRow.metadata.path)
      || sidecar.e4_series?.metadata_sha256?.toLowerCase() !== manifestRow.metadata.sha256.toLowerCase()) {
    fail(`capture sidecar E4 reference mismatch for ${id}`);
  }
  if (sidecar.e4_series?.sample_count !== 1024 || sidecar.e4_series?.sample_stride !== 4) fail(`capture sidecar E4 count/stride mismatch for ${id}`);
  const cf32Path = joinRepositoryRelative(manifestRow.sidecar.path, sidecar.complex_file);
  const cf32MetaPath = joinRepositoryRelative(manifestRow.sidecar.path, sidecar.metadata_file);
  const cf32Bytes = safeRead(cf32Path, sidecar.complex_sha256, `paired CF32 raw ${id}`);
  const cf32MetaBytes = safeRead(cf32MetaPath, sidecar.metadata_sha256, `paired CF32 metadata ${id}`);
  const cf32Meta = readJsonBytes(cf32MetaBytes, `paired CF32 metadata ${id}`);
  if (cf32Meta.sample_count !== 4096 || cf32Meta.capture_mode !== 'physical-rx-finite-iq-estimator'
      || cf32Meta.estimator_energy_series?.sample_count !== 1024
      || cf32Meta.estimator_energy_series?.sample_stride !== 4
      || cf32Meta.estimator_energy_series?.raw_sha256?.toLowerCase() !== manifestRow.raw.sha256.toLowerCase()) {
    fail(`paired CF32 metadata count/pairing mismatch for ${id}`);
  }
  if (sha256(cf32Bytes).toLowerCase() !== sidecar.complex_sha256?.toLowerCase()) fail(`CF32 sidecar content hash mismatch for ${id}`);
  const e4 = decodeU32le(e4Bytes, 1024, id);
  const cf32 = decodeCf32(cf32Bytes, 4096, id);
  const logPowerAtE4Stride = new Float64Array(1024);
  for (let index = 0; index < 1024; index++) {
    const source = index * 4;
    const power = cf32.re[source] * cf32.re[source] + cf32.im[source] * cf32.im[source];
    if (!Number.isFinite(power) || power < 0) fail(`invalid CF32 magnitude at ${id}:${source}`);
    logPowerAtE4Stride[index] = Math.log1p(power);
  }
  const frame = analysisFrame;
  const bits = frameBits(frame);
  const e4Levels = apertureMeans(e4, fit.start_sample, fit.period_samples);
  const cf32Levels = apertureMeans(logPowerAtE4Stride, fit.start_sample, fit.period_samples);
  return {
    capture_id: id,
    pair_id: manifestRow.pair_id,
    block: manifestRow.block,
    profile: manifestRow.profile,
    sequence: manifestRow.sequence,
    active_first: manifestRow.active_first,
    role: manifestRow.role,
    expected_frame_hex: expectedFrame,
    analysis_frame_hex: frame,
    analysis_frame_is_placebo: manifestRow.role === 'off',
    baseline_exact_frame_and_crc: fitRow.baseline_exact_frame_and_crc,
    raw_identities: {
      e4: { path: manifestRow.raw.path, sha256: manifestRow.raw.sha256.toLowerCase() },
      e4_metadata: { path: manifestRow.metadata.path, sha256: manifestRow.metadata.sha256.toLowerCase() },
      capture_sidecar: { path: manifestRow.sidecar.path, sha256: manifestRow.sidecar.sha256.toLowerCase() },
      cf32: { path: cf32Path, sha256: sidecar.complex_sha256.toLowerCase() },
      cf32_metadata: { path: cf32MetaPath, sha256: sidecar.metadata_sha256.toLowerCase() },
    },
    fixed_fit: {
      source: 'e4-holdout-symbol-history-result.json; reused unchanged',
      start_sample: fit.start_sample,
      period_samples: fit.period_samples,
      header_score: fit.score,
      header_errors: fit.header_errors,
      header_accepted: fit.accepted,
      threshold: fit.threshold,
      mark_minus_space: fit.mark_minus_space,
      training_indices: TRAINING_INDICES,
      evaluation_indices: Array.from({ length: TAIL_COUNT }, (_, index) => TAIL_FIRST + index),
    },
    observables: {
      e4: orderScores(e4Levels, frame, 'e4'),
      cf32_log_power_at_e4_stride: orderScores(cf32Levels, frame, 'cf32_log_power_at_e4_stride'),
    },
    frame_bits: bits,
  };
}
function buildSummary(rows) {
  const byObservable = {};
  for (const domain of ['e4', 'cf32_log_power_at_e4_stride']) {
    byObservable[domain] = {
      structure_vs_typical_rotation: metricSummary(rows, domain, 'structure_vs_typical_rotation'),
      exact_order_advantage_vs_best_rotation: metricSummary(rows, domain, 'exact_order_advantage_vs_best_rotation'),
      active_recovery_strata: {},
    };
    for (const recovered of [true, false]) {
      const members = rows.filter((row) => row.role === 'active' && row.baseline_exact_frame_and_crc === recovered);
      byObservable[domain].active_recovery_strata[recovered ? 'baseline_recovered' : 'baseline_failed'] = {
        records: members.length,
        structure_vs_typical_rotation: valueSummary(members, domain, 'structure_vs_typical_rotation'),
        exact_order_advantage_vs_best_rotation: valueSummary(members, domain, 'exact_order_advantage_vs_best_rotation'),
      };
    }
  }
  return byObservable;
}
function computeReport(root = ROOT) {
  const freezeBytes = fs.readFileSync(path.join(root, FREEZE_REL));
  const freezeHash = sha256(freezeBytes);
  const freeze = readJsonBytes(freezeBytes, 'order-specificity freeze');
  const frozen = validateFrozenSources(freeze, freezeHash);
  const inputs = Object.fromEntries(freeze.input_artifacts.map((item) => [item.path, item.sha256.toLowerCase()]));
  const plan = readJson(EXPECTED_INPUT_PATHS[0], inputs[EXPECTED_INPUT_PATHS[0]], 'holdout plan');
  const manifestPath = EXPECTED_INPUT_PATHS[1];
  const manifest = readJson(manifestPath, inputs[manifestPath], 'final capture manifest');
  const parentResultPath = EXPECTED_INPUT_PATHS[7];
  const historyResult = frozen.parentResult;
  const historyRows = new Map(historyResult.records.map((row) => [row.capture_id, row]));
  if (historyRows.size !== 36 || manifest.records.length !== 36 || plan.schedule.length !== 36) fail('expected exactly 36 manifest, fit, and plan rows');
  const schedule = new Map(plan.schedule.map((row) => [row.capture_id, row]));
  if (schedule.size !== 36) fail('plan capture ids are not unique');
  const profileFrames = freeze.profile_frames;
  if (JSON.stringify(profileFrames) !== JSON.stringify(PROFILE_FRAMES)) fail('profile frame map differs from frozen method');
  const rows = [];
  const seen = new Set();
  for (const manifestRow of manifest.records) {
    const fitRow = historyRows.get(manifestRow.capture_id);
    const planned = schedule.get(manifestRow.capture_id);
    if (!fitRow || !planned || seen.has(manifestRow.capture_id)) fail(`missing/duplicate planned fit row ${manifestRow.capture_id}`);
    seen.add(manifestRow.capture_id);
    for (const key of ['sequence', 'pair_id', 'block', 'profile', 'role', 'active_first', 'expected_frame_hex']) {
      const actual = manifestRow[key] ?? null;
      const expected = planned[key] ?? null;
      if (actual !== expected) fail(`manifest/plan ${key} mismatch for ${manifestRow.capture_id}`);
    }
    rows.push(parseDataRow(root, manifestRow, fitRow, profileFrames[String(manifestRow.profile)]));
  }
  rows.sort((left, right) => left.sequence - right.sequence);
  const pairs = makePairs(rows).map(({ pair_id, block, profile, active, off }) => ({
    pair_id,
    block,
    profile,
    active_first: active.active_first,
    observables: Object.fromEntries(['e4', 'cf32_log_power_at_e4_stride'].map((domain) => [domain, {
      structure_vs_typical_rotation_active_minus_off:
        active.observables[domain].structure_vs_typical_rotation - off.observables[domain].structure_vs_typical_rotation,
      exact_order_advantage_active_minus_off:
        active.observables[domain].exact_order_advantage_vs_best_rotation - off.observables[domain].exact_order_advantage_vs_best_rotation,
      active_structure_score: active.observables[domain].structure_vs_typical_rotation,
      off_placebo_structure_score: off.observables[domain].structure_vs_typical_rotation,
      active_exact_order_score: active.observables[domain].exact_order_advantage_vs_best_rotation,
      off_placebo_exact_order_score: off.observables[domain].exact_order_advantage_vs_best_rotation,
    }])) ,
  }));
  const recovered = rows.filter((row) => row.role === 'active' && row.baseline_exact_frame_and_crc === true).length;
  const failed = rows.filter((row) => row.role === 'active' && row.baseline_exact_frame_and_crc === false).length;
  if (recovered !== 9 || failed !== 9) fail(`expected 9 prior recovered and 9 prior failed active rows, got ${recovered}/${failed}`);
  return {
    schema: 'sdr8266-e4-order-specificity-v1',
    claim_class: 'RETROSPECTIVE_DESCRIPTIVE_ONLY',
    status: 'COMPUTED_FROM_FROZEN_INPUTS',
    physical_operations: 'NONE',
    hardware_accessed: false,
    serial_accessed: false,
    radio_emission: false,
    seed_drawn: false,
    question: 'Does the true scheduled 24-bit tail order predict paired E4 or IQ_EST magnitude beyond scalar level and count-preserving cyclic rotations?',
    interpretation: 'Descriptive sample-domain order scores only; no p-values, confidence intervals, decision gate, RF calibration, or causal mechanism claim.',
    inputs: {
      freeze: { path: FREEZE_REL, sha256: freezeHash },
      artifacts: freeze.input_artifacts,
      analysis_sources: freeze.analysis_sources,
      holdout: { records: 36, active: 18, matched_off: 18, pairs: 18, blocks: 6, profiles: 3 },
      baseline_recovery_strata: { active_recovered: recovered, active_failed: failed, off_expected_frame_plus_crc: 0 },
      profile_frames: profileFrames,
    },
    fixed_method: freeze.fixed_method,
    summary: buildSummary(rows),
    pairs,
    records: rows,
    interpretation_limits: freeze.interpretation_limits,
  };
}
function assert(condition, message) { if (!condition) fail(message); }
function syntheticControls() {
  const frame = PROFILE_FRAMES['0'];
  const bits = frameBits(frame);
  const tail = bits.slice(TAIL_FIRST);
  const base = 100;
  const gain = 20;
  const header = bits.slice(0, TAIL_FIRST).map((bit) => base + gain * bit);
  const makeLevels = (tailValues) => header.concat(tailValues);
  const scoreSynthetic = (tailValues) => orderScores(makeLevels(tailValues), frame, 'synthetic');
  const ask = scoreSynthetic(tail.map((bit) => base + gain * bit));
  const scalar = scoreSynthetic(tail.map(() => 237));
  const shiftedBits = rotate(tail, 1);
  const shifted = scoreSynthetic(shiftedBits.map((bit) => base + gain * bit));
  const permutation = [7, 2, 19, 0, 14, 4, 22, 11, 1, 17, 9, 23,
    5, 18, 13, 3, 21, 10, 6, 16, 8, 20, 12, 15];
  const shuffledBits = permutation.map((index) => tail[index]);
  const shuffled = scoreSynthetic(shuffledBits.map((bit) => base + gain * bit));
  assert(ask.best_rotation === 0 && ask.exact_order_advantage_vs_best_rotation > 0
    && ask.structure_vs_typical_rotation > 0, 'correct ASK fixture did not favor zero rotation');
  assert(Math.abs(scalar.structure_vs_typical_rotation) < 1e-12
    && Math.abs(scalar.exact_order_advantage_vs_best_rotation) < 1e-12
    && scalar.ties_with_zero === 24, 'scalar-only fixture was not rotation invariant');
  assert(shifted.best_rotation === 1
    && Math.abs(shifted.structure_vs_typical_rotation) < 1e-12
    && shifted.exact_order_advantage_vs_best_rotation < 0,
  'one-symbol shift fixture did not produce the preregistered rotation-1 result');
  assert(shuffledBits.reduce((sum, bit) => sum + bit, 0) === tail.reduce((sum, bit) => sum + bit, 0)
    && !Array.from({ length: 24 }, (_, rotation) => rotate(tail, rotation).join('')).includes(shuffledBits.join('')),
  'shuffled control changed bit count or duplicated a cyclic rotation');
  assert(shuffled.best_rotation !== 0 && shuffled.exact_order_advantage_vs_best_rotation < 0,
    'fixed shuffled-order fixture did not defeat zero rotation');
  return {
    controls: {
      scalar_only: { expected: 'all rotations tie; both scores zero', observed: {
        structure_vs_typical_rotation: scalar.structure_vs_typical_rotation,
        exact_order_advantage_vs_best_rotation: scalar.exact_order_advantage_vs_best_rotation,
        best_rotation: scalar.best_rotation, ties_with_zero: scalar.ties_with_zero,
      } },
      correct_ask: { expected: 'zero rotation best; both scores positive', observed: {
        structure_vs_typical_rotation: ask.structure_vs_typical_rotation,
        exact_order_advantage_vs_best_rotation: ask.exact_order_advantage_vs_best_rotation,
        best_rotation: ask.best_rotation,
      } },
      one_symbol_shift: { expected: 'rotation 1 best; structure score zero for fixed profile-0 tail, exact-order score negative', observed: {
        structure_vs_typical_rotation: shifted.structure_vs_typical_rotation,
        exact_order_advantage_vs_best_rotation: shifted.exact_order_advantage_vs_best_rotation,
        best_rotation: shifted.best_rotation,
      } },
      fixed_shuffled_order: { expected: 'same bit count, not a cyclic rotation, zero not best', observed: {
        mark_count: shuffledBits.reduce((sum, bit) => sum + bit, 0),
        structure_vs_typical_rotation: shuffled.structure_vs_typical_rotation,
        exact_order_advantage_vs_best_rotation: shuffled.exact_order_advantage_vs_best_rotation,
        best_rotation: shuffled.best_rotation,
      } },
    },
  };
}
function main() {
  const [command, outputPath] = process.argv.slice(2);
  if (command === 'self-test') {
    console.log(JSON.stringify({ status: 'PASS', ...syntheticControls() }, null, 2));
    return;
  }
  if (command !== 'run' || !outputPath) fail('usage: e4_order_specificity.mjs self-test | run <output.json>');
  const report = computeReport();
  const resolvedOutput = path.resolve(ROOT, outputPath);
  fs.mkdirSync(path.dirname(resolvedOutput), { recursive: true });
  fs.writeFileSync(resolvedOutput, `${JSON.stringify(report, null, 2)}\n`, { flag: 'wx' });
  console.log(JSON.stringify({ status: 'PASS', output: path.relative(ROOT, resolvedOutput).replace(/\\/g, '/'),
    records: report.records.length, pairs: report.pairs.length, freeze_sha256: report.inputs.freeze.sha256 }, null, 2));
}

try { main(); }
catch (error) { console.error(`ERROR: ${String(error)}`); process.exitCode = 1; }
