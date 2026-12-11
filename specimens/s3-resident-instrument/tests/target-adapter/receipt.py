"""Hash build-only adapter products; no physical operation or qualification."""
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

build, sdk, output = map(pathlib.Path, sys.argv[1:4])
root = pathlib.Path(__file__).resolve().parents[4]
output.mkdir(parents=True, exist_ok=True)
def git(directory, *args):
    return subprocess.check_output(["git", "-C", str(directory), *args], text=True).strip()
receipt = {"schema": "sri-adapter-build/1", "claim_class": "TARGET_BUILD",
           "physical_execution": "NOT_RUN", "source_commit": git(root, "rev-parse", "HEAD"),
           "source_tree": git(root, "rev-parse", "HEAD^{tree}"),
           "idf_commit": git(sdk, "rev-parse", "HEAD"),
           "artifacts": [], "source_files": []}
if receipt["idf_commit"] != "b774170ff46c393eeb5e495ea37936038d3f4f4f":
    raise SystemExit("IDF identity mismatch")
for pattern in ("*.elf", "*.bin", "*.map", "sdkconfig", "size.txt", "flasher_args.json",
                "CMakeCache.txt", "compile_commands.json", "bootloader/*.bin", "partition_table/*.bin"):
    for source in sorted(build.glob(pattern)):
        relative = source.relative_to(build)
        destination = output / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        receipt["artifacts"].append({"path": relative.as_posix(), "bytes": source.stat().st_size,
                                    "sha256": hashlib.sha256(source.read_bytes()).hexdigest()})
for directory in ("common", "idf", "tests/target-adapter"):
    for source in sorted((root / "specimens/s3-resident-instrument" / directory).rglob("*")):
        if source.is_file():
            receipt["source_files"].append({"path": source.relative_to(root).as_posix(),
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest()})
if not any(item["path"].endswith(".elf") for item in receipt["artifacts"]):
    raise SystemExit("No target ELF")
(output / "receipt.json").write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
