"""Explicit-port, digital-only BYTEBANG serial protocol. Discovery opens no ports."""
import json
import math
import time

PROTOCOL = "BYTEBANG/1"
MAX_LINE = 8192
MAX_REPLY_BYTES = 128 * 1024
FORMATS = {"pal625": "PAL625", "pal-progressive": "PAL312", "tal": "TAL"}
ENCODERS = {"pwm": "PWM", "pdm": "PDM", "sigma-delta": "SIGMA_DELTA"}
SCENES = {"plasma": "PLASMA", "gate": "GATE", "kaleido": "KALEIDO", "testcard": "TESTCARD"}

class DeviceError(RuntimeError):
    def __init__(self, message, *, receipt=None):
        super().__init__(message)
        self.receipt = receipt

def discover():
    from serial.tools import list_ports
    return [{"port": p.device, "description": p.description, "vid": p.vid,
             "pid": p.pid, "identity_verified": False} for p in list_ports.comports()]

def open_serial(port, baud=115200):
    import serial
    if not port or not isinstance(port, str):
        raise ValueError("an explicit port is required")
    if baud not in (115200, 230400, 460800, 921600):
        raise ValueError("unsupported baud rate")
    connection = serial.Serial(port=None, baudrate=baud, timeout=0.1, write_timeout=0.5)
    connection.dtr = False
    connection.rts = False
    connection.port = port
    connection.open()
    return connection

def _bounded_command(text):
    fields = text.split()
    if not fields or len(text) > 192 or any(c in text for c in "\r\n\0"):
        raise ValueError("invalid command")
    if fields[0] in {"INFO", "STATUS", "START", "STOP"}:
        valid = len(fields) == 1
    elif fields[0] == "ARM":
        valid = len(fields) == 2 and fields[1].isdigit() and 100 <= int(fields[1]) <= 5000
    elif fields[0] == "BENCH":
        valid = len(fields) == 2 and fields[1].isdigit() and 1 <= int(fields[1]) <= 625
    elif fields[0] == "CONFIG":
        valid = (len(fields) == 7 and fields[1] in FORMATS.values() and fields[2] in SCENES.values()
                 and fields[3] in ENCODERS.values() and all(x.isdigit() for x in fields[4:])
                 and 1 <= int(fields[4]) <= 320 and 1 <= int(fields[5]) <= 240
                 and 1_000_000 <= int(fields[6]) <= 80_000_000)
    else:
        valid = False
    if not valid:
        raise ValueError("unsupported or unbounded digital command")
    return (text + "\n").encode("ascii")

class DeviceClient:
    def __init__(self, connection, *, timeout=2.0, clock=time.monotonic):
        if not math.isfinite(timeout) or not 0 < timeout <= 30:
            raise ValueError("timeout outside bounds")
        self.connection, self.timeout, self.clock = connection, timeout, clock
        self.identity = None

    def command(self, text):
        payload = _bounded_command(text)
        if self.connection.write(payload) != len(payload):
            raise DeviceError("partial serial command write")
        deadline, total = self.clock() + self.timeout, 0
        while self.clock() < deadline:
            line = self.connection.readline(MAX_LINE + 1)
            total += len(line)
            if len(line) > MAX_LINE or total > MAX_REPLY_BYTES:
                raise DeviceError("serial reply exceeds size bound")
            if not line:
                continue
            try:
                reply = json.loads(line)
            except (ValueError, UnicodeError):
                continue
            if not isinstance(reply, dict) or reply.get("protocol") != PROTOCOL:
                continue
            if reply.get("command") != text.split()[0]:
                continue
            if type(reply.get("ok")) is not bool:
                raise DeviceError("firmware reply lacks boolean ok field")
            if not reply["ok"]:
                raise DeviceError(str(reply.get("error", reply.get("message", "firmware rejected command"))))
            return reply
        raise DeviceError("no valid BYTEBANG/1 response before deadline")

    def identify(self, *, expected_chip=None, expected_backend=None):
        info = self.command("INFO")
        chip = str(info.get("chip", info.get("device", ""))).upper()
        backend = str(info.get("backend", "")).upper()
        if expected_chip is not None and chip != expected_chip.upper():
            raise DeviceError(f"chip mismatch: expected {expected_chip}, reported {chip or 'missing'}")
        if expected_backend is not None and backend != expected_backend.upper():
            raise DeviceError(f"backend mismatch: expected {expected_backend}, reported {backend or 'missing'}")
        self.identity = info
        return info

    def configure(self, *, profile, scene, encoder, width, height, bitrate):
        if self.identity is None:
            raise DeviceError("firmware identity has not been verified")
        try:
            text = f"CONFIG {FORMATS[profile]} {SCENES[scene]} {ENCODERS[encoder]} {width} {height} {bitrate}"
        except KeyError as exc:
            raise ValueError("unsupported firmware selection") from exc
        return self.command(text)

    def stop(self):
        acknowledgement = self.command("STOP")
        deadline = self.clock() + self.timeout
        while self.clock() < deadline:
            status = self.command("STATUS")
            if status.get("state") == "STOPPED":
                return {"acknowledgement": acknowledgement, "status": status, "software_stop": "CONFIRMED",
                        "physical_waveform_observation": "NOT_RUN"}
            if status.get("state") == "FAULT":
                raise DeviceError("firmware reports FAULT after stop; inspect telemetry")
            time.sleep(0.02)
        raise DeviceError("STOP acknowledged but STOPPED state was not verified")

    @staticmethod
    def check_run_status(status):
        if status.get("state") == "FAULT":
            raise DeviceError("device reported a stream fault")
        if status.get("state") not in ("RUNNING", "STOPPED"):
            raise DeviceError("device returned an invalid finite-run state")
        for key in ("last_error", "queue_overflows", "descriptor_errors", "underruns"):
            value = status.get(key)
            if value is not None and (type(value) is not int or value != 0):
                raise DeviceError(f"device stream counter {key} reported {value!r}")

    def run(self, duration_ms, *, expected_chip, expected_backend, allow_digital_stream=False,
            config=None, poll_interval=0.1):
        if not allow_digital_stream or not expected_chip or not expected_backend:
            raise DeviceError("finite run requires explicit authorization and expected chip/backend")
        _bounded_command(f"ARM {duration_ms}")
        if not math.isfinite(poll_interval) or not 0.01 <= poll_interval <= 1:
            raise ValueError("poll interval outside bounds")
        receipt = {"source": "LIVE_DEVICE", "evidence_class": "DEVICE_TELEMETRY",
                   "physical_waveform_observation": "NOT_RUN", "samples": [],
                   "requested_duration_ms": duration_ms}
        receipt["identity"] = self.identify(expected_chip=expected_chip, expected_backend=expected_backend)
        if config:
            receipt["configuration_requested"] = config
            receipt["configuration"] = self.configure(**config)
        failure, start = None, self.clock()
        try:
            receipt["arm"] = self.command(f"ARM {duration_ms}")
            receipt["start"] = self.command("START")
            start = self.clock()
            while self.clock() - start < duration_ms / 1000:
                status = self.command("STATUS")
                receipt["samples"].append(status)
                self.check_run_status(status)
                time.sleep(poll_interval)
        except (DeviceError, OSError, KeyboardInterrupt) as exc:
            failure = exc
            receipt["run_error"] = str(exc) or type(exc).__name__
        finally:
            try:
                receipt["stop"] = self.stop()
                self.check_run_status(receipt["stop"]["status"])
                key = {"I2S-SLC-INTERNAL": "lines_completed", "I2S-DMA": "dma_completions",
                       "SPI-DMA": "dma_completions"}.get(expected_backend.upper())
                progress = receipt["stop"]["status"].get(key) if key else None
                if type(progress) is not int or progress <= 0:
                    raise DeviceError("finite run has no positive completed-DMA telemetry")
                receipt["completed_work"] = {"counter": key, "count": progress,
                    "scope": "firmware telemetry only; no independent waveform observation"}
            except (DeviceError, OSError) as exc:
                receipt["stop_error"] = str(exc)
                if failure is None:
                    failure = exc
        receipt["host_elapsed_seconds"] = self.clock() - start
        if failure is not None:
            receipt["result"] = "FAIL"
            raise DeviceError("finite device run failed; inspect retained telemetry receipt", receipt=receipt) from failure
        receipt["result"] = "DEVICE_TELEMETRY_COMPLETE"
        return receipt

    def close(self):
        self.connection.close()
