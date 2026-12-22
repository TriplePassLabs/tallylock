"""0.2 step 3, Part 5: tallylock gate, its vectors (spec 9.1), the report, the summary and the arguments."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

import pytest

from tallylock import cli, gate


VECTORS = Path(__file__).parent/"vectors"
CASES = VECTORS/"gate"
CASE_DIRS = sorted(path for path in CASES.iterdir() if path.is_dir() and path.name != "roots")
SOURCE = Path(__file__).parent.parent/"src"/"tallylock"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, VECTORS/f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


GENERATOR = _load("make_gate_vectors")
REASONS = {"candidate_not_valid", "candidate_unsupported", "candidate_wrong_commit", "candidate_dirty", "no_timestamp",
           "too_many_failed_runs", "candidate_no_lock", "no_baseline", "baseline_not_valid", "baseline_unsupported",
           "baseline_no_lock", "baseline_wrong_commit", "same_plan", "baseline_mutable", "compare_disagrees",
           "lock_changed", "tolerance_widened", "tolerance_narrowed", "replayed_baseline_export",
           "identical_to_baseline", "identical_case_results", "claim_worse", "claim_unknown", "anchor_wrong_commit",
           "earlier_plans_blocked"}
SPEC_CASES = {
    "pass-equal", "pass-better", "worse-pass-rate-mean", "worse-pass-rate-worst-only", "worse-cost-unbounded",
    "unknown-cost-blocks", "unknown-cost-allowed", "candidate-tampered", "baseline-tampered",
    "candidate-import-inconsistent", "baseline-0.2.0a2-no-lock", "baseline-future-format",
    "baseline-written-by-0.2.0b1", "lock-changed-blocks", "lock-changed-accepted", "tolerance-widened-blocks",
    "tolerance-narrowed-note", "failed-run-over-limit", "failed-run-within-limit", "candidate-wrong-commit",
    "baseline-wrong-commit", "candidate-dirty", "candidate-dirty-allowed", "no-timestamp", "no-timestamp-not-required",
    "no-baseline-first-adoption", "no-baseline-not-found", "no-baseline-not-requested", "no-baseline-prerelease-only",
    "no-baseline-non-ancestor", "no-baseline-store-has-gate-report", "no-baseline-store-has-blocked-report-only",
    "baseline-mutable-required", "baseline-mutable-warn", "anchor-worse", "anchor-not-worse", "anchor-wrong-commit",
    "anchor-older-lock", "earlier-plan-lock-differs", "earlier-plans-blocked-warn", "earlier-plans-blocked-block",
    "replayed-baseline-export", "identical-to-baseline-warn", "identical-to-baseline-block",
    "same-plan-longer-ledger", "record-only-classic-plan", "record-only-dirty", "summary-hostile-strings",
    "same-plan-forked", "same-plan-forked-replay", "summary-hostile-head", "baseline-mutable-unstated-required"}


@pytest.mark.parametrize("case", CASE_DIRS, ids=lambda path: path.name)
def test_every_gate_vector_gives_its_expected_verdict_reasons_and_summary(case, tmp_path):
    report, summary = GENERATOR.run(case, tmp_path)
    assert GENERATOR.verdict(report) == json.loads((case/"expected.json").read_text())
    if (case/"expected-summary.md").exists():
        assert summary == (case/"expected-summary.md").read_bytes()


def test_gate_vectors_regenerate_byte_identical(tmp_path):
    GENERATOR.generate(tmp_path/"out")
    fresh = {path.relative_to(tmp_path/"out"): path for path in (tmp_path/"out").rglob("*") if path.is_file()}
    committed = {path.relative_to(CASES): path for path in CASES.rglob("*") if path.is_file() and path.name != "README.md"}
    assert sorted(fresh) == sorted(committed)
    assert [name for name in fresh if fresh[name].read_bytes() != committed[name].read_bytes()] == []


def test_gate_corpus_holds_every_case_the_spec_names_and_only_listed_reasons():
    assert SPEC_CASES <= {path.name for path in CASE_DIRS}
    found = {item["code"] for case in CASE_DIRS for item in json.loads((case/"expected.json").read_text())["reasons"]}
    assert all(code in REASONS or code.startswith("anchor_") and code[7:] in REASONS for code in found)
    severities = {item["severity"] for case in CASE_DIRS for item in json.loads((case/"expected.json").read_text())["reasons"]}
    assert severities == {"block", "warn", "note"}


def test_claimcompare_is_byte_identical_to_0_2_0b1():
    """G-11 calls the Part 4 comparison unchanged: claimcompare.py is the file of release 0.2.0b1 (bb9f983)."""
    data = (SOURCE/"claimcompare.py").read_bytes()
    assert hashlib.sha256(data).hexdigest() == "963097b43f0039333e617dd1238317e1851e1afd49dfa282d12a970e3ff3f1cb"


def test_report_is_closed_and_names_the_policy(tmp_path):
    report, _ = GENERATOR.run(CASES/"pass-equal", tmp_path)
    assert list(report) == ["format", "code", "verdict", "reasons", "tallylock_version", "policy", "candidate",
                            "baseline", "compare", "anchor", "earlier_plans", "store_tip", "claims", "tolerance",
                            "identical_to_baseline", "identical_case_results", "context", "no_baseline", "trust"]
    assert report["format"] == "tallylock.release-gate.v1" and report["store_tip"] is None
    assert report["compare"]["format"] == "tallylock.claim-compare.v1"
    assert report["policy"]["on_no_baseline"] == "first-only" and report["policy"]["max_failed_runs"] == 0
    assert set(report["candidate"]) == {"file_sha256", "plan_id", "head", "diff_clean", "lock8", "set_name", "ledger8",
                                        "runs", "completed", "failed", "time", "claim_set"}
    assert report["baseline"]["source"] == "release" and report["candidate"]["time"] == "checked"
    assert report["trust"][0].startswith("This check compared the claims in two receipt files")
    assert report["trust"][2].startswith("The baseline is the receipt attached to release v1.3.0.")


def test_reason_sentences_never_carry_text_from_a_file(tmp_path):
    report, _ = GENERATOR.run(CASES/"summary-hostile-strings", tmp_path)
    for case in CASE_DIRS:
        (tmp_path/case.name).mkdir()
        report, _ = GENERATOR.run(case, tmp_path/case.name)
        for item in report["reasons"]:
            assert "<" not in item["detail"] and "\u202e" not in item["detail"] and "golden" not in item["detail"]


def test_not_found_names_the_stored_report_and_the_release_it_expected(tmp_path):
    report, _ = GENERATOR.run(CASES/"no-baseline-store-has-gate-report", tmp_path)
    detail = report["reasons"][0]["detail"]
    assert "run 101 attempt 1" in detail and "Expected a baseline on: release v0.9.0." in detail
    report, _ = GENERATOR.run(CASES/"no-baseline-prerelease-only", tmp_path/"pre")
    assert "release v0.4.0-rc1 carries a receipt file" in report["reasons"][0]["detail"]
    assert report["reasons"][0]["detail"].endswith("Expected a baseline on: no release found.")


def test_summary_escapes_hostile_strings_and_writes_no_html(tmp_path):
    _, summary = GENERATOR.run(CASES/"summary-hostile-strings", tmp_path)
    text = summary.decode("utf-8")
    body = [line for line in text.split("Candidate claim set:")[0].splitlines() if not line.startswith(("|", "- "))]
    assert [line for line in body if re.search(r"(?<!\\)[<>|`\[\]]", line)] == []
    assert "\u202e" not in text and "\u2066" not in text and "\n::error::" not in text
    assert "\\u202e" in text and "a\\|b \\<script\\>" in text
    fence = [line for line in text.splitlines() if line.startswith("```")]
    assert fence and all(line.startswith("````") is False for line in fence)


def test_escape_and_the_summary_size_limit(monkeypatch, tmp_path):
    assert gate.escape("a" * 300) == "a" * 197 + "..."
    assert gate.escape("x|y\u202e`") == "x\\|y\\\\u202e\\`"
    report, _ = GENERATOR.run(CASES/"pass-equal", tmp_path)
    figures = {}
    full = gate.summary(report, figures)
    assert "Candidate claim set:" in full
    monkeypatch.setattr(gate, "SUMMARY_LIMIT", len(full.encode()) - 1)
    cut = gate.summary(report, figures)
    assert "Candidate claim set:" not in cut and "left out to keep this summary under 900 KiB" in cut


def test_a_claim_set_with_a_backtick_run_gets_a_longer_fence(tmp_path):
    report, _ = GENERATOR.run(CASES/"pass-equal", tmp_path)
    report["candidate"]["claim_set"] = "pass ```` rate"
    text = gate.summary(report, {})
    assert "`````text\npass ```` rate\n`````" in text


def test_human_output_says_the_verdict_reasons_and_trust(tmp_path, capsys):
    case = CASES/"unknown-cost-allowed"
    with GENERATOR.vector_roots(case):
        code = cli.main(["gate", str(case/"candidate.tallylock.json"), "--baseline", str(case/"baseline.tallylock.json"),
                         "--candidate-commit", GENERATOR.CAND_HEAD, "--baseline-commit", GENERATOR.BASE_HEAD,
                         "--allow-unknown", "cost", "--context", str(case/"context.json"), "--rule", "exact",
                         "--human"])
    lines = capsys.readouterr().out.splitlines()
    assert code == 0 and lines[0] == "TallyLock release check: passed."
    assert lines[1].startswith("pass rate: not worse; candidate ")
    assert any(line.startswith("cost per finished task: unknown; candidate 0.001500, worst 0.001500; baseline at least")
               for line in lines)
    assert any(line.startswith("Warning (claim_unknown): The cost per finished task could not be compared") for line in lines)
    assert lines[-1] == "Exit code 0: passed."
    assert "It used only the runs recorded in these files." in " ".join(lines)


@pytest.mark.parametrize("extra", [
    [], ["--baseline-commit", "XYZ"], ["--allow-unknown", "speed"], ["--anchor", "x.json"],
    ["--earlier-plans", "x.json"], ["--name", "Bad Name"], ["--no-baseline", "first"],
    ["--baseline", "b.json", "--releases", "r.json"]])
def test_gate_arguments_are_refused_with_exit_two(extra, tmp_path, capsys):
    case = CASES/"pass-equal"
    code = cli.main(["gate", str(case/"candidate.tallylock.json"), *extra, "--json"])
    report = json.loads(capsys.readouterr().out)
    assert code == 2 and report["code"] == 2


def test_a_missing_candidate_file_is_exit_five(tmp_path, capsys):
    code = cli.main(["gate", str(tmp_path/"missing.json"), "--no-baseline", "not_requested", "--json"])
    assert code == 5 and json.loads(capsys.readouterr().out)["code"] == 5


@pytest.mark.parametrize("bad", [[{"tag": "v1", "draft": False}], [{"tag": "v1 <x>", "draft": False, "prerelease": False,
                                                                       "ancestor": True, "has_asset": False}]])
def test_a_release_list_outside_the_closed_shape_is_refused(bad, tmp_path, capsys):
    case = CASES/"no-baseline-first-adoption"
    (tmp_path/"releases.json").write_text(json.dumps(bad))
    code = cli.main(["gate", str(case/"candidate.tallylock.json"), "--releases", str(tmp_path/"releases.json"), "--json"])
    assert code == 2 and json.loads(capsys.readouterr().out)["code"] == 2


def test_a_context_with_an_unknown_key_is_refused(tmp_path, capsys):
    case = CASES/"pass-equal"
    (tmp_path/"context.json").write_text(json.dumps({"repository": "a/b", "secret": "x"}))
    code = cli.main(["gate", str(case/"candidate.tallylock.json"), "--no-baseline", "not_requested", "--context",
                     str(tmp_path/"context.json"), "--json"])
    assert code == 2 and json.loads(capsys.readouterr().out)["code"] == 2


def test_a_record_only_run_never_compares_and_needs_no_baseline(tmp_path):
    report, _ = GENERATOR.run(CASES/"record-only-dirty", tmp_path)
    assert report["verdict"] == "recorded" and report["code"] == 0 and report["compare"] is None
    assert report["trust"][0].startswith("This check did not compare claims")


def test_a_plan_head_that_is_not_a_commit_id_is_never_shown(tmp_path, capsys):
    case = CASES/"summary-hostile-head"
    report, summary = GENERATOR.run(case, tmp_path)
    assert report["candidate"]["head"] is None
    assert [item["code"] for item in report["reasons"]] == ["candidate_wrong_commit"]
    assert "(not a commit ID)" in report["reasons"][0]["detail"]
    text = summary.decode("utf-8")
    assert "Candidate: plan " in text and "at commit (not a commit ID)" in text
    for bad in ("<b>", "\x1b", "\u202e", "](http"):
        assert bad not in text
    with GENERATOR.vector_roots(case):
        cli.main(["gate", str(case/"candidate.tallylock.json"), "--baseline", str(case/"baseline.tallylock.json"),
                  "--candidate-commit", GENERATOR.CAND_HEAD, "--baseline-commit", GENERATOR.BASE_HEAD, "--human"])
    out = capsys.readouterr().out
    assert "at commit (not a commit ID)" in out
    for bad in ("<b>", "\x1b", "\u202e"):
        assert bad not in out


def test_a_forked_same_plan_baseline_is_not_valid(tmp_path):
    for name in ("same-plan-forked", "same-plan-forked-replay"):
        (tmp_path/name).mkdir()
        report, _ = GENERATOR.run(CASES/name, tmp_path/name)
        assert [item["code"] for item in report["reasons"]] == ["baseline_not_valid"]
        assert report["reasons"][0]["detail"].startswith("The baseline's ledger is not an earlier copy")
        assert report["compare"] is None and "compared with its own" not in json.dumps(report)


@pytest.mark.parametrize("name, sentence", [
    ("pass-equal", "The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and "
                   "that it names that release's commit as its plan head."),
    ("baseline-wrong-commit", "The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is "
                              "intact, but it does not name that release's commit as its plan head, so this check "
                              "blocked."),
    ("baseline-tampered", "The baseline is the receipt attached to release v1.3.0. It did not pass its own check, so "
                          "this check blocked and compared nothing with it."),
    ("same-plan-forked", "The baseline is the receipt attached to release v1.3.0. It did not pass its own check")])
def test_trust_sentence_three_says_only_what_passed(name, sentence, tmp_path):
    report, _ = GENERATOR.run(CASES/name, tmp_path)
    assert report["trust"][2].startswith(sentence)


def test_a_required_immutable_baseline_blocks_unless_declared_true(tmp_path):
    report, summary = GENERATOR.run(CASES/"baseline-mutable-unstated-required", tmp_path)
    assert [(item["code"], item["severity"]) for item in report["reasons"]] == [("baseline_mutable", "block")]
    assert report["reasons"][0]["detail"].startswith("The baseline release was not shown to be immutable")
    text = summary.decode("utf-8")
    assert "immutability not stated" in text and "Blocked: `baseline_mutable`" in text
    case = CASES/"baseline-mutable-unstated-required"
    with GENERATOR.vector_roots(case):
        from tallylock import receipt
        options = gate.Options(candidate_commit=GENERATOR.CAND_HEAD, baseline_commit=GENERATOR.BASE_HEAD,
                               baseline="file", rule="exact")
        loose = gate.evaluate(receipt._read(case/"candidate.tallylock.json"), options,
                              baseline=receipt._read(case/"baseline.tallylock.json"),
                              context={"baseline_tag": "v1.3.0"})
    assert loose["reasons"] == [] and loose["verdict"] == "pass"
