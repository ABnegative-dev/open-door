"""Match reviewers' outcomes to the seeding plan.

The results file is a CSV with one row per reviewed file:

    file_id,flagged,items,seconds,evidence_opened
    CS-0003,yes,5,412,yes

`flagged` is yes or no. `items` lists the checklist items the reviewer
flagged, separated by semicolons. `seconds` and `evidence_opened` are
optional. Rows whose file_id is not in the plan are ordinary filings and are
ignored.

A defective canary counts as caught only when the reviewer flagged it and, if
checklist items were recorded, at least one of them matches a planted defect.
Flagging a canary for some other reason does not find the planted defect, so
it is counted as a miss and shown separately.
"""

import csv

from . import __version__

_YES = {"yes", "y", "true", "1"}
_NO = {"no", "n", "false", "0"}

CAUGHT = "caught"
MISSED = "missed"
WRONG_REASON = "flagged for another reason"
CLEAN_PASSED = "clean, passed"
FALSE_ALARM = "clean, wrongly flagged"
PENDING = "not reviewed yet"


class ResultsError(ValueError):
    """Raised when a results file cannot be understood."""


def _yes_no(value, column, line, required):
    text = (value or "").strip().lower()
    if text in _YES:
        return True
    if text in _NO:
        return False
    if not text and not required:
        return None
    raise ResultsError(f"line {line}: '{column}' must be yes or no, got '{value}'")


def read_results(path):
    """Return {file_id: outcome} from a results CSV."""
    results = {}
    with open(path, encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = [c.strip() for c in (reader.fieldnames or [])]
        reader.fieldnames = columns
        for needed in ("file_id", "flagged"):
            if needed not in columns:
                raise ResultsError(f"{path}: missing column '{needed}'")
        for line, row in enumerate(reader, start=2):
            file_id = (row.get("file_id") or "").strip()
            if not file_id:
                continue
            if file_id in results:
                raise ResultsError(f"line {line}: file {file_id} appears twice")
            items = []
            for part in (row.get("items") or "").replace(",", ";").split(";"):
                part = part.strip()
                if part:
                    if not part.isdigit():
                        raise ResultsError(
                            f"line {line}: checklist item '{part}' is not a number"
                        )
                    items.append(int(part))
            seconds = (row.get("seconds") or "").strip()
            try:
                seconds = float(seconds) if seconds else None
            except ValueError:
                raise ResultsError(f"line {line}: seconds '{seconds}' is not a number") from None
            results[file_id] = {
                "flagged": _yes_no(row.get("flagged"), "flagged", line, required=True),
                "items": items,
                "seconds": seconds,
                "evidence_opened": _yes_no(
                    row.get("evidence_opened"), "evidence_opened", line, required=False
                ),
            }
    return results


def match(plan, results):
    """Join plan slots with reviewer outcomes and classify each canary."""
    entries = []
    for slot in plan["slots"]:
        result = results.get(slot["file_id"])
        entry = {
            "file_id": slot["file_id"],
            "position": slot["position"],
            "day": slot["day"],
            "kind": slot["kind"],
            "defects": [],
            "flagged": None,
            "items_flagged": [],
            "seconds": None,
            "evidence_opened": None,
        }
        if result is None:
            entry["outcome"] = PENDING
            entry["defects"] = [dict(d, caught=None) for d in slot["defects"]]
            entries.append(entry)
            continue
        flagged, items = result["flagged"], set(result["items"])
        entry.update(
            flagged=flagged,
            items_flagged=sorted(items),
            seconds=result["seconds"],
            evidence_opened=result["evidence_opened"],
        )
        for defect in slot["defects"]:
            expected = set(defect["checklist_items"])
            found = flagged and (not items or not expected or bool(items & expected))
            entry["defects"].append(dict(defect, caught=bool(found)))
        if slot["kind"] == "clean":
            entry["outcome"] = FALSE_ALARM if flagged else CLEAN_PASSED
        elif any(d["caught"] for d in entry["defects"]):
            entry["outcome"] = CAUGHT
        else:
            entry["outcome"] = WRONG_REASON if flagged else MISSED
        entries.append(entry)
    planned = {slot["file_id"] for slot in plan["slots"]}
    return {
        "tool": "canary",
        "version": __version__,
        "seed": plan["seed"],
        "queue_size": plan["queue_size"],
        "rows_ignored": sum(1 for file_id in results if file_id not in planned),
        "entries": entries,
    }


def outcomes_in_queue_order(record):
    """True/False (caught/missed) for reviewed defective canaries, by queue position."""
    reviewed = [
        e for e in record["entries"] if e["kind"] == "defective" and e["outcome"] != PENDING
    ]
    return [e["outcome"] == CAUGHT for e in sorted(reviewed, key=lambda e: e["position"])]
