"""Immutable source/configuration receipt. TARGET_BUILD_ONLY; no hardware operation."""
import hashlib,json,re,shlex,shutil,subprocess,sys
from pathlib import Path
PROFILES=("raw-reference","spectral-fast","spectral-hires","channel","multichannel","event","hybrid","diagnostic")
MEMORIES=("sram","psram","hybrid")
ROOT=Path(__file__).resolve().parents[2]
SPEC=Path(__file__).resolve().parent
def need(ok,msg):
    if not ok:raise ValueError(msg)
def git(root,ref="HEAD"):return subprocess.check_output(["git","-C",str(root),"rev-parse",ref],text=True).strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main(profile,memory,backend,generator,power,build,idf,dsp,out):
    build,idf,dsp,out=map(Path,(build,idf,dsp,out))
    need(profile in PROFILES and memory in MEMORIES and backend in ("portable","esp-dsp") and
         generator in ("lookup","analytic") and power in ("log10","threshold"),"identity")
    need(git(idf)=="b774170ff46c393eeb5e495ea37936038d3f4f4f","IDF pin")
    need(git(dsp)=="a53a0756833c045311ea1d79a2badf495cdfde4c","DSP pin")
    need(not subprocess.check_output(["git","status","--porcelain","--untracked-files=normal"],cwd=ROOT,text=True).strip(),
        "target receipt requires a clean committed checkout")
    need(not out.exists(),"refuse overwrite");out.mkdir(parents=True)
    config=(build/"sdkconfig").read_text()
    need('CONFIG_IDF_TARGET="esp32s3"' in config,"target mismatch")
    need(("CONFIG_SPIRAM=y" in config)==(memory!="sram"),"memory mismatch")
    if memory!="sram":
        for setting in ("CONFIG_SPIRAM_MODE_QUAD=y","CONFIG_SPIRAM_SPEED_40M=y","CONFIG_SPIRAM_USE_CAPS_ALLOC=y"):
            need(setting in config,"missing "+setting)
    commands=json.loads((build/"compile_commands.json").read_text())
    apps=[x for x in commands if x["file"].replace("\\","/").endswith("/s3-resident-instrument/main/app_main.c")]
    need(len(apps)==1,"app compile command")
    args=apps[0].get("arguments") or shlex.split(apps[0]["command"])
    selected=backend=="esp-dsp" and profile in ("spectral-fast","spectral-hires","hybrid","diagnostic")
    linked=selected or profile=="diagnostic"
    for setting in (f"-DSRI_PROFILE_ID={PROFILES.index(profile)}",f'-DSRI_PROFILE_NAME="{profile}"',
        f"-DSRI_MEMORY_ID={MEMORIES.index(memory)}",f'-DSRI_MEMORY_NAME="{memory}"',
        f"-DSRI_USE_ESP_DSP={int(selected)}",f'-DSRI_SOURCE_COMMIT="{git(ROOT)}"',"-DSRI_SOURCE_DIRTY=0",
        f"-DSRI_USE_LOOKUP={int(generator=='lookup')}",f'-DSRI_GENERATOR_NAME="{generator}"',
        f"-DSRI_POWER_ID={int(power=='threshold')}",f'-DSRI_POWER_NAME="{power}"'):
        need(setting in args,"compiler mismatch: "+setting)
    need(any("modules/fft/include" in x.replace("\\","/") for x in args)==linked,"DSP includes")
    compiler=next((Path(x) for x in args if x.endswith("gcc") and not x.startswith("-")),None)
    need(compiler is not None,"compiler unknown")
    nm=compiler.with_name(compiler.name[:-3]+"nm");objdump=compiler.with_name(compiler.name[:-3]+"objdump")
    elf=build/"s3_resident_instrument.elf"
    symbols=subprocess.check_output([str(nm),"--defined-only",str(elf)],text=True)
    optimized=bool(re.search(r"\bdsps_fft2r_fc32_aes3_?\b",symbols))
    need(optimized==linked,"S3 optimized symbol mismatch")
    for forbidden in ("esp_wifi_init","esp_wifi_start","esp_phy_load_cal_and_init"):
        need(not re.search(r"\b"+forbidden+r"\b",symbols),"radio initializer linked: "+forbidden)
    if linked:
        need("CONFIG_DSP_OPTIMIZED=y" in config,"DSP optimized config")
        match=re.search(r"^CONFIG_DSP_MAX_FFT_SIZE=(\d+)$",config,re.M)
        need(match and int(match.group(1))>=2048,"FFT table maximum")
    sections=subprocess.check_output([str(objdump),"-h",str(elf)],text=True)
    section_bytes={}
    for line in sections.splitlines():
        match=re.match(r"\s*\d+\s+(\S+)\s+([0-9a-fA-F]+)\s",line)
        if match:section_bytes[match.group(1)]=int(match.group(2),16)
    (out/"defined-symbols.txt").write_text(symbols);(out/"sections.txt").write_text(sections)
    for unit in ("sri_dsp.c","sri_dsp_esp.c","sri_multistage.c","sri_measurements.c","sri_graph.c","sri_signal_fast.c","sri_dsp_benchmark.c","sri_source_benchmark.c"):
        objects=list(build.rglob(unit+".obj"))
        if unit=="sri_dsp_esp.c" and not linked:
            need(not objects,"unexpected accelerated wrapper object");continue
        if unit in ("sri_dsp_benchmark.c","sri_source_benchmark.c") and profile!="diagnostic":
            need(not objects,"unexpected diagnostic object");continue
        need(len(objects)==1,"missing or ambiguous object: "+unit)
        (out/(unit+".disassembly.txt")).write_text(subprocess.check_output(
            [str(objdump),"-drwC",str(objects[0])],text=True))
    (out/"compiler-version.txt").write_text(subprocess.check_output([str(compiler),"--version"],text=True))
    for name in ("s3_resident_instrument.bin","s3_resident_instrument.elf","s3_resident_instrument.map",
        "sdkconfig","CMakeCache.txt","compile_commands.json","project_description.json","flasher_args.json",
        "size.txt","bootloader/bootloader.bin","partition_table/partition-table.bin"):
        src=build/name;need(src.is_file(),"missing "+name)
        dst=out/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
    # compile_commands references these response files; retain the effective
    # flags so later disassembly analysis can authenticate the compilation.
    need((build/"toolchain/cflags").is_file(),"missing compiler response flags")
    for name in ("toolchain/cflags","toolchain/cxxflags"):
        src=build/name
        if src.is_file():
            dst=out/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
    for label,directory in (("ESP-IDF",idf),("ESP-DSP",dsp)):
        licenses=[p for p in directory.glob("LICENSE*") if p.is_file()];need(licenses,"upstream license")
        for path in licenses:
            dst=out/"notices"/label/path.name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dst)
    sources={str(p.relative_to(ROOT)).replace("\\","/"):sha(p) for p in sorted(SPEC.rglob("*"))
        if p.is_file() and p.suffix in (".c",".h",".txt",".py",".defaults",".md",".json")}
    payloads={str(p.relative_to(out)).replace("\\","/"):{"bytes":p.stat().st_size,"sha256":sha(p)}
        for p in sorted(out.rglob("*")) if p.is_file()}
    record={"schema":"sri-target-build/1","source_commit":git(ROOT),"source_tree":git(ROOT,"HEAD^{tree}"),
        "profile":profile,"memory":memory,"backend":backend,"generator":generator,"power_backend":power,
        "esp_dsp_selected":selected,"esp_dsp_linked":linked,
        "s3_optimized_fft_symbol":optimized,"ordinary_radio_initializers_absent":True,
        "idf_commit":git(idf),"esp_dsp_commit":git(dsp),"idf_tools_json_sha256":sha(idf/"tools/tools.json"),
        "section_bytes":section_bytes,"files":payloads,"sources":sources,"classification":"TARGET_BUILD_ONLY",
        "target_execution":"NOT_RUN","hardware_timing":"NOT_MEASURED","physical_memory_peak":"NOT_MEASURED"}
    (out/"receipt.json").write_text(json.dumps(record,indent=2)+"\n")
    # Extract actual Xtensa ABI sizes from this exact ELF, independently of
    # host sizeof estimates. This remains build evidence, never a heap peak.
    readelf=compiler.with_name(compiler.name[:-3]+"readelf")
    subprocess.run([sys.executable,str(ROOT/"tools/s3_resident_elf_types.py"),
        str(out/elf.name),"--receipt",str(out/"receipt.json"),"--readelf",str(readelf),
        "--output",str(out/"compiled-types.json")],check=True)
    types=out/"compiled-types.json"
    record["files"][types.name]={"bytes":types.stat().st_size,"sha256":sha(types)}
    resource=out/"task-resources.json"
    subprocess.run([sys.executable,str(SPEC/"labs/task_resources.py"),str(types),
        "--expected-source",git(ROOT),"--output",str(resource)],check=True)
    record["files"][resource.name]={"bytes":resource.stat().st_size,"sha256":sha(resource)}
    (out/"receipt.json").write_text(json.dumps(record,indent=2)+"\n")
    print(json.dumps({"status":"PASS","profile":profile,"memory":memory,"backend":backend,
        "source_commit":record["source_commit"],"section_bytes":section_bytes}))
if __name__=="__main__":main(*sys.argv[1:])
