"""tallylock gate (0.2 step 3, Part 5; 0.3 Parts 1 and 2.1): the release policy around the comparison of two files.

With --rule exact the comparison is the unchanged 0.2 Part 4 and the report is release-gate.v1, byte for byte. The
default is the noise rule of 0.3 and release-gate.v2.

gate reads files only: it runs no git, no network and no eval. Whatever needs git or GitHub is decided by the
caller (the action) and passed in as arguments, and the report shows it as declared.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from functools import partial
import hashlib
from pathlib import Path
import re

from . import (__version__, claimcompare, claims, evaltool, failures, gatecomment, gatewords, imports, ledgerstore, noise, noisecompare,
               receipt, tally)
from .errors import TallyLockError
from .imports import lock as locks
from .terminal import named, no_command


FORMAT = "tallylock.release-gate.v1"
NOISE_FORMAT = "tallylock.release-gate.v2"
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
CLAIMS = ("pass_rate", "cost", "interventions")
_TOLERANCE = {"pass_rate": "pass_rate", "cost": "cost_per_finished_task", "interventions": "intervention_rate"}
_KIND = {"pass_rate": "pass_rate", "cost": "cost", "interventions": "intervention"}
_LOCK_CHANGE = re.compile(r"block|accept|accept:(?:none|[0-9a-fA-F]{64})")
CONTEXT_KEYS = ("repository", "ref", "sha", "run_id", "run_attempt", "run_url", "event", "baseline_tag",
                "baseline_immutable", "ledger_store", "anchor_tag")
_RELEASE_KEYS = {"tag", "draft", "prerelease", "ancestor", "has_asset"}
_DECIMAL = re.compile(r"(?:0|[1-9][0-9]{0,15})(?:\.[0-9]{1,18})?")
# Release tags are named in reason sentences (B-1a), so only plain tag characters are accepted.
TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+/-]{0,127}\Z")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,31}\Z")
COMMIT = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?\Z")
_HEX = re.compile(r"[0-9a-f]{64}\Z")
SUMMARY_LIMIT = 900 * 1024
_EXACT_ESCAPE = re.compile("[\x00-\x1f\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]")
_MARKDOWN = re.compile(r"([\\`*_\[\]()<>|!#~])")


@dataclass
class Options:
    """Every option of 5.1 and of 0.3 with the action's defaults."""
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
    on_lock_change: str = "block"  # or accept (any), and from 0.3.7 on accept:DIGEST for one lock and accept:none for no lock
    on_tolerance_widen: str = "block"
    max_failed_runs: int = 0
    on_identical: str = "note"
    on_no_baseline: str = "first-only"
    require_timestamp: bool = True
    allow_dirty: bool = False
    record_only: bool = False
    store: bool = False
    earlier_plans: bool = False
    anchor: bool = False
    rule: str = "noise"
    on_unclear: str = "warn"
    score_direction: str | None = None
    score_tolerance: str = "0"
    on_command_change: str = "block"
    on_dataset_unknown: str = "warn"
    min_detectable: str = noise.MIN_DETECTABLE

    def policy(self) -> dict:
        added = {} if self.rule == "exact" else {
            "rule": self.rule, "min_detectable": self.min_detectable, "on_unclear": self.on_unclear,
            "score_direction": self.score_direction, "score_tolerance": self.score_tolerance,
            "on_command_change": self.on_command_change, "on_dataset_unknown": self.on_dataset_unknown}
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
                "allow_dirty": self.allow_dirty, "record_only": self.record_only, **added}


def _invalid(message: str) -> TallyLockError:
    return TallyLockError(message, code=2)


# Input files: each is a closed shape, refused with exit 2 otherwise.

def parse_releases(value) -> list[dict]:
    """The closed release list of B-1: [{tag, draft, prerelease, ancestor, has_asset}], newest first. no_results (0.3.7) may be there too:
    the caller found that the receipt of that release cannot be a baseline."""
    if not isinstance(value, list) or len(value) > 10000:
        raise _invalid("--releases must be a JSON array of release objects")
    for item in value:
        if not (isinstance(item, dict) and set(item) - {"no_results"} == _RELEASE_KEYS and isinstance(item["tag"], str)
                and TAG.fullmatch(item["tag"])
                and all(isinstance(item[key], bool) for key in set(item) - {"tag"})):
            raise _invalid("each --releases entry must be {tag, draft, prerelease, ancestor, has_asset} with a "
                           "plain tag and true or false values")
    return value


def lock_change(value: str) -> str:
    """The option --on-lock-change as the policy has it. A digest has to be whole: another lock with the same first characters is found
    in seconds, and it would pass without a word."""
    if _LOCK_CHANGE.fullmatch(value):
        return value.lower()
    raise _invalid("accept: needs the whole digest of the lock, 64 characters. tallylock lock new prints it, and so does a gate that stops because of the lock."
                   if value.startswith("accept:") else "--on-lock-change must be block, accept, accept:DIGEST or accept:none")


def decimal(value) -> bool:
    """A decimal string of an option: like a lock's, but trailing zeros are fine, as in 0.10."""
    return isinstance(value, str) and _DECIMAL.fullmatch(value) is not None


def parse_context(value, rule: str = "noise") -> dict:
    """The declared --context object (R-T2): known keys only, each a string of at most 1024 characters or null."""
    keys = CONTEXT_KEYS if rule == "exact" else (*CONTEXT_KEYS, "receipt_url", "baseline_branch", "lock_path", "import_path")
    if not isinstance(value, dict) or not set(value) <= set(keys) or not all(
            item is None or isinstance(item, str) and len(item) <= 1024 for item in value.values()):
        raise _invalid("--context must be a JSON object of " + ", ".join(keys) + ", each a string or null")
    return value


def parse_earlier(value) -> list[dict]:
    """The closed list [{plan_id, head}] of 6.1 step 6."""
    if not isinstance(value, list) or len(value) > 10000 or not all(
            isinstance(item, dict) and set(item) == {"plan_id", "head"} and isinstance(item["plan_id"], str)
            and _HEX.fullmatch(item["plan_id"]) and isinstance(item["head"], str) and COMMIT.fullmatch(item["head"])
            for item in value):
        raise _invalid("--earlier-plans must be a JSON array of {plan_id, head}")
    return value


def parse_verdicts(value) -> list[dict]:
    """The closed list of 0.3 A-5: earlier checks of the same commit, [{run_id, run_attempt, verdict}], oldest first."""
    if not isinstance(value, list) or len(value) > 100 or not all(
            isinstance(item, dict) and set(item) == {"run_id", "run_attempt", "verdict"}
            and all(type(item[key]) is int and item[key] >= 1 for key in ("run_id", "run_attempt"))
            and item["verdict"] in ("pass", "blocked", "recorded", "no_answer") for item in value):
        raise _invalid("--earlier-verdicts must be a JSON array of at most 100 {run_id, run_attempt, verdict}")
    return value


# One receipt file, read the way G-1 and G-9 read it.

class _Side:
    def __init__(self, data: bytes, roots=None, scores: bool = False) -> None:
        """scores: whether plain scores are compared, so that a run of a plan without a lock needs one."""
        self.data = data
        self.sha256 = hashlib.sha256(data).hexdigest()
        self.report, self.state = receipt.verify_state(data, check_proofs=True, roots=roots)
        self.foreign = self.report["integrity"] == "broken" and not receipt.recognized(data)
        info = self.state["manifest"]["metadata"]["tallylock_plan"] if self.state else None
        self.info = info
        self.lock = info.get("lock") if info else None
        self.scores = scores and self.lock is None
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

    def failures(self, after: int = 0) -> list[dict]:
        """0.3.7: why runs behind ledger line `after` gave no results."""
        return failures.groups(self.state["entries"][after:], [result for result, _ in self.state["results"][after:]], scores=self.scores,
                               profile=self.lock["profile"] if self.lock is not None else None)

    def _outside(self, after: int = 0) -> dict[int, int]:
        """How many cases each run behind ledger line `after` had that the lock does not have."""
        return {} if self.attempts is None else {seq: value["extra_rows"] for seq, value in self.state["import"]["case_results"].items() if seq > after}

    def _names_outside(self, seq: int) -> list[str] | None:
        """Their names, where the file holds the results file too."""
        files = receipt.exports(self.state, seq)
        return None if files is None else imports.not_locked(self.lock, files)

    def not_locked(self) -> tuple[int, list[str]] | None:
        """How many cases the eval ran that the lock does not have, in the run with the most of them, and their names."""
        rows = self._outside()
        if not any(rows.values()):
            return None
        most = max(rows, key=rows.get)
        return rows[most], self._names_outside(most) or []

    def same_outside(self, after: int) -> bool:
        """0.3.8: whether every run behind ledger line `after` had the same cases that the lock does not have, as far as the file says it."""
        rows = self._outside(after)
        if len(set(rows.values())) != 1 or not any(rows.values()):
            return False
        names = [set(found) for seq in rows if (found := self._names_outside(seq)) is not None]
        return all(found == names[0] for found in names)

    def unusable(self) -> str | None:
        """0.3.7: the code for a side without results that can be compared: none at all, or half of them or more errors or missing."""
        if len(self.state["entries"]) == sum(group["runs"] for group in self.failures()):
            return "no_results"
        return "mostly_errors" if self.attempts is not None and noisecompare.mostly_errors(self.results()) else None

    def results(self) -> dict | None:
        """0.3.7: what the runs gave, for a check that compares them with nothing."""
        if self.scores:
            scores = noisecompare.scored(self.state)[0]
            return {"runs": len(scores), "mean": tally._display(tally.statistics(scores)["mean"])} if scores else None
        if self.attempts is None or not self.attempts.completed:
            return None
        return noisecompare.gave([value for _, value in self.completed_results()], self.lock["set"]["case_count"])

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

    def checked(self) -> dict | None:
        """The state the noise rule compares, or None when the file did not pass its checks."""
        return None if "proof_mismatch" in self.report or self.report["import"] is None or (
            self.report["import"]["state"] == "inconsistent") else self.state

    def numbers(self, after: int = 0, lock: dict | None = None, percent: bool = False) -> dict:
        """Headline and worst of each enabled claim in the claim-line spellings (G-S3), or with the rates in percent. after
        leaves out the ledger lines the baseline already holds (0.3 N-1)."""
        if self.attempts is None:
            return {}
        data = noisecompare.attempts(self.state, after, lock) if after or lock is not None else self.attempts

        def rate(claim, name):
            shown, exact = (item[name] for item in claim)
            return shown if exact is None or not percent else gatewords.rates(exact)[0]
        found = claims.pass_rate(data)
        out = {"pass_rate": (rate(found, "mean"), rate(found, "worst"))}
        if self.lock["cost"] is not None:
            shown = claims.cost(data)[0]
            out["cost"] = (shown["pernone"] or f"{shown['pbound'] or ''}{shown['per']}",
                           shown["wnone"] or f"{shown['wbound'] or ''}{shown['worst']}")
        if self.lock["interventions"] is not None:
            found = claims.intervention(data)
            out["interventions"] = (rate(found, "rate"), rate(found, "worst"))
        return out

    def score_numbers(self, direction: str, after: int = 0) -> dict:
        """Mean and worst plain score of a plan without a lock."""
        scores = noisecompare.scored(self.state, after)[0] if self.state is not None and self.lock is None else []
        if not scores:
            return {}
        worst = min(scores) if direction == "higher" else max(scores)
        return {"score": (tally._display(tally.statistics(scores)["mean"]), tally._display(worst))}

    def completed_results(self, lock: dict | None = None) -> list[tuple[int, dict]]:
        if self.attempts is None:
            return []
        data = self.attempts if lock is None else noisecompare.attempts(self.state, 0, lock)
        return [(seq, data.results[seq]) for seq in data.completed]


def _enabled(name: str, lock) -> bool:
    return isinstance(lock, dict) and claims.enabled(_KIND[name], lock) is None


def _states(compare: dict | None, lock, rule: str = "exact") -> dict:
    out = {}
    if rule == "noise":
        for name in noisecompare.CLAIMS:
            enabled = lock is None if name == "score" else _enabled(name, lock)
            out[name] = ("disabled" if not enabled else "not_compared" if compare is None
                         else (compare[name] or {"state": "not_comparable"})["state"])
        return out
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
        "cases_not_locked": "{text}",
        "cases_added": "{text}",
        "no_timestamp": "The candidate's newest ledger head has no checked RFC 3161 timestamp (time row: {time}).",
        "candidate_damaged_timestamp": "A timestamp in the candidate is damaged or not genuine, so this file is not as "
                                       "TallyLock wrote it. tallylock verify shows which one. Export the receipt again, "
                                       "or record the runs again.",
        "baseline_damaged_timestamp": "A timestamp in the {side} is damaged or not genuine. Its recorded runs are intact. "
                                      "tallylock verify shows which one.",
        "too_many_failed_runs": "The candidate plan holds {failed} failed attempts; at most {limit} are allowed.",
        "no_results": "No attempt of the candidate plan completed, so there is nothing to compare.",
        "mostly_errors": "Half or more of the candidate's case results are errors or missing, so there is nothing to compare.",
        "few_results": "{text}",
        "baseline_no_results": "No attempt of the {side} plan completed, so there is nothing to compare with.",
        "baseline_mostly_errors": "Half or more of the {side}'s case results are errors or missing, so there is nothing to compare with.",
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
        # 0.3 only, with the noise rule.
        "claim_unclear": "{text}",
        "too_few_runs": "{text}",
        "cases_broken": "{text}",
        "runs_disagree": "{text}",
        "drop_within_tolerance": "{text}",
        "errors": "{text}",
        "dataset_changed": "{text}",
        "metrics_changed": "{text}",
        "metrics_unknown": "{text}",
        "tool_disagrees": "{text}",
        "unscored_runs": "{text}",
        "command_changed": "The candidate ran a different command than the {side}, so the two scores may not measure "
                           "the same thing. If the command names what you compare, such as the model, pass "
                           "--on-command-change accept.",
        "setup_changed": "The two plans record a different {fields}, so their scores cannot be compared.",
        "scores_too_long": "The scores are fractions with so many different long denominators that their exact average "
                           "is too long to write down, so they were not compared. Print scores with a few decimals.",
        "setup_differs": "Also different, and taken as the change under test: {fields}.",
        "dataset_unknown": "TallyLock was not told which test set was used, so it cannot see if it changed. Record it "
                           "with tallylock run --dataset FILE.",
        "policy_changed": "An earlier gate report with this name used the score direction {direction} with a tolerance "
                          "of {tolerance}. This check uses {now} with {limit}.",
    }
    text = sentences[base]
    if base == "unscored_runs":
        text = (f"{gatewords.counted(values['base'], f'completed {side} run')} and "
                f"{gatewords.counted(values['cand'], 'completed candidate run')} carry no score, so an average would "
                f"leave them out.{values.get('stays', '')}")
    if values.get("text") is not None:
        text = "{text}"
    if base == "setup_changed" and values.get("dropped"):
        text = "The {side} recorded its {dropped} and the candidate did not, so their scores cannot be compared."
    if base == "setup_changed" and not values.get("fields") and not values.get("dropped"):
        text = "The setup one of the two plans records cannot be read, so their scores were not compared."
    if base in ("candidate_not_valid", "baseline_not_valid") and values.get("foreign"):
        who, tail = (side, " with it") if base == "baseline_not_valid" else ("candidate", "")
        text = f"The {who} is not a receipt file, so nothing was compared{tail}. {receipt.WRITES_ONE}"
    if base == "baseline_not_valid" and values.get("forked"):
        text = ("The {side}'s ledger is not an earlier copy of the candidate's ledger for the same plan, so nothing "
                "was compared with it.")
    if base == "baseline_mutable" and not values.get("stated"):
        text = "The baseline release was not shown to be immutable, so its receipt could have been replaced."
    if base == "command_changed" and values.get("accepted"):
        text = "The candidate ran a different command than the {side}, and --on-command-change accept allows that."
    if base == "identical_to_baseline" and values.get("count") == 1 and values.get("text") is None:
        text = "1 candidate attempt has the same verdict, cost and intervention columns as a {side} attempt."
    if base == "identical_case_results" and values.get("count") == 1:
        text = "1 candidate attempt has the same case results as an earlier attempt of the candidate plan."
    if base == "earlier_plans_blocked" and values.get("count") == 1:
        text = "{blocked} of 1 earlier plan since the baseline was blocked."
    return text.format(side=side, title=title, **{key: value for key, value in values.items()
                                                  if key not in ("claim", "forked", "stated", "accepted")})


def _lock_changed(old: dict | None, new: dict | None, side: str) -> str:
    """What differs between two locks: most of the time somebody added cases. None: that side has no lock."""
    # Beside an anchor, the baseline may well have been compared.
    done = f"nothing was compared{' with it' if side == 'anchor' else ''}"
    if old is None or new is None:
        has, lacks = ("candidate", side) if old is None else (side, "candidate")
        return f"The {has} has a lock and the {lacks} has none, so {done}."
    moved = {word: item["count"] for word, item in gatewords.moved_cases(old, new).items()}
    parts = [f"{gatewords.counted(moved[word], 'case')} {'is' if moved[word] == 1 else 'are'} {word}"
             for word in ("new", "gone") if moved[word]]
    parts += [f"{name} changed" for name, key in (("the pass rule", "pass_rule"), ("the tolerance", "tolerance"),
                                                  ("the cost rule", "cost"), ("the rule for human help", "interventions"),
                                                  ("the import profile", "profile"), ("the import options", "options"))
              if old[key] != new[key]]
    if not parts and old["set"]["content_sha256"] != new["set"]["content_sha256"]:
        parts = ["the test data changed"]
    return f"The lock changed since the {side} ({', '.join(parts) or 'its name or source'}), so {done}."


def _after_a_lock_change(options: Options, side: str, decides: bool, old: dict | None, new: dict | None) -> str:
    """What to do about it. decides: see gatewords.decides. Nobody records an anchor again, which is an old release."""
    accept, now = gatewords.accepts(new), options.on_lock_change
    if now == "accept":
        return "on-lock-change: accept allows that."
    if now == accept:
        what = f"the option on-lock-change accepts {'a version without a lock' if new is None else 'this lock'}."
        return f"For that comparison, {what}" if side == "anchor" else f"T{what[1:]}"
    only = "which accepts a version without a lock and no other change" if new is None else "which accepts this lock and no other"
    other = [said] if (said := gatewords.accepts_another(now, accept)) else []
    if decides:
        act = "add" if old is None else "take away" if new is None else "change"
        return " ".join([gatewords.DECIDE, *other, f"If the pull request is meant to {act} the lock, set on-lock-change: {accept}, {only}, or let "
                         f"somebody who may bypass the check merge it. {gatewords.NEW_BASELINE}"])
    return " ".join([*([] if side == "anchor" else [gatewords.to_compare(new is not None)]), *other,
                     f"To let the change pass without {'this' if side == 'anchor' else 'a'} comparison, use --on-lock-change {accept}, {only}. In the action, "
                     "the option on-lock-change takes the same value."])


def new_lock(old: dict | None, new: dict | None) -> dict | None:
    """The same for compare --claims, where nobody has to let anything pass. None when neither side has a lock."""
    if old is None and new is None:
        return None
    return {"detail": f"{_lock_changed(old, new, 'baseline')} {gatewords.to_compare(new is not None)}",
            "cases": None if None in (old, new) else gatewords.moved_cases(old, new)}


def _cases_added(old: dict, cand: _Side, side: str) -> str:
    """Spec r3.6: the new cases have no runs to compare with, and the reader must not take them for passed."""
    known, listed = set(old["set"]["case_ids"]), cand.lock["set"]["case_ids"]
    found = [verdict for _, value in cand.completed_results() for case, verdict in zip(listed, value["verdict"]) if case not in known]
    one = len(listed) - len(known) == 1
    text = (f"{gatewords.counted(len(listed) - len(known), 'case')} {'is' if one else 'are'} new in the candidate's lock and passed "
            f"{found.count('pass')} of {gatewords.counted(len(found), 'time')}. The {side} does not have "
            f"{'it, so it was' if one else 'them, so they were'} not compared")
    # The table and the sentences around it show the comparison with the baseline.
    text += (" there." if side == "anchor" else
             f", and the numbers here are those of the other {gatewords.counted(len(known), 'case')}.")
    digests = [lock["set"]["content_sha256"] for lock in (old, cand.lock)]
    if None not in digests and digests[0] != digests[1]:
        text += " The test data changed with it. This check cannot see whether the old cases are still the same there."
    return text


class _Reasons:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, code: str, severity: str, claim: str | None = None, *, cases: dict | None = None, parts: list | None = None,
            accept: str | None = None, new_lock: dict | None = None, new_cases: bool | None = None, **values) -> None:
        """cases and parts hold names from a file, and detail never does (see gatewords.with_names). accept and new_lock are there to be
        pasted: the value of on-lock-change that accepts this lock only, and the command for a new lock. new_cases: whether every run had the
        same cases that the lock does not have, and no run of the baseline had one."""
        more = {"cases": cases, "parts": parts, "accept": accept, "new_lock": new_lock, "new_cases": new_cases}
        self.items.append({"code": code, "severity": severity, "claim": claim,
                           "detail": _detail(code, {"claim": claim, **values}),
                           **{key: value for key, value in more.items() if value is not None}})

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
            side = value.get("candidate")
            found.append({"plan_id": plan.name, "run_id": int(match.group(1)), "run_attempt": int(match.group(2)),
                          "verdict": value["verdict"], "policy": value.get("policy"),
                          "no_results": isinstance(side, dict) and side.get("completed") == 0})
    return sorted(found, key=lambda item: (item["run_id"], item["run_attempt"], item["plan_id"]))


def _no_baseline(options: Options, releases, reports) -> tuple[str, dict, str]:
    """G-8: the value, the report object and its sentence."""
    nothing = "nothing was compared" if options.rule == "noise" else "no claim was compared"
    if options.baseline == "not_requested":
        return "not_requested", {"value": "not_requested", "releases": None, "stored_passing_reports": []}, (
            f"No baseline was requested (baseline: none), so {nothing}.")
    releases = releases or []
    # Up to 0.3.6 a version whose runs all failed could pass, and it says nothing about the ones after it (0.3.7).
    with_asset = [item["tag"] for item in releases if item["has_asset"] and not item.get("no_results")]
    passing = [item for item in reports if item["verdict"] == "pass" and not item["no_results"]]
    passed_over = any(item["has_asset"] and item.get("no_results") for item in releases) or any(
        item["verdict"] == "pass" and item["no_results"] for item in reports)
    usable = " with results" if passed_over else ""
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
    return "first_adoption", obj, (f"No release of any kind carries a receipt file{usable} for this gate and the ledger store "
                                   f"holds no passing gate report{usable} for it, so this is a first adoption. "
                                   f"{nothing.capitalize()}.")


_NO_BASELINE = {"block": {"not_requested": "warn", "first_adoption": "block", "not_found": "block"},
                "first-only": {"not_requested": "warn", "first_adoption": "warn", "not_found": "block"},
                "pass": {"not_requested": "warn", "first_adoption": "warn", "not_found": "warn"}}


def _against(cand: _Side, other: _Side, options: Options, reasons: _Reasons | None, *, prefix: str = "",
             commit: str | None = None, mutable: str | None = None, decides: bool = False, where: str = "here") -> dict:
    """G-9 to G-16 against one baseline (or, with prefix anchor_, the anchor). reasons None adds nothing (G-18).
    decides: see gatewords.decides. where: see gatewords.place."""
    def add(code, severity, claim=None, **values):
        if reasons is not None:
            reasons.add(prefix + code if code != "wrong_commit_anchor" else "anchor_wrong_commit", severity, claim,
                        **values)

    noisy = options.rule == "noise"
    out = {"facts": other.facts(), "compare": None, "claims": _states(None, cand.lock, options.rule), "stopped": False,
           "tolerance": None, "identical_to_baseline": [], "lock_differs": False, "valid": False, "bound": True}
    # G-9
    problem = other.problem()
    if problem is not None or other.lock is None and not noisy:
        add({"unsupported": "baseline_unsupported", "not_valid": "baseline_not_valid"}.get(problem, "baseline_no_lock"),
            "block", foreign=other.foreign)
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
    if noisy and (why := other.failures()):
        out["facts"]["failures"] = why
    if noisy and receipt.damaged(other.report["time"]):
        add("baseline_damaged_timestamp", "warn")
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
    if noisy and (code := other.unusable()) is not None:  # 0.3.7
        side = prefix.rstrip("_") or "baseline"
        out["facts"].update({"results": found} if (found := other.results()) is not None else {})
        add(f"baseline_{code}", "block", **_text(lambda show: gatewords.unusable(code, out["facts"], side, where, show)))
        out["stopped"] = True
        return out
    # G-11
    compare = (_noise(other.checked(), cand.checked(), options) if noisy
               else claimcompare.compare(other.data, cand.data))
    out["compare"] = compare
    if compare["reason"] in ("not_valid", "no_lock"):
        add("compare_disagrees", "block", reason="not valid" if compare["reason"] == "not_valid" else "without a lock")
        out["claims"] = _states(compare, cand.lock, options.rule)
        out["stopped"] = True
        return out
    # G-12
    if compare["reason"] == "different_lock":
        out["lock_differs"] = True
        locked, side = None not in (cand.lock, other.lock), prefix.rstrip("_") or "baseline"
        names = ({"cases": gatewords.moved_cases(other.lock, cand.lock) if locked else None,
                  "text": f"{_lock_changed(other.lock, cand.lock, side)} "
                          f"{_after_a_lock_change(options, side, decides, other.lock, cand.lock)}",
                  "accept": gatewords.accepts(cand.lock)} if noisy else
                 {"cand8": locks.digest(cand.lock)[:8], "base8": locks.digest(other.lock)[:8]})
        add("lock_changed", "warn" if options.on_lock_change in ("accept", gatewords.accepts(cand.lock)) else "block", **names)
        out["stopped"] = True
        return out
    # How many runs of each side could be compared, and why the others gave no results.
    after = other.counts()["runs"] if own else 0
    sides = {"baseline": {"runs": other.counts()["runs"], "failures": other.failures()},
             "candidate": {"runs": cand.counts()["runs"] - after, "failures": cand.failures(after)}} if noisy else None
    if cand.lock is None:
        _against_scores(compare, options, add, prefix.rstrip("_") or "baseline", where, sides)
        out["claims"] = _states(compare, cand.lock, options.rule)
        out["stopped"] = compare["reason"] is not None
        return out
    if compare.get("added_cases"):
        add("cases_added", "note", text=_cases_added(other.lock, cand, prefix.rstrip("_") or "baseline"))
    if compare.get("dataset_changed"):  # In an anchor nobody can do anything about it before the next release.
        add("dataset_changed", "note" if prefix else "warn", text=gatewords.dataset_changed(prefix.rstrip("_") or "baseline"))
    if noisy:
        for code, said in metrics(other.lock, dict(other.completed_results()), cand.lock, dict(cand.completed_results()), own).items():
            said = gatewords.since_the_anchor(said) if prefix else gatewords.meant(said) if code == "metrics_changed" else said
            add(code, "note" if prefix else "warn", text=said["detail"], parts=said["parts"])
    # G-13
    tolerance = {"baseline": dict(other.lock["tolerance"]), "candidate": dict(cand.lock["tolerance"]),
                 "widened": [], "narrowed": []}
    for name in CLAIMS:
        key = _TOLERANCE[name]
        base, new = Decimal(other.lock["tolerance"][key]), Decimal(cand.lock["tolerance"][key])
        limits = {side: gatewords.allowed(name, lock["tolerance"][key]) if noisy else lock["tolerance"][key]
                  for side, lock in (("cand", cand.lock), ("base", other.lock))}
        if new > base:
            tolerance["widened"].append(name)
            add("tolerance_widened", "warn" if options.on_tolerance_widen == "accept" else "block", name, **limits)
        elif new < base:
            tolerance["narrowed"].append(name)
            add("tolerance_narrowed", "note", name, **limits)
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
    for seq, value in cand.completed_results(other.lock if compare.get("added_cases") else None):
        match = next((other_seq for other_seq, other_value in columns
                      if other_value == (value["verdict"], value["cost"], value["interventions"])
                      and not (own and other_seq == seq)), None)
        if match is not None:
            same.append({"seq": seq, "same_as": {"side": prefix.rstrip("_") or "baseline", "seq": match}})
    out["identical_to_baseline"] = same
    if same:
        add("identical_to_baseline", options.on_identical, count=len(same),
            text=gatewords.same_results(len(same), prefix.rstrip("_") or "baseline") if noisy else None)
    # The candidate report's own identical attempts are carried over (once, in the baseline comparison).
    if not prefix and cand.report["identical_case_results"]:
        add("identical_case_results", options.on_identical, count=len(cand.report["identical_case_results"]))
    # G-16
    out["claims"] = _states(compare, cand.lock, options.rule)
    if noisy:
        _noise_reasons(compare, options, add, prefix.rstrip("_") or "baseline", where, sides)
        return out
    for name in CLAIMS:
        state = out["claims"][name]
        if state == "worse":
            add("claim_worse", "block", name)
        elif state == "unknown":
            add("claim_unknown", "warn" if name in options.allow_unknown else "block", name)
    if reasons is not None and not reasons.blocked() and (code := other.unusable()) is not None:  # 0.3.7
        add(f"baseline_{code}", "block")
    return out


def metrics(old: dict, before: dict, new: dict, now: dict, same_plan: bool = False) -> dict[str, dict]:
    """What speaks against an answer in DeepEval's metrics: that they are not the same on both sides, or that nobody can see it. By the
    code of the reason, in the form of gatewords.with_names. old, new: the locks; before, now: the case results of the completed runs
    by seq."""
    if same_plan:  # Its later copy holds the runs of the earlier one too.
        now = {seq: value for seq, value in now.items() if seq not in before}
    said = {"metrics_changed": gatewords.with_names(lambda show: evaltool.metrics_changed(old, before, new, now, show)),
            "metrics_unknown": gatewords.with_names(lambda show: evaltool.metrics_unknown(before, now))}
    return {code: found for code, found in said.items() if found is not None}


def _text(say) -> dict:
    """A sentence with names from a file (see gatewords.with_names), as _Reasons.add takes it."""
    said = gatewords.with_names(say)
    return {"text": said["detail"], "parts": said["parts"]}


def _noise(base: dict | None, cand: dict | None, options: Options) -> dict:
    return noisecompare.compare_sides(base, cand, options.score_direction, options.score_tolerance,
                                      options.min_detectable, options.on_command_change == "accept")


def _on_the_branch(anchor: _Side, base: _Side, options: Options) -> dict:
    """0.3.7: the base branch's own run, compared with the anchor as the candidate is. already_worse: the claims that are worse there too, and
    that still are when every error and every missing result there counts as passed. results: how many of the compared ones these are."""
    def compared(state):
        found = noisecompare.compare_sides(anchor.checked(), state, options.score_direction, options.score_tolerance, options.min_detectable,
                                           options.on_command_change == "accept", apart=True)
        return found, _states(found, base.lock, "noise")
    compare, claims = compared(base.checked())
    worse, out = [name for name, state in claims.items() if state == "worse"], {"compare": compare, "claims": claims}
    if worse and base.lock is not None:
        data = noisecompare.attempts(base.checked(), anchor.counts()["runs"] if compare["same_plan"] else 0, anchor.lock if compare["added_cases"] else None)
        errors, missing = noisecompare.errors(data), noisecompare.missing(data)
        if errors["errors"] or missing:
            mild = compared(noisecompare.answered(base.checked()))[1]
            worse = [name for name in worse if mild[name] == "worse"]
            out["results"] = {"results": errors["results"] + missing, "errors": errors["errors"], "missing": missing}
    return {**out, "already_worse": worse}


def _was_worse_already(found: dict, items: list[dict]) -> None:
    """What was worse on the base branch before this pull request is no reason to stop it. found: see _on_the_branch. items: the reasons
    that stop it because of the anchor."""
    for item in items:
        already = item["claim"] in found["already_worse"]
        item["detail"] += gatewords.on_the_branch(item["claim"], found, already)
        if already:
            item["severity"] = "warn"


def _error_reasons(report: dict, cand: _Side, reasons: _Reasons) -> None:
    """Errors in a tenth of a side's results or more. A run that is only recorded is the baseline of the next check, so its
    errors are said too."""
    def found(compare: dict | None) -> dict:
        return {} if compare is None else compare.get("error_results", {})

    compare, anchor = report["compare"], (report["anchor"] or {}).get("compare")
    if any(item["code"] == "mostly_errors" for item in reasons.items):
        sides = []  # That says it already.
    elif compare is None or compare["reason"] is not None:
        sides = [("candidate", noisecompare.errors(cand.attempts))] if cand.attempts is not None else []
    else:
        sides = [(side, found(compare)[side]) for side in ("candidate", "baseline") if found(compare)]
    sides += [("anchor", found(anchor)["baseline"])] if found(anchor) else []
    for side, count in sides:
        if gatewords.many_errors(count):
            reasons.add("anchor_errors" if side == "anchor" else "errors", "warn",
                        text=gatewords.errors_first(side, count, where=gatewords.place(report.get("context"))))


def _never_passed(cand: _Side, base: _Side | None) -> dict | None:
    """0.3.8: the cases of the lock that passed in no run. base: the baseline when it was compared; then the cases of its lock that passed in no
    compared run of either side. unanswered: how many of them have only errors or no result in all runs of a side. None with fewer than three runs
    of a version."""
    if base is None:
        sides, lock = [noisecompare.attempts(cand.state)], cand.lock
    else:
        lock = base.lock
        after = base.counts()["runs"] if base.state["doc"]["plan_id"] == cand.state["doc"]["plan_id"] else 0
        sides = [noisecompare.attempts(base.state), noisecompare.attempts(cand.state, after, lock)]
    if min(len(data.completed) for data in sides) < noise.FEWEST_RUNS:
        return None
    found = {case: seen for case, *seen in zip(lock["set"]["case_ids"], *(zip(*data.columns("verdict")) for data in sides))
             if not any("pass" in verdicts for verdicts in seen)}
    return {**gatewords.shown_cases(list(found)), "unanswered": sum(any("fail" not in verdicts for verdicts in seen) for seen in found.values())} if found else None


def _few_results(report: dict, cand: _Side, options: Options, reasons: _Reasons) -> None:
    """0.3.7: nothing was compared, and with 1 or 2 runs nothing could be. That is no reason to stop when so few were asked for, or when
    nobody wants a comparison."""
    compare = report["compare"]
    if cand.problem() is not None or cand.lock is None and not cand.scores or compare is not None and compare["reason"] is None:
        return
    found, lost = failures.gave(report["candidate"]), "failures" in report["candidate"]
    if not 0 < found < noise.FEWEST_RUNS or any(item["code"] == "mostly_errors" for item in reasons.items) or not lost and reasons.blocked():
        return
    wanted = not options.record_only and options.baseline != "not_requested"
    reasons.add("few_results", "block" if lost and wanted else "warn", **_text(
        lambda show: gatewords.few_results(report["candidate"], "candidate", gatewords.place(report["context"]), show)))


def _noise_reasons(compare: dict, options: Options, add, side: str, where: str = "here", sides: dict | None = None) -> None:
    """G-16 with the noise rule (N-15): claim_worse, claim_unclear, too_few_runs or claim_unknown, then the warnings
    runs_disagree and cases_broken and the note drop_within_tolerance. sides: see gatewords.too_few."""
    start = "Compared with the anchor: " if side == "anchor" else ""

    def say(code, severity, name, text):
        add(code, severity, name, text=f"{start}{text}")

    absent = gatewords.not_run(compare)
    few = [name for name in noisecompare.CLAIMS
           if compare[name] is not None and compare[name].get("reason") == "too_few_runs"]
    alone = few == ["cost"] and "cost" not in options.allow_unknown
    for name in noisecompare.CLAIMS:
        item = compare[name]
        if item is None:
            continue
        if item["state"] == "worse":
            say("claim_worse", "block", name, gatewords.worse(name, item, side) + absent(item))
        elif item["state"] == "unclear":
            say("claim_unclear", options.on_unclear, name, gatewords.unclear(name, item, side) + absent(item))
        elif item["state"] == "unknown":
            # N-2: nothing waives the three runs a side.
            allowed = name in options.allow_unknown and min(item["runs"].values()) >= noise.FEWEST_RUNS
            add("too_few_runs" if name in few else "claim_unknown", "warn" if allowed else "block", name, **_text(
                lambda show: start + (gatewords.too_few(name, item, side, options.min_detectable, compare["same_plan"], alone, sides, where, show)
                                      if name in few else gatewords.unknown(item, side))))
        for code, text in gatewords.notes(name, item, side, where):
            say(code, "note" if code == "drop_within_tolerance" else "warn", name, text + (absent(item) if code == "cases_broken" else ""))


def _against_scores(compare: dict, options: Options, add, side: str, where: str = "here", sides: dict | None = None) -> None:
    """0.3 C-2 to C-4: the reasons a plain-score comparison adds. sides: see gatewords.too_few."""
    setup = compare["setup"]
    if setup is None or setup["blocking"]:
        add("setup_changed", "block", "score", fields=", ".join(setup["blocking"]) if setup else None)
    if setup is not None and setup["baseline_only"]:
        add("setup_changed", "block", "score", dropped=", ".join(setup["baseline_only"]))
    if setup is not None:
        if setup["command_changed"]:
            accepted = options.on_command_change == "accept"
            add("command_changed", "warn" if accepted else "block", "score", accepted=accepted)
        if not setup["dataset_known"]:
            add("dataset_unknown", options.on_dataset_unknown, "score")
        if setup["changed"]:
            add("setup_differs", "note", "score", fields=", ".join(setup["changed"]))
    if compare["reason"] == "scores_too_long":
        add("scores_too_long", "block", "score")
    if compare["reason"] is not None:
        return
    unscored = compare["score"]["unscored"]
    if any(unscored.values()):
        # A new commit does nothing for the runs of an old version.
        stays = gatewords.stays("Such a run stays", where) if unscored["candidate"] or where == "here" else ""
        add("unscored_runs", "block", "score", base=unscored["baseline"], cand=unscored["candidate"], stays=stays)
    _noise_reasons(compare, options, add, side, where, sides)


def _policy_changed(store: Path, options: Options) -> dict | None:
    """0.3 C-4: did the newest stored gate report of this name that has a score policy use another direction or a
    smaller tolerance?"""
    for item in reversed(stored_reports(store, options.name)):
        policy = item["policy"] if isinstance(item["policy"], dict) else {}
        direction, tolerance = policy.get("score_direction"), policy.get("score_tolerance")
        if direction in ("higher", "lower") and decimal(tolerance):
            changed = direction != options.score_direction or Decimal(tolerance) < Decimal(options.score_tolerance)
            return {"direction": direction, "tolerance": tolerance, "now": options.score_direction,
                    "limit": options.score_tolerance} if changed else None
    return None


# Why a noise check blocks without a claim that got worse. The two files failed their own check, or do not measure the
# same thing, or hold too little for an answer.
_NOT_VALID = {"candidate_not_valid", "candidate_unsupported", "baseline_not_valid", "baseline_unsupported"}
_NOT_COMPARABLE = {"candidate_no_lock", "baseline_no_lock", "compare_disagrees", "lock_changed", "setup_changed",
                   "command_changed", "scores_too_long"}
_NO_ANSWER = {"too_few_runs", "claim_unknown", "claim_unclear", "runs_disagree", "unscored_runs"}
# 0.3.7: one side has no results, or mostly errors, or the candidate has too few that anything could be compared with them.
_NO_RESULTS = {"no_results", "mostly_errors", "few_results", "baseline_no_results", "baseline_mostly_errors"}
_TOO_FEW_RESULTS = "One side has too few results that can be compared, so this check does not say whether anything got worse."
_NOT_WORSE = ("Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the "
              "tolerance.")


def _found(codes: dict[str, set[str]], compared: bool, plain: bool) -> str | None:
    """What a check without a worse claim did find (N-8): a real drop inside the tolerance, cases that broke, an earlier plan
    that was blocked, or a claim that is worse than the anchor as the baseline already was (0.3.7). With one of them it must
    not say that nothing was worse."""
    main = {code.removeprefix("anchor_") for code in codes["all"]}
    answered = compared and not {code.removeprefix("anchor_") for code in codes["block"]} & _NO_ANSWER
    out = []
    if older := "anchor_claim_worse" in codes["all"] - codes["block"]:
        out.append(f"{'The candidate' if plain else 'At least one claim'} is still worse than the anchor, as the baseline already was.")
    if "drop_within_tolerance" in main:
        out.append("It found a real change for the worse, but not by more than the tolerance"
                   + (", and cases that got worse." if "cases_broken" in main else "."))
    elif "cases_broken" in main:
        out.append("It found cases that got worse, more than chance explains" + ("." if older else (
            ", but no average that was shown to be worse by more than run-to-run noise and the tolerance.")))
    elif older and answered and "earlier_plans_blocked" not in main:
        out.append(f"Against the baseline, {'it' if plain else 'none'} was {'not ' if plain else ''}shown to be worse by more than run-to-run "
                   "noise and the tolerance.")
    if "earlier_plans_blocked" in main:
        out.append("At least one earlier plan since the baseline was blocked"
                   + (", so this check blocks too." if "earlier_plans_blocked" in codes["block"] else "."))
        if len(out) == 1 and answered:
            out.append("The candidate itself was not shown to be worse by more than run-to-run noise and the tolerance.")
    return " ".join(out) or None


def _noise_blocked(what: str, rules: str, who: str, compared: bool, codes: set[str], found: str | None) -> str:
    """One answer, the most important one: worse, not comparable, no answer, or a rule that is not about the score.
    codes holds the reasons that block."""
    main = {code.removeprefix("anchor_") for code in codes}
    done = f"This check compared the {what} in two receipt files {rules}."
    if "claim_worse" in codes:
        return f"{done} {who} was worse than the baseline by more than run-to-run noise."
    if "claim_worse" in main:
        return f"{done} {who} was worse than the anchor by more than run-to-run noise."
    if codes & _NOT_VALID:
        return ("This check did not complete, because a receipt file could not be used. It does not say whether anything "
                "got worse.")
    if codes & _NO_RESULTS:
        return _TOO_FEW_RESULTS
    if codes & _NOT_COMPARABLE:
        return "This check could not compare the two receipt files, so it does not say whether anything got worse."
    if "no_baseline" in codes:
        return "This check had no baseline to compare with, so it does not say whether anything got worse."
    if main & (_NOT_VALID | _NOT_COMPARABLE | _NO_RESULTS) or "anchor_wrong_commit" in codes:
        return f"{done} It could not compare the candidate with the anchor."
    if found is not None:
        done = f"{done} {found}"
    if main & _NO_ANSWER:
        return f"{done} It could not tell whether {who[0].lower()}{who[1:]} got worse."
    if "earlier_plans_blocked" in codes:
        return done if compared else f"This check did not compare the candidate with a baseline. {found}"
    if compared:
        return (f"{done}{'' if found is not None else ' ' + _NOT_WORSE} It blocks for another reason, named here as "
                "Blocked.")
    return "This check did not compare the candidate with a baseline. It blocks for another reason, named here as Blocked."


def _noise_first(verdict: str, plain: bool, compared: bool, codes: dict[str, set[str]]) -> str:
    what, rules, who = ("plain scores", "with the direction and tolerance the policy sets", "The candidate") if plain else (
        "claims", "under the locked rules", "At least one claim")
    found = _found(codes, compared, plain)
    if verdict == "pass":
        answer = (f"{_NOT_WORSE} That is not proof that nothing got worse: read what the check could have seen."
                  if found is None else f"{found} Read the reasons, and what the check could have seen.")
        return (f"This check compared the {what} in two receipt files {rules}. {answer} It treats the recorded runs as "
                "independent of each other.")
    return _noise_blocked(what, rules, who, compared, codes["block"], found)


def _trust(verdict: str, compared: bool, options: Options, context: dict | None, cand: _Side,
           baseline: _Side | None, checks: dict | None = None, codes: dict | None = None) -> list[str]:
    if options.rule == "noise" and (verdict == "blocked" or compared and verdict == "pass"):
        first = _noise_first(verdict, cand.state is not None and cand.lock is None and
                             options.score_direction is not None, compared, codes)
    elif compared and verdict == "pass":
        first = ("This check compared the claims in two receipt files under the locked rules: none of the gated "
                 "claims of this release's recorded runs was worse than the baseline's, by the baseline's tolerance.")
    elif verdict == "blocked" and codes["block"] & _NO_RESULTS:  # 0.3.7: such a code of the exact rule is alone.
        first = _TOO_FEW_RESULTS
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
        branch = _branch(context)
        if branch is not None or options.baseline_ancestor or options.baseline_commit is None:
            lead = (f"The baseline is {gatewords.own_run(branch, baseline.facts(), str)}." if branch is not None else
                    "The baseline is a receipt file chosen by the team and committed in the repository."
                    if options.rule == "exact" else f"The baseline is {_given(options.baseline_ancestor)}.")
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
        out.append("The baseline is not a receipt file, so this check blocked and compared nothing with it."
                   if baseline.foreign else f"{lead} {body}")
    if cand.report.get("trust"):
        out.extend(cand.report["trust"])
    return out if options.rule == "exact" else [receipt.one_attempt(line) for line in out]


def _given(ancestor: bool) -> str:
    """A baseline file, as far as this check knows it: it reads files only, so the caller looks at the commits."""
    return ("a receipt file that was given to this check; " + (
        "the caller says that its commit is an ancestor of the candidate's, and whether it is the right one was not checked"
        if ancestor else "whether it is the right one was not checked"))


def _days_older(baseline: _Side, cand: _Side) -> int | None:
    """0.3.6: how much older the baseline's last run is, by checked timestamps on both sides. Up to a week is not worth a word."""
    before, now = (receipt.signed_at(side.report["time"]) for side in (baseline, cand))
    return (now - before).days if None not in (before, now) and now - before > timedelta(days=7) else None


def _branch(context: dict | None) -> str | None:
    """The declared branch whose own run recorded the baseline (0.3 A-2), cut like a tag."""
    branch = (context or {}).get("baseline_branch") or None
    return branch if branch is None or len(branch) <= 200 else branch[:197] + "..."


def evaluate(candidate: bytes, options: Options, *, baseline: bytes | None = None, releases: list | None = None,
             anchor: bytes | None = None, store: Path | None = None, earlier: list | None = None,
             context: dict | None = None, roots=None, figures: dict | None = None,
             earlier_verdicts: list | None = None) -> dict:
    """Run G-1 to G-18 in order and return the release-gate report (v2, or v1 with the exact rule). figures, when
    given, receives each side's headline and worst values for the summary table."""
    reasons = _Reasons()
    noisy, where = options.rule == "noise", gatewords.place(context)
    scores = noisy and options.score_direction is not None
    cand = _Side(candidate, roots, scores)

    def numbers(side, after=0):
        if noisy and options.score_direction is not None and side.lock is None:
            return side.score_numbers(options.score_direction, after)
        return side.numbers(after, percent=noisy)

    if figures is not None:
        figures["candidate"] = numbers(cand)
    report = {"format": NOISE_FORMAT if noisy else FORMAT, "code": 0, "verdict": "pass", "reasons": reasons.items,
              "tallylock_version": __version__, "policy": options.policy(), "candidate": cand.facts(),
              "baseline": None, "compare": None, "anchor": None,
              "earlier_plans": {"count": 0, "blocked": 0, "plans": []}, "store_tip": None,
              "claims": _states(None, cand.lock, options.rule),
              "tolerance": {"baseline": None, "candidate": None, "widened": [], "narrowed": []},
              "identical_to_baseline": [], "identical_case_results": [], "context": context, "no_baseline": None,
              "trust": []}
    if noisy:
        report["earlier_verdicts"] = earlier_verdicts or []
        report["candidate"]["plan_number"] = cand.info["plan_number"] if cand.info else None
    base_side = None
    compared = False
    checks = None

    def finish():
        if noisy:
            _error_reasons(report, cand, reasons)
            _few_results(report, cand, options, reasons)
            if cand.problem() is None and cand.unusable() is None:
                if not compared and (found := cand.results()) is not None:
                    report["candidate"]["results"] = found
                if cand.lock is not None and (found := _never_passed(cand, base_side if compared else None)) is not None:
                    report["never_passed"] = found
            if gatewords.asks_for_a_lock(report):
                report["new_lock"] = gatewords.new_lock(cand.lock, context)
        elif not reasons.blocked() and (code := cand.unusable()) is not None:
            reasons.add(code, "block")
        blocked = reasons.blocked()
        report["verdict"] = "blocked" if blocked else "recorded" if options.record_only else "pass"
        report["code"] = 3 if blocked else 0
        report["trust"] = _trust(report["verdict"], compared, options, context, cand, base_side, checks,
                                 {"all": {item["code"] for item in reasons.items},
                                  "block": {item["code"] for item in reasons.items if item["severity"] == "block"}})
        return report

    # G-1
    problem = cand.problem()
    if problem is not None:
        reasons.add(f"candidate_{problem}", "block", foreign=cand.foreign)
        return finish()
    if cand.lock is not None:
        report["tolerance"]["candidate"] = dict(cand.lock["tolerance"])
    soft = "warn" if options.record_only else "block"
    # G-2
    if options.candidate_commit is not None and cand.head != options.candidate_commit:
        reasons.add("candidate_wrong_commit", soft, head8=_short(cand.head), commit8=options.candidate_commit[:8])
    # G-3
    if cand.info.get("diff_sha256") != EMPTY_SHA256:
        blocks = not (options.allow_dirty or options.record_only)
        reasons.add("candidate_dirty", "block" if blocks else "warn", text=(
            "The candidate plan was recorded with uncommitted changes to tracked files. Commit them and record the runs again. "
            "Or, if a version that is in no commit is good enough, pass --allow-dirty.") if noisy and blocks else None)
    # G-4
    if options.require_timestamp and cand.report["time"]["state"] != "checked":
        state = cand.report["time"]["state"]
        reasons.add("no_timestamp", soft, time=state, text=(
            f"The candidate's newest ledger head has no checked RFC 3161 timestamp (time row: {state}). If you do without "
            "timestamps, pass --no-require-timestamp.") if noisy else None)
    # A good timestamp beside it does not make the file whole: verify gives exit code 3 for it.
    if noisy and receipt.damaged(cand.report["time"]):
        reasons.add("candidate_damaged_timestamp", soft if options.require_timestamp else "warn")
    # An eval grows faster than its lock, and a case that was not compared must not look like one that passed.
    if noisy and (found := cand.not_locked()) is not None:
        reasons.add("cases_not_locked", "warn", new_cases=False, new_lock={"cases": found[0], **gatewords.new_lock(cand.lock, context)},
                    **_text(lambda show: gatewords.not_locked(*found, show)))
    # What a workflow recorded is gone with its machine, or stored without the exports.
    told = gatewords.with_names(lambda show: evaltool.of_receipt(cand.state, "candidate run", show, where == "here")) if noisy else None
    if told:
        reasons.add("tool_disagrees", "note", text=told["detail"], parts=told["parts"])
    # G-5
    if noisy and (why := cand.failures()):
        report["candidate"]["failures"] = why
    if noisy and (code := cand.unusable()) is not None:  # 0.3.7: whatever an option says.
        report["candidate"].update({"results": found} if (found := cand.results()) is not None else {})
        reasons.add(code, "block", **_text(lambda show: gatewords.unusable(code, report["candidate"], "candidate", where, show)))
        return finish()
    counts = cand.counts()
    if counts["failed"] > options.max_failed_runs:
        reasons.add("too_many_failed_runs", soft, failed=counts["failed"], limit=options.max_failed_runs, **(_text(
            lambda show: gatewords.failed_runs(report["candidate"], options.max_failed_runs, where if soft == "block" else None, show)) if noisy else {}))
    report["identical_case_results"] = [{"seq": item["seq"], "same_as": {"side": "candidate", "seq": item["same_as"]}}
                                        for item in cand.report["identical_case_results"]]
    # G-6
    if options.record_only:
        return finish()
    # G-7
    if cand.lock is None and not (noisy and options.score_direction is not None):
        reasons.add("candidate_no_lock", "block", text=(
            "The candidate holds plain scores, and a plain score does not say which way is better. To compare it, pass "
            "--score-direction higher or lower. To see the cases that broke as well, record the results under a lock: "
            "tallylock lock new." if noisy else None))
        return finish()
    # G-8
    if baseline is None:
        reports = stored_reports(store, options.name) if store is not None else []
        value, obj, text = _no_baseline(options, releases, reports)
        if noisy and (branch := _branch(context)) is not None:  # The caller looked at that branch and nowhere else.
            text = (f"There is no receipt recorded by this repository's own run on {branch} for this gate, so nothing was "
                    "compared.")
        report["no_baseline"] = obj
        reasons.add("no_baseline", _NO_BASELINE[options.on_no_baseline][value], no_baseline_text=text)
        return finish()
    # G-9 to G-16
    base_side = _Side(baseline, roots, scores)
    if figures is not None:
        figures["baseline"] = numbers(base_side)
    # With --require-immutable-baseline, anything but a declared "true" counts as mutable and blocks.
    declared, branch = (context or {}).get("baseline_immutable"), _branch(context)
    mutable = ("stated" if declared == "false" else
               "unstated" if options.require_immutable_baseline and declared != "true" else None)
    main = _against(cand, base_side, options, reasons, commit=options.baseline_commit, mutable=mutable,
                    decides=gatewords.decides(context), where=where)
    checks = {"valid": main["valid"], "bound": main["bound"]}
    report["baseline"] = {**main["facts"], "source": "branch" if branch is not None else
                          "release" if options.baseline_commit and not options.baseline_ancestor else "file"}
    report["compare"] = main["compare"]
    report["claims"] = main["claims"]
    compared = main["compare"] is not None and main["compare"]["reason"] is None
    for item in reasons.items:
        if item["code"] == "cases_not_locked":
            older = base_side.counts()["runs"] if compared and main["compare"]["same_plan"] else 0
            item["new_cases"] = compared and base_side.not_locked() is None and cand.same_outside(older)
    if noisy and compared and main["compare"]["same_plan"] and report["candidate"].pop("failures", None):
        if why := cand.failures(base_side.counts()["runs"]):  # The older runs are the baseline's.
            report["candidate"]["failures"] = why
    if main["tolerance"] is not None:
        report["tolerance"] = main["tolerance"]
    elif base_side.lock is not None and base_side.problem() is None:
        report["tolerance"]["baseline"] = dict(base_side.lock["tolerance"])
    report["identical_to_baseline"] = main["identical_to_baseline"]
    if figures is not None and noisy and compared and main["compare"]["same_plan"]:
        figures["candidate"] = numbers(cand, base_side.counts()["runs"])
    elif figures is not None and compared and main["compare"].get("added_cases"):
        figures["candidate"] = cand.numbers(lock=base_side.lock, percent=True)
    if noisy and compared and (days := _days_older(base_side, cand)) is not None:
        report["baseline_days_older"] = days
    if noisy and cand.lock is None and store is not None and (changed := _policy_changed(store, options)):
        reasons.add("policy_changed", "warn", "score", **changed)
    if main["stopped"] and main["compare"] is None:
        return finish()
    # G-17
    if anchor is not None:
        anchor_side = _Side(anchor, roots, scores)
        tag = (context or {}).get("anchor_tag")
        bound = options.anchor_ancestor and options.anchor_commit is not None
        if not bound:
            reasons.add("anchor_wrong_commit", "block")
            result = {"facts": anchor_side.facts(), "compare": None, "claims": _states(None, cand.lock, options.rule)}
        else:
            result = _against(cand, anchor_side, options, reasons, prefix="anchor_", commit=options.anchor_commit, where=where)
        report["anchor"] = {"file_sha256": anchor_side.sha256, "plan_id": result["facts"]["plan_id"],
                            "head": result["facts"]["head"], "tag": tag, "lock8": result["facts"]["lock8"],
                            "compare": result["compare"], "claims": result["claims"],
                            **({"diff_clean": result["facts"]["diff_clean"]} if noisy else {}),
                            **{key: result["facts"][key] for key in ("runs", "failures", "results") if noisy and "failures" in result["facts"]
                               and key in result["facts"]}}
        stopping = [item for item in reasons.items if item["code"] in ("anchor_claim_worse", "anchor_claim_unclear") and item["severity"] == "block"]
        if noisy and branch is not None and stopping:
            report["anchor"]["baseline"] = _on_the_branch(anchor_side, base_side, options)
            _was_worse_already(report["anchor"]["baseline"], stopping)
    # G-18
    if earlier:
        plans = []
        for item in earlier:
            plans.append(_earlier(item, base_side, store, options))
        blocked = sum(plan["blocked"] for plan in plans)
        report["earlier_plans"] = {"count": len(plans), "blocked": blocked,
                                   "plans": [{key: plan[key] for key in ("plan_id", "head", "lock8", "lock_differs",
                                                                          "claims", "stored_verdict")}
                                             for plan in plans]}
        if blocked:
            reasons.add("earlier_plans_blocked", "block" if options.on_earlier_blocked == "block" else "warn",
                        blocked=blocked, count=len(plans))
    return finish()


def _earlier(item: dict, baseline: _Side, store: Path, options: Options) -> dict:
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
    compare = (_noise(baseline.checked(), side.checked(), options) if options.rule == "noise"
               else claimcompare.compare(baseline.data, data))
    stored = [report for report in stored_reports(store, options.name) if report["plan_id"] == plan_id]
    verdict = stored[-1]["verdict"] if stored else None
    differs = compare["reason"] == "different_lock"
    states = None if differs else _states(compare, side.lock, options.rule)
    blocked = verdict == "blocked" or (not differs and any(state == "worse" for state in states.values()))
    lock8 = locks.digest(side.lock)[:8] if isinstance(side.lock, dict) else None
    return {"plan_id": plan_id, "head": item["head"], "lock8": lock8, "lock_differs": differs, "claims": states,
            "stored_verdict": verdict, "blocked": blocked}


# The job summary (5.5) and the terminal lines.

def _exact_visible(text: str) -> str:
    """The escapes of 0.2, which --rule exact keeps: control and bidi characters as \\uXXXX."""
    return _EXACT_ESCAPE.sub(lambda match: f"\\u{ord(match.group()):04x}", text)


def plain(value, limit: int = 200, visible=_exact_visible) -> str:
    """Terminal text from a file: characters a reader cannot see as escapes, at most 200 characters of the source
    text with ... when cut."""
    text = str(value)
    return visible(text if len(text) <= limit else text[:limit - 3] + "...")


def escape(value, limit: int = 200, visible=_exact_visible) -> str:
    """G-S2: the same for Markdown, whose own characters get a backslash."""
    return _MARKDOWN.sub(r"\\\1", plain(value, limit, visible))


def _writers(report: dict) -> tuple:
    """(plain, escape) for this report: the noise rule's, or those of 0.2."""
    if report["format"] == FORMAT:
        return plain, escape
    return partial(plain, visible=gatewords.visible), partial(escape, visible=gatewords.visible)


_STATE_WORDS = {"worse": "worse", "not_worse": "not worse", "unknown": "unknown", "not_comparable": "not comparable",
                "not_compared": "not compared", "disabled": "disabled", "unclear": "unclear"}
_TITLES = gatewords.TITLES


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
    noisy = report["format"] == NOISE_FORMAT
    names = [name for name in report["claims"] if not noisy or report["claims"][name] != "disabled"]

    def runs(side: dict) -> str:
        return gatewords.counted(side["runs"], "run") if noisy else f"{side['runs']} runs"

    def commit(side: dict) -> str:
        return f"{_short(side['head'])}{gatewords.changes(side) if noisy else ''}"

    def states(claims: dict, compare: dict | None) -> dict:
        return {name: gatewords.state_word(compare[name]) if noisy and claims[name] in ("unknown", "not_worse")
                else _STATE_WORDS[claims[name]] for name in names}

    words, rows = states(report["claims"], report["compare"]), []
    for name in names:
        own = numbers.get("candidate", {}).get(name)
        other = numbers.get("baseline", {}).get(name)
        item = (report["compare"] or {}).get(name) or {}
        if noisy and own and other and name in ("pass_rate", "interventions") and None not in item.get("observed", {None: None}).values():
            other, own = ((mean, side[1]) for mean, side in zip(gatewords.between(name, item), (other, own)))
        tolerance = (report["policy"]["score_tolerance"] if name == "score" else
                     (report["tolerance"]["baseline"] or {}).get(_TOLERANCE[name]))
        limit = gatewords.allowed(name, tolerance) if noisy and tolerance is not None else _tolerance_text(name, tolerance)
        rows.append((name, words[name], own, other, limit))
    out = {"rows": rows, "base": None, "cand": None, "earlier": None, "anchor": [], "store": None, "run": None}
    if base is not None:
        if base["source"] == "release":
            tag = context.get("baseline_tag")
            immutable = context.get("baseline_immutable")
            state = ("immutable" if immutable == "true" else "not immutable" if immutable == "false"
                     else "immutability not stated")
            where = f"release {text(tag)}" if tag else "the baseline release"
            lead = f"Baseline: receipt file from {where}, {state}"
        elif base["source"] == "branch":
            lead = f"Baseline: {gatewords.own_run(context['baseline_branch'], base, text)}"
        elif report["format"] == FORMAT:
            lead = "Baseline: a receipt file chosen by the team and committed in the repository"
        else:
            lead = ("Baseline: a file that was given to this check" if base["plan_id"] is None else
                    f"Baseline: {_given(report['policy']['baseline_ancestor'])}")
        if base["plan_id"] is not None:
            out["base"] = (f"{lead}; file SHA-256 {base['file_sha256']}; plan {base['plan_id'][:8]} at commit "
                           f"{commit(base)}; {runs(base)}, {base['completed']} completed, "
                           f"{base['failed']} failed.")
        else:
            out["base"] = f"{lead}; file SHA-256 {base['file_sha256']}."
    if cand["plan_id"] is not None:
        lock = f", set {text(cand['set_name'])}, lock {cand['lock8']}" if cand["lock8"] else ", no lock"
        number = gatewords.number(cand)
        out["cand"] = (f"Candidate: plan {cand['plan_id'][:8]}{number}{',' if number else ''} at commit {commit(cand)}{lock}; "
                       f"{runs(cand)}, {cand['completed']} completed, {cand['failed']} failed; file SHA-256 "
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
        listed = ", ".join(f"{_TITLES[name]} {word}" for name, word in
                           states(anchor["claims"], anchor["compare"]).items())
        out["anchor"].append(f"Anchor: {where}, plan {str(anchor['plan_id'])[:8]}: {listed}.")
        if (None not in (anchor["lock8"], cand["lock8"]) and anchor["lock8"] != cand["lock8"]
                and not (anchor["compare"] or {}).get("added_cases")):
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


def _first_line(report: dict) -> str:
    """The verdict line; with the noise rule it also says better, worse or no clear change (A-5 wording)."""
    line = _VERDICT_LINE[report["verdict"]]
    if report["format"] == FORMAT or report["compare"] is None and gatewords.without_results(report, gatewords.SIDES) is None:
        return line
    return f"{line[:-1]}, {gatewords.headline(report)}."


_SEVERITY = {"block": "Blocked", "warn": "Warning", "note": "Note"}


def _severity(report: dict, item: dict) -> str:
    return _SEVERITY["note" if report["format"] == NOISE_FORMAT and gatewords.old_news(report, item) else item["severity"]]


def _listed(report: dict) -> list[dict]:
    """The reasons as they are shown: with the noise rule, one line when several claims share a sentence, and what blocks
    first. Some stand right under the answer. Equal runs are worth a note only when the answer could come from a run that
    never happened."""
    if report["format"] == FORMAT:
        return report["reasons"]
    quiet = {"anchor_identical_to_baseline"}
    if gatewords.headline(report) != "no clear change" or not gatewords.twins(report):
        quiet.add("identical_to_baseline")
    seen = {}
    for item in report["reasons"]:
        if item["code"] not in gatewords.FIRST and (item["severity"] != "note" or item["code"] not in quiet):
            seen.setdefault((item["code"], item["severity"], item["detail"]), item)
    return gatewords.blocks_first(seen.values())


def summary(report: dict, figures: dict) -> str:
    """G-S1 to G-S3: GitHub-flavored Markdown, at most 900 KiB, with no raw HTML."""
    plain, escape = _writers(report)
    noisy, new = report["format"] == NOISE_FORMAT, gatewords.as_new(gatewords.place(report["context"]))

    def code(value):
        return gatewords.code_span(plain(value))

    release = gatewords.anchor_release(report, code) if noisy else None
    # In a code span GitHub makes no mention or link of a name. 0.2 only had the backslashes.
    parts = _lines(report, figures, code if noisy else escape)
    trust = report["trust"]
    split = 3 if report["baseline"] is not None else 2
    out = [f"## {_first_line(report)}", ""]
    for item in gatewords.first(report["reasons"]):
        out += [f"{_SEVERITY[item['severity']]}: `{item['code']}`. {gatewords.told(item, code, lambda text: escape(text, 10000), release)}", ""]
    out += [*[f"{escape(line, 10000)}" for line in trust[:split]], ""]
    out += ["| Claim | State | Candidate | Baseline | Baseline tolerance |", "|---|---|---|---|---|"]
    for name, state, own, other, tolerance in parts["rows"]:
        cells = [_TITLES[name], state, "" if own is None else f"{own[0]}, worst {own[1]}",
                 "" if other is None else f"{other[0]}, worst {other[1]}", tolerance]
        out.append("| " + " | ".join(escape(cell, 10000) for cell in cells) + " |")
    out.append("")
    if listed := _listed(report):
        def text(value):
            return gatewords.unlinked(escape(value, 10000)) if noisy else escape(value, 10000)
        out += [f"- {_severity(report, item)}: `{item['code']}`. {gatewords.told(item, code, text, release)}" for item in listed]
        out.append("")
    if noisy:
        hint = failures.hint(report["candidate"].get("failures", []))
        for block in [*([line] for line in (*gatewords.dead_runs(report, code), hint) if line), *gatewords.lock_lines(gatewords.news(report), code, gatewords.the_anchor(report, code)),
                      *gatewords.evidence_lines(report["compare"], code, noise.SHOWN_CASES, anchored=report["anchor"] is not None,
                                                runs=gatewords.asks_for_runs(gatewords.headline(report)))]:
            out += [*block, ""]
        if step := gatewords.next_step(report, code, new):
            out += [step, ""]
    old = gatewords.old_baseline(report, new) if noisy else None
    for line in (parts["base"], parts["cand"], old, parts["earlier"]):
        if line:
            out += [line, ""]
    for line in parts["anchor"]:
        out += [line, ""]
    out += [parts["store"], ""]
    if parts["run"]:
        out += [parts["run"], ""]
    out += [escape(line, 10000) for line in trust[split:]]
    head = "\n".join(out).rstrip("\n") + "\n"
    claim = report["candidate"]["claim_set"]
    if claim is None:
        return no_command(head)
    text = plain(claim, len(claim))
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    block = f"\nCandidate claim set:\n\n{fence}text\n{text}\n{fence}\n"
    if len((head + block).encode("utf-8")) > SUMMARY_LIMIT:
        block = "\nThe candidate claim set was left out to keep this summary under 900 KiB.\n"
    return no_command(head + block)


def comment(report: dict) -> str:
    """0.3 A-5: the pull request comment, one screen of Markdown and a fold."""
    return no_command(gatecomment.comment(report, *_writers(report), _NOT_VALID | _NOT_COMPARABLE | {"no_baseline"}))


def _short_trust(report: dict) -> str:
    """What the answer rests on, as one paragraph. The JSON report and the summary have every sentence of it."""
    compared = report["compare"] is not None and report["compare"]["reason"] is None
    return " ".join([*report["trust"][:2], *(["It cannot know whether the baseline was a fair one."] if compared else [])])


def human_lines(report: dict, figures: dict | None = None, files: tuple[str, str] | None = None) -> list[str]:
    """The terminal form of a gate report (render.human), without the lines that say nothing. files: the names of the
    baseline and the candidate."""
    figures, files = figures or {}, files or ("OLD.json", "NEW.json")
    plain, _ = _writers(report)
    parts, new = _lines(report, figures, plain), gatewords.as_new(gatewords.place(report["context"]))
    release = gatewords.anchor_release(report, plain) if report["format"] == NOISE_FORMAT else None

    def said(items):
        return [f"{_severity(report, item)} ({item['code']}): {gatewords.told(item, named, release=release)}" for item in items]

    out = [_first_line(report), *said(gatewords.first(report["reasons"]))]
    for name, state, own, other, tolerance in parts["rows"]:
        line = f"{_TITLES[name]}: {state}"
        if own is not None:
            line += f"; candidate {own[0]}, worst {own[1]}"
        if other is not None:
            line += f"; baseline {other[0]}, worst {other[1]}; tolerance {tolerance}"
        out.append(line + ".")
    out += said(_listed(report))
    if report["format"] == NOISE_FORMAT:
        out += gatewords.dead_runs(report, plain)
        out += gatewords.whole_lists(gatewords.lock_lines(gatewords.news(report), plain, gatewords.the_anchor(report, plain)), ", use --json.")
        out += gatewords.whole_lists(
            gatewords.evidence_lines(report["compare"], plain, gatewords.COMMENT_CASES, anchored=report["anchor"] is not None,
                                     runs=gatewords.asks_for_runs(gatewords.headline(report))),
            f": tallylock compare {' '.join(files)} --claims")
        out.append(gatewords.next_step(report, plain, new))
    earlier = parts["earlier"] if report["earlier_plans"]["count"] else None
    store = parts["store"].removeprefix("Ledger store: not stated.").strip()
    old = gatewords.old_baseline(report, new) if report["format"] == NOISE_FORMAT else None
    out += [parts["base"], parts["cand"], old, earlier, *parts["anchor"], store, parts["run"], _short_trust(report)]
    out.append(f"Exit code {report['code']}: " + ("passed." if report["verdict"] == "pass" else
                                                   "recorded, nothing compared." if report["verdict"] == "recorded"
                                                   else "blocked."))
    return [line for line in out if line]
