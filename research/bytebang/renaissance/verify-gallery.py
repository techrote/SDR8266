"""Independent file readers and manifest integrity witnesses."""
import hashlib, json, sys, wave
from pathlib import Path
from PIL import Image
p=Path(sys.argv[1])
m=json.loads((p/"gallery-receipt.json").read_text(encoding="utf-8"))
for name, rec in m["files"].items():
    data=(p/name).read_bytes()
    assert len(data)==rec["bytes"]
    assert hashlib.sha256(data).hexdigest()==rec["sha256"]
for f in p.glob("*.gif"):
    with Image.open(f) as im:
        assert im.size==(96,64) and im.n_frames==12
        for i in range(12):
            im.seek(i)
            im.load()
for f in p.glob("*.ppm"):
    with Image.open(f) as im:
        assert im.size==(96,64) and im.mode=="RGB"
        im.load()
for f in p.glob("*.wav"):
    with wave.open(str(f),"rb") as w:
        assert (w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes())==(1,2,16000,16000)
        assert len(w.readframes(16000))==32000
html=(p/"workbench.html").read_text(encoding="utf-8")
assert (p/"core.js").read_text(encoding="utf-8") in html
assert (p/"gallery.js").read_text(encoding="utf-8") in html
print("Independent GIF/PPM/WAV decoding, SHA-256 manifest and embedded module identity: PASS")
