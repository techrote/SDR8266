"use strict";
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto"),assert=require("node:assert/strict"),C=require("./core.js"),G=require("./gallery.js");
const out=process.argv[2]||"dist/renaissance";fs.mkdirSync(out,{recursive:true});
const hash=b=>crypto.createHash("sha256").update(b).digest("hex");
const files={};function write(name,b){fs.writeFileSync(path.join(out,name),b);files[name]={bytes:Buffer.byteLength(b),sha256:hash(b)}}
const thin=m=>({rms:m.rms,dc:m.dc,max:m.max,snrDb:m.snrDb,lowQuarterError:m.lowQuarterError});
let specimens=[];
for(let i=0;i<G.PRESETS.length;i++){
 const name=G.PRESETS[i],s=G.specimen(name,12,173),mode=C.MODES[i],t=performance.now(),r=G.render(C,s,mode,16,16),elapsedMs=performance.now()-t,key=name.toLowerCase().replace(/[^a-z]+/g,"-");
 assert.equal(r.reconstructed.length,12);assert(r.reconstructed[0].some((x,j)=>x!==r.reconstructed[11][j]));
 for(const [p,d] of [[r.audio,r.ad],[r.video,r.vd]])assert.deepEqual(C.undictionary(d.bytes),{bytes:p.bytes,count:p.count});
 write(key+"-source.wav",G.wav(s.sound,s.rate));write(key+"-reconstructed.wav",G.wav(r.sound,s.rate));
 write(key+"-source.ppm",G.ppm(s.images[0],s.width,s.height));write(key+"-reconstructed.ppm",G.ppm(r.reconstructed[0],s.width,s.height));
 write(key+"-source.gif",G.gif(s.images,s.width,s.height,s.fps));write(key+"-reconstructed.gif",G.gif(r.reconstructed,s.width,s.height,s.fps));
 write(key+"-audio.bits",r.audio.bytes);write(key+"-raster.bits",r.video.bytes);write(key+"-raster.bbd",r.vd.bytes);
 specimens.push({name,mode,seed:s.seed,width:s.width,height:s.height,frames:s.images.length,fps:s.fps,audioRate:s.rate,group:16,word:16,elapsedMs,videoBits:r.video.count,audioBits:r.audio.count,videoStoredBytes:r.vd.storedBytes,audioStoredBytes:r.ad.storedBytes,videoMetrics:thin(r.videoMetrics),audioMetrics:thin(r.audioMetrics)});
}
write("workbench.html",fs.readFileSync(path.join(__dirname,"workbench.html")));
write("core.js",fs.readFileSync(path.join(__dirname,"core.js")));write("gallery.js",fs.readFileSync(path.join(__dirname,"gallery.js")));
write("qualify.js",fs.readFileSync(path.join(__dirname,"qualify.js")));write("gallery-cli.js",fs.readFileSync(__filename));
write("gallery-receipt.json",JSON.stringify({schema:"bytebang.renaissance.gallery/1",source:process.env.GITHUB_SHA||"local-unpinned",platform:process.platform,node:process.version,specimens,files},null,2));
console.log(JSON.stringify(specimens,null,2));
