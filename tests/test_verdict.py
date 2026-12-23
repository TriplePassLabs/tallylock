"""What a person reads first after `tallylock verify FILE`: one sentence for the whole answer, what it rests on, the numbers."""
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
SENTENCES, RECEIPTS, ONLINE = SHARED["sentences"], SHARED["receipts"], SHARED["receipts_online"]
ORDER = ("first", "time", "block", "left_out", "limits", "claim")


def verify(capsys, path, *options):
    """The exit code and the lines for a person."""
    code = cli.main(["verify", str(path), "--human", *options])
    return code, capsys.readouterr().out.splitlines()


def vector(name):
    return VECTORS/name/"receipt.tallylock.json"


def opening(shared):
    """The lines that open the check of a receipt: one sentence when something is wrong, else what the shared file has."""
    if shared["says"] in SENTENCES:
        return [SENTENCES[shared["says"]]]
    return [shared[name] for name in ORDER if name in shared]


def test_the_shared_file_is_what_the_code_says():
    assert _load_generator("make_verdict_vectors").generate() == (VECTORS/"display"/"verdict.json").read_text(encoding="utf-8")
    assert {item["says"] for item in RECEIPTS.values()} == {"good", "no_claim", *SENTENCES} - {"export"}  # That one needs --reimport.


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
    said = opening(RECEIPTS[name])
    assert RECEIPTS[name]["says"] == key and lines[:len(said)] == said
    assert code == json.loads((VECTORS/name/"expected.json").read_text())["proofs"]["code"]
    assert not any(line.startswith("Exit 3 because") for line in lines)


def signed(seq, time="2026-11-08T04:16:21Z"):
    return {"seq": seq, "time": time, "signer": "www.freetsa.org"}


def block(seq, time=1794182399):
    return {"seq": seq, "height": 975020, "time": time}


LEFT_OUT = "This record has room for 100 runs, and 5 are in this file. Later runs may have been left out."
LIMITS = "This file does not show who ran this, what really ran, or how many other tries there were."
WORD = "Signed at 2026-11-08 04:16 UTC by www.freetsa.org. The date is that service's word."
REWRITTEN = "A file that somebody rewrote from start to end would look the same."
LATER = "If somebody rewrote what came later, it would look the same."
MATCHES = "The claim in this file matches its runs."


@pytest.mark.parametrize("runs,allowed,claim,token,anchor,said", [
    # A checked time on the newest run: from a signature, with a Bitcoin block of the same or a later day, or from a block alone.
    (5, 100, "match", signed(5), None, ["These 5 runs have not changed since 8 November 2026.", WORD, LEFT_OUT, MATCHES]),
    (5, 5, "no_claim", signed(5), None, ["All 5 runs of this record are here, and they have not changed since 8 November 2026.",
                                         WORD, "This file makes no claim."]),
    (5, 100, "match", signed(5), block(5), ["These 5 runs have not changed since 8 November 2026.", WORD,
                                            "A Bitcoin block of 8 November 2026 holds a hash of these runs too.", LEFT_OUT, MATCHES]),
    (5, 5, "match", signed(5), block(5, 1794182400), [
        "All 5 runs of this record are here, and they have not changed since 8 November 2026.", WORD,
        "A Bitcoin block of 9 November 2026 holds a hash of these runs too.", MATCHES]),
    (5, 100, "match", None, block(5, 1794182400), [
        "These 5 runs have not changed since 9 November 2026.",
        "The date is that of Bitcoin block 975020, which holds a hash of these runs.", LEFT_OUT, MATCHES]),
    # The block of an older run says nothing about the newest one, and a signature of an older run gives way to a newer block.
    (5, 100, "match", signed(5), block(4), ["These 5 runs have not changed since 8 November 2026.", WORD, LEFT_OUT, MATCHES]),
    (5, 5, "match", signed(4), block(5, 1794182400), [
        "All 5 runs of this record are here, and they have not changed since 9 November 2026.",
        "The date is that of Bitcoin block 975020, which holds a hash of these runs.", MATCHES]),
    # No checked time at all.
    (5, 100, "match", None, None, ["5 runs that fit together, but with no checked time.", REWRITTEN, LEFT_OUT, MATCHES]),
    (5, 5, "no_claim", None, None, ["All 5 runs of this record are here, but with no checked time.", REWRITTEN,
                                    "This file makes no claim."]),
    # Only an older run has one: the newest of them counts, and of the same run the signature.
    (5, 100, "match", signed(3), None, ["5 runs that fit together, but the newest has no checked time.",
                                        f"The first 3 runs have not changed since 8 November 2026. {LATER}", LEFT_OUT, MATCHES]),
    (5, 5, "match", None, block(1, 1794182400), ["All 5 runs of this record are here, but the newest has no checked time.",
                                                 f"The first run has not changed since 9 November 2026. {LATER}", MATCHES]),
    (5, 5, "match", signed(2), block(4, 1794182400), [
        "All 5 runs of this record are here, but the newest has no checked time.",
        f"The first 4 runs have not changed since 9 November 2026. {LATER}", MATCHES]),
    (5, 5, "match", signed(4), block(2, 1794182400), [
        "All 5 runs of this record are here, but the newest has no checked time.",
        f"The first 4 runs have not changed since 8 November 2026. {LATER}", MATCHES]),
    (5, 5, "match", signed(3), block(3, 1794182400), [
        "All 5 runs of this record are here, but the newest has no checked time.",
        f"The first 3 runs have not changed since 8 November 2026. {LATER}", MATCHES]),
    # One run.
    (1, 100, "match", signed(1), block(1), [
        "This run has not changed since 8 November 2026.", WORD, "A Bitcoin block of 8 November 2026 holds a hash of this run too.",
        "This record has room for 100 runs, and 1 is in this file. Later runs may have been left out.", "The claim in this file matches its run."]),
    (1, 1, "match", signed(1), None, ["The one run of this record is here, and it has not changed since 8 November 2026.", WORD,
                                      "The claim in this file matches its run."]),
    (1, 1, "no_claim", None, block(1), ["The one run of this record is here, and it has not changed since 8 November 2026.",
                                        "The date is that of Bitcoin block 975020, which holds a hash of this run.",
                                        "This file makes no claim."]),
    (1, 2, "no_claim", None, None, ["1 run whose parts fit together, but with no checked time.", REWRITTEN,
                                    "This record has room for 2 runs, and 1 is in this file. Later runs may have been left out.",
                                    "This file makes no claim."]),
    (1, 1, "no_claim", None, None, ["The one run of this record is here, but with no checked time.", REWRITTEN,
                                    "This file makes no claim."])])
def test_what_opens_the_check_when_nothing_is_wrong(runs, allowed, claim, token, anchor, said):
    # One line is the same for all of them. It stands after what the date rests on and the runs that may have been left out.
    assert list(render._opening(runs, allowed, claim, token, anchor).values()) == [*said[:-1], LIMITS, said[-1]]


def test_the_first_lines_have_one_word_for_one_thing():
    """Somebody with a phone read "this plan allows" and thought of a subscription."""
    said = {name: {item["lines"].get(name) for item in SHARED["examples"]} for name in ORDER}
    assert not any(re.search(r"\b(plan|plans|planned|attempts?)\b", line) for lines in said.values() for line in lines if line)
    assert said["limits"] == {LIMITS}


def test_the_day_is_the_one_in_utc_in_every_month():
    months = "January February March April May June July August September October November December".split()
    for number, month in enumerate(months, 1):
        first = render._opening(5, 5, "match", signed(5, f"2027-{number:02}-0{number % 9 + 1}T23:59:59.5Z"), None)
        assert first["first"].endswith(f" since {number % 9 + 1} {month} 2027.")
        assert first["time"].startswith(f"Signed at 2027-{number:02}-0{number % 9 + 1} 23:59 UTC by ")


def test_the_earliest_signature_of_the_newest_run_with_one_counts():
    def token(seq, time, signer, state="verified"):
        return {"seq": seq, "time": time, "signer": signer, "state": state}
    tokens = [token(4, "2026-11-07T10:00:00Z", "older run"), token(5, "2026-11-08T04:16:22Z", "later"),
              token(5, "2026-11-08T04:16:21.5Z", "earliest"), token(5, "2026-11-08T04:16:21.75Z", "between"),
              token(5, None, None, "rejected")]
    heads = [{"seq": 3, "state": "anchored", "height": 1, "time": 1}, {"seq": 4, "state": "anchored", "height": 2, "time": 2},
             {"seq": 5, "state": "pending", "height": None, "time": None}]
    token_, head = render._checked({"time": {"state": "checked", "seq": 5, "tokens": tokens},
                                    "bitcoin": {"state": "older_head", "seq": 4, "heads": heads}})
    assert (token_["signer"], head["height"]) == ("earliest", 2)
    for states in ("not_checked", "no_proof", "not_verified"):
        assert render._checked({"time": {"state": states, "tokens": tokens[-1:]}, "bitcoin": {"state": "pending", "heads": heads}}) == (None, None)
    assert render._checked({"time": {"state": "not_checked"}, "bitcoin": {"state": "not_checked"}}) == (None, None)


def shown(name, **options):
    """What a person sees for a case of the vectors, with the test roots of its folder."""
    case = VECTORS/name
    report, state = receipt.verify_state(GENERATOR.materialize(case), check_proofs=True, roots=GENERATOR.roots_of(case), **options)
    return report, render.human(report, {"figures": receipt.figures(state)}).splitlines()


SAME = [name for name, item in RECEIPTS.items() if "/proofs-" in name or "/valid-" in name or "/claim-" in name]


def test_every_kind_of_receipt_opens_as_the_shared_file_says():
    kinds = {}
    for name in SAME:
        report, lines = shown(name)
        said = opening(RECEIPTS[name])
        assert lines[:len(said)] == said, name
        kinds[RECEIPTS[name]["says"], report["time"]["state"], report["attempts_in_file"] < report["max_attempts"]] = name
        # The line about the signature names the timestamp that the row about the time names.
        if report["time"]["state"] == "checked" and "time" in RECEIPTS[name]:
            row = next(line for line in lines if line.startswith("Time (RFC 3161): "))
            at, by = re.fullmatch(r"Signed at (\S+ \S+) UTC by (.+)\. The date is that service's word\.", said[1]).groups()
            assert re.search(rf" signed at {at.replace(' ', 'T')}:\S+Z by {re.escape(by)}\.$", row), name
    assert {("good", state, less) for state in ("checked", "no_proof") for less in (True, False)} < set(kinds)
    assert ("good", "older_head", False) in kinds and ("no_claim", "not_verified", False) in kinds


@pytest.mark.parametrize("name", sorted(ONLINE))
def test_what_an_online_check_adds(name):
    case = VECTORS/name
    report, lines = shown(name, online=True, observe_options=GENERATOR.recorded(case))
    said = opening(ONLINE[name])
    if NOT_FINISHED in lines:
        said.insert(2, NOT_FINISHED)
    assert lines[:len(said)] == said
    if report["bitcoin"]["state"] == "anchored":
        assert " holds a hash of these runs" in lines[1] + lines[2]
    elif ONLINE[name]["says"] == "good":
        assert not any(" holds a hash of " in line for line in lines)


def test_runs_that_were_cut_off_are_said_to_be_missing(tmp_path, capsys):
    """The last two runs, the worst ones, were cut from a receipt, and the check still opened with good news."""
    doc = json.loads(SAMPLE.read_bytes())
    path = tmp_path/"cut.json"
    for name in ("ledger", "attempts"):
        doc[name] = doc[name][:3]
    path.write_text(json.dumps(doc))
    code, lines = verify(capsys, path)
    assert (code, lines[0]) == (2, "This file is damaged or not complete: a timestamp entry is not in the right form, or it belongs "
                                   "to a run that is not in the file (head_invalid at heads[4]).")
    path.write_text(json.dumps({**doc, "heads": doc["heads"][:3], "claim": None}))
    assert verify(capsys, path) == (0, [
        "These 3 runs have not changed since 8 November 2026.",
        "Signed at 2026-11-08 04:14 UTC by www.freetsa.org. The date is that service's word.",
        "This record has room for 100 runs, and 3 are in this file. Later runs may have been left out.", LIMITS,
        "This file makes no claim.", *lines_after(verify(capsys, path)[1], 5)])


def lines_after(lines, number):
    assert lines[number].startswith("3 runs, 3 completed, 0 failed.")
    return lines[number:]


def test_what_the_first_lines_say_is_not_said_again(tmp_path, capsys):
    whole, few = receipt.completeness(3, 3), receipt.completeness(5, 100)
    for path in (vector("receipt-file/valid-full-plan"), SAMPLE):
        _, lines = verify(capsys, path)
        assert not {whole, few, receipt.CONSISTENT} & set(lines)
        assert [line for line in lines if "other tries" in line or "other records" in line] == [LIMITS]
    # Where the first line names something wrong, both are still there.
    _, lines = verify(capsys, vector("receipt-file/claim-mismatch"))
    assert whole in lines and receipt.CONSISTENT in lines
    doc = json.loads(SAMPLE.read_bytes())
    path = tmp_path/"other.json"
    path.write_text(json.dumps({**doc, "claim": doc["claim"].replace("0.260 best", "0.261 best")}))
    assert few in verify(capsys, path)[1]


def test_a_reader_is_told_which_record_of_its_folder_this_is(capsys):
    number = "is number {} in the folder that it comes from, and a new folder starts at 1.".format
    assert f"This record {number(3)}" in verify(capsys, SAMPLE)[1]
    assert f"This record {number(1)}" in verify(capsys, vector("receipt-file/valid-full-plan"))[1]
    # Where something is wrong no first line says it, so this one does.
    _, lines = verify(capsys, vector("receipt-file/claim-mismatch"))
    assert f"This file does not show how many other records were made. This one {number(1)}" in lines and LIMITS not in lines
    assert receipt.verify_file(SAMPLE)["claim"]["note"] == receipt.PLANS_NOTE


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


def test_the_claim_has_a_row_of_its_own_only_where_no_first_line_tells_of_it():
    rows = {name: [line for line in shown(f"receipt-file/{name}")[1] if line.startswith("Claim: ")] for name in (
        "claim-not-a-claim-line", "claim-null", "valid-full-plan", "claim-mismatch", "proofs-ots-unreadable")}
    assert rows == {"claim-not-a-claim-line": [], "claim-null": [], "valid-full-plan": [], "claim-mismatch": [],
                    "proofs-ots-unreadable": ["Claim: receipt fields match."]}


def test_what_the_line_about_the_label_says_is_so(tmp_path, capsys):
    path = tmp_path/"other.json"
    doc = json.loads(vector("receipt-file/valid-full-plan").read_bytes())
    path.write_text(json.dumps({**doc, "label": {**doc["label"], "title": "Another title"}}))
    code, lines = verify(capsys, path)
    said = opening(RECEIPTS["receipt-file/valid-full-plan"])
    assert (code, lines[:len(said)]) == (0, said)
    assert lines[len(said) + 1].startswith("Label supplied by the file, not checked: 'Another title' from ")


NOT_FINISHED = SHARED["bitcoin_not_finished"]


def test_the_shared_words_for_the_label_and_a_fresh_proof():
    assert SHARED["label"] == "Title and submitter are the words of whoever made the file, and a change in them would not show here."
    assert SHARED["label_signed"] == "Title and submitter are the words of whoever made the file."
    assert NOT_FINISHED == "The Bitcoin proof for the newest run is not finished yet. That is normal for some hours after a run."


@pytest.mark.parametrize("name", ["claim-null", "proofs-ots-pending-on-head-m"])
def test_a_fresh_bitcoin_proof_does_not_look_like_a_failed_one(monkeypatch, tmp_path, capsys, name):
    monkeypatch.setattr("tallylock.headers.observe", lambda *a, **k: pytest.fail("nothing to ask for"))
    path = tmp_path/"young.json"
    path.write_bytes(GENERATOR.materialize(VECTORS/"receipt-file"/name))
    code, lines = verify(capsys, path, "--online")
    first, time, *others = opening(RECEIPTS[f"receipt-file/{name}"])
    # It stands with the words about the time, before anything else.
    assert (code, lines[:3 + len(others)]) == (3, [first, time, NOT_FINISHED, *others])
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
    assert code in (2, 3) and lines[0] == SENTENCES[RECEIPTS[name]["says"]] and NOT_FINISHED not in lines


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
    said = SHARED[integrity][reason]
    what, why = (said["opening"], said["why"]) if integrity == "broken" else ("This version of TallyLock cannot check this file", said)
    place = ", ".join(part for part in (f"attempt {report['seq']}" if report["seq"] else None, report["field"]) if part)
    assert lines == [f"{what}: {why} ({reason}{' at ' + place if place else ''}).", f"Detail: {report['message']}"]
    assert code == report["code"] == (2 if integrity == "broken" else 4)


CHANGED, DAMAGED = "This file was changed after it was made", "This file is damaged or not complete"


def test_a_changed_file_is_called_changed_and_one_in_a_bad_form_damaged():
    assert {reason: said["opening"] for reason, said in SHARED["broken"].items()} == {
        "malformed": DAMAGED, "head_invalid": DAMAGED, "label_invalid": DAMAGED, "plan_invalid": CHANGED, "duplicated": CHANGED,
        "removed": CHANGED, "reordered": CHANGED, "edited": CHANGED, "too_many": CHANGED, "receipt_invalid": CHANGED,
        "artifact_mismatch": CHANGED}


def in_line(doc):
    line = json.loads(doc["ledger"][0])
    doc["ledger"][0] = json.dumps({**line, "format": "tallylock.ledger.v9"}, sort_keys=True, separators=(",", ":"))


@pytest.mark.parametrize("change,place", [
    (lambda doc: doc.update(format="tallylock.receipt-file.v2"), "malformed at format"),
    (in_line, "malformed at attempt 1, format"),
    (lambda doc: doc.update(json.loads(vector("receipt-file/invalid-binding-attempt-format").read_bytes())),
     "receipt_invalid at attempt 3, tallylock_attempt.format")])
def test_nobody_is_said_to_have_changed_a_file_of_a_later_version(tmp_path, capsys, change, place):
    doc = json.loads(vector("receipt-file/valid-full-plan").read_bytes())
    change(doc)
    path = tmp_path/"later.json"
    path.write_text(json.dumps(doc))
    said = SHARED["other_format"]
    assert (said["opening"], said["why"]) == ("This file is damaged, or a later version of TallyLock made it",
                                              "a format name in it is not one that this version knows")
    code, lines = verify(capsys, path)
    assert (code, lines[0]) == (2, f"{said['opening']}: {said['why']} ({place}).")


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
    assert (code, lines[:5]) == (0, ["4 runs that fit together, but with no checked time.",
                                     "A file that somebody rewrote from start to end would look the same.",
                                     "This record has room for 100 runs, and 4 are in this file. Later runs may have been left out.", LIMITS,
                                     "The claim in this file matches its runs."])
    assert lines[5] == f"4 runs, 3 completed, 1 failed. {score[1]}" and score[0].endswith(": 4 runs, 3 completed, 1 failed.")
    assert re.fullmatch(r"Best 0\.400\. Real score 0\.267 ± [0-9.]+\. The range comes from only .+", score[1])


def test_runs_without_a_score_are_said_to_have_none(repo, tmp_path, capsys):
    path, _ = exported(capsys, tmp_path, "print('no score here')", 2)
    assert verify(capsys, path)[1][5] == "2 runs, 2 completed, 0 failed. No finished run has a score."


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
    said, wrong = opening(RECEIPTS[name]), RECEIPTS[name]["says"] == "claim"
    runs, first, *others = lines[len(said):]
    assert first.startswith(f"P{texts[0][1:]}; {info['lock']['set']['case_count']} cases.")
    assert others[:len(texts) - 1] == [f"{text[0].upper()}{text[1:]}." for text in texts[1:]]
    assert runs.startswith("The runs in this file give: ") == wrong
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


def test_the_docs_have_the_first_lines_as_they_are():
    pages = {name: (ROOT/name).read_text(encoding="utf-8") for name in ("README.md", "docs/QUICKSTART.md", "docs/RECEIPT_FILES.md",
                                                                        "docs/IMPORTS.md", "docs/PROTOCOL.md")}
    for name in ("README.md", "docs/QUICKSTART.md", "docs/RECEIPT_FILES.md"):
        assert render._opening(5, 5, "match", None, None)["first"].startswith(re.search(r'"(All 5 runs [^"]+)"', pages[name])[1] + ", ")
    for runs in (5, 1):
        assert "\n".join(render._opening(runs, 100, "match", None, None).values()) + "\n" in pages["docs/IMPORTS.md"]
    # The protocol has M, N, K, D and H in place of the numbers, the day and the height.
    for allowed, claim, token, anchor in ((100, "match", signed(5), block(5)), (5, "no_claim", signed(5), None), (5, "match", None, block(5)),
                                          (100, "match", None, None), (5, "match", None, None), (100, "match", signed(3), None),
                                          (5, "match", signed(3), None)):
        for line in render._opening(5, allowed, claim, token, anchor).values():
            for text, mark in {"8 November 2026": "D", "975020": "H", r"\b100\b": "N", r"\b5\b": "M", r"\b3\b": "K"}.items():
                line = re.sub(text, mark, line)
            assert f"`{line}`" in pages["docs/PROTOCOL.md"], line


NO_RECEIPT = json.loads((VECTORS/"display"/"no-receipt.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", NO_RECEIPT["files"], ids=lambda case: case["name"])
def test_which_broken_file_is_a_receipt_file_at_all(tmp_path, capsys, case):
    """The page reads the same files."""
    path = tmp_path/"file.json"
    path.write_bytes(case["text"].encode("utf-8"))
    code, lines = verify(capsys, path)
    said = lines[0].startswith("This file is damaged or not complete: ")
    assert (code, receipt.recognized(path.read_bytes()), said) == (2, case["receipt_file"], case["receipt_file"])
    if not said:
        assert re.fullmatch(rf"{NO_RECEIPT['sentence']} \(malformed.*\)\. {re.escape(NO_RECEIPT['writes_one'])}", lines[0])
