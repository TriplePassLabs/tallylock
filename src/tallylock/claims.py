"""The three claim types of 0.2 step 2 (spec Part 3): pass rate, cost per finished task, human intervention rate,
their grammars, the claim set and the field comparison of 3.5."""
from __future__ import annotations

from decimal import ROUND_CEILING, Decimal
from fractions import Fraction
import hashlib
import re

from . import canonical, tally
from .imports import lock as locks


SEPARATOR = " | "
_PROFILES = "|".join(locks.PROFILES)
_N = "[0-9]{1,16}"
_TAIL = (rf"(?P<runs>{_N}) runs, (?P<completed>{_N}) completed, (?P<failed>{_N}) failed; "
         rf"via (?P<profile>{_PROFILES}); lock (?P<lock>[0-9a-f]{{8}}) \((?P<cases>{_N}) cases\); "
         rf"plan (?P<plan>[0-9a-f]{{8}}) \((?P<plan_number>{_N}) of (?P<plans>{_N}) in repo\); "
         r"ledger (?P<ledger>[0-9a-f]{8}); tallylock check")
_RATE = r"[0-9]\.[0-9]{3}"
_MONEY = r"[0-9]{1,18}\.[0-9]{6}"
_CURRENCY = "USD|USD as declared"
GRAMMARS = {
    "pass_rate": re.compile(
        rf"pass rate (?P<mean>none|{_RATE}) mean (?:± (?P<half>{_RATE}) \(95% CI\)|\(no interval\)), "
        rf"worst (?P<worst>none|{_RATE}); (?P<passed>{_N}) of (?P<slots>{_N}) case runs passed, "
        rf"(?P<errors>{_N}) errors, (?P<missing>{_N}) missing; " + _TAIL),
    "cost": re.compile(
        rf"cost per finished task (?:(?P<pbound>at least )?(?P<per>{_MONEY})|(?P<pernone>none)) "
        rf"(?P<currency>{_CURRENCY}), worst (?:(?P<wbound>at least )?(?P<worst>{_MONEY})|(?P<wnone>none|unbounded)) "
        rf"(?P<currency3>{_CURRENCY}); total (?P<tbound>at least )?(?P<total>{_MONEY}) (?P<currency2>{_CURRENCY}), "
        rf"(?P<finished>{_N}) finished of (?P<slots>{_N}) case runs, (?P<unknown>{_N}) with unknown cost; "
        rf"scope (?P<scope>task|task and eval); " + _TAIL),
    "intervention": re.compile(
        rf"human intervention rate (?P<rate>none|{_RATE}) \((?P<needed>{_N}) of (?P<slots>{_N}) case runs, "
        rf"(?P<missing>{_N}) of them missing, (?P<events>{_N}) interventions\), worst (?P<worst>none|{_RATE}); "
        rf"rule (?P<rule>[0-9a-f]{{8}}); " + _TAIL),
}
ORDER = ("classic", "pass_rate", "cost", "intervention")
_KINDS = {
    "pass_rate": {"mean": "rate", "half": "rate", "worst": "rate", "passed": "int", "slots": "int", "errors": "int",
                  "missing": "int"},
    "cost": {"pbound": "text", "per": "money", "pernone": "text", "currency": "text", "wbound": "text",
             "worst": "money", "wnone": "text", "currency3": "text", "tbound": "text", "total": "money",
             "currency2": "text", "finished": "int", "slots": "int", "unknown": "int", "scope": "text"},
    "intervention": {"rate": "rate", "needed": "int", "slots": "int", "missing": "int", "events": "int",
                     "worst": "rate", "rule": "text"},
}
_TAIL_KINDS = {"runs": "int", "completed": "int", "failed": "int", "profile": "text", "lock": "text", "cases": "int",
               "plan": "text", "plan_number": "int", "plans": "int", "ledger": "text"}
UNIT = 10**18


def group_order(kind: str) -> list[str]:
    return list(GRAMMARS[kind].groupindex)


def _norm(kind: str, value):
    """Integers as integers, rates as integer thousandths, money as integer millionths; text as text (3.5)."""
    if value is None:
        return None
    if kind == "int":
        return int(value)
    if kind in ("rate", "money"):
        return value if value == "none" else int(value.replace(".", ""))
    return value.strip()


def kind_of(segment: str, group: str) -> str:
    return _KINDS[segment].get(group) or _TAIL_KINDS[group]


def _rate(value: Fraction | None) -> str:
    return "none" if value is None else tally._display(value)


def _money(value: Fraction, *, floor: bool) -> str:
    scaled = value.numerator * 10**6 // value.denominator if floor else round(value * 10**6)
    return f"{scaled // 10**6}.{scaled % 10**6:06d}"


def units(text: str) -> int:
    """A cost decimal string as an exact integer count of 10^-18 USD."""
    return int(Fraction(Decimal(text)) * UNIT)


class Attempts:
    """The inputs of every claim: the lock, the ledger lines up to the claimed head and each completed attempt's
    case results, keyed by seq."""

    def __init__(self, lock: dict, entries: list, case_results: dict):
        self.lock, self.entries, self.results = lock, entries, case_results
        self.k = lock["set"]["case_count"]
        self.completed = [entry["seq"] for entry in entries if entry["outcome"] == "completed"]

    def tail(self, plan_id: str, plan_number: int, plans: int, ledger_head: str) -> dict:
        return {"runs": str(len(self.entries)), "completed": str(len(self.completed)),
                "failed": str(len(self.entries) - len(self.completed)), "profile": self.lock["profile"],
                "lock": locks.digest(self.lock)[:8], "cases": str(self.k), "plan": plan_id[:8],
                "plan_number": str(plan_number), "plans": str(plans), "ledger": ledger_head[:8]}

    def columns(self, name: str) -> list:
        return [self.results[seq][name] for seq in self.completed]


def pass_rate(data: Attempts) -> tuple[dict, dict]:
    """(display groups, exact values) of the pass-rate claim (3.1)."""
    verdicts = data.columns("verdict")
    rates = [Fraction(column.count("pass"), data.k) for column in verdicts]
    stats = tally.statistics(rates)
    half = None
    if stats["half_width"] is not None:
        half = tally.CONTEXT.to_sci_string(stats["half_width"].quantize(Decimal("0.001"), rounding=ROUND_CEILING,
                                                                        context=tally.CONTEXT))
    flat = [item for column in verdicts for item in column]
    shown = {"mean": _rate(stats["mean"]), "half": half, "worst": _rate(min(rates) if rates else None),
             "passed": str(flat.count("pass")), "slots": str(len(flat)), "errors": str(flat.count("error")),
             "missing": str(flat.count("missing"))}
    return shown, {"mean": stats["mean"], "worst": min(rates) if rates else None, "completed": len(rates)}


def spent(data: Attempts) -> list[tuple[int, int, int]]:
    """(cost in 10^-18 USD, cases with unknown cost, finished cases) of each completed attempt.
    Missing cases are always unknown."""
    per_attempt = []
    for seq in data.completed:
        result = data.results[seq]
        t = u = f = 0
        for verdict, value in zip(result["verdict"], result["cost"]):
            if value is None or verdict == "missing":
                u += 1
            else:
                t += units(value)
            f += verdict == "pass"
        per_attempt.append((t, u, f))
    return per_attempt


def cost(data: Attempts) -> tuple[dict, dict]:
    """(display groups, exact values) of the cost claim (3.2)."""
    per_attempt = spent(data)
    total, unknown, finished = (sum(item[index] for item in per_attempt) for index in range(3))
    slots = data.k * len(data.completed)
    per = Fraction(total, finished * UNIT) if finished else None
    if not per_attempt:
        worst, wbound, wnone = None, False, "none"
    elif any(f == 0 for _, _, f in per_attempt):
        worst, wbound, wnone = "unbounded", False, "unbounded"
    else:
        worst = max(Fraction(t, f * UNIT) for t, _, f in per_attempt)
        wbound, wnone = any(u > 0 for _, u, _ in per_attempt), None
    currency = "USD" if data.lock["cost"]["basis"] == "tool_docs" else "USD as declared"
    shown = {"pbound": "at least " if unknown and per is not None else None,
             "per": None if per is None else _money(per, floor=unknown > 0),
             "pernone": "none" if per is None else None, "currency": currency,
             "wbound": "at least " if wbound else None,
             "worst": _money(worst, floor=wbound) if isinstance(worst, Fraction) else None,
             "wnone": wnone, "currency3": currency,
             "tbound": "at least " if unknown else None, "total": _money(Fraction(total, UNIT), floor=unknown > 0),
             "currency2": currency, "finished": str(finished), "slots": str(slots), "unknown": str(unknown),
             "scope": "task" if data.lock["cost"]["scope"] == "task" else "task and eval"}
    exact = {"per": per, "per_bound": unknown > 0 and per is not None, "worst": worst, "worst_bound": wbound,
             "completed": len(data.completed)}
    return shown, exact


def intervention(data: Attempts) -> tuple[dict, dict]:
    """(display groups, exact values) of the human intervention rate (3.3)."""
    needed = missing = events = 0
    per_attempt = []
    for seq in data.completed:
        result = data.results[seq]
        n = 0
        for verdict, count in zip(result["verdict"], result["interventions"]):
            if verdict == "missing":
                missing += 1
                n += 1
            else:
                events += count
                n += count >= 1
        needed += n
        per_attempt.append(Fraction(n, data.k))
    slots = data.k * len(data.completed)
    rate = Fraction(needed, slots) if slots else None
    worst = max(per_attempt) if per_attempt else None
    shown = {"rate": _rate(rate), "needed": str(needed), "slots": str(slots), "missing": str(missing),
             "events": str(events), "worst": _rate(worst),
             "rule": canonical.digest(data.lock["interventions"])[:8]}
    return shown, {"rate": rate, "worst": worst, "completed": len(data.completed)}


def _numbers(kind: str, g: dict) -> str:
    """The first part of a segment: its numbers, without the runs, the lock and the plan they belong to."""
    if kind == "pass_rate":
        interval = f"± {g['half']} (95% CI)" if g["half"] is not None else "(no interval)"
        return (f"pass rate {g['mean']} mean {interval}, worst {g['worst']}; {g['passed']} of {g['slots']} case runs "
                f"passed, {g['errors']} errors, {g['missing']} missing")
    if kind == "cost":
        per = g["pernone"] or f"{g['pbound'] or ''}{g['per']}"
        worst = g["wnone"] or f"{g['wbound'] or ''}{g['worst']}"
        return (f"cost per finished task {per} {g['currency']}, worst {worst} {g['currency3']}; total "
                f"{g['tbound'] or ''}{g['total']} {g['currency2']}, {g['finished']} finished of {g['slots']} case runs, "
                f"{g['unknown']} with unknown cost; scope {g['scope']}")
    return (f"human intervention rate {g['rate']} ({g['needed']} of {g['slots']} case runs, {g['missing']} of them "
            f"missing, {g['events']} interventions), worst {g['worst']}; rule {g['rule']}")


def format_segment(kind: str, g: dict) -> str:
    return (f"{_numbers(kind, g)}; {g['runs']} runs, {g['completed']} completed, {g['failed']} failed; via {g['profile']}; "
            f"lock {g['lock']} ({g['cases']} cases); plan {g['plan']} ({g['plan_number']} of {g['plans']} in repo); "
            f"ledger {g['ledger']}; tallylock check")


def actual(kind: str, data: Attempts, tail: dict) -> dict:
    compute = {"pass_rate": pass_rate, "cost": cost, "intervention": intervention}[kind]
    return {**compute(data)[0], **tail}


def _kinds(lock: dict) -> list[str]:
    return ["pass_rate"] + (["cost"] if lock["cost"] is not None else []) + (
        ["intervention"] if lock["interventions"] is not None else [])


def claim_set(data: Attempts, tail: dict) -> str:
    """The set export writes for a plan with a lock: pass rate, then cost, then intervention when enabled (3.4)."""
    return SEPARATOR.join(format_segment(kind, actual(kind, data, tail)) for kind in _kinds(data.lock))


def numbers(data: Attempts) -> list[str]:
    """The numbers of that set, one text for each claim."""
    return [_numbers(kind, actual(kind, data, {})) for kind in _kinds(data.lock)]


def parse_set(text) -> list[tuple[str, dict]] | None:
    """Each segment's type and groups when every segment fully matches one grammar, in the fixed order and at most
    once each (3.4); None when the text is not a claim set."""
    if not isinstance(text, str):
        return None
    segments = []
    for part in text.split(SEPARATOR):
        if (fields := tally.claim_fields(part)) is not None:
            segments.append(("classic", fields))
            continue
        for kind, grammar in GRAMMARS.items():
            match = grammar.fullmatch(part)
            if match is not None:
                segments.append((kind, match.groupdict()))
                break
        else:
            return None
    positions = [ORDER.index(kind) for kind, _ in segments]
    if positions != sorted(set(positions)):
        return None
    return segments


def compare(kind: str, claimed: dict, expected: dict, *, plans: bool = False) -> list[dict]:
    """The fields that differ, in the order of the grammar's groups; plans only when asked (repository check)."""
    reasons = []
    for group in group_order(kind):
        if group == "plans" and not plans:
            continue
        kind_name = kind_of(kind, group)
        left, right = _norm(kind_name, claimed.get(group)), _norm(kind_name, expected.get(group))
        if left != right:
            reasons.append({"field": group, "claimed": _shown(claimed.get(group)), "actual": _shown(expected.get(group))})
    return reasons


def _shown(value) -> str:
    return "none" if value is None else str(value).strip()


def ledger_head(line: bytes) -> str:
    return hashlib.sha256(line).hexdigest()


def enabled(kind: str, lock: dict) -> str | None:
    """The field that names a claim type the lock does not enable, or None."""
    if kind == "cost" and lock["cost"] is None:
        return "currency"
    if kind == "intervention" and lock["interventions"] is None:
        return "rule"
    return None


def repo_attempts(repo, plan_id: str, entries: list):
    """The import row and claim inputs of one directory plan, from its verified ledger lines and receipts."""
    from pathlib import Path
    from . import importrow, ledger
    from .filesystem import Directory
    manifest = ledger.load_plan(repo, plan_id)
    results, artifacts = [], []
    for entry in entries:
        receipt = Path(repo)/".tallylock"/"plans"/plan_id/"attempts"/entry["attempt_id"]
        result = canonical.loads((receipt/"result.json").read_bytes())
        data = None
        if result["score"] is not None:
            with Directory(receipt) as directory:
                data = directory.read(f"artifacts/{result['score']['path']}", importrow.MAX_BYTES + 1)
        results.append(result)
        artifacts.append(data)
    row = importrow.check(manifest, entries, results, artifacts)
    lock = manifest["metadata"]["tallylock_plan"].get("lock")
    data = Attempts(lock, entries, row["case_results"]) if row["state"] == "consistent" else None
    return manifest, row, data


def check_set(repo, text: str, *, bundle: bool = False) -> dict:
    """tallylock check for a claim set: every segment against the repository (3.5).

    As in tally.check_claim, a bundle holds one plan, so with bundle=True the claimed plan count is not checked."""
    from . import ledger
    from .errors import TallyLockError
    segments = parse_set(text)
    if segments is None:
        raise TallyLockError("this is not a TallyLock claim line or claim set", code=2)
    plans = ledger.list_plans(repo)
    numbers = {plan: ledger.load_plan(repo, plan)["metadata"]["tallylock_plan"]["plan_number"] for plan in plans}
    out, reasons, first = [], [], None
    for number, (kind, claimed) in enumerate(segments, 1):
        if kind == "classic":
            verdict = tally.check_claim(repo, text.split(SEPARATOR)[number - 1], bundle=bundle)
            found = verdict["reasons"]
            state = verdict["verdict"]
            where = (verdict["plan_id"], verdict["seq"])
        else:
            state, found, where = _check_segment(repo, kind, claimed, plans, numbers, bundle)
        first = first or where
        out.append({"segment": number, "type": kind, "verdict": state, "reasons": found})
        reasons.extend({"segment": number, **item} for item in found)
    states = {item["verdict"] for item in out}
    verdict = "match" if states == {"match"} else "not_found" if "not_found" in states else "mismatch"
    return {"format": "tallylock.claim-check.v1", "verdict": verdict, "reasons": reasons,
            "plan_id": first[0] if first else None, "seq": first[1] if first else None, "segments": out}


def _check_segment(repo, kind, claimed, plans, numbers, bundle):
    from . import ledger
    matches = [plan for plan in plans if plan.startswith(claimed["plan"])]
    if len(matches) != 1:
        return "not_found", [{"field": "plan", "claimed": claimed["plan"],
                              "actual": "ambiguous" if matches else "none"}], (None, None)
    plan_id = matches[0]
    try:
        checked = ledger.verify_ledger(repo, plan_id)
    except ledger.LedgerError as error:
        return "mismatch", [{"field": "ledger", "claimed": "valid", "actual": error.kind,
                                     "detail": error.message}], (plan_id, None)
    lines = [canonical.dumps(entry) for entry in checked["ledger"]]
    heads = [seq for seq, line in enumerate(lines, 1) if ledger_head(line).startswith(claimed["ledger"])]
    if len(heads) != 1:
        return "not_found", [{"field": "ledger", "claimed": claimed["ledger"],
                              "actual": "ambiguous" if heads else "none"}], (plan_id, None)
    seq = heads[0]
    manifest, row, data = repo_attempts(repo, plan_id, checked["ledger"][:seq])
    lock = manifest["metadata"]["tallylock_plan"].get("lock")
    if lock is None:
        return "mismatch", [{"field": "lock", "claimed": claimed["lock"], "actual": "none"}], (plan_id, seq)
    if (field := enabled(kind, lock)) is not None:
        return "mismatch", [{"field": field, "claimed": _shown(claimed.get(field)), "actual": "none"}], (plan_id, seq)
    if data is None:
        return "mismatch", [{"field": "import", "claimed": "consistent", "actual": row["reason"]}], (plan_id, seq)
    tail = data.tail(plan_id, numbers[plan_id], len(plans), ledger_head(lines[seq - 1]))
    found = compare(kind, claimed, actual(kind, data, tail))
    earlier = sum(1 for value in numbers.values() if value <= int(claimed["plans"]))
    if earlier != int(claimed["plans"]) and not bundle:
        found.append({"field": "plans", "claimed": claimed["plans"], "actual": str(earlier)})
    return ("mismatch" if found else "match"), found, (plan_id, seq)
