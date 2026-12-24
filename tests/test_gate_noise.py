"""0.3 Parts 1 and 2.1 in tallylock gate and compare --claims: vectors, report shape, texts, options and the comment."""
import contextlib
from fractions import Fraction
import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
import sys

import pytest

from tallylock import canonical, capabilities, cli, gate, gatewords, ledgerstore, noise, noisecompare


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
    report = json.loads(capsys.readouterr().out)
    # The command says first which records it compares. This repository does not have their commits.
    sides, order, moved = report.pop("sides"), report.pop("order"), report.pop("lock_changed", None)
    assert ("failures" in report) == (wanted["reason"] is None and any(wanted[side]["failed"] for side in ("baseline", "candidate")))
    report.pop("failures", None)
    # A side that gave mostly errors is compared in this file, and the command says nothing of the claims then (0.3.7).
    assert ("results" in report) == (case.name in ("errors-in-every-result", "errors-in-half-of-the-baseline"))
    if "results" in report:
        side = "candidate" if case.name == "errors-in-every-result" else "baseline"
        assert report.pop("results")[side]["errors"] == wanted.pop("error_results")[side]["errors"] == {"candidate": 42, "baseline": 35}[side]
        wanted["candidate"]["compared"] = 0
        wanted |= {"reason": "mostly_errors", "min_detectable": None, **{name: {"state": "not_comparable"} for name in noisecompare.CLAIMS[:3]}}
    assert report == {**wanted, "code": code}
    assert (sides is None) == (wanted["reason"] == "not_valid") and order is None and (moved is None) == (wanted["reason"] != "different_lock")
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
    assert list(report["compare"]) == ["format", "reason", "same_plan", "added_cases", "baseline", "candidate", "min_detectable",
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


def test_the_number_of_runs_counts_every_case_that_can_change_next_time():
    """Build note 23: five cases passed once on each side, so test B does not count them now, but may the next time."""
    side = [[1] * 10, [1] * 5 + [0] * 5, [1] * 5 + [0] * 5]
    claim = noise.pass_rate(side, side, "0", [f"case-{number}" for number in range(10)])
    assert (claim["reason"], claim["broken"]["eligible"], claim["test"]["informative_cases"]) == ("too_few_runs", 0, 5)
    assert "Record at least 6 runs of each version to notice that." in gatewords.too_few("pass_rate", claim, "baseline", "0.10", False, True)


@pytest.mark.parametrize("name, code, words", [
    ("worse", "claim_worse", "with nothing changed, a drop this large shows up at most 1 time in 10,000."),
    ("broken-cases-only", "claim_worse", "passed every baseline run and no candidate run, more than chance explains"),
    ("broken-cases-hidden", "cases_broken", "did not fall, because other cases improved"),
    ("tolerance-hides-broken-cases", "cases_broken", "fell by no more than the tolerance of 0.05 (5.0 points), so this is"),
    ("tolerance-holds-a-real-drop", "drop_within_tolerance", "This is a real drop, more than chance explains, but"),
    ("tolerance-passed", "claim_worse", "beyond the tolerance of 0.1 (10.0 points). That is"),
    ("unclear", "claim_unclear", "This check cannot tell it from noise"),
    ("run-guard-disagrees", "runs_disagree", "even without the candidate's worst runs. Something"),
    ("one-run-a-side", "too_few_runs", "the baseline has 1 completed run and the candidate has 1, and each side needs"),
    ("same-plan-no-later-run", "too_few_runs", "only its runs after the baseline's last one count"),
    # Enough for that one case, and for nothing else: "that should be enough" was read as enough for any drop. And it does not say
    # what the check would notice "only": the average can fall far enough without a case that always passed.
    ("too-few-cases", "too_few_runs", "That is not a finding that it got worse. If 1 of 10 cases broke outright, it might not notice, and "
                                      "the policy asks it to. Record at least 5 runs of each version to notice that."),
    ("too-few-cases", "too_few_runs", "If 1 of 10 cases now always needed a human, it might not notice, and the policy asks it to. Record at "
                                      "least 5 runs of each version to notice that."),
    ("ten-flaky-cases", "too_few_runs", "asks it to. Record at least 7 runs of each version to notice that."),
    ("plain-too-uneven", "too_few_runs", "a drop of 0.209 would look like noise"),
    ("plain-one-huge-score", "too_few_runs", "The runs differ so much that a drop of"),
    ("plain-no-direction", "candidate_no_lock", "pass --score-direction higher or lower"),
    ("plain-policy-direction-changed", "policy_changed", "used the score direction lower with a tolerance of 0.02"),
    ("plain-policy-tolerance-widened", "policy_changed", "with a tolerance of 0.01. This check uses higher with 0.02"),
    ("plain-setup-changed", "setup_changed", "record a different dataset"),
    ("plain-model-changed", "setup_differs", "the change under test: model, code version."),
    ("lock-dropped", "lock_changed", "The baseline has a lock and the candidate has none, so nothing was compared. To compare, record "
     "the new version again with the lock of the baseline: run it with --lock and --import. To let the change pass"),
    ("lock-added", "lock_changed", "The candidate has a lock and the baseline has none, so nothing was compared. To compare, record the old version "
                                   "again with the new eval: keep the new test cases and the new lock, put back only what you are testing (the old "
                                   "prompt, model or code), and run it.")])
def test_reason_sentences_say_what_happened(name, code, words):
    details = [item["detail"] for item in expected(name)["reasons"] if item["code"] == code]
    assert details and any(words in detail for detail in details)


@pytest.mark.parametrize("name, words", [
    ("worse", "At least one claim was worse than the baseline by more than run-to-run noise."),
    ("one-very-bad-run", "At least one claim was worse than the baseline by more than run-to-run noise."),
    ("plain-higher-worse", "The candidate was worse than the baseline by more than run-to-run noise."),
    ("anchor-worse", "At least one claim was worse than the anchor by more than run-to-run noise."),
    ("too-few-cases", "It could not tell whether at least one claim got worse."),
    ("unclear-blocks", "It could not tell whether at least one claim got worse."),
    ("plain-unscored-runs", "It could not tell whether the candidate got worse."),
    ("plain-no-direction", "This check could not compare the two receipt files,"),
    ("lock-dropped", "This check could not compare the two receipt files,"),
    ("plain-setup-changed", "This check could not compare the two receipt files,"),
    ("same-plan-forked", "This check did not complete, because a receipt file could not be used."),
    ("plain-dataset-unknown-blocks", "Nothing it tested was shown to be worse than the baseline by more than run-to-run "
                                     "noise and the tolerance. It blocks for another reason,")])
def test_a_blocked_check_says_which_kind_of_answer_it_is(name, words, tmp_path):
    report, _ = GATES.run(CASES/name, tmp_path, "noise")
    first = report["trust"][0]
    assert report["verdict"] == "blocked" and words in first and " or the check" not in first


def test_without_a_baseline_a_blocked_check_does_not_say_that_it_compared():
    options = gate.Options()
    options.baseline, options.on_no_baseline = "not_requested", "block"
    candidate = (CASES/"worse"/"candidate.tallylock.json").read_bytes()
    with GATES.vector_roots(CASES/"worse"):
        assert gate.evaluate(candidate, options, releases=[])["trust"][0].startswith("This check did not compare claims")
        options.baseline = "none"
        first = gate.evaluate(candidate, options, releases=[])["trust"][0]
        assert first.startswith("This check had no baseline to compare with")
        options.candidate_commit = "0" * 40
        options.on_no_baseline = "pass"
        first = gate.evaluate(candidate, options, releases=[])["trust"][0]
        assert first == ("This check did not compare the candidate with a baseline. It blocks for another reason, named here "
                         "as Blocked.")


@pytest.mark.parametrize("releases, words", [
    (None, "No baseline was requested (baseline: none), so {}."), ([], "so this is a first adoption. {}.")])
def test_no_baseline_speaks_of_claims_only_with_the_exact_rule(releases, words):
    """A comment explains the word nowhere. The sentence of 0.2 is part of its report."""
    options, candidate = gate.Options(), (CASES/"worse"/"candidate.tallylock.json").read_bytes()
    options.baseline = "not_requested" if releases is None else "none"
    for options.rule, said in (("noise", "nothing was compared"), ("exact", "no claim was compared")):
        with GATES.vector_roots(CASES/"worse"):
            report = gate.evaluate(candidate, options, releases=releases)
        detail, = [item["detail"] for item in report["reasons"] if item["code"] == "no_baseline"]
        assert detail.endswith(words.format(said if releases is None else said.capitalize()))


def test_an_anchor_with_fewer_cases_is_not_called_a_lock_change_that_blocks():
    summary = (CASES/"anchor-with-fewer-cases"/"expected-summary.md").read_text()
    assert "anchor_cases_added" in summary and "blocks unless accepted" not in summary
    # The table shows the comparison with the baseline, and that one is on every case.
    assert "The anchor does not have it, so it was not compared there." in summary and "the numbers here" not in summary


@pytest.mark.parametrize("damage", ["alone", "beside"])
@pytest.mark.parametrize("side", ["candidate", "baseline", "anchor"])
def test_a_damaged_timestamp_is_named_on_every_side(side, damage, tmp_path):
    """verify gives exit code 3 for such a file, so the gate must not pass it without a word (0.3)."""
    case = tmp_path/"case"/"anchor-with-fewer-cases"
    shutil.copytree(CASES/case.name, case)
    shutil.copytree(CASES/"roots", tmp_path/"case"/"roots")
    path = case/f"{side}.tallylock.json"
    doc = json.loads(path.read_text())
    token = doc["heads"][-1]["tsr"][0]
    bad = token[:400] + ("B" if token[400] == "A" else "A") + token[401:]
    doc["heads"][-1]["tsr"] = [bad] if damage == "alone" else [token, bad]
    path.write_bytes(canonical.dumps(doc))
    report, _ = GATES.run(case, tmp_path, "noise")
    code = {"candidate": "candidate_damaged_timestamp", "baseline": "baseline_damaged_timestamp",
            "anchor": "anchor_baseline_damaged_timestamp"}[side]
    found = {item["code"]: item for item in report["reasons"]}
    assert found[code]["severity"] == ("block" if side == "candidate" else "warn")
    assert report["verdict"] == ("blocked" if side == "candidate" else "pass")
    assert f"A timestamp in the {side} is damaged or not genuine" in found[code]["detail"]
    assert [name for name in found if "damaged" in name] == [code]
    said = (tmp_path/"comment.md").read_text() + (tmp_path/"summary.md").read_text()
    assert said.count(found[code]["detail"]) >= 1
    # Who does without timestamps gets a warning.
    args = json.loads((case/"args.json").read_text())
    (case/"args.json").write_text(json.dumps([*args, "--no-require-timestamp"]))
    (tmp_path/"again").mkdir()
    report, _ = GATES.run(case, tmp_path/"again", "noise")
    assert report.get("verdict") == "pass" and code in {item["code"] for item in report["reasons"]}, report


def test_every_reason_that_can_block_the_noise_check_has_its_place():
    """A new code must be sorted in, or be about something else than the comparison."""
    sentences = Path(gate.__file__).read_text().split("sentences = {")[1].split("\n    }\n")[0]
    codes = set(re.findall(r'^        "([a-z_]+)": ', sentences, re.MULTILINE))
    other = {"candidate_wrong_commit", "candidate_dirty", "no_timestamp", "too_many_failed_runs", "baseline_wrong_commit",
             "anchor_wrong_commit", "same_plan", "baseline_mutable", "tolerance_widened", "tolerance_narrowed",
             "replayed_baseline_export", "identical_to_baseline", "identical_case_results",
             "cases_broken", "cases_not_locked", "cases_added", "candidate_damaged_timestamp", "baseline_damaged_timestamp",
             "drop_within_tolerance", "setup_differs", "dataset_unknown", "errors", "dataset_changed",
             "policy_changed", "metrics_changed", "metrics_unknown", "tool_disagrees"}
    sorted_in = gate._NOT_VALID | gate._NOT_COMPARABLE | gate._NO_ANSWER | gate._NO_RESULTS | {"claim_worse", "no_baseline",
                                                                                               "earlier_plans_blocked"}
    assert codes - sorted_in == other and sorted_in <= codes


@pytest.mark.parametrize("commit", [None, "0" * 40], ids=["as-it-is", "wrong-commit"])
@pytest.mark.parametrize("case", CASE_DIRS, ids=lambda path: path.name)
def test_no_check_says_that_nothing_was_worse_when_it_found_something_worse(case, commit, tmp_path):
    """Every vector, and every vector once more with a reason to block that has nothing to do with the score."""
    if commit is not None:
        args = json.loads((case/"args.json").read_text())
        if "--candidate-commit" not in args:
            args += ["--candidate-commit", commit]
        args[args.index("--candidate-commit") + 1] = commit
        shutil.copytree(case, tmp_path/"copy"/case.name)
        shutil.copytree(CASES/"roots", tmp_path/"copy"/"roots")
        case = tmp_path/"copy"/case.name
        (case/"args.json").write_text(json.dumps(args))
    report, summary = GATES.run(case, tmp_path, "noise")
    codes = {item["code"].removeprefix("anchor_") for item in report["reasons"]}
    found = codes & {"claim_worse", "cases_broken", "drop_within_tolerance", "earlier_plans_blocked"}
    comment = (tmp_path/"comment.md").read_text() if (tmp_path/"comment.md").exists() else ""
    said = [text for text in (*report["trust"], *(summary or b"").decode().split("\n"), *comment.split("\n"))
            if re.search(r"\bnothing\b[^.]*\bworse", text, re.IGNORECASE)]
    assert not (found and said)
    if report["verdict"] == "pass" and not found and report["compare"] is not None and report["compare"]["reason"] is None:
        assert "by more than run-to-run noise and the tolerance" in report["trust"][0]
    first = report["trust"][0]
    if "could not tell" in first or "did not compare" in first or "could not compare" in first:
        assert "not shown to be worse" not in first


@pytest.mark.parametrize("name, words", [
    ("tolerance-holds-a-real-drop", "It found a real change for the worse, but not by more than the tolerance, and cases that "
                                    "got worse."),
    ("plain-within-tolerance", "It found a real change for the worse, but not by more than the tolerance."),
    ("broken-cases-hidden", "It found cases that got worse, more than chance explains, but no average that was shown to be "
                            "worse by more than run-to-run noise and the tolerance.")])
def test_a_drop_inside_the_tolerance_or_broken_cases_are_said_first(name, words, tmp_path):
    report, _ = GATES.run(CASES/name, tmp_path, "noise")
    assert report["verdict"] == "pass" and words in report["trust"][0]


def test_an_earlier_blocked_plan_has_a_sentence_of_its_own():
    first = gate._noise_first("blocked", False, True, {"all": {"earlier_plans_blocked"}, "block": {"earlier_plans_blocked"}})
    assert first == ("This check compared the claims in two receipt files under the locked rules. At least one earlier plan "
                     "since the baseline was blocked, so this check blocks too. The candidate itself was not shown to be worse "
                     "by more than run-to-run noise and the tolerance.")
    for verdict, block in (("pass", set()), ("blocked", {"candidate_dirty"})):
        warned = gate._noise_first(verdict, False, True, {"all": {"earlier_plans_blocked", *block}, "block": block})
        assert "since the baseline was blocked. The candidate itself" in warned and "nothing" not in warned.lower()
    # What was not tested, or gave no answer, says nothing about the candidate.
    earlier = {"earlier_plans_blocked"}
    assert gate._noise_first("blocked", False, False, {"all": earlier, "block": earlier}) == (
        "This check did not compare the candidate with a baseline. At least one earlier plan since the baseline was blocked, "
        "so this check blocks too.")
    # An anchor can be compared although the baseline was not. Then the check did compare something, and says what it found.
    both = gate._noise_first("blocked", False, False, {"all": earlier | {"anchor_drop_within_tolerance"}, "block": earlier})
    assert both.startswith("This check did not compare the candidate with a baseline. It found a real change for the worse")
    for code in sorted(gate._NO_ANSWER):
        for prefix in ("", "anchor_"):
            untold = earlier | {prefix + code}
            first = gate._noise_first("blocked", False, True, {"all": untold, "block": untold})
            assert first.endswith("so this check blocks too. It could not tell whether at least one claim got worse.")


def test_a_missing_timestamp_names_the_option_for_people_without_timestamps():
    options = gate.Options()
    options.on_no_baseline = "pass"
    candidate = (CASES/"worse"/"candidate.tallylock.json").read_bytes()
    report = gate.evaluate(candidate, options, releases=[])  # Without the vectors' own root no token checks out.
    text = next(item["detail"] for item in report["reasons"] if item["code"] == "no_timestamp")
    assert "(time row: " in text and "{" not in text and "--no-require-timestamp" in text


def test_an_unknown_claim_can_be_allowed_and_an_unclear_one_can_block():
    allowed = expected("cost-baseline-lower-bound-allowed")
    assert allowed["verdict"] == "pass"
    assert {item["severity"] for item in allowed["reasons"] if item["code"] == "claim_unknown"} == {"warn"}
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
    text = gate.comment(report)
    assert "`` v1 @org/team `x` ``" in text and "javascript" not in text and "The run of this check" not in text


@pytest.mark.parametrize("value, span", [("a", "`a`"), ("`", "`` ` ``"), ("a``b", "```a``b```"), (" a", "`  a `"),
                                         ("", "`  `")])
def test_a_code_span_is_fenced_past_the_longest_run_of_backticks(value, span):
    assert gatewords.code_span(value) == span


def test_a_release_tag_in_a_reason_is_not_a_link(tmp_path):
    report, _ = GATES.run(CASES/"not-worse", tmp_path, "noise")
    report["reasons"].append({"code": "no_baseline", "severity": "block", "claim": None,
                              "detail": "No baseline was found, but release www.evil.com/x carries a receipt file."})
    assert "www\\.evil\\.com/x" in gate.comment(report)


def open_part(text):
    """The comment without its closed fold."""
    return re.sub(r"<details>.*?</details>\n", "", text, flags=re.DOTALL)


def test_the_comment_fits_one_screen_and_names_at_most_ten_cases(tmp_path):
    report, _ = GATES.run(CASES/"worse", tmp_path, "noise")
    broken = report["compare"]["pass_rate"]["broken"]
    broken.update(count=70, cases=[f"case-{index:03d}" for index in range(50)], left_out=20)
    text = gate.comment(report)
    assert open_part(text).count("- `case-") == 10 and "- and 60 more" in open_part(text)
    assert text.splitlines()[0] == "### TallyLock: worse, so the check fails"
    for case in CASE_DIRS:
        if (case/"expected-comment.md").exists():
            text = open_part((case/"expected-comment.md").read_text())
            # A new lock without some of the old cases has a second step, with a line to copy (0.3.10).
            assert len(text.splitlines()) <= 45 + 8 * (" second step follows, " in text), case.name


@pytest.mark.parametrize("name, line", [
    ("worse", "worse, so the check fails"), ("better", "better, so the check passes"), ("unclear", "no clear change, so the check passes"),
    ("one-run-a-side", "not enough runs, so the check fails"), ("too-few-cases", "not enough runs, so the check fails"),
    ("not-worse", "no clear change, so the check passes"), ("plain-no-direction", "not compared, so the check fails"),
    ("anchor-worse", "worse than the older release, so the check fails")])
def test_the_first_line_of_the_comment_is_the_verdict(name, line):
    assert (CASES/name/"expected-comment.md").read_text().splitlines()[0] == f"### TallyLock: {line}"


def lock_change(capsys, folder, out, *options, **context):
    """What the gate says when the lock changed: that reason, the terminal, the summary and the comment."""
    out.mkdir()
    (out/"context.json").write_text(json.dumps(context))
    args = ["gate", str(folder/"candidate.tallylock.json"), "--baseline", str(folder/"baseline.tallylock.json"),
            "--no-require-timestamp", "--context", str(out/"context.json"), *options]
    code = cli.main([*args, "--json", "--summary-md", str(out/"summary.md"), "--comment-md", str(out/"comment.md")])
    report = json.loads(capsys.readouterr().out)
    assert cli.main([*args, "--human"]) == code == report["code"]
    [reason] = [item for item in report["reasons"] if item["code"] == "lock_changed"]
    return reason, capsys.readouterr().out, (out/"summary.md").read_text(), (out/"comment.md").read_text()


NO_CASES = {"count": 0, "cases": [], "left_out": 0}


def test_a_changed_lock_names_the_cases(tmp_path, capsys):
    """Whoever has to decide needs to know which ones, and "1 case is gone" does not say it."""
    reason, text, summary, comment = lock_change(capsys, CASES/"case-gone", tmp_path/"gone")
    assert reason["cases"] == {"gone": {"count": 1, "cases": ["case-001"], "left_out": 0}, "new": NO_CASES}
    assert "case-001" not in reason["detail"] and "(1 case is gone)" in reason["detail"]
    assert "\nCase that is gone since the baseline (1):\n- case-001\n" in text
    assert "\n\nCase that is gone since the baseline (1):\n- `case-001`\n\n" in summary
    assert "\n\nCase that is gone since the baseline (1):\n\n- `case-001`\n\n" in comment
    assert not [said for said in (text, summary, comment) if "new since" in said]
    # A renamed case is one that is gone and one that is new.
    reason, text, summary, comment = lock_change(capsys, VECTORS/"compare-noise"/"case-renamed", tmp_path/"renamed")
    assert "(1 case is new, 1 case is gone)" in reason["detail"]
    assert {word: item["cases"] for word, item in reason["cases"].items()} == {"gone": ["case-001"], "new": ["case-000"]}
    assert "Case that is gone since the baseline (1):\n- case-001\nCase that is new since the baseline (1):\n- case-000\n" in text
    assert ("Case that is gone since the baseline (1):\n\n- `case-001`\n\nCase that is new since the baseline (1):\n\n- `case-000`"
            in comment)


def test_a_changed_lock_names_five_cases_and_the_report_fifty():
    def lock(names):
        return {"set": {"case_ids": names}}
    many = [f"case-{index:02d}" for index in range(60)]
    cases = gatewords.moved_cases(lock([*many, "same"]), lock([*[f"a{index}" for index in range(5)], "same"]))
    assert cases == {"gone": {"count": 60, "cases": many[:50], "left_out": 10},
                     "new": {"count": 5, "cases": ["a0", "a1", "a2", "a3", "a4"], "left_out": 0}}
    reasons = [{"code": "too_few_runs"}, {"code": "anchor_lock_changed", "cases": cases}, {"code": "lock_changed", "cases": cases}]
    five = [f"- <{name}>" for name in many[:5]]
    left, right = (["Cases that are gone since the anchor (60):", *five, "- and 55 more"],
                   ["Cases that are new since the anchor (5):", *[f"- <a{index}>" for index in range(5)]])
    assert gatewords.lock_lines(reasons, "<{}>".format) == [
        left, right, *[[block[0].replace("anchor", "baseline"), *block[1:]] for block in (left, right)]]


def test_names_from_a_changed_lock_are_no_markdown_and_no_command(tmp_path):
    report, _ = GATES.run(CASES/"case-gone", tmp_path, "noise")
    [reason] = report["reasons"]
    reason["cases"]["gone"]["cases"] = ["@org/team https://example.com/x `x`\u202e"]
    for text in (gate.comment(report), gate.summary(report, {})):
        assert "- ``@org/team https://example.com/x `x`\\u{202E}``\n" in text
        bare = re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", "", text)
        assert "@" not in bare and "example.com/x" not in bare and "\u202e" not in text
    assert "- @org/team https://example.com/x `x`\\u{202E}" in gate.human_lines(report)


START = "The lock changed since the baseline (1 case is gone), so nothing was compared. "
# ACCEPT stands for the value that accepts this lock, or that there is none, and no other change (0.3.7).
PASS = ("To let the change pass without a comparison, use --on-lock-change ACCEPT, which accepts this lock and no other. In the action, the option "
        "on-lock-change takes the same value.")
# The old commit alone brings the old questions back, and then a drop looked like a gain.
AGAIN = ("To compare, record the old version again with the new eval: keep the new test cases and the new lock, put back only what you are "
         "testing (the old prompt, model or code), and run it. " + PASS)
DECIDE = ("That can hide a drop, so a person has to decide. If the pull request is meant to change the lock, set on-lock-change: "
          "ACCEPT, which accepts this lock and no other, or let somebody who may bypass the check merge it. The next run of the base branch then "
          "records the new baseline.")
NO_LOCK = "a version without a lock and no other change"


def accepts(folder):
    """The value of on-lock-change that accepts the lock of this candidate."""
    lock = json.loads(json.loads((folder/"candidate.tallylock.json").read_text())["plan"])["metadata"]["tallylock_plan"].get("lock")
    return f"accept:{'none' if lock is None else canonical.digest(lock)}"


@pytest.mark.parametrize("folder, why, detail", [
    ("compare-noise/case-gone", "the two receipt files were built from different locks", f"{START}{AGAIN.removesuffix(' ' + PASS)}"),
    ("compare-noise/case-renamed", "the two receipt files were built from different locks",
     f"{START.replace('1 case is gone', '1 case is new, 1 case is gone')}{AGAIN.removesuffix(' ' + PASS)}"),
    # The first lock is a new lock too. Without one, the new version is what has to be recorded again.
    ("gate-noise/lock-added", "a receipt file has no lock",
     f"The candidate has a lock and the baseline has none, so nothing was compared. {AGAIN.removesuffix(' ' + PASS)}"),
    ("gate-noise/lock-dropped", "a receipt file has no lock",
     "The baseline has a lock and the candidate has none, so nothing was compared. To compare, record the new version again with the lock of the "
     "baseline: run it with --lock and --import.")])
def test_compare_after_a_new_lock_says_what_the_gate_says(folder, why, detail, tmp_path, capsys):
    """It said "Not comparable" and stopped. The gate names the cases and the way on."""
    reason, text, *_ = lock_change(capsys, VECTORS/folder, tmp_path/"gate", "--score-direction", "higher")
    reason.setdefault("cases", None)
    way = PASS if "dropped" not in folder else PASS.replace("this lock and no other", NO_LOCK)
    assert reason["detail"] == f"{detail} {way}".replace("ACCEPT", accepts(VECTORS/folder)) and reason["accept"] == accepts(VECTORS/folder)
    names = [line for line in text.splitlines() if re.match("Case that is|- case-", line)]
    assert len(names) == (0 if reason["cases"] is None else 2 * sum(bool(item["count"]) for item in reason["cases"].values()))
    for rule, last in (("noise", "nothing was compared."), ("exact", "at least one claim type is worse, unknown or not comparable.")):
        files = [str(VECTORS/folder/f"{side}.tallylock.json") for side in ("baseline", "candidate")]
        assert cli.main(["compare", *files, "--claims", "--rule", rule, "--json"]) == 3
        report = json.loads(capsys.readouterr().out)
        assert report["lock_changed"] == {"detail": detail, "cases": reason["cases"]}
        assert cli.main(["compare", *files, "--claims", "--rule", rule, "--human"]) == 3
        lines = capsys.readouterr().out.splitlines()
        place = next(place for place, line in enumerate(lines) if line.startswith("Not comparable: "))
        assert lines[place].startswith(f"Not comparable: {why}") and lines[place + 1:place + 2 + len(names)] == [detail, *names]
        assert lines[-1] == f"Exit code 3: {last}"


def test_compare_says_nothing_of_a_lock_that_did_not_change(tmp_path, capsys):
    plain, locked = ([str(CASES/name/f"{side}.tallylock.json") for side in ("baseline", "candidate")] for name in ("plain-higher-worse", "added-cases"))
    (tmp_path/"broken.json").write_text("{}")
    for files in (plain, locked, [locked[0], str(tmp_path/"broken.json")]):
        cli.main(["compare", *files, "--claims", "--json"])
        assert "lock_changed" not in json.loads(capsys.readouterr().out)
    # Up to five names on the terminal, and the way to the others.
    many = {"gone": {"count": 60, "cases": [f"case-{number}" for number in range(50)], "left_out": 10}, "new": NO_CASES}
    report = {**json.loads((VECTORS/"compare-noise/case-gone/expected.json").read_text()), "code": 3, "lock_changed": {"detail": "X.", "cases": many}}
    assert gatewords.compare_lines(report, str)[1:] == [
        "X.", "Cases that are gone since the baseline (60):", *[f"- case-{number}" for number in range(5)], "- and 55 more",
        "To see up to 50 names of each list, use --json.", "Exit code 3: nothing was compared."]


@pytest.mark.parametrize("context, blocked", [
    ({}, AGAIN), ({"baseline_tag": "v1.3.0", "event": "push"}, AGAIN), ({"event": "pull_request"}, AGAIN),
    ({"baseline_branch": "main"}, AGAIN), ({"baseline_branch": "main", "event": "repository_dispatch"}, AGAIN),
    *(({"baseline_branch": "main", "event": event}, DECIDE) for event in ("pull_request", "pull_request_target", "merge_group")),
    *(({"baseline_branch": "main", "event": event}, AGAIN) for event in ("push", "schedule", "workflow_dispatch"))])
def test_the_advice_after_a_changed_lock_is_possible(tmp_path, capsys, context, blocked):
    """Nobody can record the base branch's baseline again from a pull request, and with accept there is nothing to set."""
    reason, *_ = lock_change(capsys, CASES/"case-gone", tmp_path/"blocked", **context)
    assert (reason["severity"], reason["detail"]) == ("block", START + blocked.replace("ACCEPT", accepts(CASES/"case-gone")))
    reason, *_ = lock_change(capsys, CASES/"case-gone", tmp_path/"accepted", "--on-lock-change", "accept", **context)
    assert (reason["severity"], reason["detail"]) == ("warn", START + "on-lock-change: accept allows that.")


@pytest.mark.parametrize("name, start, again, act", [
    ("lock-added", "The candidate has a lock and the baseline has none, so nothing was compared. ", AGAIN, "add"),
    ("lock-dropped", "The baseline has a lock and the candidate has none, so nothing was compared. ",
     "To compare, record the new version again with the lock of the baseline: run it with --lock and --import. " + PASS, "take away")])
def test_the_advice_after_a_first_lock_and_after_a_dropped_one(tmp_path, capsys, name, start, again, act):
    """People who began with one score stood here without a next step."""
    decide, higher = DECIDE.replace("meant to change", f"meant to {act}"), ("--score-direction", "higher")
    again, decide = (text.replace("ACCEPT", accepts(CASES/name)).replace(*(("this lock and no other", NO_LOCK) if name == "lock-dropped" else ("", "")))
                     for text in (again, decide))
    for number, (context, words) in enumerate([({}, again), ({"baseline_branch": "main", "event": "push"}, again),
                                               ({"baseline_branch": "main", "event": "pull_request"}, decide),
                                               ({"baseline_branch": "main", "event": "merge_group"}, decide)]):
        reason, *_ = lock_change(capsys, CASES/name, tmp_path/str(number), *higher, **context)
        assert (reason["severity"], reason["detail"]) == ("block", start + words) and "cases" not in reason
        reason, *_ = lock_change(capsys, CASES/name, tmp_path/f"{number}-accepted", *higher, "--on-lock-change", "accept", **context)
        assert (reason["severity"], reason["detail"]) == ("warn", start + "on-lock-change: accept allows that.")


@pytest.mark.parametrize("branch", [None, "main"])
def test_the_advice_after_a_changed_lock_of_the_anchor(tmp_path, branch):
    """An anchor is an old release: nobody can record it again, and no run of the base branch changes it."""
    case = shutil.copytree(GATES.OUT/"anchor-older-lock", tmp_path/"case")
    shutil.copytree(GATES.OUT/"roots", tmp_path/"roots")
    if branch is not None:
        (case/"context.json").write_text(json.dumps({"baseline_branch": branch, "event": "pull_request"}))
    report, _ = GATES.run(case, tmp_path, "noise")
    [reason] = [item for item in report["reasons"] if item["code"] == "anchor_lock_changed"]
    assert reason["detail"] == (
        "The lock changed since the anchor (1 case is new, 1 case is gone), so nothing was compared with it. To let the change pass "
        f"without this comparison, use --on-lock-change {accepts(case)}, which accepts this lock and no other. In the action, the option "
        "on-lock-change takes the same value.")
    assert [item["count"] for item in reason["cases"].values()] == [1, 1]
    assert f"Case that is gone since {'release `v1.0.0`' if branch is None else 'the older release'} (1):" in gate.comment(report)


def test_only_a_changed_lock_of_the_noise_rule_holds_case_names(tmp_path):
    exact, _ = GATES.run(GATES.OUT/"lock-changed-blocks", tmp_path)
    for reason in [*exact["reasons"], *expected("lock-added")["reasons"], *expected("worse")["reasons"]]:
        assert [key for key in reason if key != "accept"] == ["code", "severity", "claim", "detail"]
    assert "accept" not in exact["reasons"][0]
    [reason] = exact["reasons"]
    assert reason["code"] == "lock_changed" and reason["detail"].endswith("so no claim was compared.")


def test_the_comment_says_that_no_average_got_worse(tmp_path):
    """The word claim is explained nowhere in a comment. An average is, by the table under this line. "Nothing got worse" could
    be false: a case or a run can get worse while the others make up for it."""
    report, _ = GATES.run(CASES/"not-worse", tmp_path, "noise")

    def said():
        return gate.comment(report).splitlines()[2]
    assert said() == "Not shown to be worse. No average got worse."
    report["compare"]["cost"]["observed"]["worse_by"] = "0.001"
    assert said() == "Not shown to be worse. No average got worse by more than its tolerance."


def test_a_case_that_fell_beside_one_that_rose_is_not_nothing():
    text = (CASES/"one-case-fell-and-another-rose"/"expected-comment.md").read_text()
    assert text.splitlines()[2] == "Not shown to be worse. No average got worse." and "| pass rate | not worse | 96.0% | 96.0% |" in text
    assert "19 of 20 cases passed all 5 runs before, and each of them passed at least one of the 5 runs now." in text


def test_beside_a_failed_run_no_case_is_said_to_have_passed_every_run():
    text = (CASES/"all-passed-beside-a-failed-run"/"expected-summary.md").read_text()
    assert "All 8 cases passed every baseline run, and each of them passed at least one candidate run." in text
    assert "6 runs, 5 completed, 1 failed" in text and "every run on both sides" not in text
    text = (CASES/"all-passed-beside-a-failed-run"/"expected-comment.md").read_text()
    assert "All 8 cases passed all 5 runs before, and each of them passed at least one of the 5 compared runs now." in text
    why = "In 1 of 6 runs {}, the results file `export.json` had no result for any case in the lock."
    assert f"\n1 run now failed, so it was not compared, and these numbers do not show it. {why.format('now')}\n" in text
    # With one in the baseline, "every baseline run" would not be true either.
    text = (CASES/"all-passed-beside-a-failed-baseline-run"/"expected-summary.md").read_text()
    assert "All 8 cases passed every completed baseline run, and each of them passed at least one candidate run." in text
    assert "6 runs, 5 completed, 1 failed" in text
    text = (CASES/"all-passed-beside-a-failed-baseline-run"/"expected-comment.md").read_text()
    assert "All 8 cases passed all 5 compared runs before, and each of them passed at least one of the 5 runs now." in text
    assert f"\n1 run before failed, so it was not compared, and these numbers do not show it. {why.format('before')}\n" in text


@pytest.mark.parametrize("name, words", [("case-gone-in-a-pull-request", DECIDE), ("case-gone-in-a-merge-queue", DECIDE),
                                         ("case-gone-on-the-base-branch", AGAIN)])
def test_a_changed_lock_says_what_comes_next_for_the_run_it_stands_in(name, words):
    [reason] = expected(name)["reasons"]
    assert reason["detail"] == START + words.replace("ACCEPT", accepts(CASES/name)) and reason["cases"]["gone"]["cases"] == ["case-001"]


def test_a_slow_drift_against_the_anchor_is_named_first():
    text = (CASES/"anchor-worse"/"expected-comment.md").read_text()
    assert "Compared with the older release, the pass rate fell from 90.7% to 67.3%." in text
    assert text.count("Compared with the older release") == 2 and "got worse." not in text
    assert re.search(r"\. The older release: plan [0-9a-f]{8} at commit [0-9a-f]{8}\.\n", text)


def shown(report, context=None, files=None):
    """What a person reads on the terminal, for a report with another context."""
    return gate.human_lines({**report, "context": context}, files=files)


@pytest.fixture
def whole(tmp_path):
    """The whole report of a case; its expected.json has only some keys of it."""
    def report(name):
        (tmp_path/name).mkdir()
        return GATES.run(CASES/name, tmp_path/name, "noise")[0]
    return report


def test_the_terminal_leaves_out_lines_that_say_nothing(whole):
    report = whole("worse")
    assert report["earlier_plans"]["count"] == 0
    lines = shown(report)
    assert not any("earlier plan" in line or line.startswith("Ledger store") for line in lines)
    assert "Ledger store (declared): branch, redacted." in shown(report, {"ledger_store": "branch, redacted"})
    unstored = "This run was not stored. A re-run of this check in another workflow run would not see it."
    assert unstored in shown(report, {"event": "pull_request"})
    assert f"Ledger store (declared): branch. {unstored}" in shown(report, {"event": "pull_request", "ledger_store": "branch"})
    one = {**report, "earlier_plans": {**report["earlier_plans"], "count": 1, "blocked": 1}}
    assert "1 earlier plan since the baseline, 1 blocked." in shown(one)
    # The summary has every line, as before.
    text = gate.summary({**report, "context": None}, {})
    assert "\n0 earlier plans since the baseline, 0 blocked.\n" in text and "\nLedger store: not stated.\n" in text


def test_what_the_answer_rests_on_is_one_short_paragraph_in_the_terminal(whole):
    report = whole("worse")
    lines = shown(report)
    assert lines[-2:] == [
        "This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline "
        "by more than run-to-run noise. It used only the runs recorded in these files. It does not show that the runs were honest, "
        "that the eval tool's numbers are true, or that no other runs happened. It cannot know whether the baseline was a fair one.",
        "Exit code 3: blocked."]
    assert len(report["trust"]) == 7 and not any(line in lines for line in report["trust"])
    # Nothing was compared here, so nothing is said about that baseline.
    [paragraph] = [line for line in shown(whole("case-gone")) if "It used only the runs" in line]
    assert paragraph.endswith("or that no other runs happened.")


SAME = ("That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran "
        "and wrote a new results file.")


def test_the_exact_rule_keeps_its_words_for_equal_runs(tmp_path):
    exact, _ = GATES.run(GATES.OUT/"identical-to-baseline-warn", tmp_path)
    [detail] = [item["detail"] for item in exact["reasons"] if item["code"] == "identical_to_baseline"]
    assert re.fullmatch(r"\d+ candidate attempts? ha(s|ve) the same verdict, cost and intervention columns as a baseline attempt\.", detail)


def test_equal_runs_are_said_in_plain_words():
    """"5 candidate attempts have the same verdict, cost and intervention columns" meant nothing to a reader."""
    for name, count in (("not-worse", 4), ("anchor-worse", 5), ("one-case-fell-and-another-rose", 1)):
        [detail] = [item["detail"] for item in expected(name)["reasons"] if item["code"] == "identical_to_baseline"]
        assert detail == f"{count} candidate run{'s' if count > 1 else ''} gave the same results as a baseline run, case by case. {SAME}"
    assert gatewords.same_results(2, "anchor") == f"2 candidate runs gave the same results as an anchor run, case by case. {SAME}"


def test_a_list_that_is_cut_says_where_the_names_are(whole):
    report = whole("worse")
    names = [f"case-{number:03}" for number in range(1, 13)]
    many = {**report, "compare": {**report["compare"], "pass_rate": {
        **report["compare"]["pass_rate"], "broken": {"count": 12, "steady": 12, "cases": names, "left_out": 0, "significant": True}}}}
    lines = shown(many, files=("old.json", "new.json"))
    place = lines.index("- and 2 more")
    assert lines[place - 1] == "- case-010"
    assert lines.count("To see up to 50 names of each list: tallylock compare old.json new.json --claims") == 1
    assert not any("To see up to" in line for line in shown(report, files=("old.json", "new.json")))
    # Two different locks: compare has nothing to show there.
    gone = whole("case-gone")
    gone["reasons"][0]["cases"]["gone"] = {"count": 7, "cases": names[:7], "left_out": 0}
    lines = shown(gone, files=("old.json", "new.json"))
    place = lines.index("- and 2 more")
    assert lines[place + 1] == "To see up to 50 names of each list, use --json." and not any("--claims" in line for line in lines)


def test_the_way_to_the_whole_list_names_the_two_files(tmp_path, monkeypatch, capsys):
    folder = VECTORS/"compare-noise"/"worse"
    monkeypatch.chdir(folder)
    monkeypatch.setattr(gatewords, "COMMENT_CASES", 3)
    cli.main(["gate", "candidate.tallylock.json", "--baseline", "baseline.tallylock.json", "--no-require-timestamp", "--human"])
    assert ("\nTo see up to 50 names of each list: tallylock compare baseline.tallylock.json candidate.tallylock.json --claims\n"
            in capsys.readouterr().out)


def test_equal_results_are_a_note_and_stay_out_of_the_comment_when_a_new_run_differs():
    """A steady eval that passes gives equal results on every run, so they are no warning."""
    wanted = expected("not-worse")
    assert [(item["code"], item["severity"]) for item in wanted["reasons"]] == [
        ("identical_to_baseline", "note"), ("identical_case_results", "note")]
    text = (CASES/"not-worse"/"expected-comment.md").read_text()
    assert "same case results" not in text and "Warning" not in text
    # 4 of its 5 runs have a twin, so the new version did run.
    assert "identical_to_baseline" not in (CASES/"not-worse"/"expected-summary.md").read_text()
    assert "Note: `identical_to_baseline`. 5 candidate runs gave" in (CASES/"eight-cases-and-five-runs"/"expected-summary.md").read_text()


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
    assert re.search(r"^\| cost per finished task \| unknown \|", cost, re.M)
    # The words change, not the state in the report.
    assert expected("one-run-a-side")["claims"]["pass_rate"] == "unknown"


def test_a_cost_that_alone_cannot_be_judged_names_the_way_out():
    way = "Record more runs, or pass --allow-unknown cost when the cost is not something to block on."
    blocked = expected("run-guard-disagrees")
    assert blocked["verdict"] == "blocked"
    assert [item["detail"].endswith(way) for item in blocked["reasons"] if item["code"] == "too_few_runs"] == [True]
    assert way in (CASES/"run-guard-disagrees"/"expected-comment.md").read_text()
    # Allowed already, or not alone: no such advice.
    allowed = expected("run-guard-disagrees-cost-allowed")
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
    assert gatewords.broken_title("pass_rate", broken) == (
        "Broken case (1). It passed every baseline run and no candidate run:")
    assert gatewords.broken_title("pass_rate", {**broken, "significant": False}).startswith(
        "Possibly broken case (1). It passed ")
    assert gatewords.broken_title("interventions", broken) == (
        "Case that now always needs a human (1). It needed one in no baseline run and in every candidate run:")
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
        assert re.fullmatch(r"### TallyLock: [a-z][a-z0-9 ,()]*?(release `v1\.0\.1`)?, (so|but|and) the check (passes|fails)( for another reason)?"
                            r"(, (but|and) still worse than release `v1\.0\.1`, as `main` already was)?(, but [0-9] new cases are not in the lock)?", lines[0])
        assert lines[1] == "" and lines[2] != "" and not any(line.startswith("#") for line in lines[1:]), path


def test_earlier_verdicts_keep_one_line_each():
    text = (CASES/"earlier-verdicts"/"expected-comment.md").read_text()
    assert "- run 99, attempt 1: **failed**\n- run 99, attempt 2: passed\n" in text


def blocks(name, **changes):
    """The lines under the table for one vector's comparison, with some of its evidence changed."""
    compare = json.loads((CASES/name/"expected.json").read_text())
    compare = json.loads(json.dumps(compare.get("report", compare)))["compare"]
    for path, value in changes.items():
        *way, last = path.split("__")
        item = compare
        for key in way:
            item = item[key]
        item[last] = value
    return compare


NEW_LOCK = "Then write a new lock, but first check whether anything else got worse: a new lock would hide it."
NOT_RUN = f" 1 case has no result in any candidate run. Was it taken out of the eval? {NEW_LOCK}"


def test_a_case_without_a_result_is_not_only_called_broken():
    """It was taken out of the eval, and the check said that it passed every baseline run and no candidate run."""
    name = "case-without-a-result"
    report = expected(name)
    details = [item["detail"] for item in report["reasons"] if item["code"] == "claim_worse"]
    assert [text.split(". ", 1)[0] for text in details] == ["The pass rate fell from 100.0% to 92.9%",
                                                          "The human intervention rate rose from 0.0% to 7.1%"]
    # Once is enough, behind the first claim.
    assert details[0].endswith("and no candidate run." + NOT_RUN) and details[1].endswith("and in every candidate run.")
    for claim in ("pass_rate", "interventions"):
        assert report["compare"][claim]["no_result"] == {"count": 1, "broken": 1, "cases": ["case-001"]}
    for text, line in (("expected-summary.md", "- `case-001`: no result in any candidate run"),
                       ("expected-comment.md", "- `case-001`: no result now")):
        assert (CASES/name/text).read_text().splitlines().count(line) == 2  # As a broken case, and as one that needs a human.


def test_only_the_cases_that_were_never_run_say_so():
    name = "cases-without-a-result-among-others"
    report = expected(name)
    # Three have no result. One of them passed before, one sometimes, and one never did, so no list names it.
    found = report["compare"]["pass_rate"]["no_result"]
    assert found == {"count": 3, "broken": 1, "cases": ["case-001", "case-002"]}
    [worse] = [item["detail"] for item in report["reasons"] if (item["code"], item["claim"]) == ("claim_worse", "pass_rate")]
    assert worse.endswith(" 6 of 30 cases passed less often than before. 4 of them passed every baseline run and no candidate run. "
                          f"3 cases have no result in any candidate run. Were they taken out of the eval? {NEW_LOCK}")
    text = (CASES/name/"expected-summary.md").read_text()
    assert "- `case-001`: no result in any candidate run\n- `case-004`\n- `case-005`\n- `case-006`\n" in text
    assert "- `case-002`: 3 of 5 runs before, no result now\n- `case-007`: 4 of 5 runs before, 2 of 5 now\n" in text


def test_the_headline_does_not_say_that_a_case_broke_which_was_not_run():
    name = "case-without-a-result-hidden"
    first = (CASES/name/"expected-comment.md").read_text().splitlines()[0]
    assert first == "### TallyLock: no clear change overall, but 1 case has no result, and the check passes"
    [warning] = [item["detail"] for item in expected(name)["reasons"] if (item["code"], item["claim"]) == ("cases_broken", "pass_rate")]
    assert warning.endswith("Look at these cases." + NOT_RUN)
    compare = expected("case-without-a-result")["compare"]

    def said(broken, absent, claim="pass_rate"):
        item = compare[claim]
        changed = {**compare, claim: {**item, "broken": {**item["broken"], "count": broken, "significant": True},
                                      "no_result": {"count": absent, "broken": absent, "cases": []}}}
        return gatewords._but([(name, value) for name, value in gatewords._tested(changed) if name == claim])
    assert said(2, 2) == " overall, but 2 cases have no result" and said(2, 1) == " overall, but 2 cases broke"
    assert said(1, 1, "interventions") == " overall, but 1 case has no result"
    assert said(2, 1, "interventions") == " overall, but 2 cases now always need a human"


def test_a_compare_of_claims_says_which_cases_were_not_run(capsys):
    folder = VECTORS/"compare-noise"/"cases-without-a-result-among-others"
    assert cli.main(["compare", str(folder/"baseline.tallylock.json"), str(folder/"candidate.tallylock.json"), "--claims", "--human"]) == 3
    lines = capsys.readouterr().out.splitlines()
    [worse] = [line for line in lines if line.startswith("Pass rate: worse.")]
    assert worse.endswith(f"3 cases have no result in any candidate run. Were they taken out of the eval? {NEW_LOCK}")
    assert "- case-001: no result in any candidate run" in lines and "- case-004" in lines
    assert "- case-002: 3 of 5 runs before, no result now" in lines
    # An unclear claim and a hidden loss say it too, and nothing says it when every case has a result somewhere.
    compare = {**json.loads((folder/"expected.json").read_text()), "code": 3}
    compare["pass_rate"].update(state="unclear", causes=[])
    [unclear] = [line for line in gatewords.compare_lines(compare, str) if line.startswith("Pass rate: unclear.")]
    assert unclear.endswith(NEW_LOCK)
    del compare["pass_rate"]["no_result"]
    [unclear] = [line for line in gatewords.compare_lines(compare, str) if line.startswith("Pass rate: unclear.")]
    assert "no result" not in unclear


def test_the_missing_result_is_said_once_and_behind_a_claim_it_explains(capsys):
    compare = expected("cases-without-a-result-among-others")["compare"]
    words = gatewords.not_run(compare)
    # Not behind the cost, which has reasons of its own.
    assert words(compare["cost"]) == "" and words(compare["pass_rate"]).startswith(" 3 cases have no result")
    assert words(compare["interventions"]) == "" == gatewords.not_run(expected("worse")["compare"])(compare["pass_rate"])

    def reasons(compare):
        found = []
        gate._noise_reasons(compare, gate.Options(), lambda code, severity, claim, text: found.append((code, claim, text)), "baseline")
        return {(code, claim): text.split(". ")[-1] for code, claim, text in found}
    for state, code in (("worse", "claim_worse"), ("unclear", "claim_unclear")):
        said = reasons({**compare, "pass_rate": {**compare["pass_rate"], "state": state}})
        assert said[code, "pass_rate"] == f"Were they taken out of the eval? {NEW_LOCK}"
        assert "eval" not in said["claim_worse", "interventions"]
    folder = VECTORS/"compare-noise"/"case-without-a-result-hidden"
    cli.main(["compare", str(folder/"baseline.tallylock.json"), str(folder/"candidate.tallylock.json"), "--claims", "--human"])
    [warning] = [line for line in capsys.readouterr().out.splitlines() if line.startswith("Warning: ")]
    assert warning.endswith("Look at these cases." + NOT_RUN)


def test_a_case_that_the_baseline_never_ran_did_not_fail_there():
    name = "cases-without-a-result-before"
    compare = expected(name)["compare"]
    assert compare["pass_rate"]["fixed"] == {"count": 4, "cases": ["case-001", "case-002", "case-003", "case-004"], "left_out": 0,
                                             "no_result": {"count": 2, "cases": ["case-001", "case-002"]}}
    assert compare["interventions"]["fixed"]["no_result"] == {"count": 2, "cases": ["case-001", "case-002"]}
    # case-005 has no result on either side, so nobody took it out. One baseline run has a result for case-006.
    for claim in ("pass_rate", "interventions"):
        assert compare[claim]["no_result"] == {"count": 1, "broken": 0, "cases": ["case-006"]}
    comment, summary = ((CASES/name/f"expected-{text}.md").read_text() for text in ("comment", "summary"))
    ran, not_run = ("2 cases failed every baseline run and passed every candidate run",
                    "2 cases had no result in any baseline run and passed every candidate run")
    assert ("\n4 cases passed none of the 5 runs before and all 5 runs now: `case-001` (no result before), `case-002` (no result before), `case-003` and `case-004`.\n"
            in comment) and "failed all" not in comment
    assert f"\n{ran}:\n- `case-003`\n- `case-004`\n\n{not_run}:\n- `case-001`\n- `case-002`\n" in summary
    assert "\n2 cases had no result in any of the 5 runs before and needed a human in none of the 5 runs now.\n" in comment
    assert "needed a human in all 5 runs before" not in comment

    def said(count, absent, cases, limit=10):
        item = {"count": count, "cases": cases, "left_out": 0, **({} if absent is None else {"no_result": absent})}
        evidence = {**compare["pass_rate"], "fixed": item}
        return [block for block in gatewords.evidence_lines({**compare, "pass_rate": evidence, "interventions": None}, str, limit)
                if "passed every candidate run:" in block[0]]
    assert said(1, None, ["a"]) == [["1 case failed every baseline run and passed every candidate run:", "- a"]]
    assert said(1, {"count": 1, "cases": ["a"]}, ["a"]) == [["1 case had no result in any baseline run and passed every candidate run:", "- a"]]
    assert said(5, {"count": 2, "cases": ["a", "b"]}, ["a", "b", "c", "d", "e"], 1) == [
        ["3 cases failed every baseline run and passed every candidate run:", "- c", "- and 2 more"],
        ["2 cases had no result in any baseline run and passed every candidate run:", "- a", "- and 1 more"]]


def test_a_case_without_a_result_on_either_side_explains_nothing():
    """Nobody ran it before either. The hint about it stood behind a real break, and with a new lock nothing is compared."""
    name = "case-without-a-result-on-either-side"
    assert expected(name)["compare"]["pass_rate"]["broken"]["cases"] == ["case-002"]
    for file in ("expected.json", "expected-summary.md", "expected-comment.md"):
        text = (CASES/name/file).read_text()
        assert ("Broken case (1). It passed all 5 runs before and none of the 5 runs now:" if file == "expected-comment.md" else
                "1 of 14 cases passed every baseline run and no candidate run.") in text
        # It is only named among those without a pass (0.3.8).
        text = text.replace("\nPassed none of the 5 runs before and none of the 5 runs now: `case-001`.\n", "")
        assert "no result" not in text and "no_result" not in text and "new lock" not in text


def test_a_fixed_case_without_a_result_before_passes_every_run_now():
    claim = {"broken": {"count": 0, "cases": []}, "fell": {"count": 0, "cases": []}, "fixed": {"count": 2, "cases": ["a"], "left_out": 1}}
    before, after = [[False] * 3] * 2, [[True, True, True], [True, True, False]]
    claim["rose"] = {"count": 0, "cases": []}
    out = noisecompare._explained(claim, before, after, ["a", "b", "c"], {"no_result": [0, 1, 2], "errored": []}, {})
    # b is one of them, but the list has no room for its name.
    assert out == {**claim, "fixed": {**claim["fixed"], "no_result": {"count": 2, "cases": ["a"]}}}
    assert noisecompare._explained(claim, before, after, ["a", "b", "c"], {"no_result": [2]}, {}) == claim
    # An error does not mean that a human was needed: what was good before was not fixed.
    before = [[True, False, False], [False] * 3]
    out = noisecompare._explained(claim, before, after, ["a", "b", "c"], {"no_result": [], "errored": [0, 1]}, {})
    assert out["fixed"]["errored"] == {"count": 1, "cases": []} and "no_result" not in out["fixed"]


def test_only_a_comparison_with_such_a_case_has_the_new_field():
    """The older reports and vectors stay byte for byte as they were."""
    found = sorted({path.parent.name for folder in ("compare-noise", "gate-noise") for path in (VECTORS/folder).glob("*/expected.json")
                    if '"no_result"' in path.read_text()})
    assert found == ["case-without-a-result", "case-without-a-result-hidden", "cases-without-a-result-among-others",
                     "cases-without-a-result-before", "errors-among-others", "errors-and-no-result"]


def test_the_help_says_what_min_detectable_is():
    """It was "the largest loss you accept missing", and a loss of 10 points over many cases was missed 75 times in 100."""
    for name in ("compare", "gate"):
        [text] = [item["summary"] for command in capabilities.capabilities()["commands"] if command["name"] == name
                  for item in command["options"] if item["flags"] == ["--min-detectable"]]
        assert "he share of the cases that may break outright without this check usually noticing (default 0.10)" in text and "loss" not in text


def test_errors_are_counted_and_the_cases_with_nothing_else_are_named():
    """42 of 42 results were errors after a wrong key, and the check named nine broken cases and no error."""
    compare = json.loads((VECTORS/"compare-noise"/"errors-in-every-result"/"expected.json").read_text())
    assert compare["error_results"] == {"baseline": {"errors": 0, "results": 42}, "candidate": {"errors": 42, "results": 42}}
    names = [f"case-{number:03d}" for number in range(1, 14)]  # case-014 never passed, so no list names it.
    assert compare["pass_rate"]["errored"] == {"count": 14, "broken": 9, "cases": names}
    # case-001 and case-002 gave only errors, case-003 gave some, and case-007 gave no answer before either.
    compare = expected("errors-among-others")["compare"]
    assert compare["error_results"] == {"baseline": {"errors": 5, "results": 150}, "candidate": {"errors": 18, "results": 145}}
    assert compare["pass_rate"]["errored"] == {"count": 2, "broken": 1, "cases": ["case-001", "case-002"]}
    assert compare["pass_rate"]["no_result"] == {"count": 1, "broken": 1, "cases": ["case-009"]}
    # An error does not mean that somebody was needed. case-002 needed one in two of its five runs.
    assert compare["interventions"]["errored"] == {"count": 2, "broken": 1, "cases": ["case-001", "case-002"]}
    assert compare["interventions"]["broken"]["cases"] == ["case-001", "case-009"]


def test_errors_and_no_result_together_are_no_failure_either():
    """With an error in two baseline runs and no result in the other three, a case "failed every baseline run". It failed in none."""
    compare = expected("errors-and-no-result")["compare"]
    rate, human = compare["pass_rate"], compare["interventions"]
    # case-001 had both before. case-002 and case-003 have both now. case-004 and case-005 never had a usable result.
    assert rate["fixed"]["errored"] == {"count": 1, "cases": ["case-001"]} and rate["fixed"]["count"] == 2
    assert rate["errored"] == {"count": 2, "broken": 1, "cases": ["case-002", "case-003"]}
    # A result that is missing counts as needing a human, so there only some runs did.
    assert human["errored"]["count"] == 2 and "errored" not in human["fixed"]
    comment, summary = texts("errors-and-no-result")
    assert "\n2 cases passed none of the 5 runs before and all 5 runs now: `case-001` (only errors or no result before) and `case-006`.\n" in comment
    assert "\n1 case failed every baseline run and passed every candidate run:\n- `case-006`\n" in summary.replace("\n\n- ", "\n- ")
    assert "- `case-002`: an error or no result in every candidate run\n" in summary
    assert "- `case-002`: only errors or no result now\n" in comment
    for text in (comment.replace("`", ""), "\n".join(claim_lines("errors-and-no-result"))):
        assert "- case-003: 3 of 5 runs before, 0 of 5 now (only errors or no result)\n" in text


def test_a_case_that_only_gave_errors_before_was_not_fixed():
    """Half of the baseline's calls failed, and the report said that 5 cases "failed every baseline run" and pass now."""
    fixed = expected("errors-in-almost-half-of-the-baseline")["compare"]["pass_rate"]["fixed"]
    names = [f"case-{number:03d}" for number in range(1, 6)]
    assert fixed == {"count": 5, "cases": names, "left_out": 0, "errored": {"count": 5, "cases": names}}
    words = "5 cases had an error or no result in every baseline run and passed every candidate run"
    comment, summary = texts("errors-in-almost-half-of-the-baseline")
    assert ("\n5 cases passed none of the 5 runs before and all 5 runs now: `case-001`, `case-002`, `case-003`, `case-004` and `case-005`. They had only errors or no result "
            "before.\n") in comment
    assert f"\n{words}:" in summary and "failed every baseline run" not in summary and "failed all" not in comment
    # Among others: one had no result before, one had an error, and one did fail.
    part = {"count": 1, "cases": ["b"]}
    lines = blocks("better-with-cases-that-moved", pass_rate__fixed={"count": 3, "left_out": 0, "cases": ["a", "b", "c"], "errored": part,
                                                                     "no_result": {"count": 1, "cases": ["c"]}})
    said = gatewords.evidence_lines(lines, str, 10)
    for block in (["1 case failed every baseline run and passed every candidate run:", "- a"],
                  ["1 case had no result in any baseline run and passed every candidate run:", "- c"],
                  ["1 case had an error or no result in every baseline run and passed every candidate run:", "- b"]):
        assert block in said


OTHER_FILE = ("The dataset file that the runs recorded is not the same on both sides. The lock fixes which cases count, not what stands in that file, "
              "so an easier question or check there can look like a better version. Look at that change first.")


def test_another_dataset_file_is_named_and_changes_no_answer(whole):
    """Three checks became easier in the config file, the prompt became worse, and the gate said "passed, better"."""
    for name in ("dataset-changed", "dataset-changed-with-added-cases"):
        report = expected(name)
        assert report["compare"]["dataset_changed"] is True and report["verdict"] == "pass"
        [reason] = [item for item in report["reasons"] if item["code"] == "dataset_changed"]
        assert reason == {"code": "dataset_changed", "severity": "warn", "claim": None, "detail": OTHER_FILE}
        # Right under the answer: "look at that change first" is no use at the end.
        comment, summary = texts(name)
        assert comment.splitlines()[1:4] == ["", f"Warning: {OTHER_FILE}", ""] and comment.count("The dataset file") == 1
        assert summary.splitlines()[1:4] == ["", f"Warning: `dataset_changed`. {OTHER_FILE}", ""] and summary.count("The dataset file") == 1
        lines = shown(whole(name))
        assert lines[1] == f"Warning (dataset_changed): {OTHER_FILE}" and sum("dataset" in line for line in lines) == 1
        assert claim_lines(name)[0] == f"Warning: {OTHER_FILE}"
    assert texts("dataset-changed")[0].startswith("### TallyLock: better, so the check passes\n")
    # Errors come before it: with a wrong key there is nothing else to look at.
    both = whole("errors-among-others")
    both["reasons"] = [{"code": "dataset_changed", "severity": "warn", "claim": None, "detail": OTHER_FILE}, *both["reasons"]]
    assert [line.split(")")[0] for line in shown(both)[1:3]] == ["Warning (errors", "Warning (dataset_changed"]
    assert gate.comment(both).splitlines()[4] == f"Warning: {OTHER_FILE}" and gate.summary(both, {}).splitlines()[4].endswith(OTHER_FILE)
    # Nothing is known when only one side recorded its file, and nothing changed when both recorded the same.
    found = {path.parent.name for path in (VECTORS/"compare-noise").glob("*/expected.json") if '"dataset_changed"' in path.read_text()}
    assert found == {"dataset-changed", "dataset-changed-with-added-cases"}
    for name in ("dataset-the-same", "dataset-recorded-on-one-side", "dataset-in-a-broken-setup"):
        assert not any("dataset" in line for line in claim_lines(name))


def test_what_blocks_stands_before_what_warns(whole):
    """The head said "worse, check blocked", and the first paragraph under it ended in "so this is a warning and not a block". Now the
    comment first says what fails the check, the cases and the next step."""
    name = "a-broken-case-inside-the-tolerance"
    comment, summary = texts(name)
    assert comment.splitlines()[0] == "### TallyLock: worse, so the check fails"
    assert comment.splitlines()[2].startswith("The cost per finished task rose from 0.001000 to 0.001026 USD. Every run on each side")
    assert comment.index("Next: ") < comment.index("so this is only a warning. Look at this case.")
    for lines, start in ((summary.splitlines(), "- {}: `"), (shown(whole(name)), "{} (")):
        marks = [word for line in lines for word in ("Blocked", "Warning", "Note") if line.startswith(start.format(word))]
        assert marks == sorted(marks, key=["Blocked", "Warning", "Note"].index) and {"Blocked", "Warning", "Note"} == {*marks}
    # The report itself keeps the order in which the checks ran.
    assert [item["severity"] for item in expected(name)["reasons"]][-3:] == ["warn", "note", "block"]


def test_another_dataset_file_in_the_anchor_is_only_a_note(whole):
    """It would stand in every pull request until the next release, and nobody could do anything about it."""
    name = "dataset-changed-since-the-anchor"
    [reason] = [item for item in expected(name)["reasons"] if "dataset" in item["code"]]
    text = "The dataset file that the runs recorded is not the same in the anchor. The lock fixes which cases count, not what stands in that file."
    assert (reason["code"], reason["severity"], reason["detail"]) == ("anchor_dataset_changed", "note", text)
    comment, summary = texts(name)
    assert "dataset" not in comment and f"\n- Note: `anchor_dataset_changed`. {text}\n" in summary
    assert f"Note (anchor_dataset_changed): {text}" in shown(whole(name))


# Where somebody makes a run again: at a computer, in a workflow with a ledger store, and in one without.
HERE, STORED = None, {"run_id": "7", "event": "push", "ledger_store": "branch tallylock-ledger, redacted content (this repository is public)"}
WORKFLOW = {"run_id": "7", "event": "pull_request", "ledger_store": "not used by this check"}
MEANT = " Is that change meant? To see what it does to the numbers, undo it and run the check again."
THRESHOLDS = ("The thresholds of your DeepEval metrics are not the same on both sides{}. An easier metric can look like a better version, and a "
              "harder one like a worse version. Look at that change first." + MEANT)


def test_another_threshold_is_named_and_changes_no_answer(whole):
    """A metric that asks for less looks like a better version, and nothing on the way said that it asks for less."""
    name, moved = "another-threshold", "0.7 before, 0.5 now (30 cases)"
    [reason] = [item for item in expected(name)["reasons"] if item["code"] == "metrics_changed"]
    # A name from a file never stands in detail, because that goes into logs and into Markdown.
    assert reason == {"code": "metrics_changed", "severity": "warn", "claim": None, "detail": THRESHOLDS.format(""), "parts": [
        THRESHOLDS.partition("{}")[0] + ": ", "Correctness [GEval]", f" {moved}{THRESHOLDS.partition('{}')[2]}"]}
    comment, summary = ((CASES/name/f"expected-{kind}.md").read_text() for kind in ("comment", "summary"))
    line = THRESHOLDS.format(f": `Correctness [GEval]` {moved}")
    assert comment.splitlines()[:4] == ["### TallyLock: better, so the check passes", "", f"Warning: {line.replace('your ', 'the ')}", ""]
    assert summary.splitlines()[1:4] == ["", f"Warning: `metrics_changed`. {line}".replace("(", "\\(").replace(")", "\\)"), ""]
    lines = gate.human_lines(whole(name))
    assert lines[1] == f"Warning (metrics_changed): {THRESHOLDS.format(f': {chr(39)}Correctness [GEval]{chr(39)} {moved}')}"
    assert all(text.count("Correctness") == 1 for text in (comment, summary, "\n".join(lines)))


LOST = ("The DeepEval metrics of your cases are not the same on both sides{}. An easier metric can look like a better version, and a "
        "harder one like a worse version. Look at that change first." + MEANT)
NOT_ON_RECORD = ("The DeepEval metrics of your cases did not fit into the record of these runs, so this cannot show whether they changed. A run "
                 "holds up to 64 different ones, with names of up to 200 characters, and up to 20,000 for all its cases together. An easier metric "
                 "can look like a better version, and a harder one like a worse version. If one changed, look at that first.")


@pytest.mark.parametrize("name, moved", [("a-metric-that-cases-have-lost", "only before (12 cases)"),
                                         ("a-metric-that-decides-in-one-run-only", "in 5 of 5 runs before, in 1 of 5 now (12 cases)"),
                                         ("a-metric-that-decides-in-three-of-five-runs", "decided in 150 of 150 results before, in 118 of 150 now (30 cases)")])
def test_a_metric_that_cases_have_lost_is_named(whole, name, moved):
    """Some cases had an expectation that is always true in place of their only metric, in every run or in some of them. The answer was
    "better", and nothing said why."""
    [reason] = coded(expected(name), "metrics_changed")
    assert reason == {"code": "metrics_changed", "severity": "warn", "claim": None, "detail": LOST.format(""), "parts": [
        LOST.partition("{}")[0] + ": ", "Correctness [GEval]", f" {moved}{LOST.partition('{}')[2]}"]}
    comment, summary = texts(name)
    line = LOST.format(f": `Correctness [GEval]` {moved}")
    assert comment.splitlines()[:4] == ["### TallyLock: better, so the check passes", "", f"Warning: {line.replace('your ', 'the ')}", ""]
    assert summary.splitlines()[2] == f"Warning: `metrics_changed`. {line}"
    assert gate.human_lines(whole(name))[1] == f"Warning (metrics_changed): {LOST.format(f': {chr(39)}Correctness [GEval]{chr(39)} {moved}')}"
    assert "Not shown to be worse." not in comment


def test_metrics_that_are_not_on_record_are_said_in_the_same_place(whole):
    """More metrics, or longer names, than the case results hold: nothing was compared, and nothing said that."""
    name = "metrics-that-are-not-on-record"
    [reason] = coded(expected(name), "metrics_unknown")
    assert reason == {"code": "metrics_unknown", "severity": "warn", "claim": None, "detail": NOT_ON_RECORD}
    assert coded(expected(name), "metrics_changed") == []
    comment, summary = texts(name)
    assert comment.splitlines()[:4] == ["### TallyLock: better, so the check passes", "", f"Warning: {NOT_ON_RECORD.replace('your ', 'the ')}", ""]
    assert summary.splitlines()[1:4] == ["", f"Warning: `metrics_unknown`. {NOT_ON_RECORD}", ""]
    assert gate.human_lines(whole(name))[1] == f"Warning (metrics_unknown): {NOT_ON_RECORD}"


def with_own_verdicts(tmp_path, before, now, *more, context=None, anchor=None, side=None, **options):
    """The gate's report on two sides of 20 cases with DeepEval's own verdicts, and the files."""
    side = side or GENERATOR.rows(*["11111/11111"] * 20)
    with GENERATOR.base.fixed_forge() as forge:
        files = GENERATOR.Files(forge)
        old, new = files.imports(side[0], GATES.BASE_HEAD, own=before), files.imports(side[1], GATES.CAND_HEAD, tag="c", own=now, **options)
        third = None if anchor is None else files.imports(side[0], GATES.ANCHOR_HEAD, tag="a", own=anchor)
    kept = {} if anchor is None else {"anchor": third}
    way = gate.Options(require_timestamp=False, **({} if anchor is None else {"anchor_commit": GATES.ANCHOR_HEAD, "anchor_ancestor": True}))
    for name, data in (("old.json", old), ("new.json", new)):
        (tmp_path/name).write_bytes(data)
    return gate.evaluate(new, way, baseline=old, context=context, **kept)


def coded(report, code):
    return [item for item in report["reasons"] if item["code"] == code]


def test_a_threshold_that_changed_since_the_anchor_is_only_a_note(tmp_path):
    report = with_own_verdicts(tmp_path, ("0.5",), ("0.5",), anchor=("0.7",))
    assert coded(report, "metrics_changed") == []
    [reason] = coded(report, "anchor_metrics_changed")
    text = f"Compared with the anchor: {THRESHOLDS}".removesuffix(MEANT).removesuffix(" Look at that change first.")
    assert (reason["severity"], reason["detail"]) == ("note", text.format("")) and reason["parts"][0] == text.partition("{}")[0] + ": "
    assert "Correctness" not in gate.comment(report) and "Not shown to be worse. " in gate.comment(report)
    assert f"Note (anchor_metrics_changed): {text.format(': ' + repr('Correctness [GEval]') + ' 0.7 before, 0.5 now (20 cases)')}" in shown(report)


def test_metrics_of_the_anchor_that_are_not_on_record_are_only_a_note(tmp_path):
    report = with_own_verdicts(tmp_path, ("0.5",), ("0.5",), anchor=(None,))
    assert coded(report, "metrics_unknown") == [] == coded(report, "anchor_metrics_changed")
    [reason] = coded(report, "anchor_metrics_unknown")
    text = f"Compared with the anchor: {NOT_ON_RECORD}".removesuffix(" If one changed, look at that first.")
    assert reason == {"code": "anchor_metrics_unknown", "severity": "note", "claim": None, "detail": text}
    assert "did not fit" not in gate.comment(report) and "Not shown to be worse. " in gate.comment(report)
    assert f"Note (anchor_metrics_unknown): {text}" in shown(report) and f"\n- Note: `anchor_metrics_unknown`. {text}\n" in gate.summary(report, {})


def test_the_comment_says_whose_metrics_and_of_which_side(tmp_path):
    """Its reader need not be the one who chose them, and with an anchor there are two older sides."""
    report = with_own_verdicts(tmp_path, ("0.7",), ("0.5",), anchor=("0.5",))
    assert coded(report, "anchor_metrics_changed") == []
    [reason] = coded(report, "metrics_changed")
    said = gate.comment(report).splitlines()
    assert said[2] == "Warning: " + THRESHOLDS.format(": `Correctness [GEval]` 0.7 in the baseline, 0.5 now (20 cases)").replace("your ", "the ")
    # All the words that such a sentence can have. A name is left as it is.
    reason["parts"] = ["The DeepEval metrics of your cases are not the same on both sides: ", "of your cases before", " only before (1 case); ", "B",
                       " marked flaky now, not before (1 case); ", "C", " marked flaky before, not now (1 case). Look."]
    assert gate.comment(report).splitlines()[2] == (
        "Warning: The DeepEval metrics of the cases are not the same on both sides: `of your cases before` only in the baseline (1 case); `B` marked flaky now, "
        "not in the baseline (1 case); `C` marked flaky in the baseline, not now (1 case). Look.")
    report["anchor"] = None
    assert gate.comment(report).splitlines()[2] == (
        "Warning: The DeepEval metrics of the cases are not the same on both sides: `of your cases before` only before (1 case); `B` marked flaky now, not "
        "before (1 case); `C` marked flaky before, not now (1 case). Look.")


def test_the_same_metrics_and_the_older_rule_say_nothing(tmp_path):
    report = with_own_verdicts(tmp_path, ("0.5",), ("0.5",))
    assert {item["code"] for item in report["reasons"]} == {"identical_to_baseline", "identical_case_results"}
    report = with_own_verdicts(tmp_path, ("0.7",), ("0.5", (0,)), side=GENERATOR.rows("00000/00000", *["11111/11111"] * 19))
    assert coded(report, "metrics_changed") and coded(report, "tool_disagrees")
    exact = gate.evaluate((tmp_path/"new.json").read_bytes(), gate.Options(require_timestamp=False, rule="exact"), baseline=(tmp_path/"old.json").read_bytes())
    assert not any(code in item["code"] for item in exact["reasons"] for code in ("metrics", "tool"))


def test_a_dot_in_a_name_is_no_link_and_the_older_rule_keeps_its_text(tmp_path):
    with_own_verdicts(tmp_path, ("0.5",), ("0.5",))
    data = [(tmp_path/name).read_bytes() for name in ("new.json", "old.json")]
    for rule, said in (("noise", "release v1\\.beta"), ("exact", "release v1.beta")):
        report = gate.evaluate(data[0], gate.Options(require_timestamp=False, rule=rule), baseline=data[1])
        report["reasons"].append({"code": "no_baseline", "severity": "warn", "claim": None, "detail": "Expected release v1.beta."})
        assert f"`no_baseline`. Expected {said}" in gate.summary(report, {})


def test_only_the_later_runs_of_one_plan_are_the_new_ones(tmp_path):
    """The candidate's file holds the runs of the baseline too, and then "0.5 and 0.7 now" would not be true."""
    head, side = GATES.CAND_HEAD, GENERATOR.rows(*["11111/11111"] * 20)
    with GENERATOR.base.fixed_forge() as forge:
        files = GENERATOR.Files(forge)
        plan = GATES.plan(GENERATOR.build.make_lock("deepeval-test-run-v2", case_ids=[f"case-{place + 1:03d}" for place in range(20)]), 10, head)
        early = [GENERATOR.own_verdicts(spec, "0.7") for spec in GENERATOR.pairs.runs(*GENERATOR.verdicts(side[0]))]
        late = [GENERATOR.own_verdicts(spec, "0.5") for spec in GENERATOR.pairs.runs(*GENERATOR.verdicts(side[1]), tag="c")]
        lock = plan["metadata"]["tallylock_plan"]["lock"]
        old, new = (files.file(lock, specs, head, n=10, manifest=plan) for specs in (early, [*early, *late]))
    report = gate.evaluate(new, gate.Options(require_timestamp=False), baseline=old)
    [reason] = coded(report, "metrics_changed")
    assert report["compare"]["same_plan"] and reason["parts"][2].startswith(" 0.7 before, 0.5 now (20 cases).")
    for name, data in (("old.json", old), ("new.json", new)):
        (tmp_path/name).write_bytes(data)
    assert " 0.7 before, 0.5 now (20 cases)." in " ".join(claim_file_lines(tmp_path/"old.json", tmp_path/"new.json"))


def claim_file_lines(old, new, *options):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        cli.main(["compare", str(old), str(new), "--claims", *options, "--human"])
    return out.getvalue().splitlines()


def test_compare_of_claims_and_the_gate_have_one_order_for_what_speaks_against_an_answer(whole):
    name = "errors-another-dataset-file-and-another-threshold"
    starts = ["15 of 70 candidate results ", "The dataset file that the runs recorded is not the same ", "The thresholds of your DeepEval metrics are "]
    lines = claim_file_lines(CASES/name/"baseline.tallylock.json", CASES/name/"candidate.tallylock.json")
    assert lines[0].startswith("Before (the baseline): ") and lines[4].startswith("Pass rate: worse. ")
    for said, start in zip((lines[1:4], gate.human_lines(whole(name))[1:4]), ("Warning: ", "Warning (")):
        assert [text.startswith(start) and text.partition(": ")[2].startswith(words) for text, words in zip(said, starts)] == [True] * 3, said
    assert [item["code"] for item in gatewords.first(expected(name)["reasons"])] == ["errors", "dataset_changed", "metrics_changed"]
    assert [line.partition(". ")[0].removeprefix("Warning: ") for line in texts(name)[0].splitlines() if line.startswith("Warning: ")][:3] == [
        "15 of 70 results now are errors: the eval got no answer or no score there", starts[1] + "on both sides",
        "The thresholds of the DeepEval metrics are not the same on both sides: `Correctness [GEval]` 0.7 before, 0.5 now (14 cases)"]


@pytest.mark.parametrize("rule", ["noise", "exact"])
def test_compare_of_claims_names_another_threshold_first(rule, tmp_path):
    with_own_verdicts(tmp_path, ("0.7",), ("0.5",))
    lines = claim_file_lines(tmp_path/"old.json", tmp_path/"new.json", "--rule", rule)
    said = THRESHOLDS.removesuffix(MEANT).format(": 'Correctness [GEval]' 0.7 before, 0.5 now (20 cases)")  # A comparison is no check that runs again.
    assert lines[0].startswith("Before (the baseline): ") and lines[1] == f"Warning: {said}" and lines[2].lower().startswith("pass rate: ")
    with_own_verdicts(tmp_path, (None,), ("0.5",))
    assert claim_file_lines(tmp_path/"old.json", tmp_path/"new.json", "--rule", rule)[1] == f"Warning: {NOT_ON_RECORD}"
    with_own_verdicts(tmp_path, ("0.5",), ("0.5",))
    assert not any("DeepEval" in line for line in claim_file_lines(tmp_path/"old.json", tmp_path/"new.json", "--rule", rule))
    # Of cases that were not compared there is nothing to say.
    with GENERATOR.base.fixed_forge() as forge:
        gone = GENERATOR.Files(forge).imports(["1" * 19] * 5, GATES.CAND_HEAD, tag="c", own=("0.7",))
    (tmp_path/"new.json").write_bytes(gone)
    lines = claim_file_lines(tmp_path/"old.json", tmp_path/"new.json", "--rule", rule)
    assert any(line.startswith("Not comparable: ") for line in lines) and not any("DeepEval" in line for line in lines)


RULE_DECIDES = "The pass rule of your lock decides. A new lock without --pass-rule takes DeepEval's own verdict."


def test_a_lock_that_does_not_agree_with_the_tool_is_said_in_a_note(whole):
    """Four cases failed by the lock and passed for DeepEval, and only a number in the JSON of each run knew it."""
    name = "a-rule-that-the-tool-does-not-share"
    [reason] = coded(expected(name), "tool_disagrees")
    start = "In 1 case your lock says fail and DeepEval says pass, in every candidate run"
    assert reason == {"code": "tool_disagrees", "severity": "note", "claim": None, "detail": f"{start}. {RULE_DECIDES}",
                      "parts": [f"{start}: ", "case-001", f". {RULE_DECIDES}"]}
    comment, summary = texts(name)
    assert f"\n- Note: `tool_disagrees`. {start}: `case-001`. {RULE_DECIDES}\n" in summary
    assert f"Note (tool_disagrees): {start}: case-001. {RULE_DECIDES}" in shown(whole(name))
    # The reader of a pull request did not write the lock, and it speaks against no answer.
    assert "DeepEval" not in comment and "Not shown to be worse. " in comment


@pytest.mark.parametrize("context, way", [
    (HERE, " To see which: tallylock score {}, in the repository that has the record."), (WORKFLOW, ""), (STORED, "")])
def test_the_way_to_the_names_is_one_that_the_reader_can_go(context, way):
    """A record that a workflow made is gone with its machine, and a stored one is redacted."""
    with GENERATOR.base.fixed_forge() as forge:
        files = GENERATOR.Files(forge)
        lock = GENERATOR.build.make_lock(case_ids=["a", "b"])
        specs = [{**spec, "edit": lambda value: value.update(tool_disagreements=1)} for spec in GENERATOR.pairs.runs("pf", "pf", "pf")]
        data = files.file(lock, specs, GATES.CAND_HEAD, n=3)
    # Also when nothing is compared, as in the runs of the base branch.
    for options in ({"record_only": True}, {}):
        report = gate.evaluate(data, gate.Options(require_timestamp=False, **options), context=context)
        [reason] = coded(report, "tool_disagrees")
        assert "parts" not in reason and reason["detail"] == (
            "In every candidate run, your lock and DeepEval do not agree whether 1 case passed." + way.format(report["candidate"]["plan_id"][:8]))
        assert f"Note (tool_disagrees): {reason['detail']}" in shown(report)


def test_names_in_a_sentence_are_no_markdown_and_no_command(tmp_path):
    report = with_own_verdicts(tmp_path, ("0.7",), ("0.5", (0,)), side=GENERATOR.rows("00000/00000", *["11111/11111"] * 19))
    hostile = "::error::@org/team https://example.com/x `x`\u202e\0"
    for code in ("metrics_changed", "tool_disagrees"):
        coded(report, code)[0]["parts"][1] = hostile
    for text, count in ((gate.summary(report, {}), 2), (gate.comment(report), 1)):
        assert text.count("@org/team https://example.com/x `x`\\u{202E}\\u{0000}``") == count
        bare = re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", "", text)
        assert "@" not in bare and "example.com/x" not in bare and "\u202e" not in text and "\0" not in text and "\n::" not in text
    lines = [line for line in shown(report) if "@org" in line]
    assert len(lines) == 2 and all("'\\x3a\\x3aerror\\x3a\\x3a@org/team https://example.com/x `x`\\u202e\\x00'" in line for line in lines)


def test_only_a_comparison_with_errors_has_the_new_fields():
    for key, names in (("error_results", {"errors-in-every-result", "errors-in-half-of-the-baseline", "errors-in-almost-half-of-the-baseline", "errors-among-others", "errors-hidden",
                                   "errors-in-one-of-ten", "few-errors", "errors-and-no-result"}),
                       ("errored", {"errors-in-every-result", "errors-in-half-of-the-baseline", "errors-in-almost-half-of-the-baseline", "errors-among-others", "errors-hidden",
                                    "errors-and-no-result"})):
        assert {path.parent.name for path in (VECTORS/"compare-noise").glob("*/expected.json") if f'"{key}": {{' in path.read_text()} == names


def test_the_cases_that_passed_more_often_are_in_the_report():
    rate = expected("better-with-cases-that-moved")["compare"]["pass_rate"]
    assert rate["better"] and rate["fixed"]["count"] == 4
    # From 0 of 10 to 3 of 5, and nothing said it.
    assert rate["rose"] == {"count": 2, "left_out": 0, "cases": [{"case": "case-005", "baseline": 0, "candidate": 3},
                                                                 {"case": "case-007", "baseline": 9, "candidate": 5}]}
    assert rate["fell"]["cases"] == [{"case": "case-006", "baseline": 10, "candidate": 4}]
    human = expected("errors-among-others")["compare"]["interventions"]
    assert human["rose"] == {"count": 1, "left_out": 0, "cases": [{"case": "case-010", "baseline": 4, "candidate": 1}]}


WRONG_KEY = ("{} candidate results are errors: the eval got no answer or no score there. They count as failed. Check the key, the service "
             "and its limits before you look at the cases.")
STAYS = {"here": "stay in the record when you run again, so start a new record with tallylock run --new-record.",
         "store": "stay in the stored record when the workflow runs again, so make a new commit."}
# The comment says "now" and "before". Nothing was compared with a run that is only recorded.
SIDES = {"candidate results": "results now", "baseline results": "results before", "anchor results": "results in the older release",
         "the baseline may": "that side may", "the anchor may": "that side may"}


def texts(name):
    """The comment and the summary of a case, without the backslashes of the summary."""
    return [(CASES/name/f"expected-{kind}.md").read_text().replace("\\", "") for kind in ("comment", "summary")]


@pytest.mark.parametrize("name, side, words", [
    ("errors-among-others", "candidate", WRONG_KEY.format("18 of 145")),
    ("some-errors-in-a-recorded-run", "candidate", WRONG_KEY.format("15 of 80")),
    ("errors-in-almost-half-of-the-baseline", "baseline", "34 of 70 baseline results are errors and count as failed, so the baseline may look worse than "
                                                   "it was. Record it again before you trust this answer."),
    # An old release cannot be recorded again.
    ("errors-in-the-anchor", "anchor", "14 of 70 anchor results are errors and count as failed, so the anchor may look worse than it was.")])
def test_errors_stand_right_under_the_answer(name, side, words, whole):
    """A wrong key gave nine broken cases, and errors in the baseline gave "better", and no word said why."""
    comment, summary = texts(name)
    lines, code = shown(whole(name)), "anchor_errors" if side == "anchor" else "errors"
    here = words
    for old, new in SIDES.items():
        here = here.replace(old, new)
    # A new key alone changes nothing: these runs stay in the record. The comment is for pull requests, where they do not.
    words += f" These runs {STAYS['store']}" if name == "errors-among-others" else ""
    here = words.replace("candidate results", "results") if name == "some-errors-in-a-recorded-run" else here
    assert comment.splitlines()[1:4] == ["", f"Warning: {here}", ""] and "make a new commit" not in here.replace(words, "")
    assert summary.splitlines()[1:4] == ["", f"Warning: `{code}`. {words}", ""]
    assert lines[1] == f"Warning ({code}): {words}"
    for text, said in ((comment, here), (summary, words), ("\n".join(lines), words)):
        assert text.count(said) == 1 and "counts as failed" not in text
    [reason] = [item for item in expected(name)["reasons"] if item["code"] == code]
    assert reason["severity"] == "warn" and reason["detail"] == words


def test_each_side_is_judged_by_its_own_errors(whole):
    # 5 of 50 is a tenth, 4 of 50 is not.
    said = [line.split(" results")[0] for line in shown(whole("errors-in-one-of-ten")) if "are errors" in line]
    assert said == ["Warning (errors): 5 of 50 baseline", "4 of 50 candidate"]
    many = {"errors": 9, "results": 50}
    for candidate, baseline, sides in ((many, many, ["candidate", "baseline"]), (many, {"errors": 0, "results": 50}, ["candidate"])):
        reasons = gate._Reasons()
        gate._error_reasons({"compare": {"reason": None, "error_results": {"baseline": baseline, "candidate": candidate}}, "anchor": None}, None, reasons)
        assert [item["detail"].split(" results")[0] for item in reasons.items] == [f"9 of 50 {side}" for side in sides]


def test_a_cost_that_is_a_lower_bound_is_rounded_down():
    """29/22400 is 0.00129464..., so "at least 0.001295" is not true."""
    reason = next(item["detail"] for item in expected("errors-among-others")["reasons"] if item["claim"] == "cost")
    assert reason.startswith("The cost per finished task rose from 0.001056 to at least 0.001294 USD.")
    cost = {"observed": {"baseline": "1/1000", "candidate": "10009/10000000"}, "at_least": {"baseline": False, "candidate": True}}
    assert gatewords.between("cost", cost) == ("0.0010000", "0.0010009")
    cost["at_least"]["candidate"] = False
    assert gatewords.between("cost", cost) == ("0.001000", "0.001001")


def test_a_warning_about_errors_takes_a_tenth_of_the_results(whole):
    """One error in 70 is no reason to doubt the answer. It gets a quiet line with the evidence."""
    for errors, results, many in ((0, 0, False), (0, 70, False), (1, 11, False), (1, 10, True), (7, 70, True), (6, 70, False), (69, 691, False)):
        assert gatewords.many_errors({"errors": errors, "results": results}) is many, (errors, results)
    quiet = "1 of 70 {} is an error and counts as failed. 3 of 70 {} are errors and count as failed."
    comment, summary = texts("few-errors")
    for text, sides in ((comment, ("results before", "results now")), (summary, ("baseline results", "candidate results")),
                        (" ".join(shown(whole("few-errors"))), ("baseline results", "candidate results"))):
        assert "Check the key" not in text and "(errors)" not in text and "`errors`" not in text
        assert quiet.format(*sides) in " ".join(text.split()) and text.index(f"1 of 70 {sides[0]}") < text.index(
            "This check would" if text == comment else "What this check")
    one = {"errors": 1, "results": 5}
    assert gatewords.errors_first("candidate", one) == (
        "1 of 5 candidate results is an error: the eval got no answer or no score there. It counts as failed. Check the key, the service and its "
        "limits before you look at the cases.")
    assert gatewords.errors_first("baseline", one).startswith("1 of 5 baseline results is an error and counts as failed, so the baseline may")
    # compare --claims says the same, first.
    assert claim_lines("errors-in-every-result")[0] == f"Warning: {WRONG_KEY.format('42 of 42')} These runs {STAYS['here']}"
    assert not any("rror" in line for line in claim_lines("worse"))


def claim_lines(name):
    """What compare --claims prints for a pair."""
    return gatewords.compare_lines({**json.loads((VECTORS/"compare-noise"/name/"expected.json").read_text()), "code": 0}, str)


def test_the_lists_say_which_cases_gave_only_errors():
    comment, summary = texts("errors-among-others")
    for text, erred, absent in (("\n".join(claim_lines("errors-among-others")), "an error or no result in every candidate run", "no result in any candidate run"),
                                (summary, "an error or no result in every candidate run", "no result in any candidate run"),
                                (comment, "only errors or no result now", "no result now")):
        text = text.replace("`", "")
        for line in (f"- case-001: {erred}", "- case-003\n", f"- case-009: {absent}",
                     "- case-002: 3 of 5 runs before, 0 of 5 now (only errors or no result)", "- case-006: 4 of 5 runs before, 2 of 5 now\n",
                     "- case-002: 0 of 5 runs before, 2 of 5 now (only errors or no result)"):
            assert line in text, line
    # The headline too, when nothing else broke.
    assert "### TallyLock: no clear change overall, but 1 case gave only errors or no result, and the check passes\n" in texts("errors-hidden")[0]
    for causes, words in (({"errored": {"broken": 2}}, "2 cases gave only errors or no result"), ({"errored": {"broken": 1}}, "2 cases broke"),
                          ({"errored": {"broken": 1}, "no_result": {"broken": 1}}, "2 cases gave only errors or no result"),
                          ({"no_result": {"broken": 2}}, "2 cases have no result"), ({"no_result": {"broken": 1}}, "2 cases broke"),
                          ({}, "2 cases broke")):
        assert gatewords._but([("pass_rate", {"broken": {"count": 2, "significant": True}, **causes})]) == f" overall, but {words}"


def test_a_case_name_cannot_leave_the_fold(whole):
    report = whole("many-cases-that-moved")
    report["compare"]["pass_rate"]["fell"]["cases"][0]["case"] = "x</details>`<b>@all\n### y"
    text = gate.comment(report)
    [line] = [line for line in text.splitlines() if "@all" in line]
    assert line == "- ``x</details>`<b>@all\\u{000A}### y``: 5 of 5 runs before, 4 of 5 now"
    assert text.count("\n</details>\n") == 1 and text.endswith("\n\n</details>\n")


def test_better_names_the_cases_that_passed_more_often(whole):
    """"Better" named the cases that fell and not one that went from 0 of 10 to 3 of 5."""
    rose = ["Other cases that passed more often (2). The largest moves come first, and one case alone can also move by chance:",
            "- case-005: 0 of 10 runs before, 3 of 5 now", "- case-007: 9 of 10 runs before, 5 of 5 now"]
    for lines in (shown(whole("better-with-cases-that-moved")), claim_lines("better-with-cases-that-moved")):
        place = lines.index(rose[0])
        assert lines[place:place + 3] == rose and lines[place - 1] == "- case-004"
    assert not any("passed more often" in line for line in shown(whole("many-cases-that-moved")))
    # Without a fixed case above them they are no other cases.
    found = blocks("better-with-cases-that-moved", pass_rate__fixed__count=0, pass_rate__fixed__cases=[])
    assert ["Cases that passed more often (2). The largest moves come first, and one case alone can also move by chance:", *rose[1:]] in (
        gatewords.evidence_lines(found, str, 10))


def test_equal_runs_are_noted_only_when_nothing_changed(whole, monkeypatch):
    """The note asks whether the new version ran at all. Beside "better" that question makes no sense."""
    report, note = whole("eight-cases-and-five-runs"), "(identical_to_baseline): 5 candidate runs gave"
    asked = {**report, "reasons": [{**item, "severity": "warn"} for item in report["reasons"]]}  # With --on-identical warn.
    for answer, noted in (("no clear change", True), ("no clear change overall, but 1 case broke", False), ("better", False), ("not enough runs", False)):
        monkeypatch.setattr(gatewords, "headline", lambda report: answer)
        assert any(line.startswith(f"Note {note}") for line in shown(report)) is noted, answer
        assert any(line.startswith(f"Warning {note}") for line in shown(asked)), answer


def test_equal_runs_of_one_plan_are_counted_from_the_later_runs(whole):
    """Both files hold one plan: runs 1 to 5 are the baseline's own, and each of them can equal another one."""
    report = whole("eight-cases-and-five-runs")
    note = "Note (identical_to_baseline): "
    assert any(line.startswith(note) for line in shown(report))
    def later(seqs):
        same = [{"seq": seq, "same_as": {"side": "baseline", "seq": 1}} for seq in seqs]
        return shown({**report, "identical_to_baseline": same, "compare": {**report["compare"], "same_plan": True}})
    assert any(line.startswith(note) for line in later(range(1, 11)))
    assert not any(line.startswith(note) for line in later(range(1, 10))) and not any(line.startswith(note) for line in later(range(1, 6)))


def test_no_case_broke_is_said_only_where_it_answers_the_question():
    def said(compare, **options):
        return " ".join(line for block in gatewords.evidence_lines(compare, str, 10, **options) for line in block)
    whole = "No case broke. 21 of 30 cases passed every baseline run, and each of them passed every candidate run too."
    assert whole in said(blocks("not-worse"))
    assert "No case broke against the baseline. 21 of 30" in said(blocks("not-worse"), anchored=True)
    # Two runs a side, runs that disagree, or no case that could have broken: nothing is said.
    for changes in ({"pass_rate__runs__candidate": 2}, {"pass_rate__broken__steady": 0},
                    {"pass_rate__runs_disagree": {"side": "candidate", "runs": []}}):
        assert "passed every baseline run, and" not in said(blocks("not-worse", **changes))
    # A case that now always needs a human did not hold, so only the passing is stated.
    text = said(blocks("not-worse", interventions__broken__count=1, interventions__broken__cases=["c"]))
    assert "No case broke" not in text and "21 of 30 cases passed every baseline run, and each of them" in text
    assert "1 of 1 case passed every baseline run, and it passed" in said(blocks("not-worse", pass_rate__broken__steady=1, pass_rate__cases=1))
    assert "All 30 cases passed" in said(blocks("not-worse", pass_rate__broken__steady=30))
    assert "No case broke against the baseline." in (CASES/"anchor-worse"/"expected-comment.md").read_text()


def test_cases_that_passed_every_run_are_not_said_to_have_passed_one():
    """"At least one" is true of them too, and a reader takes it for a warning."""
    def said(compare):
        [line] = [line for block in gatewords.evidence_lines(compare, str, 10) for line in block if " cases passed every" in line]
        return line
    every = "21 of 30 cases passed every baseline run, and each of them passed every candidate run too."
    one = "21 of 30 cases passed every baseline run, and each of them passed at least one candidate run."
    assert said(blocks("not-worse")) == f"No case broke. {every}"

    def fell(*baseline, left_out=0):
        rows = [{"case": f"c{index}", "baseline": runs, "candidate": 1} for index, runs in enumerate(baseline)]
        return {"count": len(rows) + left_out, "cases": rows, "left_out": left_out}
    # One that passed all 5 runs before passed fewer now, or the list was cut and may hide such a case.
    for found, wanted in ((fell(4, 3), every), (fell(4, 5, 3), one), (fell(), every), (fell(*[4] * 50, left_out=1), one)):
        assert said(blocks("not-worse", pass_rate__fell=found)) == f"No case broke. {wanted}"
    assert said(blocks("not-worse", pass_rate__broken__steady=30)) == "No case broke. All 30 cases passed every run on both sides."
    assert said(blocks("not-worse", pass_rate__broken__steady=30, pass_rate__fell=fell(5))) == (
        "No case broke. All 30 cases passed every baseline run, and each of them passed at least one candidate run.")
    for found, wanted in ((fell(), "it passed every candidate run too."), (fell(5), "it passed at least one candidate run.")):
        assert said(blocks("not-worse", pass_rate__broken__steady=1, pass_rate__fell=found)) == (
            f"No case broke. 1 of 30 cases passed every baseline run, and {wanted}")
    # A failed attempt gave no results, so nobody passed it.
    assert said(blocks("not-worse", candidate__failed=1)) == f"No case broke. {one}"
    assert said(blocks("not-worse", baseline__failed=1)) == f"No case broke. {one}".replace("every baseline", "every completed baseline")
    # The runs of the baseline decide what every run is, not those of the candidate.
    assert said(blocks("not-worse", pass_rate__runs={"baseline": 4, "candidate": 5}, pass_rate__fell=fell(4))) == f"No case broke. {one}"


def test_the_cases_that_fell_are_named_by_state_and_place():
    def said(**options):
        return [line for block in gatewords.evidence_lines(compare, str, 10, **options) for line in block]
    rows = [{"case": f"c{index}", "baseline": 5, "candidate": 1} for index in range(12)]
    compare = blocks("not-worse", pass_rate__fell={"count": 12, "cases": rows, "left_out": 0}, pass_rate__state="worse")
    title = "Cases that passed less often (12). The largest moves come first, and one case alone can also move by chance:"
    assert title in said() and "- c0: 5 of 5 runs before, 1 of 5 now" in said() and "- and 2 more" in said()
    for state, shown in (("unclear", True), ("not_worse", False), ("unknown", False)):
        compare["pass_rate"]["state"] = state
        assert (title in said()) is shown
    assert title in said(fell=("unknown",))
    compare["pass_rate"].update(state="worse", broken={**compare["pass_rate"]["broken"], "count": 1, "cases": ["x"]})
    assert title.replace("Cases", "Other cases") in said()
    compare["pass_rate"]["broken"]["significant"] = True
    assert title.replace("Cases", "Other cases") in said()
    compare["pass_rate"]["fell"] = {"count": 1, "cases": rows[:1], "left_out": 0}
    assert "Other case that passed less often (1). One case alone can also move by chance:" in said()
    compare["interventions"].update(state="worse", fell={"count": 1, "cases": [{"case": "h", "baseline": 0, "candidate": 3}],
                                                         "left_out": 0})
    assert "Case that needed a human more often (1). One case alone can also move by chance:" in said()
    assert "- h: 0 of 5 runs before, 3 of 5 now" in said()


def test_a_comparison_for_reading_names_the_cases_that_fell_although_nothing_is_worse(capsys):
    """The gate stays silent then. Its answer is that nothing is worse, and the list would look like an accusation."""
    folder = CASES/"tolerance-holds-a-real-drop"
    old, new = (str(folder/f"{side}.tallylock.json") for side in ("baseline", "candidate"))
    title = "Other cases that passed less often (6). The largest moves come first, and one case alone can also move by chance:"
    assert cli.main(["compare", "--claims", old, new, "--human"]) == 0
    shown = capsys.readouterr().out
    assert "Pass rate: not worse." in shown and title in shown
    assert cli.main(["gate", new, "--baseline", old, "--no-require-timestamp", "--human"]) == 0
    assert "passed less often" not in capsys.readouterr().out


def test_the_exact_rule_keeps_its_sentence_about_uncommitted_changes(tmp_path):
    """The noise rule names the way out. The text of the rule of 0.2 is part of its report."""
    old = "The candidate plan was recorded with uncommitted changes to tracked files."
    for rule, more in (("exact", ""), ("noise", " Commit them and record the runs again. Or, if a version that is in no commit is good "
                                               "enough, pass --allow-dirty.")):
        report, _ = GATES.run(VECTORS/"gate"/"candidate-dirty", tmp_path, rule)
        assert [item["detail"] for item in report["reasons"] if item["code"] == "candidate_dirty"] == [old + more]


def test_an_estimated_chance_is_not_called_a_limit():
    """The tests of cases are exact. Welch's, for costs and plain scores, is an approximation (docs/METHODS.md)."""
    rate, cost = (blocks("worse")[name] for name in ("pass_rate", "cost"))
    assert "shows up at most 1 time in 10,000." in gatewords.worse("pass_rate", rate, "baseline")
    assert "a rise this large shows up about 7 times in 10,000." in gatewords.worse("cost", cost, "baseline")
    assert "a rise this large shows up about 36 times in 100." in gatewords.unclear("cost", blocks("unclear")["cost"], "baseline")
    assert "shows up as often as 42 times in 100." in gatewords.unclear("pass_rate", blocks("unclear")["pass_rate"], "baseline")
    score = (CASES/"plain-higher-worse"/"expected-comment.md").read_text()
    assert " in 10,000." in score and "at most" not in score and "shows up about" in score


def test_a_worse_rate_says_how_many_cases_are_behind_it():
    item = blocks("worse")["pass_rate"]
    assert gatewords.worse("pass_rate", item, "baseline").endswith(
        " 10 of 30 cases passed less often than before. 4 of them passed every baseline run and no candidate run.")
    item["broken"]["count"] = 0
    assert gatewords.worse("pass_rate", item, "baseline").endswith(" in 10,000. 6 of 30 cases passed less often than before.")
    item["broken"]["count"], item["fell"]["count"] = 4, 0
    assert gatewords.worse("pass_rate", item, "baseline").endswith(" in 10,000. 4 of 30 cases passed every baseline run and no candidate run.")


def test_human_output_reads_as_plain_sentences(capsys):
    case = CASES/"worse"
    with GATES.vector_roots(case):
        code = cli.main(["gate", str(case/"candidate.tallylock.json"), "--baseline",
                         str(case/"baseline.tallylock.json"), "--candidate-commit", GATES.CAND_HEAD,
                         "--baseline-commit", GATES.BASE_HEAD, "--human"])
    lines = capsys.readouterr().out.splitlines()
    assert code == 3 and lines[0] == "TallyLock release check: blocked, worse."
    assert lines[1] == "pass rate: worse; candidate 67.3%, worst 63.3%; baseline 90.7%, worst 86.7%; tolerance 0."
    assert not any(line.startswith("score:") for line in lines)
    assert "- case-001" in lines and any(line.startswith("What this check could see: ") for line in lines)
    code = cli.main(["compare", str(case/"baseline.tallylock.json"), str(case/"candidate.tallylock.json"), "--claims",
                     "--human"])
    text = capsys.readouterr().out
    before, now = (json.loads((case/f"{side}.tallylock.json").read_bytes())["plan_id"][:8] for side in ("baseline", "candidate"))
    assert code == 3 and text.startswith(f"Before (the baseline): record {before}, commit b0b0b0b0. Now (the candidate): record {now}, commit c0c0c0c0.\n"
                                         "Pass rate: worse. The pass rate fell from 90.7% to 67.3%.")
    assert "Exit code 3: at least one result is worse or unknown." in text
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


# The code review of the first build (spec r3 to r3.2).

def plain_states(base_setup, cand_setup, name="plain-higher-not-worse"):
    states = [gate._Side((CASES/name/f"{side}.tallylock.json").read_bytes()).state
              for side in ("baseline", "candidate")]
    for state, setup in zip(states, (base_setup, cand_setup)):
        info = state["manifest"]["metadata"]["tallylock_plan"]
        info.pop("setup", None)
        if setup is not None:
            info["setup"] = setup
    return states


FULL_SETUP = {"dataset": {"name": "golden.jsonl", "version": "3", "sha256": "d1" * 32}, "harness": {"name": "eval"},
              "prompt_template_sha256": "e2" * 32, "decoding": {"temperature": "0", "top_k": 1},
              "model": {"name": "small"}}


@pytest.mark.parametrize("missing, field, shown", [
    (lambda value: value.pop("dataset"), "dataset", "dataset"),
    (lambda value: value["dataset"].pop("sha256"), "dataset", "dataset"),
    (lambda value: value.pop("harness"), "harness", "harness"),
    (lambda value: value.pop("prompt_template_sha256"), "prompt template", "prompt template"),
    (lambda value: value["decoding"].pop("top_k"), "decoding", "decoding"),
    (lambda value: value.pop("decoding"), "decoding", "decoding")])
def test_a_setting_only_the_baseline_recorded_blocks(missing, field, shown):
    """C-2: dropping a setting from the record is no way around the setup check."""
    less = json.loads(json.dumps(FULL_SETUP))
    missing(less)
    out = noisecompare.compare_sides(*plain_states(FULL_SETUP, less), "higher", "0", "0.10")
    assert out["reason"] == "different_setup" and out["setup"]["baseline_only"] == [field]
    assert out["setup"]["blocking"] == [] and out["score"] == {"state": "not_comparable"}
    reasons = gate._Reasons()
    gate._against_scores(out, gate.Options(score_direction="higher"), reasons.add, "baseline")
    first = reasons.items[0]
    assert (first["code"], first["severity"]) == ("setup_changed", "block")
    assert first["detail"] == (f"The baseline recorded its {shown} and the candidate did not, so their scores cannot "
                               "be compared.")
    # A candidate that records more than the baseline did is fine.
    out = noisecompare.compare_sides(*plain_states(less, FULL_SETUP), "higher", "0", "0.10")
    assert out["reason"] is None and out["setup"]["baseline_only"] == []


def test_the_settings_that_block_are_those_of_the_0_2_comparison():
    from tallylock import compare
    rows = compare._fields({"setup": FULL_SETUP, "argv": ["x"], "configs": [], "head": "h"}, {})
    assert {name.partition(".")[0] for name, blocks, *_ in rows if blocks} == set(noisecompare.BLOCKING)


def test_a_setting_that_only_the_baseline_recorded_is_blocked_in_a_vector():
    case = expected("plain-setup-dropped")
    assert case["verdict"] == "blocked" and case["reasons"][0]["code"] == "setup_changed"


def test_plain_scores_of_a_forked_ledger_are_not_compared():
    first, later = [gate._Side((CASES/"plain-same-plan-later-runs"/f"{side}.tallylock.json").read_bytes()).state
                    for side in ("baseline", "candidate")]
    assert noisecompare.compare_scores(first, later, "higher", "0", "0.10")["reason"] is None
    # The candidate's file with other lines at the start: not a later copy of the baseline's ledger.
    lines = later["doc"]["ledger"]
    later["doc"]["ledger"] = [lines[1], lines[0], *lines[2:]]
    out = noisecompare.compare_scores(first, later, "higher", "0", "0.10")
    assert out["reason"] == "forked_ledger" and out["score"] == {"state": "not_comparable"}
    assert noisecompare.compare_scores(later, first, "higher", "0", "0.10")["reason"] == "forked_ledger"


AS_NEW = ", as a new record (tallylock run --new-record)"


def judged(name, context, failed=0, **options):
    """The gate's report on a pair of compare --claims, with a context, and with failed runs behind those of the candidate."""
    data = {side: (VECTORS/"compare-noise"/name/f"{side}.tallylock.json").read_bytes() for side in ("baseline", "candidate")}
    if failed:
        [data["candidate"]] = [with_failed(failed)]
    return gate.evaluate(data["candidate"], gate.Options(require_timestamp=False, **options), baseline=data["baseline"], context=context)


def with_failed(count):
    """The candidate of a pair without a loss, and this many failed runs."""
    with GENERATOR.base.fixed_forge() as forge:
        return GENERATOR.Files(forge).imports(GENERATOR.QUIET[1], GATES.CAND_HEAD, tag="c", extra=GENERATOR.pairs.failed(count))


@pytest.mark.parametrize("context, one, more", [
    (HERE, "It stays in the record when you run again. If it failed for a reason outside the version, such as an outage, start a new record with "
           "tallylock run --new-record, or pass --max-failed-runs 1.",
     "They stay in the record when you run again. If they failed for a reason outside the version, such as an outage, start a new record with "
     "tallylock run --new-record, or pass --max-failed-runs 2."),
    (WORKFLOW, "If it failed for a reason outside the version, such as an outage, run the workflow again, or set max-failed-runs: 1 (on the command "
               "line, --max-failed-runs 1).",
     "If they failed for a reason outside the version, such as an outage, run the workflow again, or set max-failed-runs: 2 (on the command line, "
     "--max-failed-runs 2)."),
    (STORED, "It stays in the stored record when the workflow runs again. If it failed for a reason outside the version, such as an outage, make a "
             "new commit, or set max-failed-runs: 1 (on the command line, --max-failed-runs 1).",
     "They stay in the stored record when the workflow runs again. If they failed for a reason outside the version, such as an outage, make a "
     "new commit, or set max-failed-runs: 2 (on the command line, --max-failed-runs 2).")])
def test_a_failed_run_has_a_way_out(context, one, more):
    """After an outage "run it again" changed nothing, because the bad run stays in the record."""
    def said(**options):
        report = judged("not-worse", context, **options)
        return [item["detail"] for item in report["reasons"] if item["code"] == "too_many_failed_runs"]
    holds = f"The candidate {'record' if 'stays' in one else 'plan'} holds "  # One word for it in one message.
    why = "candidate runs, the results file had no result for any case in the lock."
    assert said(failed=1) == [f"{holds}1 failed attempt; at most 0 are allowed. In 1 of 6 {why} {one}"]
    assert said(failed=2) == [f"{holds}2 failed attempts; at most 0 are allowed. In 2 of 7 {why} {more}"]
    assert said(failed=2, max_failed_runs=1) == [f"{holds}2 failed attempts; at most 1 are allowed. In 2 of 7 {why} {more}"]
    # What the sentence names lets it pass.
    assert said(failed=1, max_failed_runs=1) == said(failed=2, max_failed_runs=2) == []
    # A run that is only recorded fails nothing, so it needs no way out. The rule of 0.2 keeps its sentence.
    assert said(failed=1, record_only=True) == [f"The candidate plan holds 1 failed attempt; at most 0 are allowed. In 1 of 6 {why}"]
    assert said(failed=1, rule="exact") == ["The candidate plan holds 1 failed attempts; at most 0 are allowed."]


@pytest.mark.parametrize("context, again, as_new", [
    (HERE, "They stay in the record when you run again, so start a new record with tallylock run --new-record.", AS_NEW),
    (WORKFLOW, "Run it again.", ""), ({"run_id": "7", "ledger_store": None}, "Run it again.", ""), ({"run_id": "7", "ledger_store": "none"}, "Run it again.", ""),
    (STORED, "They stay in the stored record when the workflow runs again, so make a new commit.", "")])
def test_a_bad_run_that_stays_is_said_to_stay(context, again, as_new):
    def said(name, code):
        return next(item["detail"] for item in judged(name, context)["reasons"] if item["code"] == code)
    assert said("run-guard-disagrees", "runs_disagree").endswith(f"Something such as an outage may have hit some of them. {again}")
    assert said("errors-among-others", "errors") == WRONG_KEY.format("18 of 145") + (again != "Run it again.") * f" {again.replace('They', 'These runs')}"
    assert said("baseline-run-far-below", "runs_disagree").endswith(f" got worse. Check that run, or record the baseline again{as_new}.")
    assert said("errors-in-almost-half-of-the-baseline", "errors").endswith(f" worse than it was. Record it again{f'{as_new},' if as_new else ''} before you trust this "
                                                                     "answer.")
    # Compared with an anchor, the candidate's runs are the same ones.
    data = {side: (VECTORS/"compare-noise"/"run-guard-disagrees"/f"{side}.tallylock.json").read_bytes() for side in ("baseline", "candidate")}
    report = gate.evaluate(data["candidate"], gate.Options(require_timestamp=False, anchor_commit=GATES.BASE_HEAD, anchor_ancestor=True),
                           baseline=data["baseline"], anchor=data["baseline"], context=context)
    assert coded(report, "anchor_runs_disagree")[0]["detail"].startswith("Compared with the anchor: ") and coded(
        report, "anchor_runs_disagree")[0]["detail"].endswith(f"Something such as an outage may have hit some of them. {again}")
    # The comment is for pull requests, where every run begins a new record.
    report = judged("run-guard-disagrees", context)
    assert "may have hit some of them. Run it again.\n" in gate.comment(report) and "--new-record" not in gate.comment(report)
    for name in ("baseline-run-far-below", "errors-in-almost-half-of-the-baseline"):
        assert "--new-record" not in gate.comment(judged(name, context))


@pytest.mark.parametrize("context, only_before, stays", [
    (HERE, True, f" Such a run {STAYS['here']}"), (WORKFLOW, False, ""), (STORED, False, f" Such a run {STAYS['store']}")])
def test_a_run_without_a_score_has_a_way_out(context, only_before, stays):
    """An outage can end without an error and without a score. No option lets such a run pass."""
    good, bad = [(9, 10)] * 4, [(9, 10)] * 3 + [None]
    with GENERATOR.base.fixed_forge() as forge:
        files = GENERATOR.Files(forge)
        old, holed = (files.plain(scores, GATES.BASE_HEAD) for scores in (good, bad))
        new, crashed = (files.plain(scores, GATES.CAND_HEAD) for scores in (good, bad))

    def said(before, now):
        report = gate.evaluate(now, gate.Options(require_timestamp=False, score_direction="higher"), baseline=before, context=context)
        return coded(report, "unscored_runs")[0]["detail"]
    text = "{} completed baseline run{} and {} completed candidate run{} carry no score, so an average would leave them out."
    stays = stays.replace("run stay ", "run stays ")
    assert said(old, crashed) == text.format(0, "s", 1, "") + stays
    assert said(holed, crashed) == text.format(1, "", 1, "") + stays
    # A new commit does nothing for the runs of a release.
    assert said(holed, new) == text.format(1, "", 0, "s") + stays * only_before


def test_compare_on_files_names_a_new_record_too():
    """Whoever types compare --claims records on this computer."""
    assert f"or record the baseline again{AS_NEW}." in " ".join(claim_lines("baseline-run-far-below"))
    assert f"Record it again{AS_NEW}, before you trust this answer." in claim_lines("errors-in-almost-half-of-the-baseline")[0]
    assert "so start a new record with tallylock run --new-record." in " ".join(claim_lines("run-guard-disagrees"))


def test_runs_that_disagree_are_unclear_with_their_own_warning():
    case = expected("run-guard-disagrees")
    found = {item["code"]: item for item in case["reasons"] if item["claim"] == "pass_rate"}
    assert set(found) == {"claim_unclear", "runs_disagree"} and found["runs_disagree"]["severity"] == "warn"
    assert "more than case noise explains" in found["claim_unclear"]["detail"]
    assert "cannot tell it from noise" not in found["claim_unclear"]["detail"]
    assert found["runs_disagree"]["detail"].endswith("such as an outage may have hit some of them. They stay in the stored record when the workflow "
                                                     "runs again, so make a new commit.")
    text = (CASES/"run-guard-disagrees-cost-allowed"/"expected-comment.md").read_text()
    assert text.splitlines()[0] == "### TallyLock: the runs disagree with each other, but the check passes"
    held = expected("runs-disagree-within-tolerance")
    assert held["claims"]["pass_rate"] == "not_worse"
    assert not {item["code"] for item in held["reasons"]} & {"runs_disagree", "drop_within_tolerance"}
    assert "the runs disagree with each other" in gatewords.compare_lines({**expected("run-guard-disagrees")["compare"],
                                                                           "code": 0}, str)[-1]
    # One very bad last run does not hide the drop, and neither do two of five.
    assert expected("one-very-bad-run")["claims"]["pass_rate"] == "worse"
    assert expected("two-very-bad-runs")["claims"]["pass_rate"] == "worse"


@pytest.mark.parametrize("name, title, word, runs", [
    ("baseline-run-far-below", "pass rate", "below", "Run 1"), ("two-baseline-runs-far-below", "pass rate", "below",
                                                                "Runs 2 and 4"),
    ("baseline-run-far-below-after-a-failed-run", "pass rate", "below", "Run 3"),
    ("baseline-run-far-above", "human intervention rate", "above", "Run 2")])
def test_a_baseline_run_that_hides_a_drop_is_named(name, title, word, runs):
    case, one = expected(name), runs.startswith("Run ")
    warned = [item for item in case["reasons"] if item["code"] == "runs_disagree"]
    assert [(item["severity"], item["detail"]) for item in warned] == [("warn", (
        f"{runs} of the baseline {'is' if one else 'are'} far {word} its other runs. Without "
        f"{'it' if one else 'them'}, this comparison would say that the {title} got worse. Check {'that run' if one else 'those runs'}, or record the baseline again."))]
    assert case["verdict"] == "pass" and case["claims"][warned[0]["claim"]] == "unclear"
    comment, summary = ((CASES/name/f"expected-{text}.md").read_text() for text in ("comment", "summary"))
    head = "### TallyLock: the baseline runs disagree with each other, but the check passes"
    assert comment.splitlines()[0] == head
    assert warned[0]["detail"] in summary and (
        f"{runs} of the runs before {'is' if one else 'are'} far {word} the others. Without {'it' if one else 'them'}, this comparison would say "
        f"that the {title} got worse. Check {'that run' if one else 'those runs'}, or record that side again.\n") in comment
    assert not any("no clear change" in text or "better" in text for text in (comment, summary))
    # The terminal form of the comparison says it too, with the same words, and so does its last line. A plain run there would add
    # to the record that has the bad runs.
    lines = gatewords.compare_lines({**case["compare"], "code": 0}, str)
    assert f"Warning: {warned[0]['detail'][:-1]}{AS_NEW}." in lines
    assert lines[-1].endswith("but the baseline runs disagree with each other.")


def test_the_unclear_sentence_of_a_baseline_run_says_what_the_average_did():
    def text(before, after, name="pass_rate", runs=(3,), side="baseline"):
        return gatewords.unclear(name, {"observed": {"baseline": before, "candidate": after}, "state": "unclear",
                                        "test": {"method": "exact", "p": None, "significant": False},
                                        "runs_disagree": {"side": "baseline", "runs": list(runs)}}, side)
    assert text("4/5", "9/10") == (
        "The pass rate rose from 80.0% to 90.0%, but run 3 of the baseline pulls its average down.")
    assert text("4/5", "4/5") == "The pass rate stayed at 80.0%, but run 3 of the baseline pulls its average down."
    assert text("4/5", "3/4", runs=(1, 4), side="anchor") == (
        "The pass rate fell from 80.0% to 75.0%, but runs 1 and 4 of the anchor pull its average down.")
    assert text("1/5", "1/10", "interventions") == (
        "The human intervention rate fell from 20.0% to 10.0%, but run 3 of the baseline pulls its average up.")
    assert "but runs 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 and 2 more of the baseline pull" in text("4/5", "4/5",
                                                                                           runs=range(1, 13))
    assert "but runs 1, 2 and 5 of the baseline pull" in text("4/5", "4/5", runs=(1, 2, 5))


def claim(state="not_worse", *, better=False, significant=False, guard="disagrees", broken=0, real=False,
          name="pass_rate", worse_by="1/50", whose=None):
    """The parts of a claim object that the headline reads."""
    out = {"state": state, "reason": None, "better": better, "runs": {"baseline": 5, "candidate": 5},
           "observed": {"worse_by": worse_by}, "test": {"significant": significant}}
    if name in ("pass_rate", "interventions"):
        out["test"]["run_guard"], out["broken"] = guard, {"count": broken, "significant": real}
        out["runs_disagree"] = whose and {"side": whose, "runs": [1] if whose == "baseline" else []}
    return out


def first_answer(anchor=None, **claims):
    def compared(found):
        return {"reason": None, **{name: found.get(name) for name in noisecompare.CLAIMS}}
    return gatewords.headline({"compare": compared(claims), "verdict": "pass", "reasons": [], "claims": {
        name: item["state"] for name, item in claims.items()},
        "anchor": None if anchor is None else {"compare": compared(anchor)}})


def test_the_headline_says_the_most_important_thing():
    good = claim(better=True)
    assert first_answer(pass_rate=good) == "better"
    # Better, but another claim is unclear: not better as a whole.
    assert first_answer(pass_rate=good, cost=claim("unclear", name="cost")) == "no clear change"
    assert first_answer(pass_rate=claim(), cost=claim(name="cost")) == "no clear change"
    held = claim(significant=True, guard="agrees")
    assert first_answer(pass_rate=held) == "a real drop, inside your tolerance"
    human = claim(significant=True, guard="agrees", name="interventions")
    assert first_answer(pass_rate=good, interventions=human) == "a real rise, inside your tolerance"
    assert first_answer(pass_rate=good, cost=claim(significant=True, name="cost")) == (
        "a real rise, inside your tolerance")
    odd, low = claim("unclear", significant=True, whose="candidate"), claim("unclear", whose="baseline")
    assert first_answer(pass_rate=odd) == "the runs disagree with each other"
    assert first_answer(pass_rate=claim(significant=True)) == "no clear change"
    # N-8c, also with the anchor, whose claims have no line of their own above.
    assert first_answer(pass_rate=low) == "the baseline runs disagree with each other"
    assert first_answer(pass_rate=low, interventions=held) == "the baseline runs disagree with each other"
    assert first_answer(pass_rate=low, interventions=odd) == "the runs disagree with each other"
    assert first_answer(pass_rate=good, anchor={"pass_rate": low}) == "the anchor runs disagree with each other"
    assert first_answer(pass_rate=low, anchor={"pass_rate": low}) == "the baseline runs disagree with each other"
    # Broken cases: only when test B is significant.
    assert first_answer(pass_rate=claim(better=True, broken=3, real=True)) == "better overall, but 3 cases broke"
    assert first_answer(pass_rate=claim(better=True, broken=1, real=True)) == "better overall, but 1 case broke"
    assert first_answer(pass_rate=claim(better=True, broken=3)) == "better"
    assert first_answer(pass_rate=claim(broken=3, real=True)) == "no clear change overall, but 3 cases broke"
    assert first_answer(pass_rate=good, interventions=claim(broken=2, real=True, name="interventions")) == (
        "better overall, but 2 cases now always need a human")


@pytest.mark.parametrize("tolerance", ["0", "0.5"])
def test_a_mean_that_did_not_get_worse_is_no_real_rise(tolerance):
    """One run with 100 tasks pulls the cost per finished task down, and nine runs with one task each cost more."""
    evidence = noise.cost([(Fraction("1.16"), 1, 0)] * 5, [(Fraction("1.2"), 1, 0)] * 9 + [(Fraction(115), 100, 0)],
                          tolerance)
    assert evidence["test"]["significant"] and Fraction(evidence["observed"]["worse_by"]) < 0
    assert evidence["state"] == "not_worse" and evidence["better"] is False
    assert gatewords.notes("cost", evidence, "baseline") == []
    assert first_answer(cost=evidence) == "no clear change"
    assert first_answer(cost=claim(significant=True, name="cost", worse_by="0")) == "no clear change"


@pytest.mark.parametrize("name, answer", [
    ("tolerance-holds-a-real-drop", "a real drop, inside the tolerance, so the check passes"),
    ("tolerance-hides-broken-cases", "no clear change overall, but 3 cases broke, and the check passes"),
    ("broken-cases-hidden", "no clear change overall, but 3 cases broke, and the check passes"),
    ("better-with-broken-cases", "better overall, but 3 cases broke, and the check passes"),
    ("cost-baseline-lower-bound-unknown", "the cost is not known, so the check fails")])
def test_the_first_line_never_hides_something_real(name, answer):
    text = (CASES/name/"expected-comment.md").read_text()
    assert text.splitlines()[0] == f"### TallyLock: {answer}"
    if name == "tolerance-holds-a-real-drop":
        assert "This is a real drop, more than chance explains, but inside the tolerance of 0.25 (25.0 points)." in text


def test_a_result_near_its_bar_is_not_called_noise():
    texts = [path.read_text() for path in CASES.glob("*/expected*") if path.is_file()]
    assert not any("within run-to-run noise" in text for text in texts)
    details = [item["detail"] for item in expected("unclear")["reasons"] if item["code"] == "claim_unclear"]
    assert details[0] == ("The pass rate fell from 86.0% to 84.7%. This check cannot tell it from noise: with nothing "
                          "changed, a drop this large shows up as often as 42 times in 100.")


def test_what_the_check_could_see_is_not_overstated():
    text = (CASES/"not-worse"/"expected-summary.md").read_text()
    seen = next(line for line in text.splitlines() if line.startswith("What this check could see: "))
    assert "it would usually notice if" in seen and "would look like noise" in seen
    # Nothing is said about a cost that is not known.
    text = (CASES/"cost-baseline-lower-bound-unknown"/"expected-summary.md").read_text()
    seen = next(line for line in text.splitlines() if line.startswith("What this check could see: "))
    assert "cost" not in seen and re.search(r" [0-9]+ cases? broke, out of the [0-9]+ that passed every baseline run", seen)


def seen(more_runs=None, **claims):
    """What this check could see, for claims given as (baseline, worse by, half width, the same with four times the runs)."""
    def evidence(rate, loss, half, four, *, state="not_worse", runs=(5, 5), notice=1, steady=11, direction="higher", p="0.4", drop=False,
                 broke=False):
        return {"state": state, "reason": None, "better": False, "cases": 14, "runs": dict(zip(("baseline", "candidate"), runs)), "direction": direction,
                "broken": {"steady": steady, "significant": broke},
                "observed": {"baseline": rate, "worse_by": loss}, "test": {"half_width": half, "half_width_4x": four, "p": p,
                                                                          "would_notice": notice, "significant": drop}}
    return gatewords.could_see([(name, evidence(*values, **more)) for name, (values, more) in claims.items()], more_runs)


BROKE = "What this check could see: it would usually notice if 1 case broke, out of the 11 that passed every baseline run."
THIN = " A drop of the pass rate under 11.4 points can look like noise when it is spread over many cases"


@pytest.mark.parametrize("values, more, words", [
    (("6/7", "0.0471", "0.113100", "0.038400"), {}, ", and the drop here, 4.7 points, is under that. More runs find smaller drops: with 20 runs of each version the limit would be about 3.9 points."),
    (("6/7", "0", "0.113100", "0.038400"), {}, ". More runs find smaller drops: with 20 runs of each version the limit would be about 3.9 points."),
    (("6/7", "-0.0471", "0.113100", "0.038400"), {}, ". More runs find smaller drops: with 20 runs of each version the limit would be about 3.9 points."),
    # A drop that a test did see is not one that hides: worse, or inside the tolerance, or only the broken cases, or only some of the runs.
    (("6/7", "0.0471", "0.113100", "0.038400"), {"state": "worse", "drop": True}, "."),
    (("6/7", "0.0471", "0.113100", "0.038400"), {"broke": True}, ". More runs find smaller drops: with 20 runs of each version the limit would be about 3.9 points."),
    (("6/7", "0.0471", "0.113100", "0.038400"), {"state": "unclear", "drop": True}, ". More runs find smaller drops: with 20 runs of each version the limit would be about 3.9 points."),
    (("6/7", "0.1131", "0.113100", "0.038400"), {}, ". More runs find smaller drops: with 20 runs of each version the limit would be about 3.9 points."),
    (("6/7", "0.1131", "0.113101", "0.038400"), {}, ", and the drop here, 11.3 points, is under that. More runs find smaller drops: with 20 runs of each version the limit would be about 3.9 points."),
    # Never the same number twice, and never no drop at all.
    (("6/7", "0.1139", "0.113999", "0.038400"), {}, ", and the drop here, 11.39 points, is under that. More runs find smaller drops: with 20 runs of each version the limit would be about 3.9 points."),
    (("6/7", "0.0002", "0.113100", "0.038400"), {}, ", and the drop here, 0.02 points, is under that. More runs find smaller drops: with 20 runs of each version the limit would be about 3.9 points."),
    (("6/7", "0.0471", "0.113100", "0.038400"), {"runs": (5, 10)}, ", and the drop here, 4.7 points, is under that. More runs find smaller drops: with four times as many runs the limit "
                                                                    "would be about 3.9 points.")])
def test_the_answer_says_how_small_a_drop_it_could_have_seen(values, more, words):
    """The front page says so of each answer, and with cases it named only how many of them would have to break."""
    assert seen(pass_rate=(values, more)) == BROKE + THIN + words


def test_what_more_runs_could_see_stands_only_beside_an_open_answer():
    """compare has no first line that says which answer it is, so the claims decide. An unclear one is open whatever the others say."""
    def one(state, better=False, held=False):
        return {"state": state, "better": better, "observed": {"worse_by": "0.1" if held else "0"}, "test": {"significant": held}}
    for states, wanted in (
            ([one("not_worse")], True), ([one("unclear")], True), ([one("not_worse", better=True)], False), ([one("worse")], False),
            ([one("not_worse", better=True), one("unclear")], True), ([one("worse"), one("unclear")], False),
            ([one("not_worse", better=True), one("not_worse")], False), ([one("not_worse", held=True)], False),
            ([one("not_worse", held=True), one("unclear")], False)):
        assert gatewords.undecided([("pass_rate", item) for item in states]) is wanted, states


def test_a_rate_that_cannot_move_so_far_can_hide_every_drop():
    """The number is then larger than all there is to lose: 6/7 of the pass rate, or 1/7 that the intervention rate can still rise."""
    human = "What this check could see: it would usually notice if 1 case needed a human in every candidate run, out of the 11 that needed none in any baseline run."
    any_drop, more = " Spread over many cases, a drop of the pass rate of any size can look like noise.", " More runs help: with 20 runs of each version, only one under about 50.0 points could."
    for half, four, options, words in (
            ("0.857144", "0.500000", {}, BROKE + any_drop + more), ("1.000000", "0.857142", {}, BROKE + any_drop + more.replace("50.0", "85.8")),
            ("1.000000", "0.857143", {}, BROKE + any_drop), ("1.000000", "0.500000", {"notice": None}, (any_drop + more)[1:]),
            # No drop at all would do: not today, and not with four times the runs.
            (None, "0.500000", {}, BROKE + any_drop + more), (None, None, {}, BROKE + any_drop),
            # Beside a drop that was found this would be false.
            (None, "0.500000", {"state": "worse", "drop": True}, BROKE),
            ("1.000000", "0.500000", {"runs": (5, 10)}, BROKE + any_drop + more.replace("with 20 runs of each version", "with four times as many runs")),
            # 6/7 itself, rounded up: who loses everything is noticed. A number that is reached is no longer "any".
            ("0.857143", "0.500000", {}, BROKE + " A drop of the pass rate under 85.8 points can look like noise when it is spread over many cases, and the drop "
                                         "here, 4.7 points, is under that. More runs find smaller drops: with 20 runs of each version the limit would be about 50.0 points.")):
        assert seen(pass_rate=(("6/7", "0.0471", half, four), options)) == words, (half, four, options)
    # Beside a clear answer nobody needs more runs.
    for four in ("0.500000", None):
        assert seen(more_runs=False, pass_rate=(("6/7", "0.0471", "0.857144", four), {})) == BROKE + any_drop
    # Nothing can get worse at all.
    assert seen(pass_rate=(("0", "0", "0.085715", "0.021429"), {"steady": 0})) is None
    assert seen(interventions=(("1", "0", "0.142858", "0.032143"), {"steady": 0})) is None
    assert seen(interventions=(("6/7", "0.1", "0.128572", "0.032143"), {})) == (
        human + " A rise of the human intervention rate under 12.9 points can look like noise when it is spread over many cases, and the rise here, 10.0 "
        "points, is under that. More runs find smaller rises: with 20 runs of each version the limit would be about 3.3 points.")
    assert seen(interventions=(("6/7", "0.1", "0.142859", "0.032143"), {})) == (
        human + " Spread over many cases, a rise of the human intervention rate of any size can look like noise. More runs help: with 20 runs of each version, only one under "
        "about 3.3 points could.")
    # One case passed 4 of 5 runs and passes none now. That is worse, so nothing is said about drops that hide.
    comment, summary = texts("the-only-case-that-passed")
    for text in (comment, summary):
        assert "Broken case" not in text and "of any size" not in text
    assert ("What this check could see: it would usually notice if 1 case needed a human in every candidate run, out of the 10 that needed none in any baseline run. A rise of"
            in summary)
    assert BROKE.replace(", out of the 11", ", the only one")[:-1] in texts("little-can-get-worse")[1]
    assert any_drop + more.replace("50.0", "3.0") in texts("little-can-get-worse")[1]


def test_cases_that_could_not_break_are_not_promised():
    """Only a case that passed every baseline run can break, and with fewer of them than it takes the check may miss them all. Up to 0.3.8 it said
    "1 of 14 cases that always passed", also when only 2 of the 14 had passed every run."""
    rate, need, more = ("6/7", "0", "1", "1"), ("1", "0", "1", "1"), " Spread over many cases, a drop of the pass rate of any size can look like noise."
    start = "What this check could see: "
    assert seen(pass_rate=(rate, {"steady": 0})) == more[1:]
    one, two = "1 case broke, the only one that passed every baseline run", "2 cases broke, the only ones that passed every baseline run"
    human = "needed a human in every candidate run, {} that needed none in any baseline run"
    assert seen(pass_rate=(rate, {"steady": 1, "notice": 2})) == f"{start}it might not notice if {one}.{more}"
    assert seen(pass_rate=(rate, {"steady": 1, "notice": 1})) == f"{start}it would usually notice if {one}.{more}"
    assert seen(pass_rate=(rate, {"steady": 2, "notice": 2})) == f"{start}it would usually notice if {two}.{more}"
    assert seen(pass_rate=(rate, {"steady": 3, "notice": 2})) == f"{start}it would usually notice if 2 cases broke, out of the 3 that passed every baseline run.{more}"
    assert seen(pass_rate=(rate, {"steady": 2, "notice": 3}), interventions=(need, {"steady": 1, "notice": 2})) == (
        f"{start}it might not notice if {two}, or if 1 case {human.format('the only one')}.{more}")
    assert seen(pass_rate=(rate, {"steady": 2, "notice": 3}), interventions=(need, {})) == (
        f"{start}it would usually notice if 1 case {human.format('out of the 11')}, but it might not notice if {two}.{more}")
    assert seen(interventions=(need, {"steady": 0})) is None
    # A shared example for each: 1 of 14 cases passed every run, and none of 10.
    line = next(line for line in (CASES/"one-case-that-always-passed"/"expected-summary.md").read_text().splitlines() if line.startswith(start))
    assert f" in any baseline run, but it might not notice if {one}, and a rise of" in line
    assert start not in (CASES/"nothing-can-get-worse"/"expected-summary.md").read_text()


def test_a_plain_score_says_the_same():
    assert seen(score=(("0.9", "0.03", "0.103100", "0.051550"), {})) == (
        "What this check could see: a drop of the score under 0.104 would look like noise, and the drop here, 0.030, is under that. More runs find smaller drops: with 20 runs of each version "
        "the limit would be about 0.052.")
    assert seen(score=(("0.9", "-0.03", "0.103100", "0.051550"), {"direction": "lower", "runs": (3, 4)})) == (
        "What this check could see: a rise of the score under 0.104 would look like noise. More runs find smaller rises: with four times as many runs the limit would be about 0.052.")
    # Without any spread there is no such number.
    assert seen(score=(("0.9", "0.03", "0.000000", "0.000000"), {"p": None})) is None


def test_the_vectors_say_how_small_a_drop_they_could_have_seen():
    for name, words in (
            ("few-errors", "A drop of the pass rate under 11.5 points can look like noise when it is spread over many cases, and the drop here, 2.9 points, "
                           "is under that. More runs find smaller drops: with 20 runs of each version the limit would be about 4.3 points."),
            ("not-worse", "More runs find smaller drops: with 20 runs of each version the limit would be about"),
            ("plain-unclear", "is under that. More runs find smaller drops: with 16 runs of each version the limit would be about"),
            # Three broken cases that a tolerance hides: the check did see this drop.
            ("tolerance-hides-broken-cases", "A drop of the pass rate under 9.4 points can look like noise when it is spread over many cases.")):
        assert words in texts(name)[1], name
    assert "under that" not in texts("worse")[1]
    # What more runs could see is of no use beside a clear answer (0.3.10).
    for name in ("worse", "better-with-cases-that-moved", "tolerance-holds-a-real-drop"):
        assert "runs of each version the limit" not in texts(name)[1] and "as many runs the limit" not in texts(name)[1], name


def test_interventions_name_their_cases():
    comment, summary = texts("interventions-worse")
    assert "Cases that now always need a human (9). They needed one in no baseline run and in every candidate run:" in summary
    assert "Cases that now always need a human (9). They needed one in all 3 runs now and in none of the 3 runs before:" in comment


def test_the_summary_shows_case_ids_in_code_spans(tmp_path):
    text = (CASES/"hostile-case-names"/"expected-summary.md").read_text()
    assert "- `@org/team`" in text and "- ``` `` ```" in text
    bare = re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", "", text)
    assert "@org" not in bare and "https://example.com/x" not in bare


def test_the_summary_makes_no_mention_or_link_of_any_name_from_a_file_or_the_context(tmp_path):
    report, _ = GATES.run(CASES/"hostile-case-names", tmp_path, "noise")
    name = "@org/team https://example.com/x www.example.com `x`"
    report["candidate"]["set_name"] = name
    report["baseline"]["source"] = "release"
    report["context"].update(baseline_tag=name, ledger_store=name, run_id=name, run_attempt=name)
    report["reasons"].append({"code": "baseline_mutable", "severity": "note", "claim": None, "detail": "Release www.x.y may change."})
    text = gate.summary(report, {})
    assert text.count(f"`` {name} ``") == 5 and r"Release www\.x\.y may" in text
    bare = re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", "", text)
    assert "@" not in bare and "example.com" not in bare


DISPLAY = json.loads((VECTORS/"display"/"invisible.json").read_text())


def test_every_invisible_code_point_is_shown_as_an_escape():
    hidden = {code for first, last in DISPLAY["escape"] for code in range(int(first, 16), int(last, 16) + 1)}
    for code in range(0x110000):
        shown = f"\\u{{{code:04X}}}" if code in hidden else chr(code)
        assert gatewords.visible(chr(code)) == shown, hex(code)
    for item in DISPLAY["examples"]:
        assert gatewords.visible(item["text"]) == item["shown"]
    plain, escape = gate._writers({"format": gate.NOISE_FORMAT})
    for code in (0x200b, 0x200c, 0x200d):
        assert plain(f"a{chr(code)}b") == f"a\\u{{{code:04X}}}b"
        assert escape(f"a{chr(code)}b") == f"a\\\\u{{{code:04X}}}b"


def test_the_protocol_lists_the_same_code_points():
    text = (VECTORS.parent.parent/"docs"/"PROTOCOL.md").read_text()
    ranges = ", ".join(f"U+{first}" if first == last else f"U+{first} to U+{last}"
                       for first, last in DISPLAY["escape"])
    assert ranges in text and "tests/vectors/display/invisible.json" in text


def test_the_exact_rule_keeps_the_0_2_escapes(tmp_path, capsys):
    case, context = GATES.OUT/"pass-equal", tmp_path/"context.json"
    context.write_text(json.dumps({"ledger_store": "a\u3164b\u200bc"}))
    for rule, shown in (("exact", "a\u3164b\\u200bc"), ("noise", "a\\u{3164}b\\u{200B}c")):
        cli.main(["gate", str(case/"candidate.tallylock.json"), "--no-baseline", "not_requested", "--context",
                  str(context), "--rule", rule, "--summary-md", str(tmp_path/f"{rule}.md"), "--human"])
        assert f"Ledger store (declared): {shown}." in capsys.readouterr().out
        written = shown.replace("\\", "\\\\") if rule == "exact" else f"`{shown}`"
        assert f"Ledger store (declared): {written}." in (tmp_path/f"{rule}.md").read_text()


def test_each_file_is_checked_once_and_its_plan_is_validated_once(monkeypatch, capsys):
    from tallylock import receipt, schema
    seen = {"files": 0, "plans": 0}
    integrity, validate = receipt._integrity, schema.validate_manifest

    def count(key, function):
        def counted(*args):
            seen[key] += 1
            return function(*args)
        return counted
    monkeypatch.setattr(receipt, "_integrity", count("files", integrity))
    monkeypatch.setattr(schema, "validate_manifest", count("plans", validate))
    for name in ("not-worse", "one-run-a-side"):
        case = CASES/name
        seen.update(files=0, plans=0)
        cli.main(["gate", str(case/"candidate.tallylock.json"), "--baseline", str(case/"baseline.tallylock.json"),
                  "--no-require-timestamp", "--json"])
        # Two for each file: the plan itself, and once for all of its attempts together.
        assert seen == {"files": 2, "plans": 4}
    capsys.readouterr()


def test_scores_too_long_to_average_block_cleanly():
    states = plain_states(None, None)
    long = noisecompare.noise.score
    try:
        noisecompare.noise.score = lambda *_: {"state": "not_comparable"}
        out = noisecompare.compare_sides(*states, "higher", "0", "0.10")
    finally:
        noisecompare.noise.score = long
    assert out["reason"] == "scores_too_long" and out["score"] == {"state": "not_comparable"}
    reasons = gate._Reasons()
    gate._against_scores(out, gate.Options(score_direction="higher"), reasons.add, "baseline")
    assert ("scores_too_long", "block") in [(item["code"], item["severity"]) for item in reasons.items]


def test_the_policy_is_compared_with_the_newest_report_that_has_one(monkeypatch):
    def stored(*policies):
        monkeypatch.setattr(gate, "stored_reports", lambda store, name: [{"policy": item} for item in policies])
        return gate._policy_changed(Path("."), gate.Options(score_direction="higher", score_tolerance="0.02"))
    loose = {"score_direction": "higher", "score_tolerance": "0.01"}
    same = {"score_direction": "higher", "score_tolerance": "0.020"}
    assert stored(loose)["tolerance"] == "0.01"
    # A change that a later report already used is not a change of this check.
    assert stored(loose, same) is None and stored(same, loose)["tolerance"] == "0.01"
    # Reports of locked plans have no score policy and are passed over.
    assert stored(loose, {"score_direction": None, "score_tolerance": "0"}, None)["tolerance"] == "0.01"
    assert stored({"score_direction": "lower", "score_tolerance": "0.02"})["direction"] == "lower"


def test_allow_unknown_never_waives_the_three_run_minimum():
    blocked = expected("too-few-runs-are-never-allowed")
    assert blocked["verdict"] == "blocked"
    assert {item["severity"] for item in blocked["reasons"] if item["code"] == "too_few_runs"} == {"block"}
    allowed = expected("too-few-cases-allowed")
    assert allowed["verdict"] == "pass"
    assert {item["severity"] for item in allowed["reasons"] if item["code"] == "too_few_runs"} == {"warn"}


def test_decimals_with_trailing_zeros_are_accepted(capsys):
    case = CASES/"plain-higher-not-worse"
    files = [str(case/"candidate.tallylock.json"), "--baseline", str(case/"baseline.tallylock.json")]
    assert cli.main(["gate", *files, "--score-direction", "higher", "--score-tolerance", "0.010", "--min-detectable",
                     "0.10", "--no-require-timestamp", "--json"]) == 0
    policy = json.loads(capsys.readouterr().out)["policy"]
    assert (policy["min_detectable"], policy["score_tolerance"]) == ("0.10", "0.010")
    case = VECTORS/"compare-noise"/"not-worse"
    assert cli.main(["compare", str(case/"baseline.tallylock.json"), str(case/"candidate.tallylock.json"), "--claims",
                     "--min-detectable", "0.10", "--json"]) == 0
    capsys.readouterr()
    for value in ("0.0", "1.01", ".5", "00.1", "1.", "0.1 ", "\u0660.1", "0." + "0" * 40 + "1"):
        assert cli.main(["gate", *files, "--min-detectable", value, "--json"]) == 2, value


def test_a_check_that_gave_no_answer_has_its_line(tmp_path):
    text = (CASES/"earlier-verdicts"/"expected-comment.md").read_text()
    assert "- run 100, attempt 1: no answer\n" in text
    assert gate.parse_verdicts([{"run_id": 1, "run_attempt": 1, "verdict": "no_answer"}])


def test_a_branch_baseline_is_named_as_what_it_is():
    where = "the receipt recorded by this repository's own run on `main` at b0b0b0b0"
    summary, comment = ((CASES/"branch-baseline"/f"expected-{name}.md").read_text() for name in ("summary", "comment"))
    assert "Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256" in summary
    assert "The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0." in summary
    line = summary.partition("Baseline: ")[2].partition("\n")[0]
    assert "chosen by the team" not in summary and "release" not in line
    assert f"Before (the baseline): {where}." in comment
    codes = [item["code"] for item in expected("branch-baseline")["reasons"]]
    assert "baseline_mutable" not in codes


@pytest.mark.parametrize("name", ["main", "release/a\u200bb"])
def test_a_missing_branch_baseline_does_not_speak_of_releases_or_the_store(tmp_path, capsys, name):
    """A-2: nobody looked there, and a team with releases that adds the pull request check would read a false sentence."""
    case, context = GATES.OUT/"pass-equal", tmp_path/"context.json"
    context.write_text(json.dumps({"baseline_branch": name}))
    (tmp_path/"releases.json").write_text("[]")
    code = cli.main(["gate", str(case/"candidate.tallylock.json"), "--releases", str(tmp_path/"releases.json"),
                     "--context", str(context), "--no-require-timestamp", "--summary-md", str(tmp_path/"s.md"), "--json"])
    report = json.loads(capsys.readouterr().out)
    [reason] = [item for item in report["reasons"] if item["code"] == "no_baseline"]
    assert reason["detail"] == (f"There is no receipt recorded by this repository's own run on {name} for this gate, so "
                              "nothing was compared.")
    assert "first adoption" not in (tmp_path/"s.md").read_text() and "\u200b" not in (tmp_path/"s.md").read_text()
    assert code == 0 and reason["severity"] == "warn"
