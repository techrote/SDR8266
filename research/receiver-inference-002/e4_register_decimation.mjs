#!/usr/bin/env node
// Source-bound synthetic replay of D=16 register averaging and stride-four E4 storage.
// Local arithmetic only: this module has no device, serial, network, or RF APIs.

import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const FREEZE_REL = 'research/receiver-inference-002/e4-register-decimation-freeze.json';
const METHOD_REL = 'research/receiver-inference-002/E4-REGISTER-DECIMATION-METHOD.md';
const SCRIPT_REL = 'research/receiver-inference-002/e4_register_decimation.mjs';
const ORACLE_REL = 'research/receiver-inference-002/e4_register_decimation_oracle.py';
const TEST_REL = 'tests/test_e4_register_decimation.py';
const RX_SOURCE_REL = 'specimens/rx/src/main.cpp';
const BASE_METHOD_REL = 'research/receiver-inference-002/E4-OBSERVATION-IDENTIFIABILITY-METHOD.md';
const BASE_SCRIPT_REL = 'research/receiver-inference-002/e4_observation_identifiability.mjs';
const BASE_ORACLE_REL = 'research/receiver-inference-002/e4_observation_identifiability_oracle.py';
const BASE_FREEZE_REL = 'research/receiver-inference-002/e4-observation-identifiability-freeze.json';
const BASE_RESULT_REL = 'research/receiver-inference-002/e4-observation-identifiability-result.json';

export const CONFIG = {
  schema: 'sdr8266-e4-register-decimation-config-v1',
  claim_class: 'SYNTHETIC_ONLY',
  receiver_source_commit: '32cffdfc6fc8f6b584fb8d4da0b845b380837404',
  retained_sample_count: 1024,
  raw_reads_per_iq_est_output: 16,
  e4_iq_est_stride: 4,
  e4_retained_phase: 0,
  raw_reads_per_retained_e4: 64,
  register_reads_averaged: 16,
  e4_sample_count_rule: 'ceil(IQ_EST_output_count / 4)',
  symbol_profiles: {
    '0': '55d301a5f5',
    '1': '55d3023c0c',
    '2': '55d3039646',
  },
  nominal_start_retained_samples: 128,
  nominal_period_retained_samples: 16,
  symbol_count: 40,
  aperture_fraction: 0.6,
  header_training_symbols: Array.from({ length: 14 }, (_, index) => index + 1),
  tail_first_symbol: 16,
  tail_symbol_count: 24,
  rank_tolerance: 1e-12,
  sigma_over_mark_space: 0.25,
  calibration_seed_start: 20000,
  calibration_seed_count: 24,
  holdout_seed_start: 30000,
  holdout_seed_count: 96,
  holdout_block_count: 6,
  null_models: ['state_only', 'state_drift'],
  scored_models: ['state_only', 'state_drift', 'ask_direct', 'ask_filtered', 'mixed', 'permuted'],
  calibration_null_quantile: 0.95,
  filtered_tau_symbols: 0.20,
  drift_component_period_samples: [512, 256, 128],
  drift_amplitude_over_mark_space: 0.45,
  e4_off_baseline: 1000,
  e4_active_baseline: 3000,
  e4_mark_space_gain: 1000,
  cf32_off_log_power_baseline: 1.0,
  cf32_active_log_power_baseline: 2.0,
  cf32_mark_space_log_power_gain: 0.8,
  cf32_complex_noise_fraction: 0.70,
  cf32_estimator_code_scale: 2048,
  timing_start_jitter_retained_samples: [-1, 0, 1],
  timing_period_fractional_jitter: [-0.02, 0, 0.02],
  random_generator: 'fixed 32-bit LCG plus 12-uniform normal approximation; synthetic seeds only',
  residual_noise_model: 'iid Gaussian raw-read noise with standard deviation 4*sigma, analytically averaged so retained sigma matches the base assay',
  quantile_rule: 'nearest rank: sorted[ceil(p*n)-1]',
  threshold_rule: 'per feature, nearest-rank 95th percentile of both null models across all profiles and calibration seeds',
  blocks: 'six reporting blocks of 16 consecutive holdout seeds; no holdout values tune the threshold',
};

const HASH_BOUND_SOURCES = [
  METHOD_REL, SCRIPT_REL, ORACLE_REL, TEST_REL, RX_SOURCE_REL,
  BASE_METHOD_REL, BASE_SCRIPT_REL, BASE_ORACLE_REL, BASE_FREEZE_REL, BASE_RESULT_REL,
];
const MODEL_SET = new Set(CONFIG.scored_models);
const DOMAINS = ['e4', 'cf32_log_power'];
const SIGMA = CONFIG.sigma_over_mark_space;

function fail(message) { throw new Error(message); }
function sha256(bytes) { return crypto.createHash('sha256').update(bytes).digest('hex'); }
function canonicalJson(value) { return JSON.stringify(value, null, 2) + '\n'; }
function readBytes(relative) {
  const absolute = path.resolve(ROOT, ...relative.split('/'));
  if (!absolute.startsWith(ROOT + path.sep)) fail(`source escapes root: ${relative}`);
  return fs.readFileSync(absolute);
}
function sourceIdentities() {
  return HASH_BOUND_SOURCES.map((relative) => ({ path: relative, sha256: sha256(readBytes(relative)) }));
}
function makeFreeze() {
  return {
    schema: 'sdr8266-e4-register-decimation-freeze-v1',
    claim_class: 'SYNTHETIC_ONLY',
    physical_operations: 'NOT_RUN',
    hardware_accessed: false,
    serial_ports_opened: false,
    seed_draw: 'NONE; all integer seeds are fixed synthetic PRNG inputs',
    radio_emission: false,
    config: CONFIG,
    source_identities: sourceIdentities(),
  };
}
function readAndVerifyFreeze() {
  const bytes = readBytes(FREEZE_REL);
  let freeze;
  try { freeze = JSON.parse(bytes.toString('utf8')); } catch (error) { fail(`invalid freeze JSON: ${String(error)}`); }
  if (freeze.schema !== 'sdr8266-e4-register-decimation-freeze-v1'
      || freeze.claim_class !== 'SYNTHETIC_ONLY'
      || JSON.stringify(freeze.config) !== JSON.stringify(CONFIG)) fail('freeze schema or registered configuration changed');
  if (JSON.stringify(freeze.source_identities) !== JSON.stringify(sourceIdentities())) fail('hash-bound source identities changed');
  const sourceText = readBytes(RX_SOURCE_REL).toString('utf8');
  if (!sourceText.includes('if ((index % kE4SampleStride) == 0)')
      || !sourceText.includes('energyGroup / decimation')
      || !sourceText.includes('constexpr uint8_t kE4SampleStride = 4;')) {
    fail('pinned receiver source no longer contains the registered D=16/stride-four acquisition operations');
  }
  return { freeze, bytes };
}

function lcg(seed) {
  let state = seed >>> 0;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return (state + 0.5) / 4294967296;
  };
}
function normalApprox(random) {
  let total = 0;
  for (let index = 0; index < 12; index++) total += random();
  return total - 6;
}
function frameBits(hex) {
  const bytes = Buffer.from(hex, 'hex');
  const result = [];
  for (const byte of bytes) for (let shift = 7; shift >= 0; shift--) result.push((byte >> shift) & 1);
  return result;
}
function mean(values) { return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null; }
function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}
function nearestRank(values, probability) {
  const sorted = [...values].sort((a, b) => a - b);
  if (!sorted.length) fail('cannot take quantile of empty values');
  return sorted[Math.ceil(probability * sorted.length) - 1];
}
function rms(values) { return Math.sqrt(mean(values.map((value) => value * value))); }
function f32(value) {
  const buffer = Buffer.allocUnsafe(4);
  buffer.writeFloatLE(value, 0);
  return buffer.readFloatLE(0);
}
function clampI16(value) { return Math.max(-32768, Math.min(32767, value)); }
function truncTowardZero(value) { return value < 0 ? Math.ceil(value) : Math.floor(value); }

function shuffledTail(bits, profile) {
  const tail = bits.slice(CONFIG.tail_first_symbol);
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
  if (symbol >= CONFIG.symbol_count) return 0;
  if (model === 'state_only' || model === 'state_drift') return symbol < CONFIG.tail_first_symbol ? bits[symbol] : 0.5;
  if (model === 'permuted') return symbol < CONFIG.tail_first_symbol ? bits[symbol] : shuffled[symbol - CONFIG.tail_first_symbol];
  return bits[symbol];
}
function makeDriftPhases(seed, profile) {
  const random = lcg((seed + Number(profile) * 10007 + 0x51f15e) >>> 0);
  return CONFIG.drift_component_period_samples.map(() => random() * 2 * Math.PI);
}
function driftAtRetainedCoordinate(coordinate, phases) {
  let sum = 0;
  for (let index = 0; index < CONFIG.drift_component_period_samples.length; index++) {
    const period = CONFIG.drift_component_period_samples[index];
    sum += Math.cos((2 * Math.PI * coordinate) / period + phases[index]);
  }
  return sum / Math.sqrt(CONFIG.drift_component_period_samples.length / 2);
}

function makeLatentAverages(model, profile, seed) {
  const bits = frameBits(CONFIG.symbol_profiles[profile]);
  const shuffled = shuffledTail(bits, profile);
  const startJitter = CONFIG.timing_start_jitter_retained_samples[seed % CONFIG.timing_start_jitter_retained_samples.length];
  const periodJitter = CONFIG.timing_period_fractional_jitter[
    Math.floor(seed / CONFIG.timing_start_jitter_retained_samples.length) % CONFIG.timing_period_fractional_jitter.length
  ];
  const actualStartRaw = (CONFIG.nominal_start_retained_samples + startJitter) * CONFIG.raw_reads_per_retained_e4;
  const actualPeriodRaw = CONFIG.nominal_period_retained_samples * (1 + periodJitter) * CONFIG.raw_reads_per_retained_e4;
  const filtered = model === 'ask_filtered' || model === 'mixed';
  const tauRaw = CONFIG.filtered_tau_symbols * actualPeriodRaw;
  const alpha = filtered ? 1 - Math.exp(-1 / tauRaw) : 1;
  const phases = makeDriftPhases(seed, profile);
  const drifted = model === 'state_drift' || model === 'mixed';
  const responseAverages = new Float64Array(CONFIG.retained_sample_count);
  const e4ActiveAverages = new Float64Array(CONFIG.retained_sample_count);
  const iqActiveMeanCodes = new Float64Array(CONFIG.retained_sample_count);
  const iqActiveAmplitudeMean = new Float64Array(CONFIG.retained_sample_count);
  let state = bits[0];

  for (let retained = 0; retained < CONFIG.retained_sample_count; retained++) {
    const rawStart = retained * CONFIG.raw_reads_per_retained_e4;
    let responseSum = 0;
    let e4RegisterSum = 0;
    let iqCodeSum = 0;
    let iqAmplitudeSum = 0;
    const rawEnd = rawStart + CONFIG.register_reads_averaged;
    const updateEnd = filtered
      ? rawStart + CONFIG.raw_reads_per_retained_e4
      : rawEnd;
    for (let raw = rawStart; raw < updateEnd; raw++) {
      const symbol = Math.floor((raw - actualStartRaw) / actualPeriodRaw);
      const input = modelInput(model, bits, shuffled, symbol);
      state += alpha * (input - state);
      if (raw >= rawEnd) continue;
      const response = state;
      const drift = drifted
        ? CONFIG.drift_amplitude_over_mark_space * driftAtRetainedCoordinate(raw / CONFIG.raw_reads_per_retained_e4, phases)
        : 0;
      responseSum += response;
      e4RegisterSum += Math.max(0, Math.floor(CONFIG.e4_active_baseline
        + CONFIG.e4_mark_space_gain * response + CONFIG.e4_mark_space_gain * drift + 0.5));

      const targetLogPower = Math.max(0.05, CONFIG.cf32_active_log_power_baseline
        + CONFIG.cf32_mark_space_log_power_gain * response
        + CONFIG.cf32_mark_space_log_power_gain * drift);
      const amplitude = Math.sqrt(Math.expm1(targetLogPower));
      const realCode = clampI16(Math.floor(amplitude * CONFIG.cf32_estimator_code_scale + 0.5));
      iqCodeSum += realCode;
      iqAmplitudeSum += amplitude;
    }
    responseAverages[retained] = responseSum / CONFIG.register_reads_averaged;
    e4ActiveAverages[retained] = Math.floor(e4RegisterSum / CONFIG.register_reads_averaged);
    iqActiveMeanCodes[retained] = clampI16(truncTowardZero(iqCodeSum / CONFIG.register_reads_averaged));
    iqActiveAmplitudeMean[retained] = iqAmplitudeSum / CONFIG.register_reads_averaged;
  }
  return { bits, startJitter, periodJitter, responseAverages, e4ActiveAverages, iqActiveMeanCodes, iqActiveAmplitudeMean };
}

function channelSamples({ domain, active, latent, model, sigma, seed, profile }) {
  const domainCode = domain === 'e4' ? 17 : 31;
  const random = lcg((seed + Number(profile) * 10007 + domainCode * 1000003 + (active ? 0 : 0x12345)) >>> 0);
  if (domain === 'e4') {
    const base = active ? null : CONFIG.e4_off_baseline;
    return Array.from({ length: CONFIG.retained_sample_count }, (_, sample) => {
      const signalMean = active ? latent.e4ActiveAverages[sample] : base;
      const averagedNoise = sigma * CONFIG.e4_mark_space_gain * normalApprox(random);
      return Math.max(0, Math.floor(signalMean + averagedNoise + 0.5));
    });
  }
  const baseLogPower = active ? CONFIG.cf32_active_log_power_baseline : CONFIG.cf32_off_log_power_baseline;
  const baselineAmplitude = Math.sqrt(Math.expm1(baseLogPower));
  return Array.from({ length: CONFIG.retained_sample_count }, (_, sample) => {
    const amplitude = active ? latent.iqActiveAmplitudeMean[sample] : baselineAmplitude;
    const meanRealCode = active
      ? latent.iqActiveMeanCodes[sample]
      : clampI16(Math.floor(baselineAmplitude * CONFIG.cf32_estimator_code_scale + 0.5));
    const componentSigma = sigma * CONFIG.cf32_complex_noise_fraction * amplitude
      * CONFIG.cf32_estimator_code_scale;
    const real = f32((meanRealCode + componentSigma * normalApprox(random)) / CONFIG.cf32_estimator_code_scale);
    const imag = f32(componentSigma * normalApprox(random) / CONFIG.cf32_estimator_code_scale);
    return Math.log1p(real * real + imag * imag);
  });
}

function apertureMeans(samples) {
  const prefix = new Float64Array(samples.length + 1);
  for (let index = 0; index < samples.length; index++) prefix[index + 1] = prefix[index] + samples[index];
  const integral = (position) => {
    const integer = Math.floor(position);
    return integer === samples.length
      ? prefix[integer]
      : prefix[integer] + (position - integer) * samples[integer];
  };
  const start = CONFIG.nominal_start_retained_samples;
  const period = CONFIG.nominal_period_retained_samples;
  const aperture = CONFIG.aperture_fraction;
  return Array.from({ length: CONFIG.symbol_count }, (_, symbol) => {
    const low = start + (symbol + (1 - aperture) / 2) * period;
    const high = low + aperture * period;
    return (integral(high) - integral(low)) / (high - low);
  });
}

function scoreOrder(levels, bits) {
  const groups = [[], []];
  for (const index of CONFIG.header_training_symbols) groups[bits[index]].push(levels[index]);
  const mean0 = mean(groups[0]);
  const mean1 = mean(groups[1]);
  const intercept = mean0;
  const gain = mean1 - mean0;
  const tailBits = bits.slice(CONFIG.tail_first_symbol);
  const tailLevels = levels.slice(CONFIG.tail_first_symbol);
  const sse = [];
  for (let rotation = 0; rotation < CONFIG.tail_symbol_count; rotation++) {
    const rotated = tailBits.slice(rotation).concat(tailBits.slice(0, rotation));
    let total = 0;
    for (let index = 0; index < CONFIG.tail_symbol_count; index++) {
      const error = tailLevels[index] - (intercept + gain * rotated[index]);
      total += error * error;
    }
    sse.push(total);
  }
  const denominator = CONFIG.tail_symbol_count * gain * gain;
  const alternatives = sse.slice(1).sort((a, b) => a - b);
  const middle = alternatives.length >> 1;
  const medianAlternative = alternatives[middle];
  const tolerance = CONFIG.rank_tolerance * Math.max(1, ...sse.map(Math.abs));
  const bestRotation = sse.reduce((best, value, index) => value < sse[best] ? index : best, 0);
  return {
    gain,
    structure_score: denominator > 0 ? (medianAlternative - sse[0]) / denominator : null,
    exact_order_score: denominator > 0 ? (Math.min(...sse.slice(1)) - sse[0]) / denominator : null,
    best_rotation: bestRotation,
    zero_rotation_rank: 1 + sse.slice(1).filter((value) => value < sse[0] - tolerance).length,
  };
}

const latentCache = new Map();
function getLatent(model, profile, seed) {
  const key = `${model}|${profile}|${seed}`;
  if (!latentCache.has(key)) latentCache.set(key, makeLatentAverages(model, profile, seed));
  return latentCache.get(key);
}
function analyzeTrial({ profile, model, sigma, seed, domain }) {
  if (!MODEL_SET.has(model)) fail(`unknown model ${model}`);
  const latent = getLatent(model, profile, seed);
  const active = channelSamples({ domain, active: true, latent, model, sigma, seed, profile });
  const off = channelSamples({ domain, active: false, latent, model, sigma, seed, profile });
  const score = scoreOrder(apertureMeans(active), latent.bits);
  return {
    ...score,
    source_level_rms_ratio: rms(active) / rms(off),
    block: Math.floor((seed - CONFIG.holdout_seed_start) / (CONFIG.holdout_seed_count / CONFIG.holdout_block_count)) + 1,
    start_jitter_retained_samples: latent.startJitter,
    period_fractional_jitter: latent.periodJitter,
  };
}

function nearestQuantile(values, probability) { return nearestRank(values, probability); }
function describe(values) {
  return {
    count: values.length,
    mean: mean(values),
    median: median(values),
    q05_nearest_rank: nearestQuantile(values, 0.05),
    q95_nearest_rank: nearestQuantile(values, 0.95),
    positive_count: values.filter((value) => value > 0).length,
  };
}
function summarize(values, threshold) {
  const above = values.filter((value) => value > threshold).length;
  return { ...describe(values), above_null_threshold_count: above, above_null_threshold_fraction: above / values.length };
}
function baselineReference() {
  const freezeBytes = readBytes(BASE_FREEZE_REL);
  const resultBytes = readBytes(BASE_RESULT_REL);
  const report = JSON.parse(resultBytes.toString('utf8'));
  const rows = report.holdout_summaries
    .filter((row) => row.sigma_over_mark_space === SIGMA)
    .map((row) => ({
      domain: row.domain,
      model: row.model,
      sigma_over_mark_space: SIGMA,
      order_score: row.order_score,
      structure_vs_typical_rotation: row.structure_vs_typical_rotation,
      zero_rotation_best_count: row.zero_rotation_best_count,
      source_level_rms_ratio_median: row.source_level_rms_ratio_median,
    }));
  if (rows.length !== DOMAINS.length * CONFIG.scored_models.length) fail('baseline report lacks the expected 0.25-noise rows');
  return { freeze_sha256: sha256(freezeBytes), result_sha256: sha256(resultBytes), summaries: rows };
}
function computeAnalysis() {
  const calibration = [];
  const thresholds = {};
  for (const domain of DOMAINS) {
    const values = [];
    for (const model of CONFIG.null_models) for (const profile of Object.keys(CONFIG.symbol_profiles)) {
      for (let offset = 0; offset < CONFIG.calibration_seed_count; offset++) {
        const seed = CONFIG.calibration_seed_start + offset;
        const trial = analyzeTrial({ profile, model, sigma: SIGMA, seed, domain });
        if (!Number.isFinite(trial.exact_order_score)) fail(`undefined calibration score: ${domain}/${model}/${profile}/${seed}`);
        const row = { domain, model, profile: Number(profile), seed, exact_order_score: trial.exact_order_score };
        calibration.push(row);
        values.push(trial.exact_order_score);
      }
    }
    thresholds[domain] = {
      rule: CONFIG.threshold_rule,
      null_models: CONFIG.null_models,
      records: values.length,
      threshold: nearestQuantile(values, CONFIG.calibration_null_quantile),
    };
  }

  const holdoutTrials = [];
  const groups = new Map();
  for (const domain of DOMAINS) for (const model of CONFIG.scored_models) {
    groups.set(`${domain}|${model}`, { scores: [], structureScores: [], rmsRatios: [], bestZeroCount: 0, blocks: new Map() });
    for (const profile of Object.keys(CONFIG.symbol_profiles)) for (let offset = 0; offset < CONFIG.holdout_seed_count; offset++) {
      const seed = CONFIG.holdout_seed_start + offset;
      const trial = analyzeTrial({ profile, model, sigma: SIGMA, seed, domain });
      const row = {
        domain, model, profile: Number(profile), seed, sigma_over_mark_space: SIGMA,
        exact_order_score: trial.exact_order_score,
        structure_score: trial.structure_score,
        best_rotation: trial.best_rotation,
        zero_rotation_rank: trial.zero_rotation_rank,
        source_level_rms_ratio: trial.source_level_rms_ratio,
        block: trial.block,
        start_jitter_retained_samples: trial.start_jitter_retained_samples,
        period_fractional_jitter: trial.period_fractional_jitter,
      };
      holdoutTrials.push(row);
      const group = groups.get(`${domain}|${model}`);
      group.scores.push(row.exact_order_score);
      group.structureScores.push(row.structure_score);
      group.rmsRatios.push(row.source_level_rms_ratio);
      if (row.best_rotation === 0) group.bestZeroCount++;
      if (!group.blocks.has(row.block)) group.blocks.set(row.block, []);
      group.blocks.get(row.block).push(row.exact_order_score);
    }
  }

  const summaries = [];
  for (const domain of DOMAINS) for (const model of CONFIG.scored_models) {
    const group = groups.get(`${domain}|${model}`);
    const threshold = thresholds[domain].threshold;
    summaries.push({
      domain,
      sigma_over_mark_space: SIGMA,
      model,
      order_score: summarize(group.scores, threshold),
      structure_vs_typical_rotation: describe(group.structureScores),
      zero_rotation_best_count: group.bestZeroCount,
      source_level_rms_ratio_median: median(group.rmsRatios),
      reporting_blocks: [...group.blocks.entries()].map(([block, scores]) => ({
        block,
        records: scores.length,
        above_null_threshold_count: scores.filter((value) => value > threshold).length,
        above_null_threshold_fraction: scores.filter((value) => value > threshold).length / scores.length,
      })),
    });
  }
  return { calibration_scores: calibration, calibration_thresholds: thresholds, holdout_trials: holdoutTrials, holdout_summaries: summaries };
}

function cadenceAverage(raw, decimation = CONFIG.register_reads_averaged, stride = CONFIG.e4_iq_est_stride, phase = CONFIG.e4_retained_phase) {
  const result = [];
  for (let index = phase; index < Math.ceil(raw.length / decimation); index += stride) {
    const start = index * decimation;
    const group = raw.slice(start, start + decimation);
    if (!group.length) continue;
    result.push(Math.floor(group.reduce((sum, value) => sum + value, 0) / decimation));
  }
  return result;
}
function selfTest() {
  const constant = cadenceAverage(Array.from({ length: 16 * 16 }, () => 1200));
  if (constant.length !== 4 || constant.some((value) => value !== 1200)) fail('constant D=16/stride-four cadence control failed');
  const includedImpulse = Array(64).fill(0); includedImpulse[7] = 16;
  const omittedImpulse = Array(64).fill(0); omittedImpulse[31] = 16;
  if (cadenceAverage(includedImpulse)[0] !== 1 || cadenceAverage(omittedImpulse)[0] !== 0) fail('selected/omitted register-read impulse control failed');
  const boundary = cadenceAverage(Array.from({ length: CONFIG.retained_sample_count * CONFIG.raw_reads_per_retained_e4 }, (_, index) => index % 1000));
  if (boundary.length !== CONFIG.retained_sample_count || boundary[0] !== Math.floor(Array.from({ length: 16 }, (_, index) => index).reduce((a, b) => a + b, 0) / 16)) {
    fail('phase-zero retained count or boundary mapping failed');
  }
  const latent = makeLatentAverages('ask_direct', '0', CONFIG.holdout_seed_start + 1);
  const zeroNoise = (model) => analyzeTrial({ profile: '0', model, sigma: 0, seed: CONFIG.holdout_seed_start + 1, domain: 'e4' });
  const ask = zeroNoise('ask_direct');
  const stateOnly = zeroNoise('state_only');
  const permuted = zeroNoise('permuted');
  if (!(ask.best_rotation === 0 && ask.exact_order_score > 0)) fail('D=16 direct ASK control must select exact scheduled order');
  if (Math.abs(stateOnly.exact_order_score) > 1e-12) fail('constant-tail control acquired payload order');
  if (permuted.best_rotation === 0) fail('wrong-order control selected scheduled order');
  if (latent.responseAverages.length !== CONFIG.retained_sample_count) fail('latent cadence retained-count control failed');
  const repeatedA = zeroNoise('state_drift');
  const repeatedB = zeroNoise('state_drift');
  if (JSON.stringify(repeatedA) !== JSON.stringify(repeatedB)) fail('deterministic seed control failed');
  return {
    status: 'PASS',
    operations: 'NONE; source-bound synthetic arithmetic only',
    controls: {
      constant_mean_retained_count: constant.length,
      selected_impulse_mean: cadenceAverage(includedImpulse)[0],
      omitted_impulse_mean: cadenceAverage(omittedImpulse)[0],
      boundary_retained_count: boundary.length,
      direct_ask: { exact_order_score: ask.exact_order_score, best_rotation: ask.best_rotation },
      state_only: { exact_order_score: stateOnly.exact_order_score },
      permuted: { exact_order_score: permuted.exact_order_score, best_rotation: permuted.best_rotation },
      deterministic_state_drift: true,
    },
  };
}
function run() {
  const { freeze, bytes } = readAndVerifyFreeze();
  const analysis = computeAnalysis();
  return {
    schema: 'sdr8266-e4-register-decimation-result-v1',
    claim_class: 'SYNTHETIC_ONLY',
    status: 'COMPLETED_SYNTHETIC_ONLY',
    physical_operations: 'NONE; no hardware, ports, captures, seed draw, flash, or RF used',
    hardware_accessed: false,
    serial_ports_opened: false,
    radio_emission: false,
    freeze_sha256: sha256(bytes),
    source_identities: freeze.source_identities,
    config: CONFIG,
    baseline_reference: baselineReference(),
    ...analysis,
    limits: [
      'This assay validates only the registered synthetic model and the pinned digital averaging/storage cadence.',
      'No RF sample clock, transfer function, register semantics, noise level, or physical CF32/IQ interpretation is calibrated.',
      'The averaged-noise residual is an analytic iid-Gaussian approximation, not a measured hardware-noise model.',
      'Detection fractions are generated-case fractions, not physical sensitivity, error probabilities, p-values, or calibrated confidence.',
      'E4 and CF32 remain outputs of the same physical acquisition loop; this assay creates no independent receiver evidence.',
    ],
  };
}
function writeFreeze() {
  const freeze = makeFreeze();
  fs.writeFileSync(path.join(ROOT, FREEZE_REL), canonicalJson(freeze));
  return { status: 'FROZEN', path: FREEZE_REL, sha256: sha256(readBytes(FREEZE_REL)), source_count: freeze.source_identities.length };
}
function main() {
  const [command, destination] = process.argv.slice(2);
  if (command === 'self-test') { process.stdout.write(canonicalJson(selfTest())); return; }
  if (command === 'freeze') { process.stdout.write(canonicalJson(writeFreeze())); return; }
  if (command === 'run') {
    const output = destination ? path.resolve(destination) : path.join(ROOT, 'dist/e4-register-decimation.json');
    fs.mkdirSync(path.dirname(output), { recursive: true });
    const report = run();
    const holdoutTrials = report.holdout_trials;
    delete report.holdout_trials;
    const holdoutFilename = `${path.parse(output).name}.holdout.jsonl`;
    const holdoutPath = path.join(path.dirname(output), holdoutFilename);
    const holdoutBytes = Buffer.from(`${holdoutTrials.map((row) => JSON.stringify(row)).join('\n')}\n`, 'utf8');
    report.holdout_trial_artifact = {
      format: 'jsonl',
      filename: holdoutFilename,
      rows: holdoutTrials.length,
      sha256: sha256(holdoutBytes),
    };
    fs.writeFileSync(holdoutPath, holdoutBytes);
    fs.writeFileSync(output, canonicalJson(report));
    process.stdout.write(canonicalJson({ status: report.status, path: output, holdout_path: holdoutPath, holdout_rows: holdoutTrials.length, freeze_sha256: report.freeze_sha256 }));
    return;
  }
  fail('usage: e4_register_decimation.mjs self-test | freeze | run [output.json]');
}
if (process.argv[1] && path.resolve(fileURLToPath(import.meta.url)) === path.resolve(process.argv[1])) main();
