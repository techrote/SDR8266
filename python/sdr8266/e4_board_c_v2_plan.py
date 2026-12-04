"""Offline validation and port-role preview for the non-executable Board C draft."""

from __future__ import annotations

import argparse
import hashlib
import json
from itertools import permutations
from pathlib import Path
from typing import Any, Mapping

from .txcontrol import E4_HOLDOUT_RESTORE_PROFILES, E4_HOLDOUT_TARGET_IMAGES


PLAN_SCHEMA = "sdr8266-e4-board-c-replication-plan-v2-draft"
BOARD_ALIASES = ("Board A", "Board B", "Board C")
ROLE_BY_BOARD = {"Board A": "idle", "Board B": "source", "Board C": "receiver"}
STATION_BY_BOARD = {"Board A": "left", "Board B": "middle", "Board C": "right"}
EXPECTED_FRAMES = {
    0: "55d301a5f5",
    1: "55d3023c0c",
    2: "55d3039646",
}
DEFAULT_PLAN = Path(__file__).resolve().parents[2] / (
    "research/receiver-inference-002/e4-board-c-replication-draft-plan.json"
)
DEFAULT_TEMPLATES = Path(__file__).resolve().parents[2] / (
    "research/receiver-inference-002/e4-prospective-templates.json"
)
PINNED_DRAFT_PLAN_SHA256 = "de18d57aea21a74fd33b07aac17b618c2032155552cb7b3f22ad0abb1cb0af01"
EXPECTED_FIXED_LAG_SPECIFICITY = {
    "status": "RETROSPECTIVE_DESCRIPTIVE_ONLY for Board A; fixed non-gating diagnostic for a future Board C session",
    "iq_output_offsets": [0, 1, 2, 3, 4, 16, 64, 256],
    "pairing": "E4[n] with CF32[4n+delta] only where the fixed index is in range; discard overflow pairs; no wrap, lag maximization, timing fit, or feature search",
    "per_capture_statistic": "Pearson r(log1p(E4[n]), log1p(|CF32[4n+delta]|^2)) over every valid pair for each fixed delta",
    "summary": "report valid pair counts, per-capture correlations, paired Fisher-z(active minus matched-off) differences, and descriptive profile/block summaries at every delta; compute no p-values",
    "interpretation": "lag persistence is temporal-specificity evidence only; adjacent offsets are dependent and may reflect a shared slow envelope or changing acquisition state; this diagnostic cannot establish direct estimator coupling, E4 physical meaning, calibrated RF output, or modify any primary gate",
}
SEED_PROVENANCE_POLICY = {
    "status": "FIXED_DETERMINISTIC_DRAFT_FIXTURE_NOT_RANDOM_DRAW",
    "purpose": "reproduce only this DRAFT_NOT_EXECUTABLE offline schedule",
    "seed_domain": "uniform nonzero uint32 in 1..2^32-1; xorshift32 seed zero is invalid",
    "physical_execution_requirement": (
        "After method and analysis freeze and before provisioning or capture, draw exactly four bytes from "
        "the host OS CSPRNG and interpret them as an unsigned big-endian uint32; reject and record each "
        "zero draw, accept the first nonzero value, and do not use modulo reduction. Record all raw draws, "
        "the accepted seed, tool, UTC timestamp, host/runtime, frozen method and generator hashes, and the "
        "resulting schedule and full-plan hashes in a pre-capture receipt; regenerate and review a new "
        "executable plan."
    ),
    "without_recorded_draw": (
        "report assignment enumeration as a conditional/model-based fraction, not an exact design-based p-value"
    ),
}


class E4BoardCPlanError(ValueError):
    """Raised when a draft schedule or its role mapping is inconsistent."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_text_sha256(data: bytes) -> str:
    return _sha256(data.replace(b"\r\n", b"\n"))


def _compact_json_sha256(value: Any) -> str:
    encoded = json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return _sha256(encoded)


def _no_duplicate_object_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise E4BoardCPlanError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _reject_nonfinite_json_number(value: str) -> None:
    raise E4BoardCPlanError(f"non-finite JSON number is not permitted: {value}")


def _read_json(path: Path, label: str) -> tuple[bytes, dict[str, Any]]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise E4BoardCPlanError(f"cannot read {label}") from exc
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_no_duplicate_object_keys,
            parse_constant=_reject_nonfinite_json_number,
        )
    except E4BoardCPlanError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise E4BoardCPlanError(f"{label} is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise E4BoardCPlanError(f"{label} root must be an object")
    return raw, value


def _require_sha(value: Any, label: str) -> str:
    if (not isinstance(value, str) or len(value) != 64
            or value != value.lower()
            or any(char not in "0123456789abcdef" for char in value)):
        raise E4BoardCPlanError(f"{label} must be a 64-digit SHA-256 value")
    return value


def _is_int(value: Any) -> bool:
    """JSON booleans are integers in Python; exclude them from numeric fields."""
    return isinstance(value, int) and not isinstance(value, bool)


def _expected_profiles() -> dict[str, dict[str, dict[str, Any]]]:
    return {
        "Board A": {
            "role": "idle",
            "original": {
                "firmware": E4_HOLDOUT_RESTORE_PROFILES["Board A"]["firmware"],
                "version": E4_HOLDOUT_RESTORE_PROFILES["Board A"]["version"],
                "cpu_mhz": 80,
                "serial_baud": 115200,
                "app_image_sha256": E4_HOLDOUT_RESTORE_PROFILES["Board A"]["image_sha256"],
            },
            "session": {
                "firmware": E4_HOLDOUT_RESTORE_PROFILES["Board A"]["firmware"],
                "version": E4_HOLDOUT_RESTORE_PROFILES["Board A"]["version"],
                "cpu_mhz": 80,
                "serial_baud": 115200,
                "app_image_sha256": E4_HOLDOUT_RESTORE_PROFILES["Board A"]["image_sha256"],
                "flash_write_allowed": False,
                "radio_state": "off throughout",
            },
        },
        "Board B": {
            "role": "source",
            "original": {
                "firmware": E4_HOLDOUT_RESTORE_PROFILES["Board B"]["firmware"],
                "version": E4_HOLDOUT_RESTORE_PROFILES["Board B"]["version"],
                "cpu_mhz": 80,
                "serial_baud": 115200,
                "app_image_sha256": E4_HOLDOUT_RESTORE_PROFILES["Board B"]["image_sha256"],
            },
            "session": {
                "firmware": E4_HOLDOUT_RESTORE_PROFILES["Board B"]["firmware"],
                "version": "0.1.16",
                "cpu_mhz": 80,
                "serial_baud": 115200,
                "app_image_sha256": E4_HOLDOUT_TARGET_IMAGES["source"],
            },
        },
        "Board C": {
            "role": "receiver",
            "original": {
                "firmware": E4_HOLDOUT_RESTORE_PROFILES["Board C"]["firmware"],
                "version": E4_HOLDOUT_RESTORE_PROFILES["Board C"]["version"],
                "cpu_mhz": 160,
                "serial_baud": 460800,
                "app_image_sha256": E4_HOLDOUT_RESTORE_PROFILES["Board C"]["image_sha256"],
            },
            "session": {
                "firmware": "sdr8266-rx-iqest",
                "version": "0.1.10",
                "cpu_mhz": 80,
                "serial_baud": 115200,
                "app_image_sha256": E4_HOLDOUT_TARGET_IMAGES["receiver"],
            },
        },
    }


def _validate_roles_and_profiles(plan: dict[str, Any]) -> None:
    roles = plan.get("roles")
    expected_roles = {
        "receiver_board": "Board C",
        "source_board": "Board B",
        "idle_board": "Board A",
        "station_by_board": STATION_BY_BOARD,
    }
    if roles != expected_roles:
        raise E4BoardCPlanError("role map must be exactly A idle / B source / C right receiver")
    profiles = plan.get("role_profiles")
    expected = _expected_profiles()
    if not isinstance(profiles, dict) or set(profiles) != set(BOARD_ALIASES):
        raise E4BoardCPlanError("role_profiles must define Board A, Board B and Board C exactly once")
    for alias in BOARD_ALIASES:
        actual = profiles[alias]
        if not isinstance(actual, dict) or set(actual) != {"role", "original", "session"}:
            raise E4BoardCPlanError(f"{alias} profile must be an object")
        for phase in ("original", "session"):
            if not isinstance(actual.get(phase), dict):
                raise E4BoardCPlanError(f"{alias} {phase} profile must be an object")
            wanted = expected[alias][phase]
            got = actual[phase]
            if set(got) != set(wanted):
                raise E4BoardCPlanError(f"{alias} {phase} profile fields differ from the pinned schema")
            for key, expected_value in wanted.items():
                if got.get(key) != expected_value:
                    raise E4BoardCPlanError(f"{alias} {phase} {key} differs from the pinned profile")
            _require_sha(got.get("app_image_sha256"), f"{alias} {phase} app image")
        if actual.get("role") != expected[alias]["role"]:
            raise E4BoardCPlanError(f"{alias} role differs from the explicit board-to-role map")
    fixed = plan.get("fixed_protocol")
    if not isinstance(fixed, dict):
        raise E4BoardCPlanError("fixed_protocol must be an object")
    geometry = fixed.get("geometry")
    if not isinstance(geometry, dict):
        raise E4BoardCPlanError("fixed_protocol geometry must be an object")
    if (geometry.get("station_aliases") != {station: alias for alias, station in STATION_BY_BOARD.items()}
            or not _is_int(geometry.get("antenna_center_spacing_cm"))
            or geometry.get("antenna_center_spacing_cm") != 31
            or not _is_int(geometry.get("pcb_edge_gap_cm"))
            or geometry.get("pcb_edge_gap_cm") != 29
            or geometry.get("antenna_traces_same_direction") is not True
            or geometry.get("boards_face") != "down"
            or not _is_int(geometry.get("steel_rail_below_cm_approximately"))
            or geometry.get("steel_rail_below_cm_approximately") != 20):
        raise E4BoardCPlanError("geometry differs from the confirmed 31 cm / 29 cm setup")
    if (fixed.get("frames") != {str(key): value for key, value in EXPECTED_FRAMES.items()}
            or fixed.get("analysis_receiver_options") != {
                "aperture": 0.6, "minimumScore": 0.65, "clockRange": 0.03, "clockSteps": 61,
            }
            or fixed.get("source") != (
                "Board B, firmware sdr8266-tx-fixed-2412 0.1.16, one explicit 2.4 GHz ISM fixed ASK frame per active capture; "
                "2412 MHz; 33.3333 bit/s; mark/space 32/63 with tone code 0; 1.2 s frame; 1400 ms hard gate; "
                "APWR code 32; explicit STOP and final source-off readback"
            )
            or fixed.get("receiver") != (
                "Board C, firmware sdr8266-rx-iqest 0.1.10; channel 1; 4096 IQ_EST samples; decimation 16; "
                "window k=11; fixed sp8esa-rf0-vga0 with RF/VGA readback 0/0; PLL offset 0; E4 values 1024, stride 4"
            )
            or fixed.get("idle_board") != "Board A, original rawburst 0.1.3 retained; radio off throughout"
            or fixed.get("duration_limit") != "one 1.2 s frame per active row; no retries or replacement captures"
            or geometry.get("power_load_covariate") != (
                "record the observable load state at session start and any observed load switching during each block; "
                "do not alter the load; if state is not observable, record unknown"
            )):
        raise E4BoardCPlanError("fixed frame profiles or analysis settings differ")


def _validate_schedule(plan: dict[str, Any]) -> None:
    schedule = plan.get("schedule")
    if not isinstance(schedule, list) or len(schedule) != 36:
        raise E4BoardCPlanError("schedule must contain exactly 36 capture rows")
    actual_schedule_hash = _compact_json_sha256(schedule)
    expected_schedule_hash = _require_sha(plan.get("schedule_sha256"), "schedule_sha256")
    if actual_schedule_hash != expected_schedule_hash:
        raise E4BoardCPlanError("schedule SHA-256 differs from the frozen draft value")

    design = plan.get("design")
    if not isinstance(design, dict):
        raise E4BoardCPlanError("design must be an object")
    if (design.get("blocks") != [1, 2, 3, 4, 5, 6]
            or any(not _is_int(block) for block in design.get("blocks", []))
            or design.get("profiles") != [0, 1, 2]
            or any(not _is_int(profile) for profile in design.get("profiles", []))
            or not _is_int(design.get("matched_pairs")) or design.get("matched_pairs") != 18
            or not _is_int(design.get("captures")) or design.get("captures") != 36):
        raise E4BoardCPlanError("design dimensions must remain six blocks, three profiles and 36 rows")
    order_rows = design.get("profile_order_by_block")
    if not isinstance(order_rows, list) or len(order_rows) != 6:
        raise E4BoardCPlanError("design must declare six ordered profile rows")
    expected_orders: dict[int, list[int]] = {}
    for row in order_rows:
        if not isinstance(row, dict):
            raise E4BoardCPlanError("profile-order entries must be objects")
        block = row.get("block")
        order = row.get("profile_order")
        if (not _is_int(block) or block not in {1, 2, 3, 4, 5, 6}
                or block in expected_orders
                or not isinstance(order, list) or len(order) != 3
                or any(not _is_int(profile) for profile in order)):
            raise E4BoardCPlanError("each profile-order entry needs one unique integer block and three integer profiles")
        expected_orders[block] = order
    if set(expected_orders) != {1, 2, 3, 4, 5, 6}:
        raise E4BoardCPlanError("design must declare one profile order for each block")
    allowed_orders = set(permutations((0, 1, 2)))
    if any(tuple(order) not in allowed_orders for order in expected_orders.values()):
        raise E4BoardCPlanError("each block must use a permutation of profiles 0, 1 and 2")
    if set(map(tuple, expected_orders.values())) != set(permutations((0, 1, 2))):
        raise E4BoardCPlanError("the six blocks must use all six distinct profile orders")

    captures: set[str] = set()
    pairs: dict[str, list[dict[str, Any]]] = {}
    per_profile_active_first = {profile: 0 for profile in range(3)}
    per_profile_active_first_total = {profile: 0 for profile in range(3)}
    observed_orders: dict[int, list[int]] = {block: [] for block in range(1, 7)}
    pair_cells: set[tuple[int, int]] = set()
    pair_indexes: dict[int, dict[int, int]] = {block: {} for block in range(1, 7)}
    for index, row in enumerate(schedule, start=1):
        if not isinstance(row, dict):
            raise E4BoardCPlanError(f"schedule row {index} must be an object")
        capture_id = row.get("capture_id")
        profile = row.get("profile")
        block = row.get("block")
        role = row.get("role")
        sequence = row.get("sequence")
        pair_index = row.get("pair_index_in_block")
        if (not _is_int(profile) or profile not in {0, 1, 2}
                or not _is_int(block) or block not in {1, 2, 3, 4, 5, 6}
                or not isinstance(role, str) or role not in {"active", "off"}
                or not _is_int(sequence) or sequence != index
                or not _is_int(pair_index) or pair_index not in {1, 2, 3}
                or block != ((index - 1) // 6) + 1
                or not isinstance(row.get("active_first"), bool)):
            raise E4BoardCPlanError(f"schedule row {index} has invalid sequence, block, profile or role")
        pair_id = f"b{block:02d}-p{profile}"
        expected_id = "e4c-" + pair_id + ("-on" if role == "active" else "-off")
        if (row.get("pair_id") != pair_id
                or capture_id != expected_id
                or not isinstance(capture_id, str)
                or capture_id in captures
                or row.get("expected_frame_hex") != (EXPECTED_FRAMES[profile] if role == "active" else None)):
            raise E4BoardCPlanError(f"schedule row {index} differs from its role/profile identity")
        cell = (block, profile)
        if cell not in pair_cells:
            pair_cells.add(cell)
            pair_indexes[block][profile] = pair_index
        elif pair_indexes[block][profile] != pair_index:
            raise E4BoardCPlanError(f"{pair_id} rows disagree on pair_index_in_block")
        captures.add(capture_id)
        pairs.setdefault(pair_id, []).append(row)
        if role == "active":
            observed_orders[block].append(profile)
            per_profile_active_first_total[profile] += 1
            if row["active_first"]:
                per_profile_active_first[profile] += 1

    if len(pairs) != 18:
        raise E4BoardCPlanError("schedule must contain exactly 18 matched pairs")
    for pair_id, rows in pairs.items():
        if (len(rows) != 2 or {row["role"] for row in rows} != {"active", "off"}
                or rows[0]["sequence"] + 1 != rows[1]["sequence"]
                or rows[0]["profile"] != rows[1]["profile"]
                or rows[0]["block"] != rows[1]["block"]
                or rows[0]["active_first"] != rows[1]["active_first"]):
            raise E4BoardCPlanError(f"{pair_id} is not an adjacent, balanced active/off pair")
        active_row = next(row for row in rows if row["role"] == "active")
        expected_roles = ["active", "off"] if active_row["active_first"] else ["off", "active"]
        if [row["role"] for row in rows] != expected_roles:
            raise E4BoardCPlanError(f"{pair_id} row order contradicts active_first")
    for block in range(1, 7):
        if observed_orders[block] != expected_orders[block]:
            raise E4BoardCPlanError(f"block {block} rows differ from the registered profile order")
        expected_indexes = {profile: order_index for order_index, profile in enumerate(expected_orders[block], 1)}
        if pair_indexes[block] != expected_indexes:
            raise E4BoardCPlanError(f"block {block} pair indexes differ from its registered profile order")
    if pair_cells != {(block, profile) for block in range(1, 7) for profile in range(3)}:
        raise E4BoardCPlanError("schedule must contain exactly one matched pair for each block/profile cell")
    if any(per_profile_active_first_total[p] != 6 or per_profile_active_first[p] != 3
           for p in range(3)):
        raise E4BoardCPlanError("each profile must have six pairs with three active-first pairs")
    randomization = plan.get("randomization")
    if not isinstance(randomization, dict):
        raise E4BoardCPlanError("randomization must be an object")
    constrained_counts = randomization.get("constrained_active_first_counts_by_profile")
    if (randomization.get("generator") != "xorshift32 with rejection-sampled Fisher-Yates"
            or randomization.get("seed_provenance") != SEED_PROVENANCE_POLICY
            or not isinstance(constrained_counts, dict)
            or set(constrained_counts) != {"0", "1", "2"}
            or any(not _is_int(value) or value != 3 for value in constrained_counts.values())
            or not _is_int(randomization.get("profile_order_assignment_count"))
            or randomization.get("profile_order_assignment_count") != 720
            or not _is_int(randomization.get("within_pair_order_assignment_count"))
            or randomization.get("within_pair_order_assignment_count") != 8000
            or randomization.get("profile_order") != (
                "uniformly shuffle all six permutations of profiles 0, 1, 2 across blocks 1..6"
            )
            or randomization.get("within_pair_order") != (
                "independently select three active-first blocks among six for each profile"
            )
            or randomization.get("within_pair_order_test") != (
                "secondary one-sided sharp-null enumeration over the 20 choose(6,3) active-first allocations per profile; "
                "exact design-based inference requires recorded pre-capture randomized seed provenance"
            )
            or randomization.get("primary_profile_test") != (
                "two one-sided sharp-null enumerations over the same 6! assignments of six distinct profile permutations to blocks: "
                "active mean correct-minus-best-wrong margin and active-minus-off mean margin; exact design-based inference requires "
                "recorded pre-capture randomized seed provenance; ties count and both gates must pass"
            )):
        raise E4BoardCPlanError("registered 720/8,000 assignment counts or order balance changed")


def load_board_c_v2_draft_plan(
    plan_path: str | Path = DEFAULT_PLAN,
    templates_path: str | Path = DEFAULT_TEMPLATES,
) -> tuple[dict[str, Any], str]:
    """Validate the draft's roles, firmware identities and schedule without hardware access."""
    path = Path(plan_path)
    raw, plan = _read_json(path, "Board C v2 draft plan")
    if (plan.get("schema") != PLAN_SCHEMA
            or plan.get("experiment_id") != "E4-BOARD-C-REPLICATION-001"
            or plan.get("draft_status") != "DRAFT_NOT_EXECUTABLE"
            or plan.get("claim_class") != "DRAFT_PREREGISTRATION_NO_HARDWARE"
            or plan.get("physical_operations") != "NOT_RUN"
            or plan.get("hardware_accessed") is not False
            or plan.get("radio_emission") is not False
            or not _is_int(plan.get("seed")) or plan.get("seed") != 20261204):
        raise E4BoardCPlanError("Board C plan must remain explicitly DRAFT_NOT_EXECUTABLE")
    enforcement = plan.get("draft_enforcement")
    if (not isinstance(enforcement, dict)
            or enforcement.get("physical_execution_permitted_from_this_artifact") is not False):
        raise E4BoardCPlanError("draft enforcement must explicitly prohibit physical execution")
    templates_file = Path(templates_path)
    if not templates_file.is_file() or (
        plan.get("reference_template_sha256") != _canonical_text_sha256(templates_file.read_bytes())
    ):
        raise E4BoardCPlanError("draft plan does not match the current frozen template artifact")
    _validate_roles_and_profiles(plan)
    _validate_schedule(plan)
    secondary = plan.get("secondary_reporting")
    if (not isinstance(secondary, dict)
            or secondary.get("fixed_lag_specificity") != EXPECTED_FIXED_LAG_SPECIFICITY):
        raise E4BoardCPlanError("fixed-lag specificity definition differs from the preregistered diagnostic")
    plan_hash = _canonical_text_sha256(raw)
    if plan_hash != PINNED_DRAFT_PLAN_SHA256:
        raise E4BoardCPlanError(
            "Board C draft plan does not match the frozen preregistration identity"
        )
    return plan, plan_hash


def _validate_port_map(ports_by_board: Mapping[str, str]) -> dict[str, str]:
    if not isinstance(ports_by_board, Mapping):
        raise E4BoardCPlanError("ports must be a board-to-port mapping")
    if set(ports_by_board) != set(BOARD_ALIASES):
        raise E4BoardCPlanError("ports must map Board A, Board B and Board C exactly once")
    if any(not isinstance(ports_by_board[alias], str) for alias in BOARD_ALIASES):
        raise E4BoardCPlanError("each port locator must be a string")
    ports = {alias: ports_by_board[alias].strip() for alias in BOARD_ALIASES}
    if any(not port for port in ports.values()):
        raise E4BoardCPlanError("each board requires a nonempty current port locator")
    if len({port.casefold() for port in ports.values()}) != len(BOARD_ALIASES):
        raise E4BoardCPlanError("each board must have a distinct current port locator")
    return ports


def _output_collision_list(root: Path, output_dir: str | Path) -> tuple[str, list[str]]:
    resolved_root = root.resolve()
    if resolved_root.exists() and not resolved_root.is_dir():
        raise E4BoardCPlanError("synthesis root exists but is not a directory")
    target = Path(output_dir)
    if not str(output_dir).strip():
        raise E4BoardCPlanError("output directory must be a nonempty path")
    if not target.is_absolute():
        target = resolved_root / target
    resolved = target.resolve()
    try:
        relative = resolved.relative_to(resolved_root)
    except ValueError as exc:
        raise E4BoardCPlanError("output directory must stay inside the synthesis root") from exc
    if resolved == resolved_root:
        raise E4BoardCPlanError("output directory must be a child of the synthesis root")
    if not resolved.exists():
        return relative.as_posix(), []
    if not resolved.is_dir():
        return relative.as_posix(), [relative.as_posix()]
    children = sorted(
        item.relative_to(resolved_root).as_posix() for item in resolved.iterdir()
    )
    return relative.as_posix(), children or [relative.as_posix()]


def e4_board_c_v2_dry_run(
    *,
    synthesis_root: str | Path,
    output_dir: str | Path,
    ports_by_board: Mapping[str, str],
    plan_path: str | Path = DEFAULT_PLAN,
    templates_path: str | Path = DEFAULT_TEMPLATES,
) -> dict[str, Any]:
    """Validate the Board C draft and a proposed role/port map; never opens serial or writes files."""
    root = Path(synthesis_root).resolve()
    if plan_path is None:
        plan_path = DEFAULT_PLAN
    if templates_path is None:
        templates_path = DEFAULT_TEMPLATES
    plan, plan_hash = load_board_c_v2_draft_plan(plan_path, templates_path)
    ports = _validate_port_map(ports_by_board)
    output_relative, collisions = _output_collision_list(root, output_dir)
    profiles = plan["role_profiles"]
    write_set = [
        alias for alias in BOARD_ALIASES
        if profiles[alias]["original"]["app_image_sha256"]
        != profiles[alias]["session"]["app_image_sha256"]
    ]
    if write_set != ["Board B", "Board C"]:
        raise E4BoardCPlanError("planned install/restore write set must be B/C only; Board A is never written")
    return {
        "schema": "sdr8266-e4-board-c-v2-plan-dry-run-v1",
        "result": "PASS" if not collisions else "OUTPUT_COLLISION",
        "draft_status": "DRAFT_NOT_EXECUTABLE",
        "physical_execution_permitted": False,
        "physical_operations": "NONE",
        "serial_accessed": False,
        "hardware_accessed": False,
        "radio_emission": False,
        "plan_sha256": plan_hash,
        "schedule_sha256": plan["schedule_sha256"],
        "row_count": len(plan["schedule"]),
        "capture_ids_in_order": [row["capture_id"] for row in plan["schedule"]],
        "roles_by_board": dict(ROLE_BY_BOARD),
        "ports_by_board": ports,
        "profiles_by_board": profiles,
        "serial_baud_by_phase": {
            "original_preflight": {alias: profiles[alias]["original"]["serial_baud"] for alias in BOARD_ALIASES},
            "session_capture": {alias: profiles[alias]["session"]["serial_baud"] for alias in BOARD_ALIASES},
            "restored_postrun": {alias: profiles[alias]["original"]["serial_baud"] for alias in BOARD_ALIASES},
        },
        "planned_flash_write_boards": write_set,
        "board_a_flash_write_prohibited": True,
        "output_directory": output_relative,
        "output_collisions": collisions,
    }


def _main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthesis-root", required=True, type=Path)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--board-a-port", required=True)
    parser.add_argument("--board-b-port", required=True)
    parser.add_argument("--board-c-port", required=True)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--templates", type=Path, default=DEFAULT_TEMPLATES)
    args = parser.parse_args()
    try:
        result = e4_board_c_v2_dry_run(
            synthesis_root=args.synthesis_root,
            output_dir=args.output_dir,
            ports_by_board={
                "Board A": args.board_a_port,
                "Board B": args.board_b_port,
                "Board C": args.board_c_port,
            },
            plan_path=args.plan,
            templates_path=args.templates,
        )
    except Exception as exc:
        result = {
            "schema": "sdr8266-e4-board-c-v2-plan-dry-run-v1",
            "result": "FAIL",
            "draft_status": "DRAFT_NOT_EXECUTABLE",
            "physical_execution_permitted": False,
            "physical_operations": "NONE",
            "serial_accessed": False,
            "failure": {"type": type(exc).__name__, "message": str(exc)},
        }
        print(json.dumps(result, indent=2, sort_keys=True))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 2 if result["output_collisions"] else 0


if __name__ == "__main__":
    raise SystemExit(_main())
