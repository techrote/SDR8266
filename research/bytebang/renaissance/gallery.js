'use strict';
const BytebangGallery = (function galleryFactory(){
"use strict";
const W=96,H=64,FPS=12,RATE=16000,PRESETS=["Dither Gardens","Chromatic Phase Fields","Spectral Lattices","Temporal Feedback","Binary Wave Organisms","Packed Audiovisual Interference"];
const tau=2*Math.PI,clamp=x=>Math.max(0,Math.min(1,x));
function specimen(name,frames=12,seed=173){
 if(!PRESETS.includes(name)||!Number.isInteger(frames)||frames<1||frames>24||!Number.isInteger(seed)||seed<1||seed>0xffffffff)throw Error("invalid specimen");
 let rng=seed>>>0;function rand(){rng^=rng<<13;rng^=rng>>>17;rng^=rng<<5;return (rng>>>0)/4294967296}
 let u=Float64Array.from({length:W*H},()=>rand()*.4),v=Float64Array.from(u,x=>x>.32?1:0),ph=[0,1.4,3.1],images=[],sound=new Float64Array(Math.floor(frames*RATE/FPS)),prev=0,osc=0;
 for(let f=0;f<frames;f++){
  let t=f/FPS;for(let k=0;k<ph.length;k++)ph[k]+= .18*(k+1)+.06*Math.sin(ph[(k+1)%3]-ph[k]);
  let next=new Float64Array(W*H),nv=new Float64Array(W*H),rgb=new Uint8Array(W*H*3),energy=0;
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){let i=y*W+x,xx=(x-W/2)/(W/2),yy=(y-H/2)/(H/2),r=Math.hypot(xx,yy),a=Math.atan2(yy,xx),neighbors=[y*W+(x+W-1)%W,y*W+(x+1)%W,((y+H-1)%H)*W+x,((y+1)%H)*W+x],mean=neighbors.reduce((s,j)=>s+u[j],0)/4;
   let p=0,b=0,c=0;
   if(name===PRESETS[0]){let q=.5+.5*Math.sin(14*r-2*t+4*Math.sin(a*5+t));p=clamp(.63*u[i]+.28*mean+.18*q-.03);b=clamp(2*p-0.35+.14*rand());c=clamp(Math.sin(11*p+ph[0])*.5+.5);next[i]=p}
   else if(name===PRESETS[1]){let q=8*xx+6*yy+ph[0]+2*Math.sin(5*yy+ph[1]);p=.5+.5*Math.sin(q);b=.5+.5*Math.sin(q+ph[1]);c=.5+.5*Math.sin(q+ph[2]+3*r);next[i]=p}
   else if(name===PRESETS[2]){let q=Math.sin(17*xx+ph[0])*Math.cos(12*yy-ph[1]),z=Math.sin(13*(xx+yy)+ph[2]);p=.5+.25*q+.25*z;b=.5+.5*Math.sin(7*r+5*q+t);c=clamp(Math.abs(q-z)*.7);next[i]=p}
   else if(name===PRESETS[3]){let j=((y+1+H)%H)*W+(x+2)%W;p=clamp(.94*u[j]+.16*(.5+.5*Math.sin(18*r-4*t+3*a))-.04);b=clamp((p-mean)*3+.5);c=clamp(.4*mean+.6*p);next[i]=p}
   else if(name===PRESETS[4]){let n=neighbors.reduce((s,j)=>s+v[j],0);let alive=+(n===2||(v[i]===1&&n===3));nv[i]=alive;p=clamp(.78*u[i]+.32*alive);b=alive?1:p*.3;c=clamp(n/4*.7+p*.3);next[i]=p}
   else {let q=Math.sin(22*r-5*t+3*Math.cos(a*4)),z=Math.sin(16*Math.hypot(xx-.4*Math.sin(ph[0]),yy-.35*Math.cos(ph[1]))+ph[2]);p=.5+.25*(q+z);b=clamp(Math.abs(q+z)/2);c=.5+.5*q*z;next[i]=p}
   energy+=Math.abs(p-u[i]);let shade=name===PRESETS[0]?Math.floor(p*8+rand())/8:p;
   rgb[3*i]=Math.round(255*clamp(shade));rgb[3*i+1]=Math.round(255*clamp(b));rgb[3*i+2]=Math.round(255*clamp(c));
  }
  u=next;if(name===PRESETS[4])v=nv;images.push(rgb);energy/=W*H;let mean=u.reduce((s,x)=>s+x,0)/u.length;
  let start=Math.floor(f*RATE/FPS),end=Math.floor((f+1)*RATE/FPS);
  for(let i=start;i<end;i++){let blend=(i-start)/(end-start),control=prev+(mean-prev)*blend;osc+=tau*(110+190*control+75*energy)/RATE;let s=Math.sin(osc),other=Math.sin(osc*(1+(PRESETS.indexOf(name)+1)*.25)+ph[1]*.1);sound[i]=.55*Math.tanh(s+.45*other+.25*Math.sin(2*osc+5*control))}
  prev=mean
 }
 // Edge taper only: avoid playback clicks; retain internal continuity.
 for(let i=0;i<Math.min(160,sound.length);i++){let gain=i/160;sound[i]*=gain;sound[sound.length-1-i]*=gain}
 return {name,seed,width:W,height:H,fps:FPS,rate:RATE,images,sound}
}
function render(C,s,mode="sd1",group=16,word=16){
 if(![8,16,32].includes(group))throw Error("group");let n=s.width*s.height*3*s.images.length;if(n*group>C.LIMIT)throw Error("video budget");
 let input=new Uint32Array(n);let off=0;for(let img of s.images){for(let x of img)input[off++]=Math.round(x*C.Q/255)}
 let video=C.encode(C.repeat(input,group),mode,word,s.seed),r=C.reconstruct(video,group),reconstructed=[];for(let i=0;i<s.images.length;i++)reconstructed.push(Uint8Array.from(r.subarray(i*s.width*s.height*3,(i+1)*s.width*s.height*3),x=>Math.round(x*255)));
 let audioInput=C.repeat(C.levels(Float64Array.from(s.sound,x=>(x+1)/2)),group),audio=C.encode(audioInput,mode,word,s.seed),ar=C.reconstruct(audio,group),audioMetrics=C.metrics(C.average(audioInput,group),ar);
 let videoMetrics=C.metrics(Float64Array.from(input,x=>x/C.Q),r),vd=C.dictionary(video),ad=C.dictionary(audio);
 return {video,audio,reconstructed,sound:Float64Array.from(ar,x=>2*x-1),videoMetrics,audioMetrics,vd,ad}
}
function wav(a,rate){let b=new Uint8Array(44+2*a.length),d=new DataView(b.buffer);function str(at,s){for(let i=0;i<s.length;i++)b[at+i]=s.charCodeAt(i)}str(0,"RIFF");d.setUint32(4,b.length-8,true);str(8,"WAVE");str(12,"fmt ");d.setUint32(16,16,true);d.setUint16(20,1,true);d.setUint16(22,1,true);d.setUint32(24,rate,true);d.setUint32(28,rate*2,true);d.setUint16(32,2,true);d.setUint16(34,16,true);str(36,"data");d.setUint32(40,a.length*2,true);for(let i=0;i<a.length;i++)d.setInt16(44+2*i,Math.round(Math.max(-1,Math.min(1,a[i]))*32767),true);return b}
function ppm(img,w,h){let head=Uint8Array.from(("P6\n"+w+" "+h+"\n255\n").split(""),c=>c.charCodeAt(0)),b=new Uint8Array(head.length+img.length);b.set(head);b.set(img,head.length);return b}
function gif(frames,w,h,fps){
 // GIF89a, fixed RGB332 palette; clear LZW before dictionary grows past 9 bits.
 let a=[],put=(...x)=>a.push(...x),u16=x=>put(x&255,x>>8),str=s=>put(...Array.from(s,c=>c.charCodeAt(0)));str("GIF89a");u16(w);u16(h);put(247,0,0);
 for(let k=0;k<256;k++)put(Math.round((k>>5)*255/7),Math.round(((k>>2)&7)*255/7),Math.round((k&3)*255/3));
 put(33,255,11);str("NETSCAPE2.0");put(3,1,0,0,0);
 for(let rgb of frames){put(33,249,4,4);u16(Math.round(100/fps));put(0,0,44);u16(0);u16(0);u16(w);u16(h);put(0,8);let data=[],acc=0,nb=0;function code(x){acc|=x<<nb;nb+=9;while(nb>=8){data.push(acc&255);acc>>>=8;nb-=8}}
 for(let i=0;i<w*h;i++){if(i%200===0)code(256);code((rgb[3*i]&224)|((rgb[3*i+1]&224)>>3)|(rgb[3*i+2]>>6))}code(257);if(nb)data.push(acc&255);for(let j=0;j<data.length;j+=255){let d=data.slice(j,j+255);put(d.length,...d)}put(0)}
 put(59);return Uint8Array.from(a)
}
return {W,H,FPS,RATE,PRESETS,specimen,render,wav,ppm,gif}
})();
if(typeof module!=='undefined')module.exports=BytebangGallery;
