"""Runs that start at the same moment share one plan, and plans that were split before are named."""
import json

from tallylock import ledger
from portable import HANG
from test_every_attempt import intact, program  # noqa: F401 - program is a fixture


# Every process finds no plan before the first one writes its own.
SLOW = """
import time
from tallylock import ledger, schema
ledger.PLAN_WAIT = 300
real = schema.default_manifest
def slow(*a):
    time.sleep(1)
    return real(*a)
schema.default_manifest = slow
"""


def ended(children):
    found = []
    for child in children:
        out, err = child.communicate(timeout=HANG)
        found.append((child.returncode, json.loads(out), err.decode()))
    return found


def test_the_same_run_started_four_times_at_once_makes_one_plan(program):
    repo, start = program
    done = ended([start("run", "--json", "--no-anchor", "--", "echo", "tallylock: score=0.5", before=SLOW) for _ in range(4)])
    plans = ledger.list_plans(repo)
    assert len(plans) == 1
    ran = [report for code, report, _ in done if code == 0]
    # The others may come in time for a turn of their own. If not, they say so and run nothing.
    assert ran and all("another tallylock run is using this plan" in report["errors"][0]["message"]
                       for code, report, _ in done if code != 0)
    assert sorted(report["seq"] for report in ran) == list(range(1, len(ran) + 1))
    intact(repo, plans[0], len(ran))


def test_different_runs_started_at_once_get_their_own_numbers(program):
    repo, start = program
    done = ended([start("run", "--json", "--no-anchor", "--", "echo", str(number), before=SLOW) for number in range(4)])
    assert [code for code, _, _ in done] == [0] * 4
    plans = ledger.list_plans(repo)
    assert [ledger.load_plan(repo, plan)["metadata"]["tallylock_plan"]["plan_number"] for plan in plans] == [1, 2, 3, 4]


def test_a_stuck_process_does_not_hold_the_others_for_ever(program, monkeypatch):
    repo, start = program
    (repo/".tallylock").mkdir()
    with ledger._exclusive(repo/".tallylock/plans.lock", 0, ""):
        code, report, _ = ended([start("run", "--json", "--no-anchor", "--", "true", before="ledger.PLAN_WAIT = .2")])[0]
    assert code == 5 and "is making a plan here" in report["errors"][0]["message"]
    assert ended([start("run", "--json", "--no-anchor", "--", "true")])[0][0] == 0


def test_score_and_check_name_plans_that_were_split(program):
    repo, start = program
    run = ["run", "--json", "--no-anchor", "--", "echo", "tallylock: score=0.5"]
    plans = repo/".tallylock/plans"
    ended([start(*run)])
    first = ledger.list_plans(repo)[0]
    (plans/first).rename(repo/"aside")
    ended([start(*run)])
    (repo/"aside").rename(plans/first)
    twins = ledger.list_plans(repo)
    assert len(twins) == 2 and ledger.split_plans(repo) == [twins]
    text = f"Records {twins[0][:8]} and {twins[1][:8]} have the same code and command."
    code, report, err = ended([start("score", "--json")])[0]
    assert code == 0 and text in err and f"new runs go to {twins[1][:8]}" in err
    assert text in ended([start("check", "--json", report["claim"])])[0][2]
    assert ended([start(*run)])[0][1]["plan_id"] == twins[1]
    ended([start("run", "--json", "--no-anchor", "--", "true")])
    assert ledger.split_plans(repo) == [twins]


def test_a_plan_on_its_own_is_not_named(program):
    repo, start = program
    for argument in ("a", "b"):
        ended([start("run", "--json", "--no-anchor", "--", "echo", argument)])
    assert ledger.split_plans(repo) == [] and ended([start("score", "--json")])[0][2] == ""
