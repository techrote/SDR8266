"""Offline provision/restore decisions for the non-executable Board C draft.

This module deliberately has no serial or flash implementation.  It binds the
role-aware Board C v2 draft to the installed binary artifacts, previews the
later provisioning order, and evaluates restore decisions from supplied state
evidence.  The current plan is ``DRAFT_NOT_EXECUTABLE``; opening a hardware
path requires a separately qualified executable plan revision.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from .e4_board_c_v2_plan import (
    BOARD_ALIASES,
    DEFAULT_PLAN,
    DEFAULT_TEMPLATES,
    ROLE_BY_BOARD,
    E4BoardCPlanError,
    e4_board_c_v2_dry_run,
    load_board_c_v2_draft_plan,
)


_REPO_ROOT = Path(__file__).resolve().parents[2]
_EXPECTED_CHIP = "ESP8266EX"
_EXPECTED_FLASH_BYTES = 4 * 1024 * 1024
_IMAGE_PATHS = {
    "Board A": {
        "original": _REPO_ROOT / "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
        "session": _REPO_ROOT / "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
    },
    "Board B": {
        "original": _REPO_ROOT / "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
        "session": _REPO_ROOT / "dist/tx-0.1.16/sdr8266-tx-fixed-2412-0.1.16.bin",
    },
    "Board C": {
        "original": _REPO_ROOT / "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin",
        "session": _REPO_ROOT / "dist/rx-0.1.10/sdr8266-rx-iqest-0.1.10.bin",
    },
}

PROVISION_DRY_RUN_SCHEMA = "sdr8266-e4-board-c-v2-provision-dry-run-v1"
RESTORE_DECISION_SCHEMA = "sdr8266-e4-board-c-v2-restore-decision-v1"


class E4BoardCV2ProvisionError(ValueError):
    """Raised when a draft plan, image binding, or supplied state is invalid."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _verify_image_bindings(plan: dict[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    """Bind all five role/phase image references to checked-in build artifacts."""
    verified: dict[str, dict[str, dict[str, Any]]] = {}
    for alias in BOARD_ALIASES:
        verified[alias] = {}
        for phase in ("original", "session"):
            expected = plan["role_profiles"][alias][phase]["app_image_sha256"]
            path = _IMAGE_PATHS[alias][phase]
            if not path.is_file():
                raise E4BoardCV2ProvisionError(f"pinned {alias} {phase} firmware image is missing")
            actual = _sha256_file(path)
            if actual != expected:
                raise E4BoardCV2ProvisionError(
                    f"pinned {alias} {phase} firmware image differs from the draft profile"
                )
            verified[alias][phase] = {
                "path": path.relative_to(_REPO_ROOT).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": actual,
            }
    return verified


def _load_draft_preview(
    *,
    synthesis_root: str | Path,
    output_dir: str | Path,
    ports_by_board: Mapping[str, str],
    plan_path: str | Path,
    templates_path: str | Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    # argparse passes None for omitted optional Path arguments; normalize here
    # before the plan loader, which requires concrete paths.
    plan_path = DEFAULT_PLAN if plan_path is None else plan_path
    templates_path = DEFAULT_TEMPLATES if templates_path is None else templates_path
    try:
        preview = e4_board_c_v2_dry_run(
            synthesis_root=synthesis_root,
            output_dir=output_dir,
            ports_by_board=ports_by_board,
            plan_path=plan_path,
            templates_path=templates_path,
        )
        plan, plan_hash = load_board_c_v2_draft_plan(plan_path, templates_path)
    except (E4BoardCPlanError, OSError, ValueError) as exc:
        raise E4BoardCV2ProvisionError(str(exc)) from exc
    if preview["result"] != "PASS":
        raise E4BoardCV2ProvisionError("dry-run output directory is occupied")
    if plan["draft_status"] != "DRAFT_NOT_EXECUTABLE":
        raise E4BoardCV2ProvisionError("this seam accepts only the frozen non-executable draft")
    if plan["draft_enforcement"]["physical_execution_permitted_from_this_artifact"] is not False:
        raise E4BoardCV2ProvisionError("draft must prohibit physical execution")
    return plan, plan_hash, preview


def e4_board_c_v2_provision_dry_run(
    *,
    synthesis_root: str | Path,
    output_dir: str | Path,
    ports_by_board: Mapping[str, str],
    plan_path: str | Path = DEFAULT_PLAN,
    templates_path: str | Path = DEFAULT_TEMPLATES,
) -> dict[str, Any]:
    """Return the admitted provision/restore order without opening a device.

    The current DRAFT plan is an unconditional execution stop.  This function
    only reads the pinned JSON and local firmware binaries and returns a
    prospective state transition; it never creates the proposed output folder.
    """
    plan, plan_hash, base = _load_draft_preview(
        synthesis_root=synthesis_root,
        output_dir=output_dir,
        ports_by_board=ports_by_board,
        plan_path=plan_path,
        templates_path=templates_path,
    )
    images = _verify_image_bindings(plan)
    profiles = plan["role_profiles"]
    return {
        "schema": PROVISION_DRY_RUN_SCHEMA,
        "result": "PASS",
        "claim_class": "OFFLINE_PLAN",
        "draft_status": "DRAFT_NOT_EXECUTABLE",
        "physical_execution_permitted": False,
        "physical_execution_available": False,
        "physical_operations": "NOT_RUN",
        "serial_accessed": False,
        "hardware_accessed": False,
        "flash_read": False,
        "flash_write": False,
        "radio_emission": False,
        "tx_arm_commands_sent": 0,
        "tx_start_commands_sent": 0,
        "plan_sha256": plan_hash,
        "schedule_sha256": plan["schedule_sha256"],
        "roles_by_board": dict(ROLE_BY_BOARD),
        "ports_by_board": base["ports_by_board"],
        "geometry": dict(plan["fixed_protocol"]["geometry"]),
        "image_bindings": images,
        "planned_provision_steps": [
            "verify all three ESP8266EX firmware identities, 4 MiB flash capacity, and radio-off states",
            "verify all three full application-image readbacks before any write",
            "write Board B source image; verify exact readback and radio-off runtime",
            "write Board C receiver image; verify exact readback and radio-off runtime",
            "confirm Board A remains on its original radio-off image",
        ],
        "planned_flash_write_boards": ["Board B", "Board C"],
        "board_a_flash_write_prohibited": True,
        "tx_start_during_provision_prohibited": True,
        "planned_restore_steps": [
            "require the exact preparation receipt and unchanged three-board port map",
            "classify all three current image/runtime states before any restore write",
            "restore Board B and Board C to their pinned original images as needed",
            "verify Board A original image, all three original image hashes, and radio-off states",
        ],
        "planned_restore_write_boards": ["Board B", "Board C"],
        "image_write_api_available": False,
        "output_directory": base["output_directory"],
        "output_collisions": [],
        "next_gate": (
            "a separately qualified executable plan revision and a hardware-capable provisioner"
        ),
    }


def _expected_profile(
    plan: dict[str, Any], alias: str, phase: str,
) -> tuple[str, str, int, int, str]:
    profile = plan["role_profiles"][alias][phase]
    return (
        profile["firmware"], profile["version"], profile["cpu_mhz"],
        profile["serial_baud"], profile["app_image_sha256"],
    )


def e4_board_c_v2_restore_decision(
    *,
    synthesis_root: str | Path,
    output_dir: str | Path,
    provision_output_dir: str | Path,
    ports_by_board: Mapping[str, str],
    provision_preview: Mapping[str, Any],
    observed_profiles: Mapping[str, Mapping[str, Any]],
    plan_path: str | Path = DEFAULT_PLAN,
    templates_path: str | Path = DEFAULT_TEMPLATES,
) -> dict[str, Any]:
    """Classify supplied profile evidence and return a pure restore decision.

    ``observed_profiles`` is evidence supplied by the caller; this function
    does not query a board.  Board A must be the exact untouched original.
    Boards B/C may each be either the exact session image or exact original,
    allowing a future restore implementation to retry after a partial restore.
    Every supplied board must report ESP8266EX identity, a 4 MiB flash,
    ``radio='off'``, and exact plan-pinned CPU clock, serial baud, firmware,
    version, and app-image hash. These remain caller-supplied,
    unauthenticated inputs; this decision does not probe a board.
    """
    plan, plan_hash, base = _load_draft_preview(
        synthesis_root=synthesis_root,
        output_dir=output_dir,
        ports_by_board=ports_by_board,
        plan_path=plan_path,
        templates_path=templates_path,
    )
    if (not isinstance(provision_preview, Mapping)
            or provision_preview.get("schema") != PROVISION_DRY_RUN_SCHEMA
            or provision_preview.get("result") != "PASS"
            or provision_preview.get("plan_sha256") != plan_hash
            or provision_preview.get("draft_status") != "DRAFT_NOT_EXECUTABLE"
            or provision_preview.get("physical_execution_available") is not False
            or provision_preview.get("serial_accessed") is not False
            or provision_preview.get("hardware_accessed") is not False
            or provision_preview.get("flash_write") is not False
            or provision_preview.get("radio_emission") is not False):
        raise E4BoardCV2ProvisionError("restore decision requires this plan's PASS offline provision preview")
    registered_ports = provision_preview.get("ports_by_board")
    normalized_current_ports = {alias: str(ports_by_board[alias]).strip().casefold() for alias in BOARD_ALIASES}
    if (not isinstance(registered_ports, Mapping)
            or set(registered_ports) != set(BOARD_ALIASES)
            or any(not isinstance(registered_ports[alias], str)
                   or registered_ports[alias].strip().casefold() != normalized_current_ports[alias]
                   for alias in BOARD_ALIASES)):
        raise E4BoardCV2ProvisionError("restore decision port map differs from the registered provision preview")
    current_preview = e4_board_c_v2_provision_dry_run(
        synthesis_root=synthesis_root,
        output_dir=provision_output_dir,
        ports_by_board=ports_by_board,
        plan_path=plan_path,
        templates_path=templates_path,
    )
    try:
        supplied_preview_json = json.dumps(
            dict(provision_preview), sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        )
        current_preview_json = json.dumps(
            current_preview, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise E4BoardCV2ProvisionError("provision preview cannot be canonically verified") from exc
    if supplied_preview_json != current_preview_json:
        raise E4BoardCV2ProvisionError("provision preview differs from the current full offline preview")
    if not isinstance(observed_profiles, Mapping) or set(observed_profiles) != set(BOARD_ALIASES):
        raise E4BoardCV2ProvisionError("restore evidence must map Board A, Board B and Board C exactly once")

    decisions: dict[str, dict[str, Any]] = {}
    planned_writes: list[str] = []
    for alias in BOARD_ALIASES:
        observed = observed_profiles[alias]
        if not isinstance(observed, Mapping):
            raise E4BoardCV2ProvisionError(f"{alias} observed profile must be an object")
        if (observed.get("chip") != _EXPECTED_CHIP
                or type(observed.get("flash_bytes")) is not int
                or observed.get("flash_bytes") != _EXPECTED_FLASH_BYTES):
            raise E4BoardCV2ProvisionError(
                f"{alias} chip identity and 4 MiB flash capacity must match the ESP8266 specimen"
            )
        if observed.get("radio") != "off":
            raise E4BoardCV2ProvisionError(f"{alias} must positively report radio off before restore")
        if type(observed.get("cpu_mhz")) is not int or type(observed.get("serial_baud")) is not int:
            raise E4BoardCV2ProvisionError(f"{alias} CPU clock and serial baud must be exact integers")
        matches: list[str] = []
        for phase in ("original", "session"):
            firmware, version, cpu_mhz, serial_baud, image_hash = _expected_profile(plan, alias, phase)
            if (observed.get("firmware"), observed.get("version"), observed.get("cpu_mhz"),
                    observed.get("serial_baud"), observed.get("app_image_sha256")) == (
                firmware, version, cpu_mhz, serial_baud, image_hash,
            ):
                matches.append(phase)
        if alias == "Board A":
            # Its session and original profiles are intentionally identical.
            # Classify that one admitted state as original and prohibit writes.
            if not matches:
                raise E4BoardCV2ProvisionError(
                    "Board A is an idle control and may never require a restore write"
                )
            phase = "original"
        elif len(matches) == 1:
            phase = matches[0]
        else:
            phase = ""
        if not phase:
            raise E4BoardCV2ProvisionError(
                f"{alias} runtime identity and image hash do not match exactly one admitted profile"
            )
        if alias == "Board A":
            action = "verify-only"
        elif phase == "session":
            action = "write-pinned-original-then-readback"
            planned_writes.append(alias)
        else:
            action = "verify-original-readback-only"
        decisions[alias] = {
            "observed_profile": phase,
            "decision": action,
            "chip": observed["chip"],
            "flash_bytes": observed["flash_bytes"],
            "radio_off_evidence": True,
            "cpu_mhz": observed["cpu_mhz"],
            "serial_baud": observed["serial_baud"],
            "expected_original_sha256": _expected_profile(plan, alias, "original")[4],
        }

    if planned_writes != [alias for alias in ("Board B", "Board C") if decisions[alias]["observed_profile"] == "session"]:
        raise E4BoardCV2ProvisionError("restore write set is inconsistent with the board profile evidence")
    return {
        "schema": RESTORE_DECISION_SCHEMA,
        "result": "PASS",
        "claim_class": "OFFLINE_STATE_DECISION",
        "draft_status": "DRAFT_NOT_EXECUTABLE",
        "physical_execution_permitted": False,
        "physical_execution_available": False,
        "physical_operations": "NOT_RUN",
        "serial_accessed": False,
        "hardware_accessed": False,
        "flash_write": False,
        "radio_emission": False,
        "tx_start_commands_sent": 0,
        "plan_sha256": plan_hash,
        "provision_preview_sha256": hashlib.sha256(supplied_preview_json.encode("utf-8")).hexdigest(),
        "ports_by_board": base["ports_by_board"],
        "state_evidence_source": "caller-supplied; no device query performed",
        "state_evidence_claim": "UNAUTHENTICATED_OFFLINE_INPUT",
        "board_decisions": decisions,
        "planned_flash_write_boards": planned_writes,
        "board_a_flash_write_prohibited": True,
        "all_board_states_admitted": True,
        "output_directory": base["output_directory"],
        "output_collisions": [],
        "receipt_contract": {
            "required_success_claims": [
                "all three original application-image hashes read back exactly",
                "all three board runtime identities match the original profiles",
                "all three radios positively report off after restoration",
                "Board A was never flashed",
                "no TX ARM or TX START command was sent during provisioning or restoration",
            ],
            "result_from_this_function": "DECISION_ONLY; not a physical restoration receipt",
        },
    }


def original_profile_state(plan_path: str | Path = DEFAULT_PLAN) -> dict[str, dict[str, Any]]:
    """Return synthetic, radio-off original states for pure state-machine tests."""
    plan, _plan_hash = load_board_c_v2_draft_plan(plan_path, DEFAULT_TEMPLATES)
    return {
        alias: {
            "chip": _EXPECTED_CHIP,
            "flash_bytes": _EXPECTED_FLASH_BYTES,
            "firmware": plan["role_profiles"][alias]["original"]["firmware"],
            "version": plan["role_profiles"][alias]["original"]["version"],
            "cpu_mhz": plan["role_profiles"][alias]["original"]["cpu_mhz"],
            "serial_baud": plan["role_profiles"][alias]["original"]["serial_baud"],
            "app_image_sha256": plan["role_profiles"][alias]["original"]["app_image_sha256"],
            "radio": "off",
        }
        for alias in BOARD_ALIASES
    }
