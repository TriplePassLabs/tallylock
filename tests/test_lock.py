"""The tallylock.lock.v1 table, its profile Supports lines, plan keys with a lock and `tallylock lock new`."""
import json

import pytest

from tallylock import canonical
from tallylock.errors import TallyLockError
from tallylock.imports import lock as locks


def _lock(**changes):
    value = locks.build("phoenix-experiment-v1", ["b", "a"], "set", {"conditions": [
        {"name": "exact", "source": "any", "test": ">=", "value": "1"}]})
    value.update(changes)
    return value


def test_lock_table_refusals_name_their_field():
    assert _lock()["set"]["case_ids"] == ["a", "b"]
    cases = {
        "lock.format": _lock(format="tallylock.lock.v2"),
        "lock.set.case_ids": _lock(set={**_lock()["set"], "case_ids": ["b", "a"]}),
        "lock.pass_rule.conditions[0].value": _lock(pass_rule={"conditions": [
            {"name": "exact", "source": "any", "test": ">=", "value": "0.10"}]}),
        "lock.tolerance.pass_rate": _lock(tolerance={**locks.DEFAULT_TOLERANCE, "pass_rate": "1.5"}),
        "lock.options": _lock(options={"case_id_attribute": "x", "cost_attribute": None}),
    }
    for field, value in cases.items():
        assert locks.lock_problem(value) == field
    for text in ("0.10", "1.0", "-0", "01", ".5", "1e2", "0.1234567890123456789"):
        assert not locks.signed(text), text
    for text in ("0", "-0.5", "1", "0.1", "9999999999999999.123456789012345678"):
        assert locks.signed(text), text


@pytest.mark.parametrize("profile, basis, scope", [
    ("deepeval-test-run-v1", "tool_docs", "task"), ("otlp-json-v1", "tool_docs", "task"),
    ("langsmith-runs-v1", "tool_docs", "task_and_eval"), ("otlp-json-v1", "lock_declared", "task_and_eval")])
def test_each_profile_refuses_the_cost_rules_its_supports_line_forbids(profile, basis, scope):
    options = {"case_id_attribute": "case", "cost_attribute": None} if profile == "otlp-json-v1" else None
    with pytest.raises(TallyLockError, match="lock.cost"):
        locks.build(profile, ["a"], "set", {"conditions": [{"name": "s", "source": "any", "test": ">=", "value": "1"}]},
                    cost={"currency": "USD", "basis": basis, "scope": scope}, options=options)


def test_existing_plan_keys_are_unchanged_without_a_lock_and_change_with_one(tmp_path):
    from test_ledger import FakeGit
    from tallylock import ledger
    git = FakeGit()
    plain = ledger.plan_identity(tmp_path, ["python3", "eval.py"], git=git)
    assert "lock" not in plain
    again = ledger.plan_identity(tmp_path, ["python3", "eval.py"], git=git, lock=None)
    assert again["key"] == plain["key"]
    locked = ledger.plan_identity(tmp_path, ["python3", "eval.py"], git=git, lock=_lock())
    other = ledger.plan_identity(tmp_path, ["python3", "eval.py"], git=git, lock=_lock(
        tolerance={**locks.DEFAULT_TOLERANCE, "pass_rate": "0.01"}))
    assert len({plain["key"], locked["key"], other["key"]}) == 3
    assert locked["lock"] == _lock() and canonical.dumps(locked["lock"]) == canonical.dumps(_lock())


def test_cli_lock_new_writes_a_canonical_lock_and_warns_on_automatic_deepeval_names(tmp_path, capsys):
    from tallylock import cli
    (tmp_path/"cases.json").write_text(json.dumps(["test_case_0", "golden-1"]))
    (tmp_path/"rule.json").write_text(json.dumps({"conditions": [
        {"name": "Exact Match", "source": "any", "test": ">=", "value": "1"}]}))
    (tmp_path/"cost.json").write_text(json.dumps({"currency": "USD", "basis": "lock_declared", "scope": "task"}))
    code = cli.main(["lock", "new", "--profile", "deepeval-test-run-v1", "--cases", str(tmp_path/"cases.json"),
                     "--name", "golden set", "--pass-rule", str(tmp_path/"rule.json"), "--cost", str(tmp_path/"cost.json"),
                     "--out", str(tmp_path/"lock.json"), "--json"])
    report = json.loads(capsys.readouterr().out)
    assert code == 0 and report["case_count"] == 2 and len(report["warnings"]) == 1
    data = (tmp_path/"lock.json").read_bytes()
    assert canonical.dumps(canonical.loads(data)) == data and locks.digest(locks.loads(data)) == report["lock_sha256"]
    (tmp_path/"cost.json").write_text(json.dumps({"currency": "USD", "basis": "tool_docs", "scope": "task"}))
    code = cli.main(["lock", "new", "--profile", "deepeval-test-run-v1", "--cases", str(tmp_path/"cases.json"),
                     "--name", "golden set", "--pass-rule", str(tmp_path/"rule.json"), "--cost", str(tmp_path/"cost.json"),
                     "--out", str(tmp_path/"lock2.json"), "--json"])
    assert code == 2 and not (tmp_path/"lock2.json").exists()
    assert "lock.cost.basis" in json.loads(capsys.readouterr().out)["errors"][0]["message"]


def test_cli_lock_new_human_output_names_the_file_digest_and_warnings(tmp_path, capsys):
    from tallylock import cli
    (tmp_path/"cases.json").write_text(json.dumps(["test_case_0", "golden-1"]))
    (tmp_path/"rule.json").write_text(json.dumps({"conditions": [
        {"name": "Exact Match", "source": "any", "test": ">=", "value": "1"}]}))
    code = cli.main(["lock", "new", "--profile", "deepeval-test-run-v1", "--cases", str(tmp_path/"cases.json"),
                     "--name", "golden set", "--pass-rule", str(tmp_path/"rule.json"),
                     "--out", str(tmp_path/"lock.json"), "--human"])
    text = capsys.readouterr().out
    assert code == 0 and f"Wrote the lock to {tmp_path/'lock.json'}." in text
    assert "2 cases, profile deepeval-test-run-v1." in text and "Warning: 1 case ID looks like" in text
    assert "Finished with exit" not in text
