"""Command line for Canary: plan, record, report, howmany, watch."""

import argparse
import json
import os
import sys

from . import __version__
from .plan import PlanError, attach_packets, load_answer_key, load_plan, make_plan, write_plan
from .record import ResultsError, match, outcomes_in_queue_order, read_results
from .report import build_report, render_markdown
from .stats import HOLDING, SLIPPED, canaries_needed, sprt


def _swap_extension(path, extension):
    return os.path.splitext(path)[0] + extension


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def _matched(args):
    return match(load_plan(args.plan), read_results(args.results))


def cmd_plan(args):
    bundles = load_answer_key(args.answer_key) if args.answer_key else None
    plan = make_plan(args.queue_size, args.canaries, args.seed, args.days, bundles)
    if args.packets:
        attach_packets(plan, args.packets)
    csv_path = _swap_extension(args.out, ".csv")
    write_plan(plan, args.out, csv_path)
    defective = sum(1 for s in plan["slots"] if s["kind"] == "defective")
    print(
        f"Seeding plan: {args.canaries} canaries ({defective} defective, "
        f"{args.canaries - defective} clean controls) in a queue of {args.queue_size} "
        f"files over {args.days} day(s), seed '{plan['seed']}'."
    )
    for slot in plan["slots"]:
        print(
            f"  day {slot['day']:>3}, file {slot['position_in_day']:>4} of the day "
            f"(queue position {slot['position']:>5}): {slot['file_id']}"
            + (f" (packet {slot['packet']})" if "packet" in slot else "")
        )
    print(f"Written to {args.out} and {csv_path}.")
    print("Keep both files away from reviewers until the audit is over.")


def cmd_record(args):
    record = _matched(args)
    _write_json(args.out, record)
    counts = {}
    for entry in record["entries"]:
        counts[entry["outcome"]] = counts.get(entry["outcome"], 0) + 1
    print(f"Matched {len(record['entries'])} planned canaries against {args.results}:")
    for outcome, count in sorted(counts.items()):
        print(f"  {outcome}: {count}")
    if record["rows_ignored"]:
        print(f"  rows not in the plan (ordinary filings, ignored): {record['rows_ignored']}")
    print(f"Written to {args.out}.")


def cmd_report(args):
    report = build_report(_matched(args), args.confidence, args.target_miss_rate, args.label)
    text = render_markdown(report)
    json_path = _swap_extension(args.out, ".json")
    with open(args.out, "w", encoding="utf-8") as handle:
        handle.write(text)
    _write_json(json_path, report)
    print(text)
    print(f"Written to {args.out} and {json_path}.", file=sys.stderr)


def cmd_howmany(args):
    target = f"{100 * args.target_miss_rate:g}%"
    print(
        f"To say, with {100 * args.confidence:g}% confidence, that reviewers miss "
        f"fewer than {target} of defects, the registry needs:"
    )
    for allowed, wording in ((0, "none are missed"), (1, "1 is missed"), (2, "2 are missed")):
        needed = canaries_needed(args.target_miss_rate, args.confidence, allowed)
        print(f"  {needed:>6} canaries reviewed, if {wording}")


def _parse_outcomes(text):
    outcomes = []
    for char in text:
        if char in "Cc":
            outcomes.append(True)
        elif char in "Mm":
            outcomes.append(False)
        elif not (char.isspace() or char == ","):
            raise ResultsError(f"outcomes must be written with C (caught) and M (missed), got '{char}'")
    return outcomes


def cmd_watch(args):
    if args.outcomes is not None:
        outcomes = _parse_outcomes(args.outcomes)
    elif args.plan and args.results:
        outcomes = outcomes_in_queue_order(_matched(args))
    else:
        raise ResultsError("give either --outcomes, or both --plan and --results")
    result = sprt(outcomes, args.p0, args.p1, args.alpha, args.beta)
    print(
        f"Canaries counted: {result['canaries_counted']} "
        f"({result['caught']} caught, {result['missed']} missed)"
    )
    print(
        f"Testing an acceptable miss rate of {100 * args.p0:g}% against an "
        f"unacceptable one of {100 * args.p1:g}%."
    )
    print(
        f"Evidence score: {result['score']:+.2f} "
        f"(holding at {result['lower_threshold']:.2f} or below, "
        f"slipped at {result['upper_threshold']:+.2f} or above)"
    )
    print(f"Decision: {result['decision']}")
    if result["decision"] in (HOLDING, SLIPPED) and result["canaries_counted"] < len(outcomes):
        print(
            f"The decision was reached at canary {result['canaries_counted']}; "
            f"the {len(outcomes) - result['canaries_counted']} later outcomes were not counted. "
            "Start a new watch for them. Each watch carries its own chance of a false alarm."
        )


def build_parser():
    parser = argparse.ArgumentParser(
        prog="canary",
        description="Audit whether human review of filings still catches planted defects.",
    )
    parser.add_argument("--version", action="version", version=f"canary {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    plan = commands.add_parser("plan", help="draw a seeding plan")
    plan.add_argument("--queue-size", type=int, required=True,
                      help="files reviewers will see in the audit period, canaries included")
    plan.add_argument("--canaries", type=int, required=True, help="how many canaries to seed")
    plan.add_argument("--seed", required=True, help="any text; the same seed gives the same plan")
    plan.add_argument("--days", type=int, default=1, help="working days the queue is spread over")
    plan.add_argument("--answer-key", help="answer key listing the canary bundles and their defects")
    plan.add_argument("--packets", metavar="DIR",
                      help="also record a claim packet for each canary: DIR/<canary id>/packet.json")
    plan.add_argument("--out", default="plan.json", help="plan file (a .csv copy is written beside it)")
    plan.set_defaults(run=cmd_plan)

    record = commands.add_parser("record", help="match reviewer outcomes to the plan")
    record.add_argument("--plan", required=True)
    record.add_argument("--results", required=True, help="CSV of reviewer outcomes")
    record.add_argument("--out", default="record.json")
    record.set_defaults(run=cmd_record)

    report = commands.add_parser("report", help="write the audit report")
    report.add_argument("--plan", required=True)
    report.add_argument("--results", required=True, help="CSV of reviewer outcomes")
    report.add_argument("--confidence", type=float, default=0.95)
    report.add_argument("--target-miss-rate", type=float, default=0.05,
                        help="the miss rate the registry wants to stay below")
    report.add_argument("--label", default="", help="a line of text to head the report")
    report.add_argument("--out", default="report.md", help="report file (a .json copy is written beside it)")
    report.set_defaults(run=cmd_report)

    howmany = commands.add_parser("howmany", help="how many canaries a claim needs")
    howmany.add_argument("--target-miss-rate", type=float, default=0.05)
    howmany.add_argument("--confidence", type=float, default=0.95)
    howmany.set_defaults(run=cmd_howmany)

    watch = commands.add_parser("watch", help="running check as outcomes come in (Wald's SPRT)")
    watch.add_argument("--plan")
    watch.add_argument("--results")
    watch.add_argument("--outcomes", help="outcomes in review order, e.g. CCCMCC (C caught, M missed)")
    watch.add_argument("--p0", type=float, default=0.05, help="acceptable miss rate")
    watch.add_argument("--p1", type=float, default=0.20, help="unacceptable miss rate")
    watch.add_argument("--alpha", type=float, default=0.05,
                       help="chance of a false alarm when the miss rate is p0")
    watch.add_argument("--beta", type=float, default=0.05,
                       help="chance of a false all-clear when the miss rate is p1")
    watch.set_defaults(run=cmd_watch)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        args.run(args)
    except (PlanError, ResultsError, ValueError, OSError) as error:
        print(f"canary: {error}", file=sys.stderr)
        return 1
    return 0
