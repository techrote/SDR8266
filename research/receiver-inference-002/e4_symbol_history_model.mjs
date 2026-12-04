#!/usr/bin/env node
/**
 * Header-trained static vs one-symbol-history models for archived E4 records.
 * Offline only. The frozen receiver fits are read from e4-repeat-shape-receipt.
 */
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const SCRIPT_REL = 'research/receiver-inference-002/e4_symbol_history_model.mjs';
const ORACLE_REL = 'tests/e4_symbol_history_oracle.py';
const TEST_REL = 'tests/test_e4_symbol_history_model.py';
const METHOD_REL = 'research/receiver-inference-002/E4-SYMBOL-HISTORY-METHOD.md';
const FREEZE_REL = 'research/receiver-inference-002/e4-symbol-history-freeze.json';
const RECEIPT_REL = 'research/receiver-inference-002/e4-repeat-shape-receipt.json';
const ARCHIVE_REL = 'research/receiver-inference-002/archive.json';
const INPUTS_REL = 'evidence/derived/sdr-renaissance-001/dsp-inputs.json';
const EXPECTED_SYNTHESIS_REVISION = 'c3bc9bcd3965abac5e473c1eeee44645ece54b03';
const EXPECTED_ARCHIVE_SHA256 = 'cb67f9a2b9359741f4b96e444f620e729443bbc264f4f95dcd6ed9c173f27464';
const EXPECTED_INPUTS_SHA256 = '9e5fb26852bf0c69894a33800a045dd8b8b1138e6de9b4be06a1a9cd7d7a1889';
const EXPECTED_RECEIVER_OPTIONS = { aperture: 0.6, minimumScore: 0.65, clockRange: 0.03, clockSteps: 61 };
const PROFILE_FRAMES = new Map([
  [0, '55d301a5f5'],
  [1, '55d3023c0c'],
  [2, '55d3039646'],
]);
const HEADER_BITS = frameBits('55d3000000').slice(0, 16);
const TRAIN_INDICES = Array.from({ length: 14 }, (_, i) => i + 1);
const PRED_EVAL_INDICES = Array.from({ length: 24 }, (_, i) => i + 16);
const SUCC_EVAL_INDICES = Array.from({ length: 23 }, (_, i) => i + 16);
const APERTURE = 0.6;
const SSE_ZERO_FLOOR = 1e-18;
const MODEL_SPECIFICATION = {
  bit_order: 'MSB first per byte',
  training_indices: 'k=1..14 for every model',
  M0: 'a + g*b[k]',
  M1_predecessor: 'a + g*b[k] + h*b[k-1]',
  M1_successor: 'a + g*b[k] + h*b[k+1]',
  predecessor_evaluation_indices: 'k=16..39',
  successor_evaluation_indices: 'k=16..38',
  metric: 'G = 1 - SSE(M1)/SSE(M0), undefined if M0 SSE is non-finite or <= 1e-18 raw-units-squared',
  node_solver: 'direct normal equations with partial pivoting',
  independent_python_solver: 'numpy.linalg.lstsq with rcond=None (SVD-backed path)',
  numpy_version: '2.5.5',
  inference: 'descriptive summaries by overall/profile/block/profile-by-block and paired active-minus-off; no p-values, confidence intervals, or gate',
};

function fail(message) { throw new Error(message); }
function isObject(value) { return value !== null && typeof value === 'object' && !Array.isArray(value); }
function sha256(bytes) { return crypto.createHash('sha256').update(bytes).digest('hex'); }
function canonicalTextSha256(bytes) {
  return sha256(Buffer.from(bytes.toString('utf8').replace(/\r\n/g, '\n'), 'utf8'));
}
function sourceIdentity(relative) {
  const bytes = fs.readFileSync(path.join(ROOT, relative));
  return { path: relative, sha256: sha256(bytes) };
}
function safeRead(root, relative, expectedHash, label) {
  if (typeof relative !== 'string' || relative.length === 0 || relative.includes('\\')
      || path.isAbsolute(relative) || path.win32.isAbsolute(relative)
      || relative.split('/').some((part) => part === '..' || part === '')) {
    fail(`unsafe repository-relative path for ${label}`);
  }
  const rootReal = fs.realpathSync(root);
  const candidate = fs.realpathSync(path.resolve(rootReal, ...relative.split('/')));
  if (!candidate.startsWith(rootReal + path.sep)) fail(`input escapes root for ${label}`);
  const bytes = fs.readFileSync(candidate);
  if (sha256(bytes).toLowerCase() !== String(expectedHash).toLowerCase()) {
    fail(`SHA-256 mismatch for ${label}: ${relative}`);
  }
  return bytes;
}
function safeRepoRead(relative, expectedHash, label) {
  return safeRead(ROOT, relative, expectedHash, label);
}
function readRepoJson(relative) {
  const bytes = fs.readFileSync(path.join(ROOT, relative));
  let value;
  try { value = JSON.parse(bytes.toString('utf8')); } catch (error) { fail(`invalid ${relative}: ${String(error)}`); }
  if (!isObject(value)) fail(`${relative} must contain a JSON object`);
  return { bytes, value };
}
function close(a, b, tolerance = 1e-10) {
  return Number.isFinite(a) && Number.isFinite(b)
    && Math.abs(a - b) <= tolerance * Math.max(1, Math.abs(a), Math.abs(b));
}
function stableJson(value) {
  if (Array.isArray(value)) return JSON.stringify(value.map((item) => JSON.parse(stableJson(item))));
  if (isObject(value)) {
    return JSON.stringify(Object.fromEntries(Object.keys(value).sort().map((key) => [key, JSON.parse(stableJson(value[key]))])));
  }
  return JSON.stringify(value);
}
function mean(values) { return values.length ? values.reduce((sum, x) => sum + x, 0) / values.length : null; }
function median(values) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}
function frameBits(hex) {
  const bytes = Buffer.from(hex, 'hex');
  const result = [];
  for (const byte of bytes) for (let shift = 7; shift >= 0; shift--) result.push((byte >> shift) & 1);
  return result;
}
function decodeE4(bytes, expectedCount, label) {
  if (bytes.length !== expectedCount * 4) fail(`E4 byte/count mismatch: ${label}`);
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  return Array.from({ length: expectedCount }, (_, i) => view.getUint32(i * 4, true));
}
function apertureLevels(samples, fit) {
  if (!Number.isInteger(fit.start_sample) || !Number.isFinite(fit.period_samples) || fit.period_samples <= 0) {
    fail('frozen header fit has invalid start or period');
  }
  const prefix = new Float64Array(samples.length + 1);
  for (let i = 0; i < samples.length; i++) prefix[i + 1] = prefix[i] + samples[i];
  const integral = (position) => {
    const index = Math.floor(position);
    if (index < 0 || index > samples.length) fail('frozen aperture lies outside capture');
    return index === samples.length ? prefix[index] : prefix[index] + (position - index) * samples[index];
  };
  return Array.from({ length: 40 }, (_, symbol) => {
    const low = fit.start_sample + (symbol + (1 - APERTURE) / 2) * fit.period_samples;
    const high = low + APERTURE * fit.period_samples;
    if (low < 0 || high > samples.length) fail('frozen aperture lies outside capture');
    return (integral(high) - integral(low)) / (high - low);
  });
}
function solveLinear(matrix, vector) {
  const n = vector.length;
  const a = matrix.map((row, i) => [...row, vector[i]]);
  for (let col = 0; col < n; col++) {
    let pivot = col;
    for (let row = col + 1; row < n; row++) {
      if (Math.abs(a[row][col]) > Math.abs(a[pivot][col])) pivot = row;
    }
    if (Math.abs(a[pivot][col]) < 1e-12) fail('header-only regression design is rank deficient');
    [a[col], a[pivot]] = [a[pivot], a[col]];
    const scale = a[col][col];
    for (let j = col; j <= n; j++) a[col][j] /= scale;
    for (let row = 0; row < n; row++) {
      if (row === col) continue;
      const factor = a[row][col];
      for (let j = col; j <= n; j++) a[row][j] -= factor * a[col][j];
    }
  }
  return a.map((row) => row[n]);
}
function fitOls(levels, bits, kind) {
  const cols = kind === 'static' ? 2 : 3;
  const rows = TRAIN_INDICES.map((k) => kind === 'predecessor'
    ? [1, bits[k], bits[k - 1]]
    : kind === 'successor' ? [1, bits[k], bits[k + 1]] : [1, bits[k]]);
  const y = TRAIN_INDICES.map((k) => levels[k]);
  const gram = Array.from({ length: cols }, () => Array(cols).fill(0));
  const cross = Array(cols).fill(0);
  for (let r = 0; r < rows.length; r++) {
    for (let i = 0; i < cols; i++) {
      cross[i] += rows[r][i] * y[r];
      for (let j = 0; j < cols; j++) gram[i][j] += rows[r][i] * rows[r][j];
    }
  }
  const coefficients = solveLinear(gram, cross);
  let trainSse = 0;
  for (let r = 0; r < rows.length; r++) {
    const predicted = rows[r].reduce((sum, x, i) => sum + x * coefficients[i], 0);
    trainSse += (y[r] - predicted) ** 2;
  }
  return { coefficients, trainSse, trainCount: rows.length };
}
function prediction(levels, bits, model, k) {
  const [intercept, direct, history] = model.coefficients;
  if (model.kind === 'predecessor') return intercept + direct * bits[k] + history * bits[k - 1];
  if (model.kind === 'successor') return intercept + direct * bits[k] + history * bits[k + 1];
  return intercept + direct * bits[k];
}
function scoreSse(levels, bits, model, indices) {
  let sse = 0;
  for (const k of indices) sse += (levels[k] - prediction(levels, bits, model, k)) ** 2;
  return sse;
}
function modelOutput(levels, bits) {
  const staticModel = { ...fitOls(levels, bits, 'static'), kind: 'static' };
  const predecessor = { ...fitOls(levels, bits, 'predecessor'), kind: 'predecessor' };
  const successor = { ...fitOls(levels, bits, 'successor'), kind: 'successor' };
  const m0PredSse = scoreSse(levels, bits, staticModel, PRED_EVAL_INDICES);
  const m1PredSse = scoreSse(levels, bits, predecessor, PRED_EVAL_INDICES);
  const m0SuccSse = scoreSse(levels, bits, staticModel, SUCC_EVAL_INDICES);
  const m1SuccSse = scoreSse(levels, bits, successor, SUCC_EVAL_INDICES);
  const gain = (m0, m1) => Number.isFinite(m0) && m0 > SSE_ZERO_FLOOR && Number.isFinite(m1) ? 1 - m1 / m0 : null;
  const coefficientSummary = (model) => ({
    intercept: model.coefficients[0],
    current_bit: model.coefficients[1],
    neighbor_bit: model.coefficients.length === 3 ? model.coefficients[2] : null,
    neighbor_to_current_ratio: model.coefficients.length === 3 && model.coefficients[1] !== 0
      ? model.coefficients[2] / model.coefficients[1] : null,
    header_train_sse: model.trainSse,
    header_train_symbols: model.trainCount,
  });
  return {
    m0_coefficients: coefficientSummary(staticModel),
    predecessor_coefficients: coefficientSummary(predecessor),
    successor_coefficients: coefficientSummary(successor),
    predecessor_eval_symbols: PRED_EVAL_INDICES.length,
    m0_predecessor_eval_sse: m0PredSse,
    m1_predecessor_eval_sse: m1PredSse,
    predecessor_relative_sse_reduction: gain(m0PredSse, m1PredSse),
    successor_eval_symbols: SUCC_EVAL_INDICES.length,
    m0_successor_eval_sse: m0SuccSse,
    m1_successor_eval_sse: m1SuccSse,
    successor_relative_sse_reduction: gain(m0SuccSse, m1SuccSse),
  };
}
function rawProfileBits(profile) {
  const hex = PROFILE_FRAMES.get(profile);
  if (!hex) fail(`unsupported frame profile ${profile}`);
  return frameBits(hex);
}
function assertProfileCapture(capture, input, archived, baseRow) {
  const e4 = capture.e4_series;
  if (!e4 || e4.raw_sha256.toLowerCase() !== input.sha256.toLowerCase()
      || e4.sample_count !== input.sample_count || !close(e4.sample_rate_hz_derived, input.sample_rate)) {
    fail(`capture sidecar/E4 identity mismatch: ${input.path}`);
  }
  if (capture.receiver_prepared_before_capture !== true
      || capture.receiver_gain_profile_requested !== 'sp8esa-rf0-vga0'
      || capture.receiver_preparation?.gain_profile !== 'sp8esa-rf0-vga0'
      || capture.receiver_preparation?.readback_verified !== true
      || capture.receiver_preparation.rf_gain_code !== 0
      || capture.receiver_preparation.vga_gain_code !== 0) {
    fail(`receiver preparation mismatch: ${input.path}`);
  }
  const expectedRole = input.role === 'baseline' ? 'off' : input.role;
  if (archived.role !== expectedRole || baseRow.role !== expectedRole || baseRow.profile !== input.profile
      || input.expected?.toLowerCase() !== PROFILE_FRAMES.get(input.profile)) {
    fail(`archive/DSP/receipt assignment mismatch: ${input.path}`);
  }
  if (expectedRole === 'active') {
    const control = capture.transmission_control;
    const config = control?.configuration;
    if (!config || config.frame_profile_id !== input.profile
        || config.frame_hex?.toLowerCase() !== input.expected.toLowerCase()
        || !control.frame_complete_verified || !control.start_verified || !control.stop_verified
        || control.final_info?.radio !== 'off' || control.final_info?.shutdown_checks_passed !== true) {
      fail(`active source metadata mismatch: ${input.path}`);
    }
  } else if (capture.transmitter_state_verified_off !== true || capture.firmware?.radio !== 'off') {
    fail(`source-off control lacks its saved off state: ${input.path}`);
  }
}
function summarize(rows, modelName) {
  const activeField = `active_${modelName}_gain`;
  const offField = `off_${modelName}_gain`;
  const deltaField = `active_minus_off_${modelName}_gain`;
  const active = rows.map((row) => row[activeField]).filter(Number.isFinite);
  const off = rows.map((row) => row[offField]).filter(Number.isFinite);
  const delta = rows.map((row) => row[deltaField]).filter(Number.isFinite);
  return {
    pair_count: rows.length,
    active_mean_gain: mean(active),
    active_median_gain: median(active),
    off_mean_gain: mean(off),
    off_median_gain: median(off),
    mean_active_minus_off_gain: mean(delta),
    median_active_minus_off_gain: median(delta),
    pairs_active_gain_gt_off_gain: delta.filter((value) => value > 0).length,
    undefined_gain_pairs: rows.length - delta.length,
  };
}
function summarizeGroup(pairs) {
  return {
    pair_count: pairs.length,
    predecessor: summarize(pairs, 'predecessor'),
    successor: summarize(pairs, 'successor'),
  };
}
function groupPairs(records) {
  const byCell = new Map();
  for (const row of records) {
    const key = `${row.block}:${row.profile}`;
    if (!byCell.has(key)) byCell.set(key, []);
    byCell.get(key).push(row);
  }
  if (byCell.size !== 9) fail('expected nine randomized-matrix block/profile cells');
  const pairs = [];
  for (const [key, members] of byCell) {
    const active = members.find((row) => row.role === 'active');
    const off = members.find((row) => row.role === 'off');
    if (members.length !== 2 || !active || !off) fail(`expected one active/off pair at ${key}`);
    pairs.push({
      block: active.block,
      profile: active.profile,
      active_path: active.path,
      off_path: off.path,
      active_predecessor_gain: active.model.predecessor_relative_sse_reduction,
      off_predecessor_gain: off.model.predecessor_relative_sse_reduction,
      active_minus_off_predecessor_gain: active.model.predecessor_relative_sse_reduction === null
        || off.model.predecessor_relative_sse_reduction === null ? null
        : active.model.predecessor_relative_sse_reduction - off.model.predecessor_relative_sse_reduction,
      active_successor_gain: active.model.successor_relative_sse_reduction,
      off_successor_gain: off.model.successor_relative_sse_reduction,
      active_minus_off_successor_gain: active.model.successor_relative_sse_reduction === null
        || off.model.successor_relative_sse_reduction === null ? null
        : active.model.successor_relative_sse_reduction - off.model.successor_relative_sse_reduction,
    });
  }
  return pairs.sort((a, b) => a.block - b.block || a.profile - b.profile);
}
function analyze(synthesisRoot) {
  const receipt = readRepoJson(RECEIPT_REL).value;
  const freeze = readRepoJson(FREEZE_REL).value;
  const archiveBytes = fs.readFileSync(path.join(ROOT, ARCHIVE_REL));
  const inputsBytes = fs.readFileSync(path.join(ROOT, INPUTS_REL));
  const archive = JSON.parse(archiveBytes.toString('utf8'));
  const inputManifest = JSON.parse(inputsBytes.toString('utf8'));
  if (receipt.schema !== 'sdr8266-e4-repeat-shape-replay-v1'
      || receipt.inputs?.synthesis_revision !== EXPECTED_SYNTHESIS_REVISION
      || receipt.inputs?.group !== 'randomized_matrix'
      || receipt.inputs?.records !== 18 || receipt.records?.length !== 18) {
    fail('base repeat-shape receipt has an unexpected schema or corpus');
  }
  if (freeze.schema !== 'sdr8266-e4-symbol-history-freeze-v1'
      || freeze.status !== 'FROZEN_BEFORE_REPLAY'
      || freeze.archive_manifest_sha256 !== EXPECTED_ARCHIVE_SHA256
      || freeze.dsp_input_manifest_sha256 !== EXPECTED_INPUTS_SHA256
      || freeze.base_receipt_sha256 !== sourceIdentity(RECEIPT_REL).sha256) {
    fail('pre-replay source/method freeze does not match the analysis inputs');
  }
  if (stableJson(freeze.model_specification) !== stableJson(MODEL_SPECIFICATION)) {
    fail('frozen model specification differs from the executable model constants');
  }
  const currentSources = new Map([
    [METHOD_REL, sourceIdentity(METHOD_REL).sha256],
    [SCRIPT_REL, sourceIdentity(SCRIPT_REL).sha256],
    [ORACLE_REL, sourceIdentity(ORACLE_REL).sha256],
  ]);
  const frozenAnalysisPaths = Array.isArray(freeze.analysis_sources)
    ? freeze.analysis_sources.map((source) => source.path) : [];
  if (frozenAnalysisPaths.length !== currentSources.size
      || new Set(frozenAnalysisPaths).size !== frozenAnalysisPaths.length
      || [...frozenAnalysisPaths].sort().join('\n') !== [...currentSources.keys()].sort().join('\n')) {
    fail('pre-replay freeze must list the method, Node analysis, and Python oracle');
  }
  for (const source of freeze.analysis_sources) {
    const actualSourceHash = currentSources.get(source.path);
    if (actualSourceHash !== String(source.sha256).toLowerCase()) {
      fail(`frozen analysis source changed: ${source.path}; expected=${source.sha256}; actual=${actualSourceHash}; keys=${JSON.stringify([...currentSources.keys()])}`);
    }
  }
  const expectedQualification = new Map([
    [TEST_REL, sourceIdentity(TEST_REL).sha256],
    [RECEIPT_REL, sourceIdentity(RECEIPT_REL).sha256],
  ]);
  const frozenQualificationPaths = Array.isArray(freeze.qualification_sources)
    ? freeze.qualification_sources.map((source) => source.path) : [];
  if (frozenQualificationPaths.length !== expectedQualification.size
      || new Set(frozenQualificationPaths).size !== frozenQualificationPaths.length
      || [...frozenQualificationPaths].sort().join('\n') !== [...expectedQualification.keys()].sort().join('\n')) {
    fail('pre-replay freeze must list the test source and base receipt exactly once');
  }
  for (const source of freeze.qualification_sources) {
    if (expectedQualification.get(source.path) !== String(source.sha256).toLowerCase()) {
      fail(`frozen qualification source changed: ${source.path}`);
    }
  }
  if (canonicalTextSha256(archiveBytes) !== EXPECTED_ARCHIVE_SHA256
      || canonicalTextSha256(inputsBytes) !== EXPECTED_INPUTS_SHA256
      || receipt.inputs.archive_manifest.sha256 !== EXPECTED_ARCHIVE_SHA256
      || receipt.inputs.dsp_input_manifest.sha256 !== EXPECTED_INPUTS_SHA256) {
    fail('pinned archive or DSP input manifest changed');
  }
  if (inputManifest.source_commit !== EXPECTED_SYNTHESIS_REVISION
      || JSON.stringify(inputManifest.receiver_options) !== JSON.stringify(EXPECTED_RECEIVER_OPTIONS)) {
    fail('DSP input manifest revision or receiver settings changed');
  }
  for (const pinned of receipt.source_files) {
    const bytes = fs.readFileSync(path.join(ROOT, pinned.path));
    if (canonicalTextSha256(bytes) !== pinned.sha256.toLowerCase()) fail(`base replay source changed: ${pinned.path}`);
  }

  const archiveRows = archive.records.filter((row) => row.format === 'e4u32' && row.group === 'randomized_matrix');
  const inputRows = inputManifest.receivers.filter((row) => row.label === 'randomized_matrix');
  if (archiveRows.length !== 18 || inputRows.length !== 18) fail('expected exactly 18 randomized-matrix E4 records');
  const archiveByPath = new Map(archiveRows.map((row) => [row.path, row]));
  const inputByPath = new Map(inputRows.map((row) => [row.path, row]));
  if (archiveByPath.size !== 18 || inputByPath.size !== 18) fail('duplicate archive or DSP input paths');

  const records = [];
  for (const baseRow of receipt.records) {
    const input = inputByPath.get(baseRow.path);
    const archived = archiveByPath.get(baseRow.path);
    if (!input || !archived) fail(`base receipt input not found in pinned manifests: ${baseRow.path}`);
    if (baseRow.sha256.toLowerCase() !== input.sha256.toLowerCase()
        || archived.sha256.toLowerCase() !== input.sha256.toLowerCase()
        || archived.count !== input.sample_count || baseRow.sample_count !== input.sample_count
        || archived.revision !== EXPECTED_SYNTHESIS_REVISION || archived.root !== 'synthesis'
        || !close(archived.reportedSampleRate, input.sample_rate)
        || !close(baseRow.sample_rate_hz_reported, input.sample_rate)) {
      fail(`archive/DSP/base-receipt identity mismatch: ${baseRow.path}`);
    }
    const raw = safeRead(synthesisRoot, input.path, input.sha256, `raw E4 ${input.path}`);
    const samples = decodeE4(raw, input.sample_count, input.path);
    const sidecarBytes = safeRead(synthesisRoot, input.capture, input.capture_receipt_sha256, `capture sidecar ${input.path}`);
    const capture = JSON.parse(sidecarBytes.toString('utf8'));
    assertProfileCapture(capture, input, archived, baseRow);
    if (baseRow.capture_sidecar !== input.capture
        || baseRow.capture_sidecar_sha256.toLowerCase() !== input.capture_receipt_sha256.toLowerCase()) {
      fail(`base receipt capture sidecar identity mismatch: ${input.path}`);
    }
    const fit = baseRow.header_fit;
    if (!isObject(fit) || !Number.isInteger(fit.start_sample) || !Number.isFinite(fit.period_samples)
        || !Number.isFinite(fit.threshold) || !Number.isFinite(fit.mark_minus_space)
        || fit.mark_minus_space === 0) fail(`invalid pinned header-only fit: ${input.path}`);
    const levels = apertureLevels(samples, fit);
    const bits = rawProfileBits(input.profile);
    const model = modelOutput(levels, bits);
    records.push({
      block: baseRow.block,
      profile: baseRow.profile,
      role: baseRow.role,
      path: baseRow.path,
      sha256: baseRow.sha256.toLowerCase(),
      sample_count: baseRow.sample_count,
      header_fit: {
        start_sample: fit.start_sample,
        period_samples: fit.period_samples,
        score: fit.score,
        accepted: fit.accepted,
        threshold: fit.threshold,
        mark_minus_space: fit.mark_minus_space,
      },
      model,
    });
  }
  records.sort((a, b) => a.block - b.block || a.profile - b.profile || (a.role === 'active' ? -1 : 1));
  if (records.filter((row) => row.role === 'active').length !== 9
      || records.filter((row) => row.role === 'off').length !== 9) fail('expected nine active and nine matched-off records');
  const pairs = groupPairs(records);

  const byProfile = [0, 1, 2].map((profile) => ({
    profile,
    ...summarizeGroup(pairs.filter((pair) => pair.profile === profile)),
  }));
  const byBlock = [1, 2, 3].map((block) => ({
    block,
    ...summarizeGroup(pairs.filter((pair) => pair.block === block)),
  }));
  const byProfileBlock = pairs.map((pair) => ({ ...pair }));
  const dataInputs = records.map((row) => ({ path: row.path, sha256: row.sha256 }));
  return {
    schema: 'sdr8266-e4-symbol-history-model-v1',
    claim_class: 'RETROSPECTIVE_DESCRIPTIVE_ONLY',
    physical_operations: 'NONE; no hardware, serial ports, capture, seed, or transmission used',
    hardware_accessed: false,
    radio_emission: false,
    method: {
      training_indices: TRAIN_INDICES,
      predecessor_eval_indices: PRED_EVAL_INDICES,
      successor_eval_indices: SUCC_EVAL_INDICES,
      bit_order: 'MSB first per byte',
      observed_units: 'raw unsigned E4 register aperture means',
      fit: 'ordinary least squares with intercept; M0 and both M1 models use the same header-only symbols k=1..14',
      node_solver: 'direct normal equations with partial pivoting',
      independent_python_solver: 'numpy.linalg.lstsq with rcond=None (SVD-backed path)',
      numpy_version: '2.5.5',
      gain: 'G = 1 - SSE(M1)/SSE(M0); undefined if matched M0 tail SSE is non-finite or <= 1e-18 raw-units-squared',
      inference: 'descriptive means and matched pairs only; no p-values, confidence intervals, or PASS/FAIL gate',
    },
    interpretation_limits: [
      'The data are one historical randomized-matrix capture series; prior descriptive analyses exist.',
      'Source-off fits inherit best-header-selection bias and serve only as a descriptive placebo.',
      'A predecessor or successor improvement is a sample-domain prediction result and does not identify estimator memory, aperture phase, receiver state, or another physical cause.',
      'The E4 values are uncalibrated derived-register means; reported sample cadence is not an independent RF sample clock.',
      'No absolute RF amplitude, coherent complex-I/Q meaning, transfer function, or cross-session replication is inferred.',
    ],
    provenance: {
      synthesis_revision: EXPECTED_SYNTHESIS_REVISION,
      archive_manifest_sha256: EXPECTED_ARCHIVE_SHA256,
      dsp_input_manifest_sha256: EXPECTED_INPUTS_SHA256,
      base_receipt: sourceIdentity(RECEIPT_REL),
      pre_replay_freeze: sourceIdentity(FREEZE_REL),
      method: sourceIdentity(METHOD_REL),
      node_analysis: sourceIdentity(SCRIPT_REL),
      python_oracle: sourceIdentity(ORACLE_REL),
      qualification_sources: freeze.qualification_sources,
      base_receipt_source_files: receipt.source_files,
      input_records: dataInputs,
    },
    summary: {
      record_count: records.length,
      pair_count: pairs.length,
      active_records: 9,
      matched_off_records: 9,
      predecessor: summarize(pairs, 'predecessor'),
      successor: summarize(pairs, 'successor'),
    },
    by_profile: byProfile,
    by_block: byBlock,
    by_profile_block: byProfileBlock,
    pairs,
    records,
  };
}
function assert(condition, message) { if (!condition) fail(`self-test failed: ${message}`); }
function selfTest() {
  const bits = frameBits(PROFILE_FRAMES.get(0));
  const generate = (mode, alpha, direct, history) => bits.map((bit, k) => {
    const neighbor = mode === 'predecessor' ? (k === 0 ? 0 : bits[k - 1])
      : mode === 'successor' ? (k === 39 ? 0 : bits[k + 1]) : 0;
    return alpha + direct * bit + history * neighbor;
  });
  const staticResult = modelOutput(generate('static', 7, 3, 0), bits);
  assert(staticResult.m0_predecessor_eval_sse < 1e-18, 'static-only M0 predicts held-out symbols');
  assert(staticResult.predecessor_relative_sse_reduction === null, 'zero M0 SSE yields undefined predecessor gain');
  const predecessorResult = modelOutput(generate('predecessor', 7, 3, 1.25), bits);
  assert(predecessorResult.m1_predecessor_eval_sse < 1e-18, 'known predecessor carryover is recovered out of sample');
  assert(predecessorResult.predecessor_relative_sse_reduction > 0.99, 'predecessor model improves over static');
  const successorResult = modelOutput(generate('successor', 7, 3, -0.9), bits);
  assert(successorResult.m1_successor_eval_sse < 1e-18, 'known successor term is recovered out of sample');
  assert(successorResult.successor_relative_sse_reduction > 0.99, 'successor model improves over static');
  return { checks: 6, static_only: 'PASS', predecessor_carryover: 'PASS', successor_phase_control: 'PASS' };
}
function writeNewJson(outputPath, value) {
  const rootReal = fs.realpathSync(ROOT);
  const absolute = path.resolve(rootReal, outputPath);
  const relative = path.relative(rootReal, absolute);
  if (relative.startsWith('..') || path.isAbsolute(relative)) fail('output path must stay inside repository');
  if (fs.existsSync(absolute)) fail(`refusing to overwrite ${relative}`);
  fs.mkdirSync(path.dirname(absolute), { recursive: true });
  const bytes = Buffer.from(JSON.stringify(value, null, 2) + '\n', 'utf8');
  const fd = fs.openSync(absolute, 'wx');
  try { fs.writeFileSync(fd, bytes); } finally { fs.closeSync(fd); }
  return { path: relative.replaceAll(path.sep, '/'), sha256: sha256(bytes) };
}
function main(args) {
  const command = args[0];
  if (command === 'self-test') {
    console.log(JSON.stringify(selfTest(), null, 2));
    return;
  }
  if (command !== 'run' || args.length !== 3) {
    fail('usage: node e4_symbol_history_model.mjs self-test | run <synthesis-root> <output-json>');
  }
  const synthesisRoot = path.resolve(args[1]);
  const output = args[2];
  const result = analyze(synthesisRoot);
  const written = writeNewJson(output, result);
  console.log(JSON.stringify({ status: 'PASS', ...written, summary: result.summary }, null, 2));
}

if (import.meta.url === `file://${process.argv[1]?.replaceAll('\\', '/')}`
    || path.resolve(process.argv[1] || '') === path.resolve(fileURLToPath(import.meta.url))) {
  try { main(process.argv.slice(2)); } catch (error) { console.error(String(error?.stack || error)); process.exitCode = 1; }
}

export { analyze, apertureLevels, fitOls, frameBits, modelOutput, selfTest };
