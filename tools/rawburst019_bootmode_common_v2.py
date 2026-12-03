"""Version 2 boot-mode plan validation with the unchanged v1 receipt helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

# Physical capture, receipt and safe-off mechanics remain the audited v1
# implementation. Only plan validation is versioned here.
from rawburst019_bootmode_common import (  # noqa: F401
    ANALYSIS_SCHEMA,
    INSTALL_SCHEMA,
    RESTORE_SCHEMA,
    RUN_SCHEMA,
    VERIFY_SCHEMA,
    all_off,
    read_json,
    receiver_status,
    repo_file,
    run_file,
    safe_all_off,
    sha256,
    source_status,
    write_checkpoint,
)


def validate_plan(path: Path, *, live: bool = False
                  ) -> tuple[dict[str, Any], dict[str, str], dict[str, str]]:
    """Validate a v2 preregistration and optionally recheck live USB identity."""
    from preregister_rawburst019_bootmode_v2 import validate_plan as validate

    path = path.resolve()
    plan = read_json(path)
    ports, identities = validate(path, plan, live=live)
    return plan, ports, identities
