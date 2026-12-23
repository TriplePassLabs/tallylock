"""CLI wiring for export, registry, board, adapters, refresh, capabilities and the agent guide."""
import json
import shlex
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tallylock import cli, ledger
from test_ledger import FakeGit

FIXTURES = Path(__file__).parent/"fixtures"/"adapters"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path/"repo"
    root.mkdir()
    monkeypatch.setattr(cli, "_repo", lambda: root)
    monkeypatch.setattr(ledger, "_git", FakeGit())
    return root


def call(capsys, *argv):
    code = cli.main(list(argv))
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1, lines
    return code, json.loads(lines[0])


def recorded(capsys, runs=3):
    code, report = call(capsys, "run", "--json", "--no-anchor", "--repeat", str(runs), "--",
                        sys.executable, "-c", "import sys; print(f'tallylock: score=0.{sys.argv[1]}')", "{seed}")
    assert code == 0
    return report["plan_id"]


def test_export_bundle_registry_and_board(repo, tmp_path, capsys):
    plan = recorded(capsys)
    code, exported = call(capsys, "export", "--json", plan[:8], "--out", str(tmp_path/"bundle"))
    assert code == 0 and exported["kind"] == "bundle" and "stdout and stderr" in exported["note"]
    registry = tmp_path/"registry"
    code, entry = call(capsys, "registry", "add", "--json", str(registry), str(tmp_path/"bundle"), plan[:8],
                       "--title", "Demo <eval>", "--trust", "declared", "--submitted-by", "tests")
    assert code == 0 and entry["plan_id"] == plan
    code, checked = call(capsys, "registry", "verify", "--json", str(registry))
    assert code == 0 and checked["verified"] == 1 and checked["failed"] == 0
    code, built = call(capsys, "board", "--json", str(registry), "--out", str(tmp_path/"site"))
    assert code == 0 and built["rows"] == 1
    page = (tmp_path/"site"/"index.html").read_text()
    assert "Demo &lt;eval&gt;" in page and page.lower().count("<script") == 1


def test_registry_verify_fails_on_tampered_entry(repo, tmp_path, capsys):
    plan = recorded(capsys)
    registry = tmp_path/"registry"
    call(capsys, "registry", "add", "--json", str(registry), str(repo), plan[:8],
         "--title", "Demo", "--trust", "declared", "--submitted-by", "tests")
    stored = registry/"entries"/plan/"receipt.tallylock.json"
    data = stored.read_bytes()
    stored.write_bytes(data.replace(b'\\"exit_code\\":0', b'\\"exit_code\\":1', 1))
    assert stored.read_bytes() != data
    code, checked = call(capsys, "registry", "verify", "--json", str(registry))
    assert code == 3 and checked["failed"] == 1 and "broken" in checked["entries"][0]["reason"]
    stored.write_bytes(data)
    code, migrated = call(capsys, "registry", "migrate", "--json", str(registry), "--dry-run")
    assert code == 0 and migrated["format"] == "tallylock.registry-migration.v1" and migrated["already_receipts"] == 1
    assert cli.main(["registry", "migrate", "--human", str(registry), "--dry-run"]) == 0
    assert "Would convert 0 plan-folder entries" in capsys.readouterr().out


def test_export_intoto_statement(repo, tmp_path, capsys):
    plan = recorded(capsys, runs=2)
    out = tmp_path/"statement.json"
    code, exported = call(capsys, "export", "--json", plan[:8], "--out", str(out), "--format", "intoto")
    statement = json.loads(out.read_text())
    assert code == 0 and exported["note"] is None
    assert statement["_type"] == "https://in-toto.io/Statement/v1" and len(statement["subject"]) == 2


def test_adapters_import_inspect_and_proofbundle(capsys):
    inspect_log = next(p for p in FIXTURES.iterdir() if p.suffix in (".eval", ".json") and "inspect" in p.name.lower())
    code, report = call(capsys, "adapters", "import", "--json", "inspect", str(inspect_log))
    assert code == 0 and report["trust"] == "declared" and report["records"]
    bundles = [p for p in FIXTURES.iterdir() if "proofbundle" in p.name.lower() or p.suffix == ".pb"]
    if bundles:
        code, report = call(capsys, "adapters", "import", "--json", "proofbundle", str(bundles[0]))
        assert report["kind"] == "proofbundle" and code in (0, 3)


def test_refresh_calls_recover_stamp_and_upgrade(repo, capsys, monkeypatch):
    plan = recorded(capsys, runs=1)
    monkeypatch.setattr(ledger, "wanted_stamps", lambda repo, plan_id: (True, True))
    calls = []
    for name in ("recover", "timestamp_head", "upgrade_heads"):
        monkeypatch.setattr(ledger, name, lambda repo, plan_id, _n=name, **kw: calls.append(_n) or {"state": "ok"})
    code, report = call(capsys, "refresh", "--json")
    assert code == 0 and [p["plan_id"] for p in report["plans"]] == [plan]
    assert calls == ["recover", "timestamp_head", "upgrade_heads"]


def test_the_steps_of_a_plan_share_the_wait_and_the_next_plan_has_its_own(repo, capsys, monkeypatch):
    recorded(capsys, runs=1)
    assert call(capsys, "run", "--json", "--no-anchor", "--", sys.executable, "-c", "print('tallylock: score=0.5')")[0] == 0
    monkeypatch.setattr(ledger, "wanted_stamps", lambda repo, plan_id: (True, True))
    now, given = [1000.0], []

    def step(name, seconds):
        def done(repo, plan_id, *, wait=None, **_):
            given.append((name, wait))
            now[0] += seconds
            return {"state": "ok"}
        monkeypatch.setattr(ledger, name, done)
    monkeypatch.setattr(cli, "time", SimpleNamespace(monotonic=lambda: now[0]))
    # Reading the plan again is no waiting for timestamps, however long it takes.
    for name, seconds in (("recover", 500), ("finish_stamps", 60), ("timestamp_head", 35), ("upgrade_heads", 20)):
        step(name, seconds)
    assert call(capsys, "refresh", "--json", "--wait", "90")[0] == 0
    assert given == [("recover", None), ("finish_stamps", 90), ("timestamp_head", 30), ("upgrade_heads", 0)] * 2
    given.clear()
    assert call(capsys, "refresh", "--json")[0] == 0
    assert given == [(name, None) for name in ("recover", "finish_stamps", "timestamp_head", "upgrade_heads")] * 2


def test_capabilities_and_agent_guide(capsys):
    code, caps = call(capsys, "capabilities", "--json")
    assert code == 0 and all(item["status"] == "available" for item in caps["commands"])
    code = cli.main(["agent-guide", "--human"])
    text = capsys.readouterr().out
    assert code == 0 and "tallylock" in text.lower()


def test_verify_rejects_online_with_offline(capsys, tmp_path):
    code, report = call(capsys, "verify", "--json", str(tmp_path), "--online", "--offline")
    assert code == 2 and "--online or --offline" in report["errors"][0]["message"]


def test_compare_two_plans(repo, capsys):
    left = recorded(capsys, runs=3)
    code, report = call(capsys, "run", "--json", "--no-anchor", "--repeat", "3", "--",
                        sys.executable, "-c", "import sys; print(f'tallylock: score=0.{sys.argv[1]}'); print('v2')", "{seed}")
    right = report["plan_id"]
    code, compared = call(capsys, "compare", "--json", left[:8], right[:8])
    assert code == 0 and compared["format"] == "tallylock.compare.v1"
    assert compared["verdict"] == "statistically tied" and compared["plain"]


def test_compare_ends_with_a_gate_command_that_works(repo, capsys, monkeypatch):
    monkeypatch.chdir(repo)
    plans = []
    for base in (80, 20):
        (repo/"model.cfg").write_text(str(base))
        script = "import sys; print(f'tallylock: score=0.{int(open(\"model.cfg\").read()) + int(sys.argv[1])}')"
        _, report = call(capsys, "run", "--json", "--no-anchor", "--repeat", "5", "--config", "model.cfg", "--",
                         sys.executable, "-c", script, "{seed}")
        plans.append(report["plan_id"])
    assert cli.main(["compare", "--human", *plans]) == 0
    text = capsys.readouterr().out
    assert f"Plan {plans[1][:8]} scored lower than plan {plans[0][:8]}" in text
    for plan in plans:
        assert call(capsys, "export", "--json", plan, "--format", "receipt")[0] == 0
    # With the two default names that export just wrote.
    line = next(item for item in text.splitlines() if item.startswith("  tallylock gate "))
    code, report = call(capsys, *shlex.split(line)[1:], "--json")
    assert code == 3 and report["claims"]["score"] == "worse"


@pytest.mark.parametrize("command", [["gate", "PLAN", "--baseline", "old.json"], ["gate", "new.json", "--baseline", "PLAN"],
                                     ["gate", "PLAN"]])
def test_gate_with_a_plan_id_names_the_command_that_writes_the_file(repo, capsys, monkeypatch, command):
    monkeypatch.chdir(repo)
    for name in ("old.json", "new.json"):
        (repo/name).write_text("{}")
    code, report = call(capsys, *("0123abcd" if item == "PLAN" else item for item in command), "--json")
    text = report["errors"][0]["message"]
    assert code == 2 and "looks like a plan ID" in text and "tallylock export PLAN_ID --format receipt" in text
    assert "0123abcd" not in text
    assert ("the candidate" in text) == (command[1] == "PLAN")


def test_a_receipt_file_whose_name_looks_like_a_plan_id_is_read(repo, capsys, monkeypatch):
    monkeypatch.chdir(repo)
    (repo/"0123abcd").write_text("{}")
    code, report = call(capsys, "gate", "0123abcd", "--baseline", "0123abcd", "--json")
    assert code == 3 and report["reasons"][0]["code"] == "candidate_not_valid"


def test_a_plan_id_wins_over_a_file_of_the_same_name(repo, capsys, monkeypatch):
    monkeypatch.chdir(repo)
    plan = recorded(capsys, runs=3)
    (repo/plan[:8]).write_text("{}")
    code, report = call(capsys, "compare", plan[:8], plan[:8], "--json")
    assert code == 0 and report["verdict"] == "statistically tied"


def test_compare_with_receipt_files_names_the_commands_for_them(repo, capsys, tmp_path):
    (tmp_path/"old").write_text("{}")
    for sides in ((str(tmp_path/"old"), "0123abcd"), ("0123abcd", "new.json")):
        code, report = call(capsys, "compare", *sides, "--json")
        text = report["errors"][0]["message"]
        assert code == 2 and "compare reads plan IDs" in text
        assert "tallylock gate NEW.json --baseline OLD.json" in text and "--claims" in text
