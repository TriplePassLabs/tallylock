"""promptfoo-results-v1: the JSON file of `promptfoo eval -o results.json` (docs/roadmap/V0.3_IMPORT_PROFILES.md,
section 4). Written against promptfoo 0.128.0, results version 3."""
from __future__ import annotations

import hashlib
import re

from ..adapters import _json
from ..terminal import example
from . import lock as locks
from ._common import Item, count, declare, fail, is_integer, kind, metadata_hit, shape
from .engine import Model, cost_sum, cost_value


JSON_LINES = False
BOOLEANS = True
RUN_REF = True
RULES_03 = True
FAILED_TEST = 100  # The exit code of an eval that ran to its end while not every test passed.
# EvaluateResult fields in dist/src/index.d.ts; anything else is listed in ignored_keys.
_KNOWN = ("id", "description", "promptIdx", "testIdx", "testCase", "promptId", "provider", "prompt", "vars", "response",
          "error", "failureReason", "success", "score", "latencyMs", "gradingResult", "namedScores", "cost",
          "incurredCost", "metadata", "tokenUsage", "evaluationId", "traceId", "repeatIndex", "repeatGroupId")


def replay_message(seq: int) -> str:
    return (f"This file has the same promptfoo eval ID as attempt {seq}: it is that eval, exported or graded again. "
            "Run promptfoo eval again for a new attempt.")


def hint(reason: str, data: bytes) -> str:
    return {"import_duplicate_case": "Give each test its own short description, and each provider and prompt its own label.",
            "import_no_rows": "With more than one provider or prompt in the file, each name holds them too: --filter-providers and "
                              "--filter-prompts of promptfoo pick one."}.get(reason, "")


def _provider(row) -> str:
    return row["provider"].get("label") or row["provider"]["id"]


def _components(grading) -> list:
    """Every component of a grading result, at any depth."""
    found, stack = [], [grading or {}]
    while stack:
        parts = stack.pop().get("componentResults") or []
        found += parts
        stack += parts
    return found


def _grader_error(part) -> bool:
    metadata = part.get("metadata")
    return isinstance(metadata, dict) and metadata.get("graderError") is True


def _assertion(part) -> dict:
    value = part.get("assertion")
    return value if isinstance(value, dict) else {}


class _Row:
    def __init__(self, row, case_id):
        self.case_id = case_id
        self.keys = list(row)
        self.task_error = row["failureReason"] == 2
        self.success = row["success"]
        self.test, self.prompt = row["testCase"], row["prompt"]["label"]
        self._row = row

    def names(self):
        return ["success", "score", *(self._row.get("namedScores") or ())]

    def items(self, name, source, kind):
        row, grading = self._row, self._row.get("gradingResult") or {}
        parts = _components(grading)
        found = []
        if name in ("success", "score"):
            found.append(Item(row.get(name), any(map(_grader_error, [grading, *parts])),
                              any(_assertion(part).get("type") == "human" for part in parts)))
        named = row.get("namedScores") or {}
        if name in named:
            found.append(Item(named[name], any(_grader_error(part) and _assertion(part).get("metric") == name
                                               for part in parts)))
        return [item for item in found if source == "any" or item.human == (source == "human")]

    def cost(self, scope):
        raw = (self._row.get("response") or {}).get("cost")
        return cost_sum([None if raw is None else cost_value(raw, rounded=True)])

    def interventions(self, matchers):
        return count(matchers, [({"metadata": lambda m: metadata_hit(self._row.get("metadata"), m, exact=True)}, ())])


def _check(row) -> None:
    shape(isinstance(row, dict), "a result is not an object")
    shape(isinstance(row.get("success"), bool), "a result's success is not true or false")
    shape(is_integer(row.get("failureReason")) and row["failureReason"] in (0, 1, 2), "a result's failureReason is not 0, 1 or 2")
    test, provider, prompt = row.get("testCase"), row.get("provider"), row.get("prompt")
    shape(isinstance(test, dict) and isinstance(test.get("description"), (str, type(None)))
          and isinstance(test.get("vars"), (dict, type(None))),
          "a result has no testCase, or its description is not text, or its vars are not an object")
    shape(isinstance(provider, dict) and isinstance(provider.get("id"), str)
          and isinstance(provider.get("label"), (str, type(None))), "a result's provider has no id, or its label is not text")
    shape(isinstance(prompt, dict) and isinstance(prompt.get("label"), str), "a result's prompt has no label")
    for name in ("namedScores", "gradingResult", "response", "metadata"):
        shape(isinstance(row.get(name), (dict, type(None))), f"a result's {name} is not an object")
    stack = [row.get("gradingResult") or {}]
    while stack:
        parts = stack.pop().get("componentResults")
        shape(parts is None or isinstance(parts, list) and all(isinstance(part, dict) for part in parts),
              "componentResults is not an array of objects")
        stack += parts or []


def _case_id(test) -> str:
    """The case ID of one test (4.3): its text, or a digest when that is too long or not text. A long one is never held."""
    if isinstance(test, str):
        text, digest = test, hashlib.sha256(test.encode("utf-8")).hexdigest()
    else:
        text = (_json.normalized(test, exact=True, limit=locks.MAX_CASE_ID_BYTES) or b"").decode("utf-8")
        digest = _json.normalized_sha256([test], exact=True)
    return text if locks.case_id_ok(text) else f"sha256-{digest[:32]}"


def _case_ids(rows: list) -> list[str]:
    """Each row's case ID: the test, with the provider and prompt where the file holds more than one."""
    providers = len({_provider(row) for row in rows}) > 1
    prompts = len({row["prompt"]["label"] for row in rows}) > 1
    found = []
    for row in rows:
        test = row["testCase"].get("description") or row["testCase"].get("vars") or {}
        if providers or prompts:
            test = [test, _provider(row) if providers else None, row["prompt"]["label"] if prompts else None]
        found.append(_case_id(test))
    return found


def parse(values: list, lock: dict) -> Model:
    top = values[0][0]
    kind(isinstance(top, dict) and isinstance(top.get("results"), dict) and is_integer(top["results"].get("version")),
         "a promptfoo file is one JSON object with results. Write it with: promptfoo eval --no-cache -o results.json")
    if top["results"]["version"] != 3:
        fail("import_unknown_version", "this file's results are not version 3. Export it with a current promptfoo: "
             "promptfoo export eval EVAL_ID -o results.json")
    rows = top["results"].get("results")
    kind(isinstance(rows, list), "the file's results.results is not an array")
    for row in rows:
        _check(row)
    kind(not any(is_integer(row.get("repeatIndex")) and row["repeatIndex"] > 0 for row in rows),
         "this file repeats its tests. One attempt runs each test once: run promptfoo eval --repeat 1 --no-cache "
         "-o results.json once for each attempt (tallylock run --repeat N)")
    strings = [name for row in rows for name in row.get("namedScores") or ()]
    model = Model([_Row(row, case_id) for row, case_id in zip(rows, _case_ids(rows))], len(rows), strings,
                  known_keys=frozenset(_KNOWN))
    if len({row["prompt"]["label"] for row in rows}) > 1:
        model.own_text = _own_text(top["results"].get("prompts"))
    cached = sum(1 for row in rows if (row.get("response") or {}).get("cached") is True)
    if cached:
        model.value_errors.append(f"{cached} of {len(rows)} answers came from promptfoo's cache, not from this run. Run "
                                  "again with: promptfoo eval --no-cache -o results.json")
        model.lasting = True
    metadata = top.get("metadata")
    declare(model, "tool_version", metadata.get("promptfooVersion") if isinstance(metadata, dict) else None)
    declare(model, "run_ref", top.get("evalId"))
    return model


def _own_text(prompts) -> frozenset:
    """The labels that hold the text of their prompt: promptfoo puts it there when a prompt has no label of its own."""
    return frozenset(prompt["label"] for prompt in (prompts if isinstance(prompts, list) else ())
                     if isinstance(prompt, dict) and isinstance(prompt.get("label"), str) and isinstance(prompt.get("raw"), str)
                     and prompt["raw"].strip() and prompt["raw"].strip()[:40] in prompt["label"])


def started(values: list) -> list:
    return [values[0]["results"].get("timestamp")]


def advice(model: Model) -> list[str]:
    """Whoever gets a receipt can read the case names, and some of them are what a test asks."""
    rows = [row for row in model.rows if not re.fullmatch(r"sha256-[0-9a-f]{32}", row.case_id)]
    tests = [row.case_id for row in rows if row.test.get("vars") and not row.test.get("description")]
    prompts = [row.case_id for row in rows if row.prompt in model.own_text]
    names = list(dict.fromkeys([*tests, *prompts]))
    if not names:
        return []
    one = len(names) == 1
    held = " or ".join(["the variables of a test" if one else "the variables of your tests"] * bool(tests)
                       + ["the text of a prompt" if one else "the text of your prompts"] * bool(prompts))
    ways = ["give each test a short description"] * bool(tests) + ["record each prompt alone with promptfoo's --filter-prompts"] * bool(prompts)
    return [f"{len(names)} of {len(model.rows)} case names {'holds' if one else 'hold'} {held}{':' if one else ', such as'} "
            f"{example(names[0])}. Everyone who gets the lock, a receipt file or a share link can read {'it' if one else 'them'}, and a pull "
            f"request comment can name {'it' if one else 'them'}. If that must not happen, {', '.join(ways)} and write a new lock."
            + (" A name with the text of a prompt changes with the prompt, and then nothing can be compared." if prompts else "")]
