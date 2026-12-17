"""Seeding plans: which positions in the review queue get a canary.

The draw uses SHA-256 rather than Python's `random` module, so the same seed
gives the same plan on every Python version and anyone holding the seed can
re-derive the plan by hand: position i gets the score sha256("seed|position|i")
and the K lowest scores are the canary positions.
"""

import csv
import hashlib
import json
import os

from . import __version__

UNSPECIFIED = "unspecified"
PLAN_CSV_COLUMNS = [
    "file_id", "position", "day", "position_in_day", "kind", "defect_types", "checklist_items",
]


class PlanError(ValueError):
    """Raised when a plan cannot be made or read."""


def _score(seed, kind, item):
    return hashlib.sha256(f"{seed}|{kind}|{item}".encode("utf-8")).hexdigest()


def draw_positions(queue_size, canaries, seed):
    """Return `canaries` distinct positions in 1..queue_size, in queue order."""
    ranked = sorted(range(1, queue_size + 1), key=lambda p: _score(seed, "position", p))
    return sorted(ranked[:canaries])


def load_answer_key(path):
    """Read an answer key (see checkslip/sample/answer_key.json for the format)."""
    with open(path, encoding="utf-8") as handle:
        key = json.load(handle)
    bundles = key.get("bundles")
    if not isinstance(bundles, list) or not bundles:
        raise PlanError(f"{path}: answer key has no 'bundles' list")
    labels = key.get("defect_types", {})
    seen = set()
    for bundle in bundles:
        if "id" not in bundle:
            raise PlanError(f"{path}: every bundle needs an 'id'")
        if bundle["id"] in seen:
            raise PlanError(f"{path}: bundle id {bundle['id']} appears twice")
        seen.add(bundle["id"])
        for defect in bundle.get("defects", []):
            if "type" not in defect:
                raise PlanError(f"{path}: a defect in {bundle['id']} has no 'type'")
            defect.setdefault("label", labels.get(defect["type"], ""))
    return bundles


def make_plan(queue_size, canaries, seed, days=1, bundles=None):
    """Build a seeding plan.

    `queue_size` counts every file reviewers will see in the audit period,
    canaries included. With `bundles` (from an answer key) each canary slot is
    given one bundle, never the same bundle twice. Without it the slots are
    numbered CANARY-001, ... and the defect is recorded as unspecified.
    """
    if queue_size < 1:
        raise PlanError("queue size must be at least 1")
    if canaries < 1:
        raise PlanError("need at least one canary")
    if canaries > queue_size:
        raise PlanError(
            f"cannot seed {canaries} canaries into a queue of {queue_size} files"
        )
    if days < 1 or days > queue_size:
        raise PlanError("days must be between 1 and the queue size")
    seed = str(seed)

    if bundles is None:
        width = max(3, len(str(canaries)))
        chosen = [
            {"id": f"CANARY-{i:0{width}d}", "defects": [{"type": UNSPECIFIED}]}
            for i in range(1, canaries + 1)
        ]
    else:
        if canaries > len(bundles):
            raise PlanError(
                f"the answer key has {len(bundles)} bundles; seeding {canaries} canaries "
                "would mean showing reviewers the same file twice"
            )
        ranked = sorted(bundles, key=lambda b: _score(seed, "bundle", b["id"]))
        chosen = ranked[:canaries]

    first_of_day = {}
    slots = []
    for position in range(1, queue_size + 1):
        day = (position - 1) * days // queue_size + 1
        first_of_day.setdefault(day, position)
    for position, bundle in zip(draw_positions(queue_size, canaries, seed), chosen):
        day = (position - 1) * days // queue_size + 1
        defects = [
            {
                "type": d["type"],
                "label": d.get("label") or d["type"].replace("_", " "),
                "where": d.get("where", ""),
                "checklist_items": [int(i) for i in d.get("checklist_items", [])],
            }
            for d in bundle.get("defects", [])
        ]
        slots.append({
            "file_id": bundle["id"],
            "position": position,
            "day": day,
            "position_in_day": position - first_of_day[day] + 1,
            "kind": "defective" if defects else "clean",
            "defects": defects,
        })
    return {
        "tool": "canary",
        "version": __version__,
        "confidential": "Keep this plan away from reviewers until the audit is over.",
        "seed": seed,
        "queue_size": queue_size,
        "canaries": canaries,
        "days": days,
        "method": "position i scores sha256('seed|position|i'); the lowest scores get a canary",
        "slots": slots,
    }


def attach_packets(plan, directory):
    """Record, for each canary, the claim packet that stands in for the paper bundle.

    A canary packet lives at <directory>/<file_id>/packet.json. Every canary in
    the plan must have one, so that the audit does not mix forms by accident.
    """
    missing = [
        slot["file_id"] for slot in plan["slots"]
        if not os.path.isfile(os.path.join(directory, slot["file_id"], "packet.json"))
    ]
    if missing:
        raise PlanError(f"no packet.json under {directory} for: " + ", ".join(missing))
    plan["packets"] = directory
    for slot in plan["slots"]:
        slot["packet"] = f"{slot['file_id']}/packet.json"
    return plan


def write_plan(plan, json_path, csv_path):
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(plan, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    with open(csv_path, "w", encoding="utf-8", newline="") as handle:
        columns = PLAN_CSV_COLUMNS + (["packet"] if "packets" in plan else [])
        writer = csv.DictWriter(
            handle, fieldnames=columns, lineterminator="\n", extrasaction="ignore"
        )
        writer.writeheader()
        for slot in plan["slots"]:
            items = sorted({i for d in slot["defects"] for i in d["checklist_items"]})
            writer.writerow({
                "file_id": slot["file_id"],
                "position": slot["position"],
                "day": slot["day"],
                "position_in_day": slot["position_in_day"],
                "kind": slot["kind"],
                "defect_types": ";".join(d["type"] for d in slot["defects"]),
                "checklist_items": ";".join(str(i) for i in items),
                "packet": slot.get("packet", ""),
            })


def load_plan(path):
    with open(path, encoding="utf-8") as handle:
        plan = json.load(handle)
    if plan.get("tool") != "canary" or "slots" not in plan:
        raise PlanError(f"{path} is not a Canary plan")
    return plan
