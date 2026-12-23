"""Comparing two plans: setup fields, Welch noise interval and plain verdicts."""
from decimal import Decimal
import json
import math
import re
from pathlib import Path
import statistics

import pytest

from test_ledger import Project, SETUP, write_setup
from tallylock import compare, gate, ledger, noisecompare, receipt, tally


VECTORS = Path(__file__).parent/"vectors"


def make(tmp_path, name, scores, setup=None, failed=0):
    root = tmp_path / name
    root.mkdir()
    steps = [{"stdout": f"tallylock: score={score}\n"} for score in scores]
    steps += [{"stdout": "tallylock: score=0.99\n", "exit": 1}] * failed
    project = Project(root, steps)
    options = {} if setup is None else {"setup": write_setup(project, setup)}
    plan = project.plan(**options)
    for _ in steps:
        project.run(plan)
    return project.repo, plan.plan_id


def welch(a, b):
    """Independent float calculation with the same table rule: next smaller tabulated df."""
    va, vb = statistics.variance(a) / len(a), statistics.variance(b) / len(b)
    df = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    return statistics.mean(a) - statistics.mean(b), math.sqrt(va + vb), df


def test_clearly_different_means_are_not_tied_and_match_hand_calculation(tmp_path):
    left = make(tmp_path, "l", ["0.5", "0.6", "0.7"], SETUP)
    right = make(tmp_path, "r", ["0.1", "0.2", "0.3"], SETUP)
    result = compare.compare(left, right)
    assert result["format"] == "tallylock.compare.v1"
    assert result["comparable"] is True and result["verdict"] == "left is higher"
    diff, se, df = welch([0.5, 0.6, 0.7], [0.1, 0.2, 0.3])
    assert df == pytest.approx(4.0)
    half = 2.7764451 * se
    assert float(result["difference"]["mean"]) == pytest.approx(diff, abs=2e-6) == pytest.approx(0.4, abs=2e-6)
    assert float(result["difference"]["low"]) == pytest.approx(diff - half, abs=2e-6)
    assert float(result["difference"]["high"]) == pytest.approx(diff + half, abs=2e-6)
    assert Decimal(result["difference"]["low"]) <= Decimal(str(diff - half))
    assert Decimal(result["difference"]["high"]) >= Decimal(str(diff + half))
    assert all(isinstance(sentence, str) and "—" not in sentence for sentence in result["plain"])


def test_the_sentences_speak_of_the_newer_plan_by_its_id(tmp_path):
    high = make(tmp_path, "high", ["0.5", "0.6", "0.7"], SETUP)
    low = make(tmp_path, "low", ["0.1", "0.2", "0.3"], SETUP)
    one, two = high[1][:8], low[1][:8]
    down, up = compare.compare(high, low), compare.compare(low, high)
    assert down["plain"][0] == (f"Plan {two} scored lower than plan {one}, by more than run-to-run noise. "
                                "If a higher score is better, it got worse.")
    assert up["plain"][0] == (f"Plan {one} scored higher than plan {two}, by more than run-to-run noise. "
                              "If a higher score is better, it got better.")
    # The numbers of the report stay left minus right; the sentence turns them round.
    assert down["difference"]["mean"] == "0.400000" and down["difference"]["low"].startswith("0.")
    assert down["plain"][1] == (f"The average of plan {two} minus that of plan {one} is -0.400000, with a 95% range of "
                                f"-{down['difference']['high']} to -{down['difference']['low']}.")
    assert up["plain"][1].startswith(f"The average of plan {one} minus that of plan {two} is 0.400000, with a 95% range of 0.")
    gate = (f"  tallylock gate {two}.tallylock.json --baseline {one}.tallylock.json --score-direction higher "
            "--on-command-change accept")
    assert down["plain"][-3] == gate and "exit code is 0 either way" in down["plain"][-4]
    assert "command may differ" in down["plain"][-1] and "command" in [item["field"] for item in down["mismatches"]]
    assert f"Plan {one} has only 3 scored runs, and a range from so few is not reliable. Record 5 or more on each side" in down["plain"][2]
    assert "shows up" not in " ".join(down["plain"])
    tie = compare.compare(high, high)
    assert tie["plain"][:2] == [f"Plan {one} and plan {one} are tied: their averages differ by no more than run-to-run noise.",
                               f"The average of plan {one} minus that of plan {one} is 0.000000, with a 95% range of "
                               f"{tie['difference']['low']} to {tie['difference']['high']}."]


def either_way(left, right):
    """How often a gap this large shows up in either direction: the closed form of the t distribution for 8 degrees of
    freedom, so two sides of 5 runs with the same spread."""
    diff, se, df = welch(left, right)
    assert df == pytest.approx(8)
    angle = math.atan(abs(diff) / se / math.sqrt(8))
    square = math.cos(angle) ** 2
    return 1 - math.sin(angle) * (1 + square / 2 + 3 * square ** 2 / 8 + 15 * square ** 3 / 48)


def moved(scores, by):
    return [f"{float(score) + by:.4f}" for score in scores]


FIVE = ["0.5", "0.52", "0.51", "0.5", "0.53"]


def test_five_runs_a_side_say_how_often_chance_does_it(tmp_path):
    """It said "about 1 of 20" for every gap, also for one that chance hardly ever gives."""
    scores = {"a": FIVE, "b": moved(FIVE, .2), "big": moved(FIVE, .052), "near": moved(FIVE, .02), "down": moved(FIVE, -.025), "c": ["0.9", "0.91"],
              "flat": ["0.4"] * 5}
    sides = {name: make(tmp_path, name, values, SETUP) for name, values in scores.items()}

    def said(left, right):
        return [line for line in compare.compare(sides[left], sides[right])["plain"] if "shows up" in line]
    # The smallest number it can show stands for every rarer one too.
    assert said("a", "b") == said("b", "a") == ["With nothing changed, a gap this large in either direction shows up at most 2 times in 10,000."]
    assert said("a", "big") == ["With nothing changed, a gap this large in either direction shows up about 4 times in 10,000."]
    for name in ("near", "down"):
        [line] = said("a", name)
        count, base = re.fullmatch(r"With nothing changed, a gap this large in either direction shows up about (\d+) times in ([\d,]+)\.", line).groups()
        shown = int(count) / int(base.replace(",", ""))
        # Rounded up, and never by much.
        exact = either_way([float(item) for item in scores["a"]], [float(item) for item in scores[name]])
        assert .01 < exact < .05 and exact <= shown < exact + .0012
    assert said("a", "a") == []
    plain = compare.compare(sides["flat"], make(tmp_path, "flat2", ["0.3"] * 5, SETUP))["plain"]
    assert plain[2] == "Every run on each side gave the same value, so run-to-run noise does not explain the gap."
    # The smaller side is named, wherever it stands.
    for left, right in (("a", "c"), ("c", "a")):
        plain = compare.compare(sides[left], sides[right])["plain"]
        assert plain[2].startswith(f"Plan {sides['c'][1][:8]} has only 2 scored runs") and said(left, right) == []
    assert compare.compare(sides["a"], sides["a"])["plain"][-1] == "Both sides are the same plan, so tallylock gate would have no new runs to judge."


def test_a_tie_that_the_gate_calls_worse_says_so(tmp_path, monkeypatch):
    """The gate asks one question only, so it needs less evidence. Somebody who read "tied" shipped a version that it blocks."""
    old = make(tmp_path, "old", FIVE, SETUP)
    down, up, same = (make(tmp_path, name, moved(FIVE, by), SETUP) for name, by in (("down", -.0165), ("up", .0165), ("same", .001)))
    words = ("If a {} score is better, tallylock gate says that plan {} is worse. It asks only that one question, and that takes less "
             "evidence than a comparison in both directions.")
    for side, direction in ((down, "higher"), (up, "lower")):
        result = compare.compare(old, side)
        assert result["verdict"] == "statistically tied" and result["plain"][2] == words.format(direction, side[1][:8])
        # The gate itself, on the receipt files of these two plans.
        files = [receipt.build(Path(repo), plan)[0] for repo, plan in (old, side)]
        for way in ("higher", "lower"):
            report = gate.evaluate(files[1], gate.Options(score_direction=way, require_timestamp=False, on_command_change="accept"),
                                   baseline=files[0])
            assert (report["claims"]["score"] == "worse") is (way == direction)
    for left, right in ((old, same), (old, old)):
        result = compare.compare(left, right)
        assert result["verdict"] == "statistically tied" and "tallylock gate says" not in " ".join(result["plain"])
    # Clearly apart, the first sentence says it already.
    far = make(tmp_path, "far", moved(FIVE, -.2), SETUP)
    assert "tallylock gate says" not in " ".join(compare.compare(old, far)["plain"])
    monkeypatch.setattr(compare, "_would_block", lambda *sides: ["said"])
    assert "said" not in compare.compare(old, far)["plain"] and "said" in compare.compare(far, old)["plain"]


def test_a_tie_that_the_gate_does_not_pass_either_says_so(tmp_path):
    """One very bad run: "tied", nothing more, and then the printed command blocked."""
    old, wild = make(tmp_path, "old", FIVE, SETUP), make(tmp_path, "wild", [*FIVE[:4], "0.1"], SETUP)
    result = compare.compare(old, wild)
    assert result["verdict"] == "statistically tied"
    assert result["plain"][2] == (f"tallylock gate would block plan {wild[1][:8]} all the same, because these runs do not show that the "
                                  "score held. It says what is missing.")
    files = [receipt.build(Path(repo), plan)[0] for repo, plan in (old, wild)]
    for way in ("higher", "lower"):
        report = gate.evaluate(files[1], gate.Options(score_direction=way, require_timestamp=False, on_command_change="accept"),
                               baseline=files[0])
        assert [item["code"] for item in report["reasons"] if item["severity"] == "block"] == ["too_few_runs"]
    assert "tallylock gate would block" not in " ".join(compare.compare(wild, wild)["plain"])  # The same plan has no new runs.
    # Fewer than five runs: that they are too few is said already.
    few = compare.compare(old, make(tmp_path, "few", ["0.5", "0.52", "0.1"], SETUP))["plain"]
    assert "has only 3 scored runs" in few[2] and "tallylock gate would block" not in " ".join(few)


CASE_BY_CASE = "It compares case by case and asks only for a loss, and that takes less evidence."
SCORE_ONLY = "This comparison looks at the score only."
SAYS = "tallylock gate says that"
WOULD_BLOCK = ("tallylock gate would block plan bbbbbbbb all the same, because these runs do not show that the {} held. It says what is "
               "missing.")


@pytest.mark.parametrize("name, tied, words", [
    ("broken-cases-only", True, f"{SAYS} the pass rate of plan bbbbbbbb got worse. {CASE_BY_CASE}"),
    ("interventions-worse", True, f"{SAYS} the human intervention rate of plan bbbbbbbb got worse. {CASE_BY_CASE}"),
    ("worse", True, f"{SAYS} the pass rate and the cost per finished task of plan bbbbbbbb got worse. {CASE_BY_CASE}"),
    # A better score with a higher cost is worse for the gate too.
    ("cost-worse", False, f"{SAYS} the cost per finished task of plan bbbbbbbb got worse. {SCORE_ONLY}"),
    # Too little to say that nothing got worse. What did get worse is more important.
    ("ten-flaky-cases", True, WOULD_BLOCK.format("pass rate and the cost per finished task")),
    ("cost-baseline-lower-bound-unknown", False, WOULD_BLOCK.format("cost per finished task")),
    ("one-very-bad-run", True, f"{SAYS} the pass rate of plan bbbbbbbb got worse. {CASE_BY_CASE}"),
    ("not-worse", True, None), ("unclear", True, None), ("case-gone", True, None)])
def test_what_the_gate_says_of_two_plans_with_a_lock(monkeypatch, name, tied, words):
    folder = VECTORS/"compare-noise"/name
    files = {plan: noisecompare._state((folder/f"{side}.tallylock.json").read_bytes())[0]
             for plan, side in (("a" * 64, "baseline"), ("b" * 64, "candidate"))}
    monkeypatch.setattr(compare, "_as_the_gate_reads", lambda side: files[side[1]])
    sides = [(".", plan) for plan in files]
    infos = [state["manifest"]["metadata"]["tallylock_plan"] for state in files.values()]
    assert compare._would_block(*sides, *infos, tied) == ([] if words is None else [words])
    # One of them without a lock, or the same plan twice: the gate would not compare them.
    assert compare._would_block(*sides, {**infos[0], "lock": None}, infos[1], tied) == []
    assert compare._would_block(sides[0], sides[0], infos[0], infos[0], tied) == []
    # An import that does not check has no claims.
    files["a" * 64] = {**files["a" * 64], "import": {**files["a" * 64]["import"], "state": "inconsistent"}}
    assert compare._would_block(*sides, *infos, tied) == []


def test_nothing_is_said_for_a_gate_that_would_not_compare(tmp_path):
    """The newer plan did not record its test set, so the gate blocks for that and gives no answer about the score."""
    old, down = make(tmp_path, "old", FIVE, SETUP), make(tmp_path, "down", moved(FIVE, -.0165))
    result = compare.compare(old, down)
    assert result["verdict"] == "statistically tied" and "tallylock gate says" not in " ".join(result["plain"])


def test_plans_that_cannot_be_compared_get_no_gate_command(tmp_path):
    few = compare.compare(make(tmp_path, "a", ["0.5", "0.6"], SETUP), make(tmp_path, "b", ["0.1"], SETUP))
    one = compare.compare(make(tmp_path, "c", ["0.5"], SETUP), make(tmp_path, "d", ["0.1"], SETUP))
    assert "has 1 scored run and plan" in one["plain"][1]
    assert "has 2 scored runs and plan" in few["plain"][1] and not any("tallylock gate" in item for item in few["plain"])


def test_unequal_runs_use_welch_satterthwaite_df_floored(tmp_path):
    a, b = ["0.50", "0.62", "0.71", "0.55"], ["0.30", "0.20", "0.45"]
    result = compare.compare(make(tmp_path, "l", a, SETUP), make(tmp_path, "r", b, SETUP))
    fa, fb = [float(x) for x in a], [float(x) for x in b]
    diff, se, df = welch(fa, fb)
    assert 2 < df < 6 and df != int(df)
    table = {1: 12.7062047, 2: 4.3026527, 3: 3.1824463, 4: 2.7764451, 5: 2.5705818}
    half = table[int(df)] * se
    assert float(result["difference"]["low"]) == pytest.approx(diff - half, abs=2e-6)
    assert float(result["difference"]["high"]) == pytest.approx(diff + half, abs=2e-6)


def test_overlapping_noise_is_statistically_tied(tmp_path):
    left = make(tmp_path, "l", ["0.50", "0.60", "0.70"], SETUP)
    right = make(tmp_path, "r", ["0.45", "0.62", "0.68"], SETUP)
    result = compare.compare(left, right)
    assert result["verdict"] == "statistically tied" and result["comparable"] is True
    assert Decimal(result["difference"]["low"]) < 0 < Decimal(result["difference"]["high"])
    assert any("tied" in sentence for sentence in result["plain"])


def test_identical_scores_tie_even_with_zero_variance(tmp_path):
    left = make(tmp_path, "l", ["0.5", "0.5"], SETUP)
    right = make(tmp_path, "r", ["0.5", "0.5"], SETUP)
    result = compare.compare(left, right)
    assert result["verdict"] == "statistically tied"
    assert result["difference"] == {"mean": "0.000000", "low": "0.000000", "high": "0.000000"}
    other = make(tmp_path, "o", ["0.4", "0.4"], SETUP)
    assert compare.compare(left, other)["verdict"] == "left is higher"
    assert compare.compare(other, left)["verdict"] == "right is higher"


def test_failed_attempts_never_count_as_scores(tmp_path):
    left = make(tmp_path, "l", ["0.5", "0.6", "0.7"], SETUP, failed=2)
    right = make(tmp_path, "r", ["0.1", "0.2", "0.3"], SETUP)
    result = compare.compare(left, right)
    assert float(result["difference"]["mean"]) == pytest.approx(0.4, abs=2e-6)


@pytest.mark.parametrize("change, field", [
    ({"dataset": {**SETUP["dataset"], "sha256": "ee" * 32}}, "dataset"),
    ({"harness": {"name": "lm-eval", "version": "0.5.0"}}, "harness"),
    ({"prompt_template_sha256": "ee" * 32}, "prompt template"),
    ({"decoding": {**SETUP["decoding"], "temperature": "0.9"}}, "decoding.temperature"),
])
def test_blocking_differences_are_not_comparable(tmp_path, change, field):
    left = make(tmp_path, "l", ["0.5", "0.6", "0.7"], SETUP)
    right = make(tmp_path, "r", ["0.1", "0.2", "0.3"], {**SETUP, **change})
    result = compare.compare(left, right)
    assert result["comparable"] is False and result["verdict"] == "not comparable"
    assert result["difference"] is None
    blocking = [item for item in result["mismatches"] if item["blocks"]]
    assert [item["field"] for item in blocking] == [field]
    assert blocking[0]["left"] != blocking[0]["right"]
    assert any("not comparable" in sentence.lower() for sentence in result["plain"])


def test_dataset_without_hashes_falls_back_to_name_and_version(tmp_path):
    base = {key: value for key, value in SETUP.items() if key != "dataset"}
    left = make(tmp_path, "l", ["0.5", "0.6"], {**base, "dataset": {"name": "gsm8k", "version": "1.0"}})
    same = make(tmp_path, "s", ["0.5", "0.6"], {**base, "dataset": {"name": "gsm8k", "version": "1.0"}})
    newer = make(tmp_path, "n", ["0.5", "0.6"], {**base, "dataset": {"name": "gsm8k", "version": "2.0"}})
    assert compare.compare(left, same)["comparable"] is True
    result = compare.compare(left, newer)
    assert result["comparable"] is False and result["mismatches"][0]["field"] == "dataset"


def test_model_command_and_commit_differences_do_not_block(tmp_path):
    left = make(tmp_path, "l", ["0.5", "0.6", "0.7"], SETUP)
    right = make(tmp_path, "r", ["0.5", "0.6", "0.7"], {**SETUP, "model": {"name": "llama", "revision": "main"}})
    result = compare.compare(left, right)
    assert result["comparable"] is True
    soft = {item["field"]: item for item in result["mismatches"] if not item["blocks"]}
    assert "model" in soft and "command" in soft
    assert soft["model"]["left"] == "qwen main" and soft["model"]["right"] == "llama main"


def test_missing_fields_are_unknown_not_equal(tmp_path):
    left = make(tmp_path, "l", ["0.5", "0.6", "0.7"], SETUP)
    right = make(tmp_path, "r", ["0.5", "0.6", "0.7"])
    result = compare.compare(left, right)
    names = {item["field"] for item in result["unknown"]}
    assert {"dataset", "harness", "prompt template", "decoding.temperature", "model"} <= names
    assert result["comparable"] is True and result["mismatches"] and all(not m["blocks"] for m in result["mismatches"])
    assert any("unknown" in sentence.lower() or "not recorded" in sentence.lower() for sentence in result["plain"])
    partial = make(tmp_path, "p", ["0.5", "0.6", "0.7"], {key: value for key, value in SETUP.items() if key != "decoding"} | {"decoding": {"temperature": "0.7"}})
    result = compare.compare(left, partial)
    assert {"decoding.max_tokens", "decoding.greedy"} <= {item["field"] for item in result["unknown"]}
    assert "decoding.temperature" not in {item["field"] for item in result["unknown"]}


def test_fewer_than_two_scored_runs_cannot_tell(tmp_path):
    left = make(tmp_path, "l", ["0.5", "0.6", "0.7"], SETUP)
    right = make(tmp_path, "r", ["0.1"], SETUP)
    result = compare.compare(left, right)
    assert result["verdict"] == "not enough runs to tell"
    assert result["difference"] is None and result["comparable"] is True
    assert any("2" in sentence for sentence in result["plain"])


def test_result_is_canonical_json_and_left_right_order_mirrors(tmp_path):
    left = make(tmp_path, "l", ["0.5", "0.6", "0.7"], SETUP)
    right = make(tmp_path, "r", ["0.1", "0.2", "0.3"], SETUP)
    forward, backward = compare.compare(left, right), compare.compare(right, left)
    json.dumps(forward)
    assert Decimal(forward["difference"]["mean"]) == -Decimal(backward["difference"]["mean"])
    assert (forward["verdict"], backward["verdict"]) == ("left is higher", "right is higher")
