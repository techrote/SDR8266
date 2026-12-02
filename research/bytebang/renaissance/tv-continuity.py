"""Continuous Q16 frame/line witnesses, offline only. No hardware APIs."""
import json
from pathlib import Path
import hashlib
import sys
import numpy as np
from PIL import Image
from bytebang.television import TvConfig, tv_levels
from bytebang.decoder import decode_tv
from bytebang.chroma import generate_colour_line, decode_colour_line, colour_bars
from bytebang.scenes import render_scene

Q = 65536
class SD1:
    def __init__(self):
        self.residual = 0
        self.samples = 0
    def push(self, a):
        a = np.asarray(a, dtype=float)
        if a.ndim != 1 or not 0 < a.size <= 8_000_000 or not np.isfinite(a).all() or np.any((a < 0)|(a > 1)):
            raise ValueError("invalid bounded levels")
        x = np.floor(a*Q + .5).astype(np.int64)
        cumulative = np.cumsum(x, dtype=np.int64) + self.residual
        counts = cumulative // Q
        self.residual = int(cumulative[-1] % Q)
        self.samples += a.size
        return np.diff(counts, prepend=0).astype(np.uint8)

def main(out):
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for profile in ("pal625", "pal-progressive", "tal"):
        cfg = TvConfig(profile=profile, width=64, height=48, sample_rate=20_000_000).validate()
        encoder = SD1()
        source = [render_scene("plasma", 64, 48, i) for i in range(3)]
        levels = [tv_levels(cfg, im) for im in source]
        global_reference = SD1().push(np.concatenate(levels))
        consumed = 0
        for frame, (im, a) in enumerate(zip(source, levels)):
            bits = np.concatenate([encoder.push(a[i:i+4093]) for i in range(0, len(a), 4093)])
            assert np.array_equal(bits, global_reference[consumed:consumed+len(bits)])
            consumed += len(bits)
            packed = np.packbits(bits, bitorder="big")
            decoded = decode_tv(packed, cfg.sample_rate, len(bits), width=64, height=48, profile=profile)
            Image.fromarray(decoded.frame).save(out/f"{profile}-{frame}.png")
            packed.tofile(out/f"{profile}-{frame}.bits")
            rows.append(dict(profile=profile,frame=frame,global_sample=consumed-len(bits),bits=len(bits),
                             residual=encoder.residual,rms=float(np.sqrt(np.mean((im.astype(float)-decoded.frame.astype(float))**2))),
                             sha256=hashlib.sha256(packed.tobytes()).hexdigest()))
    colour = []
    for rate in (40_000_000, 80_000_000):
        encoder = SD1()
        for frame, line in ((0,623),(0,624),(1,0),(1,1)):
            rgb = colour_bars()
            model = generate_colour_line(rgb, sample_rate=rate, line_index=line, frame_index=frame)
            bits = encoder.push(model.levels)
            packed = np.packbits(bits, bitorder="big")
            rec = dict(rate=rate,frame=frame,line=line,global_sample=(frame*625+line)*len(bits),residual=encoder.residual)
            try:
                result, diag = decode_colour_line(packed,rate,len(bits),width=len(rgb),line_index=line,frame_index=frame,return_diagnostics=True)
                rec.update(status="DECODED MODEL",rms=float(np.sqrt(np.mean((rgb.astype(float)-result.astype(float))**2))),diagnostics=diag)
                Image.fromarray(np.tile(result[None,:,:],(24,1,1))).resize((256,24)).save(out/f"chroma-{rate}-{frame}-{line}.png")
            except ValueError as exc:
                rec.update(status="REJECTED MODEL",reason=str(exc))
            colour.append(rec)
    result = dict(evidence="EXECUTED OFFLINE MODEL",physical="NOT RUN",frames=rows,colour_lines=colour,
                  colour_scope="contiguous line primitives across nominal frame origin; full PAL colour framing and blind PLL not implemented")
    (out/"tv-receipt.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2))
if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv)>1 else "dist/tv"))
