import fs from 'node:fs';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { selfTest as selfTestCore } from './core.mjs';
import { selfTestAffine } from './e4_affine.mjs';
import { selfTestStateResponse } from './e4_state_response.mjs';
import { selfTest as selfTestRepeatShape } from './repeat_shape.mjs';
import { selfTest as selfTestRandomization } from './e4_randomization_replay.mjs';

const source = fs.readFileSync(new URL('./core.mjs', import.meta.url), 'utf8')
  .replace(/\nexport \{[^}]+\};\s*$/, '');
const html = fs.readFileSync(new URL('./workbench.html', import.meta.url), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const normalizeLineEndings = (text) => text.replace(/\r\n?/g, '\n');
assert.equal(normalizeLineEndings('a\r\nb'), normalizeLineEndings('a\nb'));
assert.ok(normalizeLineEndings(script).includes(normalizeLineEndings(source)), 'embedded core differs');
new vm.Script(script);

console.log(JSON.stringify({
  core: selfTestCore(),
  e4Affine: selfTestAffine(),
  e4StateResponse: selfTestStateResponse(),
  e4RepeatShape: selfTestRepeatShape(),
  e4ProfileLabelRandomization: selfTestRandomization(),
}, null, 2));
