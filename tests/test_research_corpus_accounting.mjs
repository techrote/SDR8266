import test from "node:test";
import assert from "node:assert/strict";
import { selfTest, physicalKind, summarizeSnapshots } from "../tools/research_corpus_accounting.mjs";
test("accounting deduplicates and rejects incomplete evidence",()=>assert.deepEqual(selfTest(),{tests:5,status:"PASS"}));
test("synthetic filenames cannot become physical observations",()=>{assert.equal(physicalKind("research/fixtures/cw.cf32"),null);assert.equal(physicalKind("evidence/physical/x.cf32"),"cf32");assert.equal(physicalKind("evidence/physical/x.json"),null);});
test("missing snapshots fail",()=>assert.throws(()=>summarizeSnapshots([])));
