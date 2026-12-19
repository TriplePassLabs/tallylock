"""tallylock gate (0.2 step 3, Part 5): the release policy around the unchanged Part 4 comparison.

gate reads files only: it runs no git, no network and no eval. Whatever needs git or GitHub is decided by the
caller (the action) and passed in as arguments, and the report shows it as declared.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import hashlib
from pathlib import Path
import re

from . import __version__, claimcompare, claims, ledgerstore, receipt
from .errors import TallyLockError
from .imports import lock as locks


FORMAT = "tallylock.release-gate.v1"
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
CLAIMS = ("pass_rate", "cost", "interventions")
_TOLERANCE = {"pass_rate": "pass_rate", "cost": "cost_per_finished_task", "interventions": "intervention_rate"}
_KIND = {"pass_rate": "pass_rate", "cost": "cost", "interventions": "intervention"}
CONTEXT_KEYS = ("repository", "ref", "sha", "run_id", "run_attempt", "run_url", "event", "baseline_tag",
                "baseline_immutable", "ledger_store", "anchor_tag")
_RELEASE_KEYS = {"tag", "draft", "prerelease", "ancestor", "has_asset"}
# Release tags are named in reason sentences (B-1a), so only plain tag characters are accepted.
TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+/-]{0,127}\Z")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,31}\Z")
COMMIT = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?\Z")
_HEX = re.compile(r"[0-9a-f]{64}\Z")
SUMMARY_LIMIT = 900 * 1024
_ESCAPE = re.compile("[\x00-\x1f\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]")
_MARKDOWN = re.compile(r"([\\`*_\[\]()<>|!#~])")


@dataclass
class Options:
    """Every option of 5.1 with the action's defaults."""
    name: str = "release"
    baseline: str = "none"  # file, releases or not_requested: which of the three inputs was given
    candidate_commit: str | None = None
    baseline_commit: str | None = None
    baseline_ancestor: bool = False
    require_immutable_baseline: bool = False
    anchor_commit: str | None = None
    anchor_ancestor: bool = False
    on_earlier_blocked: str = "warn"
    allow_unknown: tuple = ()
    on_lock_change: str = "block"
    on_tolerance_widen: str = "block"
    max_failed_runs: int = 0
    on_identical: str = "warn"
    on_no_baseline: str = "first-only"
    require_timestamp: bool = True
    allow_dirty: bool = False
    record_only: bool = False
    store: bool = False
    earlier_plans: bool = False
    anchor: bool = False

    def policy(self) -> dict:
        return {"mode": "record" if self.record_only else "gate", "name": self.name, "baseline": self.baseline,
                "candidate_commit": self.candidate_commit, "baseline_commit": self.baseline_commit,
                "baseline_ancestor": self.baseline_ancestor,
                "require_immutable_baseline": self.require_immutable_baseline, "anchor": self.anchor,
                "anchor_commit": self.anchor_commit, "anchor_ancestor": self.anchor_ancestor, "store": self.store,
                "earlier_plans": self.earlier_plans, "on_earlier_blocked": self.on_earlier_blocked,
                "allow_unknown": [name for name in CLAIMS if name in self.allow_unknown],
                "on_lock_change": self.on_lock_change, "on_tolerance_widen": self.on_tolerance_widen,
                "max_failed_runs": self.max_failed_runs, "on_identical": self.on_identical,
                "on_no_baseline": self.on_no_baseline, "require_timestamp": self.require_timestamp,
                "allow_dirty": self.allow_dirty, "record_only": self.record_only}


def _invalid(message: str) -> TallyLockError:
    return TallyLockError(message, code=2)


# Input files: each is a closed shape, refused with exit 2 otherwise.

def parse_releases(value) -> list[dict]:
    """The closed release list of B-1: [{tag, draft, prerelease, ancestor, has_asset}], newest first."""
    if not isinstance(value, list) or len(value) > 10000:
        raise _invalid("--releases must be a JSON array of release objects")
    for item in value:
        if not (isinstance(item, dict) and set(item) == _RELEASE_KEYS and isinstance(item["tag"], str)
                and TAG.fullmatch(item["tag"])
                and all(isinstance(item[key], bool) for key in _RELEASE_KEYS - {"tag"})):
            raise _invalid("each --releases entry must be {tag, draft, prerelease, ancestor, has_asset} with a "
                           "plain tag and true or false values")
    return value


def parse_context(value) -> dict:
    """The declared --context object (R-T2): known keys only, each a string of at most 1024 characters or null."""
    if not isinstance(value, dict) or not set(value) <= set(CONTEXT_KEYS) or not all(
            item is None or isinstance(item, str) and len(item) <= 1024 for item in value.values()):
        raise _invalid("--context must be a JSON object of " + ", ".join(CONTEXT_KEYS) + ", each a string or null")
    return value


def parse_earlier(value) -> list[dict]:
    """The closed list [{plan_id, head}] of 6.1 step 6."""
    if not isinstance(value, list) or len(value) > 10000 or not all(
            isinstance(item, dict) and set(item) == {"plan_id", "head"} and isinstance(item["plan_id"], str)
            and _HEX.fullmatch(item["plan_id"]) and isinstance(item["head"], str) and COMMIT.fullmatch(item["head"])
            for item in value):
        raise _invalid("--earlier-plans must be a JSON array of {plan_id, head}")
    return value


# One receipt file, read the way G-1 and G-9 read it.

class _Side:
    def __init__(self, data: bytes, roots=None) -> None:
        self.data = data
        self.sha256 = hashlib.sha256(data).hexdigest()
        self.report = receipt.verify_data(data, check_proofs=True, roots=roots)
        self.state = receipt._inspect(data)[1] if self.report["integrity"] == "intact" else None
        info = self.state["manifest"]["metadata"]["tallylock_plan"] if self.state else None
        self.info = info
        self.lock = info.get("lock") if info else None
        self.attempts = None
        if self.state is not None and self.lock is not None and self.report["import"]["state"] == "consistent":
            self.attempts = claims.Attempts(self.lock, self.state["entries"], self.state["import"]["case_results"])

    def problem(self) -> str | None:
        """G-1: integrity intact, no proof mismatch, claim row match and, with a lock, import row consistent."""
        report = self.report
        if report["integrity"] == "unsupported":
            return "unsupported"
        if report["integrity"] != "intact" or "proof_mismatch" in report or self.state is None:
            return "not_valid"
        if report["claim"]["state"] != "match":
            return "not_valid"
        if self.lock is not None and report["import"]["state"] != "consistent":
            return "not_valid"
        return None

    @property
    def head(self) -> str | None:
        """The plan head when it is a commit ID; any other value is never shown (5.4, G-S2)."""
        value = self.info.get("head") if self.info else None
        return value if isinstance(value, str) and COMMIT.fullmatch(value) else None

    def counts(self) -> dict:
        entries = self.state["entries"]
        completed = (len(self.attempts.completed) if self.attempts is not None
                     else sum(entry["outcome"] == "completed" for entry in entries))
        return {"runs": len(entries), "completed": completed, "failed": len(entries) - completed}

    def facts(self) -> dict:
        out = {"file_sha256": self.sha256, "plan_id": None, "head": None, "diff_clean": None, "lock8": None,
               "set_name": None, "ledger8": None, "runs": None, "completed": None, "failed": None,
               "time": self.report["time"]["state"], "claim_set": None}
        if self.state is None:
            return out
        doc = self.state["doc"]
        out.update(plan_id=doc["plan_id"], head=self.head,
                   diff_clean=self.info.get("diff_sha256") == EMPTY_SHA256,
                   ledger8=hashlib.sha256(doc["ledger"][-1].encode("utf-8")).hexdigest()[:8],
                   claim_set=doc["claim"], **self.counts())
        if isinstance(self.lock, dict) and locks.lock_problem(self.lock) is None:
            out.update(lock8=locks.digest(self.lock)[:8], set_name=self.lock["set"]["name"])
        return out

    def numbers(self) -> dict:
        """Headline and worst of each enabled claim in the claim-line spellings (G-S3)."""
        if self.attempts is None:
            return {}
        shown = claims.pass_rate(self.attempts)[0]
        out = {"pass_rate": (shown["mean"] or "none", shown["worst"] or "none")}
        if self.lock["cost"] is not None:
            shown = claims.cost(self.attempts)[0]
            out["cost"] = (shown["pernone"] or f"{shown['pbound'] or ''}{shown['per']}",
                           shown["wnone"] or f"{shown['wbound'] or ''}{shown['worst']}")
        if self.lock["interventions"] is not None:
            shown = claims.intervention(self.attempts)[0]
            out["interventions"] = (shown["rate"] or "none", shown["worst"] or "none")
        return out

    def completed_results(self) -> list[tuple[int, dict]]:
        if self.attempts is None:
            return []
        return [(seq, self.attempts.results[seq]) for seq in self.attempts.completed]


def _enabled(name: str, lock) -> bool:
    return isinstance(lock, dict) and claims.enabled(_KIND[name], lock) is None


def _states(compare: dict | None, lock) -> dict:
    out = {}
    for name in CLAIMS:
        if isinstance(lock, dict) and not _enabled(name, lock):
            out[name] = "disabled"
        elif compare is None:
            out[name] = "not_compared"
        else:
            out[name] = compare[name]["state"] if name in compare else "disabled"
    return out


# Reason sentences: fixed English with numbers filled in, never text from a file (5.4).

def _short(head: str | None) -> str:
    """A plan head for a sentence: its first 8 hex, or a fixed phrase when it is not a commit ID."""
    return head[:8] if head is not None else "(not a commit ID)"


def _detail(code: str, values: dict) -> str:
    base = code[len("anchor_"):] if code.startswith("anchor_") and code != "anchor_wrong_commit" else code
    side = "anchor" if code.startswith("anchor_") else "baseline"
    claim = values.get("claim")
    title = {"pass_rate": "pass rate", "cost": "cost per finished task",
             "interventions": "human intervention rate"}.get(claim, "")
    sentences = {
        "candidate_not_valid": "The candidate receipt file is not valid: its integrity, proofs, claim or import "
                               "row failed the check, so nothing was compared.",
        "candidate_unsupported": "The candidate receipt file uses a form this TallyLock version cannot check.",
        "candidate_wrong_commit": "The candidate plan was recorded at commit {head8}, not at the release commit "
                                  "{commit8}.",
        "candidate_dirty": "The candidate plan was recorded with uncommitted changes to tracked files.",
        "no_timestamp": "The candidate's newest ledger head has no checked RFC 3161 timestamp (time row: {time}).",
        "too_many_failed_runs": "The candidate plan holds {failed} failed attempts; at most {limit} are allowed.",
        "candidate_no_lock": "The candidate plan has no lock, so there is no rule for worse. Use record mode for it.",
        "no_baseline": "{no_baseline_text}",
        "baseline_not_valid": "The {side} receipt file is not valid: its integrity, proofs, claim or import row "
                              "failed the check, so nothing was compared with it.",
        "baseline_unsupported": "The {side} receipt file uses a form this TallyLock version cannot check. Raise "
                                "tallylock-version.",
        "baseline_no_lock": "The {side} receipt file has no lock or no consistent import row, so it cannot be "
                            "compared.",
        "baseline_wrong_commit": "The baseline plan was recorded at commit {head8}, not at the baseline release "
                                 "commit {commit8}.",
        "anchor_wrong_commit": "The anchor plan was not shown to be recorded at the anchor release commit, or that "
                               "commit was not shown to be an ancestor of the candidate commit, so the anchor was "
                               "not compared.",
        "same_plan": "The {side} and the candidate are the same plan {plan8}: the plan is compared with its own "
                     "longer ledger.",
        "baseline_mutable": "The baseline release is not immutable, so its receipt could have been replaced.",
        "compare_disagrees": "The comparison found the files {reason} after both passed their own checks.",
        "lock_changed": "The candidate's lock {cand8} differs from the {side}'s lock {base8}, so no claim was "
                        "compared.",
        "tolerance_widened": "The candidate's {title} tolerance {cand} is wider than the {side}'s {base}.",
        "tolerance_narrowed": "The candidate's {title} tolerance {cand} is narrower than the {side}'s {base}.",
        "replayed_baseline_export": "Candidate attempt {seq} imported the same primary export, byte for byte, as "
                                    "{side} attempt {other}.",
        "identical_to_baseline": "{count} candidate attempts have the same verdict, cost and intervention columns "
                                 "as a {side} attempt.",
        "identical_case_results": "{count} candidate attempts have the same case results as an earlier attempt of "
                                  "the candidate plan.",
        "claim_worse": "The {title} is worse than the {side}'s, beyond the {side}'s tolerance.",
        "claim_unknown": "The {title} could not be compared with the {side}'s, so it is unknown.",
        "earlier_plans_blocked": "{blocked} of {count} earlier plans since the baseline were blocked.",
    }
    text = sentences[base]
    if base == "baseline_not_valid" and values.get("forked"):
        text = ("The {side}'s ledger is not an earlier copy of the candidate's ledger for the same plan, so nothing "
                "was compared with it.")
    if base == "baseline_mutable" and not values.get("stated"):
        text = "The baseline release was not shown to be immutable, so its receipt could have been replaced."
    if base == "identical_to_baseline" and values.get("count") == 1:
        text = "1 candidate attempt has the same verdict, cost and intervention columns as a {side} attempt."
    if base == "identical_case_results" and values.get("count") == 1:
        text = "1 candidate attempt has the same case results as an earlier attempt of the candidate plan."
    if base == "earlier_plans_blocked" and values.get("count") == 1:
        text = "{blocked} of 1 earlier plan since the baseline was blocked."
    return text.format(side=side, title=title, **{key: value for key, value in values.items()
                                                  if key not in ("claim", "forked", "stated")})


class _Reasons:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, code: str, severity: str, claim: str | None = None, **values) -> None:
        self.items.append({"code": code, "severity": severity, "claim": claim,
                           "detail": _detail(code, {"claim": claim, **values})})

    def blocked(self) -> bool:
        return any(item["severity"] == "block" for item in self.items)


# B-1a and G-18 read gate reports stored beside each plan under gates/.

def stored_reports(store: Path, name: str) -> list[dict]:
    """Every stored gate report for this gate's name: plan, run ID, attempt and verdict, oldest first."""
    found = []
    plans = Path(store)/".tallylock"/"plans"
    for plan in sorted(plans.iterdir()) if plans.is_dir() else ():
        gates = plan/"gates"
        if not _HEX.fullmatch(plan.name) or not gates.is_dir() or gates.is_symlink():
            continue
        for path in sorted(gates.iterdir()):
            match = ledgerstore.GATE_NAME.fullmatch(path.name)
            if match is None or match.group(3) != name:
                continue
            value = (ledgerstore.gate_report(path.read_bytes())
                     if path.is_file() and not path.is_symlink() else None)
            if value is None:
                raise TallyLockError(f"the stored gate report {path.name} of plan {plan.name[:8]} cannot be read",
                                     code=5)
            found.append({"plan_id": plan.name, "run_id": int(match.group(1)), "run_attempt": int(match.group(2)),
                          "verdict": value["verdict"]})
    return sorted(found, key=lambda item: (item["run_id"], item["run_attempt"], item["plan_id"]))


def _no_baseline(options: Options, releases, reports) -> tuple[str, dict, str]:
    """G-8: the value, the report object and its sentence."""
    if options.baseline == "not_requested":
        return "not_requested", {"value": "not_requested", "releases": None, "stored_passing_reports": []}, (
            "No baseline was requested (baseline: none), so no claim was compared.")
    releases = releases or []
    with_asset = [item["tag"] for item in releases if item["has_asset"]]
    passing = [item for item in reports if item["verdict"] == "pass"]
    expected = next((item["tag"] for item in releases if not item["draft"] and not item["prerelease"]
                     and item["ancestor"]), None)
    obj = {"value": "first_adoption", "releases": releases,
           "stored_passing_reports": [{"plan8": item["plan_id"][:8], "run_id": item["run_id"],
                                       "run_attempt": item["run_attempt"]} for item in passing],
           "expected_release": expected}
    wanted = f"release {expected}" if expected else "no release found"
    if with_asset:
        obj["value"] = "not_found"
        return "not_found", obj, (f"No baseline was found, but release {with_asset[0]} carries a receipt file for this "
                                  f"gate, so this is not a first adoption. Expected a baseline on: {wanted}.")
    if passing:
        item = passing[-1]
        obj["value"] = "not_found"
        return "not_found", obj, (f"No baseline was found, but the ledger store holds a passing gate report for this "
                                  f"gate (plan {item['plan_id'][:8]}, run {item['run_id']} attempt "
                                  f"{item['run_attempt']}), so this is not a first adoption. Expected a baseline "
                                  f"on: {wanted}.")
    return "first_adoption", obj, ("No release of any kind carries a receipt file for this gate and the ledger store "
                                   "holds no passing gate report for it, so this is a first adoption. No claim was "
                                   "compared.")


_NO_BASELINE = {"block": {"not_requested": "warn", "first_adoption": "block", "not_found": "block"},
                "first-only": {"not_requested": "warn", "first_adoption": "warn", "not_found": "block"},
                "pass": {"not_requested": "warn", "first_adoption": "warn", "not_found": "warn"}}


def _against(cand: _Side, other: _Side, options: Options, reasons: _Reasons | None, *, prefix: str = "",
             commit: str | None = None, mutable: str | None = None) -> dict:
    """G-9 to G-16 against one baseline (or, with prefix anchor_, the anchor). reasons None adds nothing (G-18)."""
    def add(code, severity, claim=None, **values):
        if reasons is not None:
            reasons.add(prefix + code if code != "wrong_commit_anchor" else "anchor_wrong_commit", severity, claim,
                        **values)

    out = {"facts": other.facts(), "compare": None, "claims": _states(None, cand.lock), "stopped": False,
           "tolerance": None, "identical_to_baseline": [], "lock_differs": False, "valid": False, "bound": True}
    # G-9
    problem = other.problem()
    if problem is not None or other.lock is None:
        add({"unsupported": "baseline_unsupported", "not_valid": "baseline_not_valid"}.get(problem,
                                                                                         "baseline_no_lock"), "block")
        out["stopped"] = True
        return out
    # Build note 1: the same plan on both sides must be an earlier copy of the candidate's ledger.
    own = other.state["doc"]["plan_id"] == cand.state["doc"]["plan_id"]
    if own:
        lines, earlier = cand.state["doc"]["ledger"], other.state["doc"]["ledger"]
        if [item.encode("utf-8") for item in lines[:len(earlier)]] != [item.encode("utf-8") for item in earlier]:
            add("baseline_not_valid", "block", forked=True)
            out["stopped"] = True
            return out
    out["valid"] = True
    # G-10
    if commit is not None and other.head != commit:
        if prefix:
            add("wrong_commit_anchor", "block")
            out["stopped"] = True
            return out
        out["bound"] = False
        add("baseline_wrong_commit", "block", head8=_short(other.head), commit8=commit[:8])
    if own:
        add("same_plan", "warn", plan8=cand.state["doc"]["plan_id"][:8])
    if mutable:
        add("baseline_mutable", "block" if options.require_immutable_baseline else "warn", stated=mutable == "stated")
    # G-11
    compare = claimcompare.compare(other.data, cand.data)
    out["compare"] = compare
    if compare["reason"] in ("not_valid", "no_lock"):
        add("compare_disagrees", "block", reason="not valid" if compare["reason"] == "not_valid" else "without a lock")
        out["claims"] = _states(compare, cand.lock)
        out["stopped"] = True
        return out
    # G-12
    if compare["reason"] == "different_lock":
        out["lock_differs"] = True
        add("lock_changed", "warn" if options.on_lock_change == "accept" else "block",
            cand8=locks.digest(cand.lock)[:8], base8=locks.digest(other.lock)[:8])
        out["stopped"] = True
        return out
    # G-13
    tolerance = {"baseline": dict(other.lock["tolerance"]), "candidate": dict(cand.lock["tolerance"]),
                 "widened": [], "narrowed": []}
    for name in CLAIMS:
        key = _TOLERANCE[name]
        base, new = Decimal(other.lock["tolerance"][key]), Decimal(cand.lock["tolerance"][key])
        if new > base:
            tolerance["widened"].append(name)
            add("tolerance_widened", "warn" if options.on_tolerance_widen == "accept" else "block", name,
                cand=cand.lock["tolerance"][key], base=other.lock["tolerance"][key])
        elif new < base:
            tolerance["narrowed"].append(name)
            add("tolerance_narrowed", "note", name, cand=cand.lock["tolerance"][key],
                base=other.lock["tolerance"][key])
    out["tolerance"] = tolerance
    # G-14. With the same plan on both sides (same_plan), attempt k is one attempt, not a replay of itself.
    first = {}
    for seq, value in other.completed_results():
        first.setdefault(value["source"]["files"][0]["sha256"], []).append(seq)
    for seq, value in cand.completed_results():
        hits = [item for item in first.get(value["source"]["files"][0]["sha256"], []) if not (own and item == seq)]
        if hits:
            add("replayed_baseline_export", "block", seq=seq, other=hits[0])
    # G-15
    columns = [(seq, (value["verdict"], value["cost"], value["interventions"]))
               for seq, value in other.completed_results()]
    same = []
    for seq, value in cand.completed_results():
        match = next((other_seq for other_seq, other_value in columns
                      if other_value == (value["verdict"], value["cost"], value["interventions"])
                      and not (own and other_seq == seq)), None)
        if match is not None:
            same.append({"seq": seq, "same_as": {"side": prefix.rstrip("_") or "baseline", "seq": match}})
    out["identical_to_baseline"] = same
    if same:
        add("identical_to_baseline", "block" if options.on_identical == "block" else "warn", count=len(same))
    # The candidate report's own identical attempts are carried over (once, in the baseline comparison).
    if not prefix and cand.report["identical_case_results"]:
        add("identical_case_results", "block" if options.on_identical == "block" else "warn",
            count=len(cand.report["identical_case_results"]))
    # G-16
    out["claims"] = _states(compare, cand.lock)
    for name in CLAIMS:
        state = out["claims"][name]
        if state == "worse":
            add("claim_worse", "block", name)
        elif state == "unknown":
            add("claim_unknown", "warn" if name in options.allow_unknown else "block", name)
    return out


def _trust(verdict: str, compared: bool, options: Options, context: dict | None, cand: _Side,
           baseline: _Side | None, checks: dict | None = None) -> list[str]:
    if compared and verdict == "pass":
        first = ("This check compared the claims in two receipt files under the locked rules: none of the gated "
                 "claims of this release's recorded runs was worse than the baseline's, by the baseline's tolerance.")
    elif verdict == "blocked":
        first = ("This check compared the claims in two receipt files under the locked rules: at least one gated "
                 "claim was worse than the baseline's, could not be compared, or the check did not complete.")
    else:
        first = "This check did not compare claims with a baseline, so it does not say whether any claim got worse."
    out = [first, "It used only the runs recorded in these files. It does not show that the runs were honest, that "
                  "the eval tool's numbers are true, or that no other runs happened."]
    if baseline is not None:
        checks = checks or {"valid": False, "bound": False}
        failed = "It did not pass its own check, so this check blocked and compared nothing with it."
        if options.baseline_ancestor or options.baseline_commit is None:
            lead = "The baseline is a receipt file chosen by the team and committed in the repository."
            body = ("TallyLock checked that it is intact. It cannot know whether that baseline was a fair one."
                    if checks["valid"] else failed)
        else:
            tag = (context or {}).get("baseline_tag")
            tag = tag if tag is None or len(tag) <= 200 else tag[:197] + "..."
            named = f"release {tag}" if tag else "the baseline release"
            lead = f"The baseline is the receipt attached to {named}."
            if not checks["valid"]:
                body = failed
            elif not checks["bound"]:
                body = ("TallyLock checked that it is intact, but it does not name that release's commit as its plan "
                        "head, so this check blocked.")
            else:
                body = ("TallyLock checked that it is intact and that it names that release's commit as its plan "
                        "head. It cannot know whether that baseline was a fair one.")
        out.append(f"{lead} {body}")
    if cand.report.get("trust"):
        out.extend(cand.report["trust"])
    return out


def evaluate(candidate: bytes, options: Options, *, baseline: bytes | None = None, releases: list | None = None,
             anchor: bytes | None = None, store: Path | None = None, earlier: list | None = None,
             context: dict | None = None, roots=None, figures: dict | None = None) -> dict:
    """Run G-1 to G-18 in order and return the tallylock.release-gate.v1 report. figures, when given, receives
    each side's headline and worst values for the summary table."""
    reasons = _Reasons()
    cand = _Side(candidate, roots)
    if figures is not None:
        figures["candidate"] = cand.numbers()
    report = {"format": FORMAT, "code": 0, "verdict": "pass", "reasons": reasons.items,
              "tallylock_version": __version__, "policy": options.policy(), "candidate": cand.facts(),
              "baseline": None, "compare": None, "anchor": None,
              "earlier_plans": {"count": 0, "blocked": 0, "plans": []}, "store_tip": None,
              "claims": _states(None, cand.lock), "tolerance": {"baseline": None, "candidate": None, "widened": [],
                                                                "narrowed": []},
              "identical_to_baseline": [], "identical_case_results": [], "context": context, "no_baseline": None,
              "trust": []}
    base_side = None
    compared = False
    checks = None

    def finish():
        blocked = reasons.blocked()
        report["verdict"] = "blocked" if blocked else "recorded" if options.record_only else "pass"
        report["code"] = 3 if blocked else 0
        report["trust"] = _trust(report["verdict"], compared, options, context, cand, base_side, checks)
        return report

    # G-1
    problem = cand.problem()
    if problem is not None:
        reasons.add(f"candidate_{problem}", "block")
        return finish()
    if cand.lock is not None:
        report["tolerance"]["candidate"] = dict(cand.lock["tolerance"])
    soft = "warn" if options.record_only else "block"
    # G-2
    if options.candidate_commit is not None and cand.head != options.candidate_commit:
        reasons.add("candidate_wrong_commit", soft, head8=_short(cand.head), commit8=options.candidate_commit[:8])
    # G-3
    if cand.info.get("diff_sha256") != EMPTY_SHA256:
        reasons.add("candidate_dirty", "warn" if options.allow_dirty or options.record_only else "block")
    # G-4
    if options.require_timestamp and cand.report["time"]["state"] != "checked":
        reasons.add("no_timestamp", soft, time=cand.report["time"]["state"])
    # G-5
    counts = cand.counts()
    if counts["failed"] > options.max_failed_runs:
        reasons.add("too_many_failed_runs", soft, failed=counts["failed"], limit=options.max_failed_runs)
    report["identical_case_results"] = [{"seq": item["seq"], "same_as": {"side": "candidate", "seq": item["same_as"]}}
                                        for item in cand.report["identical_case_results"]]
    # G-6
    if options.record_only:
        return finish()
    # G-7
    if cand.lock is None:
        reasons.add("candidate_no_lock", "block")
        return finish()
    # G-8
    if baseline is None:
        reports = stored_reports(store, options.name) if store is not None else []
        value, obj, text = _no_baseline(options, releases, reports)
        report["no_baseline"] = obj
        reasons.add("no_baseline", _NO_BASELINE[options.on_no_baseline][value], no_baseline_text=text)
        return finish()
    # G-9 to G-16
    base_side = _Side(baseline, roots)
    if figures is not None:
        figures["baseline"] = base_side.numbers()
    # With --require-immutable-baseline, anything but a declared "true" counts as mutable and blocks.
    declared = (context or {}).get("baseline_immutable")
    mutable = ("stated" if declared == "false" else
               "unstated" if options.require_immutable_baseline and declared != "true" else None)
    main = _against(cand, base_side, options, reasons, commit=options.baseline_commit, mutable=mutable)
    checks = {"valid": main["valid"], "bound": main["bound"]}
    report["baseline"] = {**main["facts"], "source": "release" if options.baseline_commit and
                          not options.baseline_ancestor else "file"}
    report["compare"] = main["compare"]
    report["claims"] = main["claims"]
    compared = main["compare"] is not None and main["compare"]["reason"] is None
    if main["tolerance"] is not None:
        report["tolerance"] = main["tolerance"]
    elif base_side.lock is not None and base_side.problem() is None:
        report["tolerance"]["baseline"] = dict(base_side.lock["tolerance"])
    report["identical_to_baseline"] = main["identical_to_baseline"]
    if main["stopped"] and main["compare"] is None:
        return finish()
    # G-17
    if anchor is not None:
        anchor_side = _Side(anchor, roots)
        tag = (context or {}).get("anchor_tag")
        bound = options.anchor_ancestor and options.anchor_commit is not None
        if not bound:
            reasons.add("anchor_wrong_commit", "block")
            result = {"facts": anchor_side.facts(), "compare": None, "claims": _states(None, cand.lock)}
        else:
            result = _against(cand, anchor_side, options, reasons, prefix="anchor_", commit=options.anchor_commit)
        report["anchor"] = {"file_sha256": anchor_side.sha256, "plan_id": result["facts"]["plan_id"],
                            "head": result["facts"]["head"], "tag": tag, "lock8": result["facts"]["lock8"],
                            "compare": result["compare"], "claims": result["claims"]}
    # G-18
    if earlier:
        plans = []
        for item in earlier:
            plans.append(_earlier(item, base_side, store, options.name))
        blocked = sum(plan["blocked"] for plan in plans)
        report["earlier_plans"] = {"count": len(plans), "blocked": blocked,
                                   "plans": [{key: plan[key] for key in ("plan_id", "head", "lock8", "lock_differs",
                                                                          "claims", "stored_verdict")}
                                             for plan in plans]}
        if blocked:
            reasons.add("earlier_plans_blocked", "block" if options.on_earlier_blocked == "block" else "warn",
                        blocked=blocked, count=len(plans))
    return finish()


def _earlier(item: dict, baseline: _Side, store: Path, name: str) -> dict:
    """G-18 for one stored plan: its receipt file built in memory, compared with the baseline; no reasons added."""
    plan_id = item["plan_id"]
    try:
        data = receipt.build(store, plan_id, claim=False)[0]
    except TallyLockError as error:
        raise TallyLockError(f"earlier plan {plan_id[:8]} could not be read from the store: {error.message}",
                             code=5) from None
    side = _Side(data)
    if side.info is None or side.head != item["head"]:
        raise TallyLockError(f"earlier plan {plan_id[:8]} is not at the head the earlier-plans list names", code=2)
    compare = claimcompare.compare(baseline.data, data)
    stored = [report for report in stored_reports(store, name) if report["plan_id"] == plan_id]
    verdict = stored[-1]["verdict"] if stored else None
    differs = compare["reason"] == "different_lock"
    states = None if differs else _states(compare, side.lock)
    blocked = verdict == "blocked" or (not differs and any(state == "worse" for state in states.values()))
    lock8 = locks.digest(side.lock)[:8] if isinstance(side.lock, dict) else None
    return {"plan_id": plan_id, "head": item["head"], "lock8": lock8, "lock_differs": differs, "claims": states,
            "stored_verdict": verdict, "blocked": blocked}


# The job summary (5.5) and the terminal lines.

def escape(value, limit: int = 200) -> str:
    """G-S2: control and bidi characters as \\u escapes, Markdown characters with a backslash, at most 200
    characters of the source text with ... when cut."""
    text = str(value)
    if len(text) > limit:
        text = text[:limit - 3] + "..."
    text = _ESCAPE.sub(lambda match: f"\\u{ord(match.group()):04x}", text)
    return _MARKDOWN.sub(r"\\\1", text)


def plain(value, limit: int = 200) -> str:
    """Terminal text from a file: control and bidi characters escaped, at most 200 characters."""
    text = str(value)
    if len(text) > limit:
        text = text[:limit - 3] + "..."
    return _ESCAPE.sub(lambda match: f"\\u{ord(match.group()):04x}", text)


_STATE_WORDS = {"worse": "worse", "not_worse": "not worse", "unknown": "unknown", "not_comparable": "not comparable",
                "not_compared": "not compared", "disabled": "disabled"}
_TITLES = {"pass_rate": "pass rate", "cost": "cost per finished task", "interventions": "human intervention rate"}


def _tolerance_text(name: str, value: str | None) -> str:
    if value is None:
        return "none"
    if name == "cost":
        return f"{format((Decimal(value) * 100).normalize(), 'f')}%"
    return value


def _lines(report: dict, numbers: dict, text) -> dict:
    """The parts the summary and the terminal share; text escapes strings that came from a file or the context."""
    context = report["context"] or {}
    cand, base = report["candidate"], report["baseline"]
    rows = []
    for name in CLAIMS:
        own = numbers.get("candidate", {}).get(name)
        other = numbers.get("baseline", {}).get(name)
        tolerance = (report["tolerance"]["baseline"] or {}).get(_TOLERANCE[name])
        rows.append((name, _STATE_WORDS[report["claims"][name]], own, other, _tolerance_text(name, tolerance)))
    out = {"rows": rows, "base": None, "cand": None, "earlier": None, "anchor": [], "store": None, "run": None}
    if base is not None:
        if base["source"] == "release":
            tag = context.get("baseline_tag")
            immutable = context.get("baseline_immutable")
            state = ("immutable" if immutable == "true" else "not immutable" if immutable == "false"
                     else "immutability not stated")
            where = f"release {text(tag)}" if tag else "the baseline release"
            lead = f"Baseline: receipt file from {where}, {state}"
        else:
            lead = "Baseline: a receipt file chosen by the team and committed in the repository"
        if base["plan_id"] is not None:
            out["base"] = (f"{lead}; file SHA-256 {base['file_sha256']}; plan {base['plan_id'][:8]} at commit "
                           f"{_short(base['head'])}; {base['runs']} runs, {base['completed']} completed, "
                           f"{base['failed']} failed.")
        else:
            out["base"] = f"{lead}; file SHA-256 {base['file_sha256']}."
    if cand["plan_id"] is not None:
        lock = f", set {text(cand['set_name'])}, lock {cand['lock8']}" if cand["lock8"] else ", no lock"
        out["cand"] = (f"Candidate: plan {cand['plan_id'][:8]} at commit {_short(cand['head'])}{lock}; "
                       f"{cand['runs']} runs, {cand['completed']} completed, {cand['failed']} failed; file SHA-256 "
                       f"{cand['file_sha256']}.")
    else:
        out["cand"] = f"Candidate: file SHA-256 {cand['file_sha256']}."
    earlier = report["earlier_plans"]
    noun = "plan" if earlier["count"] == 1 else "plans"
    out["earlier"] = f"{earlier['count']} earlier {noun} since the baseline, {earlier['blocked']} blocked."
    anchor = report["anchor"]
    if anchor is not None:
        tag = context.get("anchor_tag")
        where = f"release {text(tag)}" if tag else "the anchor release"
        states = ", ".join(f"{_TITLES[name]} {_STATE_WORDS[anchor['claims'][name]]}" for name in CLAIMS)
        out["anchor"].append(f"Anchor: {where}, plan {str(anchor['plan_id'])[:8]}: {states}.")
        if anchor["lock8"] is not None and cand["lock8"] is not None and anchor["lock8"] != cand["lock8"]:
            out["anchor"].append(f"The anchor {where} used lock {anchor['lock8']}; the candidate uses "
                                 f"{cand['lock8']}. A lock change blocks unless accepted.")
    store = context.get("ledger_store")
    out["store"] = (f"Ledger store (declared): {text(store)}." if store else "Ledger store: not stated.")
    if context.get("event") in ("pull_request", "pull_request_target"):
        out["store"] += (" This run was not stored. A re-run of this check in another workflow run would not see it.")
    if context.get("run_id") or context.get("run_attempt"):
        out["run"] = (f"Run {text(context.get('run_id') or 'not stated')}, attempt "
                      f"{text(context.get('run_attempt') or 'not stated')} (declared).")
    return out


_VERDICT_LINE = {"pass": "TallyLock release check: passed.", "blocked": "TallyLock release check: blocked.",
                 "recorded": "TallyLock release check: recorded, not compared."}
_SEVERITY = {"block": "Blocked", "warn": "Warning", "note": "Note"}


def summary(report: dict, figures: dict) -> str:
    """G-S1 to G-S3: GitHub-flavored Markdown, at most 900 KiB, with no raw HTML."""
    parts = _lines(report, figures, escape)
    trust = report["trust"]
    split = 3 if report["baseline"] is not None else 2
    out = [f"## {_VERDICT_LINE[report['verdict']]}", "", *[f"{escape(line, 10000)}" for line in trust[:split]], ""]
    out += ["| Claim | State | Candidate | Baseline | Baseline tolerance |", "|---|---|---|---|---|"]
    for name, state, own, other, tolerance in parts["rows"]:
        cells = [_TITLES[name], state, "" if own is None else f"{own[0]}, worst {own[1]}",
                 "" if other is None else f"{other[0]}, worst {other[1]}", tolerance]
        out.append("| " + " | ".join(escape(cell, 10000) for cell in cells) + " |")
    out.append("")
    if report["reasons"]:
        out += [f"- {_SEVERITY[item['severity']]}: `{item['code']}`. {escape(item['detail'], 10000)}"
                for item in report["reasons"]]
        out.append("")
    for key in ("base", "cand", "earlier"):
        if parts[key]:
            out += [parts[key], ""]
    for line in parts["anchor"]:
        out += [line, ""]
    out += [parts["store"], ""]
    if parts["run"]:
        out += [parts["run"], ""]
    out += [escape(line, 10000) for line in trust[split:]]
    head = "\n".join(out).rstrip("\n") + "\n"
    claim = report["candidate"]["claim_set"]
    if claim is None:
        return head
    text = _ESCAPE.sub(lambda match: f"\\u{ord(match.group()):04x}", claim)
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    block = f"\nCandidate claim set:\n\n{fence}text\n{text}\n{fence}\n"
    if len((head + block).encode("utf-8")) > SUMMARY_LIMIT:
        block = "\nThe candidate claim set was left out to keep this summary under 900 KiB.\n"
    return head + block


def human_lines(report: dict, figures: dict | None = None) -> list[str]:
    """The terminal form of a gate report (render.human)."""
    figures = figures or {}
    parts = _lines(report, figures, plain)
    out = [_VERDICT_LINE[report["verdict"]]]
    for name, state, own, other, tolerance in parts["rows"]:
        line = f"{_TITLES[name]}: {state}"
        if own is not None:
            line += f"; candidate {own[0]}, worst {own[1]}"
        if other is not None:
            line += f"; baseline {other[0]}, worst {other[1]}; tolerance {tolerance}"
        out.append(line + ".")
    out += [f"{_SEVERITY[item['severity']]} ({item['code']}): {item['detail']}" for item in report["reasons"]]
    for key in ("base", "cand", "earlier"):
        if parts[key]:
            out.append(parts[key])
    out += parts["anchor"]
    out.append(parts["store"])
    if parts["run"]:
        out.append(parts["run"])
    out += report["trust"]
    out.append(f"Exit code {report['code']}: " + ("passed." if report["verdict"] == "pass" else
                                                   "recorded, nothing compared." if report["verdict"] == "recorded"
                                                   else "blocked."))
    return out
