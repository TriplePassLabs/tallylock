"""Receipt files: export, the strict verifier, its ordered reasons, the claim row and the shared vectors."""
from decimal import ROUND_DOWN, ROUND_UP, Clamped, Context, Inexact, Rounded, Subnormal, Underflow, localcontext
from fractions import Fraction
import hashlib
import importlib.util
from itertools import accumulate
import json
from pathlib import Path
import re
import sys
import unicodedata

import pytest

from tallylock import canonical, cli, ledger, receipt, render, rfc3161, tally
from tallylock.errors import TallyLockError
from test_chain import cache_for
from test_ledger import FakeGit, Project, bitcoin_submit, crash_after_seal, ledger_lines, rewrite, three_runs
from test_rfc3161 import Forge


VECTORS = Path(__file__).parent/"vectors"
CASES = VECTORS/"receipt-file"
CASE_DIRS = sorted(path for path in CASES.iterdir() if path.is_dir())
HOSTILE = [Context(rounding=ROUND_DOWN), Context(prec=5, rounding=ROUND_UP), Context(Emax=9, Emin=-9),
           Context(traps=[Inexact, Rounded, Clamped, Subnormal, Underflow]),
           Context(prec=3, rounding=ROUND_DOWN, Emax=9, Emin=-9, capitals=0, traps=[Inexact, Rounded])]


def _load_generator(name="make_receipt_vectors"):
    spec = importlib.util.spec_from_file_location(name, VECTORS/f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


GENERATOR = _load_generator()


@pytest.mark.parametrize("case", CASE_DIRS, ids=lambda path: path.name)
def test_every_vector_gives_its_expected_rows(case):
    assert GENERATOR.verdict(case) == json.loads((case/"expected.json").read_text())


def test_vector_corpus_covers_every_category_and_reason():
    names = [case.name for case in CASE_DIRS]
    counts = {kind: sum(name.startswith(kind + "-") for name in names)
              for kind in ("valid", "invalid", "unsupported", "claim", "proofs", "budget", "outputs")}
    assert sum(counts.values()) == len(names) and all(counts.values())
    reasons = {json.loads((case/"expected.json").read_text())["reason"] for case in CASE_DIRS}
    assert reasons == {None, "too_large", "malformed", "plan_invalid", "unsupported", "duplicated", "removed",
                       "reordered", "edited", "too_many", "receipt_invalid", "artifact_mismatch", "head_invalid",
                       "label_invalid"}
    stages = {json.loads((case/"expected.json").read_text())["stage"] for case in CASE_DIRS}
    assert stages == {None, *range(1, 22)}


def test_vectors_regenerate_byte_identical(tmp_path):
    GENERATOR.generate(tmp_path/"out")
    fresh = {path.relative_to(tmp_path/"out"): path for path in (tmp_path/"out").rglob("*") if path.is_file()}
    committed = {path.relative_to(CASES): path for path in CASES.rglob("*") if path.is_file() and path.name != "README.md"}
    assert sorted(fresh) == sorted(committed)
    assert [name for name in fresh if fresh[name].read_bytes() != committed[name].read_bytes()] == []


def test_unicode_tables_regenerate_byte_identical():
    table = _load_generator("make_casefold_table")
    if unicodedata.unidata_version != table.VERSION:
        pytest.skip(f"the tables pin Unicode {table.VERSION}, not this Python's {unicodedata.unidata_version}")
    # The last line is the stamp of the page. tests/js/gen/make_sw.mjs adds it.
    page = re.sub(r"export const P_[0-9a-f]{8} = true; // see version\.js\n\Z", "", table.OUT.read_text(encoding="utf-8"))
    assert table.render() == page
    assert table.render_python() == table.PY_OUT.read_text(encoding="utf-8")
    # The page's list of unassigned code points is packed as steps. The page's own tests unpack the folding.
    packed = re.findall(r"\d+", table.render().partition("UNASSIGNED = [")[2].partition("]")[0])
    assert list(accumulate(map(int, packed))) == [code for pair in table.unassigned() for code in pair]


def test_claim_decimals_compare_as_thousandths():
    doc = json.loads(GENERATOR.materialize(CASES/"valid-full-plan"))
    doc["claim"] = doc["claim"].replace("0.742 best", "000.742 best", 1)
    report = receipt.verify_bytes(GENERATOR.encode(doc))
    assert report["code"] == 0 and report["claim"]["state"] == "match"
    doc["claim"] = doc["claim"].replace("000.742 best", "000.743 best", 1)
    report = receipt.verify_bytes(GENERATOR.encode(doc))
    assert report["code"] == 3 and report["claim"]["reasons"] == [{"field": "best", "claimed": "000.743", "actual": "0.742"}]


def test_claim_math_ignores_hostile_decimal_contexts():
    samples = [[Fraction(1, 2000)], [Fraction(2, 1000), Fraction(3, 1000)], [Fraction(5, 2000), Fraction(7, 2000)],
               *([Fraction((k * 37) % 101, 100) for k in range(1, df + 2)] for df in (1, 2, 30, 31, 39, 40, 120, 500))]

    def outputs():
        rows = []
        for values in samples:
            stats = tally.statistics(values)
            entries = [{"outcome": "completed", "score": {"numerator": v.numerator, "denominator": v.denominator}}
                       for v in values]
            summary = tally._summary("ab" * 32, 1, [{**entry, "format": ledger.LEDGER_FORMAT} for entry in entries])
            rows.append((str(stats["half_width"]), str(stats["sd"]), summary["interval"], tally._fields(summary, 1)))
        return rows

    baseline = outputs()
    files = [GENERATOR.materialize(CASES/name) for name in ("claim-boundary-half-even-down",
             "claim-boundary-mean-half-even", "claim-boundary-best-half-even-up", "claim-df-30", "claim-df-31",
             "claim-one-scored-attempt", "valid-failed-attempt")]
    reports = [receipt.verify_bytes(data) for data in files]
    for context in HOSTILE:
        with localcontext(context):
            assert outputs() == baseline
            assert [receipt.verify_bytes(data) for data in files] == reports
    assert all(report["claim"]["state"] == "match" for report in reports)


def test_negative_zero_and_non_integers_are_rejected_as_text():
    for text in (b"-0", b"[-0]", b'{"a":-0}', b"1.0", b"1e2", b"9007199254740992", b"-9007199254740992"):
        with pytest.raises(TallyLockError):
            canonical.loads(text)
    assert canonical.loads(b"[0,-1,9007199254740991,-9007199254740991]") == [0, -1, 2**53 - 1, -(2**53 - 1)]


def test_booleans_never_pass_as_integers(tmp_path):
    assert not ledger.is_int(True) and not ledger.is_int(False) and ledger.is_int(0)
    assert not ledger.same(True, 1) and ledger.same({"a": [1]}, {"a": [1]})
    project, plan, _ = three_runs(tmp_path)
    entries = [canonical.loads(line[:-1]) for line in ledger_lines(plan)]
    assert ledger.entry_problem({**entries[1], "exit_code": True}, plan.plan_id) == "exit_code"
    assert ledger.entry_problem({**entries[0], "score": {"numerator": True, "denominator": 1}}, plan.plan_id) == "score"
    assert ledger.attempt_problem({"format": ledger.ATTEMPT_FORMAT, "exit_code": 0, "duration_ms": False,
                                   "score": None, "argv": ["x"]}) == "duration_ms"
    manifest = ledger.load_plan(project.repo, plan.plan_id)
    info = manifest["metadata"]["tallylock_plan"]
    assert ledger.plan_problem({"metadata": {"tallylock_plan": {**info, "plan_number": True}}}) == "plan_number"
    # The failed run exited 1; a rechained ledger saying true used to compare equal to it.
    forged, previous = [], None
    for entry in entries:
        entry = {**entry, "prev_sha256": previous}
        if entry["seq"] == 2:
            entry["exit_code"] = True
        data = canonical.dumps(entry)
        forged.append(data + b"\n")
        previous = hashlib.sha256(data).hexdigest()
    rewrite(plan, forged)
    with pytest.raises(ledger.LedgerError) as error:
        ledger.verify_ledger(project.repo, plan.plan_id)
    assert error.value.kind == "malformed"


def test_export_round_trip_matches_the_directory(tmp_path):
    project, plan, _ = three_runs(tmp_path)
    out = tmp_path/"plan.tallylock.json"
    label = receipt.make_label("Three runs", "Tester", ["https://example.com/run"])
    report = receipt.export(project.repo, plan.plan_id, out, label=label)
    assert report["out"] == str(out) and report["bytes"] == out.stat().st_size
    checked = ledger.verify_ledger(project.repo, plan.plan_id)
    verdict = receipt.verify_file(out)
    assert verdict["integrity"] == "intact" and verdict["code"] == 0 and verdict["claim"]["state"] == "match"
    assert verdict["attempts_in_file"] == checked["entries"] == 3 and verdict["max_attempts"] == 100
    assert verdict["completeness"] == receipt.completeness(3, 100) and verdict["consistency"] == receipt.CONSISTENT
    assert verdict["label"] == label and verdict["artifacts"]["other"] == receipt.NOT_INCLUDED
    summary, repo = tally.plan_summary(project.repo, plan.plan_id), tally.repo_summary(project.repo)
    doc = json.loads(out.read_bytes())
    assert doc["claim"] == tally.format_claim(summary, repo)
    assert doc["plan"].encode() == (plan.directory/"manifest.json").read_bytes()
    assert [line.encode() + b"\n" for line in doc["ledger"]] == ledger_lines(plan)
    assert [item["result"].encode() for item in doc["attempts"]] == [
        (plan.directory/"attempts"/f"run-{n}"/"result.json").read_bytes() for n in (1, 2, 3)]
    assert doc["attempts"][1]["score_artifact"] is not None  # the failed run printed a score; it is kept, not averaged
    assert all(item["outputs"] is None for item in doc["attempts"]) and doc["heads"] == []
    assert receipt.build(project.repo, plan.plan_id, label=label)[0] == out.read_bytes()


def test_export_default_name_never_overwrites(tmp_path, monkeypatch):
    project, plan, _ = three_runs(tmp_path)
    monkeypatch.chdir(tmp_path)
    report = receipt.export(project.repo, plan.plan_id)
    out = tmp_path/f"{plan.plan_id[:8]}.tallylock.json"
    assert report["out"] == str(out) and out.is_file()
    assert json.loads(out.read_bytes())["label"] == {"title": f"TallyLock plan {plan.plan_id[:8]}",
                                                     "submitted_by": "not stated", "links": []}
    before = out.read_bytes()
    with pytest.raises(TallyLockError):
        receipt.export(project.repo, plan.plan_id)
    assert out.read_bytes() == before


@pytest.mark.parametrize("room", ["records", "file"])
def test_too_large_export_exits_four_and_writes_nothing(tmp_path, monkeypatch, room):
    project, plan, _ = three_runs(tmp_path)
    records = sum((plan.directory/"attempts"/f"run-{n}"/"records.jsonl").stat().st_size for n in (1, 2, 3))
    monkeypatch.setattr(receipt, "MAX_FILE_BYTES", records - 1 if room == "records" else records + 10)
    target = tmp_path/"out"
    target.mkdir()
    with pytest.raises(TallyLockError) as error:
        receipt.export(project.repo, plan.plan_id, target/"big.tallylock.json")
    assert error.value.code == 4 and error.value.message.startswith("too_large")
    assert list(target.iterdir()) == []


@pytest.mark.parametrize("profile, scorer", [("trace-v1", "recorded-only-v1"), ("trace-v1", "fixture-exact-v1")])
def test_unsupported_plans_are_refused_with_exit_four(tmp_path, profile, scorer):
    data = canonical.dumps(GENERATOR.plan(3, profile=profile, scorer=scorer))
    plan_id = hashlib.sha256(data).hexdigest()
    directory = tmp_path/".tallylock"/"plans"/plan_id
    directory.mkdir(parents=True)
    (directory/"manifest.json").write_bytes(data)
    with pytest.raises(TallyLockError) as error:
        receipt.export(tmp_path, plan_id, tmp_path/"x.json")
    assert error.value.code == 4 and error.value.message.startswith("unsupported")
    assert not (tmp_path/"x.json").exists()


def test_recovered_lines_are_exported_and_reported(tmp_path):
    project = Project(tmp_path, [{"stdout": "tallylock: score=1/4\n"}, {"exit": 3}, {"stdout": "tallylock: score=1\n"}])
    plan = project.plan(max_attempts=5)
    project.run(plan)
    crash_after_seal(project, plan)
    ledger.recover(project.repo, plan.plan_id)
    project.run(plan)
    out = tmp_path/"r.json"
    receipt.export(project.repo, plan.plan_id, out)
    verdict = receipt.verify_file(out)
    assert verdict["integrity"] == "intact" and verdict["recovered"] == [2]
    assert verdict["completeness"] == receipt.completeness(3, 5)
    assert verdict["recovered"] == ledger.verify_ledger(project.repo, plan.plan_id)["recovered"]


def test_embedded_cores_over_eight_mib_are_rejected_at_their_stage():
    doc = json.loads(GENERATOR.materialize(CASES/"valid-one-attempt"))
    big_plan = {**doc, "plan": doc["plan"] + " " * receipt.MAX_CORE_BYTES}
    report = receipt.verify_bytes(GENERATOR.encode(big_plan))
    assert (report["reason"], report["stage"], report["code"]) == ("plan_invalid", 5, 2)
    attempts = [{**doc["attempts"][0], "result": doc["attempts"][0]["result"] + " " * receipt.MAX_CORE_BYTES}]
    report = receipt.verify_bytes(GENERATOR.encode({**doc, "attempts": attempts}))
    assert (report["reason"], report["stage"], report["code"]) == ("receipt_invalid", 15, 2)


@pytest.fixture
def stamped(tmp_path, monkeypatch):
    """Three runs, a TSA reply from a synthetic test TSA and a Bitcoin-attested OTS proof on chosen heads."""
    forge = Forge(label="Receipt")
    monkeypatch.setattr(rfc3161, "trusted_roots", lambda: (forge.root,))

    def post(url, body, **kwargs):
        digest, size = body[24:56], body[57]
        return forge.reply(digest, nonce=int.from_bytes(body[58:58 + size], "big"))

    def make(*seqs):
        project, plan, _ = three_runs(tmp_path)
        headers = []
        for seq in seqs:
            ledger.anchor_head(project.repo, plan.plan_id, seq=seq, submit=bitcoin_submit(headers))
            ledger.timestamp_head(project.repo, plan.plan_id, seq=seq, tsas=["https://tsa.one.test/tsr"], post=post)
        out = tmp_path/"stamped.tallylock.json"
        receipt.export(project.repo, plan.plan_id, out)
        return out, cache_for({1: headers[0]}, tip_height=6)
    return make


def test_proofs_on_the_latest_head_are_checked(stamped):
    out, cache = stamped(3)
    plain = receipt.verify_file(out, check_proofs=True)
    assert plain["code"] == 0 and plain["time"]["state"] == "checked" and plain["time"]["seq"] == 3
    assert plain["bitcoin"]["state"] == "insufficient_chain" and plain["bitcoin"]["checked_against"] is None
    assert "existed by" in plain["consistency"]
    cached = receipt.verify_file(out, check_proofs=True, chain_cache=cache)
    assert cached["code"] == 0 and cached["bitcoin"]["state"] == "anchored" and cached["bitcoin"]["seq"] == 3
    unchecked = receipt.verify_file(out)
    assert unchecked["time"] == {"state": "not_checked"} and unchecked["consistency"] == receipt.CONSISTENT


def test_a_proof_on_an_older_head_only_never_reads_as_current(stamped):
    out, cache = stamped(2)
    report = receipt.verify_file(out, check_proofs=True, chain_cache=cache)
    assert report["integrity"] == "intact" and report["code"] == 3
    assert report["time"]["state"] == "older_head" and report["bitcoin"]["state"] == "older_head"
    assert report["time"]["text"].endswith(". Attempt 3 has no checked proof in this file.")
    assert report["consistency"] == receipt.CONSISTENT


def test_a_proof_moved_to_another_head_is_a_mismatch(stamped):
    out, _ = stamped(3)
    doc = json.loads(out.read_bytes())
    doc["heads"][0]["seq"] = 2
    out.write_bytes(GENERATOR.encode(doc))
    report = receipt.verify_file(out, check_proofs=True)
    assert report["integrity"] == "intact" and report["code"] == 2 and report["time"]["state"] == "mismatch"
    assert (report["proof_mismatch_kind"], report["proof_mismatch_seq"]) == ("tsr_imprint", 2)
    doc["heads"][0]["tsr"] = []
    out.write_bytes(GENERATOR.encode(doc))
    report = receipt.verify_file(out, check_proofs=True)
    assert report["code"] == 2 and (report["proof_mismatch_kind"], report["proof_mismatch_seq"]) == ("ots_digest", 2)


def test_an_unreadable_ots_proof_could_not_be_checked(stamped):
    out, cache = stamped(3)
    doc = json.loads(out.read_bytes())
    doc["heads"][0]["ots"] = GENERATOR.b64(b"not an OpenTimestamps proof")
    out.write_bytes(GENERATOR.encode(doc))
    report = receipt.verify_file(out, check_proofs=True, chain_cache=cache)
    assert report["integrity"] == "intact" and report["code"] == 2
    assert "could not be checked" in report["proof_mismatch"] and "does not match" not in report["proof_mismatch"]
    assert (report["proof_mismatch_kind"], report["proof_mismatch_seq"]) == ("ots_unreadable", 3)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path/"repo"
    root.mkdir()
    monkeypatch.setattr(cli, "_repo", lambda: root)
    monkeypatch.setattr(ledger, "_git", FakeGit())
    return root


def call(capsys, *argv):
    code = cli.main(list(argv))
    out = capsys.readouterr().out
    return code, out


def recorded(capsys):
    code, out = call(capsys, "run", "--json", "--no-anchor", "--repeat", "3", "--",
                     sys.executable, "-c", "import sys; print(f'tallylock: score=0.{sys.argv[1]}')", "{seed}")
    assert code == 0
    return json.loads(out)["plan_id"]


def test_cli_export_receipt_and_verify_file(repo, tmp_path, capsys, monkeypatch):
    plan = recorded(capsys)
    out = tmp_path/"one.tallylock.json"
    code, text = call(capsys, "export", "--json", plan[:8], "--format", "receipt", "--out", str(out),
                      "--label-title", "My eval", "--label-submitted-by", "Chris", "--label-link", "https://example.com")
    exported = json.loads(text)
    assert code == 0 and exported["kind"] == "receipt" and exported["attempts_in_file"] == 3 and out.is_file()
    assert json.loads(out.read_bytes())["label"] == {"title": "My eval", "submitted_by": "Chris",
                                                     "links": ["https://example.com"]}
    code, text = call(capsys, "verify", "--json", str(out))
    report = json.loads(text)
    assert code == 0 and report["format"] == receipt.REPORT_FORMAT and report["integrity"] == "intact"
    assert report["time"]["state"] == "no_proof" and report["bitcoin"]["state"] == "no_proof"
    code, text = call(capsys, "verify", "--human", str(out))
    assert code == 0 and text.startswith("3 runs that fit together, but with no checked time.\n")
    assert "This record is number 1 in the folder that it comes from" in text and "Label supplied by the file, not checked" in text
    monkeypatch.chdir(tmp_path)
    code, text = call(capsys, "export", "--json", plan[:8], "--format", "receipt")
    assert code == 0 and (tmp_path/f"{plan[:8]}.tallylock.json").is_file()


SAMPLE = Path(__file__).resolve().parents[1]/"web/verify/sample.tallylock.json"


def damaged(tmp_path, *which, at=0):
    """The sample receipt with one changed character in each token named as (attempt, number)."""
    doc = json.loads(SAMPLE.read_text())
    for seq, number in which:
        token = doc["heads"][seq - 1]["tsr"][number - 1]
        at %= len(token)
        doc["heads"][seq - 1]["tsr"][number - 1] = token[:at] + ("B" if token[at] == "A" else "A") + token[at + 1:]
    path = tmp_path/"damaged.tallylock.json"
    path.write_text(json.dumps(doc))
    return path


def test_a_person_sees_every_timestamp_that_does_not_check_out(tmp_path, capsys):
    def line(seq, number):
        return (f"A timestamp in this file does not check out: timestamp {number} of attempt {seq} is not a readable timestamp "
                "reply (malformed).")
    other = "The time below comes from another timestamp, and that one checks out."

    def shown(*which):
        code, text = call(capsys, "verify", "--human", str(damaged(tmp_path, *which)))
        lines = text.splitlines()
        assert (code, lines[0]) == ((3, render._VERDICTS["timestamp"]) if which else
                                    (0, "These 5 runs have not changed since 8 November 2026."))
        end = next(index for index, item in enumerate(lines) if item.startswith("Plan "))
        assert lines[end - 1].startswith("Label supplied by the file, not checked: ")  # What is wrong comes before it.
        return lines[2 if which else 6:end - 1], next(item for item in lines if item.startswith("Time (RFC 3161): "))
    assert shown() == ([], shown((3, 1))[1])
    assert shown((3, 1))[0] == [line(3, 1), other]
    lines, time = shown((5, 1))
    assert lines == [line(5, 1), other] and time.startswith("Time (RFC 3161): Attempts 1 to 5 signed at") and "DigiCert" in time
    lines, time = shown((5, 1), (5, 2))
    assert lines == [line(5, 1), line(5, 2), other] and "Attempt 5 has no checked proof in this file" in time
    every = [(seq, number) for seq in range(1, 6) for number in (1, 2)]
    lines, time = shown(*every)
    assert lines == [*(line(*item) for item in every[:5]), "5 more do not check out either."]
    assert time == "Time (RFC 3161): No timestamp token in this file passed its check."
    assert shown(*every[:6])[0][5:] == ["1 more does not check out either.", other]


def test_a_timestamp_with_a_changed_signature_is_named_as_that(tmp_path, capsys):
    code, text = call(capsys, "verify", "--human", str(damaged(tmp_path, (4, 1), at=-12)))
    assert code == 3 and "timestamp 1 of attempt 4 has a signature that is not valid (signature)." in text


FAILS = ("malformed", "rejected", "digest", "binding", "signature", "expired")
NOT_JUDGED = ("untrusted", "unsupported")


@pytest.fixture(scope="module")
def signed():
    """A test service, a receipt file of three runs with its good token on the latest head, and that head's digest."""
    forge = Forge(label="Receipt")
    doc = GENERATOR.Builder(forge).doc([{"score": (1, 2)}, {"exit": 1}, {"score": (3, 4)}], heads=(3,))
    return forge, doc, hashlib.sha256(doc["ledger"][2].encode()).digest()


def with_token(signed, kind, *, good=True, change=None):
    """The report on that file with one more token, which fails its check with this kind."""
    forge, doc, digest = signed
    doc = json.loads(json.dumps(doc))
    head = doc["heads"][0]
    head["tsr"] = (head["tsr"] if good else []) + [GENERATOR.b64(forge.failing(kind, digest))]
    if change is not None:
        change(doc)
    report = receipt.verify_data(GENERATOR.encode(doc), check_proofs=True, roots=[forge.root])
    assert [item["reason"] for item in report["time"].get("tokens", [])] in ([None, kind], [kind], [])
    return report


@pytest.mark.parametrize("kind", FAILS)
def test_a_damaged_or_forged_timestamp_fails_the_check_also_beside_a_good_one(signed, kind):
    beside, alone = with_token(signed, kind), with_token(signed, kind, good=False)
    assert (beside["code"], beside["integrity"], beside["claim"]["state"]) == (3, "intact", "match")
    assert beside["time"]["state"] == "checked" and alone["time"]["state"] == "not_verified" and alone["code"] == 3


@pytest.mark.parametrize("kind", NOT_JUDGED)
def test_a_timestamp_that_this_check_cannot_judge_does_not_fail_it(signed, kind):
    assert with_token(signed, kind)["code"] == with_token(signed, kind, good=False)["code"] == 0


def test_every_kind_either_fails_the_check_or_is_not_judged():
    assert {*FAILS, *NOT_JUDGED} == set(render._TOKEN_WORDS)


def test_a_damaged_timestamp_never_hides_a_worse_result(signed, monkeypatch):
    def claim(doc):
        doc["claim"] = doc["claim"].replace("0.750 best", "0.751 best")
    report = with_token(signed, "signature", change=claim)
    assert (report["code"], report["claim"]["state"]) == (3, "mismatch")
    unreadable = with_token(signed, "signature", change=lambda doc: doc["heads"][0].update(ots=GENERATOR.b64(b"not a proof")))
    assert (unreadable["code"], unreadable["proof_mismatch_kind"]) == (2, "ots_unreadable")
    doc = json.loads((VECTORS/"claims"/"import-i5-aggregate"/"receipt.tallylock.json").read_text())
    doc["heads"] = [{"seq": 1, "ots": None, "tsr": [GENERATOR.b64(b"not a reply")]}]
    report = receipt.verify_data(GENERATOR.encode(doc), check_proofs=True)
    assert (report["code"], report["time"]["tokens"][0]["reason"], report["import"]["state"]) == (2, "malformed", "inconsistent")
    # The good token takes two signature checks and the damaged one takes one, so the next token is over the limit.
    monkeypatch.setattr(rfc3161, "MAX_SIGNATURE_CHECKS", 3)
    forge, _, digest = signed
    stopped = with_token(signed, "signature",
                         change=lambda doc: doc["heads"][0]["tsr"].append(GENERATOR.b64(forge.reply(digest))))
    assert (stopped["code"], stopped["time"]["state"]) == (4, "unsupported")


def test_every_kind_of_bad_timestamp_has_the_same_words_here_and_on_the_page():
    page = (SAMPLE.parent/"proofs.js").read_text()
    words = re.search(r"const TOKEN_WORDS = \{\n(.*?)\n\};", page, re.DOTALL)[1]
    assert dict(re.findall(r"^  (\w+): '(.*)',$", words, re.MULTILINE)) == render._TOKEN_WORDS
    # A file holds no nonce, and an imprint ends the check of the whole file.
    kinds = set(re.findall(r"_fail\(\"(\w+)\"", Path(rfc3161.__file__).read_text()))
    assert kinds - {"nonce", "imprint"} == set(render._TOKEN_WORDS)


def test_a_proof_that_no_block_holds_yet_is_normal_and_the_way_on_is_named(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("tallylock.headers.observe", lambda *a, **k: pytest.fail("nothing to ask for"))
    path = tmp_path/"young.tallylock.json"
    path.write_bytes(GENERATOR.materialize(CASES/"claim-null"))
    code, text = call(capsys, "verify", "--online", "--human", str(path))
    line = next(item for item in text.splitlines() if item.startswith("Bitcoin: "))
    assert code == 3 and "(pending). This is normal for some hours after a run. Later, run tallylock refresh" in line
    assert text.splitlines()[-1].startswith("Exit 3 because: the Bitcoin check you asked for did not confirm attempt ")
    assert "export the file again" in line


def test_cli_verify_file_reports_broken_and_refuses_folder_options(repo, tmp_path, capsys):
    plan = recorded(capsys)
    out = tmp_path/"one.tallylock.json"
    assert call(capsys, "export", "--json", plan[:8], "--format", "receipt", "--out", str(out))[0] == 0
    doc = json.loads(out.read_bytes())
    doc["claim"] = doc["claim"].replace(" runs;", " runs; ")
    tampered = tmp_path/"tampered.tallylock.json"
    tampered.write_bytes(GENERATOR.encode(doc))
    code, text = call(capsys, "verify", "--json", str(tampered))
    assert code == 3 and json.loads(text)["claim"]["state"] == "not_a_claim"
    doc["label"]["links"] = ["javascript:alert(1)"]
    tampered.write_bytes(GENERATOR.encode(doc))
    code, text = call(capsys, "verify", "--human", str(tampered))
    assert code == 2 and text.startswith(
        "This file is damaged or not complete: its label is not in the right form (label_invalid at label.links).\n")
    code, text = call(capsys, "verify", "--json", "--policy", "anchored", str(out))
    assert code == 2 and "receipt folders" in json.loads(text)["errors"][0]["message"]


def test_cli_export_options_keep_bundle_and_intoto_rules(repo, tmp_path, capsys, monkeypatch):
    plan = recorded(capsys)
    code, text = call(capsys, "export", "--json", plan[:8])
    assert code == 2 and "--out" in json.loads(text)["errors"][0]["message"]
    code, text = call(capsys, "export", "--json", plan[:8], "--out", str(tmp_path/"b"), "--label-title", "x")
    assert code == 2 and not (tmp_path/"b").exists()
    code, text = call(capsys, "export", "--json", plan[:8], "--format", "receipt", "--out", str(tmp_path/"r.json"),
                      "--label-link", "javascript:alert(1)")
    assert code == 2 and not (tmp_path/"r.json").exists()
    monkeypatch.setattr(receipt, "MAX_FILE_BYTES", 1000)
    code, text = call(capsys, "export", "--json", plan[:8], "--format", "receipt", "--out", str(tmp_path/"r.json"))
    assert code == 4 and json.loads(text)["errors"][0]["message"].startswith("too_large")
    assert not (tmp_path/"r.json").exists()


def test_signature_budget_stop_makes_the_time_row_unsupported(stamped, monkeypatch):
    out, _ = stamped(1, 2, 3)
    monkeypatch.setattr(rfc3161, "MAX_SIGNATURE_CHECKS", 3)
    report = receipt.verify_file(out, check_proofs=True)
    assert report["time"]["state"] == "unsupported" and report["time"]["reason"] == "signature_budget"
    assert [item["seq"] for item in report["time"]["tokens"]] == [1, 2]
    assert report["time"]["text"] == receipt.SIGNATURE_BUDGET_TEXT
    # The Bitcoin row still runs; the unsupported time row makes the exit at least 4.
    assert report["bitcoin"]["state"] == "insufficient_chain" and len(report["bitcoin"]["heads"]) == 3
    assert report["code"] == 4 and report["consistency"] == receipt.CONSISTENT
    # Tokens after the stop are not read, so an imprint mismatch there is never reached. With a budget of 2 the
    # stop comes at step 28 of the token on head 2; head 3 then holds head 1's token.
    monkeypatch.setattr(rfc3161, "MAX_SIGNATURE_CHECKS", 2)
    doc = json.loads(out.read_bytes())
    doc["heads"][2]["tsr"] = doc["heads"][0]["tsr"]
    out.write_bytes(GENERATOR.encode(doc))
    report = receipt.verify_file(out, check_proofs=True)
    assert report["time"]["state"] == "unsupported" and len(report["time"]["tokens"]) == 1
    # A mismatch before the stop still wins.
    doc["heads"][0]["tsr"] = doc["heads"][1]["tsr"]
    out.write_bytes(GENERATOR.encode(doc))
    report = receipt.verify_file(out, check_proofs=True)
    assert report["code"] == 2 and report["proof_mismatch_kind"] == "tsr_imprint" and report["proof_mismatch_seq"] == 1


def test_ots_budget_stop_makes_the_bitcoin_row_unsupported_before_any_request(stamped, monkeypatch):
    from tallylock import anchors, headers
    out, _ = stamped(1, 2, 3)
    ops = anchors._preflight_timestamp
    costs = []

    def counted(ctx, size=32):
        costs.append(ops(ctx, size))
        return costs[-1]
    monkeypatch.setattr(anchors, "_preflight_timestamp", counted)
    receipt.verify_file(out, check_proofs=True)
    first_two = sum(cost[0] for cost in costs[:2])
    monkeypatch.setattr(anchors, "MAX_RUN_OPS", first_two)
    monkeypatch.setattr(headers, "observe", lambda *a, **k: pytest.fail("no request after a budget stop"))
    for online in (False, True):
        report = receipt.verify_file(out, check_proofs=True, online=online)
        assert report["bitcoin"]["state"] == "unsupported" and report["bitcoin"]["reason"] == "ots_budget"
        assert report["bitcoin"]["heads"] == [] and report["bitcoin"]["text"] == receipt.OTS_BUDGET_TEXT
        assert report["time"]["state"] == "checked" and report["code"] == 4
        # An unsupported row never sets the consistency line, even beside a checked time row (spec 1B Part 1).
        assert report["consistency"] == receipt.CONSISTENT


def test_a_proof_without_a_witness_is_a_mismatch_offline_and_online(stamped, monkeypatch):
    from tallylock import headers
    from opentimestamps.core.notary import UnknownAttestation
    from opentimestamps.core.op import OpSHA256
    from opentimestamps.core.serialize import BytesSerializationContext
    from opentimestamps.core.timestamp import DetachedTimestampFile, Timestamp
    out, _ = stamped(3)
    doc = json.loads(out.read_bytes())
    stamp = Timestamp(bytes.fromhex(hashlib.sha256(doc["ledger"][2].encode()).hexdigest()))
    stamp.attestations.add(UnknownAttestation(b"unknown!", b""))
    ctx = BytesSerializationContext()
    DetachedTimestampFile(OpSHA256(), stamp).serialize(ctx)
    doc["heads"][0]["ots"] = GENERATOR.b64(ctx.getbytes())
    out.write_bytes(GENERATOR.encode(doc))
    monkeypatch.setattr(headers, "observe", lambda *a, **k: pytest.fail("evaluation must come before observation"))
    for online in (False, True):
        report = receipt.verify_file(out, check_proofs=True, online=online)
        assert report["code"] == 2 and report["proof_mismatch_kind"] == "ots_unreadable"


def test_online_check_refuses_more_than_303_headers_before_any_request(stamped, monkeypatch):
    from tallylock import anchors, headers
    out, _ = stamped(3)
    calls = []

    def observe(heights, **options):
        calls.append(heights)
        raise TallyLockError("stop here", code=5)
    monkeypatch.setattr(headers, "observe", observe)
    monkeypatch.setattr(anchors, "heights", lambda stamp: [1000, 1200, 1400, 1600])
    report = receipt.verify_file(out, check_proofs=True, online=True)
    assert report["bitcoin"]["state"] == "failed" and report["code"] == 3 and calls == []
    assert report["bitcoin"]["text"] == "The online check failed: " + receipt.TOO_MANY_HEADERS
    monkeypatch.setattr(anchors, "heights", lambda stamp: [1000, 1200, 1400])   # three full ranges, 303 headers
    report = receipt.verify_file(out, check_proofs=True, online=True)
    assert report["bitcoin"]["text"] == "The online check failed: stop here" and len(calls) == 1
    monkeypatch.setattr(anchors, "heights", lambda stamp: list(range(1000, 1017)))
    report = receipt.verify_file(out, check_proofs=True, online=True)
    assert "too many separate blocks" in report["bitcoin"]["text"] and len(calls) == 1


YOURSELF = "Two public servers agreed on this block. That is not the same as checking the chain yourself."
LIMITED = "because one check can ask only for a limited number of blocks."


def walked(name, **options):
    """The Bitcoin row of one shared case with too many blocks, checked online against recorded answers."""
    case = CASES/f"proofs-ots-walk-{name}"
    return receipt.verify_file(case/"receipt.tallylock.json", check_proofs=True, online=True,
                               observe_options=GENERATOR.recorded(case), **options)["bitcoin"]


@pytest.mark.parametrize("name, text", [
    ("17-blocks", f"Attempts 1 to 5 are in Bitcoin block 975020. {YOURSELF} 1 older proof was not checked, {LIMITED} The newest "
                  "proof covers every run."),
    ("304-headers", f"Attempts 1 to 5 are in Bitcoin block 975020. {YOURSELF} 3 older proofs were not checked, {LIMITED} The "
                    "newest proof covers every run."),
    # Attempt 5 has a proof, and it is not finished yet.
    ("newest-pending", "Attempts 1 to 4 are in Bitcoin block 975020. Attempt 5 has no checked proof in this file. "
                       f"{YOURSELF} 1 older proof was not checked, {LIMITED}"),
    ("newest-alone-17-blocks", "The online check failed: too many separate blocks to check at once"),
    ("newest-alone-309-headers", f"The online check failed: {receipt.TOO_MANY_HEADERS}"),
    ("newest-pending-next-alone-17-blocks", "The online check failed: too many separate blocks to check at once")])
def test_a_check_that_leaves_older_proofs_out_says_so(name, text):
    assert walked(name)["text"] == text


def test_the_attempts_after_an_older_proof():
    assert receipt._later(4, 5) == "Attempt 5 has no checked proof in this file."
    assert receipt._later(2, 5) == "Attempts 3 to 5 have no checked proof in this file."


def test_the_newest_proof_covers_nothing_before_it_counts():
    """The recorded block has 5,482 confirmations, and here a proof needs more. Then the last run is not shown to be in Bitcoin."""
    row = walked("17-blocks", minimum_confirmations=5483)
    assert row["state"] == "insufficient_confirmations" and row["text"] == (
        f"The proof on head 5 is not anchored yet (insufficient_confirmations). 1 older proof was not checked, {LIMITED}")


def test_a_skipped_head_names_its_blocks_and_nothing_else():
    head = walked("17-blocks")["heads"][1]
    assert head == {"seq": 2, "state": "skipped", "height": None, "confirmations": None, "time": None,
                    "required_heights": [975020, 975023, 975026, 1000013]}


def test_a_chain_cache_takes_every_proof():
    replies = json.loads((CASES/"proofs-ots-walk-17-blocks"/"replies.json").read_text())
    first = next(items[0]["body"] for url, items in replies.items() if url.endswith("/block-height/975020"))
    header = bytes.fromhex(next(items[0]["body"] for url, items in replies.items() if url.endswith(f"/block/{first}/header")))
    row = receipt.verify_file(CASES/"proofs-ots-walk-17-blocks"/"receipt.tallylock.json", check_proofs=True,
                              chain_cache=cache_for({975020: header}, tip_height=975030))["bitcoin"]
    assert [head["state"] for head in row["heads"]] == ["anchored"] * 5
    assert row["text"] == "Attempts 1 to 5 are in Bitcoin block 975020."


# 1B outputs (Part 5).

def test_export_with_outputs_round_trips_and_every_output_is_checked(tmp_path):
    project, plan, _ = three_runs(tmp_path)
    out = tmp_path/"outputs.tallylock.json"
    receipt.export(project.repo, plan.plan_id, out, with_outputs=True)
    doc = json.loads(out.read_bytes())
    for item, number in zip(doc["attempts"], (1, 2, 3)):
        result = json.loads(item["result"])
        artifacts = plan.directory/"attempts"/f"run-{number}"/"artifacts"
        assert list(item["outputs"]) == receipt.output_paths(result)
        assert all(GENERATOR.b64((artifacts/path).read_bytes()) == value for path, value in item["outputs"].items())
    report = receipt.verify_file(out, check_proofs=True)
    count = report["artifacts"]["other_count"]
    assert report["code"] == 0 and report["artifacts"] == {"score": "checked", "other": "checked", "other_count": count,
                                                           "other_checked": count}
    doc["attempts"][1]["outputs"] = None
    report = receipt.verify_bytes(GENERATOR.encode(doc))
    some = sum(len(item["outputs"]) for item in doc["attempts"] if item["outputs"] is not None)
    assert report["artifacts"]["other"] == f"{some} of {count} checked; the rest committed, bytes not included"
    plain = receipt.build(project.repo, plan.plan_id)[0]
    assert receipt.verify_bytes(plain)["artifacts"]["other"] == receipt.NOT_INCLUDED


def test_too_large_export_with_outputs_writes_nothing(tmp_path, monkeypatch):
    project, plan, _ = three_runs(tmp_path)
    plain, _ = receipt.build(project.repo, plan.plan_id)
    monkeypatch.setattr(receipt, "MAX_FILE_BYTES", len(plain) + 10)
    target = tmp_path/"out"
    target.mkdir()
    with pytest.raises(TallyLockError) as error:
        receipt.export(project.repo, plan.plan_id, target/"big.tallylock.json", with_outputs=True)
    assert error.value.code == 4 and error.value.message.startswith("too_large")
    assert "without --with-outputs" in error.value.message and list(target.iterdir()) == []


def test_cli_with_outputs_needs_the_receipt_format(repo, tmp_path, capsys):
    plan = recorded(capsys)
    code, text = call(capsys, "export", "--json", plan[:8], "--out", str(tmp_path/"b"), "--with-outputs")
    assert code == 2 and "--with-outputs applies to --format receipt only" in json.loads(text)["errors"][0]["message"]
    out = tmp_path/"o.tallylock.json"
    code, text = call(capsys, "export", "--json", plan[:8], "--format", "receipt", "--out", str(out), "--with-outputs")
    assert code == 0 and "every output file" in json.loads(text)["note"]
    code, text = call(capsys, "verify", "--json", str(out))
    assert code == 0 and json.loads(text)["artifacts"]["other"] == "checked"
