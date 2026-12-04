#!/usr/bin/env node
/**
 * Apply the frozen E4 one-symbol-history model to the known 36-row holdout.
 * Offline file reads only; imports the unchanged model and existing replay.
 */
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { analyzeHoldout } from './e4_prospective_holdout.mjs';
import { apertureLevels, frameBits, modelOutput, selfTest as modelSelfTest } from './e4_symbol_history_model.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const METHOD_REL = 'research/receiver-inference-002/E4-HOLDOUT-SYMBOL-HISTORY-METHOD.md';
const SCRIPT_REL = 'research/receiver-inference-002/e4_holdout_symbol_history.mjs';
const ORACLE_REL = 'research/receiver-inference-002/e4_holdout_symbol_history_oracle.py';
const TEST_REL = 'tests/test_e4_holdout_symbol_history.py';
const FREEZE_REL = 'research/receiver-inference-002/e4-holdout-symbol-history-freeze.json';
const PREVIOUS_FREEZE_REL = 'research/receiver-inference-002/e4-holdout-symbol-history-freeze-prequalification.json';
const PREVIOUS_RESULT_REL = 'research/receiver-inference-002/e4-holdout-symbol-history-result-prequalification.json';
const BASE_FREEZE_REL = 'research/receiver-inference-002/e4-symbol-history-freeze.json';
const BASE_RESULT_REL = 'research/receiver-inference-002/e4-symbol-history-result.json';
const PLAN_REL = 'research/receiver-inference-002/e4-prospective-holdout-plan.json';
const MANIFEST_REL = 'evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.final.json';
const ADAPTED_MANIFEST_REL = 'evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.replay-adapter.json';
const ADAPTER_REL = 'tools/e4_holdout_replay_adapter.py';
const TEMPLATES_REL = 'research/receiver-inference-002/e4-prospective-templates.json';
const INVOCATION_REL = 'evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay-invocation.json';
const BASELINE_REL = 'evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay.json';
const PROSPECTIVE_REL = 'research/receiver-inference-002/e4_prospective_holdout.mjs';
const MODEL_REL = 'research/receiver-inference-002/e4_symbol_history_model.mjs';
const PY_MODEL_REL = 'tests/e4_symbol_history_oracle.py';
const CORE_REL = 'research/receiver-inference-002/core.mjs';
const REPEAT_REL = 'research/receiver-inference-002/repeat_shape.mjs';
const DSP_REL = 'tools/research_estimator_dsp.mjs';
const INPUT_REL = [PLAN_REL, MANIFEST_REL, ADAPTED_MANIFEST_REL, ADAPTER_REL, TEMPLATES_REL, INVOCATION_REL, BASELINE_REL,
  BASE_FREEZE_REL, BASE_RESULT_REL, PREVIOUS_FREEZE_REL, PREVIOUS_RESULT_REL,
  PROSPECTIVE_REL, CORE_REL, REPEAT_REL, DSP_REL, MODEL_REL, PY_MODEL_REL];
const ANALYSIS_REL = [METHOD_REL, SCRIPT_REL, ORACLE_REL, TEST_REL];

function fail(message) { throw new Error(message); }
function sha256(bytes) { return crypto.createHash('sha256').update(bytes).digest('hex'); }
function bytesAt(relative) { return fs.readFileSync(path.join(ROOT, relative)); }
function sourceIdentity(relative) { return { path: relative, sha256: sha256(bytesAt(relative)) }; }
function isObject(value) { return value !== null && typeof value === 'object' && !Array.isArray(value); }
function stableJson(value) {
  if (Array.isArray(value)) return `[${value.map(stableJson).join(',')}]`;
  if (isObject(value)) return `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${stableJson(value[key])}`).join(',')}}`;
  return JSON.stringify(value);
}
function readJson(relative) {
  const bytes = bytesAt(relative);
  let value;
  try { value = JSON.parse(bytes.toString('utf8')); } catch (error) { fail(`invalid JSON ${relative}: ${String(error)}`); }
  if (!isObject(value)) fail(`expected JSON object at ${relative}`);
  return { bytes, value };
}
function safeRead(root, relative, expectedHash, label) {
  if (typeof relative !== 'string' || !relative || relative.includes('\\') || path.isAbsolute(relative)
      || path.win32.isAbsolute(relative) || relative.split('/').some((part) => !part || part === '.' || part === '..')) {
    fail(`unsafe path for ${label}`);
  }
  const rootReal = fs.realpathSync(root);
  const candidate = fs.realpathSync(path.resolve(rootReal, ...relative.split('/')));
  if (!candidate.startsWith(rootReal + path.sep)) fail(`path escapes root for ${label}`);
  const bytes = fs.readFileSync(candidate);
  if (sha256(bytes).toLowerCase() !== String(expectedHash).toLowerCase()) fail(`SHA-256 mismatch for ${label}: ${relative}`);
  return bytes;
}
function close(left, right, tolerance = 1e-10) {
  return Number.isFinite(left) && Number.isFinite(right)
    && Math.abs(left - right) <= tolerance * Math.max(1, Math.abs(left), Math.abs(right));
}
function mean(values) { return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null; }
function median(values) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function profileFramesFromSchedule(schedule) {
  if (!Array.isArray(schedule)) fail('prospective plan has no schedule');
  const frames = new Map();
  for (const row of schedule) {
    if (!Number.isInteger(row.profile) || !['active', 'off'].includes(row.role)) fail('invalid role/profile in prospective schedule');
    if (row.role === 'active') {
      if (typeof row.expected_frame_hex !== 'string' || !/^[0-9a-f]{10}$/i.test(row.expected_frame_hex)) {
        fail(`active schedule row lacks a 5-byte profile frame: ${row.capture_id}`);
      }
      const frame = row.expected_frame_hex.toLowerCase();
      const previous = frames.get(row.profile);
      if (previous && previous !== frame) fail(`profile ${row.profile} maps to multiple active frames`);
      frames.set(row.profile, frame);
    } else if (row.expected_frame_hex !== null) {
      fail(`source-off schedule row unexpectedly has an expected frame: ${row.capture_id}`);
    }
  }
  if (stableJson(Object.fromEntries([...frames.entries()].sort(([a], [b]) => a - b)))
      !== stableJson({ 0: frames.get(0), 1: frames.get(1), 2: frames.get(2) })
      || frames.size !== 3) fail('expected exactly profiles 0, 1 and 2 in the active schedule');
  return Object.fromEntries([...frames.entries()].sort(([a], [b]) => a - b));
}

function validateFreeze() {
  const freeze = readJson(FREEZE_REL).value;
  if (freeze.schema !== 'sdr8266-e4-holdout-symbol-history-freeze-v1'
      || freeze.status !== 'FROZEN_BEFORE_FINAL_REPLAY_AFTER_CROSS_PLATFORM_IDENTITY_FIX'
      || freeze.claim_class !== 'RETROSPECTIVE_OUT_OF_COHORT_DESCRIPTIVE_ONLY') {
    fail('holdout model freeze has an unexpected schema or status');
  }
  const currentAnalysis = ANALYSIS_REL.map(sourceIdentity);
  if (stableJson(currentAnalysis) !== stableJson(freeze.analysis_sources)) fail('frozen analysis source identities changed');
  const currentInputs = INPUT_REL.map(sourceIdentity);
  if (stableJson(currentInputs) !== stableJson(freeze.input_artifacts)) fail('frozen input identities changed');
  const baseFreeze = readJson(BASE_FREEZE_REL).value;
  if (baseFreeze.schema !== 'sdr8266-e4-symbol-history-freeze-v1'
      || baseFreeze.status !== 'FROZEN_BEFORE_REPLAY'
      || !Array.isArray(baseFreeze.analysis_sources)) fail('base model freeze is invalid');
  const baseModel = baseFreeze.analysis_sources.find((item) => item.path === MODEL_REL);
  const baseOracle = baseFreeze.analysis_sources.find((item) => item.path === PY_MODEL_REL);
  if (!baseModel || !baseOracle || baseModel.sha256 !== sourceIdentity(MODEL_REL).sha256
      || baseOracle.sha256 !== sourceIdentity(PY_MODEL_REL).sha256
      || stableJson(baseFreeze.model_specification) !== stableJson(freeze.model_specification)) {
    fail('reused one-symbol model differs from its original frozen specification');
  }
  const invocation = readJson(INVOCATION_REL).value;
  const plan = readJson(PLAN_REL).value;
  const adaptedManifest = readJson(ADAPTED_MANIFEST_REL).value;
  const profileFrames = profileFramesFromSchedule(plan.schedule);
  if (stableJson(profileFrames) !== stableJson(freeze.profile_frames)) fail('frozen placebo profile-frame mapping changed');
  const adapter = adaptedManifest.replay_adapter;
  if (adapter?.schema !== 'sdr8266-e4-source-state-reference-adapter-v1'
      || adapter.source_capture_manifest?.path !== MANIFEST_REL
      || adapter.source_capture_manifest?.sha256 !== sourceIdentity(MANIFEST_REL).sha256
      || adapter.plan?.path !== PLAN_REL || adapter.plan?.sha256 !== sourceIdentity(PLAN_REL).sha256
      || adapter.adapter_source_sha256 !== sourceIdentity(ADAPTER_REL).sha256
      || adapter.source_state_bindings?.length !== 36) fail('adapted replay manifest does not bind the original rows and adapter source');
  if (invocation.physical_operations !== 'NONE' || invocation.serial_accessed !== false
      || invocation.artifacts?.original_capture_manifest?.sha256 !== sourceIdentity(MANIFEST_REL).sha256
      || invocation.artifacts?.plan?.sha256 !== sourceIdentity(PLAN_REL).sha256
      || invocation.artifacts?.templates?.sha256 !== sourceIdentity(TEMPLATES_REL).sha256
      || invocation.artifacts?.adapted_replay_manifest?.path !== ADAPTED_MANIFEST_REL
      || invocation.artifacts?.adapted_replay_manifest?.sha256 !== sourceIdentity(ADAPTED_MANIFEST_REL).sha256
      || invocation.artifacts?.adapter_source?.path !== ADAPTER_REL
      || invocation.artifacts?.adapter_source?.sha256 !== sourceIdentity(ADAPTER_REL).sha256
      || invocation.artifacts?.node_analyzer?.sha256 !== sourceIdentity(PROSPECTIVE_REL).sha256
      || invocation.artifacts?.node_replay_report?.path !== BASELINE_REL
      || invocation.artifacts?.node_replay_report?.sha256 !== sourceIdentity(BASELINE_REL).sha256) {
    fail('baseline replay invocation does not bind the frozen holdout inputs');
  }
  const oldResult = readJson(BASE_RESULT_REL).value;
  if (typeof oldResult.physical_operations !== 'string' || !oldResult.physical_operations.startsWith('NONE') || oldResult.hardware_accessed !== false
      || oldResult.radio_emission !== false || oldResult.records?.length !== 18
      || stableJson(oldResult.summary?.predecessor) !== stableJson(freeze.historical_reference?.predecessor)
      || stableJson(oldResult.summary?.successor) !== stableJson(freeze.historical_reference?.successor)) {
    fail('historical randomized-matrix reference differs from the frozen values');
  }
  const previousFreeze = readJson(PREVIOUS_FREEZE_REL).value;
  const previousResult = readJson(PREVIOUS_RESULT_REL).value;
  if (previousFreeze.schema !== 'sdr8266-e4-holdout-symbol-history-freeze-v1'
      || previousFreeze.status !== 'FROZEN_BEFORE_HOLDOUT_MODEL_REPLAY'
      || previousResult.schema !== 'sdr8266-e4-holdout-symbol-history-v1'
      || previousResult.inputs?.freeze?.sha256 !== sourceIdentity(PREVIOUS_FREEZE_REL).sha256
      || freeze.replay_revision?.previous_freeze?.sha256 !== sourceIdentity(PREVIOUS_FREEZE_REL).sha256
      || freeze.replay_revision?.previous_result?.sha256 !== sourceIdentity(PREVIOUS_RESULT_REL).sha256) {
    fail('qualification-fix replay does not bind its preserved first-run freeze/result');
  }
  return { freeze, baseFreeze, currentAnalysis, currentInputs, invocation, oldResult, profileFrames, previousFreeze, previousResult };
}

function decodeE4(bytes, label) {
  if (bytes.length !== 1024 * 4) fail(`E4 length mismatch: ${label}`);
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  return Array.from({ length: 1024 }, (_, index) => view.getUint32(index * 4, true));
}

function summarizeGainRows(rows, model) {
  const activeKey = `${model}_active`;
  const offKey = `${model}_off`;
  const deltaKey = `${model}_active_minus_off`;
  const active = rows.map((row) => row[activeKey]).filter(Number.isFinite);
  const off = rows.map((row) => row[offKey]).filter(Number.isFinite);
  const delta = rows.map((row) => row[deltaKey]).filter(Number.isFinite);
  return {
    pair_count: rows.length,
    active_pair_count: active.length,
    off_pair_count: off.length,
    paired_gain_count: delta.length,
    active_mean_gain: mean(active),
    active_median_gain: median(active),
    active_positive_count: active.filter((value) => value > 0).length,
    off_mean_gain: mean(off),
    off_median_gain: median(off),
    off_positive_count: off.filter((value) => value > 0).length,
    mean_active_minus_off_gain: mean(delta),
    median_active_minus_off_gain: median(delta),
    pairs_active_gain_gt_off_gain: delta.filter((value) => value > 0).length,
    undefined_gain_pairs: rows.length - delta.length,
  };
}

function makePairs(records, expectedPairCount = 18) {
  const grouped = new Map();
  for (const record of records) {
    if (!grouped.has(record.pair_id)) grouped.set(record.pair_id, []);
    grouped.get(record.pair_id).push(record);
  }
  if (grouped.size !== expectedPairCount) fail(`expected ${expectedPairCount} matched pairs, found ${grouped.size}`);
  const pairs = [];
  for (const [pairId, members] of grouped) {
    const active = members.filter((row) => row.role === 'active');
    const off = members.filter((row) => row.role === 'off');
    if (members.length !== 2 || active.length !== 1 || off.length !== 1
        || active[0].block !== off[0].block || active[0].profile !== off[0].profile
        || active[0].active_first !== off[0].active_first) {
      fail(`invalid active/off pair ${pairId}`);
    }
    const row = { pair_id: pairId, block: active[0].block, profile: active[0].profile, active_first: active[0].active_first };
    for (const model of ['predecessor', 'successor']) {
      const a = active[0].models[model].relative_sse_reduction;
      const o = off[0].models[model].relative_sse_reduction;
      row[`${model}_active`] = a;
      row[`${model}_off`] = o;
      row[`${model}_active_minus_off`] = Number.isFinite(a) && Number.isFinite(o) ? a - o : null;
    }
    pairs.push(row);
  }
  return pairs.sort((a, b) => a.block - b.block || a.profile - b.profile);
}

function groupSummaries(pairs) {
  const summaryFor = (rows) => ({
    pair_count: rows.length,
    predecessor: summarizeGainRows(rows, 'predecessor'),
    successor: summarizeGainRows(rows, 'successor'),
  });
  return {
    by_profile: [0, 1, 2].map((profile) => ({ profile, ...summaryFor(pairs.filter((row) => row.profile === profile)) })),
    by_block: [1, 2, 3, 4, 5, 6].map((block) => ({ block, ...summaryFor(pairs.filter((row) => row.block === block)) })),
    by_profile_block: [1, 2, 3, 4, 5, 6].flatMap((block) => [0, 1, 2].map((profile) => {
      const rows = pairs.filter((row) => row.block === block && row.profile === profile);
      if (rows.length !== 1) fail(`expected one pair in profile/block cell ${profile}/${block}`);
      return { profile, block, ...summaryFor(rows) };
    })),
  };
}

function analyze() {
  const provenance = validateFreeze();
  const baseline = readJson(BASELINE_REL).value;
  const recomputed = analyzeHoldout(
    path.join(ROOT, PLAN_REL), path.join(ROOT, ADAPTED_MANIFEST_REL), path.join(ROOT, TEMPLATES_REL), ROOT,
  );
  if (stableJson(recomputed) !== stableJson(baseline)) fail('recomputed uniform-index holdout replay differs from the pinned baseline');
  if (baseline.integrity_gate !== 'PASS' || baseline.source_state_gate !== 'PASS'
      || baseline.input_counts?.records !== 36 || baseline.exact_frame_recovery?.active_records !== 18
      || baseline.exact_frame_recovery?.off_records !== 18) fail('baseline holdout replay gates/counts are not complete');
  const sourceByPath = new Map(provenance.currentInputs.map((item) => [item.path, item.sha256]));
  const records = [];
  for (const row of baseline.records) {
    if (!row.fit_complete || !row.header_fit || row.sample_count !== 1024) fail(`incomplete baseline header fit: ${row.capture_id}`);
    const bytes = safeRead(ROOT, row.raw_path, row.raw_sha256, `E4 samples ${row.capture_id}`);
    const samples = decodeE4(bytes, row.capture_id);
    const levels = apertureLevels(samples, row.header_fit);
    const modelFrameHex = provenance.profileFrames[String(row.profile)];
    if (row.role === 'active' && row.expected_frame_hex?.toLowerCase() !== modelFrameHex) {
      fail(`active row frame differs from frozen profile assignment: ${row.capture_id}`);
    }
    const outputs = modelOutput(levels, frameBits(modelFrameHex));
    records.push({
      capture_id: row.capture_id,
      pair_id: row.pair_id,
      block: row.block,
      profile: row.profile,
      role: row.role,
      active_first: row.active_first,
      expected_frame_hex: row.expected_frame_hex,
      analysis_frame_hex: modelFrameHex,
      raw_path: row.raw_path,
      raw_sha256: row.raw_sha256,
      sample_count: row.sample_count,
      header_fit: row.header_fit,
      baseline_exact_frame_and_crc: row.exact_expected_frame_and_crc,
      baseline_header_score: row.header_fit.score,
      baseline_header_errors: row.header_fit.header_errors,
      models: {
        predecessor: {
          relative_sse_reduction: outputs.predecessor_relative_sse_reduction,
          m0_tail_sse: outputs.m0_predecessor_eval_sse,
          m1_tail_sse: outputs.m1_predecessor_eval_sse,
          coefficients: outputs.predecessor_coefficients,
          evaluation_symbols: outputs.predecessor_eval_symbols,
        },
        successor: {
          relative_sse_reduction: outputs.successor_relative_sse_reduction,
          m0_tail_sse: outputs.m0_successor_eval_sse,
          m1_tail_sse: outputs.m1_successor_eval_sse,
          coefficients: outputs.successor_coefficients,
          evaluation_symbols: outputs.successor_eval_symbols,
        },
      },
    });
  }
  if (records.length !== 36 || records.filter((row) => row.role === 'active').length !== 18
      || records.filter((row) => row.role === 'off').length !== 18) fail('expected 18 active and 18 source-off model rows');
  const pairs = makePairs(records);
  const allSummary = {
    record_count: records.length,
    pair_count: pairs.length,
    active_records: records.filter((row) => row.role === 'active').length,
    matched_off_records: records.filter((row) => row.role === 'off').length,
    predecessor: summarizeGainRows(pairs, 'predecessor'),
    successor: summarizeGainRows(pairs, 'successor'),
  };
  return {
    schema: 'sdr8266-e4-holdout-symbol-history-v1',
    claim_class: 'RETROSPECTIVE_OUT_OF_COHORT_DESCRIPTIVE_ONLY',
    physical_operations: 'NONE',
    hardware_accessed: false,
    serial_accessed: false,
    radio_emission: false,
    source_state_gate: 'PASS',
    acquisition_integrity_gate: 'PASS',
    baseline_frame_recovery: baseline.exact_frame_recovery,
    inputs: {
      freeze: sourceIdentity(FREEZE_REL),
      analysis_sources: provenance.currentAnalysis,
      input_artifacts: provenance.currentInputs,
      capture_manifest_bridge: {
        original: { path: MANIFEST_REL, sha256: sourceByPath.get(MANIFEST_REL) },
        adapted: { path: ADAPTED_MANIFEST_REL, sha256: sourceByPath.get(ADAPTED_MANIFEST_REL) },
        adapter_source: { path: ADAPTER_REL, sha256: sourceByPath.get(ADAPTER_REL) },
      },
      previous_run: {
        freeze: { path: PREVIOUS_FREEZE_REL, sha256: sourceByPath.get(PREVIOUS_FREEZE_REL) },
        result: { path: PREVIOUS_RESULT_REL, sha256: sourceByPath.get(PREVIOUS_RESULT_REL) },
      },
      source_model_specification: provenance.baseFreeze.model_specification,
      historical_reference: {
        path: BASE_RESULT_REL,
        sha256: sourceByPath.get(BASE_RESULT_REL),
        cohort: 'randomized_matrix, 3 blocks x 3 profiles, 9 active/off pairs',
        summary: provenance.oldResult.summary,
      },
      prospective_baseline_replay: {
        path: BASELINE_REL,
        sha256: sourceByPath.get(BASELINE_REL),
        uniform_index_recomputed_byte_inputs: 'PASS',
      },
    },
    method: {
      model: 'unchanged static/predecessor/successor one-symbol model from e4_symbol_history_model.mjs',
      fit: 'reuse existing 61-period +/-3% uniform-index known-header-only receiver fit for each row; no fit changes',
      training_indices: 'k=1..14 for every model',
      predecessor_evaluation_indices: 'k=16..39',
      successor_evaluation_indices: 'k=16..38',
      metric: 'G = 1 - SSE(M1)/SSE(M0); undefined when M0 SSE <= 1e-18 raw-units-squared',
      summaries: 'all rows and matched pairs; descriptive means/medians/counts overall, by profile, block, and profile-by-block',
      inference: 'no pooling across cohorts, p-values, confidence intervals, or new scientific gate',
      source_off_assignment: 'each source-off row is scored against its paired active row profile frame as a placebo label; it has no expected transmitted frame',
    },
    interpretation_limits: [
      'this is retrospective because the holdout recovery and shape results are already known',
      'an active-minus-off prediction difference is a sample-index-domain association and does not identify RF or estimator memory',
      'receiver state, residual timing and aperture phase remain competing explanations',
      'best-header fitting on source-off rows may select structured noise and is not an unbiased null',
      'E4 cadence remains derived; no RF sample-rate, register-scale, or coherent-I/Q interpretation follows',
      'the established fixture geometry is 31 cm antenna-centre spacing and 29 cm PCB-edge gap; this analysis makes no geometry or cable claim',
    ],
    summary: allSummary,
    ...groupSummaries(pairs),
    pairs,
    records: records.sort((a, b) => a.block - b.block || a.profile - b.profile || (a.role === 'active' ? -1 : 1)),
  };
}

function selfTest() {
  const model = modelSelfTest();
  const pairFixture = [
    { pair_id: 'b1p0', block: 1, profile: 0, role: 'active', active_first: true, models: { predecessor: { relative_sse_reduction: 0.2 }, successor: { relative_sse_reduction: 0.1 } } },
    { pair_id: 'b1p0', block: 1, profile: 0, role: 'off', active_first: true, models: { predecessor: { relative_sse_reduction: 0.1 }, successor: { relative_sse_reduction: -0.1 } } },
  ];
  const pairs = makePairs(pairFixture, 1);
  if (pairs.length !== 1 || !close(pairs[0].predecessor_active_minus_off, 0.1)
      || !close(pairs[0].successor_active_minus_off, 0.2)) fail('pairing synthetic control failed');
  const summary = summarizeGainRows(pairs, 'predecessor');
  if (summary.pairs_active_gain_gt_off_gain !== 1 || summary.active_positive_count !== 1
      || summary.off_positive_count !== 1) fail('summary synthetic control failed');
  let rejected = false;
  try { makePairs([pairFixture[0]], 1); } catch { rejected = true; }
  if (!rejected) fail('incomplete pair was accepted');
  const profileFrames = profileFramesFromSchedule([
    { capture_id: 'a0', profile: 0, role: 'active', expected_frame_hex: '55d301a5f5' },
    { capture_id: 'o0', profile: 0, role: 'off', expected_frame_hex: null },
    { capture_id: 'a1', profile: 1, role: 'active', expected_frame_hex: '55d3023c0c' },
    { capture_id: 'o1', profile: 1, role: 'off', expected_frame_hex: null },
    { capture_id: 'a2', profile: 2, role: 'active', expected_frame_hex: '55d3039646' },
    { capture_id: 'o2', profile: 2, role: 'off', expected_frame_hex: null },
  ]);
  if (profileFrames['0'] !== '55d301a5f5' || profileFrames['2'] !== '55d3039646') fail('placebo profile-frame assignment synthetic control failed');
  let rejectedFrame = false;
  try { profileFramesFromSchedule([{ capture_id: 'bad', profile: 0, role: 'off', expected_frame_hex: '55d301a5f5' }]); } catch { rejectedFrame = true; }
  if (!rejectedFrame) fail('source-off expected frame was accepted');
  return { status: 'PASS', checks: 7, unchanged_model_self_test: model };
}

function writeNewJson(output, value) {
  const absolute = path.resolve(ROOT, output);
  fs.mkdirSync(path.dirname(absolute), { recursive: true });
  const bytes = Buffer.from(`${JSON.stringify(value, null, 2)}\n`, 'utf8');
  const fd = fs.openSync(absolute, 'wx');
  try { fs.writeFileSync(fd, bytes); } finally { fs.closeSync(fd); }
  return { path: path.relative(ROOT, absolute).replaceAll(path.sep, '/'), sha256: sha256(bytes) };
}

function main(args) {
  if (args.length === 1 && args[0] === 'self-test') {
    console.log(JSON.stringify(selfTest(), null, 2));
    return;
  }
  if ((args.length !== 2 && args.length !== 4) || args[0] !== 'run' || (args.length === 4 && args[2] !== '--verify')) {
    fail('usage: node e4_holdout_symbol_history.mjs self-test | run <new-output.json> [--verify <expected.json>]');
  }
  const report = analyze();
  if (args[3]) {
    const expected = JSON.parse(fs.readFileSync(path.resolve(ROOT, args[3]), 'utf8'));
    if (stableJson(report) !== stableJson(expected)) fail('independent expected report differs');
  }
  const written = writeNewJson(args[1], report);
  console.log(JSON.stringify({ status: 'PASS', ...written, summary: report.summary }, null, 2));
}

if (path.resolve(process.argv[1] || '') === path.resolve(fileURLToPath(import.meta.url))) {
  try { main(process.argv.slice(2)); } catch (error) { console.error(String(error?.stack || error)); process.exitCode = 1; }
}

export { analyze, makePairs, profileFramesFromSchedule, selfTest, summarizeGainRows };
