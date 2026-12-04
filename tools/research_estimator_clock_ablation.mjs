import * as dsp from "./research_estimator_dsp.mjs";

export function fixedClockAblation(manifest,readBytes){
 const options={...manifest.receiver_options,clockSteps:1};
 const rows=manifest.receivers.map(row=>{
  const raw=readBytes(row.path);
  if(dsp.sha256(raw)!==row.sha256.toLowerCase()||raw.length!==4*row.sample_count)throw new Error("E4 identity/count mismatch "+row.path);
  const out=dsp.preambleReceiver(dsp.uint32LE(raw),row.sample_rate,options);
  return {label:row.label,role:row.role,profile:row.profile,path:row.path,sha256:row.sha256,
   period_samples:out.period_samples,frame_start_sample:out.frame_start_sample,header_correlation:out.preamble_sync_correlation,
   result:out.result,tail_hex:out.tail_hex,crc_valid:!!out.crc_valid_after_single_lock,
   exact_crc:!!out.crc_valid_after_single_lock&&out.tail_hex===row.expected.slice(4)};
 });
 const groups=[];
 for(const label of [...new Set(rows.map(r=>r.label))])for(const role of ["active","baseline"]){
  const sample=rows.filter(r=>r.label===label&&r.role===role);
  groups.push({label,role,count:sample.length,crc_valid:sample.filter(r=>r.crc_valid).length,exact_crc:sample.filter(r=>r.exact_crc).length});
 }
 return {schema:"sdr-renaissance-dsp-clock-ablation-v1",claim_class:"DERIVED-POSTHOC",hardware_accessed:false,radio_emission:false,
  source_commit:manifest.source_commit,algorithm:"preamble-only-1 with nominal symbol period held fixed",
  relation_to_primary:"Primary 61-period search and receipt are unchanged. This single follow-up was chosen after observing late-bit errors; no held-out-performance or optimality claim.",
  method:"All integer header starts searched; nominal period = reported E4 cadence times 30 ms; same 60% aperture, correlation cutoff, header errors, single tail/CRC decision. Expected tail used only for scoring.",
  groups,rows,synthetic:syntheticClockComparison()};
}
export function syntheticClockComparison(){
 const trials=[];
 for(const factor of [0.98,0.99,1,1.01,1.02])for(let profile=0;profile<3;profile++){
  let state=8266+100*profile;
  const random=()=>{state=(1664525*state+1013904223)>>>0;return state/4294967296;};
  const frame=dsp.PROFILES[profile],bits=dsp.bits(frame),fs=1000,period=fs*0.03*factor,n=1500,start=25;
  const raw=Array.from({length:n},(_,i)=>{const k=Math.floor((i-start)/period);return k>=0&&k<40?(bits[k]?3:1):0.2;});
  const samples=raw.map((_,i)=>{let v=0;for(let j=-4;j<=4;j++)v+=(5-Math.abs(j))*raw[Math.min(n-1,Math.max(0,i+j))];return v/25+(random()-0.5)*0.2;});
  const expected=frame.slice(2).map(v=>v.toString(16).padStart(2,"0")).join("");
  const searched=dsp.preambleReceiver(samples,fs),fixed=dsp.preambleReceiver(samples,fs,{clockSteps:1});
  trials.push({true_period_factor:factor,profile,searched_period_factor:searched.clock_factor,
   searched_tail:searched.tail_hex,fixed_tail:fixed.tail_hex,
   searched_exact_crc:!!searched.crc_valid_after_single_lock&&searched.tail_hex===expected,
   fixed_exact_crc:!!fixed.crc_valid_after_single_lock&&fixed.tail_hex===expected});
 }
 return {claim_class:"MODEL",method:"Five declared period factors, three immutable profiles. 1000 samples/s, frame start25,1500 samples,mark3/space1,idle0.2; symmetric nine-sample triangular smoothing weights1,2,3,4,5,4,3,2,1 divided25; bounded uniform noise+-0.1 using 32-bit LCG seed8266+100*profile.",
  interpretation:"Illustrates timing-prior tradeoff; not fitted to the physical receiver and not a measured oscillator distribution.",
  trials};
}

if(typeof process!=="undefined"&&process.argv[1]){
 const {pathToFileURL,fileURLToPath}=await import("node:url");
 const {resolve,dirname,join}=await import("node:path");
 if(import.meta.url===pathToFileURL(resolve(process.argv[1])).href){
  const fs=await import("node:fs/promises"),args=process.argv.slice(2),root=resolve(dirname(fileURLToPath(import.meta.url)),"..");
  const manifest=JSON.parse(await fs.readFile(join(root,"evidence/derived/sdr-renaissance-001/dsp-inputs.json"),"utf8"));
  const raw=new Map();for(const r of manifest.receivers)raw.set(r.path,await fs.readFile(join(root,r.path)));
  const receipt=fixedClockAblation(manifest,p=>raw.get(p));
  if(args[0]==="--verify"){
   const expected=JSON.parse(await fs.readFile(resolve(args[1]),"utf8"));
   const normalize=x=>typeof x==="number"?Math.round(x*1e8)/1e8:Array.isArray(x)?x.map(normalize):x&&typeof x==="object"?Object.fromEntries(Object.entries(x).map(([k,v])=>[k,normalize(v)])):x;
   if(JSON.stringify(normalize(receipt))!==JSON.stringify(normalize(expected)))throw new Error("clock ablation replay mismatch");
   console.log("Verified fixed-clock ablation.");
  }else if(args[0]==="--output"){
   await fs.writeFile(resolve(args[1]),JSON.stringify(receipt,null,2)+"\n",{encoding:"utf8",flag:"wx"});
  }else if(args.length)throw new Error("usage: --verify existing-receipt | --output new-receipt");
  else console.log(JSON.stringify(receipt,null,2));
 }
}
