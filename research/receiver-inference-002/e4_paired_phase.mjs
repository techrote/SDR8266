#!/usr/bin/env node
// Matched-seed synthetic replay of the registered E4 raw-window phase model.
// This program has no hardware, serial, network, or RF operations.

import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { CONFIG as BASE } from './e4_register_decimation.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const METHOD_REL = 'research/receiver-inference-002/E4-PAIRED-PHASE-METHOD.md';
const SCRIPT_REL = 'research/receiver-inference-002/e4_paired_phase.mjs';
const ORACLE_REL = 'research/receiver-inference-002/e4_paired_phase_oracle.py';
const TEST_REL = 'tests/test_e4_paired_phase.py';
const RX_SOURCE_REL = 'specimens/rx/src/main.cpp';
const BASE_SCRIPT_REL = 'research/receiver-inference-002/e4_register_decimation.mjs';
const BASE_ORACLE_REL = 'research/receiver-inference-002/e4_register_decimation_oracle.py';
const PRIOR_METHOD_REL = 'research/receiver-inference-002/E4-TIMING-APERTURE-PHASE-METHOD.md';
const PRIOR_FREEZE_REL = 'research/receiver-inference-002/e4-timing-aperture-phase-freeze.json';
const PRIOR_RESULT_REL = 'research/receiver-inference-002/e4-timing-aperture-phase-result.json';
const PRIOR_ROWS_REL = 'research/receiver-inference-002/e4-timing-aperture-phase-result.holdout.jsonl';
const FREEZE_REL = 'research/receiver-inference-002/e4-paired-phase-freeze.json';

const CONFIG = {
  schema: 'sdr8266-e4-paired-phase-config-v1',
  claim_class: 'SYNTHETIC_ONLY',
  receiver_source_commit: BASE.receiver_source_commit,
  source_cadence: 'D=16 integer register mean; stride=4; retained phase=0; fixed windows [64n,64n+16)',
  raw_window_phase_offsets: [0, 16, 32, 48],
  phase_assignment: 'every calibration and holdout seed is evaluated at all four phase offsets',
  analysis_apertures: [0.4, 0.6, 0.8],
  primary: {
    domain: 'e4_and_cf32_log_power_separately',
    model: 'ask_direct',
    aperture_fraction: 0.6,
    statistic: 'holdout mean of per-seed (phase-48 active threshold exceedance minus phase-0 exceedance)',
    paired_units: 'same 108 seeds x 3 profiles within each domain',
    decision: 'descriptive only; no p-value or physical pass/fail gate',
  },
  analysis_timing: 'fixed nominal start=128 and period=16 retained samples; no timing fit or holdout selection',
  residual_timing_generator: {
    start_jitter_retained_samples: BASE.timing_start_jitter_retained_samples,
    period_fractional_jitter: BASE.timing_period_fractional_jitter,
  },
  sigma_over_mark_space: BASE.sigma_over_mark_space,
  calibration_seed_start: 50000,
  calibration_seed_count: 72,
  holdout_seed_start: 60000,
  holdout_seed_count: 108,
  holdout_block_count: 6,
  holdout_seeds_per_block: 18,
  calibration_null_quantile: BASE.calibration_null_quantile,
  sign_zero_tolerance: 1e-8,
  null_models: BASE.null_models,
  scored_models: BASE.scored_models,
  symbol_profiles: BASE.symbol_profiles,
  domains: ['e4', 'cf32_log_power'],
  threshold_rule: 'per domain, aperture and phase, nearest-rank 95th percentile from both null models, all profiles and 72 calibration seeds',
  common_random_numbers: 'same LCG state sequence for each domain/profile/seed/active-state across all phases; hash all 32-bit draws',
  random_generator: BASE.random_generator,
  sample_interval_convention: 'digital raw-read tick model only; no RF time scale',
  blocks: 'six consecutive blocks of 18 holdout seeds; every block has two complete nine-seed jitter cycles',
  source_identities: 'raw SHA-256 over LF-pinned worktree bytes listed in the freeze receipt',
};

const PHASES = CONFIG.raw_window_phase_offsets;
const APERTURES = CONFIG.analysis_apertures;
const DOMAINS = CONFIG.domains;
const MODELS = CONFIG.scored_models;
const NULL_MODELS = CONFIG.null_models;
const PROFILE_IDS = Object.keys(CONFIG.symbol_profiles);
const SIGMA = CONFIG.sigma_over_mark_space;
const HASH_BOUND = [
  METHOD_REL, SCRIPT_REL, ORACLE_REL, TEST_REL, RX_SOURCE_REL,
  BASE_SCRIPT_REL, BASE_ORACLE_REL,
  PRIOR_METHOD_REL, PRIOR_FREEZE_REL, PRIOR_RESULT_REL, PRIOR_ROWS_REL,
];

function fail(message) { throw new Error(message); }
function sha256(bytes) { return crypto.createHash('sha256').update(bytes).digest('hex'); }
function canonicalJson(value) { return `${JSON.stringify(value, null, 2)}\n`; }
function readBytes(relative) { return fs.readFileSync(path.join(ROOT, relative)); }
function identities() {
  return HASH_BOUND.map((relative_path) => ({ relative_path, sha256: sha256(readBytes(relative_path)) }));
}
function writeFreeze() {
  const freeze = {
    schema: 'sdr8266-e4-paired-phase-freeze-v1',
    claim_class: 'SYNTHETIC_ONLY',
    status: 'FROZEN_SYNTHETIC_METHOD',
    config: CONFIG,
    source_identities: identities(),
    physical_operations: 'NONE; no hardware, serial, capture, seed draw, flash, or RF used',
  };
  fs.writeFileSync(path.join(ROOT, FREEZE_REL), canonicalJson(freeze));
  return { status: freeze.status, path: FREEZE_REL, sha256: sha256(readBytes(FREEZE_REL)), source_count: HASH_BOUND.length };
}
function readFreeze() {
  const bytes = readBytes(FREEZE_REL);
  let freeze;
  try { freeze = JSON.parse(bytes.toString('utf8')); } catch { fail('paired-phase freeze is not valid JSON'); }
  if (freeze.schema !== 'sdr8266-e4-paired-phase-freeze-v1'
      || freeze.claim_class !== 'SYNTHETIC_ONLY'
      || freeze.status !== 'FROZEN_SYNTHETIC_METHOD'
      || JSON.stringify(freeze.config) !== JSON.stringify(CONFIG)
      || JSON.stringify(freeze.source_identities) !== JSON.stringify(identities())) {
    fail('paired-phase freeze, configuration, or source identities changed; review and freeze again');
  }
  return { freeze, bytes };
}

function lcg(seed) {
  let state = seed >>> 0;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 0x100000000;
  };
}
function frameBits(hex) {
  return [...Buffer.from(hex, 'hex')].flatMap((byte) =>
    Array.from({ length: 8 }, (_, index) => (byte >>> (7 - index)) & 1));
}
function mean(values) { return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null; }
function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  if (!sorted.length) return null;
  const middle = sorted.length >> 1;
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}
function nearestRank(values, probability) {
  const sorted = [...values].sort((a, b) => a - b);
  if (!sorted.length) fail('nearest rank requires at least one value');
  return sorted[Math.ceil(probability * sorted.length) - 1];
}
function describe(values, signTolerance = CONFIG.sign_zero_tolerance) {
  return {
    count: values.length,
    mean: mean(values),
    median: median(values),
    q05_nearest_rank: nearestRank(values, 0.05),
    q95_nearest_rank: nearestRank(values, 0.95),
    positive_count: values.filter((value) => value > signTolerance).length,
    zero_count: values.filter((value) => Math.abs(value) <= signTolerance).length,
    negative_count: values.filter((value) => value < -signTolerance).length,
  };
}
function shuffledTail(bits, profile) {
  const tail = bits.slice(BASE.tail_first_symbol);
  const order = Array.from({ length: tail.length }, (_, index) => index);
  const random = lcg((0x8266 + Number(profile) * 0x10001) >>> 0);
  for (let index = order.length - 1; index > 0; index--) {
    const swap = Math.floor(random() * (index + 1));
    [order[index], order[swap]] = [order[swap], order[index]];
  }
  const shuffled = order.map((index) => tail[index]);
  const isRotation = Array.from({ length: tail.length }, (_, rotation) =>
    tail.slice(rotation).concat(tail.slice(0, rotation)).join('') === shuffled.join('')).some(Boolean);
  if (shuffled.reduce((sum, bit) => sum + bit, 0) !== tail.reduce((sum, bit) => sum + bit, 0) || isRotation) {
    fail(`registered permutation invalid for profile ${profile}`);
  }
  return shuffled;
}
function modelInput(model, bits, shuffled, symbol) {
  if (symbol < 0) return bits[0];
  if (symbol >= BASE.symbol_count) return 0;
  if (model === 'state_only' || model === 'state_drift') return symbol < BASE.tail_first_symbol ? bits[symbol] : 0.5;
  if (model === 'permuted') return symbol < BASE.tail_first_symbol ? bits[symbol] : shuffled[symbol - BASE.tail_first_symbol];
  return bits[symbol];
}
function makeDriftPhases(seed, profile) {
  const random = lcg((seed + Number(profile) * 10007 + 0x51f15e) >>> 0);
  return BASE.drift_component_period_samples.map(() => random() * 2 * Math.PI);
}
function driftAtRetainedCoordinate(coordinate, phases) {
  let sum = 0;
  for (let index = 0; index < BASE.drift_component_period_samples.length; index++) {
    const period = BASE.drift_component_period_samples[index];
    sum += Math.cos((2 * Math.PI * coordinate) / period + phases[index]);
  }
  return sum / Math.sqrt(BASE.drift_component_period_samples.length / 2);
}
function makeLatent(model, profile, seed, phaseOffset) {
  const bits = frameBits(BASE.symbol_profiles[profile]);
  const shuffled = shuffledTail(bits, profile);
  const startJitter = BASE.timing_start_jitter_retained_samples[seed % BASE.timing_start_jitter_retained_samples.length];
  const periodJitter = BASE.timing_period_fractional_jitter[
    Math.floor(seed / BASE.timing_start_jitter_retained_samples.length) % BASE.timing_period_fractional_jitter.length
  ];
  const actualStartRaw = (BASE.nominal_start_retained_samples + startJitter) * BASE.raw_reads_per_retained_e4 + phaseOffset;
  const actualPeriodRaw = BASE.nominal_period_retained_samples * (1 + periodJitter) * BASE.raw_reads_per_retained_e4;
  const filtered = model === 'ask_filtered' || model === 'mixed';
  const tauRaw = BASE.filtered_tau_symbols * actualPeriodRaw;
  const alpha = filtered ? 1 - Math.exp(-1 / tauRaw) : 1;
  const phases = makeDriftPhases(seed, profile);
  const drifted = model === 'state_drift' || model === 'mixed';
  const e4 = new Float64Array(BASE.retained_sample_count);
  const iqCode = new Float64Array(BASE.retained_sample_count);
  const iqAmplitude = new Float64Array(BASE.retained_sample_count);
  let state = bits[0];
  for (let retained = 0; retained < BASE.retained_sample_count; retained++) {
    const rawStart = retained * BASE.raw_reads_per_retained_e4;
    let e4Sum = 0;
    let iqCodeSum = 0;
    let amplitudeSum = 0;
    const rawEnd = rawStart + BASE.register_reads_averaged;
    const updateEnd = filtered ? rawStart + BASE.raw_reads_per_retained_e4 : rawEnd;
    for (let raw = rawStart; raw < updateEnd; raw++) {
      const symbol = Math.floor((raw - actualStartRaw) / actualPeriodRaw);
      const input = modelInput(model, bits, shuffled, symbol);
      state += alpha * (input - state);
      if (raw >= rawEnd) continue;
      const drift = drifted
        ? BASE.drift_amplitude_over_mark_space * driftAtRetainedCoordinate(raw / BASE.raw_reads_per_retained_e4, phases)
        : 0;
      e4Sum += Math.max(0, Math.floor(BASE.e4_active_baseline
        + BASE.e4_mark_space_gain * state + BASE.e4_mark_space_gain * drift + 0.5));
      const targetLogPower = Math.max(0.05, BASE.cf32_active_log_power_baseline
        + BASE.cf32_mark_space_log_power_gain * state
        + BASE.cf32_mark_space_log_power_gain * drift);
      const amplitude = Math.sqrt(Math.expm1(targetLogPower));
      const realCode = Math.max(-32768, Math.min(32767,
        Math.floor(amplitude * BASE.cf32_estimator_code_scale + 0.5)));
      iqCodeSum += realCode;
      amplitudeSum += amplitude;
    }
    e4[retained] = Math.floor(e4Sum / BASE.register_reads_averaged);
    const meanCode = iqCodeSum / BASE.register_reads_averaged;
    iqCode[retained] = Math.max(-32768, Math.min(32767, meanCode < 0 ? Math.ceil(meanCode) : Math.floor(meanCode)));
    iqAmplitude[retained] = amplitudeSum / BASE.register_reads_averaged;
  }
  return { bits, startJitter, periodJitter, e4, iqCode, iqAmplitude };
}
function normalStream(domain, active, seed, profile) {
  const domainCode = domain === 'e4' ? 17 : 31;
  let state = (seed + Number(profile) * 10007 + domainCode * 1000003 + (active ? 0 : 0x12345)) >>> 0;
  const drawsPerSample = domain === 'e4' ? 1 : 2;
  const sampleCount = BASE.retained_sample_count;
  const normals = new Float64Array(sampleCount * drawsPerSample);
  const stateBytes = Buffer.alloc(normals.length * 12 * 4);
  let byteOffset = 0;
  for (let index = 0; index < normals.length; index++) {
    let total = 0;
    for (let draw = 0; draw < 12; draw++) {
      state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
      stateBytes.writeUInt32LE(state, byteOffset);
      byteOffset += 4;
      total += state / 0x100000000;
    }
    normals[index] = total - 6;
  }
  return { normals, sha256: sha256(stateBytes) };
}
const NOISE_CACHE = new Map();
function getNoise(domain, active, seed, profile) {
  const key = `${domain}|${active ? 1 : 0}|${profile}|${seed}`;
  if (!NOISE_CACHE.has(key)) NOISE_CACHE.set(key, normalStream(domain, active, seed, profile));
  return NOISE_CACHE.get(key);
}
function clampI16(value) { return Math.max(-32768, Math.min(32767, value)); }
function f32(value) { return Math.fround(value); }
function channelSamples(domain, active, latent, sigma, seed, profile) {
  const noise = getNoise(domain, active, seed, profile).normals;
  if (domain === 'e4') {
    return Array.from({ length: BASE.retained_sample_count }, (_, sample) => {
      const signalMean = active ? latent.e4[sample] : BASE.e4_off_baseline;
      const averagedNoise = sigma * BASE.e4_mark_space_gain * noise[sample];
      return Math.max(0, Math.floor(signalMean + averagedNoise + 0.5));
    });
  }
  const baselineAmplitude = Math.sqrt(Math.expm1(active
    ? BASE.cf32_active_log_power_baseline : BASE.cf32_off_log_power_baseline));
  return Array.from({ length: BASE.retained_sample_count }, (_, sample) => {
    const amplitude = active ? latent.iqAmplitude[sample] : baselineAmplitude;
    const meanRealCode = active ? latent.iqCode[sample]
      : clampI16(Math.floor(baselineAmplitude * BASE.cf32_estimator_code_scale + 0.5));
    const componentSigma = sigma * BASE.cf32_complex_noise_fraction * amplitude * BASE.cf32_estimator_code_scale;
    const real = f32((meanRealCode + componentSigma * noise[2 * sample]) / BASE.cf32_estimator_code_scale);
    const imag = f32(componentSigma * noise[2 * sample + 1] / BASE.cf32_estimator_code_scale);
    return Math.log1p(real * real + imag * imag);
  });
}
function apertureMeans(samples, aperture) {
  const prefix = new Float64Array(samples.length + 1);
  for (let index = 0; index < samples.length; index++) prefix[index + 1] = prefix[index] + samples[index];
  const integral = (position) => {
    const integer = Math.floor(position);
    return integer === samples.length ? prefix[integer] : prefix[integer] + (position - integer) * samples[integer];
  };
  return Array.from({ length: BASE.symbol_count }, (_, symbol) => {
    const low = BASE.nominal_start_retained_samples
      + (symbol + (1 - aperture) / 2) * BASE.nominal_period_retained_samples;
    const high = low + aperture * BASE.nominal_period_retained_samples;
    return (integral(high) - integral(low)) / (high - low);
  });
}
function scoreOrder(levels, bits) {
  const groups = [[], []];
  for (const index of BASE.header_training_symbols) groups[bits[index]].push(levels[index]);
  const mean0 = mean(groups[0]);
  const mean1 = mean(groups[1]);
  const gain = mean1 - mean0;
  const tailBits = bits.slice(BASE.tail_first_symbol);
  const tailLevels = levels.slice(BASE.tail_first_symbol);
  const sse = [];
  for (let rotation = 0; rotation < BASE.tail_symbol_count; rotation++) {
    const rotated = tailBits.slice(rotation).concat(tailBits.slice(0, rotation));
    let total = 0;
    for (let index = 0; index < BASE.tail_symbol_count; index++) {
      const error = tailLevels[index] - (mean0 + gain * rotated[index]);
      total += error * error;
    }
    sse.push(total);
  }
  const denominator = BASE.tail_symbol_count * gain * gain;
  const alternatives = sse.slice(1).sort((a, b) => a - b);
  const middle = alternatives.length >> 1;
  const medianAlternative = alternatives[middle];
  const tolerance = BASE.rank_tolerance * Math.max(1, ...sse.map(Math.abs));
  const bestRotation = sse.reduce((best, value, index) => value < sse[best] ? index : best, 0);
  return {
    gain,
    structure_score: denominator > 0 ? (medianAlternative - sse[0]) / denominator : null,
    exact_order_score: denominator > 0 ? (Math.min(...sse.slice(1)) - sse[0]) / denominator : null,
    best_rotation: bestRotation,
    zero_rotation_rank: 1 + sse.slice(1).filter((value) => value < sse[0] - tolerance).length,
  };
}
function rms(values) { return Math.sqrt(mean(values.map((value) => value * value))); }
function scorePair(domain, model, profile, seed, phase, aperture, latent, offSamples) {
  const activeSamples = channelSamples(domain, true, latent, SIGMA, seed, profile);
  const activeScore = scoreOrder(apertureMeans(activeSamples, aperture), latent.bits);
  const offScore = scoreOrder(apertureMeans(offSamples, aperture), latent.bits);
  return {
    domain, model, profile: Number(profile), seed,
    phase_offset_ticks: phase,
    aperture_fraction: aperture,
    noise_stream_key: `${domain}|${Number(profile)}|${seed}`,
    active_exact_order_score: activeScore.exact_order_score,
    off_exact_order_score: offScore.exact_order_score,
  };
}
function holdoutBlock(seed) {
  return Math.floor((seed - CONFIG.holdout_seed_start) / CONFIG.holdout_seeds_per_block) + 1;
}
function rowExceeds(row, thresholds) {
  const thresholdId = `${row.domain}|aperture=${row.aperture_fraction.toFixed(1)}|phase=${row.phase_offset_ticks}`;
  return row.active_exact_order_score > thresholds[thresholdId].threshold;
}
function seedJitter(seed) {
  return {
    start: BASE.timing_start_jitter_retained_samples[seed % 3],
    period: BASE.timing_period_fractional_jitter[Math.floor(seed / 3) % 3],
  };
}
function timingBalance(seedStart, seedCount, blockSize = null) {
  const byBlock = {};
  const blockCount = blockSize ? seedCount / blockSize : 1;
  for (let block = 1; block <= blockCount; block++) {
    const counts = {};
    for (const start of BASE.timing_start_jitter_retained_samples) {
      counts[String(start)] = Object.fromEntries(BASE.timing_period_fractional_jitter.map((period) => [String(period), 0]));
    }
    const first = blockSize ? (block - 1) * blockSize : 0;
    const last = blockSize ? first + blockSize : seedCount;
    for (let offset = first; offset < last; offset++) {
      const jitter = seedJitter(seedStart + offset);
      counts[String(jitter.start)][String(jitter.period)]++;
    }
    byBlock[String(block)] = counts;
  }
  return byBlock;
}
function summarizePhaseRows(rows, threshold) {
  const active = rows.map((row) => row.active_exact_order_score);
  const off = rows.map((row) => row.off_exact_order_score);
  return {
    records: rows.length,
    threshold,
    active_score: describe(active),
    active_threshold_exceedances: rows.filter((row) => row.active_exact_order_score > threshold).length,
    active_threshold_exceedance_fraction: rows.filter((row) => row.active_exact_order_score > threshold).length / rows.length,
    off_score: describe(off),
    off_threshold_exceedances: rows.filter((row) => row.off_exact_order_score > threshold).length,
    reporting_blocks: Array.from({ length: CONFIG.holdout_block_count }, (_, index) => {
      const block = index + 1;
      const selected = rows.filter((row) => holdoutBlock(row.seed) === block);
      const above = selected.filter((row) => row.active_exact_order_score > threshold).length;
      return { block, records: selected.length, active_threshold_exceedances: above,
        active_threshold_exceedance_fraction: above / selected.length,
        active_score_mean: mean(selected.map((row) => row.active_exact_order_score)),
        off_score_mean: mean(selected.map((row) => row.off_exact_order_score)) };
    }),
  };
}
function baselineReference() {
  const freezeBytes = readBytes(PRIOR_FREEZE_REL);
  const resultBytes = readBytes(PRIOR_RESULT_REL);
  const rowsBytes = readBytes(PRIOR_ROWS_REL);
  const result = JSON.parse(resultBytes.toString('utf8'));
  const primary = result.holdout_summaries.filter((row) => row.model === 'ask_direct'
    && row.aperture_fraction === 0.6 && [0, 48].includes(row.raw_window_phase_offset_ticks))
    .map((row) => ({ domain: row.domain, phase_offset_ticks: row.raw_window_phase_offset_ticks,
      records: row.order_score.count, exceedance_fraction: row.order_score.above_null_threshold_fraction }));
  if (primary.length !== 4) fail('prior phase-grid report lacks the registered direct-ASK primary comparison');
  return {
    prior_method_sha256: sha256(readBytes(PRIOR_METHOD_REL)),
    prior_freeze_sha256: sha256(freezeBytes),
    prior_result_sha256: sha256(resultBytes),
    prior_holdout_rows_sha256: sha256(rowsBytes),
    prior_unpaired_ask_direct_60_percent_rates_phase_0_vs_48: primary,
  };
}
function keyOf(row) {
  return `${row.domain}|${row.model}|${row.aperture_fraction}|${row.phase_offset_ticks}`;
}
function computeAnalysis() {
  const calibration = [];
  const calibrationGroups = new Map();
  for (const domain of DOMAINS) for (const aperture of APERTURES) for (const phase of PHASES) {
    calibrationGroups.set(`${domain}|${aperture}|${phase}`, []);
  }
  for (const model of NULL_MODELS) for (const profile of PROFILE_IDS) {
    for (let offset = 0; offset < CONFIG.calibration_seed_count; offset++) {
      const seed = CONFIG.calibration_seed_start + offset;
      const jitter = seedJitter(seed);
      for (const phase of PHASES) {
        const latent = makeLatent(model, profile, seed, phase);
        for (const domain of DOMAINS) {
          const activeSamples = channelSamples(domain, true, latent, SIGMA, seed, profile);
          for (const aperture of APERTURES) {
            const score = scoreOrder(apertureMeans(activeSamples, aperture), latent.bits).exact_order_score;
            if (!Number.isFinite(score)) fail(`invalid calibration score ${domain}/${aperture}/${phase}/${model}/${profile}/${seed}`);
            const row = { domain, aperture_fraction: aperture, phase_offset_ticks: phase,
              model, profile: Number(profile), seed, exact_order_score: score,
              start_jitter_retained_samples: jitter.start, period_fractional_jitter: jitter.period };
            calibration.push(row);
            calibrationGroups.get(`${domain}|${aperture}|${phase}`).push(score);
          }
        }
      }
    }
  }
  const thresholds = {};
  for (const domain of DOMAINS) for (const aperture of APERTURES) for (const phase of PHASES) {
    const id = `${domain}|aperture=${aperture.toFixed(1)}|phase=${phase}`;
    const scores = calibrationGroups.get(`${domain}|${aperture}|${phase}`);
    if (scores.length !== 432) fail(`calibration count mismatch at ${id}: ${scores.length}`);
    thresholds[id] = { threshold_id: id, domain, aperture_fraction: aperture,
      phase_offset_ticks: phase, records: scores.length,
      per_null_model_records: Object.fromEntries(NULL_MODELS.map((model) => [model, 216])),
      rule: CONFIG.threshold_rule,
      threshold: nearestRank(scores, CONFIG.calibration_null_quantile) };
  }

  const holdout = [];
  for (const model of MODELS) for (const profile of PROFILE_IDS) {
    for (let offset = 0; offset < CONFIG.holdout_seed_count; offset++) {
      const seed = CONFIG.holdout_seed_start + offset;
      for (const domain of DOMAINS) {
        const offSamples = channelSamples(domain, false, null, SIGMA, seed, profile);
        for (const phase of PHASES) {
          const latent = makeLatent(model, profile, seed, phase);
          for (const aperture of APERTURES) {
            const row = scorePair(domain, model, profile, seed, phase, aperture, latent, offSamples);
            holdout.push(row);
          }
        }
      }
    }
  }

  const groups = new Map();
  for (const domain of DOMAINS) for (const model of MODELS) for (const aperture of APERTURES) {
    for (const phase of PHASES) groups.set(`${domain}|${model}|${aperture}|${phase}`, []);
  }
  for (const row of holdout) groups.get(keyOf(row)).push(row);
  const commonRandomStreams = [];
  const commonRandomStreamMap = new Map();
  for (const domain of DOMAINS) for (const profile of PROFILE_IDS) {
    for (let offset = 0; offset < CONFIG.holdout_seed_count; offset++) {
      const seed = CONFIG.holdout_seed_start + offset;
      const key = `${domain}|${profile}|${seed}`;
      const active = getNoise(domain, true, seed, profile).sha256;
      const off = getNoise(domain, false, seed, profile).sha256;
      const identity = { domain, profile: Number(profile), seed,
        active_noise_stream_sha256: active, off_noise_stream_sha256: off };
      commonRandomStreams.push(identity);
      commonRandomStreamMap.set(key, identity);
    }
  }
  const summaries = [];
  for (const domain of DOMAINS) for (const model of MODELS) for (const aperture of APERTURES) {
    for (const phase of PHASES) {
      const thresholdId = `${domain}|aperture=${aperture.toFixed(1)}|phase=${phase}`;
      const rows = groups.get(`${domain}|${model}|${aperture}|${phase}`);
      const summary = summarizePhaseRows(rows, thresholds[thresholdId].threshold);
      if (rows.length !== 324 || summary.reporting_blocks.some((block) => block.records !== 54)) {
        fail(`holdout summary allocation mismatch ${domain}/${model}/${aperture}/${phase}`);
      }
      summaries.push({ domain, model, aperture_fraction: aperture, phase_offset_ticks: phase,
        threshold_id: thresholdId, calibration_records: thresholds[thresholdId].records, ...summary });
    }
  }

  const phasePairs = [];
  const primaryContrasts = [];
  for (const domain of DOMAINS) for (const model of MODELS) for (const aperture of APERTURES) {
    const paired = new Map();
    for (const row of holdout) {
      if (row.domain !== domain || row.model !== model || row.aperture_fraction !== aperture) continue;
      const key = `${row.profile}|${row.seed}`;
      if (!paired.has(key)) paired.set(key, new Map());
      paired.get(key).set(row.phase_offset_ticks, row);
    }
    const contrastRows = new Map(PHASES.slice(1).map((phase) => [phase, []]));
    for (const [key, phaseRows] of paired) {
      if (PHASES.some((phase) => !phaseRows.has(phase))) fail(`incomplete paired phases at ${domain}/${model}/${aperture}/${key}`);
      const zero = phaseRows.get(0);
      for (const phase of PHASES.slice(1)) {
        const current = phaseRows.get(phase);
        const noiseKey = `${domain}|${zero.profile}|${zero.seed}`;
        const noiseIdentity = commonRandomStreamMap.get(noiseKey);
        if (!noiseIdentity) fail(`missing common-random identity for ${domain}/${zero.profile}/${zero.seed}`);
        if (current.noise_stream_key !== zero.noise_stream_key || zero.noise_stream_key !== noiseKey) {
          fail(`paired phase rows do not share a common-random identity ${domain}/${zero.profile}/${zero.seed}`);
        }
        contrastRows.get(phase).push({ profile: zero.profile, seed: zero.seed,
          block: holdoutBlock(zero.seed),
          score_difference: current.active_exact_order_score - zero.active_exact_order_score,
          exceedance_difference: Number(rowExceeds(current, thresholds)) - Number(rowExceeds(zero, thresholds)),
          off_score_difference: current.off_exact_order_score - zero.off_exact_order_score,
          off_noise_identical: current.noise_stream_key === zero.noise_stream_key && noiseIdentity.off_noise_stream_sha256.length === 64,
          active_noise_identical: current.noise_stream_key === zero.noise_stream_key && noiseIdentity.active_noise_stream_sha256.length === 64,
        });
      }
    }
    const phase0Rows = [...paired.values()].map((item) => item.get(0));
    const phase48Rows = [...paired.values()].map((item) => item.get(48));
    const threshold0 = thresholds[`${domain}|aperture=${aperture.toFixed(1)}|phase=0`].threshold;
    const threshold48 = thresholds[`${domain}|aperture=${aperture.toFixed(1)}|phase=48`].threshold;
    for (const phase of PHASES.slice(1)) {
      const differences = contrastRows.get(phase);
      if (differences.length !== 324) fail(`paired contrast count mismatch ${domain}/${model}/${aperture}/${phase}`);
      const scoreDiffs = differences.map((row) => row.score_difference);
      const exceedDiffs = differences.map((row) => row.exceedance_difference);
      const offDiffs = differences.map((row) => row.off_score_difference);
      const blocks = Array.from({ length: CONFIG.holdout_block_count }, (_, index) => {
        const block = index + 1;
        const selected = differences.filter((row) => row.block === block);
        return { block, paired_units: selected.length,
          active_score_difference_mean: mean(selected.map((row) => row.score_difference)),
          active_exceedance_difference_mean: mean(selected.map((row) => row.exceedance_difference)),
          off_score_difference_mean: mean(selected.map((row) => row.off_score_difference)),
        };
      });
      const contrast = {
        domain, model, aperture_fraction: aperture,
        phase_offset_ticks: phase,
        paired_units: differences.length,
        active_score_difference_from_phase_zero: describe(scoreDiffs),
        active_exceedance_difference_from_phase_zero: describe(exceedDiffs),
        off_score_difference_from_phase_zero: describe(offDiffs),
        off_score_equal_pairs: offDiffs.filter((value) => value === 0).length,
        identical_active_noise_hash_pairs: differences.filter((row) => row.active_noise_identical).length,
        identical_off_noise_hash_pairs: differences.filter((row) => row.off_noise_identical).length,
        reporting_blocks: blocks,
        primary: model === CONFIG.primary.model && aperture === CONFIG.primary.aperture_fraction && phase === 48,
      };
      phasePairs.push(contrast);
      if (!contrast.primary) continue;
      const thresholdId0 = `${domain}|aperture=0.6|phase=0`;
      const thresholdId48 = `${domain}|aperture=0.6|phase=48`;
      const primary = {
        domain, model, aperture_fraction: aperture,
        paired_units: differences.length,
        phase_0_threshold: thresholds[thresholdId0].threshold,
        phase_48_threshold: thresholds[thresholdId48].threshold,
        phase_0_active_exceedances: phase0Rows.filter((row) => row.active_exact_order_score > threshold0).length,
        phase_0_active_exceedance_fraction: mean(phase0Rows.map((row) => Number(row.active_exact_order_score > threshold0))),
        phase_48_active_exceedances: phase48Rows.filter((row) => row.active_exact_order_score > threshold48).length,
        phase_48_active_exceedance_fraction: mean(phase48Rows.map((row) => Number(row.active_exact_order_score > threshold48))),
        paired_exceedance_difference: describe(exceedDiffs),
        phase_0_active_score: describe(phase0Rows.map((row) => row.active_exact_order_score)),
        phase_48_active_score: describe(phase48Rows.map((row) => row.active_exact_order_score)),
        paired_active_score_difference: describe(scoreDiffs),
        paired_off_score_difference: describe(offDiffs),
        reporting_blocks: blocks,
        classification: 'DESCRIPTIVE_SYNTHETIC_ONLY',
      };
      primaryContrasts.push(primary);
    }
  }

  const offInvariantGroups = new Map();
  for (const row of holdout) {
    const key = `${row.domain}|${row.model}|${row.profile}|${row.seed}|${row.aperture_fraction}`;
    if (!offInvariantGroups.has(key)) offInvariantGroups.set(key, new Map());
    offInvariantGroups.get(key).set(row.phase_offset_ticks, row);
  }
  let offInvariantComparisons = 0;
  for (const [key, phaseRows] of offInvariantGroups) {
    if (PHASES.some((phase) => !phaseRows.has(phase))) fail(`off invariant missing phase ${key}`);
    const first = phaseRows.get(0);
    for (const phase of PHASES.slice(1)) {
      const current = phaseRows.get(phase);
      if (current.off_exact_order_score !== first.off_exact_order_score) {
        fail(`phase-invariant off control changed at ${key}`);
      }
      const [domain, , profile, seed] = key.split('|');
      const identity = commonRandomStreamMap.get(`${domain}|${profile}|${seed}`);
      if (!identity || identity.off_noise_stream_sha256.length !== 64 || identity.active_noise_stream_sha256.length !== 64) {
        fail(`phase-invariant control lacks common-random identity ${key}`);
      }
      if (current.noise_stream_key !== first.noise_stream_key
          || first.noise_stream_key !== `${domain}|${profile}|${seed}`) {
        fail(`phase-invariant rows do not share their common-random identity ${key}`);
      }
      offInvariantComparisons++;
    }
  }
  const balanceCalibration = timingBalance(CONFIG.calibration_seed_start, CONFIG.calibration_seed_count);
  const balanceHoldout = timingBalance(CONFIG.holdout_seed_start, CONFIG.holdout_seed_count, CONFIG.holdout_seeds_per_block);
  if (Object.values(balanceCalibration['1']).some((count) => Object.values(count).some((value) => value !== 8))) {
    fail('calibration timing jitter is not balanced at eight per cell');
  }
  if (Object.values(balanceHoldout).some((block) => Object.values(block).some((count) => Object.values(count).some((value) => value !== 2)))) {
    fail('holdout block timing jitter is not balanced at two per cell');
  }
  if (calibration.length !== 10368 || holdout.length !== 46656 || summaries.length !== 144
      || phasePairs.length !== DOMAINS.length * MODELS.length * APERTURES.length * (PHASES.length - 1)
      || primaryContrasts.length !== DOMAINS.length) {
    fail('paired phase totals differ from the registered design');
  }
  return {
    calibration_scores: calibration,
    calibration_thresholds: thresholds,
    common_random_stream_identities: commonRandomStreams,
    calibration_timing_balance: balanceCalibration,
    holdout_timing_balance_by_block: balanceHoldout,
    holdout_trials: holdout,
    holdout_summaries: summaries,
    phase_pair_diagnostics: phasePairs,
    primary_contrasts: primaryContrasts,
    phase_invariant_off_control: {
      status: offInvariantComparisons === holdout.length / PHASES.length * (PHASES.length - 1) ? 'PASS' : 'FAIL',
      equal_off_score_and_common_random_identity_comparisons: offInvariantComparisons,
      expected_comparisons: (holdout.length / PHASES.length) * (PHASES.length - 1),
    },
  };
}
function priorPhaseReference() { return baselineReference(); }
function run() {
  const { freeze, bytes } = readFreeze();
  const analysis = computeAnalysis();
  return {
    schema: 'sdr8266-e4-paired-phase-result-v1',
    claim_class: 'SYNTHETIC_ONLY',
    status: 'COMPLETED_SYNTHETIC_ONLY',
    physical_operations: 'NONE; no hardware, serial, capture, seed draw, flash, or RF used',
    hardware_accessed: false,
    serial_ports_opened: false,
    radio_emission: false,
    freeze_sha256: sha256(bytes),
    source_identities: freeze.source_identities,
    config: CONFIG,
    prior_unpaired_grid_reference: priorPhaseReference(),
    ...analysis,
    limits: [
      'All phase, signal, jitter, timing, and noise values are synthetic model inputs.',
      'The generated phase offsets do not identify elapsed time, RF sample rate, or physical register meaning.',
      'E4 and CF32-like values are two modeled outputs of the same acquisition loop, not independent physical observations.',
      'Threshold-exceedance fractions describe this generated fixture only; no p-values, physical error rate, sensitivity, power, or frame-recovery claim is made.',
    ],
  };
}
function selfTest() {
  const driftPhaseProbe = makeDriftPhases(50071, '0');
  const expectedDriftPhaseProbe = [5.513966526198358, 5.093743095805745, 2.0094052917502507];
  if (driftPhaseProbe.some((value, index) => Math.abs(value - expectedDriftPhaseProbe[index]) > 1e-15)) {
    fail('paired LCG phase mapping control failed');
  }
  const phaseRamp = [0, 1, 2, 3].map((phase) => {
    let sum = 0;
    for (let raw = phase * 16; raw < phase * 16 + 16; raw++) sum += raw;
    return Math.floor(sum / 16);
  });
  if (JSON.stringify(phaseRamp) !== JSON.stringify([7, 23, 39, 55])) fail('D=16 phase-index arithmetic control failed');
  const seed = CONFIG.holdout_seed_start + 17;
  const latent = PHASES.map((phase) => makeLatent('ask_direct', '0', seed, phase));
  const e4Active = latent.map((value) => channelSamples('e4', true, value, SIGMA, seed, '0'));
  const e4Off = Array.from({ length: PHASES.length }, () => channelSamples('e4', false, null, SIGMA, seed, '0'));
  const e4OffScores = e4Off.map((samples) => scoreOrder(apertureMeans(samples, 0.6), latent[0].bits).exact_order_score);
  if (new Set(e4OffScores).size !== 1) fail('off control must be invariant across phases');
  if (getNoise('e4', true, seed, '0').sha256 !== getNoise('e4', true, seed, '0').sha256) fail('common noise key is unstable');
  if (JSON.stringify(e4Active[0]) === JSON.stringify(e4Active[3])) fail('ASK phase control did not move signal samples');
  const timing = timingBalance(CONFIG.holdout_seed_start, 18, 18);
  if (Object.values(timing['1']).some((row) => Object.values(row).some((value) => value !== 2))) fail('18-seed block jitter control failed');
  return { status: 'PASS', claim_class: 'SYNTHETIC_ONLY', physical_operations: 'NONE',
    controls: { cadence_phase_ramp_floors: phaseRamp, phase_offsets_ticks: PHASES,
      drift_phase_probe: driftPhaseProbe,
      off_scores_identical_across_phases: true, active_signal_moves_across_phases: true,
      common_noise_hash: getNoise('e4', true, seed, '0').sha256,
      holdout_block_jitter_repetitions: 2 } };
}
function writeRun(destination) {
  const output = path.resolve(ROOT, destination ?? 'dist/e4-paired-phase.json');
  fs.mkdirSync(path.dirname(output), { recursive: true });
  const report = run();
  const holdout = report.holdout_trials;
  delete report.holdout_trials;
  const filename = `${path.parse(output).name}.holdout.jsonl`;
  const holdoutPath = path.join(path.dirname(output), filename);
  const holdoutBytes = Buffer.from(`${holdout.map((row) => JSON.stringify(row)).join('\n')}\n`, 'utf8');
  report.holdout_trial_artifact = { format: 'jsonl', filename, rows: holdout.length, sha256: sha256(holdoutBytes) };
  fs.writeFileSync(holdoutPath, holdoutBytes);
  fs.writeFileSync(output, canonicalJson(report));
  return { status: report.status, path: output, holdout_path: holdoutPath,
    holdout_rows: holdout.length, freeze_sha256: report.freeze_sha256,
    primary_contrasts: report.primary_contrasts };
}
function main() {
  const [command, destination] = process.argv.slice(2);
  if (command === 'self-test') { process.stdout.write(canonicalJson(selfTest())); return; }
  if (command === 'freeze') { process.stdout.write(canonicalJson(writeFreeze())); return; }
  if (command === 'run') { process.stdout.write(canonicalJson(writeRun(destination))); return; }
  fail('usage: e4_paired_phase.mjs self-test | freeze | run [result.json]');
}
if (process.argv[1] && path.resolve(fileURLToPath(import.meta.url)) === path.resolve(process.argv[1])) main();
