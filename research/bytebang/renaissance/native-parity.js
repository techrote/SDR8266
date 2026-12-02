"use strict";
const {execFileSync}=require("node:child_process"),assert=require("node:assert/strict"),C=require("./core.js");
const lines=execFileSync(process.argv[2],{encoding:"utf8"}).trim().split(/\r?\n/);
assert.equal(lines.length,7);let seed=42;
let q=Uint32Array.from({length:8197},()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed>>>16});
for(let i=0;i<6;i++){
 let expected=C.encode(q,C.MODES[i],16,123);
 assert.equal(lines[i],i+" "+Buffer.from(expected.bytes).toString("hex"));
}
assert.match(lines[6],/^state_bytes \d+$/);
console.log("C++ / JS packed parity: 6 modes x 8197 bits, "+lines[6]);
