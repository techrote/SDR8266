import { bits, crc8, HEADER, mean, pearson, preambleReceiver } from '../../tools/research_estimator_dsp.mjs';

export const AFFINE_METHOD = Object.freeze({
  algorithm: 'e4-affine-header-only-v1',
  aperture: 0.6,
  minimumTrainingCorrelation: 0.65,
  maximumHeaderErrors: 1,
  nominalSymbolDurationSeconds: 0.03,
  nominalPeriodSteps: 61,
  nominalPeriodRange: [0.97, 1.03],
  affineEndDriftSymbols: Array.from({ length: 21 }, (_, i) => (i - 10) / 20),
  frameSymbols: 40,
  trainingSymbols: 16,
  tailSymbols: 24,
  scoreTieTolerance: 1e-12,
});

const HEADER_BITS = bits(HEADER);
const DRIFT_DENOMINATOR = (AFFINE_METHOD.frameSymbols * (AFFINE_METHOD.frameSymbols - 1)) / 2;

function compareTie(a, b) {
  const keysA = [Math.abs(a.endDriftSymbols), Math.abs(a.factor - 1), a.factor, a.start, a.endDriftSymbols];
  const keysB = [Math.abs(b.endDriftSymbols), Math.abs(b.factor - 1), b.factor, b.start, b.endDriftSymbols];
  for (let i = 0; i < keysA.length; i++) {
    if (keysA[i] < keysB[i]) return -1;
    if (keysA[i] > keysB[i]) return 1;
  }
  return 0;
}

export function preambleAffineReceiver(envelope, sampleRateHz) {
  const x = Array.from(envelope);
  if (x.length < 64 || !x.every(Number.isFinite) || !Number.isFinite(sampleRateHz) || sampleRateHz <= 0) {
    throw new Error('invalid receiver samples/rate');
  }

  const prefix = new Float64Array(x.length + 1);
  for (let i = 0; i < x.length; i++) prefix[i + 1] = prefix[i] + x[i];
  const integral = (t) => {
    if (t < 0 || t > x.length) throw new Error('affine aperture outside capture');
    const i = Math.floor(t);
    return prefix[i] + (i < x.length ? (t - i) * x[i] : 0);
  };
  const apertureValue = (start, p0, dP, k) => {
    const period = p0 + k * dP;
    const centre = start + (k + 0.5) * p0 + (k * k / 2) * dP;
    const half = (AFFINE_METHOD.aperture * period) / 2;
    const lo = centre - half;
    const hi = centre + half;
    return (integral(hi) - integral(lo)) / (hi - lo);
  };

  const nominalPeriod = sampleRateHz * AFFINE_METHOD.nominalSymbolDurationSeconds;
  let selected = null;
  let candidates = 0;
  for (let periodIndex = 0; periodIndex < AFFINE_METHOD.nominalPeriodSteps; periodIndex++) {
    const factor = AFFINE_METHOD.nominalPeriodRange[0]
      + (AFFINE_METHOD.nominalPeriodRange[1] - AFFINE_METHOD.nominalPeriodRange[0])
        * periodIndex / (AFFINE_METHOD.nominalPeriodSteps - 1);
    const p0 = nominalPeriod * factor;
    for (const endDriftSymbols of AFFINE_METHOD.affineEndDriftSymbols) {
      const dP = (endDriftSymbols * p0) / DRIFT_DENOMINATOR;
      const frameSpan = AFFINE_METHOD.frameSymbols * p0 + DRIFT_DENOMINATOR * dP;
      const lastStart = Math.floor(x.length - frameSpan);
      for (let start = 0; start <= lastStart; start++) {
        const levels = new Array(AFFINE_METHOD.trainingSymbols);
        for (let k = 0; k < AFFINE_METHOD.trainingSymbols; k++) {
          levels[k] = apertureValue(start, p0, dP, k);
        }
        const score = pearson(levels, HEADER_BITS);
        candidates++;
        const trial = { start, p0, dP, factor, endDriftSymbols, score, levels };
        if (!selected
          || score > selected.score + AFFINE_METHOD.scoreTieTolerance
          || (Math.abs(score - selected.score) <= AFFINE_METHOD.scoreTieTolerance
            && compareTie(trial, selected) < 0)) {
          selected = trial;
        }
      }
    }
  }

  if (!selected) {
    return {
      algorithm: AFFINE_METHOD.algorithm,
      result: 'NO_FULL_FRAME_WINDOW',
      candidates,
      sample_count: x.length,
      sample_rate_hz_reported: sampleRateHz,
    };
  }

  const high = mean(selected.levels.filter((_, k) => HEADER_BITS[k] === 1));
  const low = mean(selected.levels.filter((_, k) => HEADER_BITS[k] === 0));
  const threshold = (high + low) / 2;
  const frameLevels = Array.from({ length: AFFINE_METHOD.frameSymbols }, (_, k) =>
    apertureValue(selected.start, selected.p0, selected.dP, k));
  const decisions = frameLevels.map((v) => (v > threshold ? 1 : 0));
  const headerErrors = decisions.slice(0, AFFINE_METHOD.trainingSymbols)
    .reduce((sum, bit, k) => sum + Number(bit !== HEADER_BITS[k]), 0);
  const bytes = Array.from({ length: 5 }, (_, k) =>
    decisions.slice(k * 8, k * 8 + 8).reduce((value, bit) => (value << 1) | bit, 0));
  const headerAccepted = selected.score >= AFFINE_METHOD.minimumTrainingCorrelation
    && headerErrors <= AFFINE_METHOD.maximumHeaderErrors
    && high > low;
  const crcValid = crc8([HEADER[1], bytes[2], bytes[3]]) === bytes[4];

  return {
    algorithm: AFFINE_METHOD.algorithm,
    result: headerAccepted ? (crcValid ? 'CRC_VALID' : 'CRC_FAIL') : 'HEADER_REJECT',
    sample_count: x.length,
    sample_rate_hz_reported: sampleRateHz,
    candidates,
    frame_start_sample: selected.start,
    period_start_samples: selected.p0,
    period_factor_from_reported_nominal: selected.factor,
    drift_per_symbol_samples: selected.dP,
    end_drift_symbols_at_frame_boundary: selected.endDriftSymbols,
    end_drift_samples_at_frame_boundary: DRIFT_DENOMINATOR * selected.dP,
    training_correlation: selected.score,
    header_errors: headerErrors,
    header_accepted: headerAccepted,
    threshold_from_training: threshold,
    training_mark_minus_space: high - low,
    decoded_hex: bytes.map((v) => v.toString(16).padStart(2, '0')).join(''),
    tail_hex: bytes.slice(2).map((v) => v.toString(16).padStart(2, '0')).join(''),
    crc_valid_after_single_lock: headerAccepted && crcValid,
  };
}

export function countPerRecordRescues(transitions) {
  return transitions.filter(({ baseline, candidate }) => candidate && !baseline).length;
}

export function syntheticCapture({ sampleRateHz, p0, endDriftSymbols, start, frameBytes, offset = 100, gain = 3 }) {
  const frameBits = bits(frameBytes);
  const dP = (endDriftSymbols * p0) / DRIFT_DENOMINATOR;
  const count = Math.ceil(start + AFFINE_METHOD.frameSymbols * p0 + DRIFT_DENOMINATOR * dP + 24);
  const boundaries = Array.from({ length: AFFINE_METHOD.frameSymbols + 1 }, (_, k) =>
    start + k * p0 + (k * (k - 1) / 2) * dP);
  return Array.from({ length: count }, (_, i) => {
    let symbol = -1;
    for (let k = 0; k < frameBits.length; k++) {
      if (i >= boundaries[k] && i < boundaries[k + 1]) {
        symbol = k;
        break;
      }
    }
    let level = symbol < 0 ? 0.1 : frameBits[symbol];
    for (let edge = 1; edge < frameBits.length; edge++) {
      const width = 0.4 * (p0 + (edge - 1) * dP);
      const from = boundaries[edge] - width / 2;
      const to = boundaries[edge] + width / 2;
      if (i >= from && i <= to) {
        const fraction = (i - from) / width;
        level = frameBits[edge - 1] + fraction * (frameBits[edge] - frameBits[edge - 1]);
        break;
      }
    }
    return offset + gain * level;
  });
}

export function selfTestAffine() {
  let checks = 0;
  const check = (condition, message) => {
    checks++;
    if (!condition) throw new Error(message);
  };
  const frame = [0x55, 0xd3, 0x01, 0xa5, 0xf5];
  const fs = 1000;
  const p0 = fs * AFFINE_METHOD.nominalSymbolDurationSeconds * 1.005;
  const input = syntheticCapture({ sampleRateHz: fs, p0, endDriftSymbols: 0.5, start: 35, frameBytes: frame });
  const decoded = preambleAffineReceiver(input, fs);
  check(decoded.header_accepted, 'affine synthetic header accepted');
  check(Math.abs(decoded.end_drift_symbols_at_frame_boundary) <= 0.5, 'selected drift respects frozen bound');
  check(decoded.tail_hex === '01a5f5' && decoded.crc_valid_after_single_lock, 'affine synthetic blind tail/CRC');

  const transformed = preambleAffineReceiver(input.map((v) => 2.5 * v + 700), fs);
  check(transformed.header_accepted && transformed.tail_hex === decoded.tail_hex,
    'positive gain and DC shift preserve the decoded tail');

  const constant = syntheticCapture({ sampleRateHz: fs, p0, endDriftSymbols: 0, start: 35, frameBytes: frame });
  const fixed = preambleReceiver(constant, fs);
  const affineConstant = preambleAffineReceiver(constant, fs);
  check(affineConstant.tail_hex === fixed.tail_hex && affineConstant.crc_valid_after_single_lock,
    'constant-clock synthetic tail remains recoverable');

  const flat = preambleAffineReceiver(Array(512).fill(42), fs);
  check(!flat.header_accepted && !flat.crc_valid_after_single_lock, 'flat input rejected');

  const noFrame = preambleAffineReceiver(Array(64).fill(0).map((_, i) => i % 7), fs);
  check(noFrame.result === 'NO_FULL_FRAME_WINDOW', 'short capture abstains without a complete frame window');

  check(AFFINE_METHOD.affineEndDriftSymbols.length === 21, 'frozen 21-point drift grid');
  check(AFFINE_METHOD.affineEndDriftSymbols[0] === -0.5
    && AFFINE_METHOD.affineEndDriftSymbols.at(-1) === 0.5, 'drift boundary is half a symbol');
  check(countPerRecordRescues([
    { baseline: true, candidate: false },
    { baseline: false, candidate: true },
  ]) === 1, 'per-record rescue survives equal aggregate counts with one loss and one gain');
  return { status: 'PASS', checks };
}
