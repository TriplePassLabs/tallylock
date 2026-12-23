"""The 0.3 import profiles: cases-jsonl-v1, inspect-log-v1 and promptfoo-results-v1, around their shared vectors."""
from decimal import Decimal, localcontext
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import pytest

from tallylock import canonical, claims, cli, importrow, ledger, started
from tallylock.adapters import _json, import_inspect
from tallylock.errors import TallyLockError
from tallylock.imports import case_ids_from, engine, lock as locks, name_run, normalized_sha256, profile, run
from test_ledger import FakeGit


FIXTURES = Path(__file__).parent/"fixtures"/"imports"
VECTORS = Path(__file__).parent/"vectors"
NEW = ("cases-jsonl-v1", "inspect-log-v1", "promptfoo-results-v1")
EXACT = {"conditions": [{"name": "exact", "source": "any", "test": ">=", "value": "1"}]}
PASS = {"conditions": [{"name": "pass", "source": "any", "test": "==", "value": "1"}]}


def lines(*rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "_repo", lambda: tmp_path/"repo")
    monkeypatch.setattr(ledger, "_git", FakeGit())
    (tmp_path/"repo").mkdir()
    return tmp_path


def call(capsys, *argv):
    code = cli.main([*argv, "--json"] if "--" not in argv else list(argv))
    found = capsys.readouterr().out.splitlines()
    assert len(found) == 1
    return code, json.loads(found[0])


def test_every_profile_is_known_everywhere():
    from tallylock.capabilities import capabilities
    assert list(locks.PROFILES) == cli.PROFILES
    option = next(item for command in capabilities()["commands"] if command["name"] == "lock new"
                  for item in command["options"] if item["flags"] == ["--profile"])
    assert option["choices"] == cli.PROFILES
    assert {name for name in locks.PROFILES if profile(name).RUN_REF} == set(locks.RUN_REF_PROFILES)
    for name in cli.PROFILES:
        assert f"|{name}|" in f"|{claims._PROFILES}|"


def test_numbers_keep_every_digit_whatever_the_decimal_context():
    """The three profiles of 0.3 write every digit. The five of 0.2 keep the 28 digits that 0.2.0 kept."""
    text = "0.1234567890123456789012345678901234567890"
    with localcontext() as context:
        context.prec = 5
        assert _json.decimal_text(Decimal(text + "00"), exact=True) == text[:-1]
        assert _json.decimal_text(Decimal(text + "00")) == "0.1234567890123456789012345679"
        long = [Decimal("12345678901234567890123456789012.50"), 12345678901234567890123456789012]
        assert _json.normalized(long, exact=True) == b"[12345678901234567890123456789012.5,12345678901234567890123456789012]"
        assert _json.normalized(long) == b"[12345678901234567890123456790000,12345678901234567890123456789012]"
        assert _json.decimal_text(Decimal("1200E+3")) == "1200000" and _json.decimal_text(Decimal("-0.0")) == "0"
        assert engine.cost_value(Decimal("0.0000000000000000015"), rounded=True) == Decimal("0.000000000000000002")
        assert engine.value_text(Decimal("0.1000000000000000000000000000001")) == "0.1"
    # A cost of a 0.2 profile that 0.2.0 took, and one that it refused.
    assert engine.cost_value(Decimal("1.000000000000000000000000000001")) == Decimal("1.000000000000000000000000000001")
    with pytest.raises(engine.ImportFailure) as caught:
        engine.cost_value(Decimal("1.0000000000000000001"))
    assert caught.value.reason == "import_bad_cost"


@pytest.mark.parametrize("name", cli.PROFILES)
def test_an_import_and_the_reading_of_an_earlier_receipt_give_one_digest(name):
    """And only the three new profiles tell two numbers apart that are equal in their first 28 digits."""
    long = [normalized_sha256({"profile": name}, b"[0.1%s%d]" % (b"0" * 29, last)) for last in (1, 2)]
    assert (long[0] != long[1]) is (name in cli.PROFILES[-3:])
    case = VECTORS/"import"/name/"pos-cost-31-digits"
    lock, data = locks.loads((case/"lock.json").read_bytes()), [path.read_bytes() for path in sorted(case.glob("[12]-*"))]
    assert run(lock, data).normalized_sha256 == normalized_sha256(lock, data[0])


def test_the_three_constants_are_read_for_inspect_only():
    found = _json.loads(b"[NaN, Infinity, -Infinity]", constants=True)
    assert [item.name for item in found] == ["NaN", "Infinity", "-Infinity"]
    assert _json.normalized(found) == b"[NaN,Infinity,-Infinity]"
    assert engine.value_text(found[0]) is None and not engine.is_number(found[0])
    for data in (b"NaN", b"[-Infinity]"):
        with pytest.raises(TallyLockError):
            _json.loads(data)
    for text in (b"nan", b"-NaN", b"+Infinity"):
        with pytest.raises(TallyLockError):
            _json.loads(text, constants=True)


def test_ten_thousand_cases_and_more_than_a_million_rows(monkeypatch):
    names = [f"case-{n:05d}" for n in range(10000)]
    lock = locks.build("cases-jsonl-v1", names, "big", PASS)
    data = lines(*({"case": name, "pass": n % 2 == 0} for n, name in enumerate(names)))
    results = canonical.loads(run(lock, [data]).case_results)
    assert results["aggregate"] == {"numerator": 5000, "denominator": 10000}
    monkeypatch.setattr(engine, "MAX_ITEMS", 9999)
    outcome = run(lock, [data])
    assert outcome.reason == "import_too_large"


def test_inspect_events_count_toward_the_row_limit(monkeypatch):
    lock = locks.build("inspect-log-v1", ["arith-1"], "set", EXACT)
    data = (FIXTURES/"inspect"/"run-1.json").read_bytes()
    log = json.loads(data)
    count = len(log["samples"]) + sum(len(sample["events"]) for sample in log["samples"])
    monkeypatch.setattr(engine, "MAX_ITEMS", count)
    assert run(lock, [data]).reason is None
    monkeypatch.setattr(engine, "MAX_ITEMS", count - 1)
    assert run(lock, [data]).reason == "import_too_large"


@pytest.mark.parametrize("name, files, expected", [
    ("inspect-log-v1", [b"PK\x03\x04rest"], "inspect log convert --to json --output-dir converted LOG.eval"),
    ("inspect-log-v1", ["inspect/two-epochs.json"], "inspect eval TASK --epochs 1 --log-format json"),
    ("inspect-log-v1", ["inspect/no-samples.json"], "without --no-log-samples"),
    ("promptfoo-results-v1", ["promptfoo/repeat-2.json"], "promptfoo eval --repeat 1 --no-cache -o results.json"),
    ("promptfoo-results-v1", ["promptfoo/cached.json"], "2 of 2 answers came from promptfoo's cache"),
    ("cases-jsonl-v1", [b'[{"case": "a", "pass": true}]'], "Write one JSON object a line"),
    ("cases-jsonl-v1", [b'{"case": "a", "pass": true}\n{"case": "a", "pass": true}'], "Write a new file for each run"),
    ("cases-jsonl-v1", [b'{"case": "a"}'], 'row 1 has none of "pass", "scores" and "error"')])
def test_a_refusal_names_the_way_out(name, files, expected):
    lock = locks.build(name, ["a"], "set", PASS)
    files = [item if isinstance(item, bytes) else (FIXTURES/item).read_bytes() for item in files]
    outcome = run(lock, files)
    assert outcome.reason is not None and expected in outcome.message


def _json_with(source, change):
    value = json.loads((FIXTURES/source).read_bytes())
    return json.dumps(change(value) or value).encode()


def _status(value):
    return lambda log: log.update(status=value)


@pytest.mark.parametrize("name, data, reason, lasting", [
    # The command or the tests are the cause, so the next run gives the same.
    ("promptfoo-results-v1", b'{"testCases": []}', "import_wrong_shape", True),
    ("promptfoo-results-v1", b"[]", "import_wrong_shape", True),
    ("promptfoo-results-v1", "promptfoo/repeat-2.json", "import_wrong_shape", True),
    ("promptfoo-results-v1", "promptfoo/cached.json", "import_bad_value", True),
    ("promptfoo-results-v1", _json_with("promptfoo/one-run-1.json", lambda top: top["results"].update(version=4)), "import_unknown_version", True),
    ("promptfoo-results-v1", _json_with("promptfoo/one-run-1.json", lambda top: top["results"].update(results=None)), "import_wrong_shape", True),
    ("inspect-log-v1", b"PK\x03\x04rest", "import_malformed_json", True),
    ("inspect-log-v1", b"{}", "import_wrong_shape", True),
    ("inspect-log-v1", b'{"version": 1}', "import_unknown_version", True),
    ("inspect-log-v1", b'{"version": 2}', "import_wrong_shape", True),
    ("inspect-log-v1", "inspect/two-epochs.json", "import_wrong_shape", True),
    ("inspect-log-v1", "inspect/no-samples.json", "import_wrong_shape", True),
    ("cases-jsonl-v1", b'[{"case": "a", "pass": true}]', "import_wrong_shape", True),
    ("cases-jsonl-v1", b'{"id": "a", "pass": true}\n{"id": "b", "pass": true}', "import_wrong_shape", True),
    ("cases-jsonl-v1", b'{"case": "a", "pass": true}\n{"case": "a", "pass": true}', "import_duplicate_case", True),
    ("cases-jsonl-v1", b'{"run": "1"}\n{"case": "a", "pass": true}\n{"case": "b", "pass": true, "run": "2"}', "import_bad_value", True),
    ("cases-jsonl-v1", b'{"case": "", "pass": true}', "import_bad_case_id", True),
    ("cases-jsonl-v1", b'{"case": "x", "pass": true}', "import_no_rows", True),
    ("deepeval-test-run-v1", b"[]", "import_wrong_shape", True),
    ("deepeval-test-run-v1", "deepeval/latest_test_run.json", "import_wrong_shape", True),
    ("deepeval-test-run-v1", b'{"test_cases": []}', "import_unknown_version", True),
    ("deepeval-test-run-v1", b'{"results": []}', "import_wrong_shape", True),
    ("phoenix-experiment-v1", b"{}", "import_wrong_shape", True),
    ("phoenix-experiment-v1", b'[{"experiment_id": "x"}]', "import_unknown_version", True),
    ("langsmith-runs-v1", b"{}", "import_wrong_shape", True),
    ("braintrust-events-v1", b"{}", "import_wrong_shape", True),
    ("braintrust-events-v1", b'{"events": {}}', "import_wrong_shape", True),
    ("otlp-json-v1", b'{"resource_spans": []}', "import_unknown_version", True),
    # The next run can be different.
    ("promptfoo-results-v1", b'{"results": {"version": 3, "results": [', "import_malformed_json", False),
    ("promptfoo-results-v1", b"", "import_malformed_json", False),
    ("promptfoo-results-v1", b"<!DOCTYPE html><html>502 Bad Gateway</html>", "import_malformed_json", False),
    ("promptfoo-results-v1", _json_with("promptfoo/one-run-1.json", lambda top: top["results"].update(results=[])), "import_no_rows", False),
    ("promptfoo-results-v1", _json_with("promptfoo/one-run-1.json", lambda top: top["results"]["results"][0].update(success=None)),
     "import_wrong_shape", False),
    ("inspect-log-v1", _json_with("inspect/no-samples.json", _status("error")), "import_wrong_shape", False),
    ("inspect-log-v1", _json_with("inspect/run-1.json", _status("started")), "import_bad_value", False),
    ("inspect-log-v1", _json_with("inspect/run-1.json", lambda log: log.update(samples=[])), "import_no_rows", False),
    ("cases-jsonl-v1", b'{"case": "a", "pass": true}\n{"case": "b", "pa', "import_malformed_json", False),
    ("cases-jsonl-v1", b'{"case": "a", "pass": true}\n{"id": "b", "pass": true}', "import_wrong_shape", False),
    ("cases-jsonl-v1", b'{"case": "a"}', "import_wrong_shape", False),
    ("deepeval-test-run-v1", b'{"testCases": []}', "import_no_rows", False),
    ("deepeval-test-run-v1", b'{"testCases": [{"name": "a"}]}', "import_wrong_shape", False),
])
def test_what_the_next_run_would_give_again_is_told_from_what_can_change(name, data, reason, lasting):
    options = {"case_id_attribute": "id", "cost_attribute": None} if name == "otlp-json-v1" else None
    lock = locks.build(name, ["a", "b"], "set", PASS, options=options)
    outcome = run(lock, [data if isinstance(data, bytes) else (FIXTURES/data).read_bytes()])
    assert (outcome.reason, outcome.lasting) == (reason, lasting), outcome.message


def test_no_locked_case_names_one_of_each_side():
    """A second prompt renames every case, and so does a description. Both sides show how."""
    lock = locks.build("promptfoo-results-v1", ['{"question":"2+2"}', '{"question":"3*3"}'], "set", PASS)
    outcome = run(lock, [(FIXTURES/"promptfoo"/"grid.json").read_bytes()])
    assert outcome.message == (
        "no row in this export names a locked case. It has '[{\"question\":\"2+2\"},\"table-b\",\"short\"]' and 7 more, and the lock has "
        "'{\"question\":\"2+2\"}' and 1 more. Is it the right file? If it is, write a new lock for its names with: tallylock lock new. With more "
        "than one provider or prompt in the file, each name holds them too: --filter-providers and --filter-prompts of promptfoo pick one.")
    one = locks.build("cases-jsonl-v1", ["a"], "set", PASS)
    assert run(one, [b'{"case": "x", "pass": true}']).message == (
        "no row in this export names a locked case. It has x, and the lock has a. Is it the right file? If it is, write a new lock for its names "
        "with: tallylock lock new")
    # A trace without the attribute that the lock asks for has no name at all, and a file without rows has none either.
    spans = {"resourceSpans": [{"scopeSpans": [{"spans": [{"traceId": "a" * 32, "spanId": "b" * 16, "name": "run"}]}]}]}
    traces = locks.build("otlp-json-v1", ["a"], "set", PASS, options={"case_id_attribute": "id", "cost_attribute": None})
    outcome = run(traces, [json.dumps(spans).encode()])
    assert (outcome.reason, outcome.lasting) == ("import_no_rows", True) and outcome.message == "no row in this export names a case. Is it the right file?"
    assert run(traces, [b'{"resourceSpans": []}']).message == "this export has no results at all, so no case has one"


def test_the_older_declared_only_inspect_reader_still_reads_a_current_log():
    records = import_inspect(FIXTURES/"inspect"/"first-two.json", scorer="exact")
    assert records[0]["trust"] == "declared" and records[0]["score"] == {"numerator": 1, "denominator": 1}


def test_two_equal_runs_of_a_cases_file_need_a_run_value(repo, capsys):
    rows = [{"case": "a", "pass": True}, {"case": "b", "pass": False}]
    (repo/"one.jsonl").write_bytes(lines(*rows))
    code, report = call(capsys, "lock", "new", "--profile", "cases-jsonl-v1", "--cases-from", str(repo/"one.jsonl"),
                        "--name", "set", "--out", str(repo/"lock.json"))
    assert code == 0 and report["warnings"] == []
    assert locks.loads((repo/"lock.json").read_bytes())["pass_rule"] == PASS
    args = ("--lock", str(repo/"lock.json"), "--no-anchor", "--no-tsa")
    assert call(capsys, "import", "cases-jsonl-v1", str(repo/"one.jsonl"), *args)[0] == 0
    code, report = call(capsys, "import", "cases-jsonl-v1", str(repo/"one.jsonl"), *args, "--check")
    assert code == 2 and report["reason"] == "import_duplicate_export" and '"run" value' in report["message"]
    (repo/"two.jsonl").write_bytes(lines(*(dict(row, run="second") for row in rows)))
    code, report = call(capsys, "import", "cases-jsonl-v1", str(repo/"two.jsonl"), *args)
    assert code == 0 and report["score"] == {"numerator": 1, "denominator": 2}


@pytest.mark.parametrize("name, first, again", [("inspect-log-v1", "inspect/run-2.json", "inspect/edited.json"),
                                                ("promptfoo-results-v1", "promptfoo/one-run-2.json", "promptfoo/rated.json")])
def test_the_same_run_scored_again_is_a_replay_at_import_and_in_the_import_row(repo, capsys, name, first, again):
    lock = locks.build(name, ["arith-1", "arith-2"], "set", EXACT)
    (repo/"lock.json").write_bytes(canonical.dumps(lock))
    args = ("--lock", str(repo/"lock.json"), "--no-anchor", "--no-tsa")
    assert call(capsys, "import", name, str(FIXTURES/first), *args)[0] == 0
    code, report = call(capsys, "import", name, str(FIXTURES/again), *args)
    assert code == 3 and report["reason"] == "import import_duplicate_export"
    # A hand-built ledger with both as completed attempts fails I8 (1.2).
    data = [run(lock, [(FIXTURES/item).read_bytes()]).case_results for item in (first, again)]
    values = [canonical.loads(item) for item in data]
    results = [{"inventory": {item["path"]: {"role": "import-source", "sha256": item["sha256"], "bytes": item["bytes"]}
                              for item in value["source"]["files"]}} for value in values]
    row = importrow.check({"metadata": {"tallylock_plan": {"lock": lock}}}, [{"outcome": "completed"}] * 2, results, data)
    assert (row["state"], row["reason"], row["seq"], row["field"]) == (
        "inconsistent", "case_results_duplicate_source", 2, "source.declared.run_ref")


def new_lock(capsys, repo, name, export, *extra):
    (repo/"new.json").unlink(missing_ok=True)
    return call(capsys, "lock", "new", "--profile", name, "--cases-from", str(export), "--name", "set",
                "--out", str(repo/"new.json"), *extra)


def test_lock_new_shows_a_pass_rule_when_it_needs_one(repo, capsys):
    code, report = new_lock(capsys, repo, "inspect-log-v1", FIXTURES/"inspect"/"run-1.json")
    text = json.dumps(report)
    assert code == 2 and not (repo/"new.json").exists()
    assert "--pass-rule rule.json" in text and "concise" in text and "exact" in text and "rubric/tone" in text
    (repo/"scores.jsonl").write_bytes(lines({"case": "a", "scores": {"accuracy": 1}}))
    code, report = new_lock(capsys, repo, "cases-jsonl-v1", repo/"scores.jsonl")
    assert code == 2 and "accuracy" in json.dumps(report) and "no row has" in json.dumps(report)
    (repo/"cases.json").write_text('["a"]')
    code, report = call(capsys, "lock", "new", "--profile", "deepeval-test-run-v1", "--cases", str(repo/"cases.json"),
                        "--name", "set", "--out", str(repo/"new.json"))
    assert code == 2 and "--pass-rule rule.json" in json.dumps(report)
    code, report = call(capsys, "lock", "new", "--profile", "promptfoo-results-v1", "--cases", str(repo/"cases.json"),
                        "--name", "set", "--out", str(repo/"new.json"))
    assert code == 0 and locks.loads((repo/"new.json").read_bytes())["pass_rule"]["conditions"][0]["name"] == "success"


def test_lock_new_warns_about_what_would_go_wrong_on_the_first_import(repo, capsys):
    rule = repo/"rule.json"
    rule.write_text(json.dumps({"conditions": [{"name": "exakt", "source": "any", "test": ">=", "value": "1"}]}))
    code, report = new_lock(capsys, repo, "inspect-log-v1", FIXTURES/"inspect"/"run-1.json", "--pass-rule", str(rule))
    assert code == 0 and 'No row of the reference file has a score named "exakt"' in report["warnings"][0]
    code, report = new_lock(capsys, repo, "promptfoo-results-v1", FIXTURES/"promptfoo"/"cached.json")
    assert code == 0 and "--no-cache" in " ".join(report["warnings"])
    code, report = new_lock(capsys, repo, "promptfoo-results-v1", FIXTURES/"promptfoo"/"one-run-1.json")
    assert code == 0 and report["warnings"] == [] and report["case_count"] == 8
    log = json.loads((FIXTURES/"inspect"/"first-two.json").read_text())
    for number, sample in enumerate(log["samples"], 1):
        sample["id"] = number
    (repo/"numbered.json").write_text(json.dumps(log))
    rule.write_text(json.dumps(EXACT))
    code, report = new_lock(capsys, repo, "inspect-log-v1", repo/"numbered.json", "--pass-rule", str(rule))
    assert code == 0 and "automatic numbers" in report["warnings"][0]
    grid = json.loads((FIXTURES/"promptfoo"/"grid.json").read_text())
    for row in grid["results"]["results"]:
        row["testCase"]["vars"]["document"] = "x" * 200
    (repo/"long.json").write_text(json.dumps(grid))
    code, report = new_lock(capsys, repo, "promptfoo-results-v1", repo/"long.json")
    assert code == 0 and "8 case IDs are digests" in report["warnings"][0]


READERS = "Everyone who gets the lock, a receipt file or a share link can read them, and a pull request comment can name them."


def promptfoo_file(change=lambda row: None, source="one-run-1.json", prompts=None):
    """A recorded promptfoo file with each row changed, and with other labels for its prompts."""
    output = json.loads((FIXTURES/"promptfoo"/source).read_text())
    for row in output["results"]["results"]:
        change(row)
        row["prompt"]["label"] = (prompts or {}).get(row["prompt"]["label"], row["prompt"]["label"])
    for prompt in output["results"]["prompts"]:
        prompt["label"] = (prompts or {}).get(prompt["label"], prompt["label"])
    return json.dumps(output)


def without_description(*names):
    def change(row):
        if not names or row["testCase"]["description"] in names:
            del row["testCase"]["description"]
    return change


# promptfoo gives a prompt without a label its own text as the label, and one from a file the name of the file and its text.
OWN_TEXT = {"short": "{{question}}", "polite": "prompts/polite.txt: Please work out {{question}}."}


@pytest.mark.parametrize("data, said", [
    (promptfoo_file(without_description()), "8 of 8 case names hold the variables of your tests, such as '{\"question\":\"2+2\"}'. "
     f"{READERS} If that must not happen, give each test a short description and write a new lock."),
    (promptfoo_file(without_description("arith-2")), "1 of 8 case names holds the variables of a test: '{\"question\":\"3*3\"}'. Everyone who gets "
     "the lock, a receipt file or a share link can read it, and a pull request comment can name it. If that must not happen, give each test "
     "a short description and write a new lock."),
    # Two providers and two prompts with labels of the user's own.
    (promptfoo_file(source="grid.json"), "8 of 8 case names hold the variables of your tests, such as "
     f"'[{{\"question\":\"2+2\"}},\"table-b\",\"short\"]'. {READERS} If that must not happen, give each test a short description and write a "
     "new lock."),
    (promptfoo_file(lambda row: row["testCase"].update(description="sum " + row["vars"]["question"]), "grid.json", OWN_TEXT),
     f"8 of 8 case names hold the text of your prompts, such as '[\"sum 2+2\",\"table-b\",\"{{{{question}}}}\"]'. {READERS} If that must not "
     "happen, record each prompt alone with promptfoo's --filter-prompts and write a new lock. A name with the text of a prompt changes with "
     "the prompt, and then nothing can be compared."),
    (promptfoo_file(source="grid.json", prompts={"polite": OWN_TEXT["polite"]}), "8 of 8 case names hold the variables of your tests or the text of "
     f"your prompts, such as '[{{\"question\":\"2+2\"}},\"table-b\",\"short\"]'. {READERS} If that must not happen, give each test a short "
     "description, record each prompt alone with promptfoo's --filter-prompts and write a new lock. A name with the text of a prompt changes "
     "with the prompt, and then nothing can be compared."),
    # One prompt is not a part of the name, whatever its label is. A test without variables has nothing to show.
    (promptfoo_file(), None),
    (promptfoo_file(lambda row: row["testCase"].update(description=None, vars=None) if row["testCase"]["description"] == "arith-1" else None), None),
])
def test_lock_new_says_that_everyone_can_read_names_built_from_a_test(repo, capsys, data, said):
    (repo/"results.json").write_text(data)
    code, report = new_lock(capsys, repo, "promptfoo-results-v1", repo/"results.json")
    assert code == 0 and report["warnings"] == ([] if said is None else [said])


def test_a_digest_shows_nothing_and_is_not_counted(repo, capsys):
    def change(row):
        without_description()(row)
        if row["vars"]["question"] != "2+2":
            row["testCase"]["vars"]["document"] = "x" * 200
    (repo/"results.json").write_text(promptfoo_file(change))
    code, report = new_lock(capsys, repo, "promptfoo-results-v1", repo/"results.json")
    assert code == 0 and "7 case IDs are digests" in report["warnings"][0]
    assert report["warnings"][1].startswith("1 of 8 case names holds the variables of a test: '{\"question\":\"2+2\"}'. ")


@pytest.mark.parametrize("prompts", [None, 5, "text", {"a": 1}, [None, 5, {"raw": 5, "label": "short"}, {"raw": "", "label": "short"}]])
def test_a_strange_list_of_prompts_says_nothing(repo, capsys, prompts):
    output = json.loads(promptfoo_file(lambda row: row["testCase"].update(description=row["vars"]["question"]), "grid.json"))
    output["results"]["prompts"] = prompts
    (repo/"results.json").write_text(json.dumps(output))
    code, report = new_lock(capsys, repo, "promptfoo-results-v1", repo/"results.json")
    assert code == 0 and report["warnings"] == []


def test_names_from_a_file_are_escaped_in_messages(repo, capsys):
    (repo/"evil.jsonl").write_bytes(lines({"case": "a", "scores": {"\u001b[2Jx" + "y" * 100: 1}}))
    code = cli.main(["lock", "new", "--profile", "cases-jsonl-v1", "--cases-from", str(repo/"evil.jsonl"), "--name", "s",
                     "--out", str(repo/"new.json"), "--human"])
    streams = capsys.readouterr()
    assert code == 2 and "\u001b" not in streams.out + streams.err and "\\u001b[2Jx" in streams.out + streams.err


def _runs(name, worse):
    """Five exports of one profile as five runs would write them; with worse, no case passes any more."""
    if name == "cases-jsonl-v1":
        return [lines(*({"case": f"c{n}", "pass": not worse and n != 3, "cost_usd": 0.1 + 0.2, "human": n == 2,
                         "run": f"{worse}-{seed}"} for n in range(1, 7))) for seed in range(1, 6)]
    if name == "inspect-log-v1":
        log = json.loads((FIXTURES/"inspect"/"run-1.json").read_bytes())
        found = []
        for seed in range(1, 6):
            log["eval"]["eval_id"] = f"eval-{worse}-{seed}"
            for sample in log["samples"]:
                if worse and "exact" in sample["scores"]:
                    sample["scores"]["exact"]["value"] = "I"
            found.append(json.dumps(log).encode())
        return found
    output = json.loads((FIXTURES/"promptfoo"/"one-run-1.json").read_bytes())
    found = []
    for seed in range(1, 6):
        output["evalId"] = f"eval-{worse}-{seed}"
        for row in output["results"]["results"]:
            row["success"] = row["success"] and not worse
        found.append(json.dumps(output).encode())
    return found


@pytest.mark.parametrize("name, scope, matcher, passed", [
    ("cases-jsonl-v1", "task", {"field": "event_name", "equals": "human"}, 5),
    ("inspect-log-v1", "task_and_eval", {"field": "attribute", "key": "source", "equals": "human-handoff"}, 4),
    ("promptfoo-results-v1", "task", {"field": "metadata", "key": "handoff", "equals": "human"}, 5)])
def test_from_a_run_to_the_gate(repo, capsys, monkeypatch, name, scope, matcher, passed):
    """run, lock, import, score, check, export, verify --reimport and gate, for each profile."""
    out = repo/"export"
    (repo/"cost.json").write_text(json.dumps({"currency": "USD", "basis": "tool_docs", "scope": scope}))
    (repo/"interventions.json").write_text(json.dumps({"matchers": [matcher]}))
    (repo/"rule.json").write_text(json.dumps(EXACT))
    (repo/"reference").write_bytes(_runs(name, False)[0])
    rule = ("--pass-rule", str(repo/"rule.json")) if name == "inspect-log-v1" else ()
    code, report = call(capsys, "lock", "new", "--profile", name, "--cases-from", str(repo/"reference"), "--name", "set",
                        "--cost", str(repo/"cost.json"), "--interventions", str(repo/"interventions.json"), *rule,
                        "--out", str(repo/"lock.json"))
    assert code == 0 and report["warnings"] == []
    receipts = []
    for head, worse in (("a" * 40, False), ("b" * 40, True)):
        monkeypatch.setattr(ledger, "_git", FakeGit(head=head))
        for seed, data in enumerate(_runs(name, worse), 1):
            (repo/f"next-{seed}").write_bytes(data)
        copy = "import shutil, sys; shutil.copyfile(sys.argv[1] + sys.argv[2], sys.argv[3])"
        code, report = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--lock", str(repo/"lock.json"), "--import",
                            f"{name}:{out}", "--repeat", "5", "--", sys.executable, "-c", copy, str(repo/"next-"),
                            "{seed}", str(out))
        assert code == 0 and [item["outcome"] for item in report["repeat"]] == ["completed"] * 5
        assert report["score"]["numerator"] == (0 if worse else passed)
        plan = report["plan_id"]
        code, report = call(capsys, "score", "--plan", plan)
        assert code == 0 and report["import"]["state"] == "consistent" and f"via {name};" in report["claim_set"]
        assert locks.PROFILES[name]["tool"] in report["trust"][0]
        code, checked = call(capsys, "check", report["claim_set"])
        assert code == 0 and checked["verdict"] == "match"
        receipts.append(repo/f"{head[0]}.tallylock.json")
        assert call(capsys, "export", plan, "--format", "receipt", "--with-outputs", "--out", str(receipts[-1]))[0] == 0
        code, report = call(capsys, "verify", str(receipts[-1]), "--reimport")
        assert code == 0 and report["claim"]["state"] == "match"
        assert [row["state"] for row in report["reimport"]] == ["matches"] * 5
    code, report = call(capsys, "gate", str(receipts[1]), "--baseline", str(receipts[0]), "--no-require-timestamp",
                        "--allow-unknown", "cost", "--min-detectable", "0.25")  # six to eight cases
    assert code == 3 and {item["code"] for item in report["reasons"] if item["severity"] == "block"} == {"claim_worse"}


def test_the_limit_on_the_number_of_lines_comes_before_any_line_is_read(monkeypatch):
    lock = locks.build("cases-jsonl-v1", ["a"], "set", PASS)
    monkeypatch.setattr(engine, "MAX_ITEMS", 3)
    assert run(lock, [b"not json\n" * 4]).reason == "import_too_large"
    assert run(lock, [b"not json\n" * 3]).reason == "import_malformed_json"
    assert run(lock, [b"\n \r\n" * 9 + lines(*({"case": name, "pass": True} for name in "abc"))]).reason is None


@pytest.mark.parametrize("data, lines, message", [
    (b'{"a": 1}\n\n{"a": 2\n{', True, "line 3 is not valid JSON"),
    (b'\r\n{"a": 2', True, "line 2 is not valid JSON"),
    (b'{"a": 1}\n{"a": NaN}', True, "line 2 is not strict JSON: JSON constant NaN is not permitted"),
    (b'{"a": tru}\n{"a": 2}\n{"a": 3}', True, "line 1 is not valid JSON"),
    # The first line is cut. As one value, the file breaks in line 2, which is a good line.
    (b'{"a": 1,\n{"a": 2}\n{"a": 3}', True, "line 1 is not valid JSON"),
    (b'{"a": NaN}\n{"a": NaN}', True, "line 1 is not strict JSON: JSON constant NaN is not permitted"),
    # One value over several lines. It said that the first line, a lone bracket, was the broken one.
    (b'{\n "a": 1,\n "b": 2,\n "c": tru\n}\n', True, "line 4 is not valid JSON"),
    (b'\n[\n {"a": 1},\n {"a": 2}\n\n', True, "line 4 is not valid JSON"),
    (b'{\n "a": 1,\n "a": 2\n}', True, "not strict JSON: duplicate JSON key: \'a\'"),
    # Nothing in it is one line.
    (b'\xef\xbb\xbf{"a": 1}\n{"a": 2}', True, "not strict JSON: JSON must not start with a byte order mark"),
    (b'{"a": 1,\n"b": tru}', False, "not strict JSON: invalid JSON"),
    (b'{"a": 1}\n{"a": 2}', False, "not strict JSON: invalid JSON")])
def test_a_broken_line_is_named_where_a_file_has_lines(data, lines, message):
    with pytest.raises(engine.ImportFailure) as caught:
        engine.parse_file(data, lines=lines)
    assert (caught.value.reason, caught.value.message) == ("import_malformed_json", message)


def test_a_file_of_one_line_is_no_file_of_lines():
    assert engine.parse_file(b'\n{"a": 1}\n', lines=True) == ([{"a": 1}], False)
    assert engine.parse_file(b'[1,\n2]\n', lines=True) == ([[1, 2]], False)
    assert engine.parse_file(b'{"a": 1}\n{"a": 2}\n', lines=True) == ([{"a": 1}, {"a": 2}], True)


@pytest.mark.parametrize("fresh", [True, False])
def test_the_gate_needs_a_run_value_that_is_new_at_the_next_commit_too(repo, capsys, monkeypatch, fresh):
    """Equal results at two commits pass the gate when each run names itself, and are a replay when the run value is
    only the attempt number (2.3)."""
    (repo/"lock.json").write_bytes(canonical.dumps(locks.build("cases-jsonl-v1", list("abcdefghij"), "set", PASS)))
    receipts = []
    for head in ("a" * 40, "b" * 40):
        monkeypatch.setattr(ledger, "_git", FakeGit(head=head))
        for number in range(1, 6):
            export = repo/"results.jsonl"
            export.write_bytes(lines(*({"case": name, "pass": True, "run": f"{head if fresh else ''}{number}"}
                                       for name in "abcdefghij")))
            code, report = call(capsys, "import", "cases-jsonl-v1", str(export), "--lock", str(repo/"lock.json"),
                                "--no-anchor", "--no-tsa")
            assert code == 0
        receipts.append(repo/f"{head[0]}.tallylock.json")
        assert call(capsys, "export", report["plan_id"], "--format", "receipt", "--out", str(receipts[-1]))[0] == 0
    code, report = call(capsys, "gate", str(receipts[1]), "--baseline", str(receipts[0]), "--no-require-timestamp")
    blocks = {item["code"] for item in report["reasons"] if item["severity"] == "block"}
    assert (code, blocks) == ((0, set()) if fresh else (3, {"replayed_baseline_export"}))


ROWS = [{"case": "a", "pass": True}, {"case": "b", "pass": False}]
RUN = "2026-12-21T09:00:00.123456Z-0f3a91c25be7d846"
HEADER = b'{"run":"' + RUN.encode() + b'"}\n'


@pytest.mark.parametrize("data", [
    lines(*ROWS), lines(*ROWS)[:-1], lines(*ROWS).replace(b"\n", b"\r\n"), b"\n \n" + lines(*ROWS), lines(ROWS[0]),
    json.dumps(ROWS[0], indent=2).encode(), lines(dict(ROWS[0], run=""), dict(ROWS[1], run=None))])
def test_a_line_that_names_the_run_changes_nothing_else(data):
    lock = locks.build("cases-jsonl-v1", ["a", "b"], "set", PASS)
    assert name_run(lock, data, RUN) == HEADER + data
    plain, named = (canonical.loads(run(lock, [item]).case_results) for item in (data, HEADER + data))
    assert plain["source"]["declared"]["run_ref"] is None
    assert named["source"]["declared"] == {"tool_version": None, "run_ref": RUN, "dataset_ref": None}
    assert {**plain, "source": None} == {**named, "source": None} and named["source"]["ignored_keys"] == []


@pytest.mark.parametrize("data", [
    lines({"run": "mine"}, *ROWS), lines(ROWS[0], dict(ROWS[1], run="mine")), lines(dict(ROWS[0], run=7)),
    b"", b"{broken", b"\xef\xbb\xbf" + lines(*ROWS), lines(*ROWS)[:-3]])
def test_a_file_that_names_its_run_or_cannot_be_read_is_committed_as_it_is(data):
    lock = locks.build("cases-jsonl-v1", ["a", "b"], "set", PASS)
    assert name_run(lock, data, RUN) is data


def test_only_a_cases_file_gets_a_line():
    lock = locks.build("promptfoo-results-v1", ["a"], "set", EXACT)
    data = (FIXTURES/"promptfoo"/"one-run-1.json").read_bytes()
    assert name_run(lock, data, RUN) is data
    first, second = ledger.new_run_name(), ledger.new_run_name()
    assert first != second and re.fullmatch(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z-[0-9a-f]{16}", first)


def test_the_header_counts_toward_the_size_limit(monkeypatch):
    lock = locks.build("cases-jsonl-v1", ["a", "b"], "set", PASS)
    monkeypatch.setattr(engine, "MAX_FILE_BYTES", len(lines(*ROWS)))
    assert run(lock, [lines(*ROWS)]).reason is None
    assert run(lock, [HEADER + lines(*ROWS)]).reason == "import_too_large"


def test_a_json_array_over_a_mebibyte_still_says_what_to_write():
    lock = locks.build("cases-jsonl-v1", ["a"], "set", PASS)
    rows = [{"case": f"case-{n}", "pass": True} for n in range(40000)]
    for indent, reason in ((None, "import_too_large"), (1, "import_malformed_json")):
        outcome = run(lock, [json.dumps(rows, indent=indent).encode()])
        assert outcome.reason == reason and "Write one JSON object a line" in outcome.message


def run_import(capsys, repo, name, out, *command, repeat=1):
    return call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--lock", str(repo/"lock.json"), "--import",
                f"{name}:{out}", "--repeat", str(repeat), "--", sys.executable, *command)


def attempt(repo, report, seq):
    """One attempt's committed export, its result and its case results (None when the import failed)."""
    receipt = repo/"repo"/".tallylock"/"plans"/report["plan_id"]/"attempts"/f"run-{seq}"
    results = receipt/"artifacts"/"case-results.json"
    return ((receipt/"artifacts"/"import"/"1-export.json").read_bytes(), canonical.loads((receipt/"result.json").read_bytes()),
            canonical.loads(results.read_bytes()) if results.exists() else None)


STEADY = """\
import json, sys
with open(sys.argv[1], "w") as out:
    for case in "abcdefghij":
        out.write(json.dumps({"case": case, "pass": case != "j"}) + "\\n")
"""


def test_a_steady_eval_that_never_mentions_run_passes_the_gate_when_nothing_changed(repo, capsys, monkeypatch):
    """Five runs at one commit and five at the next, every file the same bytes: ten runs, no replay, not worse."""
    (repo/"eval.py").write_text(STEADY)
    out = repo/"results.jsonl"
    receipts, names = [], set()
    for head in ("a" * 40, "b" * 40):
        monkeypatch.setattr(ledger, "_git", FakeGit(head=head))
        if not receipts:
            subprocess.run([sys.executable, str(repo/"eval.py"), str(out)], check=True)
            plain = out.read_bytes()
            assert new_lock(capsys, repo, "cases-jsonl-v1", out)[0] == 0
            (repo/"new.json").rename(repo/"lock.json")
        code, report = run_import(capsys, repo, "cases-jsonl-v1", out, str(repo/"eval.py"), str(out), repeat=5)
        assert code == 0 and [item["outcome"] for item in report["repeat"]] == ["completed"] * 5
        assert out.read_bytes() == plain
        for seq in range(1, 6):
            data, result, results = attempt(repo, report, seq)
            header, rest = data.split(b"\n", 1)
            names.add(canonical.loads(header)["run"])
            assert rest == plain and results["source"]["declared"]["run_ref"] == canonical.loads(header)["run"]
            assert results["extra_rows"] == 0 and results["source"]["ignored_keys"] == []
            assert result["inventory"]["import/1-export.json"]["media_type"] == "application/x-ndjson"
        receipts.append(repo/f"{head[0]}.tallylock.json")
        assert call(capsys, "export", report["plan_id"], "--format", "receipt", "--with-outputs", "--out",
                    str(receipts[-1]))[0] == 0
        code, report = call(capsys, "verify", str(receipts[-1]), "--reimport")
        assert code == 0 and [row["state"] for row in report["reimport"]] == ["matches"] * 5
    assert len(names) == 10
    code, report = call(capsys, "gate", str(receipts[1]), "--baseline", str(receipts[0]), "--no-require-timestamp")
    assert code == 0 and report["verdict"] == "pass"
    assert not {item["code"] for item in report["reasons"]} & {"replayed_baseline_export", "claim_worse"}
    assert [item["code"] for item in report["reasons"] if item["severity"] == "block"] == []


STOPS = STEADY.replace("with open", "if int(sys.argv[2]) >= 3:\n    sys.exit(0)\nwith open")


def test_a_command_that_stops_writing_its_file_fails_from_there_on(repo, capsys):
    (repo/"eval.py").write_text(STOPS)
    (repo/"lock.json").write_bytes(canonical.dumps(locks.build("cases-jsonl-v1", list("abcdefghij"), "set", PASS)))
    out = repo/"results.jsonl"
    code, report = run_import(capsys, repo, "cases-jsonl-v1", out, str(repo/"eval.py"), str(out), "{seed}", repeat=4)
    assert code == 3 and [item["outcome"] for item in report["repeat"]] == ["completed"] * 2 + ["failed"] * 2
    assert report["reason"] == "import import_unreadable"
    assert report["import_message"] == "the command did not write results.jsonl during this run"
    data, _, results = attempt(repo, report, 3)
    assert data == out.read_bytes() and results is None  # committed as it is, with no line added (R-9)
    code, report = call(capsys, "score", "--plan", report["plan_id"])
    assert "4 runs, 2 completed, 2 failed" in report["claim_set"]


@pytest.mark.parametrize("name, files, ids", [
    ("deepeval-test-run-v1", ["deepeval/test_run_llm.json"], ["arith-1"]),
    ("inspect-log-v1", ["inspect/run-1.json"], ["arith-1"]),
    ("promptfoo-results-v1", ["promptfoo/one-run-1.json"], ["arith-1"]),
    ("phoenix-experiment-v1", ["phoenix/experiment.json", "phoenix/spans.json"], None)])
def test_every_profile_needs_its_files_written_by_the_command(repo, capsys, name, files, ids):
    sources = [FIXTURES/item for item in files]
    ids = ids or case_ids_from(name, sources[0].read_bytes())
    (repo/"lock.json").write_bytes(canonical.dumps(locks.build(name, ids, "set", EXACT)))
    targets = [repo/f"export-{index}" for index in range(len(files))]
    for source, target in zip(sources, targets):
        target.write_bytes(source.read_bytes())
    paths = ",".join(map(str, targets))
    code, report = run_import(capsys, repo, name, paths, "-c", "pass")
    assert code == 3 and report["reason"] == "import import_unreadable"
    assert report["import_message"] == "the command did not write export-0 during this run"
    copy = "import shutil, sys; [shutil.copyfile(*pair.split('=')) for pair in sys.argv[1:]]"
    pairs = [f"{source}={target}" for source, target in zip(sources, targets)]
    if len(files) == 2:
        code, report = run_import(capsys, repo, name, paths, "-c", copy, pairs[0])
        assert report["import_message"] == "the command did not write export-1 during this run"
    # The same bytes written again are a new file, so only the replay check speaks from the second time on.
    code, report = run_import(capsys, repo, name, paths, "-c", copy, *pairs)
    assert code == 0 and report["outcome"] == "completed"
    code, report = run_import(capsys, repo, name, paths, "-c", copy, *pairs)
    assert code == 3 and report["reason"] == "import import_duplicate_export"


OLDER = ("the command did not write results.jsonl during this run: its modification time is older than the run. A copy that "
         "keeps the old time (cp -p, rsync -t) counts as old too")


@pytest.mark.parametrize("code, message", [
    ("os.chmod(OUT, 0o600)", "the command did not write results.jsonl during this run"),
    ("os.link(OUT, OUT + '.link')", "the command did not write results.jsonl during this run"),
    ("os.replace(SPARE, OUT)", OLDER), ("shutil.copy2(SPARE, OUT)", OLDER),
    # The first moment of the run counts, and the one before it does not.
    ("os.replace(SPARE, OUT); os.utime(OUT, ns=(START, START))", None),
    ("os.replace(SPARE, OUT); os.utime(OUT, ns=(START, START - 1))", OLDER),
    ("open(OUT, 'ab').write(b' '); os.utime(OUT, (1, 1))", OLDER),
    ("shutil.copyfile(SPARE, SPARE + '.new'); os.replace(SPARE + '.new', OUT)", None),
    ("shutil.copyfile(SPARE, OUT)", None), ("open(OUT, 'ab').write(b' ')", None), ("os.utime(OUT)", None)])
def test_only_a_file_written_during_the_run_counts(repo, capsys, code, message):
    """A changed mode or link count, an older file moved in place and a copy that keeps its old time are not new."""
    check_written(repo, capsys, repo, code, message)


def check_written(repo, capsys, folder, code, message):
    """Run code as the command. OUT and SPARE in folder are older than the run, which began at START."""
    (repo/"lock.json").write_bytes(canonical.dumps(locks.build("cases-jsonl-v1", ["a", "b"], "set", PASS)))
    out, spare = folder/"results.jsonl", folder/"spare.jsonl"
    for path, rows, old in ((out, ROWS, 10**18), (spare, ROWS[::-1], 11 * 10**17)):
        path.write_bytes(lines(*rows))
        os.utime(path, ns=(old, old))
    head = (f"import os, pathlib, shutil, subprocess; OUT, SPARE = {str(out)!r}, {str(spare)!r}; "
            f"START = next(pathlib.Path({str(repo)!r}).rglob('run.lock')).stat().st_mtime_ns; ")
    status, report = run_import(capsys, repo, "cases-jsonl-v1", out, "-c", head + code)
    assert report["exit_code"] == 0
    assert report["import_message"] == message
    assert (status, report["outcome"]) == ((0, "completed") if message is None else (3, "failed"))
    assert report["reason"] == (None if message is None else "import import_unreadable")


def test_an_extended_attribute_does_not_make_a_file_new(repo, capsys):
    probe = repo/"probe"
    probe.write_bytes(b"")
    write = {"darwin": "subprocess.run(['xattr', '-w', 'user.note', 'x', {}], check=True)"}.get(
        sys.platform, "os.setxattr({}, 'user.note', b'x')")
    before = probe.stat()
    if subprocess.run([sys.executable, "-c", "import os, subprocess; " + write.format(repr(str(probe)))]).returncode:
        pytest.skip("this file system keeps no extended attributes")
    assert (probe.stat().st_ctime_ns, probe.stat().st_mtime_ns) != (before.st_ctime_ns, before.st_mtime_ns)
    check_written(repo, capsys, repo, write.format("OUT"), "the command did not write results.jsonl during this run")


@pytest.mark.parametrize("code, message", [
    ("open(OUT, 'ab').write(b' ')", None), ("shutil.copyfile(SPARE, OUT)", None), ("os.replace(SPARE, OUT)", OLDER),
    ("os.chmod(OUT, 0o600)", "the command did not write results.jsonl during this run")])
@pytest.mark.parametrize("volume", ["pretended", "memory"])
def test_the_same_holds_for_an_export_on_another_volume(repo, capsys, monkeypatch, tmp_path, volume, code, message):
    folder = tmp_path
    if volume == "pretended":
        written, mark = ledger._written, started.mark
        monkeypatch.setattr(ledger, "_written", lambda path: (-1, *written(path)[1:]))
        # The clock of the plan's volume must not matter here, so it says that every file is too old.
        monkeypatch.setattr(started, "mark", lambda directory, seq: mark(directory, seq) + 10**15)
    else:
        memory = Path("/dev/shm")
        if not memory.is_dir() or memory.stat().st_dev == repo.stat().st_dev:
            pytest.skip("no second volume here")
        folder = Path(tempfile.mkdtemp(dir=memory))
    try:
        check_written(repo, capsys, folder, code, message)
    finally:
        if folder != tmp_path:
            shutil.rmtree(folder)


def test_a_file_on_another_volume_is_compared_with_the_system_clock(tmp_path):
    """There the clock, or its rounding, may be up to two seconds behind. Here a file must not be older at all."""
    path, second = tmp_path/"results.jsonl", 10**9
    path.write_bytes(lines(*ROWS))
    device, now = path.stat().st_dev, 10**18
    for here, age, stale in ((True, 0, False), (True, 1, True), (False, 2 * second, False), (False, 2 * second + 1, True)):
        # The other clock says something that would give the wrong answer.
        start = ledger._Start([None], now if here else 0, device if here else device + 1, 0 if here else now)
        os.utime(path, ns=(now - age, now - age))
        assert (start.missed(0, path) == OLDER) is stale
    assert start.missed(0, tmp_path/"absent") is None


def test_a_file_that_names_its_run_is_committed_unchanged_and_import_never_adds_a_line(repo, capsys):
    (repo/"lock.json").write_bytes(canonical.dumps(locks.build("cases-jsonl-v1", ["a", "b"], "set", PASS)))
    out = repo/"results.jsonl"
    data = lines({"run": "mine"}, *ROWS)
    write = ("-c", f"open({str(out)!r}, 'wb').write({data!r})")
    code, report = run_import(capsys, repo, "cases-jsonl-v1", out, *write)
    assert code == 0 and attempt(repo, report, 1)[0] == data
    code, report = run_import(capsys, repo, "cases-jsonl-v1", out, *write)
    assert code == 3 and report["reason"] == "import import_duplicate_export"
    out.write_bytes(lines(*ROWS))
    args = ("--lock", str(repo/"lock.json"), "--no-anchor", "--no-tsa")
    code, report = call(capsys, "import", "cases-jsonl-v1", str(out), *args)
    assert code == 0 and attempt(repo, report, 1)[0] == lines(*ROWS)
    code, report = call(capsys, "import", "cases-jsonl-v1", str(out), *args)
    assert code == 3 and report["reason"] == "import import_duplicate_export"
    assert "tallylock run --import" in report["import_message"]


def test_run_check_answers_for_the_run_with_its_line(repo, capsys):
    """--check stands for a run of the same command, which would name itself: the file on disk is no copy."""
    (repo/"lock.json").write_bytes(canonical.dumps(locks.build("cases-jsonl-v1", ["a", "b"], "set", PASS)))
    out = repo/"results.jsonl"
    command = ("-c", f"open({str(out)!r}, 'wb').write({lines(*ROWS)!r})")
    assert run_import(capsys, repo, "cases-jsonl-v1", out, *command)[0] == 0
    code, report = call(capsys, "run", "--json", "--lock", str(repo/"lock.json"), "--import", f"cases-jsonl-v1:{out}",
                        "--check", "--", sys.executable, *command)
    assert code == 0 and report["recorded"] is False
    assert report["case_results"]["source"]["declared"]["run_ref"] is not None
