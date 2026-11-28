"""Practical offline-first BYTEBANG television, audio and serial lab CLI."""
from __future__ import annotations

import argparse
from dataclasses import asdict, fields
import json
from pathlib import Path
import sys
import time

import numpy as np

from .artifacts import load_capture, save_capture, save_image, write_json, source_identity


def emit(value):
    print(json.dumps(value, indent=2, sort_keys=True, allow_nan=False))


def add_configuration(parser):
    parser.add_argument("--config", type=Path, help="JSON TvConfig fields; explicit flags override")
    parser.add_argument("--profile", choices=("pal625", "pal-progressive", "tal"))
    parser.add_argument("--width", type=int)
    parser.add_argument("--height", type=int)
    parser.add_argument("--sample-rate", type=int)
    parser.add_argument("--total-lines", type=int, help="TAL only")
    parser.add_argument("--line-us", type=float, help="TAL line duration")
    parser.add_argument("--scene", default="plasma")
    parser.add_argument("--encoder", choices=("pwm", "pdm", "sigma-delta"), default="sigma-delta")


def configuration(args):
    from .television import TvConfig
    values = {}
    if getattr(args, "config", None):
        if args.config.stat().st_size > 8192:
            raise ValueError("configuration file exceeds 8192 bytes")
        values = json.loads(args.config.read_text(encoding="utf-8"))
        if not isinstance(values, dict):
            raise ValueError("configuration must be a JSON object")
    valid = {field.name for field in fields(TvConfig)}
    unknown = set(values) - valid
    if unknown:
        raise ValueError(f"unknown configuration fields: {sorted(unknown)}")
    for name in ("profile", "width", "height", "sample_rate", "total_lines", "line_us"):
        value = getattr(args, name, None)
        if value is not None and value != "auto":
            values[name] = value
    config = TvConfig(**values)
    if hasattr(config, "validate"):
        config.validate()
    return config


def decode_capture(capture, *, width=160, height=120, profile="auto", config=None):
    from .decoder import decode_tv
    if not float(capture.sample_rate).is_integer():
        raise ValueError("television decoder requires an integer nominal bit clock")
    options = dict(width=width, height=height, profile=profile)
    # Custom TAL geometry is receiver configuration, not measured discovery.
    # These hints do not bypass independent sync or integrity checks.
    if config is not None and getattr(config, "profile", None) == "tal":
        options.update(active_start_line=config.active_start_line,
                       active_lines=config.height * config.line_repeat,
                       active_start_us=config.active_start_us,
                       active_end_us=config.active_end_us)
    return decode_tv(capture.packed, int(capture.sample_rate), bit_count=capture.bit_count, **options)


def render_command(args):
    from .television import generate_tv
    config = configuration(args)
    if not 1 <= args.frames <= 16 or not 0 <= args.frame <= 1_000_000 - args.frames:
        raise ValueError("render allows 1..16 frames at a bounded frame index")
    args.output.mkdir(parents=True, exist_ok=False)
    receipts = []
    for index in range(args.frame, args.frame + args.frames):
        start = time.perf_counter()
        waveform = generate_tv(config, scene=args.scene, frame_index=index, encoder=args.encoder)
        elapsed = time.perf_counter() - start
        target = args.output / f"frame-{index:06d}"
        manifest = save_capture(target, waveform, extra={"generation_seconds_host": elapsed})
        save_image(target / "source.png", waveform.source)
        decoded = decode_capture(load_capture(target), width=config.width, height=config.height,
                                 profile=config.profile, config=config)
        save_image(target / "decoded.png", decoded.frame)
        diagnostics = dict(decoded.diagnostics)
        expected = waveform.source
        if config.reverse_x:
            expected = expected[:, ::-1]
        if config.reverse_y:
            expected = expected[::-1]
        difference = decoded.frame.astype(float) - expected.astype(float)
        diagnostics["source_frame_rmse_lsb"] = float(np.sqrt(np.mean(difference ** 2)))
        diagnostics["evidence_class"] = "MODELLED"
        write_json(target / "decode.json", diagnostics)
        receipts.append({"directory": str(target), "waveform_sha256": manifest["waveform_sha256"],
                         "duration_seconds": manifest["duration_seconds"], "decode": diagnostics})
    summary = {"source": "SIMULATION", "configuration": asdict(config), "frames": receipts,
               "physical_observation": "NOT_RUN"}
    write_json(args.output / "index.json", summary)
    emit(summary)


def decode_command(args):
    capture = load_capture(args.input)
    config = None
    if args.config:
        config = configuration(args)
    decoded = decode_capture(capture, width=args.width or (config.width if config else 160),
                             height=args.height or (config.height if config else 120),
                             profile=args.profile or "auto", config=config)
    save_image(args.output, decoded.frame)
    receipt = {"source": "REPLAY", "original_source": capture.manifest["source"],
               "waveform_sha256": capture.manifest["waveform_sha256"],
               "diagnostics": decoded.diagnostics, "physical_observation": "NOT_RUN"}
    write_json(args.output.with_suffix(args.output.suffix + ".json"), receipt)
    emit(receipt)


def export_command(args):
    capture = load_capture(args.input)
    if args.format == "packed":
        data = capture.packed.tobytes()
    else:
        from .encoders import reconstruct
        data = reconstruct(capture.packed, capture.bit_count, window=args.window).astype("<f4").tobytes()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as stream:
        stream.write(data)
    receipt = {"source": "REPLAY", "export_format": args.format,
               "sample_rate_hz": capture.sample_rate, "bit_count": capture.bit_count,
               "original_waveform_sha256": capture.manifest["waveform_sha256"],
               "bytes": len(data), "window": args.window if args.format != "packed" else None}
    write_json(args.output.with_suffix(args.output.suffix + ".json"), receipt)
    emit(receipt)


def benchmark_command(args):
    from .benchmark import run_benchmark
    result = run_benchmark(samples=args.samples, repeat=args.repeat, word_bits=args.word_bits)
    result["source_identity"] = source_identity()
    if args.output:
        write_json(args.output, result)
    emit(result)


def radio_command(args):
    from .radio import run_experiment
    from .scenes import render_scene
    frame = render_scene(args.scene, args.width, args.height, args.frame)
    result, reconstructed = run_experiment(
        frame.tolist(), osr=args.osr, row_stride=args.row_stride,
        bit_error_probability=args.ber, drop_probability=args.drop, seed=args.seed,
        requested_symbol_hz=args.symbol_rate)
    args.output.mkdir(parents=True, exist_ok=False)
    save_image(args.output / "source.png", frame)
    preview = np.zeros((args.height, args.width, 3), dtype=np.uint8)
    for y, row in enumerate(reconstructed.rows):
        if row is None:
            preview[y, :, :] = (180, 0, 160)  # visible erasure, never a fabricated decoded row
        else:
            preview[y] = np.asarray(row, dtype=np.uint8)[:, None]
    save_image(args.output / "decoded-erasures-magenta.png", preview)
    write_json(args.output / "radio-model.json", result)
    emit(result)


def audio_command(args):
    from .audio import generate_audio, encode_audio, reconstruct_audio, write_wav
    from .metrics import signal_metrics
    signal = generate_audio(kind=args.kind, duration=args.duration, sample_rate=args.sample_rate,
                            frequency=args.frequency)
    encoded = encode_audio(signal, sample_rate=args.sample_rate,
                           oversample=args.oversample, encoder=args.encoder)
    decoded = reconstruct_audio(encoded)
    args.output.mkdir(parents=True, exist_ok=False)
    write_wav(args.output / "reference.wav", signal, args.sample_rate)
    write_wav(args.output / "reconstructed.wav", decoded, args.sample_rate)
    save_capture(args.output / "waveform", encoded)
    result = signal_metrics(signal, decoded, args.sample_rate,
                            fundamental_hz=args.frequency if args.kind == "sine" else None)
    result.update(source="SIMULATION", physical_observation="NOT_RUN")
    write_json(args.output / "audio.json", result)
    emit(result)


def chroma_command(args):
    from .chroma import colour_bars, generate_colour_line, decode_colour_line
    from .metrics import image_metrics
    waveform = generate_colour_line(rgb=colour_bars(args.width), sample_rate=args.sample_rate,
                                    line_index=args.line, frame_index=args.frame,
                                    encoder=args.encoder, mode=args.mode, word_bits=args.word_bits)
    # Refuse impossible pixel apertures as configuration errors, rather than
    # mislabelling them as failed colour acquisition after creating evidence.
    active = round(62.5e-6*args.sample_rate)-round(10.5e-6*args.sample_rate)
    shortest_pixel = active//args.width
    carrier = waveform.metadata["subcarrier_hz"]
    if shortest_pixel < 8 or shortest_pixel*carrier/args.sample_rate < 1:
        raise ValueError("colour pixels need at least eight bits and one carrier cycle; reduce --width")
    args.output.mkdir(parents=True, exist_ok=False)
    manifest = save_capture(args.output/"waveform", waveform)

    def strip(pixels):
        expanded = np.repeat(pixels, max(1,320//len(pixels)), axis=0)
        return np.repeat(expanded[None,:,:],48,axis=0)

    save_image(args.output/"source.png",strip(waveform.source))
    capture = load_capture(args.output/"waveform")
    result = {"schema":"bytebang.chroma-experiment/1", "source":"SIMULATION", "evidence_class":"MODELLED",
              "source_identity":manifest["source_identity"], "mode":args.mode, "encoder":args.encoder,
              "model_bit_rate":args.sample_rate, "source_pixels":args.width,
              "waveform_sha256":manifest["waveform_sha256"], "physical_observation":"NOT_RUN",
              "receiver_colour":"NOT_RUN", "full_pal_colour_framing":"NOT_IMPLEMENTED",
              "scope":"one digital chrominance line; known nominal carrier and parity, no acquisition PLL",
              "status_semantics":"ACQUIRED means coefficients recovered, not a colour-fidelity PASS",
              "waveform_metadata":waveform.metadata}
    try:
        decoded,diagnostics = decode_colour_line(capture.packed,int(capture.sample_rate),capture.bit_count,
                                                width=args.width,line_index=args.line,frame_index=args.frame,
                                                mode=args.mode,return_diagnostics=True)
    except ValueError as exc:
        if str(exc) != "colour burst not acquired":
            raise
        result.update(decode_status="NO_BURST", reason=str(exc), rgb_metrics=None,
                      decoded_image=None, experiment_complete=True)
    else:
        save_image(args.output/"decoded.png",strip(decoded))
        result.update(decode_status="ACQUIRED", decoder=diagnostics,
                      rgb_metrics=image_metrics(waveform.source[None,:,:],decoded[None,:,:]),
                      decoded_image="decoded.png", experiment_complete=True)
    write_json(args.output/"chroma.json",result)
    emit(result)


def palette_command(args):
    from .chroma import apply_palette
    capture = load_capture(args.input)
    config = configuration(args) if args.config else None
    width = args.width if args.width is not None else (config.width if config else 160)
    height = args.height if args.height is not None else (config.height if config else 120)
    decoded = decode_capture(capture,width=width,height=height,
                             profile=args.profile,config=config)
    pixels = apply_palette(decoded.frame,args.palette)
    args.output.mkdir(parents=True,exist_ok=False)
    save_image(args.output/"monochrome.png",decoded.frame)
    save_image(args.output/"host-palette.png",pixels)
    result = {"schema":"bytebang.host-palette/1", "source":"REPLAY", "evidence_class":"MODELLED",
              "source_identity":source_identity(), "declared_original_source":capture.manifest["source"],
              "waveform_sha256":capture.manifest["waveform_sha256"], "palette":args.palette,
              "colour_application":"HOST_ONLY_FALSE_COLOUR", "signal_chrominance_added":False,
              "waveform_modified":False, "decoder":decoded.diagnostics,
              "physical_observation":"NOT_RUN", "receiver_colour":"NOT_RUN"}
    write_json(args.output/"palette.json",result)
    emit(result)


def device_command(args):
    from .device import DeviceClient, DeviceError, open_serial, _bounded_command
    config = None
    requested_fields = ("config", "profile", "width", "height", "sample_rate", "total_lines", "line_us", "scene", "encoder")
    configuration_requested = any(getattr(args, key, None) is not None for key in requested_fields)
    if configuration_requested and args.action not in ("configure", "run"):
        raise ValueError("configuration options require device configure or device run")
    scene, encoder = args.scene or "plasma", args.encoder or "sigma-delta"
    device_configuration = None
    # Every argument and evidence destination is admitted BEFORE opening a port.
    if args.action == "run":
        if not args.allow_digital_stream or not args.expect_chip or not args.expect_backend:
            raise ValueError("run requires --allow-digital-stream, --expect-chip and --expect-backend")
        _bounded_command(f"ARM {args.duration_ms}")
        if args.output is None:
            raise ValueError("live run requires --output for its evidence receipt")
    if args.action == "configure" or (args.action == "run" and configuration_requested):
        if not args.expect_chip or not args.expect_backend:
            raise ValueError("configure requires --expect-chip and --expect-backend")
        config = configuration(args)
        from .television import TvConfig
        defaults = TvConfig(profile=config.profile, width=config.width, height=config.height,
                            sample_rate=config.sample_rate)
        host_only = ("line_us", "sync_us", "active_start_us", "active_end_us", "active_start_line",
                     "line_repeat", "reverse_x", "reverse_y", "word_bits")
        if config.lines != defaults.lines or any(getattr(config, key) != getattr(defaults, key) for key in host_only):
            raise ValueError("firmware CONFIG supports default scan geometry only; custom TAL timing, reversal and word size are host-only")
        from .device import FORMATS, SCENES, ENCODERS
        if scene not in SCENES:
            raise ValueError("scene is not implemented in firmware")
        _bounded_command(f"CONFIG {FORMATS[config.profile]} {SCENES[scene]} {ENCODERS[encoder]} "
                         f"{config.width} {config.height} {config.sample_rate}")
        device_configuration = dict(profile=config.profile, scene=scene, encoder=encoder,
                                    width=config.width, height=config.height, bitrate=config.sample_rate)
    if args.action == "bench":
        _bounded_command(f"BENCH {args.lines}")
    stream = None
    client = None

    def save_receipt(value):
        if stream is not None:
            encoded = json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n"
            stream.seek(0)
            stream.write(encoded)
            stream.truncate()
            stream.flush()

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        stream = args.output.open("x+", encoding="utf-8", newline="\n")
    try:
        save_receipt({"source": "LIVE_DEVICE", "result": "PREPARED_NO_DEVICE_OPENED", "action": args.action})
        client = DeviceClient(open_serial(args.port, args.baud))
        if args.action == "run":
            result = client.run(args.duration_ms, expected_chip=args.expect_chip,
                                expected_backend=args.expect_backend,
                                allow_digital_stream=args.allow_digital_stream, config=device_configuration)
        else:
            identity = client.identify(expected_chip=args.expect_chip, expected_backend=args.expect_backend)
            if args.action == "info":
                result = identity
            elif args.action == "stop":
                result = {"identity": identity, "stop": client.stop(), "source": "LIVE_DEVICE"}
            elif args.action == "configure":
                result = {"identity": identity, "configuration_requested": device_configuration,
                          "configuration": client.configure(**device_configuration)}
            else:
                command = f"BENCH {args.lines}" if args.action == "bench" else args.action.upper()
                result = {"identity": identity, "response": client.command(command),
                          "source": "LIVE_DEVICE", "evidence_class": "DEVICE_TELEMETRY",
                          "physical_waveform_observation": "NOT_RUN"}
        save_receipt(result)
        emit(result)
    except (DeviceError, OSError, KeyboardInterrupt) as exc:
        save_receipt(getattr(exc, "receipt", None) or {"source": "LIVE_DEVICE", "result": "FAIL",
            "action": args.action, "error": str(exc) or type(exc).__name__, "physical_waveform_observation": "NOT_RUN"})
        raise
    finally:
        if client:
            client.close()
        if stream:
            stream.close()


def parser():
    top = argparse.ArgumentParser(description="SDR8266 // BYTEBANG-TV LAB — offline-first digital research")
    sub = top.add_subparsers(dest="command", required=True)
    sub.add_parser("profiles", help="describe implemented scan profiles")
    sub.add_parser("scenes", help="list host and firmware procedural visuals")
    sub.add_parser("devices", help="passive serial-port discovery; does not open devices")
    p = sub.add_parser("render", help="generate, pack and independently decode finite television frames")
    add_configuration(p)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--frame", type=int, default=0)
    p.add_argument("--frames", type=int, default=1)
    p.set_defaults(function=render_command)
    p = sub.add_parser("decode", aliases=["replay"], help="verify and decode a capture without source pixels")
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--profile", choices=("auto", "pal625", "pal-progressive", "tal"), default="auto")
    p.add_argument("--width", type=int)
    p.add_argument("--height", type=int)
    p.add_argument("--config", type=Path)
    p.set_defaults(function=decode_command)
    p = sub.add_parser("export", help="export checked packed bits or reconstructed little-endian float32")
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--format", choices=("packed", "float32"), default="packed")
    p.add_argument("--window", type=int, default=16)
    p.set_defaults(function=export_command)
    p = sub.add_parser("verify", help="verify manifest, size, padding and waveform SHA-256")
    p.add_argument("--input", required=True, type=Path)
    p = sub.add_parser("benchmark", help="compare encoders with identical signals and reconstruction")
    p.add_argument("--samples", type=int, default=65536)
    p.add_argument("--repeat", type=int, default=3)
    p.add_argument("--word-bits", type=int, choices=(8, 16, 32), default=8)
    p.add_argument("--output", type=Path)
    p.set_defaults(function=benchmark_command)
    p = sub.add_parser("radio-model", help="finite offline payload model; never opens a device")
    p.add_argument("--scene", default="plasma")
    p.add_argument("--width", type=int, default=64)
    p.add_argument("--height", type=int, default=48)
    p.add_argument("--frame", type=int, default=0)
    p.add_argument("--osr", type=int, default=8)
    p.add_argument("--row-stride", type=int, default=1)
    p.add_argument("--ber", type=float, default=0)
    p.add_argument("--drop", type=float, default=0)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--symbol-rate", type=int, default=1_000_000)
    p.add_argument("--output", required=True, type=Path)
    p.set_defaults(function=radio_command)
    p = sub.add_parser("audio", help="one-bit audio experiment and WAV reconstruction")
    p.add_argument("--kind", default="sine")
    p.add_argument("--duration", type=float, default=0.25)
    p.add_argument("--sample-rate", type=int, default=48000)
    p.add_argument("--frequency", type=float, default=440)
    p.add_argument("--oversample", type=int, default=32)
    p.add_argument("--encoder", choices=("pwm", "pdm", "sigma-delta"), default="sigma-delta")
    p.add_argument("--output", required=True, type=Path)
    p.set_defaults(function=audio_command)
    p = sub.add_parser("chroma", help="finite PAL/TAL colour-line model; preserve acquisition and failure evidence")
    p.add_argument("--mode", choices=("pal", "tal-phase"), default="pal")
    p.add_argument("--sample-rate", type=int, default=80_000_000, help="model bit clock, not measured hardware rate")
    p.add_argument("--encoder", choices=("pwm", "pdm", "sigma-delta"), default="sigma-delta")
    p.add_argument("--word-bits", type=int, choices=(8,16,32), default=8)
    p.add_argument("--width", type=int, default=8, help="source colour pixels across one active line")
    p.add_argument("--line", type=int, default=23, help="zero-based nominal PAL line index")
    p.add_argument("--frame", type=int, default=0, help="continuous subcarrier phase frame index")
    p.add_argument("--output", required=True, type=Path)
    p.set_defaults(function=chroma_command)
    p = sub.add_parser("palette", help="apply explicitly host-only false colour to a checked monochrome capture")
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--palette", choices=("grayscale", "phosphor", "ember", "ice"), default="phosphor")
    p.add_argument("--width", type=int)
    p.add_argument("--height", type=int)
    p.add_argument("--profile", choices=("auto", "pal625", "pal-progressive", "tal"), default="auto")
    p.add_argument("--config", type=Path, help="explicit receiver geometry for custom TAL")
    p.set_defaults(function=palette_command)
    p = sub.add_parser("device", help="query or explicitly run an identified digital-only specimen")
    p.add_argument("action", choices=("info", "status", "stop", "bench", "configure", "run"))
    add_configuration(p)
    p.set_defaults(scene=None, encoder=None)
    p.add_argument("--port", required=True)
    p.add_argument("--baud", type=int, default=115200)
    p.add_argument("--expect-chip")
    p.add_argument("--expect-backend")
    p.add_argument("--duration-ms", type=int, default=1000)
    p.add_argument("--lines", type=int, default=64)
    p.add_argument("--allow-digital-stream", action="store_true")
    p.add_argument("--output", type=Path)
    p.set_defaults(function=device_command)
    p = sub.add_parser("tui", help="interactive simulation, replay or live telemetry dashboard")
    add_configuration(p)
    p.add_argument("--mode", choices=("simulation", "replay", "live"), default="simulation")
    p.add_argument("--input", type=Path)
    p.add_argument("--port")
    p.add_argument("--ticks", type=int, default=0, help="finite snapshot count; 0 interactive only")
    p.add_argument("--script", default="", help="comma-separated keys for reproducible UI exercise")
    p.add_argument("--output", type=Path, default=Path("dist/tui-captures"))
    p.add_argument("--interval", type=float, default=0.2)
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if hasattr(args, "function"):
            args.function(args)
        elif args.command == "profiles":
            emit({"pal625": {"lines_per_frame": 625, "fields_per_frame": 2, "fields_hz": 50,
                             "line_us": 64, "colour_compliance": "NOT_CLAIMED"},
                  "pal-progressive": {"lines_per_frame": 312, "frames_hz": 1/(312*64e-6),
                                      "receiver_compatibility": "NOT_RUN"},
                  "tal": {"configurable": True, "standard_compatibility": "DELIBERATELY_NONSTANDARD"}})
        elif args.command == "scenes":
            from .scenes import SCENES
            emit({"host": list(SCENES), "firmware": ["plasma", "gate", "kaleido", "testcard"]})
        elif args.command == "devices":
            from .device import discover
            emit({"ports": discover(), "opened_devices": 0})
        elif args.command == "verify":
            capture = load_capture(args.input)
            emit({"integrity": "PASS", "manifest": capture.manifest})
        elif args.command == "tui":
            from .tui import run
            return run(args)
        return 0
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 130
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"BYTEBANG error: {exc}", file=sys.stderr)
        return 2
