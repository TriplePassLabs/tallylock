"""The 0.3 import profiles: cases-jsonl-v1, inspect-log-v1 and promptfoo-results-v1, around their shared vectors."""
from decimal import Decimal, localcontext
import json
from pathlib import Path
import sys

import pytest

from tallylock import canonical, claims, cli, importrow, ledger
from tallylock.adapters import _json, import_inspect
from tallylock.errors import TallyLockError
from tallylock.imports import engine, lock as locks, profile, run
from test_ledger import FakeGit


FIXTURES = Path(__file__).parent/"fixtures"/"imports"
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
    """0.2 rounded value text and the normalized form to 28 digits, and let a cost with 30 fractional digits pass."""
    text = "0.1234567890123456789012345678901234567890"
    with localcontext() as context:
        context.prec = 5
        assert _json.decimal_text(Decimal(text + "00")) == text[:-1]
        assert _json.normalized([Decimal("12345678901234567890123456789012.50")]) == b"[12345678901234567890123456789012.5]"
        assert _json.decimal_text(Decimal("1200E+3")) == "1200000" and _json.decimal_text(Decimal("-0.0")) == "0"
        assert engine.cost_value(Decimal("0.0000000000000000015"), rounded=True) == Decimal("0.000000000000000002")
    with pytest.raises(engine.ImportFailure) as caught:
        engine.cost_value(Decimal("1.000000000000000000000000000001"))
    assert caught.value.reason == "import_bad_cost"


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


def test_the_older_declared_only_inspect_reader_still_reads_a_current_log():
    records = import_inspect(FIXTURES/"inspect"/"first-two.json", scorer="exact")
    assert records[0]["trust"] == "declared" and records[0]["score"] == {"numerator": 1, "denominator": 1}


def test_two_equal_runs_of_a_cases_file_need_a_run_value(repo, capsys):
    rows = [{"case": "a", "pass": True}, {"case": "b", "pass": False}]
    (repo/"one.jsonl").write_bytes(lines(*rows))
    code, report = call(capsys, "lock", "new", "--profile", "cases-jsonl-v1", "--cases-from", str(repo/"one.jsonl"),
                        "--name", "set", "--out", str(repo/"lock.json"))
    assert code == 0 and any('No line has "run"' in text for text in report["warnings"])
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
    code, report = new_lock(capsys, repo, "promptfoo-results-v1", FIXTURES/"promptfoo"/"grid.json")
    assert code == 0 and report["case_count"] == 8 and report["warnings"] == []
    grid = json.loads((FIXTURES/"promptfoo"/"grid.json").read_text())
    for row in grid["results"]["results"]:
        row["testCase"]["vars"]["document"] = "x" * 200
    (repo/"long.json").write_text(json.dumps(grid))
    code, report = new_lock(capsys, repo, "promptfoo-results-v1", repo/"long.json")
    assert code == 0 and "8 case IDs are digests" in report["warnings"][0]


def test_names_from_a_file_are_escaped_in_messages(repo, capsys):
    (repo/"evil.jsonl").write_bytes(lines({"case": "a", "scores": {"\u001b[2Jx" + "y" * 100: 1}}))
    code = cli.main(["lock", "new", "--profile", "cases-jsonl-v1", "--cases-from", str(repo/"evil.jsonl"), "--name", "s",
                     "--out", str(repo/"new.json"), "--human"])
    streams = capsys.readouterr()
    assert code == 2 and "\u001b" not in streams.out + streams.err and "\\u001b[2Jx" in streams.out + streams.err


def _runs(name, worse):
    """Three exports of one profile as three runs would write them; with worse, no case passes any more."""
    if name == "cases-jsonl-v1":
        return [lines(*({"case": f"c{n}", "pass": not worse and n != 3, "cost_usd": 0.1 + 0.2, "human": n == 2,
                         "run": f"{worse}-{seed}"} for n in range(1, 7))) for seed in (1, 2, 3)]
    if name == "inspect-log-v1":
        log = json.loads((FIXTURES/"inspect"/"run-1.json").read_bytes())
        found = []
        for seed in (1, 2, 3):
            log["eval"]["eval_id"] = f"eval-{worse}-{seed}"
            for sample in log["samples"]:
                if worse and "exact" in sample["scores"]:
                    sample["scores"]["exact"]["value"] = "I"
            found.append(json.dumps(log).encode())
        return found
    output = json.loads((FIXTURES/"promptfoo"/"one-run-1.json").read_bytes())
    found = []
    for seed in (1, 2, 3):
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
                            f"{name}:{out}", "--repeat", "3", "--", sys.executable, "-c", copy, str(repo/"next-"),
                            "{seed}", str(out))
        assert code == 0 and [item["outcome"] for item in report["repeat"]] == ["completed"] * 3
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
        assert [row["state"] for row in report["reimport"]] == ["matches"] * 3
    code, report = call(capsys, "gate", str(receipts[1]), "--baseline", str(receipts[0]), "--no-require-timestamp",
                        "--allow-unknown", "cost")
    assert code == 3 and {item["code"] for item in report["reasons"] if item["severity"] == "block"} == {"claim_worse"}


def test_the_line_limit_comes_before_any_line_is_read(monkeypatch):
    lock = locks.build("cases-jsonl-v1", ["a"], "set", PASS)
    monkeypatch.setattr(engine, "MAX_ITEMS", 3)
    assert run(lock, [b"not json\n" * 4]).reason == "import_too_large"
    assert run(lock, [b"not json\n" * 3]).reason == "import_malformed_json"
    assert run(lock, [b"\n \r\n" * 9 + lines(*({"case": name, "pass": True} for name in "abc"))]).reason is None


@pytest.mark.parametrize("fresh", [True, False])
def test_the_gate_needs_a_run_value_that_is_new_at_the_next_commit_too(repo, capsys, monkeypatch, fresh):
    """Equal results at two commits pass the gate when each run names itself, and are a replay when the run value is
    only the attempt number (2.3)."""
    (repo/"lock.json").write_bytes(canonical.dumps(locks.build("cases-jsonl-v1", ["a", "b"], "set", PASS)))
    receipts = []
    for head in ("a" * 40, "b" * 40):
        monkeypatch.setattr(ledger, "_git", FakeGit(head=head))
        for attempt in (1, 2):
            export = repo/"results.jsonl"
            export.write_bytes(lines(*({"case": name, "pass": True, "run": f"{head if fresh else ''}{attempt}"}
                                       for name in "ab")))
            code, report = call(capsys, "import", "cases-jsonl-v1", str(export), "--lock", str(repo/"lock.json"),
                                "--no-anchor", "--no-tsa")
            assert code == 0
        receipts.append(repo/f"{head[0]}.tallylock.json")
        assert call(capsys, "export", report["plan_id"], "--format", "receipt", "--out", str(receipts[-1]))[0] == 0
    code, report = call(capsys, "gate", str(receipts[1]), "--baseline", str(receipts[0]), "--no-require-timestamp")
    blocks = {item["code"] for item in report["reasons"] if item["severity"] == "block"}
    assert (code, blocks) == ((0, set()) if fresh else (3, {"replayed_baseline_export"}))
