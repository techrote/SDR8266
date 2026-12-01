/**
 * SDR-RENAISSANCE-SYNTHESIS-001: pinned-tree accounting, not a claim of raw replay.
 * No hardware access. The pure core can run in V8 or Node.
 */
export const RAW_SUFFIXES = [".cf32", ".e4u32", ".s26wire", ".cap20", ".raw32", ".native32le", ".iqs", ".rxmom4u32", ".sph1", ".spec"];
export function physicalKind(path) {
  if (!path.startsWith("evidence/physical/")) return null;
  const suffix = RAW_SUFFIXES.find(x => path.endsWith(x));
  if (suffix) return suffix.slice(1);
  if (path.endsWith(".gz")) return "compressed_trace";
  if (path.endsWith(".bin")) return "binary_unspecified";
  return null;
}
export function summarizeSnapshots(snapshots) {
  if (!Array.isArray(snapshots) || !snapshots.length) throw Error("snapshots required");
  const unique = new Map(), paths = new Map(), summaries = [];
  for (const s of snapshots) {
    if (!s.name || !/^[0-9a-f]{40}$/.test(s.commit) || s.truncated) throw Error("invalid or truncated snapshot");
    const seen = new Set(), countByKind = {}, bytesByKind = {};
    let files = 0, bytes = 0, physicalFiles = 0, physicalBytes = 0;
    for (const f of s.tree) {
      if (f.type !== "blob") continue;
      if (!f.path || seen.has(f.path) || !/^[0-9a-f]{40}$/.test(f.sha) || !Number.isSafeInteger(f.size) || f.size < 0) throw Error("invalid blob");
      seen.add(f.path); files++; bytes += f.size;
      if (f.path.startsWith("evidence/physical/")) { physicalFiles++; physicalBytes += f.size; }
      const kind = physicalKind(f.path);
      if (!kind) continue;
      countByKind[kind] = (countByKind[kind] || 0) + 1;
      bytesByKind[kind] = (bytesByKind[kind] || 0) + f.size;
      if (unique.has(f.sha) && unique.get(f.sha).bytes !== f.size) throw Error("same blob has inconsistent size");
      if (!unique.has(f.sha)) unique.set(f.sha, {bytes:f.size, kinds:new Set()});
      unique.get(f.sha).kinds.add(kind);
      if (!paths.has(f.path)) paths.set(f.path, new Map());
      const versions = paths.get(f.path);
      if (!versions.has(f.sha)) versions.set(f.sha, []);
      versions.get(f.sha).push(s.name);
    }
    summaries.push({name:s.name,commit:s.commit,tracked_files:files,tracked_bytes:bytes,physical_files:physicalFiles,physical_bytes:physicalBytes,physical_raw_or_trace_counts:countByKind,physical_raw_or_trace_bytes:bytesByKind});
  }
  const varying = [...paths].filter(([,v])=>v.size>1).map(([path,v])=>({path,versions:[...v].map(([git_blob,branches])=>({git_blob,branches}))})).sort((a,b)=>a.path.localeCompare(b.path));
  return {schema:"sdr8266-pinned-corpus-accounting-v1",evidence_class:"DERIVED_FROM_GIT_TREE_METADATA",scope:"Tracked blobs in six pinned branch snapshots; duplicate content deduplicated by Git blob identity. Tree accounting is not independent byte-hash, parser, or scientific validation of every capture.",source_snapshot_count:snapshots.length,snapshots:summaries,unique_physical_raw_or_trace_blobs:unique.size,unique_physical_raw_or_trace_bytes:[...unique.values()].reduce((a,v)=>a+v.bytes,0),physical_raw_or_trace_paths:paths.size,physical_raw_or_trace_paths_with_multiple_versions:varying,limitations:["Binary-unspecified is a filename category, not an inferred sample format.","Compressed traces are counted as compressed bytes, not reconstructed payload volume.","Identical raw blobs may appear in multiple experiments; deduplication does not count independent trials.","Only sampled retained captures are independently recomputed elsewhere in this mission."]};
}
export function selfTest() {
  const sha=n=>n.toString(16).padStart(40,"0");
  const f=(path,n,size)=>({type:"blob",path,sha:sha(n),size});
  const a={name:"a",commit:sha(1),tree:[f("evidence/physical/x.cf32",2,8),f("readme",3,5)]};
  const b={name:"b",commit:sha(4),tree:[f("evidence/physical/x.cf32",2,8),f("evidence/physical/y.iqs",5,12)]};
  const r=summarizeSnapshots([a,b]);
  if(r.unique_physical_raw_or_trace_blobs!==2 || r.unique_physical_raw_or_trace_bytes!==20 || r.snapshots[0].tracked_bytes!==13)throw Error("dedup/count oracle");
  b.tree[0]=f("evidence/physical/x.cf32",6,16);
  if(summarizeSnapshots([a,b]).physical_raw_or_trace_paths_with_multiple_versions.length!==1)throw Error("changed raw detection");
  let rejects=0;for(const x of [{...a,truncated:true},{...a,tree:[...a.tree,a.tree[0]]},{...a,tree:[{...a.tree[0],size:-1}]}])try{summarizeSnapshots([x]);}catch{rejects++;}
  if(rejects!==3)throw Error("fail-closed validation");
  return {tests:5,status:"PASS"};
}
// NODE_CLI
if (typeof process !== "undefined" && process.argv[1] && import.meta.url === (await import("node:url")).pathToFileURL(process.argv[1]).href) {
  const fs=await import("node:fs"), cp=await import("node:child_process"), path=await import("node:path");
  const root=path.resolve(process.argv[2] || ".");
  const output=process.argv[3] || "evidence/derived/sdr-renaissance-001/corpus-accounting.json";
  const pins=JSON.parse(fs.readFileSync(path.join(root,"evidence/derived/sdr-renaissance-001/source-snapshot.json"),"utf8"));
  const snapshots=pins.branches.map(b=>{
    const raw=cp.execFileSync("git",["ls-tree","-r","-l","-z",b.sha],{cwd:root,maxBuffer:32*1024*1024}).toString("utf8");
    const tree=raw.split("\0").filter(Boolean).map(line=>{
      const tab=line.indexOf("\t"), [mode,type,sha,size]=line.slice(0,tab).trim().split(/\s+/);
      return {path:line.slice(tab+1),mode,type,sha,size:Number(size)};
    });
    return {name:b.name,commit:b.sha,tree};
  });
  selfTest();
  const receipt=summarizeSnapshots(snapshots);
  fs.mkdirSync(path.dirname(output),{recursive:true});fs.writeFileSync(output,JSON.stringify(receipt,null,2)+"\n");
  console.log(JSON.stringify({status:"PASS",snapshots:receipt.source_snapshot_count,unique_raw_or_trace_blobs:receipt.unique_physical_raw_or_trace_blobs,output}));
}
