"""refresh asks for what a run asked for and did not get, and for nothing else."""
import json

import pytest

from tallylock import cli, ledger, stamps
from test_ledger import Project
from test_stamps import SCORE, attempts, pending, service, tokens  # noqa: F401 - service is a fixture


@pytest.fixture
def project(tmp_path, monkeypatch, service):
    """A folder for the command line. Its two standard services are the test's own, and one of them can be silent."""
    made = Project(tmp_path, [SCORE] * 8)
    monkeypatch.setattr(cli, "_repo", lambda: made.repo)
    monkeypatch.setattr(ledger.rfc3161, "DEFAULT_TSAS", (service.url("one"), service.url("two", "localhost")))
    monkeypatch.setattr(ledger, "upgrade_heads", lambda repo, plan_id, **_: {"heads": []})
    service.behavior.update(one="ok", two="ok")
    return made


def refreshed(capsys, *argv):
    assert cli.main(["refresh", "--json", *argv]) == 0
    report = json.loads(capsys.readouterr().out)
    assert cli.main(["refresh", "--human", *argv]) == 0
    return {plan["plan_id"]: (plan["asked"], plan["instant"]["state"]) for plan in report["plans"]}, capsys.readouterr().out.splitlines()


def silent(project, *options):
    """A record whose runs asked for no timestamp."""
    plan = project.plan(new_record=True)
    project.run(plan)
    return plan


def test_nobody_is_asked_about_a_record_that_wanted_no_timestamp(project, service, capsys):
    wanted = project.plan()
    attempts(project, wanted, 1, tsas=None)
    plain = silent(project)
    before = len(service.calls)
    found, lines = refreshed(capsys)
    assert found == {wanted.plan_id: (True, "stamped"), plain.plan_id: (False, "not_requested")} and len(service.calls) == before
    assert lines == ["Checked 2 records.", f"- Record {wanted.plan_id[:8]}: timestamps refreshed.",
                     "No new timestamp was asked for 1 record, because its last run asked for none, as far as this folder knows: "
                     f"{plain.plan_id[:8]}. To ask for it: tallylock refresh --plan {plain.plan_id[:8]}"]
    assert not tokens(project, plain)
    # Who names the record gets one. From then on it has a stamp, but its last run still asked for none.
    found, lines = refreshed(capsys, "--plan", plain.plan_id[:8])
    assert found == {plain.plan_id: (True, "stamped")} and lines == ["Checked 1 record.", f"- Record {plain.plan_id[:8]}: timestamps refreshed."]
    assert {state for *_, state in tokens(project, plain)} == {"verified"} and refreshed(capsys)[0][plain.plan_id] == (False, "not_requested")


def test_what_an_older_run_wanted_is_still_asked_for(project, service, capsys):
    """And not a stamp for the newest one, which wanted none."""
    plan = project.plan()
    service.behavior.update(two="refuse")
    attempts(project, plan, 1, tsas=None)
    project.run(plan)
    assert set(pending(plan)) == {"1"}
    service.behavior.update(two="ok")
    assert ledger.wanted_stamps(project.repo, plan.plan_id) == (True, False)
    assert cli.main(["refresh", "--human"]) == 0
    assert capsys.readouterr().out.splitlines() == ["Checked 1 record.", f"- Record {plan.plan_id[:8]}: timestamps refreshed."] and not pending(plan)
    assert refreshed(capsys)[0] == {plan.plan_id: (False, "not_requested")}
    assert [item for item in tokens(project, plan) if item[0] == 2] == [] and len(tokens(project, plan)) == 2


def test_no_instant_service_is_asked_when_only_the_calendars_were(project, service, capsys):
    plan = project.plan()
    ledger.run_attempts(plan, 1, anchor=True, tsa=False, stdout=open("/dev/null", "wb"), stderr=open("/dev/null", "wb"),
                        calendar_submit=lambda *_, **__: 1/0)
    before = len(service.calls)
    assert ledger.wanted_stamps(project.repo, plan.plan_id) == (True, False)
    calls = []
    real, ledger.finish_stamps = ledger.finish_stamps, lambda *args, **_: calls.append(args)
    try:
        assert refreshed(capsys)[0] == {plan.plan_id: (True, "not_requested")} and calls and len(service.calls) == before
    finally:
        ledger.finish_stamps = real
    # Once the calendars have answered, the record waits for nothing, and its proof can still get better.
    (plan.directory/stamps.PENDING_FILE).unlink()
    assert ledger.wanted_stamps(project.repo, plan.plan_id) == (True, False)


@pytest.mark.parametrize("trace", ["a stamp", "a list", "nothing"])
def test_a_record_from_before_wanted_stamps_when_it_has_a_trace_of_one(project, service, capsys, trace):
    plan = project.plan()
    if trace == "nothing":
        project.run(plan)
    else:
        service.behavior.update(one="ok" if trace == "a stamp" else "refuse", two="refuse")
        attempts(project, plan, 1, tsas=None)
        if trace == "a stamp":
            (plan.directory/stamps.PENDING_FILE).unlink()
        assert len(tokens(project, plan)) == (trace == "a stamp") and (plan.directory/stamps.PENDING_FILE).exists() == (trace == "a list")
    (project.repo/".tallylock/local"/f"{plan.plan_id}.json").unlink()
    service.behavior.update(one="ok", two="ok")
    wanted = trace != "nothing"
    assert ledger.wanted_stamps(project.repo, plan.plan_id) == (wanted, wanted)
    assert refreshed(capsys)[0][plan.plan_id][0] == wanted and len(tokens(project, plan)) == (2 if wanted else 0)


def test_a_record_without_a_run_does_not_stop_the_others(project, capsys):
    stamps.Pending(project.plan().directory).want(1, True, ("freetsa.org",))  # Its first run was about to start.
    plan = project.plan(new_record=True)
    attempts(project, plan, 1, tsas=None)
    found, lines = refreshed(capsys)
    assert sorted(found.values()) == [(False, "not_requested"), (True, "stamped")]


def test_many_records_are_not_all_named(project, capsys):
    from tallylock import render
    plans = [{"plan_id": f"{n:064x}"[::-1], "asked": False} for n in range(12)]
    [first, last] = render._refresh({"plans": plans}, {})
    assert first == "Checked 12 records." and last.startswith("No new timestamp was asked for 12 records, because their last runs asked for none, ")
    assert last.endswith(f", {plans[9]['plan_id'][:8]} and 2 more. To ask for one of them: tallylock refresh --plan ID")
