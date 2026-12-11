(function () {
"use strict";
const COLORS={bg:"#0c1524",grid:"#22334b",text:"#8da4c1",cyan:"#57dfd0",blue:"#70acff",purple:"#c6a2ff",amber:"#ffca74",red:"#ff8a87"};
function dbFromCode(code){return code*104/255-100;}
function shiftedCodes(codes){const n=codes.length/2;return codes.slice(n).concat(codes.slice(0,n));}
function frequencyAt(x,rate){return (x-.5)*rate;}
function formatBytes(value){if(!Number.isFinite(value))return "—";if(value<1024)return value+" B";if(value<1048576)return (value/1024).toFixed(1)+" KiB";return (value/1048576).toFixed(2)+" MiB";}
function formatHz(value){return Math.abs(value)>=1000?(value/1000).toFixed(Math.abs(value)>=10000?1:2)+" kHz":value.toFixed(1)+" Hz";}
function indexDifference(a,b){try{const difference=BigInt(a)-BigInt(b);if(difference>9007199254740991n||difference< -9007199254740991n)return NaN;return Number(difference);}catch(_){return NaN;}}
function bandPower(codes,rate,low,high){let power=0,bins=0;const shifted=shiftedCodes(codes);for(let k=0;k<shifted.length;k++){const f=(k/shifted.length-.5)*rate;if(f>=low&&f<=high){power+=Math.pow(10,dbFromCode(shifted[k])/10);bins++;}}return {power,bins,db:power>0?10*Math.log10(power):-Infinity};}
function decodeBase64(text){const raw=atob(text);const bytes=new Uint8Array(raw.length);for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);return bytes;}
function canonicalOrigin(value){if(typeof value==="number"&&!Number.isSafeInteger(value))throw new Error("Large sample indices must be decimal strings.");const text=String(value);if(!/^[0-9]{1,20}$/.test(text))throw new Error("Sample origin must be an unsigned decimal integer.");const number=BigInt(text);if(number>18446744073709551615n)throw new Error("Sample origin exceeds uint64.");return number.toString();}
function shiftedRegions(regions){return regions.slice(8).concat(regions.slice(0,8));}
function relativeBinHz(bin,size,rate){return (bin>=size/2?bin-size:bin)*rate/size;}
function strongestRow(list){let choice=0,peak=-Infinity;for(let i=0;i<list.length;i++){const value=Math.max(...list[i].codes);if(value>peak){choice=i;peak=value;}}return choice;}
function locateInputSegment(segments,index,epoch){for(let i=0;i<segments.length;i++){const s=segments[i];if(epoch!==undefined&&s.epoch!==epoch)continue;const offset=indexDifference(index,s.first_index);if(Number.isFinite(offset)&&offset>=0&&offset<s.count)return {index:i,offset};}return null;}
function eventTimelineGroups(data){
    const map=new Map(),source=data?.source||{},events=data?.decoded?.events||[];
    function add(generation,epoch,first,count,event=null,truth=null){
        try{
            const begin=BigInt(first),end=begin+BigInt(count);if(end<begin)return;
            const key=generation+":"+epoch;let group=map.get(key);
            if(!group){group={key,generation,epoch,origin:begin,end,events:[],truth:[]};map.set(key,group);}
            if(begin<group.origin)group.origin=begin;if(end>group.end)group.end=end;
            if(event)group.events.push(event);if(truth)group.truth.push(truth);
        }catch(_){/* Invalid presentation metadata remains in its original receipt. */}
    }
    for(const span of source.segments||source.frames||[])add(span.generation??source.generation??1,span.epoch??source.epoch??1,span.first_index,span.count);
    for(const event of events)add(event.generation,event.epoch,event.first_index,event.total_pairs,event);
    for(const truth of source.truth_intervals||[])try{add(source.generation??1,truth.epoch??source.epoch??1,truth.first,BigInt(truth.end_exclusive)-BigInt(truth.first),null,truth);}catch(_){}
    return [...map.values()].map(group=>({...group,origin:group.origin.toString(),end:group.end.toString()}));
}
function activityObservation(item){
    const f=item?.value?.spectral_features;
    const array=value=>Array.isArray(value)&&value.length===16&&value.every(Number.isFinite);
    if(!f||!Number.isInteger(f.fft_size)||f.fft_size<64||!array(f.region_occupancy))return null;
    const interval=item.value.spectral_interval;
    const aggregate=interval&&Number.isInteger(interval.rows)&&interval.rows>0&&array(interval.mean_region_occupancy)&&array(interval.max_region_occupancy);
    const origin=aggregate?interval:f;
    const order=values=>origin.region_bin_order==="unshifted"?shiftedRegions(values):values;
    return {mode:aggregate?"INTERVAL_AGGREGATE":"LATEST_ROW_SNAPSHOT",first_index:origin.first_index,end_index:origin.end_index,
        generation:origin.generation,epoch:origin.epoch,fft_size:origin.fft_size,rows:aggregate?interval.rows:1,
        maximum:order(aggregate?interval.max_region_occupancy:f.region_occupancy),
        mean:order(aggregate?interval.mean_region_occupancy:f.region_occupancy),
        maximum_fraction:aggregate?interval.maximum_occupied_fraction:f.occupied_fraction??item.value.occupancy,
        mean_fraction:aggregate?interval.mean_occupied_fraction:f.occupied_fraction??item.value.occupancy,
        saturated:aggregate&&interval.saturated===true,latest:f,rate:f.sample_rate_hz||item.record.sample_rate_hz};
}
function spectralBoundaries(list){
    const result=[];for(let index=1;index<list.length;index++){
        const before=list[index-1],after=list[index];
        const changed=["generation","epoch","config_id","sample_rate_hz"].filter(key=>before[key]!==after[key]);
        if(before.codes.length!==after.codes.length)changed.push("fft_size");
        if(changed.length)result.push({index,changed,generation:after.generation,epoch:after.epoch,config_id:after.config_id,rate:after.sample_rate_hz});
    }return result;
}
function eventRetentionDescription(event){
    const parts=[event.complete?"complete delivery":"delivery incomplete"];
    if(event.retention_truncated)parts.push("short post-trigger retention");
    if(event.short_prehistory||(event.flags&0x800))parts.push("short pre-trigger history");
    return parts.join(" · ");
}
function retainSpectrumReference(row,data){
    if(!row||!Array.isArray(row.codes)||row.codes.length>2048)return null;
    const source={...(data?.source||{})};for(const key of ["frames","segments","truth_intervals"])delete source[key];
    let configuration=null;
    for(const item of data?.decoded?.configs||[]){
        const record=item.record;
        if(record?.generation===row.generation&&record.config_id===row.config_id&&Number.isSafeInteger(record.source_byte_offset)&&Number.isSafeInteger(row.source_byte_offset)&&record.source_byte_offset<=row.source_byte_offset)configuration=item;
    }
    const metadata={...row};delete metadata.codes;
    const report=data?.engine_report||configuration?.value||{};
    return JSON.parse(JSON.stringify({schema:"sri-spectrum-reference/1",codes:row.codes.slice(),rate:row.sample_rate_hz,
        classification:data?.classification||"UNREPORTED",record_file_sha256:data?.decoded?.file_sha256||null,
        original_record_bytes:data?.decoded?.file_bytes??null,metadata,source_receipt:source,
        native_config_receipt:configuration,requested_settings:data?.settings||null,
        native_source_commit:report.source_commit||null,native_source_dirty:report.source_dirty??null,
        scope:"One retained compact spectrum, original record position and source/configuration receipts. Full recordings are saved separately."}));
}
if(typeof module!=="undefined"&&module.exports)module.exports={dbFromCode,shiftedCodes,frequencyAt,formatBytes,formatHz,indexDifference,bandPower,canonicalOrigin,locateInputSegment,strongestRow,shiftedRegions,relativeBinHz,eventTimelineGroups,activityObservation,retainSpectrumReference,spectralBoundaries,eventRetentionDescription};
if(typeof document==="undefined")return;
const $=id=>document.getElementById(id);
const state={session:null,data:null,row:0,comparison:null,selection:null,drag:null,timer:null,input:null,samples:null,sampleOrigin:"0",sampleName:"Original input",event:null,channel:0,busy:false,segments:[],rawWindows:[],iqsBytes:null,sourceFrames:[],featureIndex:0,eventGroup:null,examples:[]};
function text(id,value){$(id).textContent=value;}
function numeric(id){return Number($(id).value);}
function status(message,error=false){text("runStatus",message);$("runStatus").classList.toggle("error",error);}
function download(name,bytes,type){const blob=new Blob([bytes],{type:type||"application/octet-stream"});const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);}
function downloadJson(name,value){download(name,JSON.stringify(value,null,2)+"\n","application/json");}
function bounded(value,low,high){return Math.min(high,Math.max(low,value));}
function emptyCanvas(canvas,message){const c=canvas.getContext("2d");c.fillStyle=COLORS.bg;c.fillRect(0,0,canvas.width,canvas.height);c.fillStyle=COLORS.text;c.font="13px system-ui";c.textAlign="center";c.fillText(message,canvas.width/2,canvas.height/2);return c;}
function axes(canvas,low,high,xlabel,ylabel){const ctx=canvas.getContext("2d"),w=canvas.width,h=canvas.height,p={left:58,right:20,top:18,bottom:34};ctx.fillStyle=COLORS.bg;ctx.fillRect(0,0,w,h);ctx.font="11px system-ui";ctx.lineWidth=1;ctx.textAlign="right";
for(let i=0;i<=4;i++){const y=p.top+(h-p.top-p.bottom)*i/4;ctx.strokeStyle=COLORS.grid;ctx.beginPath();ctx.moveTo(p.left,y);ctx.lineTo(w-p.right,y);ctx.stroke();ctx.fillStyle=COLORS.text;ctx.fillText((high-(high-low)*i/4).toFixed(Math.abs(high-low)<10?2:0),p.left-10,y+4);}
ctx.textAlign="left";ctx.fillStyle=COLORS.text;ctx.fillText(ylabel,p.left+4,12);ctx.textAlign="center";ctx.fillText(xlabel,w/2,h-7);
return {ctx,w,h,p,xwidth:w-p.left-p.right,yheight:h-p.top-p.bottom};}
function lineInAxes(a,values,low,high,color,step=1,dashed=false,breakBefore=[]){
    if(!values.length)return;const {ctx,p,xwidth,yheight}=a;ctx.strokeStyle=color;ctx.lineWidth=1.5;
    ctx.setLineDash(dashed?[5,4]:[]);ctx.beginPath();let started=false;
    for(let i=0;i<values.length;i+=step){
        if(!Number.isFinite(values[i])){started=false;continue;}
        const x=p.left+xwidth*i/Math.max(1,values.length-1),y=p.top+yheight*(high-values[i])/(high-low);
        if(!started||breakBefore[i])ctx.moveTo(x,y);else ctx.lineTo(x,y);started=true;
    }
    ctx.stroke();ctx.setLineDash([]);
}
function rows(){return state.data?.decoded?.spectra||[];}
function currentRow(){return rows()[state.row]||null;}
function stopPlayback(){if(state.timer)clearInterval(state.timer);state.timer=null;text("play","Play");}
function useInputFrame(index){
    index=Math.max(0,Math.min(state.sourceFrames.length-1,index));const f=state.sourceFrames[index];if(!f||!state.iqsBytes)return;
    selectSamples(state.iqsBytes.subarray(f.payload_offset,f.payload_offset+f.count*2),f.first_index,
        "Archived IQS frame "+f.sequence+" · generation "+f.generation+" / epoch "+f.epoch);
    const picker=$("inputSegment");let extra=picker.querySelector("option[data-late-frame]");
    if(index>=512){if(!extra){extra=document.createElement("option");extra.dataset.lateFrame="true";picker.appendChild(extra);}extra.value=String(index);extra.textContent="Frame "+f.sequence+" · E"+f.epoch+" · selected beyond initial list";}
    else if(extra)extra.remove();
    $("inputFrameNumber").value=String(index+1);$("inputSegment").value=String(index);
    text("inputFrameCount","of "+state.sourceFrames.length+" · gain "+f.gain+" · shift "+f.shift+" · flags "+f.flags);
}
function useInputSegment(index,offset=0){
    if(state.iqsBytes){useInputFrame(index);return;}
    const s=state.segments[index];
    if(state.input&&s){state.samples=state.input.subarray(s.file_first*2,(s.file_first+s.count)*2);state.sampleOrigin=s.first_index;state.sampleName="Original input · epoch "+s.epoch;$("sampleOffset").max=String(Math.max(0,s.count-512));$("sampleOffset").value=String(bounded(offset,0,Math.max(0,s.count-1)));$("sampleOffset").disabled=!s.count;$("inputSegment").value=String(index);drawSamples();}
    else if(state.rawWindows[index]){const raw=state.rawWindows[index],values=new Int8Array(raw.pairs.flat());selectSamples(new Uint8Array(values.buffer),raw.first_index,"Recorded raw window · generation "+raw.generation+" / epoch "+raw.epoch);}
}
function setRow(index){
    state.row=bounded(index,0,Math.max(0,rows().length-1));$("row").value=String(state.row);drawSpectrum();drawWaterfall();const r=currentRow();
    if(r&&(state.input||state.iqsBytes)){const where=locateInputSegment(state.iqsBytes?state.sourceFrames:state.segments,r.first_index,r.epoch);if(where)useInputSegment(where.index,where.offset);}
}
function drawComparisonIdentity(){
    const reference=state.comparison;$("comparisonDetail").hidden=!reference;
    if(!reference)return;
    const source=reference.source_receipt||{},metadata=reference.metadata||{};
    const name=source.example_label||source.signal||source.filename||"saved spectrum";
    text("comparisonDetail","Amber reference: "+name+" · "+reference.classification.replaceAll("_"," ")+" · FFT "+reference.codes.length+" at "+formatHz(reference.rate)+" · original sample "+metadata.first_index+" · G"+metadata.generation+"/E"+metadata.epoch+". Record SHA-256 "+(reference.record_file_sha256||"unreported")+". The reference and its configuration identity are included when saving a receipt."+(reference.native_config_receipt?"":" Native configuration was not retained in this bounded preview."));
}
function drawSpectrum(){drawComparisonIdentity();const row=currentRow(),canvas=$("spectrum");if(!row){emptyCanvas(canvas,"This workload did not export spectral rows. Choose SPECTRAL or HYBRID to observe them.");text("spectrumDetail","No spectrum records in this result.");return;}
const rate=row.sample_rate_hz,n=row.codes.length,a=axes(canvas,-100,4,"Frequency · Hz relative to input center","dB code");
if(state.selection){let x1=a.p.left+(state.selection[0]/rate+.5)*a.xwidth,x2=a.p.left+(state.selection[1]/rate+.5)*a.xwidth;a.ctx.fillStyle="#57dfd019";a.ctx.fillRect(x1,a.p.top,x2-x1,a.yheight);a.ctx.strokeStyle="#57dfd080";a.ctx.strokeRect(x1,a.p.top,x2-x1,a.yheight);}
const shifted=shiftedCodes(row.codes).map(dbFromCode);lineInAxes(a,shifted,-100,4,COLORS.cyan);
if(state.comparison){const old=state.comparison;a.ctx.strokeStyle=COLORS.amber;a.ctx.lineWidth=1.2;a.ctx.setLineDash([5,4]);a.ctx.beginPath();let began=false;const codes=shiftedCodes(old.codes);for(let k=0;k<codes.length;k++){const frequency=(k/codes.length-.5)*old.rate;if(frequency< -rate/2||frequency>=rate/2)continue;const x=a.p.left+(frequency/rate+.5)*a.xwidth,y=a.p.top+a.yheight*(4-dbFromCode(codes[k]))/104;if(!began){a.ctx.moveTo(x,y);began=true;}else a.ctx.lineTo(x,y);}a.ctx.stroke();a.ctx.setLineDash([]);}
a.ctx.fillStyle=COLORS.text;a.ctx.textAlign="center";for(let i=0;i<=4;i++){const f=(i/4-.5)*rate;a.ctx.fillText(formatHz(f),a.p.left+a.xwidth*i/4,a.h-18);}
let peak=0;for(let k=1;k<n;k++)if(shifted[k]>shifted[peak])peak=k;
text("spectrumDetail","FFT "+n+" · spacing "+formatHz(rate/n)+" · peak "+formatHz((peak/n-.5)*rate)+" · "+shifted[peak].toFixed(1)+" dB code");
text("rowLabel",(state.row+1)+" / "+rows().length+" · sample "+row.first_index);
if(state.selection){const b=bandPower(row.codes,rate,state.selection[0],state.selection[1]);text("selectionText",formatHz(state.selection[0])+" to "+formatHz(state.selection[1])+" · width "+formatHz(state.selection[1]-state.selection[0]));text("bandPower","Quantized bin sum "+(Number.isFinite(b.db)?b.db.toFixed(1):"−∞")+" dB · "+b.bins+" bins");}
else{text("selectionText","Drag across the spectrum to select a frequency region.");text("bandPower","Band power —");}}
function heatColor(v){const t=bounded((v+95)/85,0,1);if(t<.35){const k=t/.35;return [Math.round(8+18*k),Math.round(18+62*k),Math.round(35+103*k)];}if(t<.7){const k=(t-.35)/.35;return [Math.round(26+39*k),Math.round(80+136*k),Math.round(138+60*k)];}const k=(t-.7)/.3;return [Math.round(65+190*k),Math.round(216+25*k),Math.round(198-110*k)];}
function drawWaterfall(){const list=rows(),canvas=$("waterfall");if(!list.length){emptyCanvas(canvas,"Compact waterfall records appear here.");text("waterfallDetail","No spectral observations.");return;}
const ctx=canvas.getContext("2d"),w=canvas.width,h=canvas.height;ctx.fillStyle=COLORS.bg;ctx.fillRect(0,0,w,h);
const image=ctx.createImageData(w,h);for(let y=0;y<h;y++){const ri=Math.min(list.length-1,Math.floor(y*list.length/h)),codes=list[ri].codes;for(let x=0;x<w;x++){const k=Math.min(codes.length-1,Math.floor(x*codes.length/w));const code=codes[(k+codes.length/2)%codes.length];const color=heatColor(dbFromCode(code)),off=(y*w+x)*4;image.data[off]=color[0];image.data[off+1]=color[1];image.data[off+2]=color[2];image.data[off+3]=255;}}ctx.putImageData(image,0,0);
const boundaries=spectralBoundaries(list);let lastLabel=-30;ctx.font="10px system-ui";ctx.textAlign="left";
for(const boundary of boundaries){const y=boundary.index*h/list.length;ctx.strokeStyle=COLORS.amber;ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke();
    if(y-lastLabel>=20&&y<h-14){const label="G"+boundary.generation+"/E"+boundary.epoch+" · C"+boundary.config_id+" · "+formatHz(boundary.rate);const width=ctx.measureText(label).width;ctx.fillStyle="#0c1524dd";ctx.fillRect(3,y+1,width+8,13);ctx.fillStyle=COLORS.amber;ctx.fillText(label,7,y+11);lastLabel=y;}}
const sy=(state.row+.5)*h/list.length;ctx.strokeStyle="#ffffffbb";ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(0,sy);ctx.lineTo(w,sy);ctx.stroke();const omitted=state.data.decoded.diagnostics.omitted_spectral_rows||0;text("waterfallDetail",list.length+" visible rows"+(omitted?" · "+omitted+" earlier rows omitted from preview":"")+" · preserved record count "+(state.data.decoded.diagnostics.spectrum_frames||list.length)+" · "+boundaries.length+" acquisition/configuration boundaries (amber). Each row spans its own full input frequency range.");}
function selectSamples(bytes,origin,name){state.samples=new Int8Array(bytes.buffer,bytes.byteOffset,bytes.byteLength);state.sampleOrigin=String(origin);state.sampleName=name;$("sampleOffset").max=String(Math.max(0,state.samples.length/2-512));$("sampleOffset").value="0";$("sampleOffset").disabled=!state.samples.length;drawSamples();}
function drawSamples(){const bytes=state.samples;if(!bytes?.length){emptyCanvas($("timePlot"),"Original IQ8 is available from generated input, imported IQ8 or a complete event.");emptyCanvas($("iqPlot"),"No original sample window");return;}
const first=bounded(Number($("sampleOffset").value)||0,0,Math.max(0,bytes.length/2-1)),count=Math.min(512,bytes.length/2-first);const i=[],q=[];for(let j=0;j<count;j++){i.push(bytes[2*(first+j)]);q.push(bytes[2*(first+j)+1]);}
const a=axes($("timePlot"),-128,128,"Relative sample offset","IQ8 codes");lineInAxes(a,i,-128,128,COLORS.cyan);lineInAxes(a,q,-128,128,COLORS.purple);a.ctx.textAlign="right";a.ctx.fillStyle=COLORS.cyan;a.ctx.fillText("I",a.w-50,16);a.ctx.fillStyle=COLORS.purple;a.ctx.fillText("Q",a.w-30,16);
const c=$("iqPlot"),ctx=c.getContext("2d");ctx.fillStyle=COLORS.bg;ctx.fillRect(0,0,c.width,c.height);const cx=c.width/2,cy=c.height/2,scale=Math.min(c.width,c.height)*.42/128;ctx.strokeStyle=COLORS.grid;ctx.beginPath();ctx.moveTo(12,cy);ctx.lineTo(c.width-12,cy);ctx.moveTo(cx,12);ctx.lineTo(cx,c.height-12);ctx.stroke();ctx.fillStyle="#57dfd099";for(let j=0;j<count;j++)ctx.fillRect(cx+i[j]*scale-1,cy-q[j]*scale-1,2,2);ctx.fillStyle=COLORS.text;ctx.font="11px system-ui";ctx.textAlign="left";ctx.fillText("I",c.width-20,cy-5);ctx.fillText("Q",cx+6,18);
text("sampleTitle",state.sampleName);text("sampleDetail","Original sample "+(BigInt(state.sampleOrigin)+BigInt(first)).toString()+" · "+count+" of "+(bytes.length/2)+" retained IQ8 pairs");text("sampleOffsetValue",String(first));}
function drawEvents(){
    const events=state.data?.decoded?.events||[],groups=eventTimelineGroups(state.data),select=$("eventEpoch"),canvas=$("eventTimeline"),ctx=canvas.getContext("2d");
    select.replaceChildren();groups.forEach(group=>{const option=document.createElement("option");option.value=group.key;option.textContent="Generation "+group.generation+" · epoch "+group.epoch;select.appendChild(option);});
    let group=groups.find(item=>item.key===state.eventGroup)||groups[0];state.eventGroup=group?.key||null;select.value=state.eventGroup||"";
    ctx.fillStyle=COLORS.bg;ctx.fillRect(0,0,canvas.width,canvas.height);
    if(group){
        const origin=BigInt(group.origin),span=BigInt(group.end)-origin||1n,pad=50,w=canvas.width-2*pad;
        const position=index=>pad+w*Number(BigInt(index)-origin)/Number(span);
        ctx.strokeStyle=COLORS.grid;ctx.beginPath();ctx.moveTo(pad,105);ctx.lineTo(canvas.width-pad,105);ctx.stroke();
        for(const truth of group.truth){const begin=position(truth.first),end=position(truth.end_exclusive);ctx.fillStyle="#7f92aa66";ctx.fillRect(begin,30,Math.max(2,end-begin),18);}
        for(const event of group.events){
            const start=position(event.first_index),end=position((BigInt(event.first_index)+BigInt(event.total_pairs)).toString());
            ctx.fillStyle=event.complete?(event.retention_truncated||event.short_prehistory?COLORS.red:COLORS.amber):"#ff8a8755";ctx.fillRect(start,65,Math.max(3,end-start),20);
            const trigger=position(event.trigger_index);ctx.strokeStyle="#fff";ctx.beginPath();ctx.moveTo(trigger,58);ctx.lineTo(trigger,93);ctx.stroke();
        }
        ctx.fillStyle=COLORS.text;ctx.font="11px system-ui";ctx.textAlign="left";ctx.fillText("Sample "+group.origin,pad,128);ctx.textAlign="right";ctx.fillText("End "+group.end+" exclusive",canvas.width-pad,128);
    }else emptyCanvas(canvas,"No retained event timelines in this result.");
    const container=$("eventList");container.replaceChildren();
    if(!events.length){const p=document.createElement("p");p.className="empty";p.textContent="No event records. Quiet warmup, detector thresholds, holdoff and finite source duration can explain this result.";container.appendChild(p);}
    events.forEach((event,index)=>{
        const button=document.createElement("button");button.className="event-row"+(state.event===index?" selected":"");
        const name=document.createElement("strong");name.textContent="Event "+event.event_id+" · G"+event.generation+"/E"+event.epoch+" · config "+event.config_id;
        const detail=document.createElement("span");detail.textContent="Trigger "+event.trigger_index+" · "+event.received_pairs+" / "+event.total_pairs+" pairs · "+eventRetentionDescription(event);button.append(name,detail);
        button.addEventListener("click",()=>{state.event=index;state.eventGroup=event.generation+":"+event.epoch;$("saveEvent").disabled=!event.complete;if(event.complete){selectSamples(decodeBase64(event.iq8_b64),event.first_index,"Event "+event.event_id+" · original retained input");switchTab("samples");}drawEvents();});container.appendChild(button);
    });
}
function drawChannels(){
    const channels=state.data?.decoded?.channels||[],select=$("channelSelect");
    if(select.options.length!==channels.length){select.replaceChildren();channels.forEach((channel,i)=>{const option=document.createElement("option");option.value=String(i);option.textContent="Channel "+channel.channel_id+" · "+formatHz(channel.center_hz)+" · G"+channel.generation+"/E"+channel.epoch;select.appendChild(option);});}
    if(!channels.length){emptyCanvas($("channelPlot"),"Choose CHANNEL or MULTICHANNEL to inspect translated and decimated output.");text("channelStats","No selected-channel records in this workload.");text("identityDetail","");return;}
    const channel=channels[bounded(state.channel,0,channels.length-1)],samples=channel.samples.slice(0,2048),breaks=channel.break_before||[];select.value=String(state.channel);
    const view=$("channelView").value;let bound=.1;for(const row of samples)bound=Math.max(bound,Math.abs(row[0]),Math.abs(row[1]));
    if(view==="envelope"){
        const values=samples.map(x=>x.length>=4?x[2]:Math.hypot(x[0],x[1])),hi=Math.max(.1,...values),plot=axes($("channelPlot"),0,hi,"Selected channel sample",samples[0]?.length>=4?"Native envelope":"Envelope derived from IQ16");
        lineInAxes(plot,values,0,hi,COLORS.cyan,1,false,breaks);
    }else if(view==="fm"){
        if(samples[0]?.length<4)emptyCanvas($("channelPlot"),"Select rich I/Q + envelope + FM records and rerun.");
        else{
            const values=samples.map((x,i)=>channel.fm_valid?.[i]?x[3]:NaN),finite=values.filter(Number.isFinite);
            if(!finite.length)emptyCanvas($("channelPlot"),"No valid FM phase differences in this retained window.");
            else{const lo=Math.min(0,...finite),hi=Math.max(.1,...finite),plot=axes($("channelPlot"),lo,hi,"Selected channel sample","Native FM · Hz");lineInAxes(plot,values,lo,hi,COLORS.cyan,1,false,breaks);}
        }
    }else{const plot=axes($("channelPlot"),-bound,bound,"Selected channel output sample","Normalized I/Q");lineInAxes(plot,samples.map(x=>x[0]),-bound,bound,COLORS.cyan,1,false,breaks);lineInAxes(plot,samples.map(x=>x[1]),-bound,bound,COLORS.purple,1,false,breaks);}
    text("channelDetail","Center "+formatHz(channel.center_hz)+" · output rate "+formatHz(channel.output_rate_hz)+" · factor "+channel.stride);
    let extra="";if(samples[0]?.length>=4){const valid=samples.filter((_,i)=>channel.fm_valid?.[i]);const average=valid.reduce((sum,x)=>sum+x[3],0)/Math.max(1,valid.length);extra=" · "+valid.length+" valid FM differences · mean "+formatHz(average);}
    text("channelStats",channel.pairs+" output pairs · "+samples.length+" plotted · group delay "+channel.group_delay_input_samples+" input samples · "+channel.encoding+extra);
    text("identityDetail","First causal input sample "+channel.first_index+" · generation "+channel.generation+" / epoch "+channel.epoch+" · "+(channel.discontinuities||0)+" output index gaps · "+(channel.fm_validity_semantics||"NO FM VALIDITY METADATA").replaceAll("_"," ").toLowerCase());
}
function featureRows(){return (state.data?.decoded?.stats||[]).filter(item=>activityObservation(item)!==null);}
function makeTable(target,headers,rows){
    target.replaceChildren();const table=document.createElement("table");table.className="diagnostics";
    if(headers){const head=document.createElement("thead"),tr=document.createElement("tr");headers.forEach(text=>{const cell=document.createElement("th");cell.textContent=text;tr.appendChild(cell);});head.appendChild(tr);table.appendChild(head);}
    const body=document.createElement("tbody");rows.forEach(row=>{const tr=document.createElement("tr");row.forEach(value=>{const td=document.createElement("td");td.textContent=String(value);tr.appendChild(td);});body.appendChild(tr);});table.appendChild(body);target.appendChild(table);
}
function drawActivity(){
    const list=featureRows(),select=$("featureSnapshot");
    if(select.options.length!==list.length){select.replaceChildren();list.forEach((item,index)=>{const f=activityObservation(item),option=document.createElement("option");option.value=String(index);option.textContent="Statistics "+(index+1)+" · E"+f.epoch+(f.mode==="INTERVAL_AGGREGATE"?" · "+f.rows+" rows":" · snapshot");select.appendChild(option);});}
    if(!list.length){
        emptyCanvas($("occupancyPlot"),"This recording has no resident regional observations.");emptyCanvas($("occupancyHistory"),"Run SPECTRAL or HYBRID with a current native engine.");text("activityDetail","Periodic production statistics are separate from compact spectrum bins.");text("activitySummary","");text("peakTracks","No resident peak tracks available.");text("bandMeasurement","No native band measurement available.");text("bandMeasurementNote","");return;
    }
    state.featureIndex=bounded(state.featureIndex,0,list.length-1);select.value=String(state.featureIndex);
    const item=list[state.featureIndex],view=activityObservation(item),feature=view.latest,rate=view.rate;
    const plot=axes($("occupancyPlot"),0,100,"Relative input frequency","Occupied FFT bins · %");
    for(let k=0;k<16;k++){
        const x=plot.p.left+plot.xwidth*k/16,width=Math.max(1,plot.xwidth/16-4),high=plot.yheight*bounded(view.maximum[k],0,1),mean=plot.yheight*bounded(view.mean[k],0,1);
        plot.ctx.fillStyle=COLORS.cyan;plot.ctx.fillRect(x+2,plot.p.top+plot.yheight-high,width,high);
        if(view.mode==="INTERVAL_AGGREGATE"){plot.ctx.fillStyle=COLORS.amber;plot.ctx.fillRect(x+2+width*.25,plot.p.top+plot.yheight-mean,width*.5,mean);}
    }
    plot.ctx.fillStyle=COLORS.text;plot.ctx.textAlign="center";for(let k=0;k<=4;k++)plot.ctx.fillText(formatHz((k/4-.5)*rate),plot.p.left+plot.xwidth*k/4,plot.h-18);
    plot.ctx.textAlign="right";plot.ctx.fillStyle=COLORS.cyan;plot.ctx.fillText(view.mode==="INTERVAL_AGGREGATE"?"Maximum":"Snapshot",plot.w-100,14);
    if(view.mode==="INTERVAL_AGGREGATE"){plot.ctx.fillStyle=COLORS.amber;plot.ctx.fillText("Mean",plot.w-25,14);}
    text("activityDetail","Statistics "+(state.featureIndex+1)+" / "+list.length+" · "+(view.mode==="INTERVAL_AGGREGATE"?view.rows+" averaged spectral rows":"latest-row snapshot only")+" · samples "+view.first_index+" to "+view.end_index+" exclusive · G"+view.generation+"/E"+view.epoch+" · FFT "+view.fft_size);
    const percent=value=>Number.isFinite(value)?(100*value).toFixed(2)+"%":"unreported";
    text("activitySummary","Native occupied-bin fraction · mean "+percent(view.mean_fraction)+" · maximum "+percent(view.maximum_fraction)+(view.saturated?" · COUNTERS SATURATED":"")+". These are averaged FFT-row observations, not calibrated RF occupancy probabilities.");
    const canvas=$("occupancyHistory"),ctx=canvas.getContext("2d");ctx.fillStyle=COLORS.bg;ctx.fillRect(0,0,canvas.width,canvas.height);
    for(let x=0;x<list.length;x++){
        const values=activityObservation(list[x]).maximum;
        for(let k=0;k<16;k++){const color=heatColor(-95+85*bounded(values[k],0,1));ctx.fillStyle="rgb("+color.join(",")+")";ctx.fillRect(Math.floor(x*canvas.width/list.length),Math.floor((15-k)*canvas.height/16),Math.ceil(canvas.width/list.length),Math.ceil(canvas.height/16));}
    }
    ctx.strokeStyle="#ffffffaa";ctx.lineWidth=2;ctx.strokeRect(state.featureIndex*canvas.width/list.length,1,canvas.width/list.length,canvas.height-2);
    const tracks=(Array.isArray(feature.tracks)?feature.tracks:[]).filter(track=>track.active!==false&&Number.isInteger(track.bin)&&Number.isFinite(track.power)).sort((a,b)=>b.power-a.power);
    if(tracks.length)makeTable($("peakTracks"),["Relative frequency","Consecutive rows","Age","Power"],tracks.map(track=>[formatHz(relativeBinHz(track.bin,feature.fft_size,rate)),track.consecutive,track.age,track.power.toExponential(3)]));
    else text("peakTracks","No active narrowband candidate tracks in the latest row ("+feature.first_index+" to "+feature.end_index+").");
    const measurement=item.value.band_measurement;
    if(!measurement){text("bandMeasurement","No native selected-band measurement in this record.");text("bandMeasurementNote","");return;}
    const required=measurement.signal_present===true?["band_power","excess_power","peak_hz","centroid_hz","rms_spread_hz","occupied_low_hz","occupied_high_hz","occupied_width_hz"]:["band_power","excess_power"];
    if(required.some(key=>!Number.isFinite(measurement[key]))){text("bandMeasurement","Incomplete or nonnumeric band measurement metadata.");text("bandMeasurementNote","The original record remains in the saved observation.");return;}
    const common=[["Measurement row span",String(measurement.first_index)+" to "+String(measurement.end_index)+" exclusive"],["Band power",measurement.band_power.toExponential(4)],["Noise-subtracted excess",measurement.excess_power.toExponential(4)]];
    if(measurement.signal_present===true){
        common.push(["Peak relative frequency",formatHz(measurement.peak_hz)],["Power centroid",formatHz(measurement.centroid_hz)],["RMS frequency spread",formatHz(measurement.rms_spread_hz)],["Occupied low bin center",formatHz(measurement.occupied_low_hz)],["Occupied high bin center",formatHz(measurement.occupied_high_hz)],["Occupied width, including bins",formatHz(measurement.occupied_width_hz)]);
    }else common.push(["Detected excess","None in the configured region"]);
    if(Number.isFinite(measurement.band_low_hz)&&Number.isFinite(measurement.band_high_hz))common.unshift(["Configured region",formatHz(measurement.band_low_hz)+" to "+formatHz(measurement.band_high_hz)]);
    if(Number.isFinite(measurement.occupied_fraction))common.push(["Selected occupied fraction",(100*measurement.occupied_fraction).toFixed(1)+"%"]);
    makeTable($("bandMeasurement"),null,common);
    text("bandMeasurementNote",measurement.spans_nyquist_seam?"The occupied interval touches both Nyquist edges. A narrow wrapped signal can have a misleading linear centroid or full-span width. Bin-resolved observations are not calibrated RF bandwidth.":"Latest-row measurements do not describe the entire statistics interval. Window leakage, noise floor and adjacent signals affect these estimates. Positive excess is a numerical condition, not a detector decision; no calibrated RF bandwidth is implied.");
}

function diagnosticRows(){const d=state.data?.decoded?.diagnostics||{},report=state.data?.engine_report||{},rows=[];
const nativeIdentity=report.source_commit?report:state.data?.decoded?.configs?.[0]?.value||{};
rows.push(["Evidence class",state.data?.classification||"—"],["Native source commit",nativeIdentity.source_commit||"unreported"],["Native source worktree",nativeIdentity.source_dirty===true?"DIRTY DEVELOPMENT BUILD":nativeIdentity.source_dirty===false?"clean at compile configuration":"unreported"],["Original record SHA-256",state.data?.decoded?.file_sha256||"—"],["CRC-valid framed records",d.valid_frames||0],["CRC errors",d.crc_errors||0],["Invalid payloads",d.invalid_payloads||0],["Missing export sequence values",d.missing_export_records||0],["Reordered or duplicate export records",d.reordered_or_duplicate_export||0],["Raw index discontinuities",d.raw_index_discontinuities||0],["Channel index discontinuities",d.channel_index_discontinuities||0],["Decoder event-preview storage refusals",d.event_storage_refusals||0]);
if(report.processing_us)for(const key of ["median","p95","p99","max","total"])if(report.processing_us[key]!==undefined)rows.push(["Host processing "+key+" · µs",report.processing_us[key]]);
const graph=report.graph||state.data?.decoded?.stats?.at(-1)?.value;if(graph)for(const [key,value]of Object.entries(graph))if(typeof value==="number"||typeof value==="string")rows.push(["Graph · "+key,value]);
if(report.memory)for(const [key,value]of Object.entries(report.memory))rows.push(["Host workspace · "+key,value]);
if(report.transport?.lanes){const lanes=report.transport.lanes;for(const [lane,value]of Object.entries(lanes))if(typeof value==="object"&&value)for(const [key,n]of Object.entries(value))if(typeof n==="number")rows.push(["Transport "+lane+" · "+key,n]);}
rows.push(["ESP32-S3 runtime timing","NOT RUN by this offline evaluator"],["Physical receive / calibrated RF","NOT ESTABLISHED by generated or replay processing"]);return rows;}
function drawDiagnostics(){const target=$("diagnosticTable");target.replaceChildren();const table=document.createElement("table");table.className="diagnostics";const body=document.createElement("tbody");for(const [label,value]of diagnosticRows()){const tr=document.createElement("tr"),th=document.createElement("th"),td=document.createElement("td");th.scope="row";th.textContent=label;td.textContent=String(value);if((/error|invalid|refusal|missing|discontinuities/i).test(label)&&typeof value==="number"&&value>0)td.className="warn";tr.append(th,td);body.appendChild(tr);}table.appendChild(body);target.appendChild(table);text("reportText",JSON.stringify({source:state.data?.source,settings:state.data?.settings,engine_report:state.data?.engine_report,diagnostics:state.data?.decoded?.diagnostics,sequence_issues:state.data?.decoded?.sequence_issues,errors:state.data?.decoded?.errors,configs:state.data?.decoded?.configs,stats:state.data?.decoded?.stats},null,2));}
function updateMetrics(){const data=state.data,source=data.source,diag=data.decoded.diagnostics,inputBytes=state.input?.length||source.pairs*2||0,recordBytes=data.decoded.file_bytes;const pairs=source.pairs||inputBytes/2;const rate=source.sample_rate_hz||currentRow()?.sample_rate_hz||0;text("metricInput",pairs?pairs.toLocaleString()+" pairs":"Saved records");let duration=rate?(pairs/rate).toFixed(3)+" s of retained pairs at nominal "+formatHz(rate):"Rate from record metadata";if(source.missing_index_pairs&&source.missing_index_pairs!=="0"){const span=indexDifference(source.index_span_pairs,"0");duration+=" · "+(Number.isFinite(span)&&rate?(span/rate).toFixed(3)+" s indexed span":source.index_span_pairs+" indexed pairs")+" · "+source.missing_index_pairs+" missing pairs";}text("metricDuration",duration);text("metricExport",formatBytes(recordBytes));const ratio=recordBytes?inputBytes/recordBytes:0;text("metricReduction",inputBytes?(ratio>=1?ratio.toFixed(1)+"× smaller than original IQ8":(recordBytes/inputBytes).toFixed(2)+"× original IQ8 bytes"):"Framed record bytes");const events=data.decoded.events,complete=events.filter(x=>x.complete).length;text("metricEvents",String(events.length));text("metricEventState",complete+" complete · "+(events.length-complete)+" incomplete delivery");const processing=data.engine_report?.processing_us?.total;text("metricCompute",Number.isFinite(processing)?(processing/1000).toFixed(2)+" ms":"Unmeasured");const labels=data.decoded.source_labels;let badge=data.classification==="HOST_NATIVE_GENERATED_INPUT"?"GENERATED":data.classification==="HOST_NATIVE_IQS_REPLAY"?(source.example_id?"ARCHIVED IQS REPLAY":"IQS1 REPLAY"):data.classification==="HOST_NATIVE_REPLAY"?"IQ8 REPLAY":labels.includes("PHYSICAL_RECORD_FLAG")?"PHYSICAL FLAG · REPLAY":"SAVED RECORDS";text("sourceBadge",badge);$("sourceBadge").classList.toggle("warning",badge.includes("PHYSICAL"));text("classification",data.classification.replaceAll("_"," "));const name=source.example_label||(source.signal?source.signal.replaceAll("-"," "):source.filename||"Saved observation");text("experimentTitle",name.charAt(0).toUpperCase()+name.slice(1)+" · "+(data.settings?.profile?.toUpperCase()||"record inspection"));text("sourceDetail",(source.note||"Generated IQ8 processed by the production C graph.")+(source.index_semantics?" Index identity: "+source.index_semantics.replaceAll("_"," ").toLowerCase()+".":""));$("exportRecords").disabled=!data.recording_b64;$("saveReceipt").disabled=false;$("saveInput").disabled=!(data.input_iq8_b64||data.input_iqs_b64);$("saveInput").textContent=data.input_iqs_b64?"Save original IQS1":"Save original IQ8";$("freeze").disabled=!rows().length;$("play").disabled=rows().length<2;$("row").disabled=!rows().length;$("row").max=String(Math.max(0,rows().length-1));const identity=data.engine_report||data.decoded.configs?.[0]?.value||{};text("engineBadge",(data.engine_report?"Native C engine":"Saved-record decoder")+(identity.source_dirty===true?" · development build":""));$("engineBadge").classList.toggle("warning",identity.source_dirty===true);}
function applyResult(data){
    stopPlayback();state.data=data;state.row=strongestRow(data.decoded.spectra);state.channel=0;state.event=null;state.selection=null;state.input=null;state.segments=[];state.iqsBytes=null;state.sourceFrames=[];state.rawWindows=[];state.featureIndex=0;state.eventGroup=null;
    $("featureSnapshot").replaceChildren();
    $("inputSegment").replaceChildren();$("inputFrameControl").hidden=true;$("saveEvent").disabled=true;$("channelSelect").replaceChildren();
    const addOption=(i,label)=>{const option=document.createElement("option");option.value=String(i);option.textContent=label;$("inputSegment").appendChild(option);};
    if(data.input_iq8_b64){
        const bytes=decodeBase64(data.input_iq8_b64);state.input=new Int8Array(bytes.buffer,bytes.byteOffset,bytes.byteLength);state.segments=data.source.segments||[{file_first:0,count:bytes.length/2,first_index:data.source.first_index||"0",epoch:data.source.epoch||1}];
        state.segments.forEach((segment,i)=>addOption(i,"Epoch "+segment.epoch+" · "+segment.first_index));useInputSegment(0);
    }else if(data.input_iqs_b64){
        state.iqsBytes=decodeBase64(data.input_iqs_b64);state.sourceFrames=data.source.frames;state.sourceFrames.slice(0,512).forEach((frame,i)=>addOption(i,"Frame "+frame.sequence+" · E"+frame.epoch));
        $("inputFrameControl").hidden=false;$("inputFrameNumber").max=String(state.sourceFrames.length);useInputFrame(0);
    }else if(data.decoded.raw_windows?.length){
        state.rawWindows=data.decoded.raw_windows;state.rawWindows.forEach((window,i)=>addOption(i,"Raw "+window.first_index+" · G"+window.generation+"/E"+window.epoch));useInputSegment(0);
    }else{state.samples=null;drawSamples();}
    state.featureIndex=Math.max(0,featureRows().length-1);updateMetrics();setRow(state.row);drawEvents();drawChannels();drawActivity();drawDiagnostics();status("Experiment complete. Initial spectrum selects the strongest retained peak; original sample and record identities are available in the receipt.");
}
function settings(){const stages=$("stages").value?$("stages").value.split(",").map(Number):[];return {band_low_hz:$("measurementFullBand").checked?-numeric("rate")/2:numeric("bandLow"),band_high_hz:$("measurementFullBand").checked?numeric("rate")/2:numeric("bandHigh"),occupied_fraction:numeric("occupiedFraction"),stats_every_samples:numeric("statsEvery"),window:$("window").value,power_backend:$("powerBackend").value,stages,taps:numeric("taps"),channel_cutoff:numeric("channelCutoff"),channel_backend:$("channelBackend").value,warmup_windows:numeric("warmupWindows"),release_windows:numeric("releaseWindows"),release_ratio:numeric("releaseRatio"),noise_alpha:numeric("noiseAlpha"),capture_capacity:numeric("captureCapacity"),capture_slots:numeric("captureSlots"),retrigger:$("retrigger").value,spectral_ratio:numeric("spectralRatio"),peak_persistence:numeric("peakPersistence"),first_index:canonicalOrigin($("firstIndex").value),epoch:numeric("epoch"),generation:numeric("generation"),source_config_id:numeric("sourceConfigId"),gap_at:numeric("gapAt"),gap_size:numeric("gapSize"),profile:$("profile").value,rate:numeric("rate"),fft:numeric("fft"),hop:Math.max(1,Math.round(numeric("fft")*(1-numeric("overlap")))),average:numeric("average"),factor:numeric("factor"),centers_hz:$("centers").value.split(",").map(x=>Number(x.trim())),channel_format:$("channelFormat").value,pre:numeric("pre"),post:numeric("post"),trigger_ratio:numeric("triggerRatio"),trigger_floor:numeric("triggerFloor"),trigger_window:numeric("triggerWindow"),attack:numeric("attack"),holdoff:numeric("holdoff"),block:numeric("block"),export_budget:numeric("exportBudget"),stall_every:numeric("stallEvery"),stall_blocks:numeric("stallBlocks")};}
function encodeBase64(bytes){let text="";const stride=16384;for(let i=0;i<bytes.length;i+=stride)text+=String.fromCharCode(...bytes.subarray(i,i+stride));return btoa(text);}
async function run(){if(state.busy)return;state.busy=true;$("run").disabled=true;document.body.classList.add("working");stopPlayback();status("Processing a finite sample population with the native resident engine…");
try{const source=$("source").value,request={source};if(source!=="records")request.settings=settings();if(source==="generated")request.generator={signal:$("signal").value,pairs:numeric("pairs"),seed:numeric("seed"),frequency_hz:numeric("frequency"),amplitude:numeric("amplitude"),noise:numeric("noise")};else if(source==="example"){request.example_id=$("archivedExample").value;}else{const file=$("recording").files[0];if(!file)throw new Error("Choose the local recording to inspect.");const limit=source==="iq8"?524288:33554432;if(file.size>limit)throw new Error("This file exceeds the bounded "+formatBytes(limit)+" import limit.");request.data_b64=encodeBase64(new Uint8Array(await file.arrayBuffer()));request.filename=file.name;request.authorized=$("authorized").checked;if((source==="iq8"||source==="iqs")&&$("provenanceFile").files[0]){const f=$("provenanceFile").files[0];if(f.size>16384)throw new Error("Provenance JSON exceeds16KiB.");request.provenance=JSON.parse(await f.text());if(request.provenance.first_index!==undefined)canonicalOrigin(request.provenance.first_index);}}
const response=await fetch("/api/run",{method:"POST",headers:{"Content-Type":"application/json","X-SRI-Session":state.session},body:JSON.stringify(request)});const result=await response.json();if(!response.ok)throw new Error(result.error||"Experiment failed");applyResult(result);
}catch(error){status(error.message||String(error),true);}finally{state.busy=false;$("run").disabled=false;document.body.classList.remove("working");}}
function switchTab(name){for(const button of document.querySelectorAll("[data-tab]"))button.classList.toggle("active",button.dataset.tab===name);for(const panel of document.querySelectorAll(".tab-panel"))panel.hidden=panel.id!=="tab-"+name;if(name==="samples")drawSamples();if(name==="events")drawEvents();if(name==="channels")drawChannels();if(name==="activity")drawActivity();}
function sourceChanged(){const source=$("source").value;$("exampleControls").hidden=source!=="example";$("fileControls").hidden=source==="generated"||source==="example";$("generatorControls").hidden=source!=="generated";$("authorizationLine").hidden=source!=="iq8"&&source!=="iqs";$("run").textContent=source==="records"?"Inspect saved records":"Run finite experiment";$("recording").accept=source==="records"?".sri,.bin":source==="iqs"?".iqs,.bin":".iq8,.bin";$("provenanceControls").hidden=source!=="iq8"&&source!=="iqs";$("firstIndex").disabled=source==="iqs"||source==="example";if(source==="iqs"||source==="example")$("firstIndex").value="0";$("gapControls").hidden=source!=="generated";if(source!=="generated"){$("gapAt").value="0";$("gapSize").value="0";}if(source==="example")applyArchivedExample();updateChannelBudget();}
function configureArchivedExamples(catalog){
    state.examples=Array.isArray(catalog?.examples)?catalog.examples:[];
    const select=$("archivedExample");select.replaceChildren();
    for(const example of state.examples){const option=document.createElement("option");option.value=example.id;option.textContent=example.label;select.appendChild(option);}
    const choice=$("source").querySelector('option[value="example"]');choice.disabled=!state.examples.length;
    choice.textContent=state.examples.length?"Included archived campaign examples":"Included archives · unavailable in this package";
    if(catalog?.errors?.length)choice.title=catalog.errors.join("; ");
}
function applyArchivedExample(){
    const example=state.examples.find(item=>item.id===$("archivedExample").value);if(!example)return;
    const meta=example.provenance||{};
    $("rate").value=String(example.sample_rate_hz);
    for(const [field,id]of [["epoch","epoch"],["generation","generation"],["source_config_id","sourceConfigId"]]){
        if(Number.isSafeInteger(meta[field]))$(id).value=String(meta[field]);
    }
    $("firstIndex").value="0";$("gapAt").value="0";$("gapSize").value="0";
    text("exampleDetail",example.label+". "+(meta.original_samples??"Unreported")+" original pairs; "+(meta.observed_sample_gap_events??"unreported")+" recorded sample gaps; "+(meta.observed_missing_samples??"unreported")+" missing pairs. Nominal rate "+formatHz(example.sample_rate_hz)+". SHA-256 "+example.input_sha256+". Full source commit, Git blob and historical campaign identity remain in the receipt.");
    updateMeasurementBand();updateChannelBudget();
}
$("archivedExample").addEventListener("change",applyArchivedExample);
function updateChannelBudget(){const stages=$("stages").value?$("stages").value.split(",").map(Number):[],factor=stages.length?stages.reduce((a,b)=>a*b,1):numeric("factor");$("factor").disabled=stages.length>0;if(stages.length)$("factor").value=String(factor);$("channelCutoff").max=String(.499/factor);text("channelBudget",(stages.length?stages.join(" × ")+" cascade":"Single stage")+" · factor "+factor+" · cutoff "+formatHz((numeric("channelCutoff")||.4/factor)*numeric("rate"))+" at the input rate.");}
function updateMeasurementBand(){const full=$("measurementFullBand").checked;$("bandLow").disabled=full;$("bandHigh").disabled=full;if(full){$("bandLow").value=String(-numeric("rate")/2);$("bandHigh").value=String(numeric("rate")/2);}}
$("measurementFullBand").addEventListener("change",updateMeasurementBand);$("rate").addEventListener("change",updateMeasurementBand);
$("measureSelection").addEventListener("click",()=>{if(!state.selection){status("Select a frequency region on the spectrum first.",true);return;}$("measurementFullBand").checked=false;$("bandLow").value=String(state.selection[0]);$("bandHigh").value=String(state.selection[1]);updateMeasurementBand();status("Selected band applied to native measurement controls. Run the finite experiment to measure it.");});
$("eventEpoch").addEventListener("change",()=>{state.eventGroup=$("eventEpoch").value;drawEvents();});
$("featureSnapshot").addEventListener("change",()=>{state.featureIndex=numeric("featureSnapshot");drawActivity();});
$("occupancyHistory").addEventListener("click",event=>{const list=featureRows();if(!list.length)return;const rect=$("occupancyHistory").getBoundingClientRect();state.featureIndex=Math.floor((event.clientX-rect.left)*list.length/rect.width);drawActivity();});
$("stages").addEventListener("change",updateChannelBudget);$("factor").addEventListener("change",updateChannelBudget);$("channelCutoff").addEventListener("change",updateChannelBudget);$("rate").addEventListener("change",updateChannelBudget);$("inputSegment").addEventListener("change",()=>useInputSegment(Number($("inputSegment").value)));$("inputFrameNumber").addEventListener("change",()=>useInputFrame(Math.floor(numeric("inputFrameNumber"))-1));$("channelView").addEventListener("change",drawChannels);
$("profile").addEventListener("change",()=>{const p=$("profile").value;if(p==="multichannel"){$("stages").value="4,8";$("taps").value="129";if($("centers").value.split(",").length<2)$("centers").value=[numeric("frequency"),-.16*numeric("rate"),.24*numeric("rate")].join(",");}else if(p==="channel"){$("stages").value="4,4";$("taps").value="65";$("centers").value=$("centers").value.split(",")[0];}if(p==="spectral-fast"){$("fft").value="128";$("overlap").value="0";$("average").value="16";}if(p==="spectral-hires"){$("fft").value="1024";$("overlap").value="0";$("average").value="8";}updateChannelBudget();});
$("provenanceFile").addEventListener("change",async()=>{try{const f=$("provenanceFile").files[0];if(!f)return;if(f.size>16384)throw new Error("Provenance JSON exceeds16KiB.");const m=JSON.parse(await f.text());if(m.first_index!==undefined&&$("source").value!=="iqs")$("firstIndex").value=canonicalOrigin(m.first_index);for(const [key,id]of [["epoch","epoch"],["generation","generation"],["sample_rate_hz","rate"],["source_config_id","sourceConfigId"]])if(m[key]!==undefined){if(!Number.isSafeInteger(m[key]))throw new Error(key+" must be an exact integer.");$(id).value=String(m[key]);}status("Provenance fields loaded. Original byte hash will be checked on Run.");}catch(e){status(e.message,true);}});
$("run").addEventListener("click",run);$("source").addEventListener("change",sourceChanged);$("row").addEventListener("input",()=>{stopPlayback();setRow(Number($("row").value));});$("sampleOffset").addEventListener("input",drawSamples);$("channelSelect").addEventListener("change",()=>{state.channel=Number($("channelSelect").value);drawChannels();});
$("play").addEventListener("click",()=>{if(state.timer){stopPlayback();return;}text("play","Pause");state.timer=setInterval(()=>setRow((state.row+1)%rows().length),120);});
$("freeze").addEventListener("click",()=>{const row=currentRow();if(!row)return;state.comparison=retainSpectrumReference(row,state.data);$("clearComparison").disabled=false;drawSpectrum();status("Amber comparison retained. Change the workload settings and run again to compare.");});
$("clearComparison").addEventListener("click",()=>{state.comparison=null;$("clearComparison").disabled=true;drawSpectrum();});
$("useSelection").addEventListener("click",()=>{if(!state.selection){status("Drag a frequency region on the spectrum first.",true);return;}$("centers").value=String(Math.round((state.selection[0]+state.selection[1])/2));$("profile").value="channel";status("Selected center applied. Run the finite experiment to produce channel records.");});
$("exportRecords").addEventListener("click",()=>download("resident-observation.sri",decodeBase64(state.data.recording_b64)));
$("saveInput").addEventListener("click",()=>download(state.data.input_iqs_b64?"resident-original-input.iqs":"resident-original-input.iq8",decodeBase64(state.data.input_iqs_b64||state.data.input_iq8_b64)));
$("saveReceipt").addEventListener("click",()=>downloadJson("resident-receipt.json",{classification:state.data.classification,source:state.data.source,settings:state.data.settings,engine_report:state.data.engine_report,wire_schema:state.data.decoded.wire_schema,record_sha256:state.data.decoded.file_sha256,frozen_spectrum_reference:state.comparison,diagnostics:state.data.decoded.diagnostics,errors:state.data.decoded.errors,sequence_issues:state.data.decoded.sequence_issues}));
$("saveEvent").addEventListener("click",()=>{const event=state.data.decoded.events[state.event];if(event?.complete)download("resident-event-"+event.event_id+".iq8",decodeBase64(event.iq8_b64));});
for(const button of document.querySelectorAll("[data-tab]"))button.addEventListener("click",()=>switchTab(button.dataset.tab));
function spectrumFrequency(event){const canvas=$("spectrum"),rect=canvas.getBoundingClientRect(),x=(event.clientX-rect.left)*canvas.width/rect.width;return frequencyAt(bounded((x-58)/(canvas.width-78),0,1),currentRow()?.sample_rate_hz||numeric("rate"));}
$("spectrum").addEventListener("pointerdown",event=>{if(!currentRow())return;state.drag=spectrumFrequency(event);state.selection=[state.drag,state.drag];$("spectrum").setPointerCapture(event.pointerId);drawSpectrum();});
$("spectrum").addEventListener("pointermove",event=>{if(state.drag===null)return;const f=spectrumFrequency(event);state.selection=[Math.min(state.drag,f),Math.max(state.drag,f)];drawSpectrum();});
$("spectrum").addEventListener("pointerup",()=>{state.drag=null;});
$("waterfall").addEventListener("click",event=>{if(!rows().length)return;const r=$("waterfall").getBoundingClientRect();setRow(Math.floor((event.clientY-r.top)*rows().length/r.height));});
async function initialize(){for(const id of ["spectrum","waterfall","timePlot","iqPlot","eventTimeline","channelPlot","occupancyPlot","occupancyHistory"])emptyCanvas($(id),"Waiting for finite observation records.");sourceChanged();try{const response=await fetch("/api/info"),info=await response.json();state.session=info.session;configureArchivedExamples(info.archived_examples);text("engineBadge",info.engine_available?"Native C engine ready":"Native engine missing");if(info.engine_available){await run();}else{status("Native engine missing. Extract the complete evaluator archive, or select saved SRI records to inspect.",true);}}catch(error){status("Start the workbench with the supplied Windows launcher. The local server and native engine are required for processing.",true);text("engineBadge","Server unavailable");}}
initialize();
})();
