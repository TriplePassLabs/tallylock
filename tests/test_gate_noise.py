"""0.3 Parts 1 and 2.1 in tallylock gate and compare --claims: vectors, report shape, texts, options and the comment."""
import importlib.util
import json
from pathlib import Path
import re
import sys

import pytest

from tallylock import canonical, cli, gate, gatewords, ledgerstore, noisecompare


VECTORS = Path(__file__).parent/"vectors"
FOLDERS = ("noise", "compare-noise", "gate-noise")
CASES = VECTORS/"gate-noise"
CASE_DIRS = sorted(path for path in CASES.iterdir() if path.is_dir() and path.name != "roots")
PAIR_DIRS = sorted(path for path in (VECTORS/"compare-noise").iterdir() if path.is_dir())


def _load(name):
    spec = importlib.util.spec_from_file_location(name, VECTORS/f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


GENERATOR = _load("make_noise_vectors")
GATES = GENERATOR.gates


def expected(name):
    return json.loads((CASES/name/"expected.json").read_text())


@pytest.mark.parametrize("case", CASE_DIRS, ids=lambda path: path.name)
def test_every_gate_vector_gives_its_expected_report_and_texts(case, tmp_path):
    report, summary = GATES.run(case, tmp_path, "noise")
    assert GENERATOR.expected_gate(report) == json.loads((case/"expected.json").read_text())
    for name, data in (("expected-summary.md", summary),
                       ("expected-comment.md", (tmp_path/"comment.md").read_bytes()
                        if (tmp_path/"comment.md").exists() else None)):
        assert (case/name).exists() == (data is not None)
        assert data is None or data == (case/name).read_bytes()


@pytest.mark.parametrize("case", PAIR_DIRS, ids=lambda path: path.name)
def test_every_comparison_vector_gives_its_whole_result(case, capsys):
    files = [case/"baseline.tallylock.json", case/"candidate.tallylock.json"]
    wanted = json.loads((case/"expected.json").read_text())
    assert noisecompare.compare(*(path.read_bytes() for path in files)) == wanted
    code = cli.main(["compare", *map(str, files), "--claims", "--json"])
    assert json.loads(capsys.readouterr().out) == {**wanted, "code": code}
    states = {wanted[name]["state"] for name in noisecompare.CLAIMS if wanted[name] is not None}
    assert code == (3 if states & {"worse", "unknown", "not_comparable"} else 0)


def test_noise_vectors_regenerate_byte_identical(tmp_path):
    GENERATOR.generate(tmp_path/"out")
    for folder in FOLDERS:
        fresh = {path.relative_to(tmp_path/"out"/folder): path for path in (tmp_path/"out"/folder).rglob("*")
                 if path.is_file()}
        committed = {path.relative_to(VECTORS/folder): path for path in (VECTORS/folder).rglob("*")
                     if path.is_file() and path.name != "README.md"}
        assert sorted(fresh) == sorted(committed)
        assert [name for name in fresh if fresh[name].read_bytes() != committed[name].read_bytes()] == []


def test_the_vectors_cover_every_state_reason_and_new_code():
    rule = {kind: json.loads((VECTORS/"noise"/f"{kind}.json").read_text())
            for kind in ("pass_rate", "interventions", "cost", "score")}
    for kind, items in rule.items():
        found = [item["expected"] for item in items]
        assert len({item["name"] for item in items}) == len(items)
        assert {item["state"] for item in found} - {"not_comparable"} == {"worse", "unclear", "not_worse",
                                                                          "unknown"}, kind
        assert any(item.get("better") for item in found)
    assert {item["expected"]["reason"] for item in rule["cost"]} == {None, "too_few_runs", "cost_unknown"}
    tests = [item["expected"]["test"] for item in rule["pass_rate"] if item["expected"]["test"]]
    assert {test["method"] for test in tests} == {"exact", "normal"}
    assert {test["run_guard"] for test in tests} == {"agrees", "disagrees", "not_possible"}
    codes = {item["code"] for case in CASE_DIRS for item in expected(case.name)["reasons"]}
    assert codes >= {"claim_worse", "claim_unclear", "too_few_runs", "cases_broken", "drop_within_tolerance",
                     "claim_unknown", "unscored_runs", "command_changed", "setup_changed", "setup_differs",
                     "dataset_unknown", "policy_changed", "lock_changed", "candidate_no_lock", "anchor_claim_worse"}


def test_the_report_is_closed_and_names_the_new_policy(tmp_path):
    report, _ = GATES.run(CASES/"worse", tmp_path, "noise")
    assert list(report) == ["format", "code", "verdict", "reasons", "tallylock_version", "policy", "candidate",
                            "baseline", "compare", "anchor", "earlier_plans", "store_tip", "claims", "tolerance",
                            "identical_to_baseline", "identical_case_results", "context", "no_baseline", "trust",
                            "earlier_verdicts"]
    assert report["format"] == "tallylock.release-gate.v2"
    assert list(report["compare"]) == ["format", "reason", "same_plan", "baseline", "candidate", "min_detectable",
                                       "pass_rate", "cost", "interventions", "score", "setup"]
    policy = report["policy"]
    assert (policy["rule"], policy["min_detectable"], policy["on_unclear"]) == ("noise", "0.10", "warn")
    assert policy["score_direction"] is None and policy["on_dataset_unknown"] == "warn"
    assert report["claims"] == {"pass_rate": "worse", "cost": "worse", "interventions": "not_worse",
                                "score": "disabled"}
    # A stored report must stay readable: strict JSON holds no number past 2^53.
    assert canonical.loads(json.dumps(report).encode()) == report
    # The exact rule keeps the 0.2 report: no new key anywhere.
    exact, _ = GATES.run(GATES.OUT/"pass-equal", tmp_path)
    assert exact["format"] == "tallylock.release-gate.v1" and "rule" not in exact["policy"]
    assert "earlier_verdicts" not in exact and "score" not in exact["claims"]


@pytest.mark.parametrize("name, code, words", [
    ("worse", "claim_worse", "with nothing changed, a drop this large shows up at most 0.01% of the time"),
    ("broken-cases-only", "claim_worse", "passed every baseline run and no candidate run, more than chance explains"),
    ("broken-cases-hidden", "cases_broken", "did not fall, because other cases improved"),
    ("tolerance-hides-broken-cases", "cases_broken", "fell by no more than the tolerance of 0.05"),
    ("tolerance-holds-a-real-drop", "drop_within_tolerance", "inside the tolerance of 0.25"),
    ("tolerance-passed", "claim_worse", "beyond the tolerance of 0.1"),
    ("unclear", "claim_unclear", "within run-to-run noise"),
    ("run-guard-disagrees", "claim_unclear", "One bad run can do this."),
    ("one-run-a-side", "too_few_runs", "the baseline has 1 completed run and the candidate has 1, and each side needs"),
    ("same-plan-no-later-run", "too_few_runs", "only its runs after the baseline's last one count"),
    ("too-few-cases", "too_few_runs", "about 2 of 12 cases that always passed broke"),
    ("plain-too-uneven", "too_few_runs", "a drop of 0.209 would look like noise"),
    ("plain-no-direction", "candidate_no_lock", "pass --score-direction higher or lower"),
    ("plain-policy-direction-changed", "policy_changed", "used the score direction lower with a tolerance of 0.02"),
    ("plain-policy-tolerance-widened", "policy_changed", "with a tolerance of 0.01. This check uses higher with 0.02"),
    ("plain-setup-changed", "setup_changed", "record a different dataset"),
    ("plain-model-changed", "setup_differs", "the change under test: model, code version."),
    ("lock-dropped", "lock_changed", "The baseline has a lock and the candidate has none"),
    ("lock-added", "lock_changed", "The candidate has a lock and the baseline has none")])
def test_reason_sentences_say_what_happened(name, code, words):
    details = [item["detail"] for item in expected(name)["reasons"] if item["code"] == code]
    assert details and any(words in detail for detail in details)


def test_an_unknown_claim_can_be_allowed_and_an_unclear_one_can_block():
    allowed = expected("too-few-runs-allowed")
    assert allowed["verdict"] == "pass"
    assert {item["severity"] for item in allowed["reasons"] if item["code"] == "too_few_runs"} == {"warn"}
    assert [item["severity"] for item in expected("unclear-blocks")["reasons"] if item["code"] == "claim_unclear"] == [
        "block", "block"]


def test_file_text_reaches_the_comment_only_inside_code_spans(tmp_path):
    report, _ = GATES.run(CASES/"hostile-case-names", tmp_path, "noise")
    text = (tmp_path/"comment.md").read_text()
    bare = re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", "", text)
    for name in report["compare"]["pass_rate"]["broken"]["cases"]:
        assert name not in bare
    assert "- `@org/team`" in text and "@" not in bare and "example.com/x" not in bare and "<img" not in bare
    assert "- ``` `` ```" in text and "- `` `tick` ``" in text
    # The tag and a hostile URL come from the declared context.
    report["context"].update(baseline_tag="v1 @org/team `x`", run_url="https://e.com/a) [x](javascript:1",
                             receipt_url="javascript:alert(1)")
    text = gate.comment(report, {})
    assert "`` v1 @org/team `x` ``" in text and "javascript" not in text and "[Run]" not in text


@pytest.mark.parametrize("value, span", [("a", "`a`"), ("`", "`` ` ``"), ("a``b", "```a``b```"), (" a", "`  a `"),
                                         ("", "`  `")])
def test_a_code_span_is_fenced_past_the_longest_run_of_backticks(value, span):
    assert gatewords.code_span(value) == span


def test_a_release_tag_in_a_reason_is_not_a_link(tmp_path):
    report, _ = GATES.run(CASES/"not-worse", tmp_path, "noise")
    report["reasons"].append({"code": "no_baseline", "severity": "block", "claim": None,
                              "detail": "No baseline was found, but release www.evil.com/x carries a receipt file."})
    assert "www\\.evil\\.com/x" in gate.comment(report, {})


def test_the_comment_fits_one_screen_and_names_at_most_ten_cases(tmp_path):
    report, _ = GATES.run(CASES/"worse", tmp_path, "noise")
    broken = report["compare"]["pass_rate"]["broken"]
    broken.update(count=70, cases=[f"case-{index:03d}" for index in range(50)], left_out=20)
    text = gate.comment(report, {})
    assert text.count("- `case-") == 10 and "- and 60 more" in text
    assert text.splitlines()[0] == "### TallyLock (release): worse, check blocked"
    for case in CASE_DIRS:
        if (case/"expected-comment.md").exists():
            assert len((case/"expected-comment.md").read_text().splitlines()) <= 45, case.name


@pytest.mark.parametrize("name, line", [
    ("worse", "worse, check blocked"), ("better", "better, check passed"), ("unclear", "no clear change, check passed"),
    ("one-run-a-side", "not enough runs, check blocked"), ("too-few-cases", "not enough runs, check blocked"),
    ("not-worse", "no clear change, check passed"), ("plain-no-direction", "not compared, check blocked"),
    ("anchor-worse", "worse than the anchor, check blocked")])
def test_the_first_line_of_the_comment_is_the_verdict(name, line):
    assert (CASES/name/"expected-comment.md").read_text().splitlines()[0] == f"### TallyLock (release): {line}"


def test_a_slow_drift_against_the_anchor_is_named_first():
    text = (CASES/"anchor-worse"/"expected-comment.md").read_text()
    assert "Compared with the anchor: The pass rate fell from 0.907 to 0.673." in text
    assert text.count("Compared with the anchor") == 2 and "No claim got worse" not in text
    assert re.search(r"· anchor plan [0-9a-f]{8}$", text.strip())


def test_equal_results_are_a_note_and_stay_out_of_the_comment(tmp_path):
    """A steady eval that passes gives equal results on every run, so they are no warning."""
    wanted = expected("not-worse")
    assert [(item["code"], item["severity"]) for item in wanted["reasons"]] == [
        ("identical_to_baseline", "note"), ("identical_case_results", "note")]
    text = (CASES/"not-worse"/"expected-comment.md").read_text()
    assert "same case results" not in text and "Warning" not in text
    assert "Note: `identical_to_baseline`" in (CASES/"not-worse"/"expected-summary.md").read_text()
    # A real drop inside the tolerance is a note too: the summary has it, the comment does not.
    held = CASES/"tolerance-holds-a-real-drop"
    assert "drop_within_tolerance" in (held/"expected-summary.md").read_text()
    assert "inside the tolerance" not in (held/"expected-comment.md").read_text()


@pytest.mark.parametrize("extra, severity, code", [([], "note", 0), (["--on-identical", "note"], "note", 0),
                                                   (["--on-identical", "warn"], "warn", 0),
                                                   (["--on-identical", "block"], "block", 3)])
def test_the_severity_of_equal_results_can_be_set(extra, severity, code, capsys):
    case = CASES/"not-worse"
    files = [str(case/"candidate.tallylock.json"), "--baseline", str(case/"baseline.tallylock.json")]
    assert cli.main(["gate", *files, "--no-require-timestamp", *extra, "--json"]) == code
    report = json.loads(capsys.readouterr().out)
    assert [item["severity"] for item in report["reasons"]] == [severity, severity]
    assert report["policy"]["on_identical"] == severity


def test_the_exact_rule_keeps_the_warning_for_equal_results(capsys):
    case = CASES/"not-worse"
    assert cli.main(["gate", str(case/"candidate.tallylock.json"), "--baseline", str(case/"baseline.tallylock.json"),
                     "--rule", "exact", "--no-require-timestamp", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert [item["severity"] for item in report["reasons"]] == ["warn", "warn"]
    assert report["policy"]["on_identical"] == "warn"


def test_tables_say_not_enough_runs_and_keep_unknown_for_unknown_costs():
    for name in ("one-run-a-side", "too-few-cases"):
        for text in ("expected-comment.md", "expected-summary.md"):
            rows = [line for line in (CASES/name/text).read_text().splitlines() if line.startswith("| pass rate |")]
            assert len(rows) == 1 and "| not enough runs |" in rows[0]
    cost = (CASES/"cost-baseline-lower-bound-unknown"/"expected-comment.md").read_text()
    assert re.search(r"^\| cost per finished task \|.*\| unknown \|$", cost, re.M)
    # The words change, not the state in the report.
    assert expected("one-run-a-side")["claims"]["pass_rate"] == "unknown"


def test_a_cost_that_alone_cannot_be_judged_names_the_way_out():
    way = "Record more runs, or pass --allow-unknown cost when the cost is not something to block on."
    blocked = expected("run-guard-disagrees")
    assert blocked["verdict"] == "blocked"
    assert [item["detail"].endswith(way) for item in blocked["reasons"] if item["code"] == "too_few_runs"] == [True]
    assert way in (CASES/"run-guard-disagrees"/"expected-comment.md").read_text()
    # Allowed already, or not alone: no such advice.
    allowed = expected("cost-too-uneven-allowed")
    assert allowed["verdict"] == "pass"
    for case in (allowed, expected("one-run-a-side"), expected("too-few-cases")):
        details = [item["detail"] for item in case["reasons"] if item["code"] == "too_few_runs"]
        assert details and not any("--allow-unknown" in detail for detail in details)


def test_one_of_a_thing_is_written_in_the_singular(tmp_path):
    def words(path):
        """The text without the claim lines in the fence at the end, which keep their 0.2 form."""
        return path.read_text().split("```")[0]
    summary = words(CASES/"one-run-a-side"/"expected-summary.md")
    assert summary.count("; 1 run, 1 completed, 0 failed") == 2
    assert "This file holds the 1 attempt this plan allows." in summary
    broken = {"count": 1, "cases": ["a"], "left_out": 0, "significant": True}
    assert gatewords.broken_title(broken) == "Broken case (1). It passed every baseline run and no candidate run:"
    assert gatewords.broken_title({**broken, "significant": False}).startswith("Possibly broken case (1). It passed ")
    assert gate._detail("unscored_runs", {"base": 1, "cand": 2}).startswith(
        "1 completed baseline run and 2 completed candidate runs carry no score")
    for case in CASE_DIRS:
        for path in case.glob("expected*"):
            assert not re.search(r"(?<!of )\b1 (completed |failed |candidate |baseline )?(runs|attempts|cases|plans)\b",
                                 words(path)), path


def test_the_first_line_of_the_comment_stands_alone():
    """The action puts its own headline there when a pull request changes the check itself (0.3 A-2)."""
    for path in CASES.glob("*/expected-comment.md"):
        lines = path.read_text().splitlines()
        assert re.fullmatch(r"### TallyLock \([a-z0-9-]+\): [a-z ,]+, check (passed|blocked)", lines[0])
        assert lines[1] == "" and lines[2] != "" and not any(line.startswith("#") for line in lines[1:]), path


def test_earlier_verdicts_keep_one_line_each():
    text = (CASES/"earlier-verdicts"/"expected-comment.md").read_text()
    assert "- run 99, attempt 1: **blocked**\n- run 99, attempt 2: passed\n" in text


def test_human_output_reads_as_plain_sentences(capsys):
    case = CASES/"worse"
    with GATES.vector_roots(case):
        code = cli.main(["gate", str(case/"candidate.tallylock.json"), "--baseline",
                         str(case/"baseline.tallylock.json"), "--candidate-commit", GATES.CAND_HEAD,
                         "--baseline-commit", GATES.BASE_HEAD, "--human"])
    lines = capsys.readouterr().out.splitlines()
    assert code == 3 and lines[0] == "TallyLock release check: blocked, worse."
    assert lines[1] == "pass rate: worse; candidate 0.673, worst 0.633; baseline 0.907, worst 0.867; tolerance 0."
    assert not any(line.startswith("score:") for line in lines)
    assert "- case-001" in lines and any(line.startswith("What this check could see: ") for line in lines)
    code = cli.main(["compare", str(case/"baseline.tallylock.json"), str(case/"candidate.tallylock.json"), "--claims",
                     "--human"])
    text = capsys.readouterr().out
    assert code == 3 and text.startswith("Pass rate: worse. The pass rate fell from 0.907 to 0.673.")
    assert "Exit code 3: at least one claim type is worse or unknown." in text
    other = VECTORS/"compare"/"different-case-ids"
    cli.main(["compare", str(other/"baseline.tallylock.json"), str(other/"candidate.tallylock.json"), "--claims",
              "--human"])
    assert "Not comparable: the two receipt files were built from different locks." in capsys.readouterr().out


def test_min_detectable_reaches_compare(capsys):
    case = VECTORS/"compare-noise"/"too-few-cases"
    files = [str(case/"baseline.tallylock.json"), str(case/"candidate.tallylock.json")]
    assert cli.main(["compare", *files, "--claims", "--json"]) == 3
    assert cli.main(["compare", *files, "--claims", "--min-detectable", "0.2", "--json"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [json.loads(line)["min_detectable"] for line in lines] == ["0.10", "0.2"]


@pytest.mark.parametrize("extra", [
    ["--rule", "loose"], ["--rule", "exact", "--on-unclear", "warn"], ["--rule", "exact", "--min-detectable", "0.2"],
    ["--rule", "exact", "--score-direction", "higher"], ["--rule", "exact", "--comment-md", "c.md"],
    ["--rule", "exact", "--on-identical", "note"], ["--on-identical", "accept"],
    ["--score-tolerance", "0.1"], ["--on-command-change", "accept"], ["--on-dataset-unknown", "block"],
    ["--score-direction", "up"], ["--score-direction", "higher", "--score-tolerance", "-1"],
    ["--score-direction", "higher", "--score-tolerance", "1e-2"], ["--min-detectable", "0"],
    ["--min-detectable", "1.5"], ["--min-detectable", "10%"]])
def test_gate_option_mistakes_are_refused_with_exit_two(extra, capsys):
    case = CASES/"not-worse"
    code = cli.main(["gate", str(case/"candidate.tallylock.json"), "--baseline", str(case/"baseline.tallylock.json"),
                     *extra, "--json"])
    assert code == 2 and json.loads(capsys.readouterr().out)["code"] == 2


@pytest.mark.parametrize("extra", [["--rule", "noise"], ["--min-detectable", "0.2"],
                                   ["--claims", "--rule", "exact", "--min-detectable", "0.2"],
                                   ["--claims", "--min-detectable", "2"]])
def test_compare_option_mistakes_are_refused_with_exit_two(extra, capsys):
    case = VECTORS/"compare-noise"/"worse"
    assert cli.main(["compare", str(case/"baseline.tallylock.json"), str(case/"candidate.tallylock.json"), *extra,
                     "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["code"] == 2


@pytest.mark.parametrize("bad", [{}, [{"run_id": 1}], [{"run_id": 1, "run_attempt": 1, "verdict": "green"}],
                                 [{"run_id": "1", "run_attempt": 1, "verdict": "pass"}],
                                 [{"run_id": 0, "run_attempt": 1, "verdict": "pass"}],
                                 [{"run_id": 1, "run_attempt": 1, "verdict": "pass", "note": "x"}]])
def test_earlier_verdicts_outside_the_closed_shape_are_refused(bad, tmp_path, capsys):
    case = CASES/"not-worse"
    (tmp_path/"earlier.json").write_text(json.dumps(bad))
    code = cli.main(["gate", str(case/"candidate.tallylock.json"), "--baseline", str(case/"baseline.tallylock.json"),
                     "--earlier-verdicts", str(tmp_path/"earlier.json"), "--json"])
    assert code == 2 and json.loads(capsys.readouterr().out)["code"] == 2


def test_stored_gate_reports_of_both_versions_are_read():
    for version in ("v1", "v2"):
        value = {"format": f"tallylock.release-gate.{version}", "verdict": "pass"}
        assert ledgerstore.gate_report(canonical.dumps(value)) == value
    assert ledgerstore.gate_report(canonical.dumps({"format": "tallylock.release-gate.v3", "verdict": "pass"})) is None


def test_a_setup_that_cannot_be_read_blocks_the_plain_score(tmp_path):
    """A receipt file passes its checks with any setup value, so the gate checks it before it compares."""
    data = []
    for name in ("baseline", "candidate"):
        case = CASES/"plain-higher-not-worse"/f"{name}.tallylock.json"
        data.append(gate._Side(case.read_bytes()).state)
    data[1]["manifest"]["metadata"]["tallylock_plan"]["setup"] = {"dataset": ["not", "an", "object"]}
    out = noisecompare.compare_sides(*data, "higher", "0", "0.10")
    assert out["reason"] == "setup_unreadable" and out["score"] == {"state": "not_comparable"}
    reasons = gate._Reasons()
    gate._against_scores(out, gate.Options(score_direction="higher"), reasons.add, "baseline")
    assert [(item["code"], item["severity"]) for item in reasons.items] == [("setup_changed", "block")]
    assert "cannot be read" in reasons.items[0]["detail"]


def test_names_from_a_decoding_setting_never_reach_a_reason():
    states = [gate._Side((CASES/"plain-higher-not-worse"/f"{name}.tallylock.json").read_bytes()).state
              for name in ("baseline", "candidate")]
    for state, value in zip(states, (1, 2)):
        state["manifest"]["metadata"]["tallylock_plan"]["setup"] = {"decoding": {"<b>@org</b>": value, "other": value}}
    out = noisecompare.compare_sides(*states, "higher", "0", "0.10")
    assert out["reason"] == "different_setup" and out["setup"]["blocking"] == ["decoding"]


def test_two_real_runs_with_a_dataset_are_gated_by_their_plain_score(tmp_path, monkeypatch, capsys):
    """run --dataset, export and gate end to end, with a planted drop and then a changed test set."""
    from test_ledger import FakeGit
    from tallylock import ledger
    monkeypatch.setattr(cli, "_repo", lambda: tmp_path/"repo")
    monkeypatch.setattr(ledger, "_git", FakeGit())
    (tmp_path/"repo").mkdir()
    data, config = tmp_path/"golden.jsonl", tmp_path/"repo"/"level.txt"
    data.write_text("{}\n")
    code = ("import pathlib, sys; seed = int(sys.argv[1]); "
            f"level = float(pathlib.Path({str(config)!r}).read_text()); "
            "print(f'tallylock: score={level + seed / 1000}')")
    command = [sys.executable, "-c", code, "{seed}"]

    def record(level, name):
        config.write_text(level)
        assert cli.main(["run", "--repeat", "3", "--config", str(config), "--dataset", str(data), "--no-anchor",
                         "--no-tsa", "--json", "--", *command]) == 0
        plan = ledger.list_plans(tmp_path/"repo")
        newest = max(plan, key=lambda item: ledger.load_plan(tmp_path/"repo", item)["metadata"]["tallylock_plan"][
            "plan_number"])
        assert cli.main(["export", newest[:8], "--format", "receipt", "--out", str(tmp_path/name), "--json"]) == 0

    def check(name):
        capsys.readouterr()
        code = cli.main(["gate", str(tmp_path/name), "--baseline", str(tmp_path/"base.json"), "--score-direction",
                         "higher", "--no-require-timestamp", "--allow-dirty", "--json"])
        report = json.loads(capsys.readouterr().out)
        return code, [item["code"] for item in report["reasons"]]
    record("0.9", "base.json")
    record("0.7", "worse.json")
    record("0.95", "better.json")
    assert check("worse.json") == (3, ["setup_differs", "claim_worse"])
    assert check("better.json") == (0, ["setup_differs"])
    data.write_text("{}\n{}\n")
    record("0.95", "other-set.json")
    assert check("other-set.json") == (3, ["setup_changed", "setup_differs"])


def test_the_exact_rule_still_refuses_a_context_key_that_0_2_did_not_know(tmp_path, capsys):
    case = CASES/"not-worse"
    (tmp_path/"context.json").write_text(json.dumps({"receipt_url": "https://example.com/r"}))
    args = ["gate", str(case/"candidate.tallylock.json"), "--baseline", str(case/"baseline.tallylock.json"),
            "--context", str(tmp_path/"context.json"), "--no-require-timestamp", "--json"]
    assert cli.main(args) == 0
    capsys.readouterr()
    assert cli.main([*args, "--rule", "exact"]) == 2
    assert "receipt_url" not in capsys.readouterr().out
