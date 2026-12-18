"""Set the two checkers against each other on damaged packets.

    python scripts/fuzz_checkers.py [--cases 2000] [--seed 1] [--sentences] [--keep FILE]

Each case starts from one of the example packets and is damaged in one to
three places: a field removed, a value replaced by one of the wrong kind or
by an awkward one of the right kind, a list entry repeated, a member added
under a name a careless reader trips on. Some cases are then signed and
sealed again with the RFC 8032 test keys, so that signatures hold as well as
fail, and some have their JSON text spoiled after that. Each case is written
as a conformance vector without an expected result, and both checkers answer
it through their conformance runners (opendoor/conformance.py and
js/conformance.mjs).

The two must give the same answer to every case, and neither may crash. Exit
status 0 if so, 1 if not; with --keep, the cases they disagree on are written
to FILE, ready to be turned into vectors. The same seed gives the same cases.

The answer compared is the one the vectors compare: identifiers, statuses and
counts. With --sentences the findings, the signature line and the seal line
of every well-formed packet must also read the same, word for word. That is
more than conformance asks. The faults listed for a malformed packet are left
out of it: the reference describes a number as it read it (1.0) and the
second checker as the file wrote it (1e0).

This needs Node 22 or later and the `cryptography` library.
"""

import argparse
import copy
import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import example_keys  # noqa: E402
from opendoor import conformance, signing  # noqa: E402
from opendoor.validate import split_pages, validate  # noqa: E402

PACKETS = os.path.join(ROOT, "examples", "packets")
# Values to put where they do not belong, and awkward ones to put where they do.
VALUES = [
    None, True, False, 0, 1, -1, 2, 99, 1.5, 5000.0, 2 ** 53, "", " ", "\u00a0", "\u001f", "x", [], {}, [1], {"a": 1},
    "constructor", "__proto__", "toString",
    "2026-02-30", "2026-W01-1", "2028-02-29", "2026-11-26",
    "1499.00", "1499", "01", "1e3", "-0", "0.10",
    "pass", "fail", "principal", "named_person", "agent_on_instruction", "person", "Ed25519", "ed25519",
    "AAAA", example_keys.public("agent-operator"), example_keys.public("agent-operator").rstrip("="),
    example_keys.public("principal"), "pleading", "filing-sheet", "no-such-document", "a1",
    "\U0001f600", "e\u0301", "Court fee paid: Rs. 300", "Court\u00a0fee  paid:\nRs. 300",
    # Text no checker may show as it is: an escape sequence, a line made to look like the checker's
    # own, a direction override, a character that cannot be seen, half of a surrogate pair.
    "\u001b[2J", "paid\nFindings: none", "Rs. \u202e0051", "a\U000e0041b", "\ud83d",
]
NAMES = ["__proto__", "constructor", "note", "key", "seal", "signature", "currency", "text", "by", "checklist",
         "statement", "ceiling", "floor", "filed_on", "quote", "paragraph", "sha256", "file", "value"]
SWAPPED = ("amount", "date", "currency", "document_id", "quote", "id", "principal", "of", "name", "issued",
           "expires", "result", "check", "who", "mode", "allowed")


def examples():
    """Each example packet with the text of its papers by page and the SHA-256 of each file."""
    found = []
    for name in sorted(os.listdir(PACKETS)):
        folder = os.path.join(PACKETS, name)
        if not os.path.isdir(folder):
            continue
        with open(os.path.join(folder, "packet.json"), encoding="utf-8") as handle:
            packet = json.load(handle)
        pages, digests = {}, {}
        for document in packet["documents"]:
            path = os.path.join(folder, "docs", document.get("file") or document["id"])
            if os.path.isfile(path):
                with open(path, "rb") as handle:
                    raw = handle.read()
                pages[document["id"]] = split_pages(raw.decode("utf-8"))
                digests[document["id"]] = hashlib.sha256(raw).hexdigest()
        found.append((packet, pages, digests))
    return found


def paths(value, prefix=()):
    """Every place in a JSON value, as a tuple of keys and indexes."""
    found = [prefix] if prefix else []
    children = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    for step, child in children:
        found += paths(child, prefix + (step,))
    return found


def at(value, path):
    for step in path:
        value = value[step]
    return value


def damage(packet, rng):
    """Damage the packet in one place."""
    places = paths(packet)
    kind = rng.choice(["remove", "replace", "replace", "replace", "repeat", "add", "page", "swap"])
    path = rng.choice(places)
    holder, last = at(packet, path[:-1]), path[-1]
    if kind == "remove":
        del holder[last]
    elif kind == "replace":
        holder[last] = copy.deepcopy(rng.choice(VALUES))
    elif kind == "repeat":
        lists = [p for p in places if isinstance(at(packet, p), list) and at(packet, p)]
        if lists:
            chosen = at(packet, rng.choice(lists))
            chosen.append(copy.deepcopy(rng.choice(chosen)))
    elif kind == "add":
        objects = [p for p in places if isinstance(at(packet, p), dict)] + [()]
        at(packet, rng.choice(objects))[rng.choice(NAMES)] = copy.deepcopy(rng.choice(VALUES))
    else:
        wanted = ("page", "page_count") if kind == "page" else SWAPPED
        fields = [p for p in places if p[-1] in wanted]
        if fields:
            chosen = rng.choice(fields)
            at(packet, chosen[:-1])[chosen[-1]] = (
                rng.choice([0, 1, 2, 3, 50, -1]) if kind == "page" else copy.deepcopy(rng.choice(VALUES)))


def sign_again(packet, rng):
    """Sometimes sign the mandate and seal the packet after the damage, so that signatures can hold."""
    chance = rng.random()
    try:
        if chance < 0.35 and isinstance(packet.get("mandate"), dict):
            packet.pop("seal", None)
            signing.sign_mandate(
                packet, example_keys.private(rng.choice(["principal", "unlisted"])),
                agent_key=example_keys.public("agent-operator") if rng.random() < 0.5 else None)
            if rng.random() < 0.8:
                signing.seal_packet(packet, example_keys.private(
                    rng.choice(["agent-operator", "agent-operator", "unlisted"])))
        elif chance < 0.45:
            signing.seal_packet(packet, example_keys.private("agent-operator"))
    except Exception:  # a packet too damaged to sign is still a case
        pass


def spoil(text, rng):
    """Sometimes spoil the JSON text itself, in ways a parsed value cannot show."""
    chance = rng.random()
    if chance < 0.03:
        return text.replace("{", '{"packet_version": "0.2", ', 1)  # a member given twice
    if chance < 0.05:
        return "\ufeff" + text
    if chance < 0.07:
        return text.rstrip()[:-1] + ",}"
    if chance < 0.09:
        return text.replace('"page": 1', '"page": 1.0', 1)
    if chance < 0.11:
        return text.replace('"page": 1', '"page": 1e0', 1)
    if chance < 0.12:
        return text + " x"
    if chance < 0.13:
        return text.replace("true", "True", 1)
    return text


def make_cases(count, seed):
    rng = random.Random(seed)
    bases = examples()
    trusted = [example_keys.public("principal")]
    cases = []
    while len(cases) < count:
        base, pages, digests = rng.choice(bases)
        packet = copy.deepcopy(base)
        for _ in range(rng.choice([1, 1, 1, 2, 3])):
            try:
                damage(packet, rng)
            except (KeyError, IndexError, TypeError):
                pass
        sign_again(packet, rng)
        text = json.dumps(packet, ensure_ascii=rng.random() < 0.5)
        if any("\ud800" <= character <= "\udfff" for character in text):
            text = json.dumps(packet)  # half of a pair can be in a file only as an escape
        case = {"name": f"fuzz-{seed}-{len(cases)}",
                "packet_text": spoil(text, rng),
                "options": {"as_of": rng.choice([None, None, "2026-01-01", "2026-12-01", "2030-01-01"]),
                            "trusted_keys": rng.choice([None, trusted, []])}}
        if rng.random() < 0.7:
            case["documents"] = pages
            if rng.random() < 0.8:
                case["digests"] = digests
        cases.append(case)
    return cases


def reference_answer(case, sentences):
    """The reference checker's answer to one case; with `sentences`, also what it would show a person."""
    answer = conformance.run(case)
    if not (sentences and answer["well_formed"]):
        return answer
    packet = conformance.packet_of(case)
    options = case.get("options", {})
    result = validate(packet, as_of=options.get("as_of"), trusted_keys=options.get("trusted_keys"),
                      pages=case.get("documents"), digests=case.get("digests"))
    signature = result["mandate_signature"]
    return dict(answer, sentences=[finding["message"] for finding in result["findings"]]
                + [signature and signature["message"], result["seal"]["message"]])


def reference_answers(cases, sentences=False):
    answers = []
    for case in cases:
        try:
            answers.append(reference_answer(case, sentences))
        except Exception as error:  # the point of the exercise
            answers.append({"crashed": f"{type(error).__name__}: {error}"})
    return answers


def second_answers(cases, sentences=False):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", encoding="utf-8", delete=False) as handle:
        for case in cases:
            handle.write(json.dumps(case) + "\n")
    command = ["node", os.path.join(ROOT, "js", "conformance.mjs"), "--answer", handle.name]
    try:
        ran = subprocess.run(command + (["--sentences"] if sentences else []),
                             capture_output=True, text=True, encoding="utf-8", check=True)
    finally:
        os.unlink(handle.name)
    return [json.loads(line) for line in ran.stdout.splitlines()]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Set the two checkers against each other on damaged packets.")
    parser.add_argument("--cases", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--keep", metavar="FILE", help="write the cases the checkers disagree on to FILE")
    parser.add_argument("--sentences", action="store_true",
                        help="also compare what each checker would show a person, word for word")
    args = parser.parse_args(argv)
    if not signing.available():
        sys.exit("fuzz_checkers: " + signing.MISSING)

    cases = make_cases(args.cases, args.seed)
    ours, theirs = reference_answers(cases, args.sentences), second_answers(cases, args.sentences)
    apart = [(case, a, b) for case, a, b in zip(cases, ours, theirs) if a != b or "crashed" in a]
    well_formed = sum(1 for answer in ours if answer.get("well_formed"))
    print(f"{len(cases)} cases from seed {args.seed}: {well_formed} well formed, "
          f"{len(cases) - well_formed} malformed. The checkers differ on {len(apart)}.")
    for case, a, b in apart[:10]:
        print(f"\n{case['name']}")
        for part in sorted(set(a) | set(b)):
            if a.get(part) != b.get(part):
                print(f"  {part}\n    reference: {json.dumps(a.get(part))}\n    second:    {json.dumps(b.get(part))}")
        if "crashed" in a and a == b:
            print(f"  both crashed: {a['crashed']}")
    if args.keep and apart:
        with open(args.keep, "w", encoding="utf-8") as handle:
            for case, _, _ in apart:
                handle.write(json.dumps(case) + "\n")
        print(f"\nThe {len(apart)} cases are in {args.keep}.")
    return 1 if apart else 0


if __name__ == "__main__":
    sys.exit(main())
