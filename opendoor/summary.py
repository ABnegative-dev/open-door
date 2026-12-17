"""One paragraph that tells a registry officer what a packet says. It repeats; it does not check."""

from .packet import ASSERTION_TYPES, PREPARED_BY

_TYPE_WORDS = {
    "fact": ("fact", "facts"), "date": ("date", "dates"), "amount": ("amount", "amounts"),
    "legal_ground": ("legal ground", "legal grounds"),
    "procedural": ("procedural statement", "procedural statements"),
}


def _count(number, one, many):
    return f"{number} {one if number == 1 else many}"


def summarise(packet):
    forum, filer = packet["forum"], packet["filer"]
    prepared, review = packet["prepared_by"], packet["human_review"]
    sentences = [
        f"This is a {forum['case_type'].replace('_', ' ')} for {forum['id']}, filed for "
        f"{filer['id']} ({filer['jurisdiction']})."
    ]
    how = f"It was prepared by {PREPARED_BY[prepared['mode']]}"
    if prepared.get("tool"):
        how += f" (tool named: {prepared['tool']})"
    if review["reviewed"]:
        how += ", and the filer states that they have read it"
        if review.get("statement"):
            how += f": \"{review['statement']}\""
    else:
        how += ", and no human review is recorded"
    sentences.append(how + ".")
    relief = packet["relief_sought"]
    if relief:
        asked = " ".join(f"({i}) {r.rstrip('.')}." for i, r in enumerate(relief, start=1))
        sentences.append(f"It asks for {_count(len(relief), 'thing', 'things')}: {asked}")
    else:
        sentences.append("It does not say what is asked for.")
    assertions = packet["assertions"]
    kinds = [
        _count(n, *_TYPE_WORDS[t]) for t in ASSERTION_TYPES
        for n in [sum(1 for a in assertions if a["type"] == t)] if n
    ]
    pointers = sum(len(a.get("evidence") or []) for a in assertions)
    documents = packet["documents"]
    sentences.append(
        f"It makes {_count(len(assertions), 'assertion', 'assertions')}"
        + (f" ({', '.join(kinds)})" if kinds else "")
        + f" with {_count(pointers, 'pointer', 'pointers')} into "
        f"{_count(len(documents), 'document', 'documents')} "
        f"({_count(sum(d['page_count'] for d in documents), 'page', 'pages')} in all)."
    )
    claims = packet.get("checklist_claims") or []
    if claims:
        items = ", ".join(str(c["item"]) for c in claims)
        sentences.append(
            f"The filer has answered {_count(len(claims), 'item', 'items')} of the forum's "
            f"checklist ({items}); these are the filer's own answers, not findings."
        )
    sentences.append(
        "This paragraph repeats what the packet says and checks nothing; "
        "run `validate` to see whether its pointers lead anywhere."
    )
    return " ".join(sentences) + "\n"
