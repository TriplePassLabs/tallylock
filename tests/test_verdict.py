"""What a person reads first after `tallylock verify FILE`: one sentence for the whole answer, then the numbers."""
import base64
import json
from pathlib import Path
import re

import pytest

from tallylock import cli, ledger, receipt, render, rfc3161
from test_ledger import FakeGit
from test_receipt import GENERATOR, SAMPLE, VECTORS, _load_generator


ROOT = Path(__file__).resolve().parents[1]
SHARED = json.loads((VECTORS/"display"/"verdict.json").read_text(encoding="utf-8"))
SENTENCES, RECEIPTS = SHARED["sentences"], SHARED["receipts"]


def verify(capsys, path, *options):
    """The exit code and the lines for a person."""
    code = cli.main(["verify", str(path), "--human", *options])
    return code, capsys.readouterr().out.splitlines()


def vector(name):
    return VECTORS/name/"receipt.tallylock.json"


def test_the_shared_file_is_what_the_code_says():
    assert _load_generator("make_verdict_vectors").generate() == (VECTORS/"display"/"verdict.json").read_text(encoding="utf-8")
    assert set(RECEIPTS.values()) == set(SENTENCES) - {"export"}  # That one needs --reimport.


@pytest.mark.parametrize("key,name", [
    ("good", "receipt-file/valid-full-plan"), ("no_claim", "receipt-file/claim-null"),
    ("claim", "receipt-file/claim-mismatch"), ("claim", "receipt-file/proofs-time-damaged-token-and-changed-claim"),
    ("not_a_claim", "receipt-file/claim-not-a-claim-line"), ("import", "claims/import-i5-aggregate"),
    ("timestamp", "receipt-file/proofs-time-malformed-beside-a-good-token"),
    ("timestamp", "receipt-file/proofs-time-broken-signature-only"),
    ("timestamp", "receipt-file/proofs-ots-unreadable"), ("timestamp", "receipt-file/proofs-ots-moved-to-another-head"),
    ("good", "receipt-file/proofs-time-untrusted-beside-a-good-token"),
    ("unchecked", "receipt-file/budget-ots-bytes-exceeded")])
def test_the_first_line_is_the_answer(monkeypatch, capsys, key, name):
    if (roots := GENERATOR.roots_of(VECTORS/name)) is not None:
        monkeypatch.setattr(rfc3161, "trusted_roots", lambda: tuple(roots))
    code, lines = verify(capsys, vector(name))
    assert RECEIPTS[name] == key and lines[0] == SENTENCES[key]
    assert code == json.loads((VECTORS/name/"expected.json").read_text())["proofs"]["code"]
    assert not any(line.startswith("Exit 3 because") for line in lines)


def test_case_results_that_do_not_follow_from_the_export_open_the_answer(capsys):
    code, lines = verify(capsys, vector("claims/reimport-cases-jsonl-differs"), "--reimport")
    assert (code, lines[0]) == (2, SENTENCES["export"])
    # Numbers that do not follow from the export are not repeated.
    assert lines[1] == "1 run, 1 completed, 0 failed." and not any(line.startswith("Pass rate") for line in lines)


WHOSE = f" {SHARED['label']}"


@pytest.mark.parametrize("name,before", [
    ("receipt-file/valid-full-plan", "3 runs, 2 completed, 1 failed. "),
    ("receipt-file/claim-mismatch", "A timestamp in this file does not check out: "),
    ("claims/valid-set-of-three", "Human intervention rate ")])
def test_the_label_stands_right_after_the_numbers_and_says_whose_words_it_is(capsys, name, before):
    """It was the last of fifteen lines, so a reader took the whole file for sealed. One letter of the label was changed, and nothing said so."""
    label = json.loads(vector(name).read_bytes())["label"]
    _, lines = verify(capsys, vector(name))
    [place] = [number for number, line in enumerate(lines) if line.startswith("Label supplied by the file")]
    assert lines[place] == f"Label supplied by the file, not checked: {label['title']!r} from {label['submitted_by']!r}.{WHOSE}"
    assert lines[place - 1].startswith(before) and lines[place + 1].startswith("Plan ")


def test_what_the_line_about_the_label_says_is_so(tmp_path, capsys):
    path = tmp_path/"other.json"
    doc = json.loads(vector("receipt-file/valid-full-plan").read_bytes())
    path.write_text(json.dumps({**doc, "label": {**doc["label"], "title": "Another title"}}))
    code, lines = verify(capsys, path)
    assert (code, lines[0]) == (0, SENTENCES["good"]) and lines[2].startswith("Label supplied by the file, not checked: 'Another title' from ")


NOT_FINISHED = SHARED["bitcoin_not_finished"]


def test_the_shared_words_for_the_label_and_a_fresh_proof():
    assert SHARED["label"] == "Title and submitter are the words of whoever made the file, and a change in them would not show here."
    assert SHARED["label_signed"] == "Title and submitter are the words of whoever made the file."
    assert NOT_FINISHED == "The Bitcoin proof for the newest run is not finished yet. That is normal for some hours after a run."


@pytest.mark.parametrize("name,key", [("claim-null", "no_claim"), ("proofs-ots-pending-on-head-m", "good")])
def test_a_fresh_bitcoin_proof_does_not_look_like_a_failed_one(monkeypatch, tmp_path, capsys, name, key):
    monkeypatch.setattr("tallylock.headers.observe", lambda *a, **k: pytest.fail("nothing to ask for"))
    path = tmp_path/"young.json"
    path.write_bytes(GENERATOR.materialize(VECTORS/"receipt-file"/name))
    code, lines = verify(capsys, path, "--online")
    assert (code, lines[:2]) == (3, [SENTENCES[key], NOT_FINISHED])
    assert lines[-1].startswith("Exit 3 because: the Bitcoin check you asked for did not confirm attempt ")
    # Nobody asked for it here.
    assert NOT_FINISHED not in verify(capsys, path)[1]


@pytest.mark.parametrize("state,said", [("pending", True), ("insufficient_confirmations", True), ("insufficient_chain", False),
                                        ("anchored", False)])
def test_when_the_newest_bitcoin_proof_is_not_finished(state, said):
    heads = [{"seq": 4, "state": "anchored"}, {"seq": 5, "state": state}]
    row = {"checked_against": "online", "heads": heads}
    assert render._not_finished(row, 5) == ([NOT_FINISHED] if said else [])
    # Without a check, without a proof for the newest run, and after a check that could not be made.
    for other in ({**row, "checked_against": None}, {**row, "heads": heads[:1]}, {**row, "heads": []}):
        assert render._not_finished(other, 5) == []
    assert render._not_finished({**row, "heads": [{"seq": 4, "state": "pending"}, {"seq": 5, "state": "anchored"}]}, 5) == []


@pytest.mark.parametrize("name", ["receipt-file/claim-mismatch", "receipt-file/proofs-ots-unreadable"])
def test_nothing_that_is_wrong_is_called_normal(monkeypatch, capsys, name):
    monkeypatch.setattr("tallylock.headers.observe", lambda *a, **k: pytest.fail("nothing to ask for"))
    code, lines = verify(capsys, vector(name), "--online")
    assert code in (2, 3) and lines[0] == SENTENCES[RECEIPTS[name]] and NOT_FINISHED not in lines


def refused():
    """One case for each reason why a file is broken or cannot be checked."""
    found = {}
    for path in sorted((VECTORS/"receipt-file").glob("*/expected.json")):
        expected = json.loads(path.read_text())
        if expected["integrity"] != "intact":
            found.setdefault(expected["reason"], (path.parent, expected["integrity"]))
    return [(reason, *item) for reason, item in found.items()]


@pytest.mark.parametrize("reason,case,integrity", refused(), ids=lambda value: value if isinstance(value, str) else value.name)
def test_a_refused_file_gets_one_plain_sentence_then_the_code_and_the_place(tmp_path, capsys, reason, case, integrity):
    path = tmp_path/"receipt.json"
    path.write_bytes(GENERATOR.materialize(case))
    report = receipt.verify_file(path)
    code, lines = verify(capsys, path)
    opening = {"broken": "This receipt is broken: ", "unsupported": "This version of TallyLock cannot check this file: "}[integrity]
    place = ", ".join(part for part in (f"attempt {report['seq']}" if report["seq"] else None, report["field"]) if part)
    assert lines == [f"{opening}{SHARED[integrity][reason]} ({reason}{' at ' + place if place else ''}).",
                     f"Detail: {report['message']}"]
    assert code == report["code"] == (2 if integrity == "broken" else 4)


def test_every_reason_has_its_sentence():
    assert {reason for reason, _, _ in refused()} == {*SHARED["broken"], *SHARED["unsupported"]}


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path/"repo"
    root.mkdir()
    monkeypatch.setattr(cli, "_repo", lambda: root)
    monkeypatch.setattr(ledger, "_git", FakeGit())
    return root


def exported(capsys, tmp_path, script, repeat):
    """A receipt file of that many runs, and what tallylock score says about them."""
    cli.main(["run", "--no-anchor", "--no-tsa", "--repeat", str(repeat), "--json", "--", "python3", "-c", script, "{seed}"])
    capsys.readouterr()
    assert cli.main(["score", "--human"]) in (0, 3)
    score = capsys.readouterr().out.splitlines()
    plan_id, = ledger.list_plans(cli._repo())
    path = tmp_path/"plan.json"
    assert cli.main(["export", plan_id, "--format", "receipt", "--out", str(path)]) == 0
    capsys.readouterr()
    return path, score


FAILS_ONCE = "import sys; seed = int(sys.argv[1]); print(f'tallylock: score=0.{seed}'); sys.exit(seed == 2)"


def test_the_numbers_are_those_of_tallylock_score(repo, tmp_path, capsys):
    path, score = exported(capsys, tmp_path, FAILS_ONCE, 4)
    code, lines = verify(capsys, path)
    assert (code, lines[0]) == (0, SENTENCES["good"])
    assert lines[1] == f"4 runs, 3 completed, 1 failed. {score[1]}" and score[0].endswith(": 4 runs, 3 completed, 1 failed.")
    assert re.fullmatch(r"Best 0\.400\. Real score 0\.267 ± [0-9.]+\. The range comes from only .+", score[1])


def test_runs_without_a_score_are_said_to_have_none(repo, tmp_path, capsys):
    path, _ = exported(capsys, tmp_path, "print('no score here')", 2)
    assert verify(capsys, path)[1][1] == "2 runs, 2 completed, 0 failed. No finished run has a score."


def test_a_wrong_claim_is_put_next_to_what_the_runs_give(capsys):
    doc = json.loads(vector("receipt-file/claim-mismatch").read_text())
    report = receipt.verify_bytes(vector("receipt-file/claim-mismatch").read_bytes())
    wrong, = report["claim"]["reasons"]
    _, lines = verify(capsys, vector("receipt-file/claim-mismatch"))
    assert lines[1].startswith("The runs in this file give: 3 runs, 2 completed, 1 failed. Best 0.742. Real score ")
    assert lines[2] == f"The claim says instead: {wrong['field']} {wrong['claimed']}, not {wrong['actual']}."
    assert wrong["claimed"] in doc["claim"]


@pytest.mark.parametrize("name", ["claims/valid-set-of-two", "claims/claim-pass-rate-mean", "claims/valid-twenty-attempts"])
def test_a_plan_with_a_lock_gives_the_numbers_of_its_claims(capsys, name):
    _, state = receipt.verify_state(vector(name).read_bytes())
    doc, info = state["doc"], state["manifest"]["metadata"]["tallylock_plan"]
    from tallylock import claims
    data = claims.Attempts(info["lock"], state["entries"], state["import"]["case_results"])
    tail = data.tail(doc["plan_id"], info["plan_number"], 1, "0" * 64)
    # Each claim of the set that tallylock score prints, up to the runs and the plan it belongs to.
    texts = [segment.partition(f"; {tail['runs']} runs, ")[0] for segment in claims.claim_set(data, tail).split(claims.SEPARATOR)]
    _, lines = verify(capsys, vector(name))
    assert lines[2].startswith(f"P{texts[0][1:]}; {info['lock']['set']['case_count']} cases.")
    assert lines[3:2 + len(texts)] == [f"{text[0].upper()}{text[1:]}." for text in texts[1:]]
    wrong = RECEIPTS[name] == "claim"
    assert lines[1].startswith("The runs in this file give: ") == wrong
    assert any(line.startswith("The claim says instead about the pass rate: mean ") for line in lines) == wrong


def test_a_wrong_claim_is_still_named_when_a_timestamp_problem_opens_the_answer(tmp_path, capsys):
    doc = json.loads(vector("receipt-file/claim-mismatch").read_text())
    doc["heads"] = [{"seq": 3, "ots": base64.b64encode(b"not a proof").decode(), "tsr": []}]
    path = tmp_path/"both.json"
    path.write_text(json.dumps(doc))
    code, lines = verify(capsys, path)
    assert (code, lines[0]) == (2, SENTENCES["timestamp"])
    assert any(line.startswith("The claim says instead: ") for line in lines)
    assert any(line.startswith("Timestamps: the OpenTimestamps proof on head 3 could not be checked") for line in lines)
    doc["claim"] = "99% of all cases passed"
    path.write_text(json.dumps(doc))
    assert "Claim: not a TallyLock claim line." in verify(capsys, path)[1]


def test_a_changed_byte_that_cannot_be_seen_is_not_called_checked(tmp_path, capsys):
    """The stranger's case: a pending OpenTimestamps proof with another byte in it still looks like a proof."""
    doc = json.loads(vector("receipt-file/proofs-ots-pending-on-head-m").read_text())
    proof = bytearray(base64.b64decode(doc["heads"][0]["ots"]))
    proof[70] ^= 1
    doc["heads"][0]["ots"] = base64.b64encode(proof).decode()
    path = tmp_path/"changed.json"
    path.write_text(json.dumps(doc))
    code, lines = verify(capsys, path)
    row = next(line for line in lines if line.startswith("Bitcoin: "))
    assert code == 0 and row == ("Bitcoin: The OpenTimestamps proof in this file was not checked, and a change in it would not "
                                 "show here. No Bitcoin block holds the proof of attempt 3 yet. Later, run tallylock refresh in "
                                 "the repository of the runs, export the file again, and verify it with --online.")
    row = next(line for line in verify(capsys, SAMPLE)[1] if line.startswith("Bitcoin: "))
    assert row == ("Bitcoin: The OpenTimestamps proofs in this file were not checked, and a change in them would not show here. "
                   "--online or --chain-cache FILE checks them.")


def test_the_json_report_has_the_keys_it_had(capsys):
    assert cli.main(["verify", str(SAMPLE), "--json"]) == 0
    assert set(json.loads(capsys.readouterr().out)) == {
        "format", "code", "integrity", "reason", "stage", "seq", "field", "message", "plan_id", "attempts_in_file", "max_attempts",
        "completeness", "consistency", "recovered", "claim", "committed", "label", "artifacts", "time", "bitcoin", "import",
        "identical_case_results", "trust"}


def test_the_documented_output_is_the_real_one(capsys):
    text = (ROOT/"docs"/"RECEIPT_FILES.md").read_text(encoding="utf-8")
    shown = re.search(r"```text\n(.*?)```", text, re.DOTALL)[1].splitlines()
    assert shown == verify(capsys, SAMPLE)[1]


NO_RECEIPT = json.loads((VECTORS/"display"/"no-receipt.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", NO_RECEIPT["files"], ids=lambda case: case["name"])
def test_which_broken_file_is_a_receipt_file_at_all(tmp_path, capsys, case):
    """The page reads the same files."""
    path = tmp_path/"file.json"
    path.write_bytes(case["text"].encode("utf-8"))
    code, lines = verify(capsys, path)
    said = lines[0].startswith("This receipt is broken: ")
    assert (code, receipt.recognized(path.read_bytes()), said) == (2, case["receipt_file"], case["receipt_file"])
    if not said:
        assert re.fullmatch(rf"{NO_RECEIPT['sentence']} \(malformed.*\)\. {re.escape(NO_RECEIPT['writes_one'])}", lines[0])
