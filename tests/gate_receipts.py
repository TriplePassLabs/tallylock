"""Receipt files for the tests of the gate, made from what their runs gave, and the parts of its answer."""
from functools import cache
import importlib.util
from pathlib import Path
import sys

from tallylock import gate


VECTORS = Path(__file__).parent/"vectors"
HERE, WORKFLOW, STORED = None, {"run_id": "7", "ledger_store": "not used by this check"}, {"run_id": "7", "ledger_store": "branch, redacted"}
ON_MAIN = {**WORKFLOW, "baseline_branch": "main"}


def _load(name):
    spec = importlib.util.spec_from_file_location(name, VECTORS/f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


GENERATOR = _load("make_noise_vectors")
GATES = GENERATOR.gates
B, C, A = GATES.BASE_HEAD, GATES.CAND_HEAD, GATES.ANCHOR_HEAD


def rows(*cases):
    """The runs of one side, given case by case: "11011" passed four of five runs. An m is a case without a result, an e an error."""
    return tuple(GENERATOR.rows(*(f"{case}/{case}" for case in cases))[0])


GOOD = rows(*["11111"] * 16)


@cache
def _made(head, good, dead, scores, more):
    more = {key: kept.value for key, kept in more}
    with GENERATOR.base.fixed_forge() as forge:
        files, tag = GENERATOR.Files(forge), more.pop("tag", {B: "b", C: "c", A: "a"}[head])
        return (files.plain(scores, head, extra=[{"exit": 1}] * dead, **more) if scores is not None else
                files.imports(good, head, tag=tag, extra=[*more.pop("extra", ()), *GENERATOR.lost(dead)], **more))


class _Kept:
    """A value that cannot be a key, compared by what it says."""

    def __init__(self, value):
        self.value, self.text = value, repr(value)

    def __hash__(self):
        return hash(self.text)

    def __eq__(self, other):
        return self.text == other.text


def made(head, good=GOOD, *, dead=0, scores=None, **more):
    """A receipt file of a version: its finished runs, and how many more gave no results. scores: those of a plan without a lock. tag: to tell
    the runs of two records apart that gave the same."""
    return _made(head, tuple(good), dead, None if scores is None else tuple(scores), tuple((key, _Kept(value)) for key, value in more.items()))


def judged(now, before=None, context=WORKFLOW, anchor=None, **options):
    if anchor is not None:
        options = {"anchor_commit": A, "anchor_ancestor": True, **options}
    return gate.evaluate(now, gate.Options(require_timestamp=False, **options), baseline=before, anchor=anchor, context=context)


def codes(report):
    return {item["code"]: item["severity"] for item in report["reasons"]}


def said(report, code):
    return [item["detail"] for item in report["reasons"] if item["code"] == code]


def first(report):
    """The first line of the comment."""
    return gate.comment(report).splitlines()[0]


def paragraphs(report):
    """What the comment shows without a click."""
    return gate.comment(report).partition("<details>")[0].strip().split("\n\n")
