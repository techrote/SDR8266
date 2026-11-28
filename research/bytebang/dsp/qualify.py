#!/usr/bin/env python3
"""Finite DSP comparison receipt. Output is exclusively created, never replaced."""
from pathlib import Path
import argparse
from datetime import datetime,timezone
import json
import platform
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/"python"))
import numpy as np
from bytebang.audio import generate_audio,encode_audio,reconstruct_audio
from bytebang.chroma import generate_colour_line,decode_colour_line,pal_colour_framing
from bytebang.encoders import encode_sigma_delta2,unpack_bits
from bytebang.metrics import signal_metrics
from bytebang.artifacts import source_identity


def qualify():
    audio=[]
    for frequency in (100,1000,5000,10000,18000):
        source=generate_audio(duration=0.1,frequency=frequency)
        for method in ("pwm","pdm","sigma-delta","sigma-delta2-experimental"):
            before=time.perf_counter()
            if method=="sigma-delta2-experimental":
                levels=np.repeat((source+1)/2,32)
                packed=encode_sigma_delta2(levels)
                reconstruction=unpack_bits(packed,len(levels)).reshape(-1,32).mean(axis=1)*2-1
            else:
                wave=encode_audio(source,oversample=32,encoder=method)
                reconstruction=reconstruct_audio(wave)
            elapsed=time.perf_counter()-before
            audio.append({"encoder":method,"frequency_hz":frequency,"oversample":32,
                          "elapsed_host_seconds_encode_and_reconstruct":elapsed,
                          "metrics":signal_metrics(source,reconstruction,48000,frequency,20000)})
    chroma=[]
    for mode in ("pal","tal-phase"):
        for rate in (20_000_000,40_000_000,80_000_000):
            for method in ("pwm","pdm","sigma-delta"):
                wave=generate_colour_line(sample_rate=rate,encoder=method,mode=mode)
                try:
                    reconstructed,diagnostics=decode_colour_line(wave.packed,rate,wave.bit_count,mode=mode,return_diagnostics=True)
                    error=reconstructed.astype(float)-wave.source
                    result={"decode_status":"ACQUIRED","rgb_rmse_lsb":float(np.sqrt(np.mean(error*error))),
                            "rgb_peak_error_lsb":float(np.max(np.abs(error))),"diagnostics":diagnostics}
                except ValueError as error:
                    result={"decode_status":"NO_BURST","reason":str(error)}
                chroma.append({"mode":mode,"model_bit_rate":rate,"encoder":method,**result})
    return {"mission":"BYTEBANG-TV-001","evidence_class":"NATIVE PASS","signal_source":"MODELLED",
            "source_identity":source_identity(),
            "utc":datetime.now(timezone.utc).isoformat(),"host_platform":platform.platform(),
            "python":platform.python_version(),"numpy":np.__version__,
            "physical_execution":"NOT RUN","digital_output":"NOT RUN","rf_output":"NOT RUN",
            "audio_reconstruction":"integrate-and-dump32bit periods; no analogue load model",
            "colour_reconstruction":"known carrier/parity least-squares burst and pixel fit; no acquisition PLL",
            "colour_status_semantics":"ACQUIRED means coefficients recovered; inspect numeric fidelity, not a quality PASS",
            "pal_colour_framing":pal_colour_framing(),"audio":audio,"chroma":chroma}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    # Reserve before doing work; a failed run leaves an obvious incomplete
    # receipt instead of overwriting earlier evidence.
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("x",encoding="utf-8",newline="\n") as output:
        json.dump(qualify(),output,indent=2,sort_keys=True,allow_nan=False)
        output.write("\n")


if __name__=="__main__": main()
