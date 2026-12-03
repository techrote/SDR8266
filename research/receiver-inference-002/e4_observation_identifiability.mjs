#!/usr/bin/env node
// Frozen synthetic stress assay for E4 order-specificity observables.
// This module performs local arithmetic only; it has no device or network APIs.

import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const FREEZE_REL = 'research/receiver-inference-002/e4-observation-identifiability-freeze.json';
const METHOD_REL = 'research/receiver-inference-002/E4-OBSERVATION-IDENTIFIABILITY-METHOD.md';
const SCRIPT_REL = 'research/receiver-inference-002/e4_observation_identifiability.mjs';
const ORACLE_REL = 'research/receiver-inference-002/e4_observation_identifiability_oracle.py';
const TEST_REL = 'tests/test_e4_observation_identifiability.py';
const PRIOR_METHOD_REL = 'research/receiver-inference-002/E4-ORDER-SPECIFICITY-METHOD.md';
const PRIOR_SCRIPT_REL = 'research/receiver-inference-002/e4_order_specificity.mjs';

export const CONFIG = {
  schema: 'sdr8266-e4-observation-identifiability-config-v1',
  claim_class: 'SYNTHETIC_ONLY',
  profiles: {
    '0': '55d301a5f5',
    '1': '55d3023c0c',
    '2': '55d3039646',
  },
  sample_count: 1024,
  nominal_start_sample: 128,
  nominal_period_samples: 16,
  symbol_count: 40,
  aperture_fraction: 0.6,
  header_training_symbols: Array.from({ length: 14 }, (_, index) => index + 1),
  tail_first_symbol: 16,
  tail_symbol_count: 24,
  rank_tolerance: 1e-12,
  noise_sigma_over_mark_space: [0.10, 0.25, 0.50],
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
  timing_start_jitter_samples: [-1, 0, 1],
  timing_period_fractional_jitter: [-0.02, 0, 0.02],
  random_generator: 'fixed 32-bit LCG plus 12-uniform normal approximation; synthetic seeds only',
  quantile_rule: 'nearest rank: sorted[ceil(p*n)-1]',
  threshold_rule: 'per domain and noise level, nearest-rank 95th percentile of both null models across all profiles and calibration seeds',
  blocks: 'six reporting blocks of 16 consecutive holdout seeds; no block values tune the threshold',
};

const HASH_BOUND_SOURCES = [METHOD_REL, SCRIPT_REL, ORACLE_REL, TEST_REL, PRIOR_METHOD_REL, PRIOR_SCRIPT_REL];
const MODEL_SET = new Set(CONFIG.scored_models);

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
    schema: 'sdr8266-e4-observation-identifiability-freeze-v1',
    claim_class: 'SYNTHETIC_ONLY',
    question: 'Which fixed E4/CF32-log-power tail-order scores separate bit-following payload response from source-state-only and smooth-state observations under deterministic bounded synthetic conditions?',
    physical_operations: 'NOT_RUN',
    hardware_accessed: false,
    serial_ports_opened: false,
    seed_draw: 'NONE; the integer seeds are fixed synthetic PRNG inputs, not physical randomization receipts',
    radio_emission: false,
    config: CONFIG,
    source_identities: sourceIdentities(),
  };
}
function readAndVerifyFreeze() {
  const bytes = readBytes(FREEZE_REL);
  let freeze;
  try { freeze = JSON.parse(bytes.toString('utf8')); } catch (error) { fail(`invalid freeze JSON: ${String(error)}`); }
  if (freeze.schema !== 'sdr8266-e4-observation-identifiability-freeze-v1'
      || freeze.claim_class !== 'SYNTHETIC_ONLY'
      || JSON.stringify(freeze.config) !== JSON.stringify(CONFIG)) fail('freeze schema or registered configuration changed');
  const current = sourceIdentities();
  if (JSON.stringify(freeze.source_identities) !== JSON.stringify(current)) fail('hash-bound source identities changed');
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

function makeDrift(seed, profile) {
  const random = lcg((seed + Number(profile) * 10007 + 0x51f15e) >>> 0);
  const phases = CONFIG.drift_component_period_samples.map(() => random() * 2 * Math.PI);
  return Array.from({ length: CONFIG.sample_count }, (_, sample) => {
    const sum = CONFIG.drift_component_period_samples.reduce((total, period, index) =>
      total + Math.cos((2 * Math.PI * sample) / period + phases[index]), 0);
    return sum / Math.sqrt(CONFIG.drift_component_period_samples.length / 2);
  });
}

function modelInput(model, bits, shuffled, symbol) {
  if (symbol < 0) return bits[0];
  if (symbol >= CONFIG.symbol_count) return 0;
  if (model === 'state_only' || model === 'state_drift') return symbol < CONFIG.tail_first_symbol ? bits[symbol] : 0.5;
  if (model === 'permuted') return symbol < CONFIG.tail_first_symbol ? bits[symbol] : shuffled[symbol - CONFIG.tail_first_symbol];
  return bits[symbol];
}

function latentResponse(model, bits, shuffled, seed) {
  const startJitter = CONFIG.timing_start_jitter_samples[seed % CONFIG.timing_start_jitter_samples.length];
  const periodJitter = CONFIG.timing_period_fractional_jitter[Math.floor(seed / CONFIG.timing_start_jitter_samples.length) % CONFIG.timing_period_fractional_jitter.length];
  const actualStart = CONFIG.nominal_start_sample + startJitter;
  const actualPeriod = CONFIG.nominal_period_samples * (1 + periodJitter);
  const filtered = model === 'ask_filtered' || model === 'mixed';
  const tau = CONFIG.filtered_tau_symbols * actualPeriod;
  const alpha = filtered ? 1 - Math.exp(-1 / tau) : 1;
  let state = bits[0];
  const response = [];
  for (let sample = 0; sample < CONFIG.sample_count; sample++) {
    const symbol = Math.floor((sample - actualStart) / actualPeriod);
    const input = modelInput(model, bits, shuffled, symbol);
    state += alpha * (input - state);
    response.push(state);
  }
  return { response, actualStart, actualPeriod, startJitter, periodJitter };
}

function channelSamples({ domain, active, model, response, drift, sigma, seed, profile }) {
  const domainCode = domain === 'e4' ? 17 : 31;
  const random = lcg((seed + Number(profile) * 10007 + domainCode * 1000003 + (active ? 0 : 0x12345)) >>> 0);
  const drifted = active && (model === 'state_drift' || model === 'mixed');
  if (domain === 'e4') {
    const base = active ? CONFIG.e4_active_baseline : CONFIG.e4_off_baseline;
    return Array.from({ length: CONFIG.sample_count }, (_, sample) => {
      const signal = active ? CONFIG.e4_mark_space_gain * response[sample] : 0;
      const nuisance = drifted
        ? CONFIG.drift_amplitude_over_mark_space * CONFIG.e4_mark_space_gain * drift[sample]
        : 0;
      const noise = sigma * CONFIG.e4_mark_space_gain * normalApprox(random);
      return Math.floor(base + signal + nuisance + noise + 0.5);
    });
  }
  const base = active ? CONFIG.cf32_active_log_power_baseline : CONFIG.cf32_off_log_power_baseline;
  return Array.from({ length: CONFIG.sample_count }, (_, sample) => {
    const signal = active ? CONFIG.cf32_mark_space_log_power_gain * response[sample] : 0;
    const nuisance = drifted
      ? CONFIG.drift_amplitude_over_mark_space * CONFIG.cf32_mark_space_log_power_gain * drift[sample]
      : 0;
    const targetLogPower = Math.max(0.05, base + signal + nuisance);
    const amplitude = Math.sqrt(Math.expm1(targetLogPower));
    const noiseScale = sigma * CONFIG.cf32_complex_noise_fraction;
    const re = f32(amplitude + amplitude * noiseScale * normalApprox(random));
    const im = f32(amplitude * noiseScale * normalApprox(random));
    return Math.log1p(re * re + im * im);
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
  const start = CONFIG.nominal_start_sample;
  const period = CONFIG.nominal_period_samples;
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
  const minAlternative = Math.min(...sse.slice(1));
  const alternatives = sse.slice(1).sort((a, b) => a - b);
  const middle = alternatives.length >> 1;
  const medianAlternative = (alternatives[middle - 1] + alternatives[middle]) / 2;
  const tolerance = CONFIG.rank_tolerance * Math.max(1, ...sse.map(Math.abs));
  const bestRotation = sse.reduce((best, value, index) => value < sse[best] ? index : best, 0);
  return {
    gain,
    structure_score: denominator > 0 ? (medianAlternative - sse[0]) / denominator : null,
    exact_order_score: denominator > 0 ? (minAlternative - sse[0]) / denominator : null,
    best_rotation: bestRotation,
    zero_rotation_rank: 1 + sse.slice(1).filter((value) => value < sse[0] - tolerance).length,
  };
}

function analyzeTrial({ profile, model, sigma, seed, domain }) {
  if (!MODEL_SET.has(model)) fail(`unknown model ${model}`);
  const bits = frameBits(CONFIG.profiles[profile]);
  const shuffled = shuffledTail(bits, profile);
  const { response, startJitter, periodJitter } = latentResponse(model, bits, shuffled, seed);
  const drift = makeDrift(seed, profile);
  const active = channelSamples({ domain, active: true, model, response, drift, sigma, seed, profile });
  const off = channelSamples({ domain, active: false, model, response, drift, sigma, seed, profile });
  const score = scoreOrder(apertureMeans(active), bits);
  return {
    ...score,
    source_level_rms_ratio: rms(active) / rms(off),
    block: Math.floor((seed - CONFIG.holdout_seed_start) / (CONFIG.holdout_seed_count / CONFIG.holdout_block_count)) + 1,
    start_jitter_samples: startJitter,
    period_fractional_jitter: periodJitter,
  };
}

function initGroups() {
  const groups = new Map();
  for (const domain of ['e4', 'cf32_log_power']) for (const sigma of CONFIG.noise_sigma_over_mark_space) {
    for (const model of CONFIG.scored_models) groups.set(`${domain}|${sigma}|${model}`, {
      scores: [], structureScores: [], rmsRatios: [], bestZeroCount: 0, blocks: new Map(),
    });
  }
  return groups;
}

function describeValues(values) {
  return {
    count: values.length,
    mean: mean(values),
    median: median(values),
    q05_nearest_rank: nearestRank(values, 0.05),
    q95_nearest_rank: nearestRank(values, 0.95),
    positive_count: values.filter((value) => value > 0).length,
  };
}

function summarizeValues(values, threshold) {
  const summary = describeValues(values);
  return {
    ...summary,
    above_null_threshold_count: values.filter((value) => value > threshold).length,
    above_null_threshold_fraction: values.filter((value) => value > threshold).length / values.length,
  };
}

function computeAnalysis() {
  const thresholds = {};
  for (const domain of ['e4', 'cf32_log_power']) {
    thresholds[domain] = {};
    for (const sigma of CONFIG.noise_sigma_over_mark_space) {
      const nullScores = [];
      for (const model of CONFIG.null_models) for (const profile of Object.keys(CONFIG.profiles)) {
        for (let offset = 0; offset < CONFIG.calibration_seed_count; offset++) {
          const seed = CONFIG.calibration_seed_start + offset;
          const value = analyzeTrial({ profile, model, sigma, seed, domain }).exact_order_score;
          if (!Number.isFinite(value)) fail(`undefined calibration score: ${domain}/${sigma}/${model}/${profile}/${seed}`);
          nullScores.push(value);
        }
      }
      thresholds[domain][String(sigma)] = {
        rule: CONFIG.threshold_rule,
        null_models: CONFIG.null_models,
        records: nullScores.length,
        threshold: nearestRank(nullScores, CONFIG.calibration_null_quantile),
      };
    }
  }

  const groups = initGroups();
  for (const domain of ['e4', 'cf32_log_power']) for (const sigma of CONFIG.noise_sigma_over_mark_space) {
    for (const model of CONFIG.scored_models) for (const profile of Object.keys(CONFIG.profiles)) {
      for (let offset = 0; offset < CONFIG.holdout_seed_count; offset++) {
        const seed = CONFIG.holdout_seed_start + offset;
        const trial = analyzeTrial({ profile, model, sigma, seed, domain });
        const key = `${domain}|${sigma}|${model}`;
        const group = groups.get(key);
        group.scores.push(trial.exact_order_score);
        group.structureScores.push(trial.structure_score);
        group.rmsRatios.push(trial.source_level_rms_ratio);
        if (trial.best_rotation === 0) group.bestZeroCount++;
        if (!group.blocks.has(trial.block)) group.blocks.set(trial.block, []);
        group.blocks.get(trial.block).push(trial.exact_order_score);
      }
    }
  }

  const summaries = [];
  for (const domain of ['e4', 'cf32_log_power']) for (const sigma of CONFIG.noise_sigma_over_mark_space) {
    const threshold = thresholds[domain][String(sigma)].threshold;
    for (const model of CONFIG.scored_models) {
      const group = groups.get(`${domain}|${sigma}|${model}`);
      summaries.push({
        domain,
        sigma_over_mark_space: sigma,
        model,
        order_score: summarizeValues(group.scores, threshold),
        structure_vs_typical_rotation: describeValues(group.structureScores),
        zero_rotation_best_count: group.bestZeroCount,
        source_level_rms_ratio_median: median(group.rmsRatios),
        reporting_blocks: [...group.blocks.entries()].map(([block, values]) => ({
          block,
          records: values.length,
          above_null_threshold_count: values.filter((value) => value > threshold).length,
          above_null_threshold_fraction: values.filter((value) => value > threshold).length / values.length,
        })),
      });
    }
  }
  return { calibration_thresholds: thresholds, holdout_summaries: summaries };
}

export function selfTest() {
  const bits = frameBits(CONFIG.profiles['0']);
  const zeroNoise = (model) => analyzeTrial({ profile: '0', model, sigma: 0, seed: 30000, domain: 'e4' });
  const stateOnly = zeroNoise('state_only');
  const ask = zeroNoise('ask_direct');
  const shuffled = zeroNoise('permuted');
  if (Math.abs(stateOnly.exact_order_score) > 1e-12) fail('payload-independent constant tail must tie all count-preserving rotations');
  if (ask.best_rotation !== 0 || !(ask.exact_order_score > 0)) fail('direct ASK control must select exact zero rotation');
  if (shuffled.best_rotation === 0) fail('fixed mark-count permutation must not prefer scheduled order');
  if (bits.length !== 40 || stateOnly.source_level_rms_ratio <= 1) fail('synthetic frame or source-state scalar contrast control failed');
  const repeated = zeroNoise('state_drift');
  const repeatedAgain = zeroNoise('state_drift');
  if (JSON.stringify(repeated) !== JSON.stringify(repeatedAgain)) fail('synthetic seed is not deterministic');
  return {
    status: 'PASS',
    operations: 'NONE; synthetic arithmetic only',
    controls: {
      state_only: { exact_order_score: stateOnly.exact_order_score, source_level_rms_ratio: stateOnly.source_level_rms_ratio },
      ask_direct: { exact_order_score: ask.exact_order_score, best_rotation: ask.best_rotation },
      permuted: { exact_order_score: shuffled.exact_order_score, best_rotation: shuffled.best_rotation },
      deterministic_state_drift: true,
    },
  };
}

function run() {
  const { freeze, bytes } = readAndVerifyFreeze();
  const analysis = computeAnalysis();
  return {
    schema: 'sdr8266-e4-observation-identifiability-result-v1',
    claim_class: 'SYNTHETIC_ONLY',
    status: 'COMPLETED_SYNTHETIC_ONLY',
    physical_operations: 'NONE; no hardware, ports, captures, seed draw, flash, or RF used',
    hardware_accessed: false,
    serial_ports_opened: false,
    radio_emission: false,
    freeze_sha256: sha256(bytes),
    source_identities: freeze.source_identities,
    config: CONFIG,
    ...analysis,
    limits: [
      'This assay validates only the registered synthetic observation families and score implementation.',
      'Noise, timing jitter, state drift, scalar gains, and the CF32 log-power path are synthetic parameters, not measured ESP8266 transfer characteristics.',
      'A synthetic detection fraction is not a physical sensitivity, calibrated confidence, p-value, or probability of successful reception.',
      'E4 and CF32 remain outputs of the same receiver acquisition path in the physical corpus; their association is not independent receiver evidence.',
      'The result cannot identify source envelope, AGC, estimator state, analog coupling, or E4 register semantics.',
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
  if (command === 'self-test') {
    process.stdout.write(canonicalJson(selfTest()));
    return;
  }
  if (command === 'freeze') {
    process.stdout.write(canonicalJson(writeFreeze()));
    return;
  }
  if (command === 'run') {
    const report = run();
    const output = destination ? path.resolve(destination) : path.join(ROOT, 'dist/e4-observation-identifiability.json');
    fs.mkdirSync(path.dirname(output), { recursive: true });
    fs.writeFileSync(output, canonicalJson(report));
    process.stdout.write(canonicalJson({ status: report.status, path: output, freeze_sha256: report.freeze_sha256 }));
    return;
  }
  fail('usage: e4_observation_identifiability.mjs self-test | freeze | run [output.json]');
}

if (process.argv[1] && path.resolve(fileURLToPath(import.meta.url)) === path.resolve(process.argv[1])) main();
