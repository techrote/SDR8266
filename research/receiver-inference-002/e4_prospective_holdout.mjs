#!/usr/bin/env node
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { crc8, preambleReceiver } from '../../tools/research_estimator_dsp.mjs';
import { decode } from './core.mjs';
import { normalizePayloadTail } from './repeat_shape.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const labRoot = path.resolve(here, '../..');
const EXPECTED_REVISION = 'c3bc9bcd3965abac5e473c1eeee44645ece54b03';
const EXPECTED_FIRMWARE_REVISION = 'ae9ae88c70c4dde9742d1bc1c844c86d6961c4b0';
const FROZEN_SEED = 20261203;
const GROUP = 'randomized_matrix';
const PROFILES = [0, 1, 2];
const BLOCKS = [1, 2, 3, 4, 5, 6];
const PROFILE_FRAMES = {
  0: '55d301a5f5',
  1: '55d3023c0c',
  2: '55d3039646',
};
const RECEIVER_OPTIONS = { aperture: 0.6, minimumScore: 0.65, clockRange: 0.03, clockSteps: 61 };
const EXPECTED_RECORD = {
  receiver_board: 'Board A',
  source_board: 'Board B',
  idle_board: 'Board C',
  receiver_firmware: 'sdr8266-rx-iqest',
  receiver_version: '0.1.10',
  source_firmware: 'sdr8266-tx-fixed-2412',
  source_version: '0.1.16',
};
const EXPECTED_TX_OFF = {
  chip: 'ESP8266EX',
  firmware: 'sdr8266-tx-fixed-2412',
  version: '0.1.16',
  radio: 'off',
  tx_window_ms: 0,
  tone_gate_off_readback: true,
  tx_clock_disable_issued: true,
  tx_clock_readback: false,
  manual_mode_off_readback: true,
  pbus_teardown_ok: true,
  wifi_off_readback: true,
  shutdown_checks_passed: true,
};
const RESTORED_TX_OFF = {
  ...EXPECTED_TX_OFF,
  firmware: 'sdr8266-tx-fixed-2412',
  version: '0.1.18',
};
const RESTORE_PROFILES = {
  'Board A': { firmware: 'sdr8266-rawburst', version: '0.1.3', image_sha256: '9c34a60dd57009aaa8c948d1094d5523ec91188379c26b9f72530b59f8816fde' },
  'Board B': { firmware: 'sdr8266-tx-fixed-2412', version: '0.1.18', image_sha256: 'b09cf8ea83371d79746ee87e174fbe67f44f33d3c161a09ebb7f877424f93a2c' },
  'Board C': { firmware: 'sdr8266-rawburst', version: '0.1.5', image_sha256: '85c2ce0f63ef987f166d15f0ad54d064a0338f2d3078bea87aeb579a9af59cbf' },
};
const TARGET_IMAGES = {
  receiver: '981086e380bd114d418414f664a13cd4823f0eb6e4da7291969aff467bfa7359',
  source: '5ec14e3c03b3745c8fff81f26b3efcbf390b3797caa23899c06c82df83c69b34',
};

function fail(message) {
  throw new Error(message);
}

function sha256(bytes) {
  return crypto.createHash('sha256').update(bytes).digest('hex');
}

function canonicalTextSha256(bytes) {
  return sha256(Buffer.from(bytes.toString('utf8').replace(/\r\n/g, '\n'), 'utf8'));
}

function jsonEqual(left, right) {
  return JSON.stringify(left) === JSON.stringify(right);
}

function readJson(file) {
  const bytes = fs.readFileSync(file);
  return { bytes, value: JSON.parse(bytes.toString('utf8')) };
}

function safePath(root, relativePath) {
  const normalized = String(relativePath || '').replaceAll('\\', '/');
  const parts = normalized.split('/');
  if (!normalized || normalized.startsWith('/') || /^[a-z]:/i.test(normalized)
    || parts.some((part) => !part || part === '..')) {
    fail('unsafe evidence path: ' + relativePath);
  }
  const base = fs.realpathSync(path.resolve(root));
  const candidate = fs.realpathSync(path.resolve(base, ...parts));
  const relative = path.relative(base, candidate);
  if (relative === '..' || relative.startsWith('..' + path.sep) || path.isAbsolute(relative)) {
    fail('evidence path escapes root: ' + relativePath);
  }
  return candidate;
}

function readPinned(root, relativePath, expectedHash) {
  if (!/^[a-f0-9]{64}$/i.test(String(expectedHash || ''))) fail('invalid SHA-256 for ' + relativePath);
  const file = safePath(root, relativePath);
  const bytes = fs.readFileSync(file);
  const actual = sha256(bytes);
  if (actual.toLowerCase() !== expectedHash.toLowerCase()) fail('SHA-256 mismatch for ' + relativePath);
  return { file, bytes };
}

function sourceIdentity(relativePath) {
  const file = path.resolve(labRoot, relativePath);
  return {
    path: relativePath.replaceAll(path.sep, '/'),
    sha256: canonicalTextSha256(fs.readFileSync(file)),
  };
}

function uint32(seed) {
  if (!Number.isInteger(seed) || seed < 1 || seed > 0xffffffff) {
    fail('seed must be an integer in 1..4294967295');
  }
  return seed >>> 0;
}

function rngForSeed(seedValue) {
  let state = uint32(seedValue);
  return {
    nextUint32() {
      state ^= state << 13;
      state ^= state >>> 17;
      state ^= state << 5;
      state >>>= 0;
      return state;
    },
    nextInt(limit) {
      if (!Number.isInteger(limit) || limit < 1 || limit > 0x100000000) fail('invalid random bound');
      const range = 0x100000000;
      const cutoff = range - (range % limit);
      let value = this.nextUint32();
      while (value >= cutoff) value = this.nextUint32();
      return value % limit;
    },
  };
}

function shuffle(values, rng) {
  const out = values.slice();
  for (let index = out.length - 1; index > 0; index--) {
    const other = rng.nextInt(index + 1);
    [out[index], out[other]] = [out[other], out[index]];
  }
  return out;
}

function templateValueHash(templates) {
  const chunks = [];
  for (const profile of PROFILES) {
    const values = templates[profile];
    if (!Array.isArray(values) || values.length !== 24 || !values.every(Number.isFinite)) {
      fail('invalid template values for profile ' + profile);
    }
    for (const value of values) {
      const bytes = Buffer.allocUnsafe(8);
      bytes.writeDoubleLE(value, 0);
      chunks.push(bytes);
    }
  }
  return sha256(Buffer.concat(chunks));
}

function permutations(values) {
  if (values.length === 0) return [[]];
  return values.flatMap((value, index) => permutations(values.filter((_, i) => i !== index))
    .map((tail) => [value, ...tail]));
}

function makePlan(seedValue) {
  const seed = uint32(seedValue);
  if (seed !== FROZEN_SEED) fail('this preregistration has one frozen seed: ' + FROZEN_SEED);
  const templatesPath = path.resolve(here, 'e4-prospective-templates.json');
  if (!fs.existsSync(templatesPath)) fail('generate and freeze the reference-template artifact before the schedule');
  const templateArtifactHash = canonicalTextSha256(fs.readFileSync(templatesPath));
  const rng = rngForSeed(seed);
  const allOrders = shuffle(permutations(PROFILES), rng);
  if (allOrders.length !== 6) fail('internal profile permutation error');
  const activeFirstByProfile = {};
  for (const profile of PROFILES) {
    activeFirstByProfile[profile] = new Set(shuffle(BLOCKS, rng).slice(0, 3));
  }
  const rows = [];
  const blockOrders = [];
  for (const [blockIndex, profileOrder] of allOrders.entries()) {
    const block = blockIndex + 1;
    blockOrders.push({ block, profile_order: profileOrder });
    for (const [slotIndex, profile] of profileOrder.entries()) {
      const activeFirst = activeFirstByProfile[profile].has(block);
      const pairOrder = activeFirst ? ['active', 'off'] : ['off', 'active'];
      const pairId = 'b' + String(block).padStart(2, '0') + '-p' + profile;
      for (const role of pairOrder) {
        const sequence = rows.length + 1;
        rows.push({
          sequence,
          capture_id: 'e4h-b' + String(block).padStart(2, '0') + '-p' + profile + '-' + (role === 'active' ? 'on' : 'off'),
          block,
          pair_index_in_block: slotIndex + 1,
          pair_id: pairId,
          profile,
          role,
          active_first: activeFirst,
          expected_frame_hex: role === 'active' ? PROFILE_FRAMES[profile] : null,
        });
      }
    }
  }
  const activeFirstCounts = Object.fromEntries(PROFILES.map((profile) => [
    profile,
    BLOCKS.filter((block) => activeFirstByProfile[profile].has(block)).length,
  ]));
  return {
    schema: 'sdr8266-e4-prospective-holdout-plan-v1',
    claim_class: 'PROSPECTIVE_PREREGISTRATION_NO_HARDWARE',
    physical_operations: 'NOT_RUN',
    hardware_accessed: false,
    radio_emission: false,
    seed,
    reference_template_sha256: templateArtifactHash,
    randomization: {
      generator: 'xorshift32 with rejection-sampled Fisher-Yates',
      profile_order: 'uniformly shuffle all six permutations of profiles 0, 1, 2 across blocks 1..6',
      within_pair_order: 'independently select three active-first blocks among six for each profile',
      constrained_active_first_counts_by_profile: activeFirstCounts,
      within_pair_order_assignment_count: 8000,
      within_pair_order_test: 'secondary one-sided sharp-null randomization over the 20 choose(6,3) active-first allocations per profile; profile labels fixed',
      profile_order_assignment_count: 720,
      primary_profile_test: 'two one-sided exact randomization tests over the same 6! assignments of six distinct profile permutations to blocks: active mean correct-minus-best-wrong margin and active-minus-off mean margin; ties count and both gates must pass',
    },
    design: {
      blocks: BLOCKS,
      profiles: PROFILES,
      matched_pairs: 18,
      captures: 36,
      profile_order_by_block: blockOrders,
    },
    fixed_protocol: {
      source: 'Board B, firmware sdr8266-tx-fixed-2412 0.1.16, one explicit 2.4 GHz ISM fixed ASK frame per active capture; 2412 MHz; 33.3333 bit/s; mark/space 32/63 with tone code 0; 1.2 s frame; 1400 ms hard gate; APWR code 32; explicit STOP and final source-off readback',
      receiver: 'Board A, firmware sdr8266-rx-iqest 0.1.10; channel 1; 4096 IQ_EST samples; decimation 16; window k=11; fixed sp8esa-rf0-vga0 with RF/VGA readback 0/0; PLL offset 0; E4 values 1024, stride 4',
      idle_board: 'Board C, radio off throughout',
      frames: PROFILE_FRAMES,
      analysis_receiver_options: RECEIVER_OPTIONS,
      geometry: {
        station_aliases: { left: 'Board A', middle: 'Board B', right: 'Board C' },
        receiver_position: 'left of middle source by one antenna-centre interval',
        antenna_center_spacing_cm: 31,
        pcb_edge_gap_cm: 29,
        antenna_traces_same_direction: true,
        boards_face: 'down',
        surface: 'artexed gypsum board ceiling',
        steel_rail_below_cm_approximately: 20,
        nearby_power_cable: 'operator reports close and parallel to the antenna line, supplying a couple of amps; clearance and parallel length not measured',
        cable_route: 'as found and unchanged; record in the physical session receipt',
      },
      duration_limit: 'one 1.2 s frame per active row; no retries or replacement captures',
    },
    schedule: rows,
    schedule_sha256: sha256(Buffer.from(JSON.stringify(rows), 'utf8')),
  };
}

function validatePlan(plan) {
  if (!plan || typeof plan !== 'object') fail('plan is not an object');
  if (plan.seed !== FROZEN_SEED) fail('replay accepts only the frozen prospective seed');
  const expected = makePlan(plan.seed);
  if (!jsonEqual(plan, expected)) fail('plan differs from the deterministic frozen schedule for its seed');
  const ids = new Set();
  const profilesByBlock = new Map();
  const ordersByProfile = new Map(PROFILES.map((profile) => [profile, []]));
  const pairRows = new Map();
  for (const row of plan.schedule) {
    if (ids.has(row.capture_id)) fail('duplicate capture id ' + row.capture_id);
    ids.add(row.capture_id);
    if (!profilesByBlock.has(row.block)) profilesByBlock.set(row.block, new Set());
    profilesByBlock.get(row.block).add(row.profile);
    ordersByProfile.get(row.profile).push(row);
    if (!pairRows.has(row.pair_id)) pairRows.set(row.pair_id, []);
    pairRows.get(row.pair_id).push(row);
  }
  if (plan.schedule.length !== 36 || ids.size !== 36 || pairRows.size !== 18) fail('plan must contain 36 unique rows and 18 pairs');
  for (const block of BLOCKS) {
    const profiles = profilesByBlock.get(block);
    if (!profiles || profiles.size !== 3) fail('each block must contain all three profiles');
  }
  for (const profile of PROFILES) {
    const rows = ordersByProfile.get(profile);
    const activeFirst = new Set(rows.filter((row) => row.active_first).map((row) => row.block));
    if (rows.length !== 12 || activeFirst.size !== 3) fail('profile order is not balanced for profile ' + profile);
  }
  for (const [pairId, rows] of pairRows) {
    if (rows.length !== 2 || rows[0].profile !== rows[1].profile || rows[0].block !== rows[1].block
      || rows[0].role === rows[1].role || rows[1].sequence !== rows[0].sequence + 1) {
      fail('invalid adjacent active/off pair ' + pairId);
    }
  }
  return true;
}

function validateE4Metadata(synthesisRoot, capture, rawHash, rawPath, expectedRate, label) {
  const e4 = capture?.e4_series;
  if (typeof e4?.metadata_file !== 'string' || !validHash(e4?.metadata_sha256)) {
    fail('missing pinned E4 metadata identity: ' + label);
  }
  if (e4.raw_file !== path.basename(rawPath) || e4.raw_sha256?.toLowerCase() !== rawHash.toLowerCase()
    || e4.sample_count !== 1024 || e4.sample_stride !== 4) {
    fail('capture sidecar does not bind E4 raw metadata: ' + label);
  }
  if (path.posix.basename(e4.metadata_file) !== e4.metadata_file) {
    fail('E4 metadata reference must be a filename beside its raw capture: ' + label);
  }
  const metadataPath = path.posix.join(path.posix.dirname(rawPath.replaceAll('\\', '/')), e4.metadata_file);
  const metadataRead = readPinned(synthesisRoot, metadataPath, e4.metadata_sha256);
  const metadata = JSON.parse(metadataRead.bytes.toString('utf8'));
  if (metadata.format !== 'SDR8266-E4U32-v1' || metadata.endianness !== 'little'
    || metadata.register !== '0x600005E4' || metadata.raw_file !== e4.raw_file
    || metadata.raw_sha256?.toLowerCase() !== rawHash.toLowerCase()
    || metadata.sample_count !== 1024 || metadata.iq_sample_stride !== 4
    || metadata.sample_decimation !== 16 || metadata.estimator_window_k !== 11
    || !Number.isFinite(metadata.e4_sample_rate_hz_derived) || metadata.e4_sample_rate_hz_derived <= 0
    || (Number.isFinite(expectedRate) && Math.abs(metadata.e4_sample_rate_hz_derived - expectedRate) > 1e-9)) {
    fail('E4 metadata content differs from the pinned capture settings: ' + label);
  }
  return { path: metadataPath, sha256: e4.metadata_sha256.toLowerCase(), value: metadata };
}

function recordIdentity(archived, input, capture, synthesisRoot, rawHash) {
  const profile = input.profile;
  if (!Number.isInteger(profile) || !PROFILES.includes(profile) || input.expected?.toLowerCase() !== PROFILE_FRAMES[profile]) {
    fail('invalid archived E4 profile identity: ' + archived.path);
  }
  const expectedRole = archived.role === 'active' ? 'active' : 'baseline';
  if (input.role !== expectedRole || archived.role !== (input.role === 'active' ? 'active' : 'off')
    || archived.path !== input.path || archived.sha256.toLowerCase() !== input.sha256.toLowerCase()
    || archived.count !== 1024 || input.sample_count !== 1024 || !Number.isFinite(input.sample_rate) || input.sample_rate <= 0) {
    fail('archive and DSP manifest disagree: ' + archived.path);
  }
  if (capture.claim_class !== 'PHYSICAL' || capture.device_alias !== 'Board A'
    || capture.firmware?.chip !== 'ESP8266EX' || capture.firmware?.firmware !== EXPECTED_RECORD.receiver_firmware
    || capture.firmware?.version !== EXPECTED_RECORD.receiver_version
    || capture.firmware?.radio !== 'off'
    || capture.receiver_prepared_before_capture !== true
    || capture.receiver_preparation?.readback_verified !== true
    || capture.receiver_preparation?.gain_profile !== 'sp8esa-rf0-vga0'
    || capture.receiver_preparation?.rf_gain_code !== 0
    || capture.receiver_preparation?.vga_gain_code !== 0
    || capture.receiver_prepare_pll_offset_units !== 0
    || capture.channel !== 1 || capture.requested_samples !== 4096 || capture.received_samples !== 4096
    || capture.sample_decimation !== 16 || capture.window_k !== 11
    || capture.e4_series?.sample_count !== 1024 || capture.e4_series?.sample_stride !== 4
    || !capture.e4_series?.raw_sha256 || capture.e4_series.raw_sha256.toLowerCase() !== input.sha256.toLowerCase()
    || capture.e4_series.raw_file !== path.basename(input.path)) {
    fail('archived capture metadata is not the frozen E4 receiver configuration: ' + archived.path);
  }
  const metadata = validateE4Metadata(synthesisRoot, capture, rawHash, archived.path,
    input.sample_rate, archived.path);
  if (input.role === 'active') {
    const control = capture.transmission_control;
    const config = control?.configuration;
    const finalInfo = control?.final_info;
    if (capture.device_alias !== 'Board A' || !control || control.device_alias !== 'Board B'
      || config?.frame_profile_id !== profile || config?.frame_hex?.toLowerCase() !== PROFILE_FRAMES[profile]
      || config?.center_frequency_hz !== 2412000000 || config?.apwr_code !== 32
      || config?.frame_modulation !== 'ASK' || config?.ask_mark !== 32 || config?.ask_space !== 63
      || config?.tone_code !== 0 || config?.space_is_attenuated_carrier !== true
      || config?.symbol_rate_bps !== 33.333333333333336
      || config?.frame_duration_s !== 1.2 || config?.hard_gate_deadline_ms !== 1400
      || control.start_command_sent !== true || control.start_verified !== true
      || control.frame_complete_verified !== true || control.stop_verified !== true
      || control.estop_command_sent === true) {
      fail('archived active source state does not match profile or final-safe-state requirements: ' + archived.path);
    }
    txOffState(control.firmware, archived.path + ' pre-arm TX INFO');
    txOffState(finalInfo, archived.path + ' final TX INFO');
  } else if (capture.transmission_control != null || capture.transmitter_state_verified_off !== true) {
    fail('archived source-off record lacks a positive source-off control: ' + archived.path);
  }
  return metadata;
}

function buildTemplates(synthesisRoot) {
  const archivePath = path.resolve(labRoot, 'research/receiver-inference-002/archive.json');
  const inputsPath = path.resolve(labRoot, 'evidence/derived/sdr-renaissance-001/dsp-inputs.json');
  const archiveBytes = fs.readFileSync(archivePath);
  const inputBytes = fs.readFileSync(inputsPath);
  const archive = JSON.parse(archiveBytes.toString('utf8'));
  const inputManifest = JSON.parse(inputBytes.toString('utf8'));
  if (inputManifest.source_commit !== EXPECTED_REVISION
    || JSON.stringify(inputManifest.receiver_options) !== JSON.stringify(RECEIVER_OPTIONS)) {
    fail('source-pinned old E4 manifest differs from the frozen replay');
  }
  const archivedRows = archive.records.filter((row) => row.format === 'e4u32' && row.group === GROUP);
  const inputRows = inputManifest.receivers.filter((row) => row.label === GROUP);
  if (archivedRows.length !== 18 || inputRows.length !== 18) fail('expected all 18 archived randomized-matrix records');
  const inputByPath = new Map(inputRows.map((row) => [row.path, row]));
  if (inputByPath.size !== 18) fail('duplicate path in old E4 input manifest');
  const tailsByProfile = new Map(PROFILES.map((profile) => [profile, []]));
  const exclusions = [];
  const activeSources = [];
  for (const archived of archivedRows) {
    const input = inputByPath.get(archived.path);
    if (!input || archived.revision !== EXPECTED_REVISION || archived.root !== 'synthesis'
      || archived.group !== GROUP || !['active', 'off'].includes(archived.role)) {
      fail('unexpected archive identity: ' + archived.path);
    }
    const rawRead = readPinned(synthesisRoot, archived.path, archived.sha256);
    const captureRead = readPinned(synthesisRoot, input.capture, input.capture_receipt_sha256);
    const capture = JSON.parse(captureRead.bytes.toString('utf8'));
    const rawHash = sha256(rawRead.bytes).toLowerCase();
    const metadataIdentity = recordIdentity(archived, input, capture, synthesisRoot, rawHash);
    const samples = decode(rawRead.bytes, 'e4u32');
    if (samples.length !== 1024) fail('old E4 sample count differs: ' + archived.path);
    const match = /block0([1-3])-frame([0-2])-/i.exec(archived.path);
    if (!match || Number(match[2]) !== input.profile) fail('old archive path does not identify its profile: ' + archived.path);
    const block = Number(match[1]);
    const rowIdentity = {
      block,
      profile: input.profile,
      role: archived.role,
      raw_path: archived.path,
      raw_sha256: archived.sha256.toLowerCase(),
      metadata_path: metadataIdentity.path,
      metadata_sha256: metadataIdentity.sha256,
      sidecar_path: input.capture,
      sidecar_sha256: input.capture_receipt_sha256.toLowerCase(),
      sample_count: 1024,
    };
    exclusions.push(rowIdentity);
    if (archived.role !== 'active') continue;
    const receiver = preambleReceiver(samples, input.sample_rate, RECEIVER_OPTIONS);
    if (!Array.isArray(receiver.levels) || receiver.levels.length !== 40
      || !Number.isFinite(receiver.threshold) || !Number.isFinite(receiver.mark_minus_space)
      || receiver.mark_minus_space === 0) {
      fail('old active record has no complete header-only shape fit: ' + archived.path);
    }
    const tail = normalizePayloadTail(receiver.levels, receiver.threshold, receiver.mark_minus_space);
    tailsByProfile.get(input.profile).push(tail);
    activeSources.push({
      ...rowIdentity,
      sample_rate_hz_reported: input.sample_rate,
      header_fit: {
        start_sample: receiver.frame_start_sample,
        period_samples: receiver.period_samples,
        clock_factor: receiver.clock_factor,
        score: receiver.preamble_sync_correlation,
        header_errors: receiver.header_errors,
        accepted: receiver.header_accepted,
        threshold: receiver.threshold,
        mark_minus_space: receiver.mark_minus_space,
      },
    });
  }
  const templates = {};
  for (const profile of PROFILES) {
    const tails = tailsByProfile.get(profile);
    if (tails.length !== 3) fail('expected three historical active templates for profile ' + profile);
    templates[profile] = Array.from({ length: 24 }, (_, index) =>
      tails.reduce((sum, tail) => sum + tail[index], 0) / tails.length);
  }
  exclusions.sort((a, b) => a.block - b.block || a.profile - b.profile || a.role.localeCompare(b.role));
  activeSources.sort((a, b) => a.block - b.block || a.profile - b.profile);
  const sourcePaths = [
    'research/receiver-inference-002/E4-PROSPECTIVE-HOLDOUT-METHOD.md',
    'research/receiver-inference-002/e4_prospective_holdout.mjs',
    'research/receiver-inference-002/e4_repeat_shape_replay.mjs',
    'research/receiver-inference-002/repeat_shape.mjs',
    'research/receiver-inference-002/core.mjs',
    'tools/research_estimator_dsp.mjs',
    'tests/e4_prospective_holdout_oracle.py',
    'tests/e4_prospective_replay_oracle.py',
  ];
  const valueHash = templateValueHash(templates);
  return {
    schema: 'sdr8266-e4-prospective-reference-templates-v1',
    claim_class: 'FROZEN_REFERENCE_FROM_RETROSPECTIVE_DATA',
    physical_operations: 'NOT_RUN',
    hardware_accessed: false,
    radio_emission: false,
    synthesis_revision: EXPECTED_REVISION,
    firmware_source_revision: EXPECTED_FIRMWARE_REVISION,
    archive_manifest: {
      path: 'research/receiver-inference-002/archive.json',
      sha256: canonicalTextSha256(archiveBytes),
    },
    dsp_input_manifest: {
      path: 'evidence/derived/sdr-renaissance-001/dsp-inputs.json',
      sha256: canonicalTextSha256(inputBytes),
    },
    receiver_options: RECEIVER_OPTIONS,
    template_method: 'For each of the three fixed profiles, pointwise mean the 24 header-normalized payload tails from all three historical randomized-matrix active records. Source-off records are excluded from template formation and retained in the exclusion ledger. No holdout records are included.',
    template_value_sha256: valueHash,
    templates,
    active_template_sources: activeSources,
    old_capture_exclusion_ledger: exclusions,
    source_files: sourcePaths.map(sourceIdentity),
  };
}

function validHash(value) {
  return /^[a-f0-9]{64}$/i.test(String(value || ''));
}

function txOffState(state, label, expectedInfo = EXPECTED_TX_OFF) {
  if (!state || typeof state !== 'object') fail('missing TX status receipt for ' + label);
  const wrapped = state.firmware && typeof state.firmware === 'object';
  if (wrapped && (state.result !== 'PASS' || state.claim_class !== 'PHYSICAL'
    || state.device_alias !== 'Board B' || state.radio_off_verified !== true
    || state.shutdown_checks_passed !== true || state.tx_clock_readback_available !== false)) {
    fail('TX status wrapper is not a passing Board B radio-off receipt for ' + label);
  }
  const info = wrapped ? state.firmware : state;
  for (const [field, expected] of Object.entries(expectedInfo)) {
    if (info[field] !== expected) fail('TX not positively verified off for ' + label + ' (' + field + ')');
  }
  return info;
}

function readSessionReceipt(reference, synthesisRoot, label) {
  if (!reference || typeof reference.path !== 'string' || !validHash(reference.sha256)) {
    fail('session lacks pinned ' + label);
  }
  const read = readPinned(synthesisRoot, reference.path, reference.sha256);
  try {
    return JSON.parse(read.bytes.toString('utf8'));
  } catch {
    fail(label + ' is not valid JSON');
  }
}

function validateStateReceipt(receipt, phase, planHash, label) {
  if (!receipt || receipt.schema !== 'sdr8266-e4-holdout-device-state-v1'
    || receipt.claim_class !== 'PHYSICAL' || receipt.result !== 'PASS'
    || receipt.phase !== phase || receipt.plan_sha256?.toLowerCase() !== planHash.toLowerCase()
    || !Number.isFinite(Date.parse(receipt.created_utc)) || !receipt.boards || typeof receipt.boards !== 'object') {
    fail(label + ' is not a passing pinned E4 ' + phase + ' device-state receipt');
  }
  for (const [alias, expected] of Object.entries(RESTORE_PROFILES)) {
    const board = receipt.boards[alias];
    if (!board || board.device_alias !== alias || board.chip !== 'ESP8266EX'
      || board.flash_bytes !== 4194304 || board.firmware !== expected.firmware
      || board.version !== expected.version || board.radio !== 'off'
      || board.app_image_sha256?.toLowerCase() !== expected.image_sha256) {
      fail(label + ' does not verify restored original image and radio-off state for ' + alias);
    }
    if (alias === 'Board B') txOffState(board.tx_status, label + ' ' + alias, RESTORED_TX_OFF);
  }
}

function validateInstallReceipt(reference, synthesisRoot, planHash, label, alias, firmware, version, targetHash, originalHash) {
  const receipt = readSessionReceipt(reference, synthesisRoot, label);
  if (receipt.schema !== 'sdr8266-e4-holdout-install-v1' || receipt.claim_class !== 'PHYSICAL'
    || receipt.result !== 'PASS' || receipt.plan_sha256?.toLowerCase() !== planHash.toLowerCase()
    || receipt.device_alias !== alias || receipt.chip !== 'ESP8266EX'
    || receipt.firmware !== firmware || receipt.version !== version
    || receipt.write_result !== 'PASS' || receipt.readback_verified !== true
    || receipt.target_image_sha256?.toLowerCase() !== targetHash.toLowerCase()
    || receipt.readback_image_sha256?.toLowerCase() !== targetHash.toLowerCase()
    || receipt.original_app_image_sha256?.toLowerCase() !== originalHash.toLowerCase()) {
    fail(label + ' does not prove the pinned application-image write/readback for ' + alias);
  }
}

function validateSession(session, synthesisRoot, planHash) {
  if (!session || session.receiver_board !== EXPECTED_RECORD.receiver_board
    || session.source_board !== EXPECTED_RECORD.source_board || session.idle_board !== EXPECTED_RECORD.idle_board
    || session.identities_verified !== true || session.preflight_all_radios_off !== true
    || session.postrun_all_radios_off !== true || session.original_images_restored_and_read_back !== true) {
    fail('session identity, preflight, restoration, or final radio-off gate failed');
  }
  const geometry = session.geometry;
  if (!geometry || geometry.antenna_center_spacing_cm !== 31 || geometry.pcb_edge_gap_cm !== 29
    || geometry.station_aliases?.left !== 'Board A' || geometry.station_aliases?.middle !== 'Board B'
    || geometry.station_aliases?.right !== 'Board C'
    || geometry.receiver_position !== 'left of middle source by one antenna-centre interval'
    || geometry.antenna_traces_same_direction !== true || geometry.boards_face !== 'down'
    || geometry.surface !== 'artexed gypsum board ceiling'
    || geometry.steel_rail_below_cm_approximately !== 20
    || geometry.nearby_power_cable !== 'operator reports close and parallel to the antenna line, supplying a couple of amps; clearance and parallel length not measured'
    || typeof geometry.cable_route !== 'string' || !geometry.cable_route.trim()) {
    fail('session geometry does not match the frozen 31 cm / 29 cm layout');
  }
  if (session.firmware?.receiver !== 'sdr8266-rx-iqest 0.1.10'
    || session.firmware?.source !== 'sdr8266-tx-fixed-2412 0.1.16'
    || session.firmware?.idle_board_radio_off !== true) {
    fail('session firmware roles differ from the frozen E4 protocol');
  }
  for (const key of ['receiver_image_sha256', 'source_image_sha256', 'idle_image_sha256',
    'receiver_original_image_sha256', 'source_original_image_sha256', 'idle_original_image_sha256']) {
    if (!validHash(session.firmware?.[key])) fail('session lacks image hash ' + key);
  }
  if (session.firmware.receiver_image_sha256?.toLowerCase() !== TARGET_IMAGES.receiver
    || session.firmware.source_image_sha256?.toLowerCase() !== TARGET_IMAGES.source
    || session.firmware.receiver_original_image_sha256?.toLowerCase() !== RESTORE_PROFILES['Board A'].image_sha256
    || session.firmware.source_original_image_sha256?.toLowerCase() !== RESTORE_PROFILES['Board B'].image_sha256
    || session.firmware.idle_image_sha256?.toLowerCase() !== RESTORE_PROFILES['Board C'].image_sha256
    || session.firmware.idle_original_image_sha256?.toLowerCase() !== RESTORE_PROFILES['Board C'].image_sha256) {
    fail('session image hashes differ from the pinned target and restoration application images');
  }
  const preflight = readSessionReceipt(session.preflight_receipt, synthesisRoot, 'preflight receipt');
  const postrun = readSessionReceipt(session.postrun_receipt, synthesisRoot, 'postrun receipt');
  validateStateReceipt(preflight, 'preflight', planHash, 'preflight receipt');
  validateStateReceipt(postrun, 'postrun', planHash, 'postrun receipt');
  for (const alias of Object.keys(RESTORE_PROFILES)) {
    const before = preflight.boards[alias];
    const after = postrun.boards[alias];
    if (before.app_image_sha256?.toLowerCase() !== after.app_image_sha256?.toLowerCase()
      || before.firmware !== after.firmware || before.version !== after.version) {
      fail('original application image/profile was not restored on ' + alias);
    }
  }
  validateInstallReceipt(session.receiver_install_receipt, synthesisRoot, planHash,
    'receiver install receipt', 'Board A', EXPECTED_RECORD.receiver_firmware, EXPECTED_RECORD.receiver_version,
    session.firmware.receiver_image_sha256, session.firmware.receiver_original_image_sha256);
  validateInstallReceipt(session.source_install_receipt, synthesisRoot, planHash,
    'source install receipt', 'Board B', EXPECTED_RECORD.source_firmware, EXPECTED_RECORD.source_version,
    session.firmware.source_image_sha256, session.firmware.source_original_image_sha256);
  return {
    preflightMs: Date.parse(preflight.created_utc),
    postrunMs: Date.parse(postrun.created_utc),
  };
}

function validateReceiverSidecar(capture, row, dataHash, synthesisRoot) {
  const firmware = capture?.firmware;
  const e4 = capture?.e4_series;
  const prepared = capture?.receiver_preparation;
  if (!capture || capture.claim_class !== 'PHYSICAL' || capture.device_alias !== 'Board A'
    || firmware?.chip !== 'ESP8266EX' || firmware?.firmware !== EXPECTED_RECORD.receiver_firmware
    || firmware?.version !== EXPECTED_RECORD.receiver_version || firmware?.radio !== 'off'
    || firmware?.rx_gain_capture_profile !== 'sp8esa-rf0-vga0'
    || firmware?.rx_gain_capture_rf !== 0 || firmware?.rx_gain_capture_vga !== 0
    || firmware?.rx_pll_offset_units !== 0 || capture.receiver_prepared_before_capture !== true
    || prepared?.readback_verified !== true || prepared?.gain_profile !== 'sp8esa-rf0-vga0'
    || prepared?.rf_gain_code !== 0 || prepared?.vga_gain_code !== 0
    || capture.receiver_prepare_pll_offset_units !== 0
    || capture.transmitter_state_verified_off !== true
    || capture.channel !== 1 || capture.requested_samples !== 4096 || capture.received_samples !== 4096
    || capture.sample_decimation !== 16 || capture.window_k !== 11
    || e4?.sample_count !== 1024 || e4?.sample_stride !== 4
    || e4?.raw_sha256?.toLowerCase() !== dataHash.toLowerCase()
    || e4?.raw_file !== path.basename(row.raw.path)
    || !Number.isFinite(e4?.sample_rate_hz_derived) || e4.sample_rate_hz_derived <= 0) {
    fail('receiver sidecar differs from the frozen E4 capture settings for ' + row.capture_id);
  }
  const metadata = validateE4Metadata(synthesisRoot, capture, dataHash, row.raw.path,
    e4.sample_rate_hz_derived, row.capture_id);
  return { sampleRate: e4.sample_rate_hz_derived, metadata };
}

function validateActiveControl(capture, planned) {
  const control = capture?.transmission_control;
  const config = control?.configuration;
  const finalInfo = control?.final_info;
  if (!control || control.device_alias !== 'Board B' || config?.frame_profile_id !== planned.profile
    || config?.frame_hex?.toLowerCase() !== PROFILE_FRAMES[planned.profile]
    || config?.center_frequency_hz !== 2412000000 || config?.apwr_code !== 32
    || config?.frame_modulation !== 'ASK' || config?.ask_mark !== 32 || config?.ask_space !== 63
    || config?.tone_code !== 0 || config?.space_is_attenuated_carrier !== true
    || config?.symbol_rate_bps !== 33.333333333333336
    || config?.frame_duration_s !== 1.2 || config?.hard_gate_deadline_ms !== 1400
    || control.start_command_sent !== true || control.start_verified !== true
    || control.frame_complete_verified !== true || control.stop_verified !== true
    || control.estop_command_sent === true) {
    fail('active transmitter control or stop verification failed for ' + planned.capture_id);
  }
  txOffState(control.firmware, planned.capture_id + ' pre-arm TX INFO');
  txOffState(finalInfo, planned.capture_id + ' final TX INFO');
}

function validateRowSourceState(state, planned, activeControl) {
  const expectedPhase = planned.role === 'active' ? 'post_active' : 'off_capture';
  if (!state || state.schema !== 'sdr8266-e4-holdout-row-source-state-v1'
    || state.claim_class !== 'PHYSICAL' || state.result !== 'PASS'
    || state.device_alias !== 'Board B' || state.capture_id !== planned.capture_id
    || state.sequence !== planned.sequence || state.role !== planned.role || state.phase !== expectedPhase
    || !Array.isArray(state.command_trace)) {
    fail('per-row TX source-state receipt is not bound to ' + planned.capture_id);
  }
  txOffState(state.pre_info, planned.capture_id + ' pre-capture TX INFO');
  txOffState(state.post_info, planned.capture_id + ' post-capture TX INFO');
  const starts = state.command_trace.filter((command) => /^TX\s+START\b/i.test(String(command)));
  if (planned.role === 'active') {
    if (starts.length !== 1 || state.tx_start_count !== 1 || state.start_command_sent !== true
      || state.start_verified !== true || state.frame_complete_verified !== true || state.stop_verified !== true
      || state.frame_profile_id !== planned.profile || state.frame_hex?.toLowerCase() !== PROFILE_FRAMES[planned.profile]
      || !activeControl || activeControl.start_command_sent !== true
      || activeControl.frame_complete_verified !== true || activeControl.stop_verified !== true) {
      fail('active source-state receipt lacks exactly one matching bounded frame and verified stop: ' + planned.capture_id);
    }
  } else if (starts.length !== 0 || state.tx_start_count !== 0 || state.start_command_sent !== false
    || state.frame_complete_verified !== false || state.stop_verified !== true || state.frame_profile_id !== null
    || state.frame_hex !== null) {
    fail('source-off capture contains a TX start or lacks before/after stop evidence: ' + planned.capture_id);
  }
}

function validateCaptureBinding(binding, record, planned, planHash, metadata, sourceStateHash, label) {
  if (!binding || binding.schema !== 'sdr8266-e4-prospective-capture-binding-v1'
    || binding.plan_sha256?.toLowerCase() !== planHash.toLowerCase()
    || binding.capture_id !== planned.capture_id || binding.sequence !== planned.sequence
    || binding.block !== planned.block || binding.pair_index_in_block !== planned.pair_index_in_block
    || binding.profile !== planned.profile || binding.role !== planned.role
    || binding.pair_id !== planned.pair_id || binding.active_first !== planned.active_first
    || binding.receiver_alias !== 'Board A' || binding.source_alias !== 'Board B'
    || !Number.isFinite(Date.parse(binding.started_utc)) || !Number.isFinite(Date.parse(binding.completed_utc))
    || Date.parse(binding.completed_utc) < Date.parse(binding.started_utc)) {
    fail('acquisition binding receipt does not match frozen row ' + planned.capture_id);
  }
  const checkRef = (actual, expectedPath, expectedHash, name) => {
    if (!actual || actual.path !== expectedPath || actual.sha256?.toLowerCase() !== expectedHash.toLowerCase()) {
      fail('acquisition binding does not pin ' + name + ' for ' + planned.capture_id);
    }
  };
  checkRef(binding.raw, record.raw.path, record.raw.sha256, 'raw payload');
  checkRef(binding.sidecar, record.sidecar.path, record.sidecar.sha256, 'capture sidecar');
  checkRef(binding.metadata, record.metadata.path, record.metadata.sha256, 'E4 metadata');
  checkRef(binding.source_state, record.source_state.path, sourceStateHash, 'source-state receipt');
  if (metadata.path !== record.metadata.path || metadata.sha256.toLowerCase() !== record.metadata.sha256.toLowerCase()) {
    fail('manifest E4 metadata identity differs from the sidecar for ' + planned.capture_id);
  }
  return { startedMs: Date.parse(binding.started_utc), completedMs: Date.parse(binding.completed_utc) };
}

function pearson(left, right) {
  if (!Array.isArray(left) || !Array.isArray(right) || left.length !== right.length || left.length < 2) return null;
  const leftMean = left.reduce((sum, value) => sum + value, 0) / left.length;
  const rightMean = right.reduce((sum, value) => sum + value, 0) / right.length;
  let xx = 0;
  let yy = 0;
  let xy = 0;
  for (let index = 0; index < left.length; index++) {
    const x = left[index] - leftMean;
    const y = right[index] - rightMean;
    xx += x * x;
    yy += y * y;
    xy += x * y;
  }
  const denominator = Math.sqrt(xx * yy);
  return denominator > 0 ? Math.max(-1, Math.min(1, xy / denominator)) : null;
}

function median(values) {
  if (!values.length) return null;
  const sorted = values.slice().sort((a, b) => a - b);
  const middle = sorted.length >> 1;
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function rawScalarSummary(samples) {
  const maximum = Math.max(...samples.map((value) => Math.abs(value)));
  const meanValue = samples.reduce((sum, value) => sum + value, 0) / samples.length;
  const rmsValue = maximum === 0 ? 0 : maximum * Math.sqrt(samples.reduce((sum, value) => {
    const scaled = value / maximum;
    return sum + scaled * scaled;
  }, 0) / samples.length);
  return {
    count: samples.length,
    mean: meanValue,
    median: median(samples),
    rms: rmsValue,
    scale: 'unsigned raw E4 register values; uncalibrated',
  };
}

function decodeFittedFrame(levels, threshold, markMinusSpace) {
  if (!Array.isArray(levels) || levels.length !== 40 || !Number.isFinite(threshold)
    || !Number.isFinite(markMinusSpace) || markMinusSpace === 0) return null;
  const bits = levels.map((value) => (value - threshold) / markMinusSpace > 0 ? 1 : 0);
  const bytes = [];
  for (let offset = 0; offset < 40; offset += 8) {
    let byte = 0;
    for (let index = 0; index < 8; index++) byte = (byte << 1) | bits[offset + index];
    bytes.push(byte);
  }
  return {
    frame_hex: bytes.map((value) => value.toString(16).padStart(2, '0')).join(''),
    crc_valid: crc8(bytes.slice(1, 4)) === bytes[4],
  };
}

function choose(values, count) {
  if (count === 0) return [[]];
  if (values.length < count) return [];
  const result = [];
  for (let index = 0; index <= values.length - count; index++) {
    for (const tail of choose(values.slice(index + 1), count - 1)) result.push([values[index], ...tail]);
  }
  return result;
}

function exactBalancedRandomization(pairs) {
  if (pairs.length !== 18 || pairs.some((pair) => !Number.isFinite(pair.first_score) || !Number.isFinite(pair.second_score))) {
    return { status: 'BLOCKED', reason: 'all 18 complete finite matched shape-score pairs are required', assignments: 0, p_value_one_sided: null };
  }
  const observedByProfile = Object.fromEntries(PROFILES.map((profile) => [
    profile,
    pairs.filter((pair) => pair.profile === profile).map((pair) =>
      pair.active_first ? pair.first_score - pair.second_score : pair.second_score - pair.first_score),
  ]));
  if (PROFILES.some((profile) => observedByProfile[profile].length !== 6)) {
    return { status: 'BLOCKED', reason: 'exactly six matched pairs per profile are required', assignments: 0, p_value_one_sided: null };
  }
  const observed = pairs.reduce((sum, pair) => sum + pair.active_score - pair.off_score, 0) / 18;
  const allocations = PROFILES.map((profile) => choose([0, 1, 2, 3, 4, 5], 3)
    .map((activeFirstIndices) => new Set(activeFirstIndices)));
  let atLeastObserved = 0;
  let assignments = 0;
  for (const selected0 of allocations[0]) {
    for (const selected1 of allocations[1]) {
      for (const selected2 of allocations[2]) {
        const selected = [selected0, selected1, selected2];
        let total = 0;
        for (const profile of PROFILES) {
          const values = pairs.filter((pair) => pair.profile === profile)
            .sort((a, b) => a.block - b.block)
            .map((pair) => pair.first_score - pair.second_score);
          for (let index = 0; index < 6; index++) {
            const sign = selected[profile].has(index) ? 1 : -1;
            total += sign * values[index];
          }
        }
        const statistic = total / 18;
        if (statistic >= observed - 1e-12) atLeastObserved++;
        assignments++;
      }
    }
  }
  if (assignments !== 8000) fail('internal exact-randomization allocation count mismatch');
  return {
    status: 'COMPUTED',
    statistic_mean_active_minus_off: observed,
    assignments,
    p_value_one_sided: atLeastObserved / assignments,
    role: 'SECONDARY_SOURCE_STATE_ASSOCIATION',
    null: 'under the sharp no-source-effect null, the two capture outcomes within each matched pair are exchangeable across the randomized active-first/off-first positions, conditional on three active-first pairs per profile',
    interpretation_limit: 'one session, fixed receiver/source/station; does not calibrate RF output, sample cadence, or transfer function',
  };
}

function profileMargin(correlations, assignedProfile) {
  if (!correlations || PROFILES.some((profile) => !Number.isFinite(correlations[profile]))) return null;
  const wrong = PROFILES.filter((profile) => profile !== assignedProfile).map((profile) => correlations[profile]);
  return correlations[assignedProfile] - Math.max(...wrong);
}

function exactProfileOrderRandomization(pairs, plan) {
  const pairByBlockSlot = new Map();
  for (const pair of pairs) {
    if (!Number.isInteger(pair.block) || !Number.isInteger(pair.pair_index_in_block)
      || pair.block < 1 || pair.block > 6 || pair.pair_index_in_block < 1 || pair.pair_index_in_block > 3
      || !pair.active_correlations_by_profile || !pair.off_correlations_by_profile) {
      return { status: 'BLOCKED', reason: 'all 18 pairs need active/off scores against all three frozen templates', assignments: 0, p_value_one_sided: null };
    }
    const key = pair.block + ':' + pair.pair_index_in_block;
    if (pairByBlockSlot.has(key)) return { status: 'BLOCKED', reason: 'duplicate block/slot pair', assignments: 0, p_value_one_sided: null };
    pairByBlockSlot.set(key, pair);
  }
  if (pairs.length !== 18 || pairByBlockSlot.size !== 18) {
    return { status: 'BLOCKED', reason: 'exactly one matched pair in each of 18 block/slot cells is required', assignments: 0, p_value_one_sided: null };
  }
  const observedOrder = plan.design.profile_order_by_block.map((row) => row.profile_order);
  const profileOrders = permutations(PROFILES);
  if (observedOrder.length !== 6 || profileOrders.some((order) => !observedOrder.some((actual) => jsonEqual(actual, order)))) {
    return { status: 'BLOCKED', reason: 'frozen plan does not contain each of the six profile permutations once', assignments: 0, p_value_one_sided: null };
  }
  const statisticsFor = (orders) => {
    let activeSum = 0;
    let offSum = 0;
    for (let blockIndex = 0; blockIndex < 6; blockIndex++) {
      for (let slot = 1; slot <= 3; slot++) {
        const pair = pairByBlockSlot.get((blockIndex + 1) + ':' + slot);
        const assignedProfile = orders[blockIndex][slot - 1];
        const activeMargin = profileMargin(pair.active_correlations_by_profile, assignedProfile);
        const offMargin = profileMargin(pair.off_correlations_by_profile, assignedProfile);
        if (!Number.isFinite(activeMargin) || !Number.isFinite(offMargin)) return null;
        activeSum += activeMargin;
        offSum += offMargin;
      }
    }
    return {
      active_mean: activeSum / 18,
      off_mean: offSum / 18,
      difference_mean: (activeSum - offSum) / 18,
    };
  };
  const observed = statisticsFor(observedOrder);
  if (!observed || !Number.isFinite(observed.difference_mean)) {
    return { status: 'BLOCKED', reason: 'primary profile-margin statistic is incomplete', assignments: 0, p_value_one_sided: null };
  }
  let assignments = 0;
  let atLeastObserved = 0;
  let atLeastActive = 0;
  for (const candidate of permutations(profileOrders)) {
    const statistic = statisticsFor(candidate);
    if (!statistic || !Number.isFinite(statistic.difference_mean)) {
      return { status: 'BLOCKED', reason: 'a randomized profile-label assignment is incomplete', assignments: 0, p_value_one_sided: null };
    }
    if (statistic.active_mean >= observed.active_mean - 1e-12) atLeastActive++;
    if (statistic.difference_mean >= observed.difference_mean - 1e-12) atLeastObserved++;
    assignments++;
  }
  if (assignments !== 720) fail('internal profile-order randomization count mismatch');
  return {
    status: 'COMPUTED',
    statistic_mean_active_profile_margin: observed.active_mean,
    statistic_mean_off_profile_margin: observed.off_mean,
    statistic_mean_active_minus_off_profile_margin: observed.difference_mean,
    assignments,
    p_value_active_profile_margin_one_sided: atLeastActive / assignments,
    p_value_one_sided: atLeastObserved / assignments,
    role: 'PRIMARY_PROFILE_SPECIFIC_SHAPE_TEST',
    null: 'the six possible three-profile orders were assigned uniformly without replacement to six blocks; source-off paired margins are subtracted under the same frozen label assignment',
    interpretation_limit: 'one held-out session and the frozen historical templates; does not calibrate RF output, sample cadence, or transfer function',
  };
}

function profileSpecificityGateStatus(randomization) {
  if (randomization?.status !== 'COMPUTED' || !Number.isFinite(randomization.p_value_one_sided)) return 'BLOCKED';
  return randomization.statistic_mean_active_profile_margin > 0
    && randomization.statistic_mean_active_minus_off_profile_margin > 0
    && randomization.p_value_active_profile_margin_one_sided <= 0.05
    && randomization.p_value_one_sided <= 0.05 ? 'PASS' : 'FAIL';
}

function analyzeHoldout(planFile, manifestFile, templatesFile, synthesisRoot) {
  const planRead = readJson(planFile);
  const manifestRead = readJson(manifestFile);
  const templatesRead = readJson(templatesFile);
  const plan = planRead.value;
  const manifest = manifestRead.value;
  const templatesArtifact = templatesRead.value;
  validatePlan(plan);
  const planHash = canonicalTextSha256(planRead.bytes);
  if (manifest.schema !== 'sdr8266-e4-prospective-holdout-captures-v1'
    || manifest.plan_sha256?.toLowerCase() !== planHash.toLowerCase()) {
    fail('capture manifest does not pin this preregistered schedule');
  }
  const sessionTimes = validateSession(manifest.session, synthesisRoot, planHash);
  if (templatesArtifact.schema !== 'sdr8266-e4-prospective-reference-templates-v1'
    || templatesArtifact.synthesis_revision !== EXPECTED_REVISION
    || templatesArtifact.template_value_sha256 !== templateValueHash(templatesArtifact.templates)
    || canonicalTextSha256(templatesRead.bytes) !== plan.reference_template_sha256) {
    fail('frozen reference templates are invalid or not pinned to the old source corpus');
  }
  for (const profile of PROFILES) {
    if (!Array.isArray(templatesArtifact.templates?.[profile]) || templatesArtifact.templates[profile].length !== 24
      || !templatesArtifact.templates[profile].every(Number.isFinite)) fail('invalid frozen template for profile ' + profile);
  }
  if (!Array.isArray(manifest.records) || manifest.records.length !== plan.schedule.length) {
    fail('capture manifest must contain all 36 planned records');
  }
  const oldRaw = new Set(templatesArtifact.old_capture_exclusion_ledger.map((row) => row.raw_sha256.toLowerCase()));
  const oldMetadata = new Set(templatesArtifact.old_capture_exclusion_ledger.map((row) => row.metadata_sha256.toLowerCase()));
  const oldSidecars = new Set(templatesArtifact.old_capture_exclusion_ledger.map((row) => row.sidecar_sha256.toLowerCase()));
  const oldPaths = new Set(templatesArtifact.old_capture_exclusion_ledger.flatMap((row) => [row.raw_path, row.metadata_path, row.sidecar_path]));
  const usedRaw = new Set();
  const usedSidecars = new Set();
  const usedMetadata = new Set();
  const usedSourceStates = new Set();
  const usedSourceStateHashes = new Set();
  const usedBindings = new Set();
  const usedPaths = new Set();
  const parsed = [];
  let previousCompletedMs = 0;
  for (const [index, planned] of plan.schedule.entries()) {
    const record = manifest.records[index];
    if (!record || record.capture_id !== planned.capture_id || record.sequence !== planned.sequence
      || record.block !== planned.block || record.pair_index_in_block !== planned.pair_index_in_block
      || record.profile !== planned.profile || record.role !== planned.role
      || record.pair_id !== planned.pair_id || record.active_first !== planned.active_first) {
      fail('capture manifest row does not match frozen schedule at sequence ' + planned.sequence);
    }
    if (!record.raw || !record.sidecar || !record.metadata || !record.source_state || !record.binding) {
      fail('missing raw, metadata, capture sidecar, source-state, or acquisition-binding reference for ' + planned.capture_id);
    }
    const raw = readPinned(synthesisRoot, record.raw.path, record.raw.sha256);
    const rawHash = sha256(raw.bytes).toLowerCase();
    const sidecar = readPinned(synthesisRoot, record.sidecar.path, record.sidecar.sha256);
    const sidecarHash = sha256(sidecar.bytes).toLowerCase();
    const metadataRead = readPinned(synthesisRoot, record.metadata.path, record.metadata.sha256);
    const metadataHash = sha256(metadataRead.bytes).toLowerCase();
    const sourceStateRead = readPinned(synthesisRoot, record.source_state.path, record.source_state.sha256);
    const sourceState = JSON.parse(sourceStateRead.bytes.toString('utf8'));
    const bindingRead = readPinned(synthesisRoot, record.binding.path, record.binding.sha256);
    const bindingHash = sha256(bindingRead.bytes).toLowerCase();
    const binding = JSON.parse(bindingRead.bytes.toString('utf8'));
    if (oldRaw.has(rawHash) || oldMetadata.has(rawHash) || oldSidecars.has(rawHash)
      || oldRaw.has(metadataHash) || oldMetadata.has(metadataHash) || oldSidecars.has(metadataHash)
      || oldRaw.has(sidecarHash) || oldMetadata.has(sidecarHash) || oldSidecars.has(sidecarHash)
      || oldPaths.has(record.raw.path) || oldPaths.has(record.metadata.path) || oldPaths.has(record.sidecar.path)) {
      fail('prospective holdout overlaps an old capture identity');
    }
    if (usedRaw.has(rawHash) || usedSidecars.has(sidecarHash) || usedMetadata.has(metadataHash)) {
      fail('duplicate raw, E4 metadata, or capture-sidecar hash in holdout');
    }
    if (usedPaths.has(record.raw.path) || usedPaths.has(record.sidecar.path)
      || usedPaths.has(record.metadata.path) || usedPaths.has(record.source_state.path)
      || usedPaths.has(record.binding.path)) fail('duplicate capture evidence path in holdout');
    const sourceStateHash = sha256(sourceStateRead.bytes).toLowerCase();
    if (usedSourceStates.has(record.source_state.path) || usedSourceStateHashes.has(sourceStateHash)
      || usedBindings.has(bindingHash)
      || record.source_state.phase !== (planned.role === 'active' ? 'post_active' : 'off_capture')
      || record.source_state.device_alias !== 'Board B') {
      fail('source-state receipt is repeated or recorded at the wrong phase for ' + planned.capture_id);
    }
    if (bindingHash === sourceStateHash) fail('source-state and capture-binding receipts must be distinct artifacts');
    usedRaw.add(rawHash);
    usedSidecars.add(sidecarHash);
    usedMetadata.add(metadataHash);
    usedSourceStates.add(record.source_state.path);
    usedSourceStateHashes.add(sourceStateHash);
    usedBindings.add(bindingHash);
    usedPaths.add(record.raw.path);
    usedPaths.add(record.sidecar.path);
    usedPaths.add(record.metadata.path);
    usedPaths.add(record.source_state.path);
    usedPaths.add(record.binding.path);
    if (raw.bytes.length !== 1024 * 4) fail('E4 raw capture must contain exactly 1024 little-endian u32 values: ' + planned.capture_id);
    const capture = JSON.parse(sidecar.bytes.toString('utf8'));
    const receiverMetadata = validateReceiverSidecar(capture, record, rawHash, synthesisRoot);
    const bindingTimes = validateCaptureBinding(binding, record, planned, planHash,
      receiverMetadata.metadata, sourceStateHash, planned.capture_id);
    if (bindingTimes.startedMs <= previousCompletedMs) {
      fail('acquisition binding timestamps are out of sequence at ' + planned.capture_id);
    }
    if (bindingTimes.startedMs < sessionTimes.preflightMs || bindingTimes.completedMs > sessionTimes.postrunMs) {
      fail('capture timestamp falls outside the pinned preflight/postrun session for ' + planned.capture_id);
    }
    previousCompletedMs = bindingTimes.completedMs;
    if (planned.role === 'active') validateActiveControl(capture, planned);
    else if (capture.transmission_control != null || capture.transmitter_state_verified_off !== true) {
      fail('source-off row lacks positive transmitter-off metadata: ' + planned.capture_id);
    }
    validateRowSourceState(sourceState, planned, capture.transmission_control || null);
    const samples = decode(raw.bytes, 'e4u32');
    let receiver = null;
    let fitError = null;
    try {
      receiver = preambleReceiver(samples, receiverMetadata.sampleRate, RECEIVER_OPTIONS);
    } catch (error) {
      fitError = String(error?.message || error);
    }
    const completeFit = Array.isArray(receiver?.levels) && receiver.levels.length === 40
      && Number.isFinite(receiver.threshold) && Number.isFinite(receiver.mark_minus_space)
      && receiver.mark_minus_space !== 0;
    const tail = completeFit
      ? normalizePayloadTail(receiver.levels, receiver.threshold, receiver.mark_minus_space)
      : null;
    const frame = completeFit ? decodeFittedFrame(receiver.levels, receiver.threshold, receiver.mark_minus_space) : null;
    const expectedFrame = PROFILE_FRAMES[planned.profile];
    parsed.push({
      ...planned,
      raw_path: record.raw.path,
      raw_sha256: rawHash,
      sidecar_path: record.sidecar.path,
      sidecar_sha256: sidecarHash,
      metadata_path: record.metadata.path,
      metadata_sha256: metadataHash,
      source_state_path: record.source_state.path,
      source_state_sha256: sha256(sourceStateRead.bytes).toLowerCase(),
      binding_path: record.binding.path,
      binding_sha256: bindingHash,
      sample_count: samples.length,
      sample_rate_hz_reported: receiverMetadata.sampleRate,
      raw_scalar: rawScalarSummary(samples),
      header_fit: completeFit ? {
        candidates: receiver.candidates,
        start_sample: receiver.frame_start_sample,
        period_samples: receiver.period_samples,
        clock_factor: receiver.clock_factor,
        score: receiver.preamble_sync_correlation,
        header_errors: receiver.header_errors,
        accepted: receiver.header_accepted,
        threshold: receiver.threshold,
        mark_minus_space: receiver.mark_minus_space,
      } : null,
      fit_error: fitError,
      fit_complete: completeFit,
      decoded_frame_hex: frame?.frame_hex ?? null,
      decoded_crc_valid: frame?.crc_valid ?? null,
      exact_expected_frame_and_crc: Boolean(frame && frame.frame_hex === expectedFrame && frame.crc_valid),
      shape_correlation_to_profile_template: tail ? pearson(tail, templatesArtifact.templates[planned.profile]) : null,
      shape_correlations_by_profile_template: tail ? Object.fromEntries(PROFILES.map((profile) =>
        [profile, pearson(tail, templatesArtifact.templates[profile])])) : null,
      shape_correlation_to_wrong_profile_templates: tail ? Object.fromEntries(PROFILES.filter((profile) => profile !== planned.profile)
        .map((profile) => [profile, pearson(tail, templatesArtifact.templates[profile])])) : null,
    });
  }
  const pairRows = new Map();
  for (const record of parsed) {
    if (!pairRows.has(record.pair_id)) pairRows.set(record.pair_id, []);
    pairRows.get(record.pair_id).push(record);
  }
  const pairResults = [];
  for (const [pairId, members] of pairRows) {
    members.sort((a, b) => a.sequence - b.sequence);
    if (members.length !== 2 || members[0].role === members[1].role) fail('invalid matched pair ' + pairId);
    const active = members.find((row) => row.role === 'active');
    const off = members.find((row) => row.role === 'off');
    pairResults.push({
      pair_id: pairId,
      block: active.block,
      pair_index_in_block: active.pair_index_in_block,
      profile: active.profile,
      active_first: active.active_first,
      active_correlation: active.shape_correlation_to_profile_template,
      off_correlation: off.shape_correlation_to_profile_template,
      active_minus_off: Number.isFinite(active.shape_correlation_to_profile_template)
        && Number.isFinite(off.shape_correlation_to_profile_template)
        ? active.shape_correlation_to_profile_template - off.shape_correlation_to_profile_template : null,
      active_minus_wrong_profile_max: active.shape_correlation_to_wrong_profile_templates
        && Object.values(active.shape_correlation_to_wrong_profile_templates).every(Number.isFinite)
        ? active.shape_correlation_to_profile_template - Math.max(...Object.values(active.shape_correlation_to_wrong_profile_templates)) : null,
      active_correlations_by_profile: active.shape_correlations_by_profile_template,
      off_correlations_by_profile: off.shape_correlations_by_profile_template,
      first_score: members[0].shape_correlation_to_profile_template,
      second_score: members[1].shape_correlation_to_profile_template,
      active_score: active.shape_correlation_to_profile_template,
      off_score: off.shape_correlation_to_profile_template,
      active_raw_mean: active.raw_scalar.mean,
      off_raw_mean: off.raw_scalar.mean,
      active_raw_rms: active.raw_scalar.rms,
      off_raw_rms: off.raw_scalar.rms,
      active_to_off_raw_rms_ratio: off.raw_scalar.rms > 0 ? active.raw_scalar.rms / off.raw_scalar.rms : null,
      active_exact_frame_and_crc: active.exact_expected_frame_and_crc,
      off_exact_expected_frame_and_crc: off.exact_expected_frame_and_crc,
    });
  }
  pairResults.sort((a, b) => a.block - b.block || a.profile - b.profile);
  const sourceAssociation = exactBalancedRandomization(pairResults);
  const profileRandomization = exactProfileOrderRandomization(pairResults, plan);
  const byProfile = PROFILES.map((profile) => {
    const rows = pairResults.filter((row) => row.profile === profile);
    return {
      profile,
      pairs: rows.length,
      active_exact_frame_and_crc: rows.filter((row) => row.active_exact_frame_and_crc).length,
      off_exact_expected_frame_and_crc: rows.filter((row) => row.off_exact_expected_frame_and_crc).length,
      active_minus_off_median: median(rows.map((row) => row.active_minus_off).filter(Number.isFinite)),
      active_minus_wrong_profile_max_median: median(rows.map((row) => row.active_minus_wrong_profile_max).filter(Number.isFinite)),
    };
  });
  const validShapePairs = pairResults.filter((row) => Number.isFinite(row.active_minus_off)).length;
  const shapeGate = validShapePairs === 18 ? profileSpecificityGateStatus(profileRandomization) : 'BLOCKED';
  return {
    schema: 'sdr8266-e4-prospective-holdout-replay-v1',
    claim_class: 'PROSPECTIVE_SINGLE_SESSION_OWNED_SOURCE_COMPARISON',
    physical_operations: 'CAPTURES_SUPPLIED_BY_OPERATOR',
    hardware_accessed_by_replay: false,
    radio_emission_by_replay: false,
    plan_sha256: planHash,
    template_artifact_sha256: canonicalTextSha256(templatesRead.bytes),
    input_counts: { records: parsed.length, active: parsed.filter((row) => row.role === 'active').length, off: parsed.filter((row) => row.role === 'off').length },
    integrity_gate: 'PASS',
    source_state_gate: 'PASS',
    exact_frame_recovery: {
      interpretation: 'per-record header-fit threshold decode and expected 40-bit frame plus CRC; counts are reported separately from shape scores',
      active_exact_frame_and_crc: parsed.filter((row) => row.role === 'active' && row.exact_expected_frame_and_crc).length,
      active_records: 18,
      off_exact_expected_frame_and_crc: parsed.filter((row) => row.role === 'off' && row.exact_expected_frame_and_crc).length,
      off_records: 18,
    },
    shape_gate: {
      status: validShapePairs === 18 ? shapeGate : 'BLOCKED',
      criterion: 'PRIMARY: over the 720 assignments of six profile permutations to blocks, both one-sided p_active for the active mean correct-minus-best-wrong margin and p_difference for active-minus-off mean margin must be <= 0.05; both observed means must be positive',
      valid_matched_pairs: validShapePairs,
      profile_specificity_randomization: profileRandomization,
      secondary_source_state_association: sourceAssociation,
      by_profile: byProfile,
    },
    interpretation_limits: [
      'profile templates were frozen from the prior randomized-matrix corpus; holdout records never train or refit them',
      'all fits use the same fixed header-only receiver on active and source-off records; expected tails and CRC are examined only after fitting',
      'sample-index-derived shape does not establish calibrated sample cadence, RF frequency, calibrated amplitude, generic I/Q semantics, EIRP, or receiver transfer function',
      'one session at the recorded 31 cm antenna-centre spacing and 29 cm PCB edge gap does not isolate geometry, cable route, or session effects',
    ],
    records: parsed,
    matched_pairs: pairResults,
  };
}

function writeNewJson(output, value) {
  const destination = path.resolve(labRoot, output);
  fs.mkdirSync(path.dirname(destination), { recursive: true });
  fs.writeFileSync(destination, JSON.stringify(value, null, 2) + '\n', { encoding: 'utf8', flag: 'wx' });
  return destination;
}

function selfTest() {
  let checks = 0;
  const check = (condition, message) => {
    checks++;
    if (!condition) fail(message);
  };
  const throws = (operation) => {
    try {
      operation();
      return false;
    } catch {
      return true;
    }
  };
  const plan = makePlan(20261203);
  check(validatePlan(plan), 'generated plan validates itself');
  check(plan.schedule.length === 36 && plan.design.matched_pairs === 18, 'six-block plan has 36 captures and 18 matched pairs');
  check(PROFILES.every((profile) => plan.schedule.filter((row) => row.profile === profile && row.role === 'active').length === 6),
    'each profile has six active captures');
  check(PROFILES.every((profile) => plan.schedule.filter((row) => row.profile === profile && row.role === 'off').length === 6),
    'each profile has six matched source-off captures');
  check(PROFILES.every((profile) => plan.randomization.constrained_active_first_counts_by_profile[profile] === 3),
    'within-pair order is balanced 3/3 for each profile');
  check(permutations(PROFILES).every((permutation) => plan.design.profile_order_by_block.some((row) => jsonEqual(row.profile_order, permutation))),
    'all six profile orders occur once');
  check(throws(() => makePlan(0)), 'zero randomization seed is rejected');
  const changed = structuredClone(plan);
  changed.schedule[0].role = 'off';
  check(throws(() => validatePlan(changed)), 'modified schedule is rejected');
  const validState = { ...EXPECTED_TX_OFF };
  txOffState(validState, 'fixture');
  const badState = { ...EXPECTED_TX_OFF, tx_window_ms: 1 };
  check(throws(() => txOffState(badState, 'fixture')), 'nonzero TX window fails the source-off check');
  const profiles = Object.fromEntries(PROFILES.map((profile) => [profile, profile + 1]));
  const levels = [];
  for (const byteText of PROFILE_FRAMES[0].match(/../g)) {
    const byte = Number.parseInt(byteText, 16);
    for (let shift = 7; shift >= 0; shift--) levels.push((byte >> shift) & 1 ? 3 : -2);
  }
  const decoded = decodeFittedFrame(levels, 0.5, 2.5);
  check(decoded?.frame_hex === PROFILE_FRAMES[0] && decoded.crc_valid, 'header-derived polarity decode recovers a fixed CRC frame');
  check(pearson(profiles[0], profiles[1]) === null, 'invalid correlation input returns null');
  const pairRows = plan.schedule.reduce((all, row) => {
    if (!all.has(row.pair_id)) all.set(row.pair_id, []);
    all.get(row.pair_id).push(row);
    return all;
  }, new Map());
  const syntheticPairs = [];
  for (const [pairId, members] of pairRows) {
    const active = members.find((row) => row.role === 'active');
    const off = members.find((row) => row.role === 'off');
    const activeScore = 0.9 + active.block * 0.001 + active.profile * 0.0001;
    const offScore = 0.1 + off.block * 0.0001;
    syntheticPairs.push({
      pair_id: pairId,
      block: active.block,
      profile: active.profile,
      active_first: active.active_first,
      first_score: active.active_first ? activeScore : offScore,
      second_score: active.active_first ? offScore : activeScore,
      active_score: activeScore,
      off_score: offScore,
    });
  }
  const randomization = exactBalancedRandomization(syntheticPairs);
  check(randomization.status === 'COMPUTED' && randomization.assignments === 8000, 'exact allocation test enumerates all 8,000 constrained assignments');
  check(randomization.statistic_mean_active_minus_off > 0 && randomization.p_value_one_sided <= 0.05,
    'synthetic strong active/off shape difference passes the preregistered exact test');
  const tied = syntheticPairs.map((pair) => ({ ...pair, first_score: 0.5, second_score: 0.5, active_score: 0.5, off_score: 0.5 }));
  check(exactBalancedRandomization(tied).p_value_one_sided === 1, 'ties do not create an anti-conservative result');
  check(exactBalancedRandomization(syntheticPairs.slice(1)).status === 'BLOCKED', 'incomplete pair set blocks exact inference');
  const genericPatternPairs = [];
  for (const [pairId, members] of pairRows) {
    const active = members.find((row) => row.role === 'active');
    const off = members.find((row) => row.role === 'off');
    const activeScores = Object.fromEntries(PROFILES.map((profile) => [profile, 0.9 + active.block * 0.0001]));
    const offScores = Object.fromEntries(PROFILES.map((profile) => [profile, 0.1 + off.block * 0.0001]));
    genericPatternPairs.push({
      pair_id: pairId,
      block: active.block,
      pair_index_in_block: active.pair_index_in_block,
      profile: active.profile,
      active_first: active.active_first,
      first_score: active.active_first ? activeScores[active.profile] : offScores[active.profile],
      second_score: active.active_first ? offScores[active.profile] : activeScores[active.profile],
      active_score: activeScores[active.profile],
      off_score: offScores[active.profile],
      active_correlations_by_profile: activeScores,
      off_correlations_by_profile: offScores,
    });
  }
  const genericSource = exactBalancedRandomization(genericPatternPairs);
  const genericProfile = exactProfileOrderRandomization(genericPatternPairs, plan);
  check(genericSource.status === 'COMPUTED' && genericSource.p_value_one_sided <= 0.05,
    'generic active-only pattern passes only the secondary source-state association');
  check(genericProfile.status === 'COMPUTED' && genericProfile.statistic_mean_active_profile_margin === 0
    && genericProfile.statistic_mean_active_minus_off_profile_margin === 0
    && genericProfile.p_value_one_sided === 1,
  'generic active pattern without profile specificity fails the primary assignment test');
  check(profileSpecificityGateStatus(genericProfile) === 'FAIL',
    'generic active pattern fails the composite profile-specificity gate');
  const offInversionPairs = [];
  for (const [pairId, members] of pairRows) {
    const active = members.find((row) => row.role === 'active');
    const off = members.find((row) => row.role === 'off');
    const activeScores = Object.fromEntries(PROFILES.map((profile) => [profile, 0.9]));
    const offScores = Object.fromEntries(PROFILES.map((profile) => [profile, profile === active.profile ? 0.2 : 0.7]));
    offInversionPairs.push({
      pair_id: pairId,
      block: active.block,
      pair_index_in_block: active.pair_index_in_block,
      profile: active.profile,
      active_first: active.active_first,
      active_correlations_by_profile: activeScores,
      off_correlations_by_profile: offScores,
    });
  }
  const offInversion = exactProfileOrderRandomization(offInversionPairs, plan);
  check(offInversion.statistic_mean_active_profile_margin === 0
    && offInversion.statistic_mean_active_minus_off_profile_margin > 0
    && offInversion.p_value_one_sided <= 0.05,
  'off-only label inversion can make the randomization significant without active specificity');
  check(profileSpecificityGateStatus(offInversion) === 'FAIL',
    'off-only label inversion cannot pass the composite active profile-specificity gate');
  const weakActiveOffInversion = offInversionPairs.map((pair) => ({ ...pair,
    active_correlations_by_profile: Object.fromEntries(PROFILES.map((profile) => [
      profile,
      pair.block === 1 && pair.pair_index_in_block === 1 && profile === plan.design.profile_order_by_block[0].profile_order[0]
        ? 0.501 : 0.5,
    ])),
  }));
  const weakActiveProfile = exactProfileOrderRandomization(weakActiveOffInversion, plan);
  check(weakActiveProfile.statistic_mean_active_profile_margin > 0
    && weakActiveProfile.p_value_active_profile_margin_one_sided > 0.05
    && weakActiveProfile.statistic_mean_active_minus_off_profile_margin > 0
    && weakActiveProfile.p_value_one_sided <= 0.05,
  'off inversion can make the difference test significant while weak positive active specificity is not');
  check(profileSpecificityGateStatus(weakActiveProfile) === 'FAIL',
    'difference significance plus a tiny positive active margin cannot pass without active-only randomization support');
  return { status: 'PASS', checks };
}

function verifyEqual(actual, expectedPath) {
  const expected = JSON.parse(fs.readFileSync(path.resolve(labRoot, expectedPath), 'utf8'));
  if (!jsonEqual(actual, expected)) fail('generated output differs from frozen receipt: ' + expectedPath);
}

function main(args) {
  const [mode, output, ...rest] = args;
  if (mode === 'self-test' && args.length === 1) {
    console.log(JSON.stringify(selfTest()));
    return;
  }
  if (mode === 'plan' && rest.length >= 1 && rest.length <= 3) {
    const [seedText, flag, expectedPath] = rest;
    const seed = Number(seedText);
    const plan = makePlan(seed);
    validatePlan(plan);
    if (flag) {
      if (flag !== '--verify' || !expectedPath) fail('expected --verify EXPECTED.json');
      verifyEqual(plan, expectedPath);
    }
    const destination = writeNewJson(output, plan);
    console.log('Wrote frozen 36-capture schedule to ' + path.relative(labRoot, destination));
    return;
  }
  if (mode === 'templates' && rest.length >= 1 && rest.length <= 3) {
    const [synthesisRoot, flag, expectedPath] = rest;
    if (flag && (flag !== '--verify' || !expectedPath)) fail('expected --verify EXPECTED.json');
    const artifact = buildTemplates(path.resolve(labRoot, synthesisRoot));
    if (flag) verifyEqual(artifact, expectedPath);
    const destination = writeNewJson(output, artifact);
    console.log('Wrote source-pinned frozen templates from ' + artifact.active_template_sources.length + ' old active captures');
    return;
  }
  if (mode === 'replay' && rest.length === 4) {
    const [planFile, manifestFile, templatesFile, synthesisRoot] = rest;
    const report = analyzeHoldout(
      path.resolve(labRoot, planFile),
      path.resolve(labRoot, manifestFile),
      path.resolve(labRoot, templatesFile),
      path.resolve(labRoot, synthesisRoot),
    );
    const destination = writeNewJson(output, report);
    console.log('Wrote verified prospective E4 replay for ' + report.input_counts.records + ' captures to ' + path.relative(labRoot, destination));
    return;
  }
  fail('usage: e4_prospective_holdout.mjs self-test | plan OUTPUT.json SEED [--verify EXPECTED.json] | templates OUTPUT.json SYNTHESIS_ROOT [--verify EXPECTED.json] | replay OUTPUT.json PLAN.json MANIFEST.json TEMPLATES.json SYNTHESIS_ROOT');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main(process.argv.slice(2));

export {
  EXPECTED_TX_OFF,
  PROFILE_FRAMES,
  RECEIVER_OPTIONS,
  analyzeHoldout,
  buildTemplates,
  decodeFittedFrame,
  exactBalancedRandomization,
  makePlan,
  pearson,
  selfTest,
  txOffState,
  validatePlan,
};
