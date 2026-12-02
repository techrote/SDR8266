'use strict';
const C=require('./core.js');
const qualify=function qualify(C){
 const equal=(a,b)=>a.length===b.length&&a.every((x,i)=>x===b[i]);const check=(b,m)=>{if(!b)throw Error(m)};let cases=0;const report=[];
 let seed=42;function rnd(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed>>>16}
 const sets=[Uint32Array.from({length:8197},()=>rnd()),Uint32Array.from({length:8197},(_,i)=>i%2?C.Q:0),Uint32Array.from({length:8197},()=>C.Q/2),Uint32Array.from({length:8197},(_,i)=>i%65537)];
 for(const mode of C.MODES)for(const a of sets){let x=C.encode(a,mode,16,123,8197);for(const n of [1,7,31,4093]){let y=C.encode(a,mode,16,123,n);check(equal(x.bytes,y.bytes)&&x.count===y.count,mode+" partition");cases++}let d=C.dictionary(x),z=C.undictionary(d.bytes);check(equal(x.bytes,z.bytes)&&x.count===z.count,"dictionary roundtrip");cases++}
 for(const a of sets){let p=C.encode(a),bits=C.unpack(p),sum=0,previous=0;for(let i=0;i<a.length;i++){sum+=a[i];let v=Math.floor(sum/C.Q);check(bits[i]===v-previous,"independent cumulative SD1");previous=v}cases++}
 for(const mode of ["sd1","sd2"]){let e=new C.Encoder(mode),sum=0,source=0;for(let j=0;j<256;j++){let a=Uint32Array.from({length:4096},(_,i)=>Math.round(C.Q*(.5+.45*Math.sin((j*4096+i)*.017))));let b=e.push(a);for(let i=0;i<b.length;i++){sum+=b[i];source+=a[i]}}check(Math.abs(sum-source/C.Q)<10,"long-run DC");check(e.peak<=4*C.Q,"long-run state");e.finish();report.push({mode,samples:e.total,peakQ16:e.peak,areaError:sum-source/C.Q});cases++}
 for(const mode of C.MODES)for(const cycles of [3,31,97]){const n=2048,src=Float64Array.from({length:n},(_,i)=>.5+.35*Math.sin(2*Math.PI*cycles*i/n)),q=C.repeat(C.levels(src),16);let p=C.encode(q,mode),rec=C.reconstruct(p,16),m=C.metrics(C.average(q,16),rec),t=C.toneMetrics(rec,cycles);check(Number.isFinite(m.rms)&&m.rms<.2,"fidelity sanity");report.push({mode,cycles,n,group:16,rms:m.rms,snrDb:m.snrDb,lowQuarterError:m.lowQuarterError,thd:t.thd,sinadDb:t.sinadDb,amplitude:t.amplitude,storedBytes:C.dictionary(p).storedBytes,packedBytes:p.bytes.length});cases++}
 for(const malformed of [{bytes:Uint8Array.of(1),count:1},{bytes:Uint8Array.of(0),count:9}]){let rejected=false;try{C.unpack(malformed)}catch(e){rejected=true}check(rejected,"bad padding/length accepted");cases++}
 let e=new C.Encoder("sd1");e.finish();let rejected=false;try{e.push(Uint32Array.of(1))}catch(x){rejected=true}check(rejected,"closed encoder accepted input");cases++;
 return {cases,report}
};
const result=qualify(C); console.log(JSON.stringify(result,null,2));
