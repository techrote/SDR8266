/** Analytical observability counterexamples. MODELS, never hardware measurements. */
export function wrapCycles(x){if(!Number.isFinite(x))throw Error("finite cycles required");return ((x+0.5)%1+1)%1-0.5;}
export function normalizedBeat(sourceHz,loHz,sampleHz){if(![sourceHz,loHz,sampleHz].every(Number.isFinite)||sampleHz<=0)throw Error("clock domain");return wrapCycles((sourceHz-loHz)/sampleHz);}
export function toneDcGramCondition(cyclesPerRecord,samples=2048){
 if(!Number.isFinite(cyclesPerRecord)||!Number.isInteger(samples)||samples<2)throw Error("Gram domain");
 let re=0,im=0;for(let n=0;n<samples;n++){const p=2*Math.PI*cyclesPerRecord*n/samples;re+=Math.cos(p);im+=Math.sin(p);}
 const c=Math.min(1,Math.hypot(re,im)/samples),den=1-c;
 const condition=den<=Number.EPSILON?null:(1+c)/den;
 return {cycles_per_record:cyclesPerRecord,samples,normalized_column_correlation:c,condition_number:condition,condition_kind:"Gram matrix",design_matrix_condition_number:condition===null?null:Math.sqrt(condition),nominal_phase_aperture_degrees:360*Math.abs(cyclesPerRecord),first_to_last_sample_phase_degrees:360*Math.abs(cyclesPerRecord)*(samples-1)/samples,rank_deficient:den<=Number.EPSILON};
}
export function meanMoment(carrierCyclesPerWindow,samples=128,amplitude=1){
 if(!Number.isFinite(carrierCyclesPerWindow)||!Number.isFinite(amplitude)||!Number.isInteger(samples)||samples<2)throw Error("moment domain");
 let re=0,im=0,energy=0;for(let n=0;n<samples;n++){const a=2*Math.PI*carrierCyclesPerWindow*n/samples;const x=amplitude*Math.cos(a),y=amplitude*Math.sin(a);re+=x;im+=y;energy+=x*x+y*y;}
 return {signed_mean_magnitude:Math.hypot(re,im)/samples,energy_mean:energy/samples};
}
export function queueRunway(extraBytes,positiveDriftBytesPerSecond){
 if(!Number.isFinite(extraBytes)||extraBytes<0||!Number.isFinite(positiveDriftBytesPerSecond)||positiveDriftBytesPerSecond<=0)throw Error("positive drift required");
 return extraBytes/positiveDriftBytesPerSecond;
}
export function selfTest(){
 let n=0;const close=(x,y,e=1e-9)=>{if(Math.abs(x-y)>e)throw Error("analytic oracle mismatch");n++;};
 close(wrapCycles(0.75),-0.25);close(wrapCycles(-0.75),0.25);
 const a=meanMoment(1);close(a.signed_mean_magnitude,0);close(a.energy_mean,1);
 const b=meanMoment(1,128,2);close(b.energy_mean,4);
 if(!toneDcGramCondition(0).rank_deficient)throw Error("DC rank");n++;
 close(toneDcGramCondition(1).condition_number,1,1e-10);
 close(toneDcGramCondition(1/512).condition_number,318728.5604,0.001);
 const s=2412010000,l=2412000000,f=125000,scale=40/26;
 close(normalizedBeat(s,l,f),normalizedBeat(s*scale,l*scale,f*scale),1e-10);
 close(normalizedBeat(s,l,f),normalizedBeat(s,l+f,f),1e-10);
 close(queueRunway(16384,4096),4);
 for(const call of [()=>queueRunway(1,0),()=>normalizedBeat(1,1,0),()=>toneDcGramCondition(1,1)]){let failed=false;try{call();}catch{failed=true;}if(!failed)throw Error("invalid-domain admission");n++;}
 return {tests:n,status:"PASS"};
}
export function models(){
 const rf=2412010000,lo=2412000000,fs=125000,k=40/26;
 return {schema:"sdr8266-observability-models-v1",claim_class:"MODEL",hardware_claims:false,
 gram_model:{equation:"Gram columns [1, exp(j*2*pi*r*n/N)], condition=(1+|mean(exp)|)/(1-|mean(exp)|).",
  cases:[0,1/512,1/64,0.25,0.5,1].map(r=>toneDcGramCondition(r)),
  consequence:"At the first nonzero point of a 1025-point +/-1-cycle grid, DC and tone are nearly collinear. A boundary fit is not a resolved physical frequency."},
 moment_model:{one_cycle:meanMoment(1),two_cycles:meanMoment(2),no_carrier:meanMoment(0),
  consequence:"An energy moment can retain ASK level while a signed complex mean cancels. This counterexample does not identify IQ_EST silicon semantics."},
 clock_model:{input_source_hz:rf,input_lo_hz:lo,input_sample_hz:fs,ratio_40_over_26:k,baseline_normalized_beat:normalizedBeat(rf,lo,fs),all_clocks_scaled_normalized_beat:normalizedBeat(rf*k,lo*k,fs*k),
  receiver_only_scaled_normalized_beat:normalizedBeat(rf,lo*k,fs*k),
  integer_sample_alias_normalized_beat:normalizedBeat(rf,lo+fs,fs),
  consequence:"Normalized sampled beat cannot identify an absolute frequency scale or resolve integer-sample aliases. A reference change needs independent sample/LO/source timing observations; computed ratios are not hardware tuning ranges and do not model analog or integration-window response."},
 queue_model:{extra_bytes:16384,descriptive_hybrid_drift_bytes_per_second:3493.8412744889533,conditional_extra_seconds:queueRunway(16384,3493.8412744889533),
  source:"evidence/derived/sdr-renaissance-001/s3-v8-telemetry.json",consequence:"Finite-window extrapolation assuming unchanged positive drift; not a prediction of actual future failure time."},
 tests:selfTest()};
}
// NODE_CLI
if(typeof process!=="undefined"&&process.argv[1]&&import.meta.url===(await import("node:url")).pathToFileURL(process.argv[1]).href){
 const fs=await import("node:fs"),path=await import("node:path");const out=process.argv[2];
 if(!out)throw Error("supply a new output path");
 fs.mkdirSync(path.dirname(out),{recursive:true});fs.writeFileSync(out,JSON.stringify(models(),null,2)+"\n",{flag:"wx"});console.log(JSON.stringify(selfTest()));
}
