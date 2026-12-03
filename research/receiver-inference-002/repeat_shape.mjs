const BLOCKS = [1, 2, 3];
const PROFILES = [0, 1, 2];
const ROLE_SET = new Set(['active', 'off']);
const TAIL_LENGTH = 24;

function mean(values) {
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function median(values) {
  if (values.length === 0) return null;
  const sorted = values.slice().sort((a, b) => a - b);
  const middle = sorted.length >> 1;
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function pearson(left, right) {
  if (left.length !== right.length || left.length < 2) return null;
  const leftMean = mean(left);
  const rightMean = mean(right);
  let leftEnergy = 0;
  let rightEnergy = 0;
  let crossEnergy = 0;
  for (let index = 0; index < left.length; index++) {
    const a = left[index] - leftMean;
    const b = right[index] - rightMean;
    leftEnergy += a * a;
    rightEnergy += b * b;
    crossEnergy += a * b;
  }
  const denominator = Math.sqrt(leftEnergy * rightEnergy);
  return denominator > 0 ? Math.max(-1, Math.min(1, crossEnergy / denominator)) : null;
}

export function normalizePayloadTail(levels, threshold, markMinusSpace) {
  if (!Array.isArray(levels) || levels.length !== 40 || !levels.every(Number.isFinite)) {
    throw new Error('expected 40 finite header-fitted symbol-aperture levels');
  }
  if (!Number.isFinite(threshold) || !Number.isFinite(markMinusSpace) || markMinusSpace === 0) {
    throw new Error('invalid header-derived threshold or mark/space span');
  }
  const tail = levels.slice(16).map((value) => (value - threshold) / markMinusSpace);
  if (!tail.every(Number.isFinite)) throw new Error('header-normalized payload tail is non-finite');
  return tail;
}

function template(records, heldOutBlock, profile) {
  const training = records.filter((record) => record.block !== heldOutBlock
    && record.profile === profile && record.role === 'active');
  if (training.length !== 2) throw new Error(`expected two training active records for profile ${profile}`);
  return Array.from({ length: TAIL_LENGTH }, (_, index) =>
    (training[0].tail[index] + training[1].tail[index]) / 2);
}

function validateRecords(records) {
  if (!Array.isArray(records) || records.length !== 18) {
    throw new Error('expected exactly 18 normalized records');
  }
  const byKey = new Map();
  for (const [index, record] of records.entries()) {
    if (!record || typeof record !== 'object'
      || !BLOCKS.includes(record.block) || !PROFILES.includes(record.profile)
      || !ROLE_SET.has(record.role)) {
      throw new Error(`invalid record identity at index ${index}`);
    }
    if (!Array.isArray(record.tail) || record.tail.length !== TAIL_LENGTH
      || !record.tail.every(Number.isFinite)) {
      throw new Error(`invalid normalized tail at block ${record.block}, profile ${record.profile}, role ${record.role}`);
    }
    const key = `${record.block}:${record.profile}:${record.role}`;
    if (byKey.has(key)) throw new Error(`duplicate record identity: ${key}`);
    byKey.set(key, record);
  }
  for (const block of BLOCKS) {
    for (const profile of PROFILES) {
      for (const role of ROLE_SET) {
        if (!byKey.has(`${block}:${profile}:${role}`)) {
          throw new Error(`missing matched record: block ${block}, profile ${profile}, role ${role}`);
        }
      }
    }
  }
  return byKey;
}

function scoreSummary(rows, field) {
  const values = rows.map((row) => row[field]).filter(Number.isFinite);
  return { valid_folds: values.length, median: median(values) };
}

export function analyzeRepeatedShape(records) {
  const byKey = validateRecords(records);
  const folds = [];
  for (const block of BLOCKS) {
    const active = (profile) => byKey.get(`${block}:${profile}:active`);
    const off = (profile) => byKey.get(`${block}:${profile}:off`);
    const templates = new Map(PROFILES.map((profile) => [profile, template(records, block, profile)]));
    for (const profile of PROFILES) {
      const heldOut = active(profile);
      const matchedOff = off(profile);
      const ownTemplate = templates.get(profile);
      const wrongProfileScores = PROFILES.filter((other) => other !== profile).map((other) => ({
        profile: other,
        correlation: pearson(heldOut.tail, templates.get(other)),
      }));
      const wrongScores = wrongProfileScores.map((row) => row.correlation).filter(Number.isFinite);
      const offCorrelation = pearson(matchedOff.tail, ownTemplate);
      const ownCorrelation = pearson(heldOut.tail, ownTemplate);
      const wrongProfileMaxCorrelation = wrongScores.length ? Math.max(...wrongScores) : null;
      folds.push({
        held_out_block: block,
        held_out_profile: profile,
        training_blocks: BLOCKS.filter((other) => other !== block),
        active_own_profile_correlation: ownCorrelation,
        matched_off_own_profile_correlation: offCorrelation,
        wrong_profile_correlations: wrongProfileScores,
        wrong_profile_max_correlation: wrongProfileMaxCorrelation,
        active_minus_matched_off: Number.isFinite(ownCorrelation) && Number.isFinite(offCorrelation)
          ? ownCorrelation - offCorrelation : null,
        active_minus_wrong_profile_max: Number.isFinite(ownCorrelation) && Number.isFinite(wrongProfileMaxCorrelation)
          ? ownCorrelation - wrongProfileMaxCorrelation : null,
      });
    }
  }
  const byProfile = PROFILES.map((profile) => {
    const rows = folds.filter((row) => row.held_out_profile === profile);
    return {
      profile,
      folds: rows.length,
      active_own_profile_correlation: scoreSummary(rows, 'active_own_profile_correlation'),
      matched_off_own_profile_correlation: scoreSummary(rows, 'matched_off_own_profile_correlation'),
      wrong_profile_max_correlation: scoreSummary(rows, 'wrong_profile_max_correlation'),
      active_minus_matched_off: scoreSummary(rows, 'active_minus_matched_off'),
      active_minus_wrong_profile_max: scoreSummary(rows, 'active_minus_wrong_profile_max'),
    };
  });
  return {
    schema: 'sdr8266-e4-repeated-shape-v1',
    claim_class: 'RETROSPECTIVE_DESCRIPTIVE_ONLY',
    input_records: records.length,
    active_records: 9,
    matched_off_records: 9,
    folds: folds.length,
    profiles: PROFILES,
    blocks: BLOCKS,
    score: 'Pearson correlation on 24 header-aligned, header-normalized symbol-aperture levels; no tail alignment or fit',
    domain: 'sample-index-derived sequence only; reported cadence is an alignment scale, not a calibrated clock',
    interpretation_limit: 'descriptive repeat-shape comparison only; no p-values, pass/fail, payload, RF, or receiver-transfer inference',
    by_profile: byProfile,
    fold_results: folds,
  };
}

function fixture() {
  const shape = (frequency, phase = 0) => Array.from({ length: TAIL_LENGTH }, (_, index) =>
    Math.sin((2 * Math.PI * frequency * index / TAIL_LENGTH) + phase));
  const profiles = [shape(1), shape(2), shape(4)];
  const offShape = shape(3);
  return BLOCKS.flatMap((block) => PROFILES.flatMap((profile) => ([
    { block, profile, role: 'active', tail: profiles[profile].map((value) => value + block * 1e-4) },
    { block, profile, role: 'off', tail: offShape.map((value) => value + (profile - block) * 1e-4) },
  ])));
}

export function selfTest() {
  let checks = 0;
  const check = (condition, message) => {
    checks++;
    if (!condition) throw new Error(message);
  };
  const rows = fixture();
  const result = analyzeRepeatedShape(rows);
  check(result.folds === 9 && result.fold_results.length === 9, 'all held-out block/profile folds are reported');
  check(result.active_records === 9 && result.matched_off_records === 9, 'active/off input accounting is explicit');
  check(result.fold_results.every((row) => Math.abs(row.active_own_profile_correlation - 1) < 1e-9),
    'same-profile active templates reproduce the held-out shape');
  check(result.fold_results.every((row) => row.wrong_profile_correlations.length === 2),
    'each active fold is scored against both wrong-profile templates');
  const levels = Array.from({ length: 40 }, (_, index) => 12 + (index - 20) * 3);
  check(normalizePayloadTail(levels, 12, 3).every((value, index) => value === (index + 16 - 20)),
    'tail normalization uses only the supplied header threshold and mark/space span');
  const throws = (operation) => {
    try {
      operation();
      return false;
    } catch {
      return true;
    }
  };
  check(throws(() => analyzeRepeatedShape(rows.slice(1))), 'incomplete matrix is rejected');
  check(throws(() => analyzeRepeatedShape([...rows.slice(1), { ...rows[1] }])), 'duplicate matrix identity is rejected');
  const badTail = rows.map((record) => ({ ...record, tail: record.tail.slice() }));
  badTail[0].tail.pop();
  check(throws(() => analyzeRepeatedShape(badTail)), 'wrong tail length is rejected');
  const nonFinite = rows.map((record) => ({ ...record, tail: record.tail.slice() }));
  nonFinite[0].tail[0] = Number.NaN;
  check(throws(() => analyzeRepeatedShape(nonFinite)), 'non-finite tail is rejected');
  return { status: 'PASS', checks };
}
