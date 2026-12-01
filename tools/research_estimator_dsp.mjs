/* Dependency-free offline scientific core. No device or network APIs. */
export const ALGORITHM_VERSION="preamble-only-1";
export const HEADER=[0x55,0xd3];
export const PROFILES=[[0x55,0xd3,1,0xa5,0xf5],[0x55,0xd3,2,0x3c,0x0c],[0x55,0xd3,3,0x96,0x46]];
export function bits(bytes){return bytes.flatMap(b=>Array.from({length:8},(_,j)=>(b>>(7-j))&1));}
export function crc8(bytes){let v=0;for(const b of bytes){v^=b;for(let i=0;i<8;i++)v=((v&128)?(v<<1)^7:v<<1)&255;}return v;}
export function base64Bytes(s){
 const alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 const clean=s.replace(/\s/g,"");
 if(clean.length%4||!/^[A-Za-z0-9+/]*={0,2}$/.test(clean))throw new Error("invalid base64");
 const out=[];let acc=0,nbits=0;
 for(const c of clean){if(c==="=")break;acc=(acc<<6)|alphabet.indexOf(c);nbits+=6;if(nbits>=8){nbits-=8;out.push((acc>>nbits)&255);}}
 return Uint8Array.from(out);
}
export function uint32LE(bytes){
 if(!bytes.length||bytes.length%4)throw new Error("u32 length");
 const v=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
 return Array.from({length:bytes.length/4},(_,i)=>v.getUint32(i*4,true));
}
export function cf32LE(bytes){
 if(!bytes.length||bytes.length%8)throw new Error("cf32 length");
 const v=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength),re=[],im=[];
 for(let i=0;i<bytes.length;i+=8){const a=v.getFloat32(i,true),b=v.getFloat32(i+4,true);if(!Number.isFinite(a)||!Number.isFinite(b))throw new Error("nonfinite CF32");re.push(a);im.push(b);}
 return {re,im};
}
export function mean(a){return a.reduce((s,x)=>s+x,0)/a.length;}
export function median(a){const x=[...a].sort((a,b)=>a-b),n=x.length;return n%2?x[(n-1)/2]:(x[n/2-1]+x[n/2])/2;}
export function pearson(a,b){
 if(a.length!==b.length||!a.length)throw new Error("correlation shape");
 const am=mean(a),bm=mean(b);let xy=0,xx=0,yy=0;
 for(let i=0;i<a.length;i++){const x=a[i]-am,y=b[i]-bm;xy+=x*y;xx+=x*x;yy+=y*y;}
 return xx>0&&yy>0?xy/Math.sqrt(xx*yy):0;
}
export function sha256(bytes){
 const K=[0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2];
 const h=[0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19];
 const l=bytes.length,padded=new Uint8Array(Math.ceil((l+9)/64)*64);padded.set(bytes);padded[l]=128;
 const dv=new DataView(padded.buffer);dv.setUint32(padded.length-8,Math.floor(l/0x20000000));dv.setUint32(padded.length-4,(l*8)>>>0);
 const rr=(x,n)=>(x>>>n)|(x<<(32-n));
 for(let o=0;o<padded.length;o+=64){
  const w=new Uint32Array(64);
  for(let t=0;t<16;t++)w[t]=dv.getUint32(o+t*4);
  for(let t=16;t<64;t++){const x=w[t-15],y=w[t-2];w[t]=(w[t-16]+(rr(x,7)^rr(x,18)^(x>>>3))+w[t-7]+(rr(y,17)^rr(y,19)^(y>>>10)))>>>0;}
  let [a,b,c,d,e,f,g,j]=h;
  for(let t=0;t<64;t++){
   const t1=(j+(rr(e,6)^rr(e,11)^rr(e,25))+((e&f)^((~e)&g))+K[t]+w[t])>>>0;
   const t2=((rr(a,2)^rr(a,13)^rr(a,22))+((a&b)^(a&c)^(b&c)))>>>0;
   j=g;g=f;f=e;e=(d+t1)>>>0;d=c;c=b;b=a;a=(t1+t2)>>>0;
  }
  [a,b,c,d,e,f,g,j].forEach((x,i)=>h[i]=(h[i]+x)>>>0);
 }
 return h.map(x=>x.toString(16).padStart(8,"0")).join("");
}
export function preambleReceiver(envelope,sampleRate,options={}){
 const aperture=options.aperture??0.6,minimumScore=options.minimumScore??0.65,clockRange=options.clockRange??0.03,clockSteps=options.clockSteps??61;
 const x=Array.from(envelope);
 if(x.length<64||!x.every(Number.isFinite)||!Number.isFinite(sampleRate)||sampleRate<=0)throw new Error("invalid receiver samples/rate");
 if(!(aperture>0&&aperture<=1)||!(clockRange>=0&&clockRange<0.5)||!Number.isInteger(clockSteps)||clockSteps<1||!Number.isFinite(minimumScore)||minimumScore<0||minimumScore>1)throw new Error("invalid receiver options");
 const prefix=[0];for(const a of x)prefix.push(prefix[prefix.length-1]+a);
 const integral=t=>{const i=Math.floor(t);return prefix[i]+(i<x.length?(t-i)*x[i]:0);};
 const value=(start,period,k)=>{const lo=start+(k+(1-aperture)/2)*period,hi=lo+aperture*period;return (integral(hi)-integral(lo))/(hi-lo);};
 const pattern=bits(HEADER),nominal=sampleRate*0.03;
 let selected=null,candidates=0;
 for(let j=0;j<clockSteps;j++){
  const factor=clockSteps===1?1:1-clockRange+2*clockRange*j/(clockSteps-1),period=nominal*factor;
  const last=Math.floor(x.length-40*period);
  for(let start=0;start<=last;start++){
   const levels=pattern.map((_,k)=>value(start,period,k)),score=pearson(levels,pattern);candidates++;
   if(!selected||score>selected.score+1e-12||(Math.abs(score-selected.score)<=1e-12&&Math.abs(factor-1)<Math.abs(selected.factor-1))){
    selected={start,period,factor,score,levels};
   }
  }
 }
 if(!selected)return {algorithm:ALGORITHM_VERSION,result:"NO_FULL_FRAME_WINDOW",candidates};
 const high=mean(selected.levels.filter((_,k)=>pattern[k])),low=mean(selected.levels.filter((_,k)=>!pattern[k])),threshold=(high+low)/2;
 const levels=Array.from({length:40},(_,k)=>value(selected.start,selected.period,k)),decisions=levels.map(v=>v>threshold?1:0);
 const headerErrors=decisions.slice(0,16).reduce((s,v,k)=>s+(v!==pattern[k]),0);
 const bytes=Array.from({length:5},(_,k)=>decisions.slice(k*8,k*8+8).reduce((s,v)=>(s<<1)|v,0));
 // Candidate selection sees only HEADER; neither payload/profile nor CRC may
 // select, rescue, or replace the timing lock. CRC uses the known sync word.
 const headerAccepted=selected.score>=minimumScore&&headerErrors<=1&&high>low;
 const crcValid=crc8([HEADER[1],bytes[2],bytes[3]])===bytes[4];
 return {algorithm:ALGORITHM_VERSION,result:headerAccepted&&crcValid?"CRC_VALID":headerAccepted?"CRC_FAIL":"HEADER_REJECT",
  sample_count:x.length,sample_rate_hz:sampleRate,candidates,frame_start_sample:selected.start,
  period_samples:selected.period,clock_factor:selected.factor,preamble_sync_correlation:selected.score,
  header_errors:headerErrors,header_accepted:headerAccepted,threshold,mark_minus_space:high-low,
  decoded_hex:bytes.map(v=>v.toString(16).padStart(2,"0")).join(""),tail_hex:bytes.slice(2).map(v=>v.toString(16).padStart(2,"0")).join(""),
  crc_valid_after_single_lock:headerAccepted&&crcValid,levels};
}
export function fft(reInput,imInput){
 const n=reInput.length;if(n!==imInput.length||!n)throw new Error("FFT shape");
 const re=Array.from(reInput),im=Array.from(imInput);
 if((n&(n-1))!==0){
  const rr=Array(n).fill(0),ii=Array(n).fill(0);
  for(let k=0;k<n;k++){const delta=-2*Math.PI*k/n,cd=Math.cos(delta),sd=Math.sin(delta);let c=1,s=0;
   for(let j=0;j<n;j++){rr[k]+=re[j]*c-im[j]*s;ii[k]+=re[j]*s+im[j]*c;const next=c*cd-s*sd;s=s*cd+c*sd;c=next;}}
  return {re:rr,im:ii};
 }
 for(let i=1,j=0;i<n;i++){let bit=n>>1;for(;j&bit;bit>>=1)j^=bit;j^=bit;if(i<j){[re[i],re[j]]=[re[j],re[i]];[im[i],im[j]]=[im[j],im[i]];}}
 for(let len=2;len<=n;len*=2){const d=-2*Math.PI/len,cr=Math.cos(d),ci=Math.sin(d);
  for(let i=0;i<n;i+=len){let wr=1,wi=0;
   for(let j=0;j<len/2;j++){const a=i+j,b=a+len/2,tr=re[b]*wr-im[b]*wi,ti=re[b]*wi+im[b]*wr;
    re[b]=re[a]-tr;im[b]=im[a]-ti;re[a]+=tr;im[a]+=ti;
    const w=wr*cr-wi*ci;wi=wr*ci+wi*cr;wr=w;}}}
 return {re,im};
}
export function spectralFractions(re,im,fs,symbolRate=100/3){
 if(re.length!==im.length||re.length<16||!re.every(Number.isFinite)||!im.every(Number.isFinite)||!Number.isFinite(fs)||fs<=8*symbolRate||!Number.isFinite(symbolRate)||symbolRate<=0)throw new Error("spectral input");
 const n=re.length,rmean=mean(re),imean=mean(im),ar=[],ai=[];
 for(let i=0;i<n;i++){const w=0.5-0.5*Math.cos(2*Math.PI*i/(n-1));ar.push((re[i]-rmean)*w);ai.push((im[i]-imean)*w);}
 const f=fft(ar,ai),powers=f.re.map((x,k)=>x*x+f.im[k]*f.im[k]);
 let total=0,low=0,high=0;
 for(let k=0;k<n;k++){const hz=Math.abs((k<Math.ceil(n/2)?k:k-n)*fs/n),p=powers[k];total+=p;if(hz<=symbolRate)low+=p;if(hz>4*symbolRate)high+=p;}
 if(!(total>0))return {below_1x_symbol_fraction:null,above_4x_symbol_fraction:null,zero_ac_energy:true};
 return {below_1x_symbol_fraction:low/total,above_4x_symbol_fraction:high/total,zero_ac_energy:false};
}
export function lagCoherence(re,im,lag=1){
 if(re.length!==im.length||!Number.isInteger(lag)||lag<1||lag>=re.length)throw new Error("lag shape");
 const rm=mean(re),qm=mean(im);let cr=0,ci=0,ea=0,eb=0;
 for(let i=lag;i<re.length;i++){const ar=re[i]-rm,ai=im[i]-qm,br=re[i-lag]-rm,bi=im[i-lag]-qm;cr+=ar*br+ai*bi;ci+=ai*br-ar*bi;ea+=ar*ar+ai*ai;eb+=br*br+bi*bi;}
 return ea>0&&eb>0?Math.hypot(cr,ci)/Math.sqrt(ea*eb):null;
}
export function captureSpectrum(re,im,fs){
 const mag=re.map((v,i)=>Math.hypot(v,im[i])),zero=Array(re.length).fill(0);
 const full={complex:spectralFractions(re,im,fs),magnitude:spectralFractions(mag,zero,fs)};
 const blocks=[];
 for(let offset=0;offset+1024<=re.length;offset+=1024){
  const r=re.slice(offset,offset+1024),q=im.slice(offset,offset+1024),m=mag.slice(offset,offset+1024),z=zero.slice(0,1024);
  blocks.push({start_sample:offset,complex:spectralFractions(r,q,fs),magnitude:spectralFractions(m,z,fs)});
 }
 return {sample_count:re.length,sample_rate_hz:fs,full,nonoverlapping_1024_sample_blocks:blocks,
  centered_complex_coherence_lags:[1,2,4,8,16].map(lag=>({lag,value:lagCoherence(re,im,lag)}))};
}
export function analyzeManifest(manifest,readBytes){
 const receivers=manifest.receivers.map(row=>{
  const bytes=readBytes(row.path),actual=sha256(bytes);
  if(actual!==row.sha256.toLowerCase())throw new Error("SHA256 mismatch: "+row.path);
  const decoded=preambleReceiver(uint32LE(bytes),row.sample_rate,manifest.receiver_options);
  const expected=Array.from(row.expected.match(/../g),v=>parseInt(v,16)),actualFrame=Array.from(decoded.decoded_hex?.match(/../g)||[],v=>parseInt(v,16));
  const expectedBits=bits(expected),actualBits=bits(actualFrame);
  const errorPositions=actualBits.map((v,i)=>v!==expectedBits[i]?i:null).filter(v=>v!==null);
  return {...row,algorithm:decoded,exact_crc:!!decoded.crc_valid_after_single_lock&&decoded.tail_hex===row.expected.slice(4),
   expected_bit_errors_zero_based:errorPositions};
 });
 const spectra=manifest.spectra.map(row=>{
  const bytes=readBytes(row.path);
  if(sha256(bytes)!==row.sha256.toLowerCase())throw new Error("SHA256 mismatch: "+row.path);
  const {re,im}=cf32LE(bytes);return {...row,analysis:captureSpectrum(re,im,row.sample_rate)};
 });
 const receiverGroups=[];
 for(const label of [...new Set(receivers.map(r=>r.label))])for(const role of ["active","baseline"]){
  const rows=receivers.filter(r=>r.label===label&&r.role===role);
  if(rows.length)receiverGroups.push({label,role,count:rows.length,crc_valid:rows.filter(r=>r.algorithm.crc_valid_after_single_lock).length,
   exact_crc:rows.filter(r=>r.exact_crc).length,header_correlation_min:Math.min(...rows.map(r=>r.algorithm.preamble_sync_correlation)),
   header_correlation_max:Math.max(...rows.map(r=>r.algorithm.preamble_sync_correlation))});
 }
 const spectralGroups=[];
 for(const role of ["active","radio_off"]){
  const rows=spectra.filter(r=>r.role===role),blocks=rows.flatMap(r=>r.analysis.nonoverlapping_1024_sample_blocks);
  spectralGroups.push({role,capture_count:rows.length,block_count:blocks.length,
   full_magnitude_low_median:median(rows.map(r=>r.analysis.full.magnitude.below_1x_symbol_fraction)),
   full_magnitude_high_median:median(rows.map(r=>r.analysis.full.magnitude.above_4x_symbol_fraction)),
   block_magnitude_low_min:Math.min(...blocks.map(b=>b.magnitude.below_1x_symbol_fraction)),
   block_magnitude_low_max:Math.max(...blocks.map(b=>b.magnitude.below_1x_symbol_fraction)),
   block_magnitude_high_min:Math.min(...blocks.map(b=>b.magnitude.above_4x_symbol_fraction)),
   block_magnitude_high_max:Math.max(...blocks.map(b=>b.magnitude.above_4x_symbol_fraction))});
 }
 return {schema:"sdr-renaissance-dsp-reanalysis-v1",claim_class:"DERIVED",hardware_accessed:false,radio_emission:false,
  source_commit:manifest.source_commit,algorithm_version:ALGORITHM_VERSION,
  method:{receiver:"Single highest header-correlation lock over 61 +/-3% clock candidates and all full-frame integer starts; 60% central-symbol box aperture. Header-only threshold/positive polarity. Decode one tail, check CRC once. Expected profile used only for scoring after lock.",
   spectra:"Mean-removed symmetric-Hann two-sided FFT/DFT. Bands |f| <= 100/3 and |f| > 400/3 estimator-output Hz; full-capture and disjoint 1024-sample windows. No RF bandwidth meaning.",
   uncertainty:"Retrospective exploratory algorithm, not a preregistered physical gate. Same-session controls are finite and correlated search results are not independent trials."},
  receiver_groups:receiverGroups,spectral_groups:spectralGroups,receivers,spectra};
}

// Node CLI: importing this module never opens hardware or starts a replay.
if(typeof process!=="undefined"&&process.argv[1]){
 const {pathToFileURL,fileURLToPath}=await import("node:url");
 const {resolve,dirname,join,isAbsolute}=await import("node:path");
 if(import.meta.url===pathToFileURL(resolve(process.argv[1])).href){
  const fs=await import("node:fs/promises"),args=process.argv.slice(2);
  const option=name=>{const i=args.indexOf(name);if(i<0)return undefined;if(!args[i+1]||args[i+1].startsWith("--"))throw new Error("missing "+name+" value");return args[i+1];};
  const root=resolve(option("--root")??join(dirname(fileURLToPath(import.meta.url)),".."));
  const inputPath=resolve(root,option("--manifest")??"evidence/derived/sdr-renaissance-001/dsp-inputs.json");
  const manifest=JSON.parse(await fs.readFile(inputPath,"utf8")),raw=new Map();
  const read=async path=>{if(isAbsolute(path)||path.split(/[\\/]/).includes(".."))throw new Error("source paths must stay in repository");
   const b=await fs.readFile(resolve(root,path));raw.set(path,b);return b;};
  const verify=async(path,expected)=>{const b=await read(path);if(sha256(b)!==expected.toLowerCase())throw new Error("metadata SHA256 mismatch: "+path);return JSON.parse(b.toString("utf8"));};
  for(const row of manifest.receivers){
   const cap=await verify(row.capture,row.capture_receipt_sha256);
   if(cap.e4_series.sample_count!==row.sample_count||cap.e4_series.sample_rate_hz_derived!==row.sample_rate)throw new Error("E4 metadata mismatch");
   const b=await read(row.path);if(b.length!==row.sample_count*4)throw new Error("E4 count mismatch");
  }
  for(const row of manifest.spectra){
   const meta=await verify(row.metadata_file,row.metadata_sha256);
   if(meta.sample_count!==row.sample_count||meta.sample_rate_hz!==row.sample_rate)throw new Error("CF32 metadata mismatch");
   const b=await read(row.path);if(b.length!==row.sample_count*8)throw new Error("CF32 count mismatch");
  }
  const receipt=analyzeManifest(manifest,path=>raw.get(path));
  const verification=option("--verify");
  if(verification){
   const expected=JSON.parse(await fs.readFile(resolve(root,verification),"utf8"));
   function compare(a,b,path="$"){if(typeof a==="number"&&typeof b==="number"){if(Math.abs(a-b)>1e-9*Math.max(1,Math.abs(a),Math.abs(b)))throw new Error("numeric mismatch "+path);return;}
    if(a===null||b===null||typeof a!=="object"||typeof b!=="object"){if(a!==b)throw new Error("value mismatch "+path);return;}
    const ak=Object.keys(a).sort(),bk=Object.keys(b).sort();if(JSON.stringify(ak)!==JSON.stringify(bk))throw new Error("shape mismatch "+path);for(const k of ak)compare(a[k],b[k],path+"."+k);}
   compare(receipt,expected);console.log("Verified numerical replay and all source hashes.");
  }
  const output=option("--output");
  if(output){const dest=resolve(output);await fs.mkdir(dirname(dest),{recursive:true});await fs.writeFile(dest,JSON.stringify(receipt,null,2)+"\n",{encoding:"utf8",flag:"wx"});}
  else if(!verification)console.log(JSON.stringify(receipt,null,2));
 }
}
