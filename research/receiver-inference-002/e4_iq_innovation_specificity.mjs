#!/usr/bin/env node
/**
 * Retrospective E4/CF32 innovation-specificity audit.
 *
 * This pure offline analysis checks the archived capture chain, then asks
 * whether first-difference association is unique to the exact E4/CF32 pairing
 * or persists at fixed positive shifts. It makes no physical or calibration
 * claim and computes no inferential p-values.
 */
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const SCRIPT_PATH = path.resolve(fileURLToPath(import.meta.url));
const ROOT = path.resolve(path.dirname(SCRIPT_PATH), '../..');
const SCRIPT_REL = 'research/receiver-inference-002/e4_iq_innovation_specificity.mjs';
const ORACLE_REL = 'research/receiver-inference-002/e4_iq_innovation_specificity_oracle.py';
const MANIFEST_REL = 'evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.final.json';
const PLAN_REL = 'research/receiver-inference-002/e4-prospective-holdout-plan.json';
const MANIFEST_SHA256 = 'e45d227f3123916faf10b226dce028572fe9acd8696717a6edebcbc3c56660b5';
const PLAN_SHA256 = 'b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf';
const SCHEDULE_SHA256 = '1551360a64d63a2fcd4f68105d5ea6960cb6d426f54aca4d8d9cfab75246e5e9';
const EXPECTED_RECORDS = 36;
const EXPECTED_PAIRS = 18;
const E4_COUNT = 1024;
const IQ_COUNT = 4096;
const STRIDE = 4;
const LAGS = [0, 1, 4, 16, 64];

function fail(message) {
  throw new Error(message);
}

function isObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function sha256(bytes) {
  return crypto.createHash('sha256').update(bytes).digest('hex');
}

function rootPath(root, relative) {
  if (typeof relative !== 'string' || relative.length === 0
      || relative.includes('\\') || path.posix.isAbsolute(relative)
      || path.win32.isAbsolute(relative)
      || relative.split('/').some((part) => part === '..' || part === '')) {
    fail('unsafe repository-relative path');
  }
  const rootReal = fs.realpathSync(root);
  const candidate = path.resolve(rootReal, ...relative.split('/'));
  const real = fs.realpathSync(candidate);
  if (!real.startsWith(rootReal + path.sep)) fail('input resolves outside repository: ' + relative);
  return real;
}

function readBytes(root, relative, expectedHash, label) {
  if (typeof expectedHash !== 'string' || !/^[0-9a-f]{64}$/u.test(expectedHash)) {
    fail('invalid SHA-256 for ' + label);
  }
  const bytes = fs.readFileSync(rootPath(root, relative));
  const digest = sha256(bytes);
  if (digest !== expectedHash) fail('SHA-256 mismatch for ' + label + ': ' + relative);
  return { bytes, digest, path: relative };
}

function readJson(root, relative, expectedHash, label) {
  const ref = readBytes(root, relative, expectedHash, label);
  let value;
  try {
    value = JSON.parse(ref.bytes.toString('utf8'));
  } catch (error) {
    fail('invalid UTF-8 JSON for ' + label + ': ' + String(error));
  }
  if (!isObject(value)) fail('JSON object required for ' + label);
  return { ...ref, value };
}

function checkedRef(value, label) {
  if (!isObject(value) || typeof value.path !== 'string' || typeof value.sha256 !== 'string'
      || !/^[0-9a-f]{64}$/u.test(value.sha256)) {
    fail('invalid path/hash reference for ' + label);
  }
  return { path: value.path, sha256: value.sha256 };
}

function readNamedJson(root, parentPath, name, expectedHash, label) {
  if (typeof name !== 'string' || name.length === 0 || name.includes('/')
      || name.includes('\\') || name === '.' || name === '..') {
    fail('expected a simple evidence filename for ' + label);
  }
  const relative = path.posix.join(path.posix.dirname(parentPath), name);
  return readJson(root, relative, expectedHash, label);
}

function sameJson(left, right) {
  return JSON.stringify(left) === JSON.stringify(right);
}

function assertValue(actual, expected, label) {
  if (actual !== expected) fail(label + ' mismatch');
}

function validateDataset(root) {
  const planRead = readJson(root, PLAN_REL, PLAN_SHA256, 'frozen plan');
  const manifestRead = readJson(root, MANIFEST_REL, MANIFEST_SHA256, 'final manifest');
  const plan = planRead.value;
  const manifest = manifestRead.value;
  if (plan.schema !== 'sdr8266-e4-prospective-holdout-plan-v1'
      || !Array.isArray(plan.schedule) || plan.schedule.length !== EXPECTED_RECORDS
      || sha256(Buffer.from(JSON.stringify(plan.schedule), 'utf8')) !== SCHEDULE_SHA256
      || plan.schedule_sha256 !== SCHEDULE_SHA256) {
    fail('frozen plan or schedule identity mismatch');
  }
  if (manifest.schema !== 'sdr8266-e4-prospective-holdout-captures-v1'
      || manifest.claim_class !== 'PHYSICAL' || manifest.result !== 'PASS'
      || manifest.plan_sha256 !== PLAN_SHA256 || manifest.schedule_sha256 !== SCHEDULE_SHA256
      || !Array.isArray(manifest.records) || manifest.records.length !== EXPECTED_RECORDS) {
    fail('manifest identity or completed capture result mismatch');
  }
  const session = manifest.session;
  const geometry = session?.geometry;
  if (!isObject(session) || session.receiver_board !== 'Board A'
      || session.original_images_restored_and_read_back !== true
      || session.postrun_all_radios_off !== true
      || geometry?.antenna_center_spacing_cm !== 31 || geometry?.pcb_edge_gap_cm !== 29) {
    fail('session restoration or confirmed 31 cm / 29 cm geometry mismatch');
  }
  const protocolGeometry = plan.fixed_protocol?.geometry;
  if (protocolGeometry?.antenna_center_spacing_cm !== 31
      || protocolGeometry?.pcb_edge_gap_cm !== 29
      || protocolGeometry?.antenna_traces_same_direction !== true) {
    fail('pinned plan geometry mismatch');
  }
  if (plan.design?.profiles?.join(',') !== '0,1,2'
      || plan.design?.blocks?.join(',') !== '1,2,3,4,5,6'
      || plan.design?.matched_pairs !== EXPECTED_PAIRS || plan.design?.captures !== EXPECTED_RECORDS) {
    fail('pinned plan balance differs from 3 profiles × 6 blocks × one pair');
  }

  const plannedById = new Map();
  for (const row of plan.schedule) {
    if (!isObject(row) || typeof row.capture_id !== 'string' || plannedById.has(row.capture_id)) {
      fail('duplicate or malformed schedule row');
    }
    plannedById.set(row.capture_id, row);
  }
  const manifestById = new Map();
  for (let index = 0; index < manifest.records.length; index += 1) {
    const row = manifest.records[index];
    if (!isObject(row) || typeof row.capture_id !== 'string' || manifestById.has(row.capture_id)) {
      fail('duplicate or malformed manifest row');
    }
    const planned = plan.schedule[index];
    if (row.capture_id !== planned.capture_id) fail('manifest order differs from frozen schedule');
    for (const key of ['sequence', 'capture_id', 'pair_id', 'block', 'pair_index_in_block',
      'profile', 'role', 'active_first', 'expected_frame_hex']) {
      if (row[key] !== planned[key]) fail('plan/manifest row identity mismatch at ' + key);
    }
    manifestById.set(row.capture_id, row);
  }
  if (plannedById.size !== EXPECTED_RECORDS || manifestById.size !== EXPECTED_RECORDS) {
    fail('expected exactly 36 unique schedule and capture identities');
  }
  return {
    plan, manifest, manifestById,
    planRef: { path: PLAN_REL, sha256: planRead.digest },
    manifestRef: { path: MANIFEST_REL, sha256: manifestRead.digest },
    scheduleSha256: SCHEDULE_SHA256,
    geometry: {
      antenna_center_spacing_cm: geometry.antenna_center_spacing_cm,
      pcb_edge_gap_cm: geometry.pcb_edge_gap_cm,
    },
  };
}

function finiteFloat(bytes, offset, label) {
  const value = bytes.readFloatLE(offset);
  if (!Number.isFinite(value)) fail('non-finite float32 in ' + label);
  return value;
}

function pearson(left, right) {
  if (!Array.isArray(left) || !Array.isArray(right) || left.length !== right.length || left.length < 2) {
    fail('Pearson input length mismatch');
  }
  let sx = 0;
  let sy = 0;
  for (let index = 0; index < left.length; index += 1) {
    if (!Number.isFinite(left[index]) || !Number.isFinite(right[index])) fail('non-finite Pearson input');
    sx += left[index];
    sy += right[index];
  }
  const mx = sx / left.length;
  const my = sy / right.length;
  let sxx = 0;
  let syy = 0;
  let sxy = 0;
  for (let index = 0; index < left.length; index += 1) {
    const dx = left[index] - mx;
    const dy = right[index] - my;
    sxx += dx * dx;
    syy += dy * dy;
    sxy += dx * dy;
  }
  if (!(sxx > 0) || !(syy > 0)) fail('constant first-difference series');
  const result = sxy / Math.sqrt(sxx * syy);
  if (!Number.isFinite(result) || Math.abs(result) >= 1) fail('correlation is not finite and invertible');
  return result;
}

function median(values) {
  if (!Array.isArray(values) || values.length === 0) fail('median requires values');
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

export function analyzeInnovationLogs(logE4, logPower) {
  if (!Array.isArray(logE4) || !Array.isArray(logPower)
      || logE4.length !== E4_COUNT || logPower.length !== E4_COUNT
      || [...logE4, ...logPower].some((value) => !Number.isFinite(value))) {
    fail('innovation inputs must be 1,024 finite paired log samples');
  }
  const deltaE4 = logE4.slice(1).map((value, index) => value - logE4[index]);
  const deltaPower = logPower.slice(1).map((value, index) => value - logPower[index]);
  const rows = LAGS.map((lag) => {
    const count = deltaE4.length - lag;
    const r = pearson(deltaE4.slice(0, count), deltaPower.slice(lag, lag + count));
    return {
      lag_e4_samples: lag,
      lag_cf32_samples: STRIDE * lag,
      paired_difference_count: count,
      pearson_r: r,
      fisher_z: Math.atanh(r),
    };
  });
  const zero = rows[0].fisher_z;
  const shiftedMedian = median(rows.slice(1).map((row) => row.fisher_z));
  return {
    lag_correlations: rows,
    shifted_fisher_z_median: shiftedMedian,
    specificity_score: zero - shiftedMedian,
  };
}

function checkStatusInfo(status, alias, label) {
  if (!isObject(status) || status.result !== 'PASS' || status.claim_class !== 'PHYSICAL'
      || status.device_alias !== alias || status.radio_off_verified !== true
      || !isObject(status.firmware) || status.firmware.radio !== 'off') {
    fail(label + ' is not a matching radio-off status');
  }
}

function validateSourceState(source, planned, captureId) {
  if (source.schema !== 'sdr8266-e4-holdout-row-source-state-v1'
      || source.claim_class !== 'PHYSICAL' || source.result !== 'PASS'
      || source.capture_id !== captureId || source.role !== planned.role
      || source.device_alias !== 'Board B' || source.sequence !== planned.sequence) {
    fail('source-state identity mismatch for ' + captureId);
  }
  checkStatusInfo(source.pre_info, 'Board B', captureId + ' source pre-info');
  checkStatusInfo(source.post_info, 'Board B', captureId + ' source post-info');
  if (source.stop_verified !== true || source.estop_command_sent !== false) {
    fail('source stop or emergency-stop status mismatch for ' + captureId);
  }
  if (planned.role === 'active') {
    if (source.phase !== 'post_active' || source.start_command_sent !== true
        || source.start_verified !== true || source.tx_start_count !== 1
        || source.frame_complete_verified !== true || source.frame_hex !== planned.expected_frame_hex
        || source.frame_profile_id !== planned.profile) {
      fail('active source frame/start controls mismatch for ' + captureId);
    }
  } else if (source.phase !== 'off_capture' || source.start_command_sent !== false
      || source.start_verified !== false || source.tx_start_count !== 0
      || source.frame_complete_verified !== false || source.frame_hex !== null
      || source.frame_profile_id !== null) {
    fail('off source control mismatch for ' + captureId);
  }
}

function validateIdleState(status, captureId, phase) {
  checkStatusInfo(status, 'Board C', captureId + ' idle ' + phase);
}

function analyzeCapture(root, row, planned, expectedPlanHash) {
  const rawRef = checkedRef(row.raw, 'E4 raw');
  const e4Bytes = readBytes(root, rawRef.path, rawRef.sha256, row.capture_id + ' E4 raw').bytes;
  if (e4Bytes.length !== E4_COUNT * 4) fail('E4 raw byte count mismatch for ' + row.capture_id);
  const e4 = new Array(E4_COUNT);
  for (let index = 0; index < E4_COUNT; index += 1) {
    e4[index] = e4Bytes.readUInt32LE(index * 4);
  }

  const sidecarRef = checkedRef(row.sidecar, 'capture sidecar');
  const sidecarRead = readJson(root, sidecarRef.path, sidecarRef.sha256, row.capture_id + ' capture sidecar');
  const sidecar = sidecarRead.value;
  const e4MetaRef = checkedRef(row.metadata, 'E4 metadata');
  const e4MetaRead = readJson(root, e4MetaRef.path, e4MetaRef.sha256, row.capture_id + ' E4 metadata');
  const e4Meta = e4MetaRead.value;
  const bindingRef = checkedRef(row.binding, 'capture binding');
  const binding = readJson(root, bindingRef.path, bindingRef.sha256, row.capture_id + ' capture binding').value;
  const sourceRef = checkedRef(row.source_state, 'source-state receipt');
  const source = readJson(root, sourceRef.path, sourceRef.sha256, row.capture_id + ' source state').value;

  if (binding.schema !== 'sdr8266-e4-prospective-capture-binding-v1'
      || binding.claim_class !== 'PHYSICAL' || binding.plan_sha256 !== expectedPlanHash
      || binding.capture_id !== row.capture_id || binding.pair_id !== planned.pair_id
      || binding.profile !== planned.profile || binding.role !== planned.role
      || binding.block !== planned.block || binding.sequence !== planned.sequence
      || binding.active_first !== planned.active_first
      || binding.expected_frame_hex !== planned.expected_frame_hex
      || binding.receiver_alias !== 'Board A' || binding.source_alias !== 'Board B'
      || !sameJson(binding.raw, rawRef) || !sameJson(binding.metadata, e4MetaRef)
      || !sameJson(binding.sidecar, sidecarRef) || !sameJson(binding.source_state, sourceRef)) {
    fail('capture binding does not match schedule and manifest for ' + row.capture_id);
  }
  const holdout = sidecar.e4_holdout;
  const e4Series = sidecar.e4_series;
  if (sidecar.claim_class !== 'PHYSICAL' || sidecar.result !== 'PASS'
      || sidecar.device_alias !== 'Board A' || sidecar.channel !== 1
      || sidecar.sample_decimation !== 16 || sidecar.window_k !== 11
      || sidecar.requested_samples !== IQ_COUNT || sidecar.received_samples !== IQ_COUNT
      || sidecar.receiver_preparation?.readback_verified !== true
      || sidecar.receiver_preparation?.gain_profile !== 'sp8esa-rf0-vga0'
      || sidecar.receiver_preparation?.rf_gain_code !== 0
      || sidecar.receiver_preparation?.vga_gain_code !== 0
      || sidecar.receiver_preparation?.pll_offset_units !== 0
      || !isObject(holdout) || holdout.capture_id !== row.capture_id
      || holdout.pair_id !== planned.pair_id || holdout.profile !== planned.profile
      || holdout.role !== planned.role || holdout.block !== planned.block
      || holdout.sequence !== planned.sequence || holdout.active_first !== planned.active_first
      || !isObject(e4Series) || e4Series.sample_count !== E4_COUNT
      || e4Series.sample_stride !== STRIDE || e4Series.raw_file !== path.posix.basename(rawRef.path)
      || e4Series.raw_sha256 !== rawRef.sha256 || e4Series.metadata_file !== path.posix.basename(e4MetaRef.path)
      || e4Series.metadata_sha256 !== e4MetaRef.sha256) {
    fail('capture sidecar/settings mismatch for ' + row.capture_id);
  }
  if (e4Meta.format !== 'SDR8266-E4U32-v1' || e4Meta.endianness !== 'little'
      || e4Meta.register !== '0x600005E4' || e4Meta.sample_count !== E4_COUNT
      || e4Meta.sample_decimation !== 16 || e4Meta.iq_sample_stride !== STRIDE
      || e4Meta.raw_file !== path.posix.basename(rawRef.path)
      || e4Meta.raw_sha256 !== rawRef.sha256
      || e4Meta.paired_iq_file !== sidecar.complex_file
      || e4Meta.device_alias !== 'Board A' || e4Meta.estimator_channel !== 1) {
    fail('E4 metadata mismatch for ' + row.capture_id);
  }
  const complexRef = {
    path: path.posix.join(path.posix.dirname(sidecarRef.path), sidecar.complex_file),
    sha256: sidecar.complex_sha256,
  };
  const cf32Bytes = readBytes(root, complexRef.path, complexRef.sha256, row.capture_id + ' CF32 raw').bytes;
  if (cf32Bytes.length !== IQ_COUNT * 8) fail('CF32 raw byte count mismatch for ' + row.capture_id);
  const cf32MetaRead = readNamedJson(
    root, sidecarRef.path, sidecar.metadata_file, sidecar.metadata_sha256, row.capture_id + ' CF32 metadata',
  );
  const cf32Meta = cf32MetaRead.value;
  if (sidecar.complex_file !== path.posix.basename(complexRef.path)
      || cf32Meta.format !== 'complex-f32-le-interleaved-iq'
      || cf32Meta.sample_count !== IQ_COUNT || cf32Meta.sample_decimation !== 16
      || cf32Meta.iq_order !== 'I,Q' || cf32Meta.claim_class !== 'PHYSICAL'
      || cf32Meta.device_alias !== 'Board A' || cf32Meta.estimator_channel !== 1
      || cf32Meta.estimator_window_k !== 11 || cf32Meta.e4_series_stride !== STRIDE
      || cf32Meta.requested_pll_offset_units !== 0
      || cf32Meta.receiver_preparation?.readback_verified !== true
      || cf32Meta.receiver_preparation?.gain_profile !== 'sp8esa-rf0-vga0'
      || e4Meta.paired_iq_file !== sidecar.complex_file
      || sidecar.metadata_file !== path.posix.basename(cf32MetaRead.path)
      || sidecar.metadata_sha256 !== cf32MetaRead.digest) {
    fail('CF32 metadata/pairing mismatch for ' + row.capture_id);
  }

  validateSourceState(source, planned, row.capture_id);
  validateIdleState(row.idle_board_pre_info, row.capture_id, 'pre');
  validateIdleState(row.idle_board_post_info, row.capture_id, 'post');

  const logE4 = new Array(E4_COUNT);
  const logPower = new Array(E4_COUNT);
  for (let index = 0; index < E4_COUNT; index += 1) {
    logE4[index] = Math.log1p(e4[index]);
    const cfIndex = STRIDE * index;
    const real = finiteFloat(cf32Bytes, cfIndex * 8, 'CF32 I');
    const imag = finiteFloat(cf32Bytes, cfIndex * 8 + 4, 'CF32 Q');
    const power = real * real + imag * imag;
    if (!Number.isFinite(power)) fail('non-finite CF32 power for ' + row.capture_id);
    logPower[index] = Math.log1p(power);
  }
  const analysis = analyzeInnovationLogs(logE4, logPower);
  return {
    sequence: planned.sequence,
    capture_id: planned.capture_id,
    pair_id: planned.pair_id,
    block: planned.block,
    pair_index_in_block: planned.pair_index_in_block,
    profile: planned.profile,
    role: planned.role,
    active_first: planned.active_first,
    expected_frame_hex: planned.expected_frame_hex,
    lag_correlations: analysis.lag_correlations,
    shifted_fisher_z_median: analysis.shifted_fisher_z_median,
    specificity_score: analysis.specificity_score,
    inputs: {
      e4_raw: { path: rawRef.path, sha256: rawRef.sha256, byte_count: e4Bytes.length },
      cf32_raw: { path: complexRef.path, sha256: complexRef.sha256, byte_count: cf32Bytes.length },
      capture_sidecar: { path: sidecarRef.path, sha256: sidecarRead.digest },
      e4_metadata: { path: e4MetaRef.path, sha256: e4MetaRead.digest },
      cf32_metadata: { path: cf32MetaRead.path, sha256: cf32MetaRead.digest },
      capture_binding: { path: bindingRef.path, sha256: bindingRef.sha256 },
      source_state: { path: sourceRef.path, sha256: sourceRef.sha256 },
    },
  };
}

function groupPairs(records, schedule) {
  const byId = new Map(records.map((row) => [row.capture_id, row]));
  const pairMap = new Map();
  for (const planned of schedule) {
    if (!pairMap.has(planned.pair_id)) pairMap.set(planned.pair_id, []);
    pairMap.get(planned.pair_id).push(planned);
  }
  if (pairMap.size !== EXPECTED_PAIRS) fail('expected exactly 18 scheduled matched pairs');
  const pairs = [];
  for (const [pairId, members] of pairMap) {
    if (members.length !== 2) fail('scheduled pair must contain two rows: ' + pairId);
    const activePlan = members.find((row) => row.role === 'active');
    const offPlan = members.find((row) => row.role === 'off');
    if (!activePlan || !offPlan || activePlan.profile !== offPlan.profile
        || activePlan.block !== offPlan.block || activePlan.active_first !== offPlan.active_first
        || activePlan.pair_index_in_block !== offPlan.pair_index_in_block) {
      fail('invalid active/off schedule pair: ' + pairId);
    }
    const active = byId.get(activePlan.capture_id);
    const off = byId.get(offPlan.capture_id);
    if (!active || !off) fail('missing analyzed capture in pair ' + pairId);
    pairs.push({
      pair_id: pairId,
      profile: active.profile,
      block: active.block,
      pair_index_in_block: active.pair_index_in_block,
      active_first: active.active_first,
      active_capture_id: active.capture_id,
      off_capture_id: off.capture_id,
      active_specificity_score: active.specificity_score,
      off_specificity_score: off.specificity_score,
      active_minus_off_specificity_score: active.specificity_score - off.specificity_score,
    });
  }
  return pairs.sort((a, b) => a.profile - b.profile || a.block - b.block
    || a.pair_index_in_block - b.pair_index_in_block);
}

function summarize(pairs) {
  if (pairs.length === 0) {
    return {
      matched_pair_count: 0, active_mean_specificity_score: null,
      active_median_specificity_score: null, off_mean_specificity_score: null,
      off_median_specificity_score: null, mean_active_minus_off: null,
      median_active_minus_off: null, minimum_active_minus_off: null,
      maximum_active_minus_off: null, summary_scope: 'Descriptive only; no inferential test.',
    };
  }
  const active = pairs.map((pair) => pair.active_specificity_score);
  const off = pairs.map((pair) => pair.off_specificity_score);
  const differences = pairs.map((pair) => pair.active_minus_off_specificity_score);
  const mean = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;
  return {
    matched_pair_count: pairs.length,
    active_mean_specificity_score: mean(active),
    active_median_specificity_score: median(active),
    off_mean_specificity_score: mean(off),
    off_median_specificity_score: median(off),
    mean_active_minus_off: mean(differences),
    median_active_minus_off: median(differences),
    minimum_active_minus_off: Math.min(...differences),
    maximum_active_minus_off: Math.max(...differences),
    summary_scope: 'Descriptive only; no inferential test.',
  };
}

function buildSummaries(pairs) {
  const byProfile = [0, 1, 2].map((profile) => ({
    profile,
    ...summarize(pairs.filter((pair) => pair.profile === profile)),
  }));
  const byBlock = [1, 2, 3, 4, 5, 6].map((block) => ({
    block,
    ...summarize(pairs.filter((pair) => pair.block === block)),
  }));
  const byProfileAndBlock = [0, 1, 2].flatMap((profile) => [1, 2, 3, 4, 5, 6].map((block) => ({
    profile,
    block,
    ...summarize(pairs.filter((pair) => pair.profile === profile && pair.block === block)),
  })));
  return { overall: summarize(pairs), by_profile: byProfile, by_block: byBlock,
    by_profile_and_block: byProfileAndBlock };
}

function sourceHash(root, relative, label) {
  const bytes = fs.readFileSync(rootPath(root, relative));
  return { path: relative, sha256: sha256(bytes), label };
}

export function runInnovationSpecificity(root = ROOT) {
  const resolvedRoot = fs.realpathSync(root);
  const verified = validateDataset(resolvedRoot);
  const records = verified.plan.schedule.map((planned) => {
    const row = verified.manifestById.get(planned.capture_id);
    return analyzeCapture(resolvedRoot, row, planned, verified.planRef.sha256);
  });
  const pairs = groupPairs(records, verified.plan.schedule);
  const profiles = [...new Set(pairs.map((pair) => pair.profile))].sort((a, b) => a - b);
  const blocks = [...new Set(pairs.map((pair) => pair.block))].sort((a, b) => a - b);
  if (pairs.length !== EXPECTED_PAIRS || JSON.stringify(profiles) !== '[0,1,2]'
      || JSON.stringify(blocks) !== '[1,2,3,4,5,6]'
      || profiles.some((profile) => pairs.filter((pair) => pair.profile === profile).length !== 6)
      || blocks.some((block) => pairs.filter((pair) => pair.block === block).length !== 3)) {
    fail('scheduled pair balance is not 3 profiles × 6 blocks');
  }
  return {
    schema: 'sdr8266-e4-iq-innovation-specificity-v1',
    status: 'PASS',
    claim_class: 'RETROSPECTIVE_EXPLORATORY',
    hardware_accessed: false,
    radio_emission: false,
    physical_operations: 'NOT_RUN_IN_THIS_ANALYSIS',
    inference: 'Descriptive paired summaries only; no p-values, assignment tests, confidence intervals, or lag selection are computed.',
    interpretation_boundary: 'This measures first-difference association between two paired estimator outputs in one Board A session. It cannot establish register semantics, calibrated RF power, independent RF observations, or message recovery.',
    method: {
      input_pairing: 'e[n]=log1p(E4[n]); p[n]=log1p(I[4n]^2+Q[4n]^2), using metadata-pinned stride 4',
      transform: 'delta_e[n]=e[n+1]-e[n]; delta_p[n]=p[n+1]-p[n], for n=0..1022',
      fixed_positive_lags_e4_samples: [...LAGS],
      equivalent_fixed_cf32_offsets: LAGS.map((lag) => STRIDE * lag),
      correlation: 'r(k)=corr(delta_e[n],delta_p[n+k]) over the valid overlap; Fisher z=atanh(r)',
      specificity_score: 'S=atanh(r(0))-median(atanh(r(1)),atanh(r(4)),atanh(r(16)),atanh(r(64)))',
      matched_statistic: 'Per scheduled pair: S_active-S_off; report descriptive mean, median, minimum and maximum overall and by profile/block.',
      counts: {
        captures: EXPECTED_RECORDS,
        matched_pairs: EXPECTED_PAIRS,
        samples_per_series: E4_COUNT,
        base_iq_stride: STRIDE,
        differences_at_zero_lag: E4_COUNT - 1,
        differences_by_lag: LAGS.map((lag) => ({ lag_e4_samples: lag, count: E4_COUNT - 1 - lag })),
      },
      analysis_status: 'Retrospective method selected after inspection of the Board A corpus; descriptive only.',
    },
    inputs: {
      final_manifest: verified.manifestRef,
      plan: verified.planRef,
      schedule_sha256: verified.scheduleSha256,
      capture_count: records.length,
      matched_pair_count: pairs.length,
      geometry: verified.geometry,
      hash_validation: 'Plan, schedule, manifest, capture bindings, source-state receipts, sidecars, E4/CF32 metadata, and all E4/CF32 raw streams were independently checked by this implementation.',
    },
    source_hashes: [
      sourceHash(resolvedRoot, SCRIPT_REL, 'Node implementation'),
      sourceHash(resolvedRoot, ORACLE_REL, 'independent Python oracle'),
    ],
    records,
    pairs,
    summaries: buildSummaries(pairs),
  };
}

function makeRng(seed) {
  let state = seed >>> 0;
  return () => {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    state >>>= 0;
    return state / 4294967296;
  };
}

function cumulative(values) {
  let sum = 0;
  return values.map((value) => {
    sum += value;
    return sum;
  });
}

export function runSyntheticControls() {
  const count = E4_COUNT;
  const slowE = makeRng(0x51e4a001);
  const slowP = makeRng(0x51cf3202);
  const slowEnvelope = (n) => 0.6 * Math.sin((2 * Math.PI * n) / 7000)
    + 0.23 * Math.cos((2 * Math.PI * n) / 4200)
    + 0.11 * Math.sin((2 * Math.PI * n) / 1300);
  const slowLogE = Array.from({ length: count }, (_, n) =>
    8 + slowEnvelope(n) + (slowE() - 0.5) * 0.0001);
  const slowLogP = Array.from({ length: count }, (_, n) =>
    8 + slowEnvelope(n) + (slowP() - 0.5) * 0.0001);
  const slow = analyzeInnovationLogs(slowLogE, slowLogP);
  if (!(slow.specificity_score < 0.4
      && slow.lag_correlations[0].pearson_r > 0.7
      && slow.lag_correlations[4].pearson_r > 0.7)) {
    fail('slow common-envelope control did not retain broad shifted innovation association');
  }

  const shared = makeRng(0xa11e4);
  const noiseE = makeRng(0x111e4);
  const noiseP = makeRng(0x222cf32);
  const commonSteps = Array.from({ length: count - 1 }, () => (shared() - 0.5) * 0.08);
  const eSteps = commonSteps.map((value) => value + (noiseE() - 0.5) * 0.005);
  const pSteps = commonSteps.map((value) => value + (noiseP() - 0.5) * 0.005);
  const fastLogE = [8, ...cumulative(eSteps).map((value) => 8 + value)];
  const fastLogP = [8, ...cumulative(pSteps).map((value) => 8 + value)];
  const fast = analyzeInnovationLogs(fastLogE, fastLogP);
  if (!(fast.lag_correlations[0].pearson_r > 0.98
      && fast.specificity_score > 1.5)) {
    fail('exact-aligned fast-innovation control did not produce aligned specificity');
  }

  const delayedE = makeRng(0x4d1e4);
  const delayedP = makeRng(0x4d2cf32);
  const delayedNoise = makeRng(0x4d3e4);
  const deltaE = Array.from({ length: count - 1 }, () => (delayedE() - 0.5) * 0.08);
  const deltaP = Array.from({ length: count - 1 }, () => (delayedP() - 0.5) * 0.08);
  for (let index = 0; index < deltaP.length - 4; index += 1) {
    deltaP[index + 4] = deltaE[index] + (delayedNoise() - 0.5) * 0.005;
  }
  const delayedLogE = [8, ...cumulative(deltaE).map((value) => 8 + value)];
  const delayedLogP = [8, ...cumulative(deltaP).map((value) => 8 + value)];
  const knownDelay = analyzeInnovationLogs(delayedLogE, delayedLogP);
  const delayedZero = knownDelay.lag_correlations[0].pearson_r;
  const delayedFour = knownDelay.lag_correlations.find((row) => row.lag_e4_samples === 4).pearson_r;
  const otherDelayedLags = knownDelay.lag_correlations
    .filter((row) => row.lag_e4_samples !== 4).map((row) => row.pearson_r);
  if (!(Math.abs(delayedZero) < 0.15 && delayedFour > 0.98
      && delayedFour > Math.max(...otherDelayedLags) + 0.5)) {
    fail('known four-sample positive-delay control did not peak at its registered lag');
  }

  const independentE = makeRng(0x1e4a11ce);
  const independentP = makeRng(0xcf320abc);
  const independentLogE = [8, ...cumulative(Array.from(
    { length: count - 1 }, () => (independentE() - 0.5) * 0.08,
  )).map((value) => 8 + value)];
  const independentLogP = [8, ...cumulative(Array.from(
    { length: count - 1 }, () => (independentP() - 0.5) * 0.08,
  )).map((value) => 8 + value)];
  const independent = analyzeInnovationLogs(independentLogE, independentLogP);
  const maximumIndependentAbsR = Math.max(...independent.lag_correlations.map((row) =>
    Math.abs(row.pearson_r)));
  if (!(maximumIndependentAbsR < 0.15 && Math.abs(independent.specificity_score) < 0.15)) {
    fail('independent-stream control exceeded fixed correlation tolerance');
  }
  return {
    status: 'PASS',
    fixed_lags_e4_samples: [...LAGS],
    slow_shared_envelope_independent_innovations: {
      status: 'PASS',
      lag_correlations: slow.lag_correlations,
      specificity_score: slow.specificity_score,
    },
    exact_aligned_fast_innovations: {
      status: 'PASS',
      lag_correlations: fast.lag_correlations,
      specificity_score: fast.specificity_score,
    },
    known_four_sample_positive_delay: {
      status: 'PASS',
      lag_correlations: knownDelay.lag_correlations,
      specificity_score: knownDelay.specificity_score,
      zero_lag_near_zero: Math.abs(delayedZero) < 0.15,
      registered_lag_four_strongest: delayedFour > Math.max(...otherDelayedLags) + 0.5,
    },
    independent_streams: {
      status: 'PASS',
      lag_correlations: independent.lag_correlations,
      specificity_score: independent.specificity_score,
      maximum_absolute_correlation: maximumIndependentAbsR,
    },
  };
}

function parseArgs(argv) {
  const result = { selfTest: false, output: null };
  for (let index = 0; index < argv.length; index += 1) {
    if (argv[index] === '--self-test') result.selfTest = true;
    else if (argv[index] === '--output') {
      if (!argv[index + 1]) fail('--output requires a new repository-relative path');
      result.output = argv[++index];
    } else fail('unknown argument: ' + argv[index]);
  }
  return result;
}

function main() {
  const options = parseArgs(process.argv.slice(2));
  if (options.selfTest) {
    process.stdout.write(JSON.stringify(runSyntheticControls()) + '\n');
    return;
  }
  const report = runInnovationSpecificity();
  const text = JSON.stringify(report, null, 2) + '\n';
  if (options.output === null) {
    process.stdout.write(text);
    return;
  }
  const destination = path.resolve(ROOT, options.output);
  const rootReal = fs.realpathSync(ROOT);
  const relative = path.relative(rootReal, destination);
  if (!relative || relative.startsWith('..') || path.isAbsolute(relative)) {
    fail('output must stay inside the repository');
  }
  if (fs.existsSync(destination)) fail('output must be a new file: ' + options.output);
  fs.mkdirSync(path.dirname(destination), { recursive: true });
  fs.writeFileSync(destination, text, { flag: 'wx' });
  process.stdout.write(JSON.stringify({
    status: 'PASS',
    output: relative.split(path.sep).join('/'),
    sha256: sha256(Buffer.from(text, 'utf8')),
  }) + '\n');
}

if (process.argv[1] && path.resolve(process.argv[1]) === SCRIPT_PATH) main();
