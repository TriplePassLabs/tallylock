"""cases-jsonl-v1 importer cases (docs/roadmap/V0.3_IMPORT_PROFILES.md, section 2)."""
from __future__ import annotations

import copy
import hashlib
import json

from _shared import Case, LONG, cost, lock, long_decimals, matchers, normalized_sha, raw_lock, reorder, score, text


PROFILE = "cases-jsonl-v1"
E = "1-export.json"
PASS = score("pass", "==")


def lines(*rows) -> bytes:
    return b"".join(json.dumps(row, ensure_ascii=False).encode() + b"\n" for row in rows)


def row(case, passed=True, **extra):
    return {"case": case, "pass": passed, **extra}


def cases():
    base = lock(PROFILE, ["c1", "c2", "c3"], [PASS])
    ok = [row(f"c{n}") for n in range(1, 4)]
    full = lock(PROFILE, ["arith-1", "arith-2", "arith-3", "arith-4"], [PASS], cost=cost("tool_docs"),
                interventions=matchers({"field": "event_name", "equals": "human"}, {"field": "tag", "equals": "escalated"}))
    yield Case("pos-worked-example", full, {E: lines(
        {"case": "arith-1", "pass": True, "scores": {"exact": 1}, "cost_usd": 0.0003, "run": "2026-12-21T09:00:00Z"},
        {"case": "arith-2", "pass": False, "human": True, "tags": ["slow"], "metadata": {"topic": "sums"}},
        {"case": "arith-3", "error": "the tool call timed out", "tags": ["escalated"], "human": 2})}, "completed",
        notes=["arith-3 has two human steps and a matching tag: three interventions; arith-4 is missing"])
    yield Case("pos-all-pass", base, {E: lines(*ok)}, "completed")
    yield Case("pos-one-line", base, {E: lines(ok[0])}, "completed")
    yield Case("pos-one-record-over-several-lines", base, {E: json.dumps(ok[0], indent=2).encode()}, "completed")
    yield Case("pos-blank-lines-and-crlf", base,
               {E: b"\r\n" + lines(*ok).replace(b"\n", b"\r\n \t\r\n")}, "completed")
    yield Case("pos-no-final-newline", base, {E: lines(*ok)[:-1]}, "completed")
    yield Case("pos-nulls-are-absent", lock(PROFILE, ["c1", "c2"], [PASS], cost=cost("lock_declared")), {E: lines(
        {"case": "c1", "pass": True, "scores": None, "error": None, "cost_usd": None, "human": None, "tags": None,
         "metadata": None, "run": None},
        {"case": "c2", "pass": None, "scores": {"pass": True}, "cost_usd": 0})}, "completed",
        notes=["c2 has no pass of its own, so the score named pass is the only item"])
    yield Case("pos-integer-case-ids", lock(PROFILE, ["-7", "0", "12"], [PASS]),
               {E: b'{"case": 12, "pass": true}\n{"case": -0, "pass": false}\n{"case": -7, "pass": true}\n'}, "completed")
    yield Case("pos-extra-row", base, {E: lines(*ok, row("c9"))}, "completed")
    rule = lock(PROFILE, [f"c{n}" for n in range(1, 10)], [score("acc", ">=", "0.5")])
    yield Case("pos-error-codes", rule, {E: lines(
        {"case": "c1", "scores": {"acc": 0.5}}, {"case": "c2", "scores": {"acc": 0.49}}, {"case": "c3", "scores": {}},
        {"case": "c4", "scores": {"acc": None}}, {"case": "c5", "scores": {"acc": "0.9"}},
        {"case": "c6", "scores": {"acc": True}}, {"case": "c7", "scores": {"acc": [1]}},
        {"case": "c8", "scores": {"acc": 1}, "error": "boom"}, {"case": "c9", "scores": {"acc": 1}, "error": ""})},
        "completed", notes=["pass, fail, score_missing, score_missing, score_not_numeric, pass (true is 1), "
                            "score_not_numeric, task_error, pass (an empty error is none)"])
    spelled = [("a", b"1"), ("b", b"1.0"), ("c", b"10e-1"), ("d", b"0.1E+1"), ("e", b"0.99999999999999999999")]
    yield Case("pos-one-value-many-spellings", lock(PROFILE, [name for name, _ in spelled], [score("acc", "==", "1")]),
               {E: b"".join(b'{"case": "%s", "scores": {"acc": %s}}\n' % (name.encode(), value) for name, value in spelled)},
               "completed", notes=["a to d are exactly 1; e is not, though a double would round it to 1"])
    yield Case("pos-integers-over-2-to-the-53", lock(PROFILE, ["9007199254740992", "9007199254740993"], [
        score("n", "==", "9007199254740993")]), {E: b'{"case": 9007199254740993, "scores": {"n": 9007199254740993}}\n'
                                                 b'{"case": 9007199254740992, "scores": {"n": 9007199254740992}}\n'}, "completed")
    yield Case("pos-more-digits-than-a-double", lock(PROFILE, ["c1", "c2"], [score("acc", ">", "0.3")]),
               {E: b'{"case": "c1", "scores": {"acc": 0.30000000000000000001}}\n{"case": "c2", "scores": {"acc": 0.3}}\n'},
               "completed")
    yield Case("pos-pass-twice-is-ambiguous", base, {E: lines(row("c1", scores={"pass": 1}), *ok[1:])}, "completed")
    yield Case("pos-two-conditions-and-disagreements", lock(PROFILE, ["c1", "c2", "c3"], [
        score("acc", ">", "0.3"), score("len", "<=", "10")]), {E: lines(
            row("c1", True, scores={"acc": 0.31, "len": 10}), row("c2", True, scores={"acc": 0.3, "len": 1}),
            row("c3", False, scores={"acc": 1, "len": 2}))}, "completed",
        notes=["c2 and c3 differ from the row's own pass: tool_disagreements 2"])
    costed = [row("c1", cost_usd=0.1 + 0.2), row("c2", False), row("c3", cost_usd=0)]
    for scope in ("task", "task_and_eval"):
        yield Case(f"pos-cost-{scope}", dict(base, cost=cost("tool_docs", scope)), {E: lines(*costed)}, "completed")
    exact = lock(PROFILE, ["c1", "c2", "c3", "c4", "c5"], [PASS], cost=cost("tool_docs"))
    yield Case("pos-cost-rounded-half-even", exact, {E: b"".join(
        b'{"case": "c%d", "pass": true, "cost_usd": %s}\n' % (n + 1, value) for n, value in enumerate(
            [b"0.0000000000000000005", b"0.0000000000000000015", b"0.00000000000000000050000001", b"-0.0", b"3e-5"]))},
        "completed", notes=["0, 0.000000000000000002, 0.000000000000000001, 0 and 0.00003"])
    marks = [row("c1", human=3, tags=["ask", 7, "ask"], metadata={"handoff": "human", "level": 2.50}),
             row("c2", human=False, metadata={"ok": True}), row("c3")]
    yield Case("pos-interventions-each-matcher", dict(base, interventions=matchers(
        {"field": "event_name", "equals": "human"}, {"field": "tag", "equals": "ask"},
        {"field": "metadata", "key": "level", "equals": "2.5"}, {"field": "metadata", "key": "ok", "equals": "true"})),
        {E: lines(*marks)}, "completed", notes=["c1 is 3 human steps and one matching row, however many matchers"])
    yield Case("pos-other-event-name-matches-nothing", dict(base, interventions=matchers(
        {"field": "event_name", "equals": "person"})), {E: lines(*marks)}, "completed")
    yield Case("pos-run-declared", base, {E: lines(row("c1", run="r1"), row("c2"), row("c3", run="r1"))}, "completed")
    yield Case("pos-ignored-keys", base, {E: lines(row("c1", zeta=1, Alpha=2, passed=True), row("c2", é=0), ok[2])},
               "completed")
    yield Case("pos-ignored-keys-cap-64", base,
               {E: lines({**ok[0], **{f"zz-{n:03d}": n for n in range(70)}})}, "completed")
    yield Case("pos-bad-cost-outside-the-lock", dict(base, cost=cost("tool_docs")),
               {E: lines(*ok, row("c9", cost_usd=-1))}, "completed", notes=["only locked cases have their cost read"])
    yield from _malformed(base, ok)
    wrong = {"array-of-objects": json.dumps(ok).encode(), "line-is-a-number": lines(ok[0], 3),
             "no-case": lines({"pass": True}), "case-is-null": lines(row(None)), "case-is-a-boolean": lines(row(True)),
             "case-is-a-decimal": b'{"case": 1.0, "pass": true}\n', "case-has-an-exponent": b'{"case": 1e2, "pass": true}\n',
             "pass-is-a-number": lines(row("c1", 1)), "pass-is-text": lines(row("c1", "true")),
             "scores-is-an-array": lines(row("c1", scores=[1])), "metadata-is-text": lines(row("c1", metadata="x")),
             "error-is-an-object": lines(row("c1", error={"message": "x"})), "run-is-a-number": lines(row("c1", run=1)),
             "tags-is-text": lines(row("c1", tags="slow")), "human-is-negative": lines(row("c1", human=-1)),
             "human-is-a-decimal": lines(row("c1", human=1.5)), "human-is-text": lines(row("c1", human="yes")),
             "no-pass-scores-or-error": lines({"case": "c1", "cost_usd": 1}),
             "pass-scores-and-error-are-null": lines({"case": "c1", "pass": None, "scores": None, "error": None})}
    for name, data in wrong.items():
        yield Case(f"neg-{name}", base, {E: data}, "failed", "import_wrong_shape")
    yield Case("neg-two-runs", base, {E: lines(row("c1", run="r1"), row("c2", run="r2"))}, "failed", "import_bad_value")
    yield Case("neg-run-257-characters", base, {E: lines(row("c1", run="x" * 257))}, "failed", "import_bad_value")
    yield Case("neg-run-trailing-space", base, {E: lines(row("c1", run="r1 "))}, "failed", "import_bad_value")
    yield Case("neg-case-id-129-bytes", base, {E: lines(*ok, row("é" * 64 + "x"))}, "failed", "import_bad_case_id")
    yield Case("neg-case-id-zero-width", base, {E: lines(*ok, row("a​b"))}, "failed", "import_bad_case_id")
    yield Case("neg-case-id-empty", base, {E: lines(*ok, row(""))}, "failed", "import_bad_case_id")
    yield Case("neg-duplicate-case", base, {E: lines(*ok, row("c1", False))}, "failed", "import_duplicate_case")
    yield Case("neg-duplicate-equal-lines", base, {E: lines(*ok, ok[2])}, "failed", "import_duplicate_case")
    yield Case("neg-duplicate-outside-the-lock", base, {E: lines(*ok, row("c9"), row("c9", False))}, "failed",
               "import_duplicate_case")
    yield Case("neg-duplicate-integer-and-text", base, {E: lines(row(5), row("5"))}, "failed", "import_duplicate_case")
    yield Case("neg-no-matching-rows", base, {E: lines(row("c8"))}, "failed", "import_no_rows")
    one = lock(PROFILE, ["c1"], [PASS], cost=cost("tool_docs"))
    for name, value in (("negative", b"-0.01"), ("tiny-negative", b"-1e-30"), ("too-big", b"1e9"), ("text", b'"0.01"'),
                        ("boolean", b"true"), ("rounds-up-to-the-limit", b"999999999.9999999999999999999")):
        yield Case(f"neg-cost-{name}", one, {E: b'{"case": "c1", "pass": true, "cost_usd": ' + value + b"}\n"}, "failed",
                   "import_bad_cost")
    count = dict(base, interventions=matchers({"field": "event_name", "equals": "human"}))
    yield Case("neg-too-many-interventions", count, {E: lines(row("c1", human=1000001))}, "failed", "import_too_large")
    yield Case("pos-a-million-interventions", count, {E: lines(row("c1", human=1000000))}, "completed")
    for name, data in (("case", lines(row("@@LONG@@"))), ("score-name", lines(row("c1", scores={"@@LONG@@": 1}))),
                       ("run", lines(row("c1", run="@@LONG@@")))):
        yield Case(f"neg-too-large-string-{name}", base, {E: data}, "failed", "import_too_large",
                   recipe={"file": E, "expand": ["@@LONG@@", "x", 1024 * 1024 + 1]})
    yield from _line_limits(base, ok)
    yield from _headers(base, ok)
    yield from long_decimals((one, {E: lines(row("c1", cost_usd=LONG))}), (dict(one, cost=None, interventions=matchers(
        {"field": "metadata", "key": "rate", "equals": "0.1"})), {E: lines(row("c1", metadata={"rate": LONG}))}),
        (base, {E: lines(*ok[:2], row("c3", note=LONG))}), exact=True)
    yield from _many_values(base, ok)
    yield Case("neg-file-over-64-mib", base, {E: lines(*ok)}, "failed", "import_too_large",
               recipe={"file": E, "pad_spaces_to": 64 * 1024 * 1024 + 1})
    data = lines(*ok)
    prior = {"files": ["0" * 64], "normalized": [normalized_sha(base, data)]}
    yield Case("replay-same-bytes", base, {E: data}, "failed", "import_duplicate_export",
               prior={"files": [hashlib.sha256(data).hexdigest()]})
    yield Case("replay-other-whitespace-and-key-order", base,
               {E: b"\n".join(json.dumps(reorder(item), separators=(",", ":")).encode() for item in ok)}, "failed",
               "import_duplicate_export", prior=prior)
    yield Case("replay-other-line-order-imports", base, {E: lines(*ok[::-1])}, "completed", prior=prior,
               notes=["the normalized form keeps the order of the lines"])
    yield Case("replay-run-repeats-imports", base, {E: lines(*(dict(item, run="nightly") for item in ok))}, "completed",
               prior={"files": ["0" * 64], "run_refs": ["nightly"]}, notes=["run is chosen by the writer, never compared"])
    for name, change in (("human-source", {"pass_rule": {"conditions": [score("pass", "==", source="human")]}}),
                         ("label-condition", {"pass_rule": {"conditions": [
                             {"name": "pass", "source": "any", "label_in": ["yes"]}]}}),
                         ("span-name-matcher", {"interventions": matchers({"field": "span_name", "equals": "x"})}),
                         ("options", {"options": {"provider": None, "prompt": None}})):
        bad = {**copy.deepcopy(base), **change}
        yield Case(f"lock-refused-{name}", bad, {E: lines(*ok)}, "lock_refused", "lock_invalid", raw_lock=raw_lock(bad))


def _many_values(base, ok):
    """1.4.5: at most 10,000,000 commas and opening brackets outside strings. A line holds 1 MiB, so this takes many."""
    def filler(note, count):
        return lines(*ok) + b"".join(b'{"case": "x%d", "pass": true, "note": %s}\n' % (n, note) for n in range(count))
    yield Case("neg-over-10-million-separators", base, {E: filler(b"[@@MANY@@0]", 20)}, "failed", "import_too_large",
               recipe={"file": E, "expand": ["@@MANY@@", "0,", 500000]})
    yield Case("pos-separators-in-a-string", base, {E: filler(b'"@@MANY@@"', 11)}, "completed",
               recipe={"file": E, "expand": ["@@MANY@@", ",", 1000000]})


def _line_limits(base, ok):
    """1.4.2, steps 1, 4 and 5: 1 MiB a line without its line feed, and one record over several lines up to 1 MiB."""
    mib = 1024 * 1024
    last = json.dumps(row("c9", note="@@LONG@@")).encode()
    fill = mib - len(last) + len(b"@@LONG@@")
    expand = lambda count, char="x": {"file": E, "expand": ["@@LONG@@", char, count]}  # noqa: E731
    for name, data, count, wanted in (
            ("pos-line-of-1-mib", lines(*ok) + last + b"\n", fill, None),
            ("pos-last-line-of-1-mib", lines(*ok) + last, fill, None),
            ("neg-line-over-1-mib", lines(*ok) + last + b"\n", fill + 1, "import_too_large"),
            ("neg-line-over-1-mib-by-its-carriage-return", lines(*ok) + last + b"\r\n", fill, "import_too_large"),
            ("neg-line-over-1-mib-before-a-broken-line", last + b"\n{broken\n", fill + 1, "import_too_large"),
            ("neg-line-over-1-mib-only-line", last, fill + 1, "import_too_large")):
        yield Case(name, base, {E: data}, "completed" if wanted is None else "failed", wanted, recipe=expand(count))
    yield Case("neg-blank-line-over-1-mib", base, {E: lines(*ok) + b"@@LONG@@\n"}, "failed", "import_too_large",
               recipe=expand(mib + 1, " "), notes=["the limit is on every line, blank or not"])
    record = b'{"case": "c1",\n"pass": true,\n"note": "@@LONG@@",\n"more": "' + b"y" * 1000 + b'"}'
    whole = mib - len(record) + len(b"@@LONG@@")
    yield Case("pos-record-over-several-lines-1-mib", base, {E: record}, "completed", recipe=expand(whole))
    yield Case("neg-record-over-several-lines-over-1-mib", base, {E: record}, "failed", "import_malformed_json",
               recipe=expand(whole + 1), notes=["over 1 MiB each line must be a value of its own"])
    yield Case("neg-more-than-a-million-lines", base, {E: b"@@LONG@@"}, "failed", "import_too_large",
               recipe=expand(1000001, "x\n"), notes=["the lines are not JSON: the count comes first"])


def _headers(base, ok):
    """1.4.2, step 2, and 2.3: a first line that only names the run."""
    head, good = b'{"run": "r1"}\n', lines(*ok)
    several = json.dumps(ok[0], indent=2).encode()
    for name, data, notes in (
            ("pos-header", head + good, ["the header is not a row: no extra row and no ignored key"]),
            ("pos-header-and-the-same-run-on-a-row", head + lines(row("c1", run="r1"), *ok[1:]), []),
            ("pos-header-and-an-empty-run-on-a-row", head + lines(row("c1", run=""), *ok[1:]), []),
            ("pos-header-after-blank-lines-with-crlf", b"\r\n \n" + head[:-1] + b" \r\n" + good, []),
            ("pos-header-key-written-with-an-escape", b'{"r\\u0075n": "r1"}\n' + good, []),
            ("pos-header-and-one-row", head + lines(ok[0]), []),
            ("pos-header-and-one-record-over-several-lines", head + several, []),
            ("pos-header-as-tallylock-run-writes-it",
             b'{"run":"2026-12-21T09:00:00.123456Z-0f3a91c25be7d846"}\n' + good, [])):
        yield Case(name, base, {E: data}, "completed", notes=notes)
    for name, data, wanted in (
            ("only-line", head, "import_malformed_json"), ("before-blank-lines", head + b"\n \n", "import_malformed_json"),
            ("twice", head + head + good, "import_wrong_shape"), ("not-first", good + head, "import_wrong_shape"),
            ("empty-run", b'{"run": ""}\n' + good, "import_wrong_shape"),
            ("run-is-a-number", b'{"run": 1}\n' + good, "import_wrong_shape"),
            ("run-is-null", b'{"run": null}\n' + good, "import_wrong_shape"),
            ("with-another-key", b'{"run": "r1", "note": 1}\n' + good, "import_wrong_shape"),
            ("over-several-lines", b'{\n"run": "r1"\n}', "import_wrong_shape"),
            ("over-several-lines-before-rows", b'{\n"run": "r1"\n}\n' + good, "import_malformed_json"),
            ("before-an-array", head + json.dumps(ok, indent=1).encode(), "import_wrong_shape"),
            ("before-a-byte-order-mark", head + b"\xef\xbb\xbf" + good, "import_malformed_json"),
            ("same-key-twice", b'{"run": "r1", "run": "r1"}\n' + good, "import_malformed_json"),
            ("another-run-on-a-row", head + lines(*ok[:2], row("c3", run="r2")), "import_bad_value"),
            ("run-257-characters", b'{"run": "' + b"x" * 257 + b'"}\n' + good, "import_bad_value"),
            ("run-trailing-space", b'{"run": "r1 "}\n' + good, "import_bad_value"),
            ("no-matching-rows", head + lines(row("c8")), "import_no_rows")):
        yield Case(f"neg-header-{name}", base, {E: data}, "failed", wanted)
    prior = {"files": [hashlib.sha256(good).hexdigest()], "normalized": [normalized_sha(base, good)]}
    yield Case("replay-same-rows-under-a-new-header-imports", base, {E: head + good}, "completed", prior=prior)
    yield Case("replay-same-header-other-whitespace", base, {E: b'{"run":"r1"}\r\n' + good}, "failed", "import_duplicate_export",
               prior={"files": ["0" * 64], "normalized": [normalized_sha(base, head + good)]})


def _malformed(base, ok):
    """Check 4, with the one-value and JSON Lines readings of 1.4."""
    good = lines(*ok)

    def nested(depth):
        return b'{"case": "c9", "pass": true, "metadata": ' + b'{"k": ' * (depth - 1) + b"1" + b"}" * depth + b"\n"
    yield Case("pos-depth-128", base, {E: good + nested(128)}, "completed")
    for name, data in (
            ("neg-depth-129", good + nested(129)), ("neg-empty-file", b""), ("neg-only-blank-lines", b" \n\t\r\n"),
            ("neg-bom", b"\xef\xbb\xbf" + good), ("neg-not-utf8", good.replace(b"c2", b"c\xff")),
            ("neg-duplicate-key", good + b'{"case": "c9", "pass": true, "pass": false}\n'),
            ("neg-duplicate-key-escaped", b'{"case": "c1", "pass": true, "p\\u0061ss": false}\n'),
            ("neg-lone-surrogate", good + b'{"case": "c9", "pass": true, "note": "\\ud800"}\n'),
            ("neg-nan", good + b'{"case": "c9", "pass": true, "cost_usd": NaN}\n'),
            ("neg-infinity", b'{"case": "c1", "pass": true, "cost_usd": -Infinity}\n'),
            ("neg-number-out-of-range", good + b'{"case": "c9", "pass": true, "cost_usd": 1e61}\n'),
            ("neg-zero-out-of-range", good + b'{"case": "c9", "pass": true, "cost_usd": 0e61}\n'),
            ("neg-number-401-characters", good + b'{"case": "c9", "pass": true, "cost_usd": 0.%s}\n' % (b"1" * 399)),
            ("neg-carriage-return-alone", good.replace(b"\n", b"\r")), ("neg-leading-zero", good + b'{"case": 01, "pass": true}\n'),
            ("neg-two-objects-on-one-line", good.replace(b"}\n{", b"}{", 1)),
            ("neg-half-a-line", good[:-8]), ("neg-trailing-comma", good.replace(b"}\n", b"},\n"))):
        yield Case(name, base, {E: data}, "failed", "import_malformed_json")
    yield Case("pos-number-at-the-limits", base, {E: good + b'{"case": "c9", "pass": true, "a": 1e60, "b": 1e-60, '
               b'"c": 0e60, "d": 0.%s}\n' % (b"1" * 398)}, "completed")
