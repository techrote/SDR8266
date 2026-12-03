import fs from 'node:fs';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { selfTest as selfTestCore } from './core.mjs';
import { selfTestAffine } from './e4_affine.mjs';
import { selfTest as selfTestRepeatShape } from './repeat_shape.mjs';

const source = fs.readFileSync(new URL('./core.mjs', import.meta.url), 'utf8')
  .replace(/\nexport \{[^}]+\};\s*$/, '');
const html = fs.readFileSync(new URL('./workbench.html', import.meta.url), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
assert.ok(script.includes(source), 'embedded core differs');
new vm.Script(script);

console.log(JSON.stringify({
  core: selfTestCore(),
  e4Affine: selfTestAffine(),
  e4RepeatShape: selfTestRepeatShape(),
}, null, 2));
