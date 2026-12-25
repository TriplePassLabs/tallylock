"""Plans with a lock in the registry and on the Receipts Board (0.3): one claim set, one card, no number of its own."""
import base64
import copy
import functools
from fractions import Fraction
import hashlib
import html
from html.parser import HTMLParser
import json
import random
import re
import shutil

import pytest

from test_board import store
from test_claims import GENERATOR, _load
from test_rfc3161 import Forge
from test_terminal import EVIL, shown
from tallylock import board, boardlock, claims, cli, gatewords, importrow, ledger, noise, receipt, registry, rfc3161, tally
from tallylock.errors import TallyLockError

unpack, LOCKS = _load("make_gate_vectors").unpack, GENERATOR.locks
CASES = [f"case-{number:02d}" for number in range(20)]
META = {"source": "tallylock", "trust": "declared", "title": "Model A on the test", "submitted_by": "alice",
        "links": ["https://example.org/paper"]}
SETUP = {"format": ledger.SETUP_FORMAT, "dataset": {"name": "made-up", "sha256": "dd" * 32},
         "harness": {"name": "eval.py", "version": "1"}, "model": {"name": "Model A"}, "prompt_template_sha256": "ee" * 32,
         "decoding": {"temperature": "0.7", "max_tokens": 100}}
FAILED = {"failed": "import_no_rows", "exports": [b"[]"]}
KILLED = {"unrecorded": True}


def lock_of(cases=CASES, *, cost=None, human=False, **more):
    return GENERATOR.make_lock(case_ids=cases, cost=cost, interventions=human, **more)


def runs(*passed, cases=len(CASES), tag="", **more):
    """One completed run per number: its first cases pass and the rest fail. A run given as a dict stays as it is."""
    return [item if isinstance(item, dict) else
            {"verdict": ["pass"] * item + ["fail"] * (cases - item), "exports": [f'{{"run": "{tag}{seq}"}}'.encode()], **more}
            for seq, item in enumerate(passed, 1)]


def plan(lock, specs, *, number=1, setup=None, title=None, n=None, plans=None):
    """A receipt file of a plan with a lock as export writes it, with the outputs that unpack needs. The title is in its
    command too, so plans with other titles are other plans."""
    manifest = GENERATOR.plan(lock, n or len(specs), argv=["python", "eval.py", "--model", title or "model-a"])
    info = manifest["metadata"]["tallylock_plan"]
    info["plan_number"] = number
    if setup is not None:
        info["setup"] = setup
    doc = GENERATOR.doc(lock, specs, manifest=manifest, outputs=True)
    doc["claim"] = claim_of(doc, plans=plans or number)
    if title is not None:
        doc["label"] = {"title": title, "submitted_by": "alice", "links": []}
    return doc


def claim_of(doc, *, plans=1, upto=None):
    """The claim set of the first upto ledger lines, through the functions that export and score use."""
    state = receipt._inspect(GENERATOR.encode({**doc, "claim": None}))[1]
    info = state["manifest"]["metadata"]["tallylock_plan"]
    entries = state["entries"][:upto]
    data = claims.Attempts(info["lock"], entries, state["import"]["case_results"])
    head = claims.ledger_head(doc["ledger"][len(entries) - 1].encode())
    return claims.claim_set(data, data.tail(doc["plan_id"], info["plan_number"], plans, head))


def repo_of(root, *docs):
    for doc in docs:
        unpack(doc, root)
    return root


def shared(doc):
    """What a published receipt file holds: everything but the outputs."""
    return GENERATOR.encode({**doc, "attempts": [{**item, "outputs": None} for item in doc["attempts"]]})


def put(reg, doc, **more):
    return store(reg, shared(doc), **more)


def built(reg, out, **options):
    result = board.build(reg, out, **options)
    return result, (out/"index.html").read_text(), json.loads((out/"entries.json").read_text())


def reasons(reg):
    report = registry.verify_registry(reg)
    return [item.get("reason") for item in report["entries"]]


FULL = {"cost": "lock_declared", "human": True}


# The registry.

@pytest.mark.parametrize("folder", [False, True])
def test_a_plan_with_a_lock_is_stored_with_the_claim_set_of_its_receipt_file(tmp_path, monkeypatch, capsys, folder):
    doc, other = plan(lock_of(**FULL), runs(12, FAILED, 14)), plan(lock_of(CASES[:9]), runs(3, cases=9), number=2)
    repo, reg = repo_of(tmp_path/"repo", doc, other), tmp_path/"reg"
    entry = registry.add_entry(reg, repo, doc["plan_id"], META, folder=folder)
    monkeypatch.setattr(cli, "_repo", lambda: repo)
    assert cli.main(["score", "--plan", doc["plan_id"], "--json"]) == 0
    score = json.loads(capsys.readouterr().out)
    assert entry["claim"] == score["claim_set"] == receipt.build(repo, doc["plan_id"])[1]["claim"]
    assert entry["claim"].count(" | ") == 2 and "(1 of 2 in repo)" in entry["claim"]
    assert cli.main(["check", entry["claim"], "--json"]) == 0
    report = registry.verify_registry(reg)
    item, = report["entries"]
    assert report["verified"] == 1 and item["kind"] == ("folder" if folder else "receipt")
    assert item["other_plans_not_in_bundle"] is True and item["summary"] == tally.plan_summary(repo, doc["plan_id"])


@pytest.mark.parametrize("folder", [False, True])
@pytest.mark.parametrize("name, words", [
    ("older head", "the claim covers 2 of 3 runs"), ("older head in the last line only", "whole claim set"),
    ("another plan", "the claim names a different plan"), ("another plan in the last line only", "whole claim set"),
    ("pass rate alone", "whole claim set"), ("no pass rate", "whole claim set"), ("the classic line", "whole claim set"),
    ("the classic line in front", "whole claim set"), ("another number", "mean says 0.901, ledger says 0.650"),
    ("another plan count in the last line", "whole claim set"), ("not a claim", "not a TallyLock claim")])
def test_any_other_claim_is_refused_when_added_and_when_verified(tmp_path, folder, name, words):
    """registry add refuses it, and so does verify after someone wrote it into entry.json and the receipt file."""
    doc, second = plan(lock_of(**FULL), runs(12, FAILED, 14)), plan(lock_of(**FULL), runs(12, 13, 14, tag="b"), number=2)
    repo, reg = repo_of(tmp_path/"repo", doc, second), tmp_path/"reg"
    parts, old, other = (text.split(" | ") for text in (claim_of(doc, plans=2), claim_of(doc, plans=2, upto=2), second["claim"]))
    claim = " | ".join({
        "older head": old, "older head in the last line only": parts[:2] + old[2:], "another plan": other,
        "another plan in the last line only": parts[:2] + other[2:], "pass rate alone": parts[:1], "no pass rate": parts[1:],
        "the classic line": [GENERATOR.classic_claim(doc)], "the classic line in front": [GENERATOR.classic_claim(doc), *parts],
        "another number": [parts[0].replace("pass rate 0.650", "pass rate 0.901"), *parts[1:]],
        "another plan count in the last line": parts[:2] + [parts[2].replace("of 2 in repo", "of 3 in repo")],
        "not a claim": ["pass rate 1.000, trust me"]}[name])
    with pytest.raises(TallyLockError) as error:
        registry.add_entry(reg, repo, doc["plan_id"], {**META, "claim": claim}, folder=folder)
    assert words in error.value.message and not (reg/"entries").exists()
    registry.add_entry(reg, repo, doc["plan_id"], META, folder=folder)
    target = reg/"entries"/doc["plan_id"]
    entry = json.loads((target/"entry.json").read_text())
    (target/"entry.json").write_text(json.dumps({**entry, "claim": claim}))
    if folder:
        # The folder holds one plan, so a line about another one names a plan that is not there.
        words = {"another plan in the last line only": "does not match the ledger: plan says"}.get(name, words)
    else:
        stored = json.loads((target/registry.RECEIPT_FILE).read_bytes())
        (target/registry.RECEIPT_FILE).write_bytes(GENERATOR.encode({**stored, "claim": claim}))
        words = {"older head": "does not match", "another plan": "does not match", "another number": "does not match",
                 "older head in the last line only": "does not match", "another plan in the last line only": "does not match",
                 "not a claim": "not_a_claim"}.get(name, words)
    assert registry.verify_registry(reg)["verified"] == 0 and words in reasons(reg)[0]


def test_a_folder_entry_migrates_to_the_receipt_entry_that_add_makes(tmp_path):
    doc = plan(lock_of(**FULL), runs(12, KILLED, 14), number=3)
    repo, folders, files = repo_of(tmp_path/"repo", doc), tmp_path/"folders", tmp_path/"files"
    registry.add_entry(folders, repo, doc["plan_id"], META, folder=True)
    registry.add_entry(files, repo, doc["plan_id"], META)
    assert [item["plan_id"] for item in registry.migrate(folders, dry_run=True)["migrated"]] == [doc["plan_id"]]
    assert registry.verify_registry(folders)["entries"][0]["kind"] == "folder"
    report = registry.migrate(folders)
    assert report["kept_as_folders"] == [] and len(report["migrated"]) == 1
    names = [sorted(path.relative_to(reg) for path in reg.rglob("*") if path.is_file()) for reg in (folders, files)]
    assert names[0] == names[1] and len(names[0]) == 2
    assert all((folders/name).read_bytes() == (files/name).read_bytes() for name in names[0])


def test_a_plan_too_large_for_one_file_is_stored_as_a_folder_with_its_claim_set(tmp_path, monkeypatch):
    doc = plan(lock_of(), runs(12, 14))
    repo, reg = repo_of(tmp_path/"repo", doc), tmp_path/"reg"
    monkeypatch.setattr(receipt, "MAX_FILE_BYTES", 5000)
    entry = registry.add_entry(reg, repo, doc["plan_id"], META)
    assert entry["stored"].startswith("plan folder: too_large") and entry["claim"] == doc["claim"]
    assert registry.verify_registry(reg)["verified"] == 1
    result, page, _ = built(reg, tmp_path/"site")
    assert (result["rows"], result["receipts"]) == (1, 0) and "2 runs of 20 cases" in page and "Receipt file</a>" not in page


def test_a_claim_set_too_long_for_a_receipt_file_is_refused(tmp_path, monkeypatch):
    doc = plan(lock_of(), runs(12, 14))
    repo = repo_of(tmp_path/"repo", doc)
    monkeypatch.setattr(claims, "claim_set", lambda data, tail: "pass rate " + "9" * 1000)
    with pytest.raises(TallyLockError, match="claim is too long"):
        registry.add_entry(tmp_path/"reg", repo, doc["plan_id"], META)
    assert not (tmp_path/"reg").exists()


def test_a_plan_without_a_run_has_nothing_to_claim(tmp_path):
    doc = plan(lock_of(), runs(12))
    repo = repo_of(tmp_path/"repo", doc)
    folder = repo/".tallylock"/"plans"/doc["plan_id"]
    shutil.rmtree(folder/"attempts")
    (folder/"ledger.jsonl").write_bytes(b"")
    with pytest.raises(TallyLockError) as error:
        registry.add_entry(tmp_path/"reg", repo, doc["plan_id"], META)
    assert error.value.code == 3 and "no attempts yet" in error.value.message


@pytest.mark.parametrize("name, words", [
    ("import-i5-aggregate", "the case results do not match the lock: case_results_aggregate"),
    ("import-inconsistent-classic-alone-still-checked", "the case results do not match the lock: lock_invalid"),
    ("import-i8-same-export-in-attempts-2-and-4", "the case results do not match the lock: case_results_duplicate_source")])
def test_case_results_that_do_not_match_the_lock_keep_an_entry_off_the_board(tmp_path, name, words):
    """A classic line alone is still a true claim there, so the import row itself has to be looked at."""
    doc = json.loads((GENERATOR.OUT/name/"receipt.tallylock.json").read_bytes())
    reg = tmp_path/"reg"
    store(reg, GENERATOR.encode({**doc, "claim": doc["claim"] or GENERATOR.classic_claim(doc)}))
    assert reasons(reg) == [words]
    result, page, _ = built(reg, tmp_path/"site")
    assert (result["rows"], result["excluded"]) == (0, 1) and words in page


@pytest.mark.parametrize("name", ["claim", "score", "verdict", "failed run left out", "last run left out"])
def test_an_edited_receipt_file_is_not_shown(tmp_path, name):
    doc = plan(lock_of(), runs(12, FAILED, 14))
    reg = tmp_path/"reg"
    put(reg, doc)
    assert registry.verify_registry(reg)["verified"] == 1
    if name == "claim":
        edit = {"claim": doc["claim"].replace("pass rate 0.650", "pass rate 0.950")}
    elif name == "score":
        edit = {"ledger": [line.replace('"numerator":12', '"numerator":19') for line in doc["ledger"]]}
    elif name == "verdict":
        better = GENERATOR.doc(lock_of(), runs(19, FAILED, 14), n=3)
        edit = {"attempts": [better["attempts"][0], *doc["attempts"][1:]]}
    else:
        keep = [0, 2] if name == "failed run left out" else [0, 1]
        edit = {"ledger": [doc["ledger"][k] for k in keep], "attempts": [doc["attempts"][k] for k in keep]}
    put(tmp_path/"edited", {**doc, **edit})
    result, page, data = built(tmp_path/"edited", tmp_path/"site")
    assert (result["rows"], result["excluded"], data["rows"]) == (0, 1, []) and "Could not verify" in page
    # Without its last run the file is whole in itself, and only the claim tells.
    assert reasons(tmp_path/"edited")[0].startswith("the claim does not match" if name in ("claim", "last run left out") else
                                                    "the receipt file is broken: ")


def test_the_claim_in_entry_json_must_be_the_one_in_the_receipt_file(tmp_path):
    """Both claims are true. The page would show one of them, and the file that it offers holds the other."""
    doc = plan(lock_of(), runs(12, FAILED, 14))
    put(tmp_path/"reg", {**doc, "claim": claim_of(doc, upto=2)}, claim=doc["claim"])
    assert reasons(tmp_path/"reg") == ["the receipt file's claim differs from entry.json"]


def test_a_bundle_is_checked_without_the_number_of_plans_in_its_repository(tmp_path):
    """An export holds one plan of its repository, so nobody can count the others there. Every kind of line follows that rule."""
    doc = plan(lock_of(**FULL), runs(12, 14), plans=2)
    text = " | ".join([GENERATOR.classic_claim(doc).replace("(1 of 1 in repo)", "(1 of 2 in repo)"), doc["claim"]])
    bundle = repo_of(tmp_path/"bundle", doc)
    found = [claims.check_set(bundle, text, bundle=alone)["segments"] for alone in (True, False)]
    assert text.count("(1 of 2 in repo)") == 4
    assert [[item["verdict"] for item in items] for items in found] == [["match"] * 4, ["mismatch"] * 4]


@pytest.mark.parametrize("setup", ["text", {"dataset": "text"}, {"harness": 5}, {"decoding": ["a"]}, {"other": 1}, []])
def test_a_setup_that_is_none_keeps_an_entry_off_the_board(tmp_path, setup):
    """A receipt file passes its own checks with any setup value, and the board reads the setup."""
    put(tmp_path/"reg", plan(lock_of(), runs(12), setup=setup))
    assert "setup" in reasons(tmp_path/"reg")[0]
    assert built(tmp_path/"reg", tmp_path/"site")[0]["excluded"] == 1


# The board.

def text_of(markup):
    """What a reader sees of a piece of the page, as one line."""
    return re.sub(r" (?=[,.:])", "", " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split()))


def cards(page):
    """slug: the markup of each entry on the page, in order."""
    return {match[1]: match[0] for match in re.finditer(r'<details class="entry" id="([^"]+)">.*?</div></details></div></details>', page, re.S)}


def sections(page):
    return re.findall(r'<section class="bench.*?</section>', page, re.S)


def marks(markup):
    """Where the runs of a card stand on its line, in percent."""
    return [float(value) for value in re.findall(r'<i style="--x:([0-9.]+)"></i>', markup)]


def test_a_card_shows_its_parts_in_order_and_every_number_is_in_the_claim_or_the_ledger(tmp_path):
    counts = [[1, 0] + [0] * 18, [0] * 20, [2] * 3 + [0] * 17]
    specs = [{**spec, "interventions": count, "cost": ["0.002"] * 20} for spec, count in zip(runs(12, 15, 14), counts)]
    doc = plan(lock_of(**FULL), specs, setup=SETUP, number=2, plans=3)
    put(tmp_path/"reg", doc)
    result, page, data = built(tmp_path/"reg", tmp_path/"site")
    assert (result["rows"], result["excluded"], result["receipts"]) == (1, 0, 1)
    card, = cards(page).values()
    lock8 = doc["claim"].split("lock ")[1][:8]
    parts = ['<span class="strip" role="img" aria-label="3 runs, from 60.0% to 75.0%">', '<span class="num">68.3%</span>', "Average of 3 runs", "Lowest run", ">60.0%<",
             "Highest run", ">75.0%<", "The average is good to ± 19.0 points (95% range).", '<a class="btn" href="../verify/">Check it in your browser</a>',
             "Receipt file</a>", "<summary>The full record</summary>", "In this record 0.683 means 68.3%. The score is the average, not the best run.",
             "Each run", "Cost per finished task",
             "0.002927 USD as declared", "Human intervention rate", "0.067", "3 runs of 20 cases, 0 failed", "The lock", lock8, "deepeval-test-run-v1",
             "A case passes when the score <bdi>acc</bdi> is at least 1.", "It did not check that the tool's scores", "<h3>Record</h3>",
             "Fixed before the first run", "3 runs recorded", "Claim set", html.escape(doc["claim"]), "Re-check it yourself",
             f"tallylock verify REGISTRY/entries/{doc['plan_id']}/receipt.tallylock.json"]
    places = [card.index(part) for part in parts]
    assert places == sorted(places)
    # 41 of 60 case runs passed, at 0.002 USD each; 4 of 60 needed a human. Counted here, not by the board.
    assert (f"{41 / 60:.3f}", f"{60 * .002 / 41:.6f}", f"{4 / 60:.3f}") == ("0.683", "0.002927", "0.067")
    assert "41 of 60 passed (0 errors, 0 missing)" in text_of(card) and "0.600 and 0.750 (not the score)" in text_of(card)
    assert "worst run 0.003333; the task alone" in card and "4 of 60 case runs needed a human; worst run 0.150" in card
    assert " ".join(importrow.trust(GENERATOR.make_lock(), True)[:2]) in html.unescape(card)
    assert "begins with the best run" not in card and card.count("These are all the runs of the record.") == 1 and "This record is number 2 in the folder that it comes from." in card
    row, = data["rows"]
    assert (row["score"], row["range"], row["best"], row["runs"], row["completed"], row["failed"]) == ("0.683", "0.190", "0.750", 3, 3, 0)
    assert row["claim"] == doc["claim"] and row["lock"]["sha256"][:8] == lock8 and row["lock"]["case_count"] == 20
    assert f'<span class="mono">{row["lock"]["sha256"][:16]}</span>, format deepeval-test-run-v1.' in card
    assert not any(name.startswith("_") for name in row) and set(row["lock"]) == {
        "sha256", "profile", "pass_rule", "name", "case_count", "tool_ref", "content_sha256"}


def test_a_lock_without_costs_and_interventions_shows_neither(tmp_path):
    put(tmp_path/"reg", plan(lock_of(), runs(12, 14)))
    _, page, _ = built(tmp_path/"reg", tmp_path/"site")
    card, = cards(page).values()
    assert "Cost per finished task" not in card and "intervention rate" not in card and "USD" not in card


@pytest.mark.parametrize("edit, words", [
    ({"cost": [None] + ["0.001"] * 19}, "at least 0.001583 USD as declared (worst run at least 0.001583, 1 case run with unknown cost"),
    ({"verdict": ["fail"] * 20}, "none (no task was finished)")])
def test_costs_say_when_they_are_a_lower_bound_or_not_there(tmp_path, edit, words):
    put(tmp_path/"reg", plan(lock_of(cost="lock_declared"), [{**runs(12)[0], **edit}]))
    assert words in text_of(built(tmp_path/"reg", tmp_path/"site")[1])


def test_every_run_has_its_mark_and_failed_and_aborted_runs_are_named(tmp_path):
    passed = [12, FAILED, 17, 14, KILLED, 14, FAILED]
    put(tmp_path/"reg", plan(lock_of(), runs(*passed), setup=SETUP))
    _, page, data = built(tmp_path/"reg", tmp_path/"site")
    card, = cards(page).values()
    found = marks(card)
    assert len(found) == 4 and found[1] == max(found) and found[0] == min(found) and found[2] == found[3]
    # Equal steps in the pass rate are equal steps on the line.
    assert (found[1] - found[2]) / (found[2] - found[0]) == pytest.approx(3 / 2, abs=.01)
    line = text_of(card.split("</summary>")[0])
    assert line.endswith("✕ 2 of 7 runs failed, ✕ 1 of 7 runs aborted 71.2%") and "7 runs of 20 cases, 3 failed" in text_of(card) and "Average of 7 runs, 3 failed" in card
    items = [text_of(item) for item in re.findall(r"<li[^>]*>(.*?)</li>", card.split('<ol class="each">')[1].split("</ol>")[0])]
    assert items == ["1 0.600", "2 ✕ failed", "3 0.850", "4 0.700", "5 ✕ aborted", "6 0.700", "7 ✕ failed"]
    assert "3 runs without a result: counted in the claim as failed, never averaged in." in card
    assert [data["rows"][0][name] for name in ("runs", "completed", "failed")] == [7, 4, 3]
    assert "<b>1</b> record <b>7</b> runs <b>3</b> failed runs</p>" in page


def _points(share):
    """0.190 as the page says it: 19.0."""
    whole, _, rest = share.partition(".")
    return f"{int(whole + rest[:2])}.{rest[2:]}"


# True claims that no export writes: a part of the set, a classic line, leading zeros, another plan count in one line.
OTHER_FORMS = {"claim-cost-plans", "claim-intervention-plans", "claim-leading-zeros-match", "claim-leading-zeros-money-match",
               "claim-pass-rate-plans", "valid-attempt-never-recorded-classic-claim", "valid-classic-alone-on-import-plan",
               "valid-set-of-four", "valid-set-of-one", "valid-set-of-two"}


def test_every_claim_vector_is_shown_exactly_when_it_is_true(tmp_path):
    """The files that the verifiers are tested with, in every export format: true, false, inconsistent and broken ones. What
    a file is comes from its expected.json."""
    shown_ones = 0
    for case in sorted(path for path in GENERATOR.OUT.iterdir() if path.is_dir()):
        expected = json.loads((case/"expected.json").read_text())
        good = (expected["integrity"], expected["import"], expected["claim"]) == ("intact", "consistent", "match")
        store(tmp_path/case.name, (case/"receipt.tallylock.json").read_bytes())
        if case.name in OTHER_FORMS:
            assert good and "whole claim set" in reasons(tmp_path/case.name)[0], case.name
            continue
        assert registry.verify_registry(tmp_path/case.name)["verified"] == good, case.name
        if not good:
            continue
        shown_ones += 1
        _, page, data = built(tmp_path/case.name, tmp_path/f"{case.name}-site")
        claim = json.loads((case/"receipt.tallylock.json").read_text())["claim"]
        mean, half = re.match(r"pass rate (\S+) mean (?:± (\S+))?", claim).groups()
        runs_, completed, failed = map(int, re.search(r"(\d+) runs, (\d+) completed, (\d+) failed", claim).groups())
        card, row = *cards(page).values(), data["rows"][0]
        assert html.escape(claim) in card and (mean == "none" or f"In this record {mean} means " in card) and (half is None or f"± {_points(half)} points (95% range)" in card)
        assert (row["score"], row["range"], row["runs"], row["completed"], row["failed"]) == (
            None if mean == "none" else mean, half, runs_, completed, failed), case.name
        assert len(marks(card)) == completed and card.count('<li class="bad">') == failed, case.name
    assert shown_ones == 39


def test_plans_without_a_result_or_with_one_run_say_so_and_come_last(tmp_path):
    lock = lock_of()
    for title, specs in (("None", [FAILED, KILLED]), ("Zero", runs(0, 0, 0)), ("One", runs(15))):
        put(tmp_path/"reg", plan(lock, specs, title=title))
    _, page, data = built(tmp_path/"reg", tmp_path/"site")
    found = cards(page)
    assert list(found) == ["one", "zero", "none"] and [row["score"] for row in data["rows"]] == ["0.750", "0.000", None]
    assert "There is one run with a score, so nobody knows its range." in found["one"] and "✕ 1 of 2 runs failed, ✕ 1 of 2 runs aborted no score" in text_of(found["none"])
    assert "No run ended with a result, so there is no average. The record has 2 runs, 2 failed." in found["none"]
    assert marks(found["none"]) == [] and "Not enough runs to tell against Zero" in found["one"]
    assert page.count('<li class="tie-link">Not enough runs to tell these two apart</li>') == 2 and data["groups"] == []


@pytest.mark.parametrize("one, two, words", [
    ({"harness": {"name": "eval.py", "version": "5f" * 20}}, {"harness": {"name": "eval.py", "version": "6e" * 20}},
     ["Settings: Harness version 5f5f5f5f5f5f", "Settings: Harness version 6e6e6e6e6e6e"]),
    ({"dataset": {"name": "D", "version": "1"}}, {"dataset": {"name": "D", "version": "2"}},
     ["Settings: Dataset version 1", "Settings: Dataset version 2"]),
    ({"harness": {}}, {"harness": {"name": "eval.py"}}, ["Settings: differ in a detail that is not shown", "Settings: Harness eval.py"]),
    ({"decoding": {"temperature": "0"}}, {"decoding": {"temperature": 0}}, ["Settings: differ in a detail that is not shown"] * 2),
    ({"decoding": {"thinking": True}}, {"decoding": {"thinking": 1}}, ["Settings: thinking 1", "Settings: thinking true"]),
    ({"decoding": {"stop": "None"}}, {"decoding": {"stop": "none"}}, ["Settings: stop None", "Settings: stop none"])])
def test_plans_that_are_not_ranked_together_say_which_setting_differs(tmp_path, one, two, words):
    """Recorded settings are never called not recorded."""
    for title, setup in (("One", one), ("Two", two)):
        put(tmp_path/"reg", plan(lock_of(), runs(12, 14), title=title, setup=setup))
    found, = sections(built(tmp_path/"reg", tmp_path/"site")[1])
    assert sorted(settings(found)) == sorted(words)
    assert found.count('<ol class="ladder">') == 2 and "against the others here" not in found and COMPARED not in found


@pytest.mark.parametrize("passed, scale, place", [
    ((2, 2, 2), ["66.0%", "66.5%", "67.0%", "67.5%"], 50), ((3, 3, 3), ["99.0%", "99.5%", "100.0%"], 100), ((0, 0), ["0.0%", "0.5%", "1.0%"], 0), ((0, 3), ["0%", "50%", "100%"], 50)])
def test_the_axis_is_not_a_magnifying_glass_and_stays_between_0_and_1(tmp_path, passed, scale, place):
    """Three equal runs of 2 in 3 cases: the rounded score and the exact runs differ by 0.0003, and that is not a scale."""
    lock = lock_of(CASES[:3])
    put(tmp_path/"reg", plan(lock, runs(*passed, cases=3)))
    card = built(tmp_path/"reg", tmp_path/"site")[1]
    assert list(ticks(card)) == scale
    assert float(re.search(r'<u style="--x:([0-9.]+)"></u></span>', card[card.index('class="strip"'):])[1]) == pytest.approx(place, abs=2)


def ticks(markup):
    """The numbers above a ladder with their places in percent."""
    scale = re.search(r'<div class="axis" aria-hidden="true"><span class="">(.*?)</span></div>', markup)[1]
    return {text: float(place) for place, text in re.findall(r'<i(?: class="edge")? style="--x:([0-9.]+)">([^<]+)</i>', scale)}


def test_the_scale_has_round_numbers_at_their_places(tmp_path):
    """A run that passed 12 of 20 cases stands under the 60% of the scale."""
    put(tmp_path/"reg", plan(lock_of(), runs(10, 12, 14, 12, 10, 14)))
    page = built(tmp_path/"reg", tmp_path/"site")[1]
    assert list(ticks(page)) == ["50%", "60%", "70%"] and sorted(set(marks(page))) == list(ticks(page).values())
    for low in range(0, 990, 7):
        for width in range(20, 1001 - low, 9):
            axis = low / 1000, (low + width) / 1000
            found = {str(float(text.rstrip("%")) / 100): float(place) for text, place in board._ticks(axis, True)}
            assert 2 <= len(found) <= 5, axis
            assert all(axis[0] - 1e-9 <= float(text) <= axis[1] + 1e-9 for text in found), axis
            assert [(float(text) - axis[0]) / (axis[1] - axis[0]) * 100 for text in found] == pytest.approx(list(found.values()), abs=.006)
            assert len({round((float(b) - float(a)) * 100) for a, b in zip(found, list(found)[1:])} & {1, 2, 5, 10, 20, 50}) == 1


def test_plans_under_one_lock_share_a_section_and_an_axis_and_other_locks_do_not(tmp_path):
    """Every field of a lock counts, also a tolerance: the axis and the ranks are only for plans that measure the same thing."""
    same, reg = lock_of(), tmp_path/"reg"
    wide = lock_of(tolerance={"pass_rate": "0.02", "cost_per_finished_task": "0", "intervention_rate": "0"})
    other = lock_of(["case-xx", *CASES[1:]])
    strict = copy.deepcopy(same)
    strict["pass_rule"]["conditions"][0]["value"] = "0.5"
    for title, lock, passed in (("A", same, (18, 17, 18)), ("B", same, (6, 5, 6)), ("C", wide, (12, 13, 12)), ("D", other, (11, 12, 11)),
                                ("E", strict, (10, 9, 10))):
        put(reg, plan(lock, runs(*passed, tag=title), title=title))
    _, page, data = built(reg, tmp_path/"site")
    found = sorted(sections(page), key=lambda item: list(cards(item)))
    assert [list(cards(item)) for item in found] == [["a", "b"], ["c"], ["d"], ["e"]]
    assert [item.count('class="axis"') for item in found] == [1] * 4 and len({str(ticks(item)) for item in found}) == 4
    # A list is no ranking: the board says what comes after what, and shows no numbers of places.
    assert "rank" not in page and [re.findall(r'<b>([^<]+)</b><span>1 record', item) or ["28% to 88%"] for item in found[1:]] == [["62%"], ["57%"], ["48%"]]
    assert "Average pass rate against the others here" in found[0] and "Ahead of B beyond noise" in found[0]
    assert all("against the others here" not in item and COMPARED not in item for item in found[1:])
    assert len({row["lock"]["sha256"] for row in data["rows"]}) == 4
    # A plan on the axis of another lock would stand at another place.
    low, high = marks(cards(found[0])["b"]), marks(cards(found[0])["a"])
    assert max(low) < 20 and min(high) > 80


def test_other_recorded_settings_make_a_ladder_of_their_own_on_the_same_axis(tmp_path):
    lock, reg = lock_of(), tmp_path/"reg"
    cold = {**SETUP, "decoding": {**SETUP["decoding"], "temperature": "0"}}
    for title, setup, passed in (("A warm", SETUP, (18, 17, 18)), ("B warm", SETUP, (12, 13, 12)), ("A cold", cold, (17, 17, 17)),
                                 ("Unknown", None, (9, 8, 9))):
        put(reg, plan(lock, runs(*passed, tag=title), title=title, setup=setup))
    _, page, data = built(reg, tmp_path/"site")
    found, = sections(page)
    ladders = found.split('<ol class="ladder">')[1:]
    assert [list(cards(item)) for item in ladders] == [["a-warm", "b-warm"], ["unknown"], ["a-cold"]]
    everything = "Harness eval.py Harness version 1 Prompt template eeeeeeeeeeee Dataset dddddddddddd max_tokens 100 temperature"
    assert settings(found) == [f"Settings: {everything} 0.7", "Settings: not recorded", f"Settings: {everything} 0"]
    assert len(set(re.findall(r'<div class="axis".*?</div>', found))) == 1 and found.count('<div class="axis"') == 3
    versus = [text_of(item) for item in re.findall(r'<div class="versus">.*?</div>', found)]
    assert versus == ["Ahead of B warm beyond noise", "Behind A warm beyond noise"] and data["groups"] == []
    # Only the profile deepeval-test-run-v2 has the metrics on record.
    assert "With a lock, that is the same lock and the same recorded settings. Each entry" in text_of(page) and "DeepEval metric" not in page


def settings(section):
    return [text_of(item) for item in re.findall(r'<p class="setting">.*?</p>', section)]


def test_settings_that_all_plans_of_a_lock_share_stand_once_above_them(tmp_path):
    lock, reg = lock_of(), tmp_path/"reg"
    cold = {**SETUP, "decoding": {**SETUP["decoding"], "temperature": "0"}}
    for title, setup in (("Warm", SETUP), ("Cold", cold)):
        put(reg, plan(lock, runs(12, 14), title=title, setup=setup))
    found, = sections(built(reg, tmp_path/"site")[1])
    about = found[found.index("<summary>About this test</summary>"):]
    assert text_of(about) == ("About this test golden set A case passes when the score acc is at least 1. Lock " + LOCKS.digest(lock)[:16]
                              + " Cases 20 A pass rate of 0.650 means 65.0%. Harness eval.py Harness version 1 Prompt template eeeeeeeeeeee Dataset dddddddddddd max_tokens 100")
    assert sorted(settings(found)) == ["Settings: temperature 0", "Settings: temperature 0.7"]
    put(tmp_path/"one", plan(lock, runs(12, 14)))
    found, = sections(built(tmp_path/"one", tmp_path/"site-one")[1])
    assert settings(found) == ["No setup file was recorded here, so the prompt and the model settings are not known."]


def test_what_a_lock_asks_stands_under_its_name_and_a_plan_without_a_score_does_not_hide_the_percent(tmp_path):
    lock, reg = lock_of(), tmp_path/"reg"
    for title, specs in (("None", [FAILED, KILLED]), ("Some", runs(12, 14))):
        put(reg, plan(lock, specs, title=title))
    (reg/"benchmarks.json").write_text(json.dumps({"format": "tallylock.registry-benchmarks.v1", "asks": {LOCKS.digest(lock): "Twenty sums."}}))
    found, = sections(built(reg, tmp_path/"site")[1])
    said = '<p class="asks">The owner of this board says: “Twenty sums.”</p>'
    assert found.count(said) == 1 and found.index("<h2>golden set</h2>") < found.index(said) < found.index('<ol class="ladder">') < found.index('class="rule"')
    assert found.count("A pass rate of 0.650 means 65.0%.") == 1


ORDER = "The tests stand in the order of their oldest checked time, not of their scores."
NONE, OLDER = "no checked time", "newest run without a checked time"
EVERYONE = "No record here has a checked time."
ALIKE = "Another benchmark on this board has the same name, or one that looks like it. They are not the same: "


def named(name, cases="a"):
    """A lock with this name. cases: a letter, so that two sets of one name can hold other cases."""
    rule = {"conditions": [{"name": "acc", "source": "any", "test": ">=", "value": "1"}]}
    return LOCKS.build("deepeval-test-run-v1", [f"{cases}-{number:02d}" for number in range(20)], name, rule)


def stamped(doc, forge, moment):
    """doc with a timestamp on its first run."""
    token = forge.reply(hashlib.sha256(doc["ledger"][0].encode()).digest(), gen_time=moment)
    return {**doc, "heads": [{"seq": 1, "ots": None, "tsr": [base64.b64encode(token).decode()]}]}


@pytest.fixture
def services(monkeypatch):
    """Two timestamp services: one that TallyLock knows, and one that it does not."""
    known, unknown = Forge(), Forge(label="Unknown")
    roots = (*rfc3161.trusted_roots(), known.root)
    monkeypatch.setattr(rfc3161, "trusted_roots", lambda: roots)
    return known, unknown


def names(page):
    return re.findall(r'<p class="bench-title">(.*?)</p>', page)


def lacks(page):
    """What each entry says about its time, section by section."""
    return [re.findall(r'class="untimed">(.*?)<', part) for part in sections(page)]


def test_sections_stand_in_the_order_of_their_oldest_verified_timestamp_and_not_of_their_scores(tmp_path, services):
    """Anyone can make up a set with a pass rate of 1.000 today, but nobody gets a timestamp for the past."""
    known, unknown = services
    reg = tmp_path/"reg"
    for name, passed, service, moment in (
            ("Second", 5, known, "20261106120000.5Z"), ("Third", 20, known, "20261220120000Z"), ("First", 2, known, "20261221120000Z"),
            ("First", 1, known, "20261106120000Z"), ("No date", 19, unknown, "20220101120000Z"), ("No date either", 20, None, None)):
        doc = plan(named(name), runs(passed, passed), title=f"{name} {passed}")
        put(reg, doc if service is None else stamped(doc, service, moment))
    result, page, _ = built(reg, tmp_path/"site")
    assert result["rows"] == 6 and names(page) == ["First", "Second", "Third", "No date", "No date either"]
    # Their services signed the first of two runs.
    assert lacks(page) == [[OLDER, OLDER], [OLDER], [OLDER], [NONE], [NONE]] and EVERYONE not in page
    assert re.findall(r"<h2>(.*?)</h2>", page) == names(page)
    assert page.count(ORDER) == 1 and page.index("<summary>How to read this board</summary>") < page.index(ORDER) < page.index("<footer>")


def test_sections_without_a_verified_timestamp_stand_by_name_and_then_by_lock_and_say_so(tmp_path):
    twins = sorted((named("C set", "x"), named("C set", "y"), named("C set", "z")), key=LOCKS.digest)
    for number, (lock, passed) in enumerate(((named("B set"), 20), (named("a set"), 1), *((lock, 5 - place) for place, lock in enumerate(reversed(twins))))):
        put(tmp_path/"reg", plan(lock, runs(passed, passed), title=str(number)))
        page = built(tmp_path/"reg", tmp_path/f"site-{number}")[1]
        # What holds for all stands once, at the top. One section alone has no place among others.
        assert page.count(EVERYONE) == 1 and not any(lacks(page)) and page.count(ORDER) == bool(number)
    assert names(page) == ["a set", "B set", "C set", "C set", "C set"]
    assert re.findall(r"Lock <b>(\w+)</b>", page)[2:] == [LOCKS.digest(lock)[:16] for lock in twins]


def test_plain_plans_stand_in_the_same_order_with_a_lock_beside_them_and_alone(tmp_path, services):
    def plain(name, score, moment):
        manifest = GENERATOR.base.plan(1)
        manifest["metadata"]["tallylock_plan"]["setup"] = {**SETUP, "dataset": {"name": name}}
        doc = GENERATOR.base.Builder(None).doc([{"score": (score, 10)}], manifest=manifest, outputs=(1,))
        return stamped(doc, services[0], moment) if moment else doc
    for reg in (tmp_path/"plain", tmp_path/"both"):
        for entry in (("New", 9, "20261220120000Z"), ("Old", 2, "20261101120000Z"), ("No date", 5, None)):
            put(reg, plain(*entry))
    put(tmp_path/"both", stamped(plan(named("A lock"), runs(20, 20)), services[0], "20261110120000Z"))
    page = built(tmp_path/"both", tmp_path/"site-both")[1]
    assert names(page) == ["Old", "A lock", "New", "No date"] and page.count(ORDER) == 1
    assert lacks(page) == [[], [OLDER], [], [NONE]]
    page = built(tmp_path/"plain", tmp_path/"site-plain")[1]
    assert names(page) == ["Old", "New", "No date"] and page.count(ORDER) == 1 and lacks(page) == [[], [], [NONE]]


@pytest.mark.parametrize("one, other", [("golden set", name) for name in (
    "golden set", "Golden SET", "goldenset", "golden-set.", "\uff47\uff4f\uff4c\uff44\uff45\uff4e \uff53\uff45\uff54", "g\u043el\u0501\u0435n s\u0435t",
    "GOLDEN SE\u03a4", "g\u00f6ld\u00ebn s\u00e9t", "g0lden set", "goIden set", "go1den set", "g\u043elden s\u0451t",
    "g\u0585lden set", "\u13c0OLDEN SET", "g\u2c9flden set", "\u0262\u1d0f\u029f\u1d05\u1d07\u0274 set", "g\u0665lden set")]
    + [("first set", "\ufb01rst set"), ("caf\u00e9", "caf\u00ea"), ("\u043a\u043e\u0442", "\u041aO\u0442")])
def test_two_sets_whose_names_look_the_same_both_say_so(tmp_path, one, other):
    """No table of letters: any letter that is not ASCII may stand for one that is."""
    ours, theirs = named(one), named(other, "b")
    put(tmp_path/"reg", plan(ours, runs(12, 14), title="Ours"))
    put(tmp_path/"reg", plan(theirs, runs(20, 20), title="Theirs"))
    found = {text_of(re.search(r'Lock <b>\w+</b>', part)[0]): part for part in sections(built(tmp_path/"reg", tmp_path/"site")[1])}
    assert set(found) == {f"Lock {LOCKS.digest(lock)[:16]}" for lock in (ours, theirs)}
    for part in found.values():
        assert part.count(ALIKE + "compare the lock.") == 1
        assert part.count('<span class="warn">Not the only test with a name like this</span>') == 1
        assert part.index("</summary>") < part.index(ALIKE) < part.index('<ol class="ladder">')


@pytest.mark.parametrize("name", ["golden set 2", "golden sets", "olden set", "silver set", "\u91d1", "!", "\u043a\u043e\u0434", "\u043a\u043e\u0442\u044b"])
def test_sets_with_other_names_say_nothing_about_names(tmp_path, name):
    for number, item in enumerate((named("golden set"), named(name, "b"), named("\u043a\u043e\u0442", "c"), named("?", "d"))):
        put(tmp_path/"reg", plan(item, runs(12, 14), title=str(number)))
    page = built(tmp_path/"reg", tmp_path/"site")[1]
    assert len(sections(page)) == 4 and "looks like" not in page


def test_a_plain_benchmark_with_the_name_of_a_set_says_that_it_has_no_lock(tmp_path):
    put(tmp_path/"reg", plan(named("Golden set"), runs(12, 14)))
    put(tmp_path/"other", plan(named("Silver set"), runs(12, 14)))
    for version in ("1", "2"):
        for reg in ("reg", "other", "plain"):
            put(tmp_path/reg, odd("plain", lambda info: info["setup"].update(dataset={"name": "golden set", "version": version})))
    page = built(tmp_path/"reg", tmp_path/"site")[1]
    assert page.count(ALIKE + "compare the lock.") == 1 and page.count(ALIKE + "this one has no lock.") == 2
    # Two plain benchmarks often have one name and differ in their settings.
    for reg in ("other", "plain"):
        page = built(tmp_path/reg, tmp_path/f"site-{reg}")[1]
        assert "looks like" not in page and names(page).count("golden set") == 2


COMPARED = ("Entries are compared by the average of their runs, not case by case. "
            "Two that are not clearly apart can still pass different cases.")


def pair(tmp_path, upper, lower, name="x"):
    lock, reg = lock_of(), tmp_path/f"reg-{name}"
    for title, specs in (("Upper", upper), ("Lower", lower)):
        put(reg, plan(lock, specs, title=title))
    _, page, data = built(reg, tmp_path/f"site-{name}")
    return {slug: text_of(card) for slug, card in cards(page).items()}, page, data


def test_the_words_about_noise_are_the_noise_rules_run_guard(tmp_path):
    clear, near = ((16, 17, 16, 17), (10, 11, 10, 11)), ((16, 11, 14, 17), (15, 12, 16, 10))
    assert noise.run_guard(*map(list, clear)) == "agrees" and noise.run_guard(*map(list, near)) == "disagrees"
    found, page, data = pair(tmp_path, runs(*clear[0]), runs(*clear[1], tag="b"), "clear")
    assert "Ahead of Lower beyond noise" in found["upper"] and "Behind Upper beyond noise" in found["lower"]
    assert "too close to call" not in page and "Not clearly apart" not in page and 'class="tie-link"' not in page
    assert data["groups"] == [] and "Ties and warnings" not in page
    found, page, data = pair(tmp_path, runs(*near[0]), runs(*near[1], tag="b"), "near")
    assert "Not clearly apart from Lower" in found["upper"] and "Not clearly apart from Upper" in found["lower"]
    assert page.count('<li class="tie-link">These two are too close to call</li>') == 1 and "Ties and warnings: 1 pair too close to call</summary>" in page and "beyond noise" not in page
    assert data["groups"] == [{"kind": "tie", "label": "Averages not clearly apart", "plan_ids": [row["plan_id"] for row in data["rows"]]}]
    assert "Averages not clearly apart: Upper and Lower" in text_of(page.split("Ties and warnings")[1])
    found, page, data = pair(tmp_path, runs(16, 17), runs(10, 11, 10, tag="b"), "few")
    assert "Not enough runs to tell against Lower" in found["upper"] and "beyond noise" not in page and data["groups"] == []


def test_two_models_that_pass_other_cases_are_not_apart_for_that(tmp_path):
    """For two versions of one system the gate calls this worse, because cases broke. Two models always differ in their cases."""
    from tallylock import noisecompare
    first, last = ["pass"] * 10 + ["fail"] * 10, ["fail"] * 10 + ["pass"] * 10

    def specs(verdict, tag, change):
        made = [{"verdict": list(verdict), "exports": [f'{{"run": "{tag}{seq}"}}'.encode()]} for seq in range(5)]
        made[0]["verdict"][change[0]] = change[1]
        return made
    upper, lower = specs(first, "a", (12, "pass")), specs(last, "b", (15, "fail"))
    files = [shared(plan(lock_of(), item, title=str(number))) for number, item in enumerate((upper, lower))]
    assert noisecompare.compare(*files)["pass_rate"]["state"] == "worse"
    found, page, _ = pair(tmp_path, upper, lower)
    assert "51.0%" in found["upper"] and "49.0%" in found["lower"]
    assert "Not clearly apart from Lower" in found["upper"] and "beyond noise" not in page
    # Nobody may read that as "they behave alike": no case that Upper always passes is ever passed by Lower.
    assert page.count(COMPARED) == 1 and page.index(COMPARED) > page.index("<summary>About this test</summary>")


def test_equal_numbers_on_the_page_are_still_ranked_by_the_exact_average(tmp_path):
    cases = [f"case-{number:04d}" for number in range(3000)]
    lock, reg = lock_of(cases), tmp_path/"reg"
    for title, passed in (("A lower", (1500, 1500, 1500)), ("B higher", (1501, 1501, 1501))):
        put(reg, plan(lock, runs(*passed, cases=3000, tag=title), title=title))
    _, page, data = built(reg, tmp_path/"site")
    assert [row["score"] for row in data["rows"]] == ["0.500", "0.500"]
    assert list(cards(page)) == ["b-higher", "a-lower"] and "Ahead of A lower beyond noise" in page


def test_groups_can_be_given_and_replace_the_ties_of_locked_plans_too(tmp_path):
    lock, reg = lock_of(), tmp_path/"reg"
    ids = [plan(lock, runs(14, 15, 14, tag=title), title=title) for title in ("A", "B")]
    for doc in ids:
        put(reg, doc)
    assert len(built(reg, tmp_path/"site")[2]["groups"]) == 1
    assert built(reg, tmp_path/"site", groups=[])[2]["groups"] == []


# DeepEval's metrics, under a lock of deepeval-test-run-v2.

def judged(specs, *metrics, used=lambda place, seq: None, held=True):
    """These runs as that profile records them. metrics: names with a threshold, and with True when they are marked flaky, in the order
    of the format. used: which of them a case had, by its place and the number of the run, or None for all. held: False when they did
    not fit into the record."""
    named = [{"name": name, "threshold": limit, "flaky": bool(flaky)} for name, limit, *flaky in metrics]

    def edit(seq, value):
        said = [None if word == "missing" else word == "pass" for word in value["verdict"]]
        own = [None if item is None else [*range(len(named))] if used(place, seq) is None else used(place, seq) for place, item in enumerate(said)]
        value["tool"] = {"success": said, "metrics": named if held else None, "case_metrics": own if held else None}
        value["tool_disagreements"] = 0
    return [{**spec, "edit": functools.partial(edit, seq)} if "verdict" in spec else spec for seq, spec in enumerate(specs, 1)]


def ladders(tmp_path, *entries, folder="a"):
    """The board of entries under one lock, (title, runs) or (title, runs, setup): the names on each ladder, what its line says, and the page."""
    lock, reg = lock_of(profile="deepeval-test-run-v2"), tmp_path/folder
    for title, specs, *setup in entries:
        put(reg, plan(lock, specs, title=title, setup=setup[0] if setup else SETUP))
    _, page, data = built(reg, tmp_path/f"site-{folder}")
    found, = sections(page)
    return [list(cards(item)) for item in found.split('<ol class="ladder">')[1:]], settings(found), found, page, data


def metric(text):
    return f"DeepEval metric {text}"


STRICT, EASY, KNOWN = ("Correctness", "0.7"), ("Correctness", "0.5"), metric("“Correctness” 0.7 (20 cases)")
POSES, IN_QUOTES = "Correctness” 0.7 (20 cases) and “Tone", "“Correctness' 0.7 (20 cases) and 'Tone”"


def test_only_entries_with_the_same_deepeval_metrics_share_a_ranking(tmp_path):
    """One of them asks for less, so its higher pass rate says nothing about the others. It is not on top either."""
    better, worse = (18, 17, 18), (12, 13, 12)
    places, said, found, page, data = ladders(tmp_path, ("Easy", judged(runs(*better), EASY)), ("Strict", judged(runs(*worse), STRICT)),
                                              ("Strict too", judged(runs(10, 10, 10), STRICT)))
    assert places == [["strict", "strict-too"], ["easy"]] and data["groups"] == []
    assert "Not ranked" not in found and found.count('<div class="set">') == 2
    assert said == [f"Settings: {KNOWN}", f"Settings: {metric('“Correctness” 0.5 (20 cases)')}"]
    assert [text_of(item) for item in re.findall(r'<div class="versus">.*?</div>', found)] == ["Ahead of Strict too beyond noise", "Behind Strict beyond noise"]
    assert "With the format deepeval-test-run-v2, the DeepEval metrics that decide are the same too." in text_of(page)
    # What an entry did not record is still said.
    places, said, *_ = ladders(tmp_path, ("Easy", judged(runs(*better), EASY), None), ("Strict", judged(runs(*worse), STRICT), None), folder="c")
    assert sorted(said) == [f"Settings: not recorded {metric('“Correctness” 0.5 (20 cases)')}", f"Settings: not recorded {KNOWN}"]
    # With one kind of metrics there is one ranking, and they stand among the settings.
    places, said, found, *_ = ladders(tmp_path, ("One", judged(runs(*better), STRICT)), ("Two", judged(runs(*worse), STRICT)), folder="b")
    assert places == [["one", "two"]] and said == [] and "Ahead of Two beyond noise" in found
    assert text_of(found).endswith(f" {KNOWN}")


@pytest.mark.parametrize("one, two, lines", [
    # Twelve cases have an expectation in place of the metric, in every run.
    (([STRICT], None), ([STRICT], lambda place, seq: [] if place < 12 else None),
     [KNOWN, f"{metric('none (12 cases)')} {metric('“Correctness” 0.7 (8 cases)')}"]),
    (([STRICT, ("Style", "0.5")], None), ([STRICT], None), [metric("“Style” 0.5 (20 cases)"), metric("“Style” in no case")]),
    # One that is marked flaky decides nothing.
    (([STRICT], None), ([("Correctness", "0.7", True)], None), [KNOWN, metric("none (20 cases)")]),
    (([("Fits", None)], None), ([("Fits", "0.5")], None), [metric("“Fits” no threshold (20 cases)"), metric("“Fits” 0.5 (20 cases)")]),
    # As many cases of each kind, but other ones.
    (([EASY, STRICT], lambda place, seq: [place % 2]), ([EASY, STRICT], lambda place, seq: [1 - place % 2]), ["differ in a detail that is not shown"] * 2),
    # The most cases first, and in the order of the names when they stand in as many. In the other ranking no metric decides.
    (([("A", "0.5"), ("B", "0.5")], lambda place, seq: [int(place > 4)]), ([], None), [f"{metric('“B” 0.5 (15 cases)')} {metric('“A” 0.5 (5 cases)')}", metric("none (20 cases)")]),
    (([("A", "0.5"), ("B", "0.5")], lambda place, seq: [1 - place % 2]), ([], None), [f"{metric('“A” 0.5 (10 cases)')} {metric('“B” 0.5 (10 cases)')}", metric("none (20 cases)")]),
    # A name that reads like a harder metric beside another one stays inside its quote.
    (([STRICT, ("Tone", "0.1")], None), ([(POSES, "0.1")], None),
     [f"{KNOWN} {metric('“Tone” 0.1 (20 cases)')} {metric(IN_QUOTES + ' in no case')}",
      f"{metric(IN_QUOTES + ' 0.1 (20 cases)')} {metric('“Correctness” in no case')} {metric('“Tone” in no case')}"])])
def test_what_differs_in_the_metrics_stands_in_the_line_above_each_ranking(tmp_path, one, two, lines):
    entries = [(title, judged(runs(12, 14), *metrics, used=used or (lambda place, seq: None))) for title, (metrics, used) in (("One", one), ("Two", two))]
    places, said, *_ = ladders(tmp_path, *entries)
    assert {name: line for [name], line in zip(places, said)} == dict(zip(("one", "two"), (f"Settings: {text}" for text in lines)))


@pytest.mark.parametrize("many", [5, 8])
def test_many_metrics_are_counted_and_not_listed(tmp_path, many):
    names = [f"Metric {number}" for number in range(1, many + 1)]
    entries = [(limit, judged(runs(12, 14), *((name, limit) for name in names))) for limit in ("0.7", "0.5")]
    more = " DeepEval metrics 3 more" if many == 8 else ""
    assert sorted(ladders(tmp_path, *entries)[1]) == [
        "Settings: " + " ".join(metric(f"“{name}” {limit} (20 cases)") for name in names[:5]) + more for limit in ("0.5", "0.7")]


NEVER_KNOWN = "Not ranked: some cases of {} have only errors or no result, so nobody can see which DeepEval metrics decide there."


@pytest.mark.parametrize("specs, line", [
    # Eight cases have the metric in one run of the two, one has another threshold there, or an agent used a tool in one of them.
    (judged(runs(19, 19), STRICT, used=lambda place, seq: [] if place < 8 and seq == 2 else None), "Not ranked: the DeepEval metrics of {} are not the same in every run."),
    (judged(runs(19, 19), EASY, STRICT, used=lambda place, seq: [int((place, seq) != (3, 1))]), "Not ranked: the DeepEval metrics of {} are not the same in every run."),
    (judged(runs(19, 19), STRICT, ("Tool", "0.5"), used=lambda place, seq: [0, 1] if (place, seq) == (3, 1) else [0]), "Not ranked: the DeepEval metrics of {} are not the same in every run."),
    (judged(runs(19, 19), held=False), "Not ranked: the DeepEval metrics of {} did not fit into the record, so nobody knows them."),
    # A case with nothing but errors, one without a result, and a record without a completed run.
    (judged([{**spec, "verdict": ["error", *spec["verdict"][1:]], "errors": ["score_missing", *[None] * 19]} for spec in runs(19, 19)], STRICT), NEVER_KNOWN),
    (judged([{**spec, "verdict": [*spec["verdict"][:19], "missing"]} for spec in runs(19, 19)], STRICT), NEVER_KNOWN),
    ([FAILED, FAILED], NEVER_KNOWN)])
def test_an_entry_whose_deepeval_metrics_can_be_easier_has_no_rank_and_the_board_says_why(tmp_path, specs, line):
    """Strangers compete here. So what decides has to be on record, and the same in every run in which a case passed or failed."""
    strict = judged(runs(12, 14), STRICT)
    places, said, found, page, data = ladders(tmp_path, ("Odd", specs), ("Strict", strict), ("Strict too", judged(runs(12, 12), STRICT)))
    assert places == [["strict", "strict-too"], ["odd"]] and said == [f"Settings: {KNOWN}", line.format("this entry")]
    ranked, odd = found.split('<ol class="ladder">')[1:]
    # It is always in sight below the lists: no button hides it.
    assert (found.count('<div class="set">'), found.count('<div class="apart">'), found.count("<button type=")) == (1, 1, 0) and "tie-link" not in odd
    assert "against the others here" not in odd and "Odd" not in "".join(re.findall(r'<div class="versus">.*?</div>', ranked))
    assert all(len(group["plan_ids"]) == 2 for group in data["groups"]) and len(data["groups"]) <= 1 and "With the format deepeval-test-run-v2, the DeepEval metrics that decide are the same too." in page
    # Two of them share the sentence and no comparison, and another setup is still said.
    cold = {**SETUP, "decoding": {"temperature": "0"}}
    places, said, found, _, data = ladders(tmp_path, ("Odd", specs), ("Odd too", specs), ("Cold", specs, cold), folder="b")
    assert places == [["odd", "odd-too"], ["cold"]] and data["groups"] == [] and COMPARED not in found and "tie-link" not in found
    assert [text for text in said if text.startswith("Not ranked")] == [line.format("these entries"), line.format("this entry")]
    assert [text.partition(" temperature ")[2] for text in said if text.startswith("Settings: ")] == ["0.7", "0"]


def test_a_metric_that_is_marked_flaky_changes_nothing(tmp_path):
    """It never decides. So an entry has its place among the others with one more of them, also when it comes and goes."""
    entries = [("Strict", judged(runs(13, 13), STRICT)), ("One more", judged(runs(12, 12), STRICT, ("Style", "0.5", True))),
               ("In some runs", judged(runs(11, 11), STRICT, ("Style", "0.5", True), used=lambda place, seq: [0, 1] if (place + seq) % 2 else [0]))]
    places, said, found, *_ = ladders(tmp_path, *entries)
    assert places == [["strict", "one-more", "in-some-runs"]] and said == [] and "Style" not in found


def test_an_error_in_some_runs_does_not_cost_an_entry_its_rank(tmp_path):
    """It counts as failed, and the runs in which the case passed or failed show what decides. A run without a result does not count either."""
    first, second = runs(12, 14)
    broken = {**first, "verdict": ["error", *first["verdict"][1:]], "errors": ["score_missing", *[None] * 19]}
    odd = judged([broken, second, FAILED], STRICT, used=lambda place, seq: [] if (place, seq) == (0, 1) else None)
    assert ladders(tmp_path, ("Whole", judged(runs(13, 13), STRICT)), ("Odd", odd))[0] == [["whole", "odd"]]


def test_the_easiest_test_does_not_stand_on_top_and_the_ids_decide_nothing():
    """The ranking with the most entries comes first, then the one with the oldest checked time, then the one with the lower score."""
    def row(name, limit, score, *, why=None, setup=None, moment=None):
        stamps = [{"state": "verified", "time": moment}] if moment else [{"state": "failed", "time": "2020-01-01T00:00:00Z"}]
        return {"plan_id": name, "title": name, "setup": setup, "_scores": [] if score is None else [Fraction(score)], "_metrics": ((("C", limit, False),),), "_unranked": why,
                "instant_timestamps": stamps, "lock": {"name": "x", "sha256": "0"}}
    rows = [row("a", "0.1", 1), row("b", "0.7", 0), row("c", "0.7", "1/2"), row("d", "0.8", "1/3", moment="2026-01-02T00:00:00Z"),
            row("e", "0.9", "1/4", moment="2026-01-01T00:00:00Z"), row("f", "0.1", "1/5", setup=SETUP), row("k", "0.6", "1/2"), row("l", "0.95", None),
            row("m", "0.65", "1/2"), row("i", "", 1, why="varied"), row("H", "", "1/3", why="varied"), row("g", "", "2/3", why="varied"), row("j", "", 1, why="errors")]
    for seed in range(40):
        order = random.Random(seed).sample(rows, len(rows))
        # Other IDs change nothing.
        for given in (order, [{**item, "plan_id": chr(200 - ord(item["plan_id"]))} for item in order]):
            assert ["".join(item["title"] for item in group) for group in boardlock.groups(given)] == ["cb", "e", "d", "l", "f", "k", "m", "a", "j", "gHi"]


@pytest.mark.parametrize("folder", [False, True])
def test_the_metrics_of_a_folder_entry_count_too(tmp_path, folder):
    lock, reg = lock_of(profile="deepeval-test-run-v2"), tmp_path/"reg"
    for number, kind in enumerate((STRICT, EASY), 1):
        doc = plan(lock, judged(runs(12, 14, tag=kind[1]), kind), number=1, title=kind[1])
        registry.add_entry(reg, repo_of(tmp_path/f"repo-{number}", doc), doc["plan_id"], {**META, "title": kind[1]}, folder=folder)
    found, = sections(built(reg, tmp_path/"site")[1])
    assert sorted(settings(found)) == [f"Settings: not recorded {metric('“Correctness” 0.5 (20 cases)')}", f"Settings: not recorded {KNOWN}"]


def test_a_folder_entry_gives_the_card_of_the_receipt_entry(tmp_path):
    doc = plan(lock_of(**FULL), runs(12, KILLED, 14), setup=SETUP, plans=2)
    repo = repo_of(tmp_path/"repo", doc, plan(lock_of(), runs(12), number=2))
    found = []
    for folder in (False, True):
        reg = tmp_path/f"reg-{folder}"
        registry.add_entry(reg, repo, doc["plan_id"], META, folder=folder)
        _, page, data = built(reg, tmp_path/f"site-{folder}")
        found.append((page, data, (tmp_path/f"site-{folder}"/"receipts"/f"{doc['plan_id'][:8]}.tallylock.json").read_bytes()))
    (page, data, receipt_file), (folder_page, folder_data, folder_receipt) = found
    command = folder_data["rows"][0].pop("recheck")
    assert command.endswith(f"tallylock check '{doc['claim']}'")
    page = page.replace(data["rows"][0].pop("recheck"), html.escape(command, quote=True))
    assert (page, data, receipt_file) == (folder_page, folder_data, folder_receipt)


def test_plain_entries_look_the_same_next_to_plans_with_a_lock(tmp_path):
    from test_board import FIXTURE
    reg = tmp_path/"reg"
    shutil.copytree(FIXTURE/"registry", reg)
    lock = lock_of()
    for title in ("A", "B"):
        put(reg, plan(lock, runs(2, 3, 4, tag=title), title=title))
    _, page, data = built(reg, tmp_path/"site")
    before, old = (FIXTURE/"live.html").read_text(), json.loads((FIXTURE/"live.json").read_text())
    assert len(cards(before)) == 4 and cards(before).items() <= cards(page).items() and len(cards(page)) == 6
    assert [item for item in data["rows"] if "lock" not in item] == old["rows"]
    assert [item for item in data["groups"] if item not in old["groups"]] == [
        {"kind": "tie", "label": "Averages not clearly apart", "plan_ids": [row["plan_id"] for row in data["rows"] if "lock" in row]}]
    assert "Some entries have a lock." in page and "It is not the best run." in page


def test_a_page_of_plans_with_a_lock_is_static_and_small(tmp_path):
    """12 plans of 20 runs. The page has the one script it always had and loads nothing."""
    cases, reg = [f"case-{number:03d}" for number in range(100)], tmp_path/"reg"
    for name in ("first test", "second test"):
        lock = LOCKS.build("cases-jsonl-v1", cases, name, {"conditions": [{"name": "pass", "source": "any", "test": "==", "value": "1"}]})
        for number in range(6):
            passed = [40 + 6 * number + seq % 5 for seq in range(20)]
            put(reg, plan(lock, runs(*passed, cases=100, tag=f"{name}{number}"), title=f"Model {number} on the {name}", setup=SETUP))
    result, page, _ = built(reg, tmp_path/"site")
    assert result["rows"] == 12 and len(marks(page)) == 240 and len(page.encode()) < 110_000
    assert page.lower().count("<script") == 1 and board._SCRIPT in page and page.count("</head>") == 1 and page.count("<main>") == 1
    assert not re.search(r"""(src|href)=["']https?://|url\(|@import""", page) and "—" not in page and "–" not in page
    assert "These entries have a lock." in page
    assert page.count("A case passes when the score <bdi>pass</bdi> is 1.") == 14


# Text from strangers.

MARKUP = """"><img src=x onerror=alert(1)></details><script>alert(2)</script>'&amp;<b>"""
UNSEEN = "\u202e\n\0\u200b\ufeff"


class Tags(HTMLParser):
    """The tags of a page with the names of their attributes."""

    def __init__(self, page):
        super().__init__()
        self.found = []
        self.feed(page)

    def handle_starttag(self, tag, attributes):
        self.found.append((tag, [name for name, _ in attributes]))

    def handle_endtag(self, tag):
        self.found.append(tag)


def stranger(name, any_text):
    """A plan with the text in every field that its maker is free to choose: name where a lock allows no unseen character."""
    conditions = [{"name": f"{name} score", "source": "any", "test": ">=", "value": "1"},
                  {"name": f"{name} label", "source": "human", "label_in": [any_text, f"{any_text} 2"]}]
    lock = LOCKS.build("inspect-log-v1", [f"{name[:60]} {number}" for number in range(3)], name, {"conditions": conditions}, tool_ref=name)
    setup = {"format": ledger.SETUP_FORMAT, "dataset": {"name": any_text, "version": any_text}, "harness": {"name": any_text, "version": any_text},
             "model": {"name": any_text}, "decoding": {any_text[:64]: any_text}, "notes": any_text}
    docs = []
    for title in ("A", "B"):
        manifest = GENERATOR.plan(lock, 2, argv=["python", any_text, title])
        manifest["metadata"]["tallylock_plan"].update(setup=setup, head=any_text[::-1])
        specs = [{"verdict": ["pass", "fail", "pass"], "exports": [f"{title}{seq}".encode()], "run_ref": f"{title}{seq}"} for seq in range(2)]
        doc = GENERATOR.doc(lock, specs, manifest=manifest, outputs=True)
        docs.append({**doc, "claim": claim_of(doc), "label": {"title": f"{title} {name} {title}", "submitted_by": name, "links": []}})
    return docs


def test_text_from_a_stranger_adds_no_tag_and_hides_nothing(tmp_path):
    """The page has the same tags with hostile text as with plain text of the same shape."""
    pages = {}
    for kind, change in (("hostile", lambda text: text), ("plain", lambda text: re.sub(r"[^\w ]", "x", text))):
        for doc in stranger(change(MARKUP), change(MARKUP + UNSEEN)):
            put(tmp_path/kind, doc, source=change("<b>x</b>"))
        result, pages[kind], data = built(tmp_path/kind, tmp_path/f"site-{kind}")
        assert (result["rows"], result["excluded"]) == (2, 0), data["could_not_verify"]
        assert data["rows"][0]["lock"]["name"] == change(MARKUP) and change(MARKUP + UNSEEN) in data["rows"][0]["argv"]
    page = pages["hostile"]
    assert Tags(page).found == Tags(pages["plain"]).found and len(cards(page)) == 2
    # The page shortens titles that end alike. These do not, so both show their whole text, in the title and in the comparison.
    assert all(html.unescape(card).count(f"{title} {MARKUP} {title}") == 1 for card in cards(page).values() for title in "AB")
    assert "<img" not in page and page.lower().count("<script") == 1 and "&lt;script&gt;alert(2)&lt;/script&gt;" in page
    assert gatewords.visible(page.replace("\n", "")) == page.replace("\n", "")
    assert r"\u{202E}\u{000A}\u{0000}\u{200B}\u{FEFF}" in page


def test_a_long_pass_rule_is_cut_short_and_says_so():
    condition = {"name": "acc", "source": "any", "test": "<", "value": "0.5"}
    label = {"name": "grade", "source": "human", "label_in": ["good", "fine", "ok", "<b>", "a", "b"]}
    words = [boardlock.passes_when({"profile": "langsmith-runs-v1", "pass_rule": {"conditions": rule}}) for rule in (
        [condition], [condition, label], [{**label, "label_in": ["good"]}], [condition] * 5, [condition] * 16)]
    assert [html.unescape(re.sub("</?bdi>", "", text)) for text in words] == [
        "A case passes when the score acc is below 0.5.",
        "A case passes when the score acc is below 0.5 and the human label grade is good, fine, ok, <b> or 2 more.",
        "A case passes when the human label grade is good.",
        "A case passes when " + ", ".join(["the score acc is below 0.5"] * 4) + " and 1 more condition holds.",
        "A case passes when " + ", ".join(["the score acc is below 0.5"] * 4) + " and 12 more conditions hold."]
    assert "&lt;b&gt;" in words[1]


@pytest.mark.parametrize("profile, conditions, words", [
    ("deepeval-test-run-v2", [("any", "==", "1")], "DeepEval says that it passed"), ("promptfoo-results-v1", [("any", "==", "1")], "promptfoo says that it passed"),
    # A rule of one's own that is nearly the same, and the default of a file that no tool wrote.
    ("deepeval-test-run-v2", [("automated", "==", "1")], "the automated score <bdi>success</bdi> is 1"),
    ("deepeval-test-run-v2", [("any", ">=", "1")], "the score <bdi>success</bdi> is at least 1"),
    ("deepeval-test-run-v1", [("any", "==", "1")], "the score <bdi>success</bdi> is 1"), ("cases-jsonl-v1", [("any", "==", "1")], "the score <bdi>pass</bdi> is 1")])
def test_a_lock_that_takes_the_verdict_of_the_tool_says_so(profile, conditions, words):
    name = "pass" if profile == "cases-jsonl-v1" else "success"
    rule = [{"name": name, "source": source, "test": test, "value": value} for source, test, value in conditions]
    assert boardlock.passes_when({"profile": profile, "pass_rule": {"conditions": rule}}) == f"A case passes when {words}."


def odd(kind, change):
    """A valid receipt file of one run whose plan facts were changed first. kind: plain, or with a lock."""
    manifest = GENERATOR.plan(lock_of(), 1) if kind == "lock" else GENERATOR.base.plan(1)
    manifest["metadata"]["tallylock_plan"]["setup"] = copy.deepcopy(SETUP)
    change(manifest["metadata"]["tallylock_plan"])
    if kind == "plain":
        return GENERATOR.base.Builder(None).doc([{"score": (7, 10)}], manifest=manifest, outputs=(1,))
    doc = GENERATOR.doc(lock_of(), runs(12), manifest=manifest, outputs=True)
    return {**doc, "claim": claim_of(doc)}


@pytest.mark.parametrize("edit, words", [({"head": 7}, "the commit of the plan is not text"), ({"setup": [1]}, "must hold a JSON object"),
                                         ({"setup": {"\u202e##[error]": 1}}, r"unknown field '\u202e##[error]'")])
@pytest.mark.parametrize("folder", [False, True])
@pytest.mark.parametrize("kind", ["plain", "lock"])
def test_a_plan_that_the_board_cannot_read_is_named_with_the_reason_and_the_rest_is_built(tmp_path, capsys, kind, folder, edit, words):
    """One bad entry never stops the board. Until 0.3.0 such a plain plan did, with an exception."""
    doc, reg = odd(kind, lambda info: info.update(edit)), tmp_path/"reg"
    repo = repo_of(tmp_path/"repo", doc)
    with pytest.raises(TallyLockError, match=re.escape(words)):
        registry.add_entry(reg, repo, doc["plan_id"], META, folder=folder)
    put(reg, plan(lock_of(), runs(12, 14), title="Good"))
    if folder:
        shutil.copytree(repo, reg/"entries"/doc["plan_id"])
        entry = {"format": registry.ENTRY_FORMAT, "plan_id": doc["plan_id"], "claim": doc["claim"], **META}
        (reg/"entries"/doc["plan_id"]/"entry.json").write_text(json.dumps(entry))
    else:
        put(reg, doc)
    result, page, _ = built(reg, tmp_path/"site")
    assert (result["rows"], result["excluded"]) == (1, 1) and list(cards(page)) == ["good"]
    left_out = page.split("Could not verify")[1]
    assert html.escape(words) in left_out and doc["plan_id"][:12] in left_out
    assert cli.main(["registry", "verify", str(reg), "--human"]) == 3
    assert f"- {doc['plan_id'][:8]}: " in capsys.readouterr().out


VECTORS = GENERATOR.OUT.parent/"receipt-file"
DAMAGED = "a timestamp of this plan is damaged or not genuine"


@pytest.mark.parametrize("name, good", [
    ("proofs-time-broken-signature-only", False), ("proofs-time-digest-beside-a-good-token", False),
    ("proofs-time-malformed-beside-a-good-token", False), ("proofs-time-verified-and-rejected-on-head-m", False),
    ("proofs-time-untrusted-beside-a-good-token", True), ("proofs-ots-pending-on-head-m", True), ("valid-twenty-attempts", True),
    ("valid-one-attempt", True), ("proofs-sample-real", True)])
def test_a_file_with_a_damaged_timestamp_is_not_shown(tmp_path, monkeypatch, name, good):
    """tallylock verify fails such a file, and the board gives that command to a visitor. No timestamp, or one of a service
    that TallyLock does not know, is no reason to refuse."""
    data = (VECTORS/name/"receipt.tallylock.json").read_bytes()
    if (VECTORS/name/"roots").is_dir():
        roots = (*rfc3161.trusted_roots(), *GENERATOR.base.roots_of(VECTORS/name))
        monkeypatch.setattr(rfc3161, "trusted_roots", lambda: roots)
    assert (receipt.verify_data(data, check_proofs=True)["code"] == 0) == good
    store(tmp_path/"reg", data)
    put(tmp_path/"reg", plan(lock_of(), runs(12, 14), title="Good"))
    result, page, _ = built(tmp_path/"reg", tmp_path/"site")
    assert (result["rows"], result["excluded"]) == ((2, 0) if good else (1, 1))
    assert (DAMAGED in page) != good and "good" in cards(page)


@pytest.mark.parametrize("kind", ["plain", "lock"])
@pytest.mark.parametrize("folder", [False, True])
def test_registry_add_refuses_a_plan_with_a_damaged_timestamp(tmp_path, kind, folder):
    doc, reg = odd(kind, lambda info: None), tmp_path/"reg"
    repo = repo_of(tmp_path/"repo", doc)
    token = repo/".tallylock"/"plans"/doc["plan_id"]/"ledger-head-1.example.org.tsr"
    token.write_bytes(b"not a token")
    with pytest.raises(TallyLockError, match=DAMAGED):
        registry.add_entry(reg, repo, doc["plan_id"], META, folder=folder)
    assert not (reg/"entries").exists()
    token.unlink()
    registry.add_entry(reg, repo, doc["plan_id"], META, folder=folder)
    if folder:
        (reg/"entries"/doc["plan_id"]/token.relative_to(repo)).write_bytes(b"not a token")
        assert reasons(reg) == [DAMAGED]


@pytest.mark.parametrize("deep", ["[" * 20000 + "]" * 20000, '{"":' * 12000 + "1" + "}" * 12000], ids=["lists", "objects"])
@pytest.mark.parametrize("folder", [False, True])
def test_a_file_that_is_nested_too_deep_is_named_and_stops_nothing(tmp_path, folder, deep):
    """Every file of an entry comes from a stranger. Each of them in turn holds JSON that the parser gives up on."""
    reg, doc = tmp_path/"reg", plan(lock_of(), runs(12, 14), title="Bad", setup=SETUP)
    put(reg, odd("plain", lambda info: None))
    registry.add_entry(reg, repo_of(tmp_path/"repo", doc), doc["plan_id"], META, folder=folder)
    target = reg/"entries"/doc["plan_id"]
    files = sorted(path for path in target.rglob("*") if path.is_file())
    assert target/"entry.json" in files and len(files) == 2 or folder and len(files) > 8

    def refused():
        items = {item["plan_id"]: item for item in registry.verify_registry(reg)["entries"]}
        assert not items[doc["plan_id"]]["ok"] and items[doc["plan_id"]]["reason"]
        result, page, _ = built(reg, tmp_path/"site")
        assert (result["rows"], result["excluded"]) == (1, 1) and doc["plan_id"][:12] in page
    for path in files:
        saved = path.read_bytes()
        path.write_text(deep)
        refused()
        path.write_bytes(saved)
    assert reasons(reg) == [None, None]
    if not folder:
        receipt_file = target/registry.RECEIPT_FILE
        whole = json.loads(receipt_file.read_text())
        for field, value in (("plan", deep), ("ledger", [deep, *whole["ledger"][1:]])):
            receipt_file.write_text(json.dumps({**whole, field: value}))
            refused()


@pytest.mark.parametrize("folder", [False, True])
@pytest.mark.parametrize("char", ["\u202e", "\x1b", "\0", "\u200b", "\u00ad"])
def test_a_link_with_a_character_that_nobody_sees_is_refused(tmp_path, char, folder):
    link, doc, reg = f"https://example.org/{char}gro.elpmaxe", plan(lock_of(), runs(12, 14)), tmp_path/"reg"
    repo = repo_of(tmp_path/"repo", doc)
    with pytest.raises(TallyLockError, match="links must be http or https addresses without hidden characters"):
        registry.add_entry(reg, repo, doc["plan_id"], {**META, "links": [link]}, folder=folder)
    assert not (reg/"entries").exists()
    registry.add_entry(reg, repo, doc["plan_id"], META, folder=folder)
    path = reg/"entries"/doc["plan_id"]/"entry.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "links": [link]}))
    assert reasons(reg) == ["links must be http or https addresses without hidden characters"]
    result, page, _ = built(reg, tmp_path/"site")
    assert (result["rows"], result["excluded"]) == (0, 1) and char not in page


ODD = [None, 5, -1, 2**53 - 1, True, "", "\u202e\n\0", "a" * 5000, [], [None], {}, {"a": 1}, {"name": 5}]


@pytest.mark.parametrize("path", ["head", "setup", "unknown", "setup.dataset", "setup.harness", "setup.model", "setup.decoding",
                                  "setup.prompt_template_sha256", "setup.dataset.name", "setup.model.name", "setup.decoding.temperature"])
@pytest.mark.parametrize("kind", ["plain", "lock"])
def test_no_value_in_a_plan_can_stop_the_registry_or_the_board(tmp_path, kind, path):
    """A receipt file passes its own checks with many of them. Each is shown or left out with a reason, next to a good entry
    that it is compared with."""
    *parents, field = path.split(".")
    for number, value in enumerate(ODD):
        def change(info):
            for part in parents:
                info = info[part]
            info[field] = value
        reg = tmp_path/f"reg-{number}"
        good, doc = odd(kind, lambda info: None), odd(kind, change)
        put(reg, good)
        put(reg, doc)
        items = {item["plan_id"]: item for item in registry.verify_registry(reg)["entries"]}
        item = items[doc["plan_id"]]
        assert items[good["plan_id"]]["ok"] and (item["ok"] or item["reason"]), value
        assert built(reg, tmp_path/f"site-{number}")[0]["rows"] == 1 + item["ok"], value


@pytest.mark.parametrize("name", EVIL)
def test_the_registry_and_board_commands_print_hostile_text_without_its_effect(tmp_path, capfd, name):
    from test_terminal import SHOWN
    manifest = GENERATOR.plan(lock_of(), 2, argv=["python", name])
    manifest["metadata"]["tallylock_plan"].update(setup={"decoding": {name[:64]: name}}, head=name)
    doc = GENERATOR.doc(lock_of(), runs(12, 13), manifest=manifest, outputs=True)
    doc["claim"] = claim_of(doc)
    # A folder with a control character in its name is refused, in clean words too.
    repo, site = repo_of(tmp_path/"repo", doc), tmp_path/(f"{name} site" if name.isprintable() else "site")
    reg, title = tmp_path/(name if name.isprintable() else "reg"), "##[error]x ::error::y"
    code, text = shown(capfd, "registry", "add", reg, repo, doc["plan_id"], "--title", title, "--trust", "declared", "--submitted-by", "x")
    assert code == 0 and doc["claim"] in text and "Added" in text, text
    for argv in (["registry", "verify", reg], ["registry", "migrate", reg, "--dry-run"], ["board", reg, "--out", site]):
        assert shown(capfd, *argv)[0] == 0, argv
    unreadable = copy.deepcopy(manifest)
    unreadable["metadata"]["tallylock_plan"]["setup"] = {name: 1}
    bad = GENERATOR.doc(lock_of(), runs(12, 13), manifest=unreadable, outputs=True)
    put(reg, {**bad, "claim": claim_of(bad)})
    code, text = shown(capfd, "registry", "verify", reg)
    assert code == 3 and "1 entries checked, 1 failed" in text and "unknown field" in text
    assert SHOWN[name].split("x", 1)[1][:12] in text.replace("\\\\", "\\")


# Why the board does not use the whole noise rule (docs/METHODS.md, "Two models on the Receipts Board").

def equally_good(rng, cases, alike):
    """The pass chance of every case for two models with the same true pass rate of 0.75. 3 in 10 cases are flaky. A share of
    the cases is alike in both models; the chances of the others are dealt out anew."""
    flaky = cases * 3 // 10
    chances = [1.0] * (cases * 3 // 4 - flaky // 2) + [(k + .5) / flaky for k in range(flaky)]
    chances += [0.0] * (cases - len(chances))
    rng.shuffle(chances)
    rest = [k for k in range(cases) if rng.random() >= alike]
    dealt = [chances[k] for k in rest]
    rng.shuffle(dealt)
    other = dict(enumerate(chances)) | dict(zip(rest, dealt))
    return chances, [other[k] for k in range(cases)]


@pytest.mark.parametrize("runs_a_side, alike, trials", [(5, 0, 40), (10, 0, 150), (20, 0, 150), (20, .9, 150)])
def test_two_equally_good_models_are_seldom_called_apart_and_the_whole_noise_rule_would_do_it_nearly_always(runs_a_side, alike, trials):
    """Do not "correct" _between to noise.pass_rate: its tests on single cases ask whether any case got worse, and between
    two different models some case almost always did."""
    rng, apart, whole = random.Random(f"{runs_a_side} runs, {alike} alike"), 0, 0
    for _ in range(trials):
        sides = [[[int(rng.random() < chance) for chance in chances] for _ in range(runs_a_side)] for chances in equally_good(rng, 400, alike)]
        upper, lower = sorted(sides, key=lambda side: -sum(map(sum, side)))
        rows = [{"_scores": [Fraction(sum(run), 400) for run in side]} for side in (upper, lower)]
        apart += boardlock._between(*rows) == "apart"
        whole += noise.pass_rate(upper, lower, "0", [str(k) for k in range(400)])["state"] == "worse"
    assert apart <= .12 * trials and whole >= .8 * trials
