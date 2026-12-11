"""Build and receipt independently configured pinned target applications."""
import argparse,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=ROOT/"specimens/s3-resident-instrument"
PROFILES=("raw-reference","spectral-fast","spectral-hires","channel","multichannel","event","hybrid","diagnostic")
def main():
    p=argparse.ArgumentParser();p.add_argument("--group",choices=("baseline","memory"),required=True)
    p.add_argument("--idf",type=Path,required=True);p.add_argument("--dsp",type=Path,required=True)
    p.add_argument("--output",type=Path,default=ROOT/"build/sri-targets");a=p.parse_args()
    configs=[(x,"sram","esp-dsp") for x in PROFILES] if a.group=="baseline" else [
        ("event","hybrid","esp-dsp"),("hybrid","hybrid","esp-dsp"),("event","psram","esp-dsp"),
        ("hybrid","psram","esp-dsp"),("diagnostic","sram","portable"),("spectral-hires","sram","portable")]
    for profile,memory,backend in configs:
        key=f"{profile}-{memory}-{backend}";build=ROOT/"build"/("sri-build-"+key)
        cmd=[sys.executable,str(a.idf/"tools/idf.py"),"-C",str(SPEC),"-B",str(build),
            "-D","IDF_TARGET=esp32s3","-D",f"SDKCONFIG={build/'sdkconfig'}",
            "-D",f"SRI_PROFILE={profile}","-D",f"SRI_MEMORY={memory}","-D",f"SRI_BACKEND={backend}",
            "-D",f"ESP_DSP_DIR={a.dsp}"]
        subprocess.run(cmd+["build"],check=True,cwd=ROOT)
        result=subprocess.run(cmd+["size"],check=True,capture_output=True,text=True,cwd=ROOT)
        (build/"size.txt").write_text(result.stdout);print(result.stdout)
        subprocess.run([sys.executable,str(SPEC/"receipt.py"),profile,memory,backend,
            str(build),str(a.idf),str(a.dsp),str(a.output.resolve()/key)],check=True,cwd=ROOT)
if __name__=="__main__":main()
