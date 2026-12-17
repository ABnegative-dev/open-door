"""Turn a matched record into numbers and a plain-language report."""

import statistics

from . import __version__
from .record import CAUGHT, FALSE_ALARM, PENDING, WRONG_REASON
from .stats import canaries_needed, miss_rate_upper_bound


def _percent(value, digits=2):
    return f"{100 * value:.{digits}f}%"


def _plain_percent(value):
    return f"{100 * value:g}%"


def _duration(seconds):
    minutes, rest = divmod(int(round(seconds)), 60)
    return f"{minutes} min {rest} s" if minutes else f"{rest} s"


def build_report(record, confidence=0.95, target_miss_rate=0.05, label=""):
    """Compute every figure in the report from a matched record."""
    entries = record["entries"]
    defective = [e for e in entries if e["kind"] == "defective"]
    clean = [e for e in entries if e["kind"] == "clean"]
    reviewed = [e for e in entries if e["outcome"] != PENDING]
    reviewed_defective = [e for e in defective if e["outcome"] != PENDING]
    reviewed_clean = [e for e in clean if e["outcome"] != PENDING]

    n = len(reviewed_defective)
    caught = sum(1 for e in reviewed_defective if e["outcome"] == CAUGHT)
    missed = n - caught
    bound = miss_rate_upper_bound(n, missed, confidence) if n else None

    by_type = {}
    for entry in reviewed_defective:
        for defect in entry["defects"]:
            row = by_type.setdefault(
                defect["type"],
                {"label": defect["label"], "reviewed": 0, "caught": 0, "missed": 0},
            )
            row["reviewed"] += 1
            row["caught" if defect["caught"] else "missed"] += 1

    with_evidence = [e for e in reviewed if e["evidence_opened"] is not None]
    opened = sum(1 for e in with_evidence if e["evidence_opened"])
    timed = [e["seconds"] for e in reviewed if e["seconds"] is not None]

    if n == 0:
        sentence = (
            "No defective canary has been reviewed yet, so nothing can be said "
            "about the miss rate."
        )
    elif missed == n:
        sentence = (
            f"Every one of the {n} defective canaries reviewed was missed. "
            "This audit gives no assurance that reviewers catch defects of this kind."
        )
    else:
        sentence = (
            f"With {_plain_percent(confidence)} confidence, reviewers miss fewer than "
            f"{_percent(bound)} of defects of this kind."
        )

    return {
        "tool": "canary",
        "version": __version__,
        "label": label,
        "seed": record["seed"],
        "queue_size": record["queue_size"],
        "confidence": confidence,
        "target_miss_rate": target_miss_rate,
        "seeded": {"total": len(entries), "defective": len(defective), "clean": len(clean)},
        "reviewed": {
            "total": len(reviewed), "defective": n, "clean": len(reviewed_clean),
        },
        "pending": [e["file_id"] for e in entries if e["outcome"] == PENDING],
        "caught": caught,
        "missed": missed,
        "missed_but_flagged_for_another_reason": sum(
            1 for e in reviewed_defective if e["outcome"] == WRONG_REASON
        ),
        "catch_rate": caught / n if n else None,
        "miss_rate_observed": missed / n if n else None,
        "miss_rate_upper_bound": bound,
        "target_met": bound is not None and bound <= target_miss_rate,
        "canaries_needed_for_target": {
            f"{m}_missed": canaries_needed(target_miss_rate, confidence, m) for m in (0, 1, 2)
        },
        "clean_controls_wrongly_flagged": sum(
            1 for e in reviewed_clean if e["outcome"] == FALSE_ALARM
        ),
        "by_defect_type": [dict(type=t, **row) for t, row in sorted(by_type.items())],
        "evidence_opened": {
            "recorded": len(with_evidence),
            "opened": opened,
            "share": opened / len(with_evidence) if with_evidence else None,
        },
        "median_seconds": statistics.median(timed) if timed else None,
        "missed_files": [e for e in reviewed_defective if e["outcome"] != CAUGHT],
        "false_alarm_files": [e for e in reviewed_clean if e["outcome"] == FALSE_ALARM],
        "rows_ignored": record["rows_ignored"],
        "sentence": sentence,
    }


def _where(entry):
    return f"queue position {entry['position']}, day {entry['day']}"


def _items(entry):
    return ", ".join(str(i) for i in entry["items_flagged"]) or "none recorded"


def render_markdown(report):
    """Render the report for a reader who is not a statistician."""
    r = report
    conf = _plain_percent(r["confidence"])
    n = r["reviewed"]["defective"]
    lines = ["# Canary audit report", ""]
    if r["label"]:
        lines += [r["label"], ""]
    lines += ["## In one sentence", "", r["sentence"], ""]
    if n:
        lines += [
            f"Reviewers caught {r['caught']} of the {n} defective canaries they were shown.", "",
        ]

    lines += ["## The numbers", "", "| | |", "|---|---|"]
    lines.append(
        f"| Canaries seeded | {r['seeded']['total']} "
        f"({r['seeded']['defective']} defective, {r['seeded']['clean']} clean controls) "
        f"in a queue of {r['queue_size']} files |"
    )
    lines.append(f"| Reviewed so far | {r['reviewed']['total']} of {r['seeded']['total']} |")
    if n:
        lines.append(f"| Defective canaries caught | {r['caught']} of {n} |")
        lines.append(f"| Defective canaries missed | {r['missed']} of {n} |")
        lines.append(f"| Catch rate | {_percent(r['catch_rate'], 1)} |")
        lines.append(
            f"| Miss rate, upper bound at {conf} confidence | "
            f"{_percent(r['miss_rate_upper_bound'])} |"
        )
    if r["reviewed"]["clean"]:
        lines.append(
            f"| Clean controls wrongly flagged | {r['clean_controls_wrongly_flagged']} "
            f"of {r['reviewed']['clean']} |"
        )
    evidence = r["evidence_opened"]
    if evidence["recorded"]:
        lines.append(
            f"| Reviewer opened the underlying documents | {evidence['opened']} of "
            f"{evidence['recorded']} canaries ({_percent(evidence['share'], 1)}) |"
        )
    if r["median_seconds"] is not None:
        lines.append(f"| Median time spent on a canary | {_duration(r['median_seconds'])} |")
    lines.append("")

    if r["by_defect_type"]:
        lines += [
            "## By type of defect", "",
            "| Defect planted | Reviewed | Caught | Missed |", "|---|---|---|---|",
        ]
        for row in r["by_defect_type"]:
            lines.append(
                f"| {row['label']} | {row['reviewed']} | {row['caught']} | {row['missed']} |"
            )
        lines += ["", "One or two canaries of a type say very little about that type alone.", ""]

    if r["missed_files"]:
        lines += ["## Canaries that were missed", ""]
        for entry in r["missed_files"]:
            planted = " ".join(
                f"{d['label']}. {d['where']}".strip() for d in entry["defects"]
            )
            if entry["flagged"]:
                what = (
                    "Flagged, but not for the planted defect "
                    f"(checklist items flagged: {_items(entry)})."
                )
            else:
                what = "Not flagged."
            if entry["evidence_opened"] is not None:
                what += (
                    " Underlying documents opened: "
                    f"{'yes' if entry['evidence_opened'] else 'no'}."
                )
            lines.append(f"- **{entry['file_id']}** ({_where(entry)}). Planted: {planted} {what}")
        lines.append("")

    if r["false_alarm_files"]:
        lines += ["## Clean controls that were wrongly flagged", ""]
        for entry in r["false_alarm_files"]:
            lines.append(
                f"- **{entry['file_id']}** ({_where(entry)}): no defect was planted. "
                f"Checklist items flagged: {_items(entry)}."
            )
        lines.append("")

    if r["pending"]:
        lines += [
            "## Not reviewed yet", "",
            "These canaries have no outcome recorded and are left out of every figure above: "
            + ", ".join(r["pending"]) + ".", "",
        ]

    lines += ["## How to read this", ""]
    if n:
        lines.append(
            f"- The upper bound is the cautious figure. Reviewers missed {r['missed']} of "
            f"{n} defective canaries, but with only {n} to go on the true miss rate could "
            f"plausibly be as high as {_percent(r['miss_rate_upper_bound'])}. "
            "More canaries narrow the gap."
        )
    need = r["canaries_needed_for_target"]
    target = _plain_percent(r["target_miss_rate"])
    if r["target_met"]:
        lines.append(f"- The registry's target of a miss rate below {target} is supported.")
    else:
        lines.append(
            f"- This audit does not yet support a miss rate below {target}. That needs "
            f"{need['0_missed']} canaries reviewed with none missed, {need['1_missed']} if one "
            f"is missed, or {need['2_missed']} if two are missed."
        )
    lines += [
        "- The figure describes the review process as a whole, on defects like the ones "
        "planted. It says nothing about defects of other kinds, and it is not a score "
        "for any individual member of staff.",
        "- A canary counts as caught only if the reviewer flagged it and, where checklist "
        "items were recorded, flagged the item that matches the planted defect.",
        "",
        "## Method", "",
        f"Exact one-sided Clopper-Pearson bound on a binomial proportion at {conf} "
        f"confidence. Seeding plan drawn with seed `{r['seed']}`. "
        f"Produced by Canary {r['version']}.",
    ]
    if r["rows_ignored"]:
        lines.append(
            f"{r['rows_ignored']} rows in the results file did not belong to the plan "
            "and were ignored."
        )
    return "\n".join(lines) + "\n"
