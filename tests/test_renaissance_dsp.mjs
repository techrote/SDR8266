import * as dsp from "../tools/research_estimator_dsp.mjs";

export function runTests(){
 const passed=[];
 function check(name,fn){fn();passed.push(name);}
 function assert(value,message="assertion failed"){if(!value)throw new Error(message);}
 function near(a,b,tol=1e-10){assert(Math.abs(a-b)<=tol,JSON.stringify({a,b,tol}));}
 function throws(fn){let yes=false;try{fn();}catch{yes=true;}assert(yes,"expected rejection");}
 function wave(frame,fs=1000,start=25,n=1500){const b=dsp.bits(frame);return Array.from({length:n},(_,i)=>{const k=Math.floor((i-start)/(fs*0.03));return k>=0&&k<40?(b[k]?3:1):0.2;});}
 check("SHA256 published empty and abc vectors",()=>{
  assert(dsp.sha256(new Uint8Array())==="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
  assert(dsp.sha256(Uint8Array.from([97,98,99]))==="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
 });
 check("base64 and u32 little endian",()=>{assert(dsp.base64Bytes("YWJj").join(",")==="97,98,99");assert(dsp.uint32LE(Uint8Array.from([255,255,255,255]))[0]===4294967295);throws(()=>dsp.base64Bytes("@@@@"));throws(()=>dsp.uint32LE(Uint8Array.from([1,2,3])));});
 check("CF32 signs and finite rejection",()=>{const a=new Uint8Array(8),d=new DataView(a.buffer);d.setFloat32(0,-0.5,true);d.setFloat32(4,0.75,true);const r=dsp.cf32LE(a);near(r.re[0],-0.5);near(r.im[0],0.75);d.setFloat32(0,NaN,true);throws(()=>dsp.cf32LE(a));throws(()=>dsp.cf32LE(new Uint8Array(4)));});
 check("CRC8 all original profiles",()=>{for(const f of dsp.PROFILES)assert(dsp.crc8(f.slice(1,4))===f[4]);});
 check("FFT complex sign and amplitude",()=>{const n=64,r=Array.from({length:n},(_,i)=>Math.cos(2*Math.PI*7*i/n)),q=r.map((_,i)=>Math.sin(2*Math.PI*7*i/n));const f=dsp.fft(r,q);near(f.re[7],n,1e-9);near(f.im[7],0,1e-9);});
 check("non-power-of-two DFT Parseval",()=>{const n=17,r=Array.from({length:n},(_,i)=>Math.sin(i*1.7)),q=r.map((_,i)=>Math.cos(i*0.29));const f=dsp.fft(r,q);near(f.re.reduce((s,v,i)=>s+v*v+f.im[i]*f.im[i],0),n*r.reduce((s,v,i)=>s+v*v+q[i]*q[i],0),1e-8);});
 check("spectral low/high bands and scaling",()=>{const n=1024,fs=1024,z=Array(n).fill(0),lo=Array.from({length:n},(_,i)=>Math.cos(2*Math.PI*10*i/fs)),hi=lo.map((_,i)=>Math.cos(2*Math.PI*200*i/fs));const a=dsp.spectralFractions(lo,z,fs),b=dsp.spectralFractions(hi,z,fs),c=dsp.spectralFractions(lo.map(v=>v*70+23),z,fs);assert(a.below_1x_symbol_fraction>0.999);assert(b.above_4x_symbol_fraction>0.999);near(a.below_1x_symbol_fraction,c.below_1x_symbol_fraction,1e-12);});
 check("zero AC and invalid spectral rates",()=>{const z=Array(64).fill(0);assert(dsp.spectralFractions(z,z,1024).zero_ac_energy);throws(()=>dsp.spectralFractions(z,z,200));throws(()=>dsp.spectralFractions(z,z,Infinity));});
 check("centered lag coherence on exact tone",()=>{const n=1024,r=Array.from({length:n},(_,i)=>Math.cos(2*Math.PI*17*i/n)+19),q=r.map((_,i)=>Math.sin(2*Math.PI*17*i/n)-13);near(dsp.lagCoherence(r,q,1),1,1e-12);near(dsp.lagCoherence(r,q,16),1,1e-12);assert(dsp.lagCoherence(Array(32).fill(1),Array(32).fill(2))===null);});
 check("blind receiver decodes original profiles",()=>{for(const f of dsp.PROFILES){const r=dsp.preambleReceiver(wave(f),1000);assert(r.crc_valid_after_single_lock);assert(r.tail_hex===f.slice(2).map(x=>x.toString(16).padStart(2,"0")).join(""));}});
 check("blind receiver decodes unknown payload",()=>{const f=[0x55,0xd3,0x21,0x7b];f.push(dsp.crc8(f.slice(1)));const r=dsp.preambleReceiver(wave(f),1000);assert(r.crc_valid_after_single_lock);assert(r.tail_hex.startsWith("217b"));});
 check("CRC-corrupt tail rejected",()=>{const f=[...dsp.PROFILES[0]];f[4]^=1;const r=dsp.preambleReceiver(wave(f),1000);assert(r.header_accepted&&!r.crc_valid_after_single_lock);});
 check("flat, truncated, nonfinite and invalid inputs",()=>{assert(!dsp.preambleReceiver(Array(1500).fill(3),1000).header_accepted);assert(dsp.preambleReceiver(Array(64).fill(3),1000).result==="NO_FULL_FRAME_WINDOW");throws(()=>dsp.preambleReceiver(Array(500).fill(NaN),1000));throws(()=>dsp.preambleReceiver(Array(500).fill(1),1000,{aperture:2}));});
 check("tail corruption does not select a rescue clock",()=>{const f=[...dsp.PROFILES[0]],a=dsp.preambleReceiver(wave(f),1000);f[4]^=1;const b=dsp.preambleReceiver(wave(f),1000);near(a.frame_start_sample,b.frame_start_sample);near(a.period_samples,b.period_samples);});
 return {schema:"sdr-renaissance-dsp-tests-v1",execution:"dependency-free JavaScript",tests_passed:passed.length,tests:passed,result:"PASS"};
}

console.log(JSON.stringify(runTests(),null,2));
