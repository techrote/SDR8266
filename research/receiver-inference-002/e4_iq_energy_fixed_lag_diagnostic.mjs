#!/usr/bin/env node
/**
 * Fixed-offset descriptive controls for the post-hoc E4/CF32 association.
 *
 * This is a separate diagnostic from e4_iq_energy_coupling_replay.mjs. It
 * imports that hash-verifying replay, then rechecks the referenced raw streams
 * before computing the frozen offsets. It performs no lag maximization and no
 * inferential assignment test.
 */
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { replayE4IqEnergyCoupling } from './e4_iq_energy_coupling_replay.mjs';

const SCRIPT_PATH = fileURLToPath(import.meta.url);
const ROOT = path.resolve(path.dirname(SCRIPT_PATH), '../..');
const SCRIPT_REL = 'research/receiver-inference-002/e4_iq_energy_fixed_lag_diagnostic.mjs';
const METHOD_REL = 'research/receiver-inference-002/E4-IQ-FIXED-LAG-DIAGNOSTIC-METHOD.md';
const SCHEMA = 'sdr8266-e4-iq-energy-fixed-lag-diagnostic-v1';
const BASE_SCHEMA = 'sdr8266-e4-iq-aligned-energy-coupling-exploratory-v1';
const OFFSETS = Object.freeze([0, 1, 2, 3, 4, 16, 64, 256]);
const EXPECTED = Object.freeze({
  captures: 36,
  pairs: 18,
  active: 18,
  off: 18,
  e4Samples: 1024,
  iqSamples: 4096,
  stride: 4,
});

function fail(message) {
  throw new Error(message);
}

function sha256(bytes) {
  return crypto.createHash('sha256').update(bytes).digest('hex');
}

function safeRepositoryPath(root, relative) {
  if (typeof relative !== 'string' || relative.length === 0
      || path.posix.isAbsolute(relative) || path.win32.isAbsolute(relative)
      || relative.split(/[\\/]/u).includes('..')) {
    fail('unsafe repository-relative input path');
  }
  const rootReal = fs.realpathSync(root);
  const candidate = path.resolve(rootReal, relative);
  let resolved;
  try {
    resolved = fs.realpathSync(candidate);
  } catch {
    fail('missing input file: ' + relative);
  }
  if (!resolved.startsWith(rootReal + path.sep)) {
    fail('input resolves outside repository: ' + relative);
  }
  return resolved;
}

function readPinnedRaw(root, reference, expectedBytes, label) {
  if (!reference || typeof reference.path !== 'string'
      || typeof reference.sha256 !== 'string'
      || !/^[0-9a-f]{64}$/iu.test(reference.sha256)) {
    fail('invalid pinned reference for ' + label);
  }
  const absolute = safeRepositoryPath(root, reference.path);
  const bytes = fs.readFileSync(absolute);
  const digest = sha256(bytes);
  if (digest.toLowerCase() !== reference.sha256.toLowerCase()) {
    fail('SHA-256 mismatch for ' + label + ': ' + reference.path);
  }
  if (bytes.length !== expectedBytes || reference.byte_count !== expectedBytes) {
    fail('byte/sample count mismatch for ' + label + ': ' + reference.path);
  }
  return { bytes, digest, path: reference.path, byte_count: bytes.length };
}

function validateBaseReplay(base) {
  if (!base || base.schema !== BASE_SCHEMA
      || base.claim_class !== 'EXPLORATORY_POSTHOC'
      || base.physical_operations !== 'NOT_RUN_IN_THIS_ANALYSIS'
      || base.hardware_accessed !== false || base.radio_emission !== false
      || base.inputs?.capture_count !== EXPECTED.captures
      || base.inputs?.matched_pair_count !== EXPECTED.pairs
      || base.inputs?.geometry?.antenna_center_spacing_cm !== 31
      || base.inputs?.geometry?.pcb_edge_gap_cm !== 29
      || !Array.isArray(base.records) || base.records.length !== EXPECTED.captures
      || !Array.isArray(base.source_hashes)) {
    fail('base E4/CF32 replay identity or scope mismatch');
  }
  const counts = { active: 0, off: 0 };
  const ids = new Set();
  for (const record of base.records) {
    if (!record || typeof record.capture_id !== 'string' || ids.has(record.capture_id)
        || (record.role !== 'active' && record.role !== 'off')
        || record.mapping !== 'E4[n] ↔ CF32[4n]'
        || record.e4_sample_count !== EXPECTED.e4Samples
        || record.cf32_sample_count !== EXPECTED.iqSamples
        || record.paired_sample_count !== EXPECTED.e4Samples
        || !record.inputs?.e4_raw || !record.inputs?.cf32_raw) {
      fail('base replay contains an invalid or duplicate capture: ' + record?.capture_id);
    }
    ids.add(record.capture_id);
    counts[record.role] += 1;
  }
  if (counts.active !== EXPECTED.active || counts.off !== EXPECTED.off) {
    fail('base replay role counts mismatch');
  }
  return base;
}

function pearson(left, right) {
  if (!Array.isArray(left) || !Array.isArray(right)
      || left.length !== right.length || left.length < 2) {
    fail('Pearson input size mismatch');
  }
  let sumLeft = 0;
  let sumRight = 0;
  for (let i = 0; i < left.length; i += 1) {
    if (!Number.isFinite(left[i]) || !Number.isFinite(right[i])) {
      fail('non-finite Pearson input');
    }
    sumLeft += left[i];
    sumRight += right[i];
  }
  const meanLeft = sumLeft / left.length;
  const meanRight = sumRight / right.length;
  let sumSqLeft = 0;
  let sumSqRight = 0;
  let cross = 0;
  for (let i = 0; i < left.length; i += 1) {
    const dx = left[i] - meanLeft;
    const dy = right[i] - meanRight;
    sumSqLeft += dx * dx;
    sumSqRight += dy * dy;
    cross += dx * dy;
  }
  if (!(sumSqLeft > 0) || !(sumSqRight > 0)) {
    fail('undefined Pearson correlation from constant series');
  }
  const r = cross / Math.sqrt(sumSqLeft * sumSqRight);
  if (!Number.isFinite(r) || Math.abs(r) >= 1) {
    fail('Pearson correlation is not finite/invertible');
  }
  return r;
}

function pairedSampleCount(delta) {
  if (!Number.isInteger(delta) || delta < 0) fail('invalid fixed CF32 offset');
  return Math.floor((EXPECTED.iqSamples - 1 - delta) / EXPECTED.stride) + 1;
}

function analyzeRawRecord(root, record) {
  const e4Raw = readPinnedRaw(
    root, record.inputs.e4_raw, EXPECTED.e4Samples * 4, 'E4 raw stream');
  const cf32Raw = readPinnedRaw(
    root, record.inputs.cf32_raw, EXPECTED.iqSamples * 8, 'CF32 raw stream');
  const logE4 = new Array(EXPECTED.e4Samples);
  for (let n = 0; n < EXPECTED.e4Samples; n += 1) {
    logE4[n] = Math.log1p(e4Raw.bytes.readUInt32LE(n * 4));
  }
  const logIqPower = new Array(EXPECTED.iqSamples);
  for (let i = 0; i < EXPECTED.iqSamples; i += 1) {
    const byteOffset = i * 8;
    const real = cf32Raw.bytes.readFloatLE(byteOffset);
    const imag = cf32Raw.bytes.readFloatLE(byteOffset + 4);
    if (!Number.isFinite(real) || !Number.isFinite(imag)) {
      fail('non-finite CF32 sample: ' + record.capture_id);
    }
    const power = real * real + imag * imag;
    if (!Number.isFinite(power) || power < 0) {
      fail('invalid CF32 power: ' + record.capture_id);
    }
    logIqPower[i] = Math.log1p(power);
  }

  const offsets = OFFSETS.map((delta) => {
    const count = pairedSampleCount(delta);
    const pairedIq = new Array(count);
    for (let n = 0; n < count; n += 1) {
      const iqIndex = EXPECTED.stride * n + delta;
      if (iqIndex >= EXPECTED.iqSamples) fail('fixed offset exceeded CF32 bounds');
      pairedIq[n] = logIqPower[iqIndex];
    }
    const r = pearson(logE4.slice(0, count), pairedIq);
    const fisherZ = Math.atanh(r);
    if (!Number.isFinite(fisherZ)) fail('undefined Fisher z: ' + record.capture_id);
    return { cf32_index_offset: delta, paired_sample_count: count, pearson_r: r, fisher_z: fisherZ };
  });

  return {
    capture_id: record.capture_id,
    pair_id: record.pair_id,
    pair_index_in_block: record.pair_index_in_block,
    profile: record.profile,
    block: record.block,
    sequence: record.sequence,
    role: record.role,
    active_first: record.active_first,
    mapping: 'E4[n] ↔ |CF32[4n+δ]|²',
    offsets,
    inputs: {
      e4_raw: { path: e4Raw.path, sha256: e4Raw.digest, byte_count: e4Raw.byte_count },
      cf32_raw: { path: cf32Raw.path, sha256: cf32Raw.digest, byte_count: cf32Raw.byte_count },
      validated_manifest: record.inputs.binding,
      capture_sidecar: record.inputs.capture_sidecar,
      e4_metadata: record.inputs.e4_metadata,
      cf32_metadata: record.inputs.cf32_metadata,
    },
  };
}

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function groupMatchedPairs(records) {
  const grouped = new Map();
  for (const record of records) {
    if (!grouped.has(record.pair_id)) grouped.set(record.pair_id, []);
    grouped.get(record.pair_id).push(record);
  }
  if (grouped.size !== EXPECTED.pairs) fail('expected 18 matched pairs');
  const pairs = [];
  for (const [pairId, members] of grouped) {
    if (members.length !== 2) fail('pair must contain exactly two records: ' + pairId);
    const active = members.find((row) => row.role === 'active');
    const off = members.find((row) => row.role === 'off');
    if (!active || !off || active.profile !== off.profile || active.block !== off.block
        || active.active_first !== off.active_first) {
      fail('invalid active/off pair: ' + pairId);
    }
    const offsets = OFFSETS.map((delta, index) => {
      const a = active.offsets[index];
      const o = off.offsets[index];
      if (a.cf32_index_offset !== delta || o.cf32_index_offset !== delta
          || a.paired_sample_count !== o.paired_sample_count) {
        fail('pair offset/count mismatch: ' + pairId);
      }
      return {
        cf32_index_offset: delta,
        paired_sample_count_per_capture: a.paired_sample_count,
        active_pearson_r: a.pearson_r,
        off_pearson_r: o.pearson_r,
        active_minus_off_fisher_z: a.fisher_z - o.fisher_z,
      };
    });
    pairs.push({
      pair_id: pairId,
      profile: active.profile,
      block: active.block,
      pair_index_in_block: active.pair_index_in_block,
      active_first: active.active_first,
      active_capture_id: active.capture_id,
      off_capture_id: off.capture_id,
      offsets,
    });
  }
  return pairs.sort((a, b) => a.profile - b.profile || a.block - b.block
    || a.pair_index_in_block - b.pair_index_in_block);
}

function buildSummary(records, pairs) {
  return OFFSETS.map((delta, offsetIndex) => {
    const active = records.filter((record) => record.role === 'active')
      .map((record) => record.offsets[offsetIndex].pearson_r);
    const off = records.filter((record) => record.role === 'off')
      .map((record) => record.offsets[offsetIndex].pearson_r);
    const differences = pairs.map((pair) => pair.offsets[offsetIndex].active_minus_off_fisher_z);
    return {
      cf32_index_offset: delta,
      paired_sample_count_per_capture: pairedSampleCount(delta),
      capture_count: records.length,
      active_capture_count: active.length,
      off_capture_count: off.length,
      matched_pair_count: pairs.length,
      active_median_r: median(active),
      active_minimum_r: Math.min(...active),
      active_maximum_r: Math.max(...active),
      off_median_r: median(off),
      off_minimum_r: Math.min(...off),
      off_maximum_r: Math.max(...off),
      mean_matched_pair_active_minus_off_fisher_z:
        differences.reduce((sum, value) => sum + value, 0) / differences.length,
      median_matched_pair_active_minus_off_fisher_z: median(differences),
    };
  });
}

function summarizeGroup(offsetIndex, groupRecords, groupPairs, grouping) {
  const active = groupRecords.filter((record) => record.role === 'active')
    .map((record) => record.offsets[offsetIndex].pearson_r);
  const off = groupRecords.filter((record) => record.role === 'off')
    .map((record) => record.offsets[offsetIndex].pearson_r);
  const differences = groupPairs.map((pair) => pair.offsets[offsetIndex].active_minus_off_fisher_z);
  return {
    ...grouping,
    capture_count: groupRecords.length,
    active_capture_count: active.length,
    off_capture_count: off.length,
    matched_pair_count: groupPairs.length,
    active_median_r: active.length ? median(active) : null,
    active_minimum_r: active.length ? Math.min(...active) : null,
    active_maximum_r: active.length ? Math.max(...active) : null,
    off_median_r: off.length ? median(off) : null,
    off_minimum_r: off.length ? Math.min(...off) : null,
    off_maximum_r: off.length ? Math.max(...off) : null,
    mean_matched_pair_active_minus_off_fisher_z: differences.length
      ? differences.reduce((sum, value) => sum + value, 0) / differences.length : null,
    median_matched_pair_active_minus_off_fisher_z: differences.length ? median(differences) : null,
    summary_scope: 'Descriptive only; no inferential test.',
  };
}

function buildProfileBlockSummaries(records, pairs) {
  const profiles = [...new Set(records.map((record) => record.profile))].sort((a, b) => a - b);
  const blocks = [...new Set(records.map((record) => record.block))].sort((a, b) => a - b);
  if (profiles.length !== 3 || blocks.length !== 6) {
    fail('expected three profiles and six blocks for descriptive grouping');
  }
  return OFFSETS.map((delta, offsetIndex) => ({
    cf32_index_offset: delta,
    by_profile: profiles.map((profile) => summarizeGroup(
      offsetIndex,
      records.filter((record) => record.profile === profile),
      pairs.filter((pair) => pair.profile === profile),
      { profile },
    )),
    by_block: blocks.map((block) => summarizeGroup(
      offsetIndex,
      records.filter((record) => record.block === block),
      pairs.filter((pair) => pair.block === block),
      { block },
    )),
    by_profile_and_block: profiles.flatMap((profile) => blocks.map((block) => summarizeGroup(
      offsetIndex,
      records.filter((record) => record.profile === profile && record.block === block),
      pairs.filter((pair) => pair.profile === profile && pair.block === block),
      { profile, block },
    ))),
  }));
}

function sourceFileHash(root, relative, label) {
  const absolute = safeRepositoryPath(root, relative);
  return { path: relative, sha256: sha256(fs.readFileSync(absolute)), label };
}

export function runFixedLagDiagnostic(root = ROOT) {
  const resolvedRoot = fs.realpathSync(root);
  const base = validateBaseReplay(replayE4IqEnergyCoupling(resolvedRoot));
  const records = base.records.map((record) => analyzeRawRecord(resolvedRoot, record));
  const pairs = groupMatchedPairs(records);
  const summaries = buildSummary(records, pairs);
  const profileBlockSummaries = buildProfileBlockSummaries(records, pairs);
  const baseSources = base.source_hashes.map((item) => ({ ...item, used_by: 'hash-verified base replay' }));
  return {
    schema: SCHEMA,
    status: 'PASS',
    claim_class: 'RETROSPECTIVE_DESCRIPTIVE_ONLY',
    physical_operations: 'NOT_RUN_IN_THIS_ANALYSIS',
    hardware_accessed: false,
    radio_emission: false,
    inference: 'No p-values, assignment tests, confidence intervals, or lag-selection claims are computed.',
    interpretation_boundary: 'Fixed-offset diagnostics describe temporal specificity of two paired estimator outputs in one previously observed session. Persistent neighboring-offset association is compatible with shared smooth envelope or acquisition-state variation and does not identify RF semantics, calibration, coherence, or message recovery.',
    method: {
      input_pairing: 'E4[n] against log1p(|CF32[4n+δ]|^2), with only the fixed offsets below',
      fixed_cf32_index_offsets: [...OFFSETS],
      offset_indexing: 'For each δ, use n=0..floor((4095-δ)/4), pair count=floor((4095-δ)/4)+1; no wrap, resampling, lag search, or per-capture offset selection.',
      per_capture_statistic: 'Pearson r(log1p(E4[n]), log1p(I[4n+δ]^2 + Q[4n+δ]^2)); Fisher z is reported as atanh(r).',
      matched_pair_statistic: 'Fisher-z(active) minus Fisher-z(matched off) at the same fixed offset.',
      sample_counts: {
        e4_per_capture: EXPECTED.e4Samples,
        cf32_per_capture: EXPECTED.iqSamples,
        base_stride: EXPECTED.stride,
        paired_per_offset: OFFSETS.map((delta) => ({
          cf32_index_offset: delta,
          count: pairedSampleCount(delta),
        })),
      },
      summary_scope: 'Descriptive summaries only; all 36 captures and 18 scheduled active/off pairs are retained.',
    },
    inputs: {
      final_manifest: base.inputs.final_manifest,
      plan: base.inputs.plan,
      schedule_sha256: base.inputs.schedule_sha256,
      capture_count: records.length,
      matched_pair_count: pairs.length,
      geometry: base.inputs.geometry,
      hash_validation: 'The imported base replay verifies the manifest, plan, schedule, bindings, sidecars, E4 and CF32 metadata, raw hashes and counts. This diagnostic re-reads and rechecks every E4/CF32 raw stream before computing offsets.',
    },
    source_hashes: [
      ...baseSources,
      sourceFileHash(resolvedRoot, SCRIPT_REL, 'fixed-lag diagnostic implementation'),
      sourceFileHash(resolvedRoot, METHOD_REL, 'fixed-lag diagnostic method'),
    ],
    records,
    pairs,
    summary_by_fixed_offset: summaries,
    profile_block_summaries: profileBlockSummaries,
  };
}

function makeRng(initialState) {
  let state = initialState >>> 0;
  return () => {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    return (state >>> 0) / 0x100000000;
  };
}

function syntheticCorrelations(e4, iqPower) {
  const logE4 = e4.map((value) => Math.log1p(value));
  const logPower = iqPower.map((value) => Math.log1p(value));
  return OFFSETS.map((delta) => {
    const count = pairedSampleCount(delta);
    const paired = new Array(count);
    for (let n = 0; n < count; n += 1) paired[n] = logPower[EXPECTED.stride * n + delta];
    return { cf32_index_offset: delta, paired_sample_count: count, pearson_r: pearson(logE4.slice(0, count), paired) };
  });
}

export function runSyntheticSelfTests() {
  const smoothE4Noise = makeRng(0x71e4c0de);
  const smoothIqNoise = makeRng(0xcf320001);
  const envelope = (index) => 0.9 * Math.sin((2 * Math.PI * index) / 1800)
    + 0.28 * Math.sin((2 * Math.PI * index) / 5300)
    + 0.12 * Math.cos((2 * Math.PI * index) / 3100);
  const smoothE4 = Array.from({ length: EXPECTED.e4Samples }, (_, n) => {
    const noise = (smoothE4Noise() - 0.5) * 0.035;
    return Math.expm1(7 + envelope(EXPECTED.stride * n) + noise);
  });
  const smoothIqPower = Array.from({ length: EXPECTED.iqSamples }, (_, i) => {
    const noise = (smoothIqNoise() - 0.5) * 0.035;
    return Math.expm1(7 + envelope(i) + noise);
  });
  const smooth = syntheticCorrelations(smoothE4, smoothIqPower);
  const smoothAtZero = smooth.find((row) => row.cf32_index_offset === 0).pearson_r;
  const smoothAtOne = smooth.find((row) => row.cf32_index_offset === 1).pearson_r;
  const smoothAtFar = smooth.find((row) => row.cf32_index_offset === 256).pearson_r;
  if (!(smoothAtZero > 0.98 && smoothAtOne > 0.98 && smoothAtFar < smoothAtZero - 0.15)) {
    fail('smooth common-envelope synthetic control did not retain nearby and reduce far-offset association');
  }

  const independentE4Noise = makeRng(0x1e4a11ce);
  const independentIqNoise = makeRng(0x1cf32002);
  const independentE4 = Array.from({ length: EXPECTED.e4Samples }, () =>
    Math.expm1(7 + (independentE4Noise() - 0.5) * 1.6));
  const independentIqPower = Array.from({ length: EXPECTED.iqSamples }, () =>
    Math.expm1(7 + (independentIqNoise() - 0.5) * 1.6));
  const independent = syntheticCorrelations(independentE4, independentIqPower);
  const independentMaxAbs = Math.max(...independent.map((row) => Math.abs(row.pearson_r)));
  if (!(independentMaxAbs < 0.15)) fail('independent-innovation synthetic correlations exceed the fixed tolerance');

  return {
    status: 'PASS',
    tests: 2,
    fixed_offsets: [...OFFSETS],
    smooth_common_envelope: {
      status: 'PASS',
      correlations: smooth,
      nearby_offset_1_remains_high: smoothAtOne > 0.98,
      far_offset_256_is_lower: smoothAtFar < smoothAtZero - 0.15,
    },
    independent_innovations: {
      status: 'PASS',
      correlations: independent,
      maximum_absolute_correlation: independentMaxAbs,
      all_fixed_offsets_below_0_15: true,
    },
  };
}

function parseArgs(argv) {
  const options = { output: null, selfTest: false };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--self-test') options.selfTest = true;
    else if (arg === '--output') {
      if (!argv[i + 1]) fail('--output requires a repository-relative new file');
      options.output = argv[++i];
    } else fail('unknown argument: ' + arg);
  }
  return options;
}

function main() {
  const options = parseArgs(process.argv.slice(2));
  if (options.selfTest) {
    process.stdout.write(JSON.stringify(runSyntheticSelfTests()) + '\n');
    return;
  }
  const result = runFixedLagDiagnostic();
  const text = JSON.stringify(result, null, 2) + '\n';
  if (options.output === null) {
    process.stdout.write(text);
    return;
  }
  const destination = path.resolve(ROOT, options.output);
  const rootReal = fs.realpathSync(ROOT);
  const relative = path.relative(rootReal, destination);
  if (!relative || relative.startsWith('..') || path.isAbsolute(relative)) {
    fail('output must stay inside the repository and cannot overwrite the repository root');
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
