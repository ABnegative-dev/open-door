"""One paragraph that tells a registry officer what a packet says. It repeats; it does not check."""

from .packet import AGENT_MODE, ANSWERABLE, ASSERTION_TYPES, PREPARED_BY, money
from .text import visible

_TYPE_WORDS = {
    "fact": ("fact", "facts"), "date": ("date", "dates"), "amount": ("amount", "amounts"),
    "legal_ground": ("legal ground", "legal grounds"),
    "procedural": ("procedural statement", "procedural statements"),
}


def _count(number, one, many):
    return f"{number} {one if number == 1 else many}"


def mandate_sentences(packet):
    mandate = packet.get("mandate")
    if mandate is None:
        if packet["prepared_by"]["mode"] == AGENT_MODE:
            return ["It carries no mandate saying what the agent was authorised to do."]
        return []
    agent, scope, settle = mandate["agent"], mandate["scope"], mandate["may_settle"]
    first = (
        f"It carries a mandate from {mandate['principal']} to {agent['name']} "
        f"(run by {agent['operator']}), in force from {mandate['issued']} to "
        f"{mandate['expires']}, to claim against {scope['respondent']} before "
        f"{', '.join(scope['forums'])} in this matter: {scope['matter'].rstrip('.')}."
    )
    second = []
    ceiling = scope.get("ceiling")
    if ceiling:
        limit = money(ceiling["amount"], ceiling.get("currency"))
        second.append(f"The agent may claim no more than {limit}")
    if not settle["allowed"]:
        second.append("it may not settle" if second else "The agent may not settle")
    else:
        can = "it may settle" if second else "The agent may settle"
        if "floor" in settle:
            floor = settle["floor"]
            can += f" for not less than {money(floor['amount'], floor.get('currency'))}"
        can += (" and may release other claims" if settle.get("may_release_other_claims")
                else " but may not release or close any other claim")
        second.append(can)
    who = mandate["answerable"]
    answers = who["name"] if who["who"] == "named_person" else ANSWERABLE[who["who"]]
    second.append(f"if the packet is wrong, {answers} answers for it")
    return [first, "; ".join(second) + "."]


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
    sentences += mandate_sentences(packet)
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
    declared = packet.get("checks_declared") or []
    if declared:
        sentences.append(
            f"The filer's side declares {_count(len(declared), 'check', 'checks')} run before "
            "filing; these are declarations, not findings."
        )
    sentences.append(
        "This paragraph repeats what the packet says and checks nothing; "
        "run `validate` to see whether its pointers lead anywhere."
    )
    return visible(" ".join(sentences)) + "\n"
