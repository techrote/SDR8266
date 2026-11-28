"""Fail-closed offline experiment control. This module has no RF backend."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable


class State(str, Enum):
    DISARMED = "disarmed"
    ARMED = "armed"


@dataclass
class MockOutput:
    """Inert stand-in used by tests; it records state and never touches hardware."""
    enabled: bool = False
    transitions: int = 0

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        self.transitions += 1


class OfflineExperimentController:
    """Bounded mock interlock with startup-off, timeout and heartbeat stop."""

    ACK = "ARM OFFLINE MOCK"

    def __init__(self, output: MockOutput | None = None, clock: Callable[[], float] | None = None,
                 max_duration_s: float = 2.0, heartbeat_timeout_s: float = 0.5) -> None:
        import time
        self.output = output if output is not None else MockOutput()
        self.clock = clock if clock is not None else time.monotonic
        self.max_duration_s = max_duration_s
        self.heartbeat_timeout_s = heartbeat_timeout_s
        self.state = State.DISARMED
        self.deadline = 0.0
        self.last_heartbeat = 0.0
        self.reason = "startup"
        self.output.set_enabled(False)

    def arm(self, acknowledgement: str, duration_s: float) -> None:
        self.disarm("re-arm reset")
        if acknowledgement != self.ACK:
            raise PermissionError("explicit offline mock acknowledgement required")
        if not 0 < duration_s <= self.max_duration_s:
            raise ValueError("requested duration exceeds the bounded session limit")
        now = self.clock()
        self.deadline = now + duration_s
        self.last_heartbeat = now
        self.state = State.ARMED
        self.reason = "operator armed mock"
        self.output.set_enabled(True)

    def heartbeat(self) -> bool:
        self.poll()
        if self.state != State.ARMED:
            return False
        self.last_heartbeat = self.clock()
        return True

    def poll(self) -> State:
        if self.state == State.ARMED:
            now = self.clock()
            if now >= self.deadline:
                self.disarm("session timeout")
            elif now - self.last_heartbeat >= self.heartbeat_timeout_s:
                self.disarm("heartbeat timeout")
        return self.state

    def disconnect(self) -> None:
        self.disarm("disconnect")

    def reset(self) -> None:
        self.disarm("reset")

    def emergency_stop(self) -> None:
        self.disarm("emergency stop")

    def disarm(self, reason: str = "operator stop") -> None:
        self.output.set_enabled(False)
        self.state = State.DISARMED
        self.reason = reason
        self.deadline = 0.0
        self.last_heartbeat = 0.0
