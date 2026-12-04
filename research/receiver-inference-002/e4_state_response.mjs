import { bits, crc8, HEADER, mean, pearson } from '../../tools/research_estimator_dsp.mjs';

export const STATE_RESPONSE_METHOD = Object.freeze({
  algorithm: 'e4-one-pole-scalar-header-only-v1',
  aperture: 0.6,
  minimumTrainingCorrelation: 0.65,
  maximumHeaderErrors: 1,
  nominalSymbolDurationSeconds: 0.03,
  nominalPeriodSteps: 61,
  nominalPeriodRange: [0.97, 1.03],
  responseTimeSymbols: Array.from({ length: 11 }, (_, i) => i / 20),
  frameSymbols: 40,
  trainingSymbols: 16,
  tailSymbols: 24,
  scoreTieTolerance: 1e-12,
  responseModel: 'continuous first-order low-pass averaged over each central 60% symbol aperture',
  initialState: 'assume the first known header bit was already the input state before symbol zero',
  selection: 'maximum positive header-only Pearson correlation; ties prefer smaller response time, period nearer nominal, smaller period, earlier integer start',
  inverse: 'after selection, deconvolve each aperture once; threshold normalized latent level at 0.5',
});

const HEADER_BITS = bits(HEADER);
const FRAME_BITS = STATE_RESPONSE_METHOD.frameSymbols;

function compareTie(a, b) {
  const keysA = [a.tauSymbols, Math.abs(a.factor - 1), a.factor, a.start];
  const keysB = [b.tauSymbols, Math.abs(b.factor - 1), b.factor, b.start];
  for (let i = 0; i < keysA.length; i++) {
    if (keysA[i] < keysB[i]) return -1;
    if (keysA[i] > keysB[i]) return 1;
  }
  return 0;
}

function responseCoefficients(tauSymbols) {
  if (tauSymbols === 0) return { aperture: 0, end: 0 };
  return {
    aperture: (tauSymbols / STATE_RESPONSE_METHOD.aperture)
      * (Math.exp(-0.2 / tauSymbols) - Math.exp(-0.8 / tauSymbols)),
    end: Math.exp(-1 / tauSymbols),
  };
}

function expectedResponse(bitsToModel, tauSymbols) {
  const { aperture, end } = responseCoefficients(tauSymbols);
  let state = bitsToModel[0];
  return bitsToModel.map((bit) => {
    const value = bit + aperture * (state - bit);
    state = bit + end * (state - bit);
    return value;
  });
}

function fitOffsetGain(measured, predicted) {
  const predictedMean = mean(predicted);
  const measuredMean = mean(measured);
  let covariance = 0;
  let predictedEnergy = 0;
  for (let i = 0; i < measured.length; i++) {
    const p = predicted[i] - predictedMean;
    covariance += p * (measured[i] - measuredMean);
    predictedEnergy += p * p;
  }
  if (!(predictedEnergy > 0)) return null;
  const gain = covariance / predictedEnergy;
  if (!(gain > 0) || !Number.isFinite(gain)) return null;
  const offset = measuredMean - gain * predictedMean;
  const correlation = pearson(measured, predicted);
  if (!Number.isFinite(offset) || !Number.isFinite(correlation) || correlation <= 0) return null;
  return { offset, gain, correlation };
}

function decodeSelected(measured, fit, tauSymbols) {
  const { aperture, end } = responseCoefficients(tauSymbols);
  const normalized = measured.map((value) => (value - fit.offset) / fit.gain);
  let state = HEADER_BITS[0];
  const decisions = [];
  const deconvolved = [];
  for (const value of normalized) {
    const inputEstimate = (value - aperture * state) / (1 - aperture);
    const bit = inputEstimate > 0.5 ? 1 : 0;
    decisions.push(bit);
    deconvolved.push(inputEstimate);
    state = bit + end * (state - bit);
  }
  const bytes = Array.from({ length: 5 }, (_, i) =>
    decisions.slice(i * 8, i * 8 + 8).reduce((value, bit) => (value << 1) | bit, 0));
  const headerErrors = decisions.slice(0, HEADER_BITS.length)
    .reduce((sum, bit, i) => sum + Number(bit !== HEADER_BITS[i]), 0);
  const headerAccepted = fit.correlation >= STATE_RESPONSE_METHOD.minimumTrainingCorrelation
    && headerErrors <= STATE_RESPONSE_METHOD.maximumHeaderErrors;
  const crcValid = crc8([HEADER[1], bytes[2], bytes[3]]) === bytes[4];
  return {
    header_errors: headerErrors,
    header_accepted: headerAccepted,
    decoded_bytes: bytes,
    decoded_hex: bytes.map((value) => value.toString(16).padStart(2, '0')).join(''),
    tail_hex: bytes.slice(2).map((value) => value.toString(16).padStart(2, '0')).join(''),
    crc_valid_after_single_lock: headerAccepted && crcValid,
    decoded_input_levels: deconvolved,
  };
}

export function preambleStateResponseReceiver(envelope, sampleRateHz) {
  const x = Array.from(envelope);
  if (x.length < 64 || !x.every(Number.isFinite)
      || !Number.isFinite(sampleRateHz) || sampleRateHz <= 0) {
    throw new Error('invalid receiver samples/rate');
  }

  const prefix = new Float64Array(x.length + 1);
  for (let i = 0; i < x.length; i++) prefix[i + 1] = prefix[i] + x[i];
  const integral = (position) => {
    if (position < 0 || position > x.length) throw new Error('state-response aperture outside capture');
    const index = Math.floor(position);
    return prefix[index] + (index < x.length ? (position - index) * x[index] : 0);
  };
  const apertureValue = (start, period, symbol) => {
    const low = start + (symbol + (1 - STATE_RESPONSE_METHOD.aperture) / 2) * period;
    const high = low + STATE_RESPONSE_METHOD.aperture * period;
    return (integral(high) - integral(low)) / (high - low);
  };

  const nominalPeriod = sampleRateHz * STATE_RESPONSE_METHOD.nominalSymbolDurationSeconds;
  let selected = null;
  let candidateCount = 0;
  for (let periodIndex = 0; periodIndex < STATE_RESPONSE_METHOD.nominalPeriodSteps; periodIndex++) {
    const factor = STATE_RESPONSE_METHOD.nominalPeriodRange[0]
      + (STATE_RESPONSE_METHOD.nominalPeriodRange[1] - STATE_RESPONSE_METHOD.nominalPeriodRange[0])
        * periodIndex / (STATE_RESPONSE_METHOD.nominalPeriodSteps - 1);
    const period = nominalPeriod * factor;
    const lastStart = Math.floor(x.length - FRAME_BITS * period);
    for (let start = 0; start <= lastStart; start++) {
      const measured = Array.from({ length: HEADER_BITS.length }, (_, symbol) =>
        apertureValue(start, period, symbol));
      for (const tauSymbols of STATE_RESPONSE_METHOD.responseTimeSymbols) {
        candidateCount++;
        const predicted = expectedResponse(HEADER_BITS, tauSymbols);
        const fit = fitOffsetGain(measured, predicted);
        if (!fit) continue;
        const trial = { start, period, factor, tauSymbols, ...fit };
        if (!selected
          || trial.correlation > selected.correlation + STATE_RESPONSE_METHOD.scoreTieTolerance
          || (Math.abs(trial.correlation - selected.correlation)
            <= STATE_RESPONSE_METHOD.scoreTieTolerance && compareTie(trial, selected) < 0)) {
          selected = trial;
        }
      }
    }
  }

  if (!selected) {
    return {
      algorithm: STATE_RESPONSE_METHOD.algorithm,
      result: 'NO_POSITIVE_HEADER_FIT',
      candidates: candidateCount,
      sample_count: x.length,
      sample_rate_hz_reported: sampleRateHz,
    };
  }

  const frameMeans = Array.from({ length: FRAME_BITS }, (_, symbol) =>
    apertureValue(selected.start, selected.period, symbol));
  const decoded = decodeSelected(frameMeans, selected, selected.tauSymbols);
  return {
    algorithm: STATE_RESPONSE_METHOD.algorithm,
    result: !decoded.header_accepted ? 'HEADER_REJECT'
      : decoded.crc_valid_after_single_lock ? 'CRC_VALID' : 'CRC_FAIL',
    sample_count: x.length,
    sample_rate_hz_reported: sampleRateHz,
    candidates: candidateCount,
    frame_start_sample: selected.start,
    period_samples: selected.period,
    period_factor_from_reported_nominal: selected.factor,
    response_time_symbols: selected.tauSymbols,
    response_aperture_coefficient: responseCoefficients(selected.tauSymbols).aperture,
    response_end_state_coefficient: responseCoefficients(selected.tauSymbols).end,
    training_correlation: selected.correlation,
    fitted_offset: selected.offset,
    fitted_gain: selected.gain,
    header_errors: decoded.header_errors,
    header_accepted: decoded.header_accepted,
    decoded_bytes: decoded.decoded_bytes,
    decoded_hex: decoded.decoded_hex,
    tail_hex: decoded.tail_hex,
    crc_valid_after_single_lock: decoded.crc_valid_after_single_lock,
    _decoded_input_levels: decoded.decoded_input_levels,
  };
}

export function scoreStateResponse(receiver, expectedFrameHex) {
  const expected = expectedFrameHex.toLowerCase();
  const decoded = receiver.decoded_hex?.toLowerCase();
  const expectedTail = expected.slice(4);
  const { _decoded_input_levels, ...publicReceiver } = receiver;
  return {
    ...publicReceiver,
    expected_tail_match: !!receiver.header_accepted
      && receiver.tail_hex?.toLowerCase() === expectedTail,
    exact_frame_match: !!receiver.header_accepted
      && receiver.crc_valid_after_single_lock === true && decoded === expected,
  };
}

export function syntheticOnePoleCapture({
  sampleRateHz, period, tauSymbols, start, frameBytes,
  offset = 100, gain = 3,
}) {
  const frameBits = bits(frameBytes);
  const sampleCount = Math.ceil(start + FRAME_BITS * period + 40);
  const tauSamples = tauSymbols * period;
  const alpha = tauSamples > 0 ? Math.exp(-1 / tauSamples) : 0;
  const values = [];
  let state = frameBits[0];
  for (let sample = 0; sample < sampleCount; sample++) {
    const relative = sample - start;
    const symbol = relative < 0 ? -1 : Math.floor(relative / period);
    const input = symbol >= 0 && symbol < frameBits.length ? frameBits[symbol] : frameBits[0];
    state = input + alpha * (state - input);
    values.push(offset + gain * state);
  }
  return values;
}

export function selfTestStateResponse() {
  const checks = [];
  const check = (condition, message) => {
    checks.push(message);
    if (!condition) throw new Error(message);
  };
  const frame = [0x55, 0xd3, 0x01, 0xa5, 0xf5];
  const sampleRateHz = 1000;
  const nominalPeriod = sampleRateHz * STATE_RESPONSE_METHOD.nominalSymbolDurationSeconds;
  const truePeriod = nominalPeriod * 1.01;
  const input = syntheticOnePoleCapture({
    sampleRateHz, period: truePeriod, tauSymbols: 0.25, start: 35,
    frameBytes: frame,
  });
  const decoded = preambleStateResponseReceiver(input, sampleRateHz);
  check(decoded.header_accepted, 'one-pole synthetic header accepted');
  check(decoded.tail_hex === '01a5f5' && decoded.crc_valid_after_single_lock,
    'one-pole synthetic frame recovered after header-selected deconvolution');
  const transformed = preambleStateResponseReceiver(input.map((value) => 2.5 * value + 700), sampleRateHz);
  check(transformed.header_accepted && transformed.decoded_hex === decoded.decoded_hex,
    'positive affine scale/offset preserves state-response decisions');
  const scored = scoreStateResponse(decoded, '55d301a5f5');
  check(scored.exact_frame_match && scored.expected_tail_match,
    'expected-frame scoring follows the frozen header-only lock');
  const flat = preambleStateResponseReceiver(Array(512).fill(42), sampleRateHz);
  check(flat.result === 'NO_POSITIVE_HEADER_FIT', 'flat scalar input has no positive header fit');
  check(STATE_RESPONSE_METHOD.responseTimeSymbols.length === 11
    && STATE_RESPONSE_METHOD.responseTimeSymbols[0] === 0
    && STATE_RESPONSE_METHOD.responseTimeSymbols.at(-1) === 0.5,
  'frozen response-time grid has eleven points from zero to one-half symbol');
  check(STATE_RESPONSE_METHOD.nominalPeriodSteps === 61
    && STATE_RESPONSE_METHOD.nominalPeriodRange[0] === 0.97
    && STATE_RESPONSE_METHOD.nominalPeriodRange[1] === 1.03,
  'frozen clock grid contains 61 periods over plus/minus three percent');
  return { status: 'PASS', checks: checks.length, messages: checks };
}
