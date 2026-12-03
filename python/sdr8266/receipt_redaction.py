"""Redact device locators from durable diagnostic receipt messages."""

from __future__ import annotations

import re
from collections.abc import Iterable


def redact_device_error(message: object, ports: Iterable[str] = (), *, max_length: int = 1000) -> str:
    """Keep actionable host errors while removing port and USB identity values."""
    value = str(message)
    for port in ports:
        if port:
            pattern = rf"(?<!\w){re.escape(str(port))}(?!\w)"
            value = re.sub(pattern, "<current-port>", value, flags=re.IGNORECASE)
    value = re.sub(r"\bCOM\d+\b", "<serial-port>", value, flags=re.IGNORECASE)
    value = re.sub(
        r"(?:\\\\\?\\)?USB[\\#]+VID_[0-9A-F]{4}&PID_[0-9A-F]{4}[^\s,;\"']*",
        "<usb-device-id>", value, flags=re.IGNORECASE,
    )
    value = re.sub(
        r"\b(?:serial(?:_number)?|hwid|chip_id|flash_chip_id|mac|usb_identity_sha256(?:_by_alias)?)\s*([:=])\s*[^\s,;]+",
        r"serial\1<redacted>", value, flags=re.IGNORECASE,
    )
    return value[:max_length]
