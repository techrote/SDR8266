#!/usr/bin/env node
/**
 * Frozen, post-hoc E4 ↔ CF32 aligned-energy replay.
 *
 * The only sample pairing used here is metadata-pinned E4[n] ↔ CF32[4n].
 * This is a sample-domain association between two estimator outputs; it is
 * not calibrated RF power, raw-ADC energy, coherent I/Q decoding, or a
 * confirmatory result.
 */
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const MANIFEST_REL = 'evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.final.json';
const PLAN_REL = 'research/receiver-inference-002/e4-prospective-holdout-plan.json';
const MANIFEST_SHA256 = 'e45d227f3123916faf10b226dce028572fe9acd8696717a6edebcbc3c56660b5';
const PLAN_SHA256 = 'b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf';
const SCHEDULE_SHA256 = '1551360a64d63a2fcd4f68105d5ea6960cb6d426f54aca4d8d9cfab75246e5e9';
const MODULE_REL = 'research/receiver-inference-002/e4_iq_energy_coupling_replay.mjs';
const ORACLE_REL = 'research/receiver-inference-002/e4_iq_energy_coupling_oracle.py';
const PAIR_TIE_TOLERANCE = 1e-12;
const RANDOMIZATION_TIE_TOLERANCE = 1e-12;
const EXPECTED_RECORDS = 36;
const EXPECTED_PAIRS = 18;
const EXPECTED_E4_COUNT = 1024;
const EXPECTED_IQ_COUNT = 4096;
const EXPECTED_STRIDE = 4;
const PROFILES = [0, 1, 2];
const BLOCKS = [1, 2, 3, 4, 5, 6];

function fail(message) {
  throw new Error(message);
}

function sha256(bytes) {
  return crypto.createHash('sha256').update(bytes).digest('hex');
}

function safePath(root, relative) {
  if (typeof relative !== 'string' || relative.length === 0
      || path.posix.isAbsolute(relative) || path.win32.isAbsolute(relative)
      || relative.split(/[\\/]/u).includes('..')) {
    fail('unsafe repository-relative input path');
  }
  const rootReal = fs.realpathSync(root);
  const candidate = path.resolve(rootReal, relative);
  let real;
  try {
    real = fs.realpathSync(candidate);
  } catch {
    fail('missing input file: ' + relative);
  }
  if (!real.startsWith(rootReal + path.sep)) fail('input resolves outside repository: ' + relative);
  return real;
}

function readPinned(root, relative, expectedHash, label) {
  if (typeof expectedHash !== 'string' || !/^[0-9a-f]{64}$/iu.test(expectedHash)) {
    fail('invalid SHA-256 for ' + label);
  }
  const resolved = safePath(root, relative);
  const bytes = fs.readFileSync(resolved);
  const digest = sha256(bytes);
  if (digest.toLowerCase() !== expectedHash.toLowerCase()) {
    fail('SHA-256 mismatch for ' + label + ': ' + relative);
  }
  return { bytes, digest, absolutePath: resolved };
}

function readJsonPinned(root, relative, expectedHash, label) {
  const pinned = readPinned(root, relative, expectedHash, label);
  let value;
  try {
    value = JSON.parse(pinned.bytes.toString('utf8'));
  } catch {
    fail('invalid JSON for ' + label + ': ' + relative);
  }
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    fail('JSON object required for ' + label + ': ' + relative);
  }
  return { ...pinned, value };
}

function relativeFileRef(root, relative, label) {
  const resolved = safePath(root, relative);
  return {
    path: path.relative(root, resolved).split(path.sep).join('/'),
    sha256: sha256(fs.readFileSync(resolved)),
    label,
  };
}

function sameNumber(a, b, tolerance = 1e-9) {
  return Number.isFinite(a) && Number.isFinite(b) && Math.abs(a - b) <= tolerance;
}

function finitePositive(value) {
  return typeof value === 'number' && Number.isFinite(value) && value > 0;
}

function validatePlanAndManifest(root) {
  const planRead = readJsonPinned(root, PLAN_REL, PLAN_SHA256, 'frozen holdout plan');
  const plan = planRead.value;
  const planScheduleBytes = Buffer.from(JSON.stringify(plan.schedule), 'utf8');
  if (plan.schema !== 'sdr8266-e4-prospective-holdout-plan-v1'
      || plan.schedule_sha256 !== SCHEDULE_SHA256
      || sha256(planScheduleBytes) !== SCHEDULE_SHA256
      || plan.schedule?.length !== EXPECTED_RECORDS) {
    fail('frozen plan or schedule identity mismatch');
  }

  const manifestRead = readJsonPinned(root, MANIFEST_REL, MANIFEST_SHA256, 'final capture manifest');
  const manifest = manifestRead.value;
  if (manifest.schema !== 'sdr8266-e4-prospective-holdout-captures-v1'
      || manifest.claim_class !== 'PHYSICAL'
      || manifest.result !== 'PASS'
      || manifest.plan_sha256 !== PLAN_SHA256
      || manifest.schedule_sha256 !== SCHEDULE_SHA256
      || manifest.records?.length !== EXPECTED_RECORDS
      || manifest.session?.receiver_board !== 'Board A'
      || manifest.session?.original_images_restored_and_read_back !== true
      || manifest.session?.postrun_all_radios_off !== true) {
    fail('final capture manifest identity/state differs from frozen holdout');
  }
  const geometry = manifest.session?.geometry;
  if (geometry?.antenna_center_spacing_cm !== 31 || geometry?.pcb_edge_gap_cm !== 29) {
    fail('manifest geometry does not match the confirmed 31 cm / 29 cm setup');
  }

  const planById = new Map();
  for (const row of plan.schedule) {
    if (!row || typeof row.capture_id !== 'string' || planById.has(row.capture_id)) {
      fail('duplicate or invalid planned capture identity');
    }
    planById.set(row.capture_id, row);
  }
  const manifestById = new Map();
  for (const row of manifest.records) {
    if (!row || typeof row.capture_id !== 'string' || manifestById.has(row.capture_id)) {
      fail('duplicate or invalid manifest capture identity');
    }
    manifestById.set(row.capture_id, row);
  }
  if (planById.size !== EXPECTED_RECORDS || manifestById.size !== EXPECTED_RECORDS) {
    fail('expected exactly 36 unique planned and captured rows');
  }
  for (const [captureId, planned] of planById) {
    const observed = manifestById.get(captureId);
    if (!observed) fail('missing planned row in final manifest: ' + captureId);
    for (const key of ['capture_id', 'pair_id', 'profile', 'role', 'block', 'sequence',
      'pair_index_in_block', 'active_first', 'expected_frame_hex']) {
      const left = planned[key] ?? null;
      const right = observed[key] ?? null;
      if (left !== right) fail('plan/manifest ' + key + ' mismatch for ' + captureId);
    }
  }
  return { plan, planRead, manifest, manifestRead, planById, manifestById, geometry };
}

function readFloat32LE(bytes, offset) {
  return bytes.readFloatLE(offset);
}

function pearson(left, right) {
  if (!Array.isArray(left) || !Array.isArray(right) || left.length !== right.length
      || left.length < 2) fail('Pearson input size mismatch');
  let sx = 0;
  let sy = 0;
  for (let i = 0; i < left.length; i += 1) {
    if (!Number.isFinite(left[i]) || !Number.isFinite(right[i])) fail('non-finite Pearson input');
    sx += left[i];
    sy += right[i];
  }
  const mx = sx / left.length;
  const my = sy / right.length;
  let sxx = 0;
  let syy = 0;
  let sxy = 0;
  for (let i = 0; i < left.length; i += 1) {
    const dx = left[i] - mx;
    const dy = right[i] - my;
    sxx += dx * dx;
    syy += dy * dy;
    sxy += dx * dy;
  }
  if (!(sxx > 0) || !(syy > 0)) fail('undefined Pearson correlation from constant series');
  const r = sxy / Math.sqrt(sxx * syy);
  if (!Number.isFinite(r) || Math.abs(r) >= 1) fail('Pearson correlation is not finite/invertible');
  return r;
}

function analyzeCapture(root, row) {
  const binding = readJsonPinned(root, row.binding?.path, row.binding?.sha256, 'capture binding');
  const sidecar = readJsonPinned(root, row.sidecar?.path, row.sidecar?.sha256, 'capture sidecar');
  const e4Meta = readJsonPinned(root, row.metadata?.path, row.metadata?.sha256, 'E4 metadata');
  const capture = sidecar.value;
  const metadata = e4Meta.value;
  const b = binding.value;
  const e4 = capture.e4_series;

  if (b.schema !== 'sdr8266-e4-prospective-capture-binding-v1'
      || b.capture_id !== row.capture_id || b.pair_id !== row.pair_id
      || b.profile !== row.profile || b.role !== row.role || b.block !== row.block
      || b.sequence !== row.sequence || b.active_first !== row.active_first
      || b.raw?.path !== row.raw?.path || b.raw?.sha256 !== row.raw?.sha256
      || b.metadata?.path !== row.metadata?.path || b.metadata?.sha256 !== row.metadata?.sha256
      || b.sidecar?.path !== row.sidecar?.path || b.sidecar?.sha256 !== row.sidecar?.sha256
      || b.plan_sha256 !== PLAN_SHA256 || b.receiver_alias !== 'Board A'
      || b.source_alias !== 'Board B') {
    fail('capture binding does not match final manifest: ' + row.capture_id);
  }
  const holdout = capture.e4_holdout;
  if (capture.claim_class !== 'PHYSICAL' || capture.result !== 'PASS'
      || capture.device_alias !== 'Board A'
      || holdout?.capture_id !== row.capture_id || holdout?.pair_id !== row.pair_id
      || holdout?.profile !== row.profile || holdout?.role !== row.role
      || holdout?.block !== row.block || holdout?.sequence !== row.sequence
      || holdout?.active_first !== row.active_first
      || capture.sample_decimation !== 16 || capture.window_k !== 11
      || capture.requested_samples !== EXPECTED_IQ_COUNT
      || capture.received_samples !== EXPECTED_IQ_COUNT
      || capture.receiver_preparation?.readback_verified !== true
      || capture.receiver_preparation?.gain_profile !== 'sp8esa-rf0-vga0'
      || capture.receiver_preparation?.rf_gain_code !== 0
      || capture.receiver_preparation?.vga_gain_code !== 0
      || !e4 || e4.sample_count !== EXPECTED_E4_COUNT
      || e4.sample_stride !== EXPECTED_STRIDE
      || e4.raw_file !== path.posix.basename(row.raw.path)
      || e4.raw_sha256?.toLowerCase() !== row.raw.sha256.toLowerCase()
      || e4.metadata_file !== path.posix.basename(row.metadata.path)
      || e4.metadata_sha256?.toLowerCase() !== row.metadata.sha256.toLowerCase()) {
    fail('capture sidecar identity/configuration mismatch: ' + row.capture_id);
  }
  if (metadata.format !== 'SDR8266-E4U32-v1'
      || metadata.endianness !== 'little'
      || metadata.register !== '0x600005E4'
      || metadata.raw_file !== path.posix.basename(row.raw.path)
      || metadata.raw_sha256?.toLowerCase() !== row.raw.sha256.toLowerCase()
      || metadata.sample_count !== EXPECTED_E4_COUNT
      || metadata.iq_sample_stride !== EXPECTED_STRIDE
      || metadata.iq_sample_indices !== '0, stride, 2*stride, ...'
      || metadata.paired_iq_file !== capture.complex_file
      || metadata.sample_decimation !== 16
      || metadata.estimator_window_k !== 11
      || metadata.series_value_processing !== 'arithmetic mean of 16 raw E4 register reads') {
    fail('E4 metadata identity or fixed mapping mismatch: ' + row.capture_id);
  }
  if (row.role === 'active') {
    if (row.expected_frame_hex?.toLowerCase() !== holdout.expected_frame_hex?.toLowerCase()
        || capture.transmission_control?.configuration?.frame_hex?.toLowerCase()
          !== row.expected_frame_hex?.toLowerCase()
        || capture.transmission_control?.start_verified !== true
        || capture.transmission_control?.frame_complete_verified !== true
        || capture.transmission_control?.stop_verified !== true) {
      fail('active capture source binding mismatch: ' + row.capture_id);
    }
  } else if (row.expected_frame_hex !== null
      || capture.transmitter_state_verified_off !== true
      || capture.transmission_control !== null) {
    fail('off capture does not preserve source-off control: ' + row.capture_id);
  }

  const e4Raw = readPinned(root, row.raw.path, row.raw.sha256, 'E4 raw stream');
  if (e4Raw.bytes.length !== EXPECTED_E4_COUNT * 4) {
    fail('E4 byte/sample count mismatch: ' + row.capture_id);
  }
  const cf32Relative = path.posix.join(path.posix.dirname(row.sidecar.path), capture.complex_file);
  const cf32RawHash = capture.complex_sha256;
  const cf32Raw = readPinned(root, cf32Relative, cf32RawHash, 'CF32 raw stream');
  if (cf32Raw.bytes.length !== EXPECTED_IQ_COUNT * 8) {
    fail('CF32 byte/sample count mismatch: ' + row.capture_id);
  }
  const cf32MetaRelative = path.posix.join(path.posix.dirname(row.sidecar.path), capture.metadata_file);
  const cf32Meta = readJsonPinned(root, cf32MetaRelative, capture.metadata_sha256, 'CF32 metadata');
  const cm = cf32Meta.value;
  if (cm.format !== 'complex-f32-le-interleaved-iq'
      || cm.sample_count !== EXPECTED_IQ_COUNT
      || cm.iq_order !== 'I,Q'
      || cm.device_alias !== 'Board A'
      || cm.estimator_window_k !== 11
      || cm.sample_decimation !== 16
      || !finitePositive(cm.sample_rate_hz)
      || !sameNumber(cm.sample_rate_hz, metadata.iq_sample_rate_hz_observed, 1e-9)) {
    fail('CF32 metadata or paired stream identity mismatch: ' + row.capture_id);
  }

  const e4Values = new Array(EXPECTED_E4_COUNT);
  const logE4 = new Array(EXPECTED_E4_COUNT);
  for (let i = 0; i < EXPECTED_E4_COUNT; i += 1) {
    const value = e4Raw.bytes.readUInt32LE(i * 4);
    e4Values[i] = value;
    logE4[i] = Math.log1p(value);
  }
  const logIqPower = new Array(EXPECTED_E4_COUNT);
  for (let i = 0; i < EXPECTED_E4_COUNT; i += 1) {
    const offset = (i * EXPECTED_STRIDE) * 8;
    const re = readFloat32LE(cf32Raw.bytes, offset);
    const im = readFloat32LE(cf32Raw.bytes, offset + 4);
    if (!Number.isFinite(re) || !Number.isFinite(im)) fail('non-finite CF32 value: ' + row.capture_id);
    const power = re * re + im * im;
    if (!Number.isFinite(power) || power < 0) fail('invalid CF32 power: ' + row.capture_id);
    logIqPower[i] = Math.log1p(power);
  }
  const r = pearson(logE4, logIqPower);
  const fisherZ = Math.atanh(r);
  if (!Number.isFinite(fisherZ)) fail('undefined Fisher z: ' + row.capture_id);
  return {
    capture_id: row.capture_id,
    pair_id: row.pair_id,
    pair_index_in_block: row.pair_index_in_block,
    profile: row.profile,
    block: row.block,
    sequence: row.sequence,
    role: row.role,
    active_first: row.active_first,
    expected_frame_hex: row.expected_frame_hex,
    mapping: 'E4[n] ↔ CF32[4n]',
    e4_sample_count: EXPECTED_E4_COUNT,
    cf32_sample_count: EXPECTED_IQ_COUNT,
    paired_sample_count: EXPECTED_E4_COUNT,
    pearson_r_log1p_e4_vs_log1p_cf32_power: r,
    fisher_z: fisherZ,
    inputs: {
      binding: { path: row.binding.path, sha256: binding.digest },
      capture_sidecar: { path: row.sidecar.path, sha256: sidecar.digest },
      e4_raw: { path: row.raw.path, sha256: e4Raw.digest, byte_count: e4Raw.bytes.length },
      e4_metadata: { path: row.metadata.path, sha256: e4Meta.digest },
      cf32_raw: { path: cf32Relative, sha256: cf32Raw.digest, byte_count: cf32Raw.bytes.length },
      cf32_metadata: { path: cf32MetaRelative, sha256: cf32Meta.digest },
    },
  };
}

function combinations(values, choose) {
  const result = [];
  function visit(start, picked) {
    if (picked.length === choose) {
      result.push([...picked]);
      return;
    }
    for (let i = start; i <= values.length - (choose - picked.length); i += 1) {
      picked.push(values[i]);
      visit(i + 1, picked);
      picked.pop();
    }
  }
  visit(0, []);
  return result;
}

function exactBalancedOrderTest(records) {
  const pairMap = new Map();
  for (const record of records) {
    if (!pairMap.has(record.pair_id)) pairMap.set(record.pair_id, []);
    pairMap.get(record.pair_id).push(record);
  }
  const profilePairs = new Map(PROFILES.map((profile) => [profile, []]));
  const pairDetails = [];
  for (const [pairId, pairRecords] of pairMap) {
    if (pairRecords.length !== 2) fail('pair does not contain exactly two rows: ' + pairId);
    pairRecords.sort((a, b) => a.sequence - b.sequence);
    const first = pairRecords[0];
    const second = pairRecords[1];
    if (first.role === second.role || first.profile !== second.profile
        || first.block !== second.block || second.sequence !== first.sequence + 1
        || first.active_first !== second.active_first) {
      fail('invalid adjacent matched pair: ' + pairId);
    }
    const active = pairRecords.find((item) => item.role === 'active');
    const off = pairRecords.find((item) => item.role === 'off');
    const delta = active.fisher_z - off.fisher_z;
    const firstMinusSecond = first.fisher_z - second.fisher_z;
    const expectedDelta = first.active_first ? firstMinusSecond : -firstMinusSecond;
    if (!sameNumber(delta, expectedDelta, 1e-12)) {
      fail('pair order and active/off Fisher-z difference disagree: ' + pairId);
    }
    const item = {
      pair_id: pairId,
      profile: first.profile,
      block: first.block,
      active_first: first.active_first,
      first_capture_id: first.capture_id,
      second_capture_id: second.capture_id,
      first_minus_second_fisher_z: firstMinusSecond,
      active_minus_off_fisher_z: delta,
      active_r: active.pearson_r_log1p_e4_vs_log1p_cf32_power,
      off_r: off.pearson_r_log1p_e4_vs_log1p_cf32_power,
    };
    pairDetails.push(item);
    profilePairs.get(first.profile).push(item);
  }
  if (pairMap.size !== EXPECTED_PAIRS) fail('expected exactly 18 active/off pairs');
  for (const profile of PROFILES) {
    const items = profilePairs.get(profile).sort((a, b) => a.block - b.block);
    if (items.length !== 6 || items.filter((item) => item.active_first).length !== 3
        || new Set(items.map((item) => item.block)).size !== 6) {
      fail('profile does not have six pairs with three active-first orders: profile ' + profile);
    }
  }
  const observed = pairDetails.reduce((sum, item) => sum + item.active_minus_off_fisher_z, 0)
    / EXPECTED_PAIRS;
  const choices = PROFILES.map(() => combinations([0, 1, 2, 3, 4, 5], 3));
  let assignments = 0;
  let extreme = 0;
  let tied = 0;
  let minimum = Infinity;
  let maximum = -Infinity;
  for (const c0 of choices[0]) {
    for (const c1 of choices[1]) {
      for (const c2 of choices[2]) {
        const selected = [new Set(c0), new Set(c1), new Set(c2)];
        let sum = 0;
        for (const profile of PROFILES) {
          const items = profilePairs.get(profile).sort((a, b) => a.block - b.block);
          for (let index = 0; index < items.length; index += 1) {
            sum += selected[profile].has(index)
              ? items[index].first_minus_second_fisher_z
              : -items[index].first_minus_second_fisher_z;
          }
        }
        const statistic = sum / EXPECTED_PAIRS;
        assignments += 1;
        minimum = Math.min(minimum, statistic);
        maximum = Math.max(maximum, statistic);
        if (statistic >= observed - RANDOMIZATION_TIE_TOLERANCE) extreme += 1;
        if (Math.abs(statistic - observed) <= RANDOMIZATION_TIE_TOLERANCE) tied += 1;
      }
    }
  }
  if (assignments !== 8000) fail('balanced within-profile order assignment count is not 8000');
  return {
    statistic: observed,
    one_sided_exact_upper_tail_rank: extreme,
    assignment_count: assignments,
    one_sided_exact_p: extreme / assignments,
    tied_at_observed_within_tolerance: tied,
    statistic_minimum: minimum,
    statistic_maximum: maximum,
    tie_tolerance: RANDOMIZATION_TIE_TOLERANCE,
    pair_details: pairDetails.sort((a, b) => a.profile - b.profile || a.block - b.block),
  };
}

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function buildSourceHashes(root) {
  return [
    relativeFileRef(root, MODULE_REL, 'analysis implementation'),
    relativeFileRef(root, ORACLE_REL, 'independent standard-library oracle'),
  ];
}

export function replayE4IqEnergyCoupling(root = ROOT) {
  const resolvedRoot = fs.realpathSync(root);
  const { plan, planRead, manifest, manifestRead, planById, manifestById, geometry } =
    validatePlanAndManifest(resolvedRoot);
  const records = [];
  for (const planned of plan.schedule) {
    records.push(analyzeCapture(resolvedRoot, manifestById.get(planned.capture_id)));
  }
  const active = records.filter((record) => record.role === 'active');
  const off = records.filter((record) => record.role === 'off');
  if (records.length !== EXPECTED_RECORDS || active.length !== 18 || off.length !== 18) {
    fail('expected all 36 captures: 18 active and 18 off');
  }
  const randomization = exactBalancedOrderTest(records);
  const profileSummaries = PROFILES.map((profile) => {
    const pActive = active.filter((record) => record.profile === profile);
    const pOff = off.filter((record) => record.profile === profile);
    return {
      profile,
      active_records: pActive.length,
      off_records: pOff.length,
      active_median_r: median(pActive.map((record) => record.pearson_r_log1p_e4_vs_log1p_cf32_power)),
      off_median_r: median(pOff.map((record) => record.pearson_r_log1p_e4_vs_log1p_cf32_power)),
      mean_active_minus_off_fisher_z: randomization.pair_details
        .filter((pair) => pair.profile === profile)
        .reduce((sum, pair) => sum + pair.active_minus_off_fisher_z, 0) / 6,
    };
  });
  return {
    schema: 'sdr8266-e4-iq-aligned-energy-coupling-exploratory-v1',
    claim_class: 'EXPLORATORY_POSTHOC',
    interpretation_boundary: 'The metric was selected after inspecting the Board A holdout. The assignment rank is exploratory, not confirmatory. This measures association between paired estimator outputs only; it does not identify register semantics, raw-ADC energy, calibrated RF power, coherent sampling, or an I/Q decoder.',
    physical_operations: 'NOT_RUN_IN_THIS_ANALYSIS',
    hardware_accessed: false,
    radio_emission: false,
    method: {
      observable_pairing: 'E4[n] ↔ CF32[4n], fixed by the hash-pinned E4 metadata; no lag, clock, timing, or feature search',
      statistic_per_capture: 'Pearson r(log1p(E4[n]), log1p(|CF32[4n]|^2)) over exactly 1024 paired values',
      pair_statistic: 'Fisher-z(active correlation) minus Fisher-z(matched-off correlation)',
      randomization: 'All 8000 allowed within-profile order assignments: choose 3 active-first pairs of 6 for each of 3 profiles',
      randomization_side: 'one-sided upper tail, ties counted within 1e-12',
      samples: { e4_per_capture: EXPECTED_E4_COUNT, cf32_per_capture: EXPECTED_IQ_COUNT, stride: EXPECTED_STRIDE },
    },
    inputs: {
      final_manifest: { path: MANIFEST_REL, sha256: manifestRead.digest },
      plan: { path: PLAN_REL, sha256: planRead.digest },
      schedule_sha256: manifest.schedule_sha256,
      capture_count: records.length,
      matched_pair_count: EXPECTED_PAIRS,
      profiles: PROFILES,
      blocks: BLOCKS,
      geometry: {
        antenna_center_spacing_cm: geometry.antenna_center_spacing_cm,
        pcb_edge_gap_cm: geometry.pcb_edge_gap_cm,
      },
    },
    summary: {
      active_records: active.length,
      off_records: off.length,
      active_median_r: median(active.map((record) => record.pearson_r_log1p_e4_vs_log1p_cf32_power)),
      active_r_minimum: Math.min(...active.map((record) => record.pearson_r_log1p_e4_vs_log1p_cf32_power)),
      active_r_maximum: Math.max(...active.map((record) => record.pearson_r_log1p_e4_vs_log1p_cf32_power)),
      off_median_r: median(off.map((record) => record.pearson_r_log1p_e4_vs_log1p_cf32_power)),
      off_r_minimum: Math.min(...off.map((record) => record.pearson_r_log1p_e4_vs_log1p_cf32_power)),
      off_r_maximum: Math.max(...off.map((record) => record.pearson_r_log1p_e4_vs_log1p_cf32_power)),
      mean_active_minus_off_fisher_z: randomization.statistic,
      exact_balanced_order_test: {
        assignments: randomization.assignment_count,
        upper_tail_rank: randomization.one_sided_exact_upper_tail_rank,
        one_sided_p: randomization.one_sided_exact_p,
        ties_at_observed: randomization.tied_at_observed_within_tolerance,
        statistic_minimum: randomization.statistic_minimum,
        statistic_maximum: randomization.statistic_maximum,
      },
      profiles: profileSummaries,
    },
    pairs: randomization.pair_details,
    records,
    source_hashes: buildSourceHashes(resolvedRoot),
  };
}

export function syntheticSelfTest() {
  const r = pearson(
    [Math.log1p(10), Math.log1p(20), Math.log1p(40), Math.log1p(50), Math.log1p(100)],
    [Math.log1p(7), Math.log1p(15), Math.log1p(22), Math.log1p(55), Math.log1p(62)],
  );
  if (!(r > 0.9 && r < 1)) fail('synthetic aligned-energy Pearson self-test failed');
  const records = [];
  let magnitude = 0.02;
  for (const profile of PROFILES) {
    for (let block = 1; block <= 6; block += 1) {
      const activeFirst = block % 2 === 1;
      const d = activeFirst ? magnitude : -magnitude;
      const first = {
        pair_id: 'synth-p' + profile + '-b' + block,
        profile,
        block,
        sequence: 2 * (block - 1) + 1,
        role: activeFirst ? 'active' : 'off',
        active_first: activeFirst,
        fisher_z: d / 2,
        pearson_r_log1p_e4_vs_log1p_cf32_power: 0.2,
        capture_id: 'synth-first-' + profile + '-' + block,
      };
      const second = {
        ...first,
        sequence: first.sequence + 1,
        role: activeFirst ? 'off' : 'active',
        fisher_z: -d / 2,
        capture_id: 'synth-second-' + profile + '-' + block,
      };
      records.push(first, second);
      magnitude += 0.01;
    }
  }
  const test = exactBalancedOrderTest(records);
  if (test.assignment_count !== 8000 || test.one_sided_exact_upper_tail_rank !== 1
      || test.tied_at_observed_within_tolerance !== 1 || test.one_sided_exact_p !== 1 / 8000) {
    fail('synthetic balanced order permutation self-test failed');
  }
  return {
    status: 'PASS',
    tests: 2,
    correlation: r,
    balanced_assignments: test.assignment_count,
    unique_maximum_rank: test.one_sided_exact_upper_tail_rank,
    exact_p: test.one_sided_exact_p,
  };
}

function parseArgs(argv) {
  const options = { output: null, selfTest: false };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--self-test') {
      options.selfTest = true;
    } else if (arg === '--output') {
      if (!argv[i + 1]) fail('--output requires a new file path');
      options.output = argv[++i];
    } else {
      fail('unknown argument: ' + arg);
    }
  }
  return options;
}

function main() {
  const options = parseArgs(process.argv.slice(2));
  if (options.selfTest) {
    process.stdout.write(JSON.stringify(syntheticSelfTest()) + '\n');
    return;
  }
  const result = replayE4IqEnergyCoupling();
  const text = JSON.stringify(result, null, 2) + '\n';
  if (options.output === null) {
    process.stdout.write(text);
  } else {
    const destination = path.resolve(ROOT, options.output);
    const rootReal = fs.realpathSync(ROOT);
    if (!destination.startsWith(rootReal + path.sep)) fail('output must stay inside the repository');
    fs.writeFileSync(destination, text, { flag: 'wx' });
    process.stdout.write(JSON.stringify({ status: 'PASS', output: path.relative(ROOT, destination).split(path.sep).join('/'), sha256: sha256(Buffer.from(text, 'utf8')) }) + '\n');
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main();
}
