"""promptfoo-results-v1 importer cases (docs/roadmap/V0.3_IMPORT_PROFILES.md, section 4)."""
from __future__ import annotations

import copy
import hashlib
import json

from _shared import (Case, LONG, cost, json_negatives, lock, long_decimals, many_keys, matchers, many_separators,
                     raw_lock, replay, score, text)
from make_import_vectors import FIXTURES


PROFILE = "promptfoo-results-v1"
REAL = FIXTURES/"promptfoo"
E = "1-export.json"
IDS = [f"arith-{n}" for n in range(1, 9)]
SUCCESS = score("success", "==")


def part(passed=True, metric=None, *, kind="equals", parts=None, **metadata):
    """One entry of componentResults."""
    item = {"pass": passed, "score": int(passed), "reason": "r", "assertion": {"type": kind, "value": "x"}}
    if metric is not None:
        item["assertion"]["metric"] = metric
    if metadata:
        item["metadata"] = metadata
    if parts is not None:
        item["componentResults"] = parts
    return item


def row(index, passed=True, name=None, *, provider="table", label="", prompt="{{q}}", parts=None, named=None, **extra):
    test = {"vars": {"q": f"{index}+2"}, "assert": [], "options": {}, "metadata": {}}
    if name is not None:
        test["description"] = name
    return {"cost": 0, "id": f"row-{index}", "latencyMs": 1, "namedScores": named or {}, "prompt": {"raw": "2+2", "label": prompt},
            "promptId": "0" * 64, "promptIdx": 0, "provider": {"id": provider, "label": label},
            "response": {"output": "4"}, "score": int(passed), "success": passed, "testCase": test, "testIdx": index,
            "vars": {"q": "2+2"}, "metadata": {}, "failureReason": 0 if passed else 1,
            "gradingResult": {"pass": passed, "score": int(passed), "reason": "r", "componentResults": parts or []}, **extra}


def output(rows, **extra):
    return {"evalId": "eval-4h1-2026-12-22T05:08:56",
            "results": {"version": 3, "timestamp": "2026-12-22T05:08:56.515Z", "prompts": [], "results": rows, "stats": {}},
            "config": {}, "shareableUrl": None, "metadata": {"promptfooVersion": "0.128.0"}, **extra}


def digest(text):
    return "sha256-" + hashlib.sha256(text.encode()).hexdigest()[:32]


def plock(ids, conditions=(SUCCESS,), **extra):
    return lock(PROFILE, ids, list(conditions), **extra)


def cases():
    def real(name):
        return {E: (REAL/name).read_bytes()}
    full = plock(IDS + ["arith-9"], cost=cost("tool_docs"),
                 interventions=matchers({"field": "metadata", "key": "handoff", "equals": "human"}))
    yield Case("pos-real-results", full, real("one-run-1.json"), "completed",
               notes=["arith-3's grading model gave no verdict (metric_error); arith-5's scorer threw, which promptfoo "
                      "records as a failed assertion; arith-6 has no cost; arith-8's provider failed (task_error)"])
    yield Case("pos-real-named-scores", plock(IDS, [score("exact"), score("rubric", ">=", "0.5")]), real("one-run-1.json"),
               "completed", notes=["arith-3's rubric is a grader error; most cases have no rubric (score_missing)"])
    yield Case("pos-real-first-five", plock(IDS), real("first-five.json"), "completed")
    grid = [json.dumps([{"question": q}, p, r], separators=(",", ":")) for q in ("2+2", "3*3")
            for p in ("table-a", "table-b") for r in ("short", "polite")]
    yield Case("pos-real-grid", plock(grid), real("grid.json"), "completed",
               notes=["two providers, two prompts, and tests with no description: the variables name the test"])
    yield Case("pos-real-grid-one-provider-locked", plock([name for name in grid if "table-b" in name]), real("grid.json"),
               "completed", notes=["the four rows of table-a are extra rows"])
    for source in ("any", "human", "automated"):
        yield Case(f"pos-real-rated-by-hand-{source}", plock(["arith-1", "arith-2"], [score("success", "==", source=source)]),
                   real("rated.json"), "completed", notes=["a person marked arith-2 as passed in the web viewer"])
    yield Case("neg-real-repeated-tests", plock(IDS), real("repeat-2.json"), "failed", "import_wrong_shape")
    yield Case("neg-real-cached-answers", plock(IDS), real("cached.json"), "failed", "import_bad_value")
    base = plock(["c1", "c2", "c3"])
    ok = [row(n, name=f"c{n + 1}") for n in range(3)]
    good = output(ok)
    yield Case("pos-all-pass", base, {E: text(good)}, "completed")
    yield Case("pos-missing-case", base, {E: text(output(ok[:2]))}, "completed")
    yield Case("pos-extra-row", base, {E: text(output(ok + [row(3, name="c9")]))}, "completed")
    named = [row(0, name="say hi"), row(1), row(2, name="")]
    bare = row(3)
    del bare["testCase"]["vars"]
    yield Case("pos-names", plock(["say hi", '{"q":"1+2"}', '{"q":"2+2"}', "{}"]), {E: text(output(named + [bare]))},
               "completed", notes=["no description and an empty one: the variables; no variables either: {}"])
    order = row(0, prompt="p")
    order["testCase"]["vars"] = {"\ufb01": 1.50, "\U0001f600": [True, None, 1e2], "a": "\u00e9\n"}
    yield Case("pos-variables-in-normalized-form",
               plock(['{"a":"\u00e9\\n","\U0001f600":[true,null,100],"\ufb01":1.5}']), {E: text(output([order]))}, "completed",
               notes=["object keys sort by UTF-16 units here (RFC 8785), numbers are canonical decimals"])
    long = row(0, name="c1")
    long["testCase"] = {"vars": {"document": "x" * 200}}
    yield Case("pos-long-ids-are-digests", plock([digest('{"document":"' + "x" * 200 + '"}'), digest("two\nlines"),
                                                  digest(" space first")]), {E: text(output(
        [long, row(1, name="two\nlines"), row(2, name=" space first")]))}, "completed")
    yield Case("pos-description-of-128-bytes", plock(["\u00e9" * 64]), {E: text(output([row(0, name="\u00e9" * 64)]))}, "completed")
    yield Case("pos-two-providers-one-prompt", plock(['["c1","Model B",null]', '["c1","openai:gpt-5",null]']), {E: text(output(
        [row(0, name="c1", provider="openai:gpt-5", prompt="p" * 300), row(0, name="c1", label="Model B", prompt="p" * 300)]))},
        "completed", notes=["one long prompt is not part of the case ID; a label hides the id"])
    yield Case("pos-one-provider-two-prompts", plock(['["c1",null,"a"]', '["c1",null,"b \\"quoted\\""]']), {E: text(output(
        [row(0, name="c1", prompt="a"), row(0, False, name="c1", prompt='b "quoted"')]))}, "completed")
    yield Case("pos-long-prompt-labels", plock([digest('["c1",null,"' + "p" * 200 + '"]'), '["c1",null,"q"]']), {E: text(output(
        [row(0, name="c1", prompt="p" * 200), row(0, name="c1", prompt="q")]))}, "completed")
    yield Case("pos-parts-cannot-run-together", plock(['["a","b\\",\\"c","d"]', '["a","b","c\\",\\"d"]']), {E: text(output(
        [row(0, name="a", label='b","c', prompt="d"), row(0, name="a", label="b", prompt='c","d')]))}, "completed")
    broken = {"graderError": True}
    graded = [row(0, False, "c1", parts=[part(), part(False, "rubric", **broken)], named={"exact": 1, "rubric": 0}),
              row(1, False, "c2", parts=[part(False, parts=[part(False, "rubric", **broken)])], named={"exact": 1, "rubric": 0}),
              row(2, True, "c3", parts=[part(False, "other", graderError="yes")], named={"exact": 1, "rubric": 1}),
              row(3, True, "c4", parts=[part(True, "other", **broken)], named={"exact": 1, "rubric": 1})]
    whole = row(4, False, "c5", named={"exact": 1, "rubric": 1})
    whole["gradingResult"]["metadata"] = broken
    ids = ["c1", "c2", "c3", "c4", "c5"]
    for name, rule in (("success", SUCCESS), ("score", score("score")), ("the-named-score", score("rubric")),
                       ("another-named-score", score("exact"))):
        yield Case(f"pos-grader-error-{name}", plock(ids, [rule]), {E: text(output(graded + [whole]))}, "completed")
    values = [row(0, name="c1", named={"m": 1, "success": 1}), row(1, name="c2", named={"m": "high"}),
              row(2, name="c3", named={"m": None}), row(3, name="c4", failureReason=2, named={"m": 1}),
              row(4, name="c5", named={"m": True}, gradingResult=None, response=None, metadata=None)]
    yield Case("pos-error-codes-success", plock(ids), {E: text(output(values))}, "completed",
               notes=["c1 has two items named success: score_ambiguous; c4 is a task error whatever its scores"])
    yield Case("pos-error-codes-named", plock(ids, [score("m")]), {E: text(output(values))}, "completed",
               notes=["pass, score_not_numeric, score_missing, task_error, pass"])
    yield Case("pos-tool-disagreements", plock(["c1", "c2"], [score("score", ">=", "0.8")]), {E: text(output(
        [row(0, True, "c1", score=0.5), row(1, False, "c2", score=0.8)]))}, "completed")
    replies = {"a-known": {"output": "x", "cost": 0.00030000000000000003}, "b-zero": {"cost": 0}, "c-absent": {"output": "x"},
               "d-null": {"cost": None}, "e-no-response": None}
    rows = [row(n, name=name, response=value, cost=0.5) for n, (name, value) in enumerate(replies.items())]
    yield Case("pos-cost-task", plock(list(replies), cost=cost("tool_docs")), {E: text(output(rows))}, "completed",
               notes=["the row's own cost is never read"])
    marks = [row(0, name="c1", metadata={"handoff": "human", "level": 2}), row(1, name="c2", metadata={"level": 2.0}),
             row(2, name="c3")]
    yield Case("pos-interventions", dict(base, interventions=matchers(
        {"field": "metadata", "key": "handoff", "equals": "human"}, {"field": "metadata", "key": "level", "equals": "2"})),
        {E: text(output(marks))}, "completed", notes=["c1 matches twice and counts once"])
    yield Case("pos-ignored-keys", base, {E: text(output([dict(ok[0], zeta=1, Alpha=2), *ok[1:]]))}, "completed")
    yield Case("pos-ignored-keys-cap-64", base, {E: text(output([many_keys(ok[0])]))}, "completed")
    yield Case("pos-nothing-declared", base, {E: text(output(ok, evalId=None, metadata=None))}, "completed")
    yield Case("pos-first-repeat-only", base, {E: text(output([dict(item, repeatIndex=0, repeatGroupId="g") for item in ok]))},
               "completed")
    yield from json_negatives(base, good, E, row_depth=1)
    first = ok[0]
    without = lambda key: {k: v for k, v in first.items() if k != key}  # noqa: E731
    wrong = {"array-top-level": ok, "no-results": {"evalId": "x"}, "results-is-an-array": {"results": ok},
             "version-is-text": output(ok) | {"results": {"version": "3", "results": ok}},
             "rows-are-missing": output(ok) | {"results": {"version": 3}}, "row-is-text": output(["x"]),
             "success-is-null": output([dict(first, success=None)]), "failure-reason-is-3": output([dict(first, failureReason=3)]),
             "failure-reason-is-missing": output([without("failureReason")]), "test-case-is-missing": output([without("testCase")]),
             "vars-is-an-array": output([dict(first, testCase={"vars": []})]),
             "description-is-a-number": output([dict(first, testCase={"description": 1})]),
             "provider-is-text": output([dict(first, provider="table")]), "provider-has-no-id": output([dict(first, provider={"label": "x"})]),
             "provider-label-is-a-number": output([dict(first, provider={"id": "x", "label": 1})]),
             "prompt-has-no-label": output([dict(first, prompt={"raw": "x"})]),
             "named-scores-is-an-array": output([dict(first, namedScores=[])]),
             "grading-is-text": output([dict(first, gradingResult="ok")]), "response-is-text": output([dict(first, response="4")]),
             "metadata-is-an-array": output([dict(first, metadata=[])]),
             "component-is-null": output([row(0, name="c1", parts=[None])]),
             "nested-components-is-an-object": output([row(0, name="c1", parts=[part(parts={})])]),
             "second-repeat": output([dict(first, repeatIndex=1)])}
    for name, value in wrong.items():
        yield Case(f"neg-{name}", base, {E: text(value)}, "failed", "import_wrong_shape")
    for version in (2, 4):
        yield Case(f"neg-results-version-{version}", base, {E: text(
            output(ok) | {"results": {"version": version, "results": ok, "table": {}}})}, "failed", "import_unknown_version")
    yield Case("neg-one-cached-row", base, {E: text(output([*ok[:2], dict(ok[2], response={"cached": True})]))}, "failed",
               "import_bad_value")
    yield Case("pos-cached-is-false", base, {E: text(output([dict(item, response={"cached": False}) for item in ok]))},
               "completed")
    for name, extra in (("eval-id-is-a-number", {"evalId": 7}), ("eval-id-257-characters", {"evalId": "x" * 257}),
                        ("tool-version-is-an-array", {"metadata": {"promptfooVersion": []}})):
        yield Case(f"neg-{name}", base, {E: text(output(ok, **extra))}, "failed", "import_bad_value")
    yield Case("neg-same-description", base, {E: text(output([row(0, name="c1"), row(1, name="c1")]))}, "failed",
               "import_duplicate_case")
    twin = copy.deepcopy(row(0, prompt="p"))
    yield Case("neg-same-variables", base, {E: text(output([twin, dict(twin, testIdx=1)]))}, "failed", "import_duplicate_case")
    yield Case("neg-two-providers-one-name", base, {E: text(output([row(0, name="c1"), row(0, name="c1", label="table")]))},
               "failed", "import_duplicate_case")
    yield Case("neg-no-matching-rows", base, {E: text(output([row(0, name="c8")]))}, "failed", "import_no_rows")
    one = plock(["c1"], cost=cost("tool_docs"))
    for name, value in (("negative", -0.01), ("too-big", 1e9), ("text", "0.01")):
        yield Case(f"neg-cost-{name}", one, {E: text(output([row(0, name="c1", response={"cost": value})]))}, "failed",
                   "import_bad_cost")
    yield Case("neg-too-large-string", base, {E: text(output(ok + [row(3, name="c9", named={"@@LONG@@": 1})]))}, "failed",
               "import_too_large", recipe={"file": E, "expand": ["@@LONG@@", "x", 1024 * 1024 + 1]})
    yield Case("neg-file-over-64-mib", base, {E: text(good)}, "failed", "import_too_large",
               recipe={"file": E, "pad_spaces_to": 64 * 1024 * 1024 + 1})
    yield from replay(base, good, E)
    yield from long_decimals(
        (one, {E: text(output([row(0, name="c1", response={"cost": LONG})]))}),
        (plock(["c1"], interventions=matchers({"field": "metadata", "key": "rate", "equals": "0.1"})),
         {E: text(output([row(0, name="c1", metadata={"rate": LONG})]))}),
        (base, {E: text(dict(good, config={"delay": LONG}))}), exact=True)
    digits = "0.1" + "0" * 29 + "1"
    named = text(output([dict(row(0), testCase={"vars": {"q": LONG}})])).replace(b"0.987654", digits.encode())
    yield Case("pos-id-text-31-digits", plock(['{"q":%s}' % digits]), {E: named}, "completed",
               notes=["the ID text keeps every digit of a variable"])
    yield from many_separators(base, E, text(dict(good, config="@@MANY@@")), at_limit=True)
    other = {"files": ["0" * 64], "run_refs": ["eval-4h1-2026-12-22T05:08:56"]}
    yield Case("replay-same-eval-id-exported-again", base, {E: text(output(ok[:2]))}, "failed", "import_duplicate_export",
               prior=other)
    yield Case("replay-new-eval-id-imports", base, {E: text(output(ok, evalId="eval-new"))}, "completed", prior=other)
    for name, change in (("scope-task_and_eval", {"cost": cost("tool_docs", "task_and_eval")}),
                         ("label-condition", {"pass_rule": {"conditions": [
                             {"name": "success", "source": "any", "label_in": ["yes"]}]}}),
                         ("tag-matcher", {"interventions": matchers({"field": "tag", "equals": "x"})}),
                         ("options", {"options": {"provider": None, "prompt": None}})):
        bad = {**copy.deepcopy(base), **change}
        yield Case(f"lock-refused-{name}", bad, {E: text(good)}, "lock_refused", "lock_invalid", raw_lock=raw_lock(bad))
