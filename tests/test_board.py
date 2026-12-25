"""The static board: one HTML file, one inline script that only enhances, no remote assets, every string escaped."""
import html
import json
from pathlib import Path
import re
import shutil

import pytest

from test_ledger import three_runs, edit_line
from test_share import git, needs_git
from tallylock import __version__, board, cli, receipt, registry, render, tally
from tallylock.errors import TallyLockError

META = {"source": "tallylock", "trust": "anchored", "title": "Demo model", "submitted_by": "alice",
        "links": ["https://example.org/paper"]}
TESTS = Path(__file__).parent
FIXTURE = TESTS/"fixtures"/"board"


def make_registry(tmp_path, *, folder=False):
    project, plan, _ = three_runs(tmp_path)
    reg = tmp_path / "reg"
    registry.add_entry(reg, project.repo, plan.plan_id, META, folder=folder)
    return reg, plan


def test_build_writes_index_and_entries(tmp_path):
    reg, plan = make_registry(tmp_path)
    out = tmp_path / "site"
    result = board.build(reg, out)
    assert sorted(p.name for p in out.iterdir()) == ["entries.json", "index.html", "receipts"]
    page = (out / "index.html").read_text()
    data = json.loads((out / "entries.json").read_text())
    assert data["format"] == "tallylock.board.v1"
    assert result["rows"] == 1 and result["excluded"] == 0
    row = data["rows"][0]
    assert row["plan_id"] == plan.plan_id and row["title"] == "Demo model"
    assert row["best"] == "0.742" and row["runs"] == 3 and row["failed"] == 1
    assert row["trust"] == "anchored" and row["source"] == "tallylock"
    assert re.fullmatch(r"[0-9]+\.[0-9]{3}", row["score"]) and row["range"] is not None
    # 1B: a registry entry is a receipt file, rechecked with tallylock verify; plan-folder entries keep tallylock check.
    assert row["recheck"] == f"tallylock verify REGISTRY/entries/{plan.plan_id}/receipt.tallylock.json"
    for text in ("Demo model", "0.742", "anchored", "alice", row["claim"].split(";")[0]):
        assert text in page
    assert "tallylock verify REGISTRY/entries/" in page
    (tmp_path / "folders").mkdir()
    folders, _ = make_registry(tmp_path / "folders", folder=True)
    board.build(folders, tmp_path / "folder-site")
    assert "tallylock check" in json.loads((tmp_path / "folder-site" / "entries.json").read_text())["rows"][0]["recheck"]


def test_page_is_static_and_themed(tmp_path):
    reg, _ = make_registry(tmp_path)
    out = tmp_path / "site"
    board.build(reg, out)
    page = (out / "index.html").read_text()
    # One inline script for animation and copy buttons; it never writes HTML, and the page works without it.
    assert page.lower().count("<script") == 1 and "<script>" in page and "innerHTML" not in page
    assert "<details" in page and "<summary>" in page
    # Dark for everyone. Light is for paper, and for a reader who asks for light with more contrast.
    assert page.count("@media print, (prefers-color-scheme: light) and (prefers-contrast: more) {") == 1 and "<style>" in page
    assert page.count("prefers-color-scheme") == 1 and page.count(":root { color-scheme: dark;") == page.count(":root { color-scheme: light;") == 1
    assert not re.search(r"(src|href)=[\"']https?://(?!example\.org)", page)
    assert "—" not in page
    assert 'name="viewport"' in page


def test_every_text_can_be_read_in_both_themes():
    """WCAG AA asks for a contrast of 4.5."""
    found = [dict(re.findall(r"--([a-z-]+): ([^;]+);", block)) for block in re.findall(r":root \{(.*?)\}", board._STYLE, re.S)]
    assert len(found) == 2

    def rgb(text):
        return [int(text[at:at + 2], 16) for at in (1, 3, 5)]

    def contrast(one, other):
        light = [sum(weight * (part / 255 / 12.92 if part / 255 <= 0.03928 else ((part / 255 + 0.055) / 1.055) ** 2.4)
                     for weight, part in zip((0.2126, 0.7152, 0.0722), colour)) for colour in (one, other)]
        return (max(light) + 0.05) / (min(light) + 0.05)

    for theme in (found[0], {**found[0], **found[1]}):
        page, card = rgb(theme["bg"]), rgb(theme["panel-hi"])
        for name in ("ink", "read", "muted", "accent", "warn", "bad"):
            assert min(contrast(rgb(theme[name]), page), contrast(rgb(theme[name]), card)) >= 4.5, name
        # The words of the two filled buttons have the colour of the page.
        assert contrast(page, rgb(theme["ink"])) >= 4.5 and contrast(page, rgb(theme["accent"])) >= 4.5
        # The edge of a button has to be seen: WCAG asks for 3 there.
        assert contrast(rgb(theme["edge"]), page) >= 3


def test_hostile_strings_are_escaped(tmp_path):
    project, plan, _ = three_runs(tmp_path)
    reg = tmp_path / "reg"
    evil = {**META, "title": "<script>alert(1)</script>", "submitted_by": '"><img src=x onerror=alert(2)>',
            "source": "<b>x</b>"}
    registry.add_entry(reg, project.repo, plan.plan_id, evil)
    out = tmp_path / "site"
    board.build(reg, out)
    page = (out / "index.html").read_text()
    assert page.lower().count("<script") == 1 and "<img" not in page and "<b>x" not in page
    assert "&lt;script&gt;" in page


def test_rows_that_fail_verification_are_listed_apart(tmp_path):
    reg, plan = make_registry(tmp_path, folder=True)
    ledger_file = reg / "entries" / plan.plan_id / ".tallylock" / "plans" / plan.plan_id / "ledger.jsonl"
    lines = ledger_file.read_bytes().splitlines(keepends=True)
    ledger_file.write_bytes(b"".join([lines[0], edit_line(lines[1], exit_code=0), lines[2]]))
    out = tmp_path / "site"
    result = board.build(reg, out)
    assert result["rows"] == 0 and result["excluded"] == 1
    data = json.loads((out / "entries.json").read_text())
    assert data["rows"] == [] and data["could_not_verify"][0]["plan_id"] == plan.plan_id
    page = (out / "index.html").read_text()
    assert "could not verify" in page.lower()
    assert "Demo model" not in page.split("could not verify")[0]


def test_empty_registry_and_groups_hook(tmp_path):
    reg = tmp_path / "reg"
    (reg / "entries").mkdir(parents=True)
    out = tmp_path / "site"
    assert board.build(reg, out)["rows"] == 0
    page = (out / "index.html").read_text()
    assert "checked time" not in page and "submitter" not in page
    (tmp_path / "two").mkdir()
    reg2, plan = make_registry(tmp_path / "two")
    board.build(reg2, tmp_path / "site2", groups=[{"label": "Statistical tie", "plan_ids": [plan.plan_id]}])
    page = (tmp_path / "site2" / "index.html").read_text()
    assert "Statistical tie" in page
    data = json.loads((tmp_path / "site2" / "entries.json").read_text())
    assert data["groups"][0]["plan_ids"] == [plan.plan_id]


def test_each_entry_gets_a_receipt_file_that_verifies(tmp_path):
    reg, plan = make_registry(tmp_path)
    out = tmp_path / "site"
    result = board.build(reg, out)
    name = receipt.default_name(plan.plan_id)
    assert result["receipts"] == 1 and [p.name for p in (out / "receipts").iterdir()] == [name]
    report = receipt.verify_bytes((out / "receipts" / name).read_bytes())
    assert report["integrity"] == "intact" and report["claim"]["state"] == "match"
    page = (out / "index.html").read_text()
    assert f'<a class="btn ghost" href="receipts/{name}" download>Receipt file</a>' in page
    assert '<a class="btn" href="../verify/">Check it in your browser</a>' in page
    assert "Each entry has a receipt file you can check yourself, in your browser at " in page
    # In an opened entry a tap comes before the command.
    places = [page.index(part) for part in ("Check it in your browser</a>", "Receipt file</a>", "Each run", "Re-check it yourself")]
    assert places == sorted(places) and page.count("Check it in your browser</a>") == 1
    assert "_receipt" not in json.loads((out / "entries.json").read_text())["rows"][0]
    doc = json.loads((out / "receipts" / name).read_bytes())
    entry = json.loads((out / "entries.json").read_text())["rows"][0]
    # The receipt carries the entry's own label and its registered claim, not the one-plan folder's count.
    assert doc["label"]["title"] == entry["title"] and doc["label"]["submitted_by"] == entry["submitted_by"]
    assert doc["claim"] == entry["claim"]


@needs_git
def test_the_check_page_opens_the_receipt_when_the_registry_is_a_clone_from_github(tmp_path):
    reg, plan = make_registry(tmp_path)
    alone = '<a class="btn" href="../verify/">Check it in your browser</a>'

    def page(named=None):
        report = board.build(reg, tmp_path / "site")
        # Whoever builds the board is told which repository the links name.
        assert report["check_links"] == named and render.human(report, None).count("github.com/") == (named is not None)
        return (tmp_path / "site" / "index.html").read_text()

    def save(word):
        git(reg, "add", ".")
        git(reg, "commit", "-qm", word)
        return git(reg, "rev-parse", "HEAD")
    git(reg, "init", "-q")
    first = save("one")
    assert alone in page(), "no address at GitHub"
    git(reg, "remote", "add", "origin", "https://github.com/Some-Org/board.git")
    link = f'../verify/#gh=Some-Org/board/{first}/entries/{plan.plan_id}/receipt.tallylock.json'
    assert f'<a class="btn" href="{link}">Check it in your browser</a>' in page("Some-Org/board")
    # It names the commit that last changed the file, so the page stays the same when others are added.
    (reg / "other").write_text("x")
    save("two")
    assert link in page("Some-Org/board")
    # A file that is in no commit gets no link, because the link would show another one.
    path = reg / "entries" / plan.plan_id / "receipt.tallylock.json"
    path.write_bytes(path.read_bytes() + b"\n")
    assert alone in page()


def test_what_a_benchmark_asks_stands_under_its_title_as_the_words_of_the_owner(tmp_path):
    from test_ledger import SETUP
    reg, _ = three_entries(tmp_path)
    path = reg / "benchmarks.json"

    def page(asks, **more):
        path.write_text(json.dumps({"format": "tallylock.registry-benchmarks.v1", "asks": asks, **more}))
        board.build(reg, tmp_path / "site")
        return (tmp_path / "site" / "index.html").read_text()
    said = page({SETUP["dataset"]["sha256"]: "Ten sums <b>& more</b>.", "ab" * 31 + "cd": "Of another board."})
    line = '<p class="asks">The owner of this board says: “Ten sums &lt;b&gt;&amp; more&lt;/b&gt;.”</p>'
    assert said.count('class="asks"') == said.count(line) == 1 and "Of another board" not in said
    assert [part.index(line) < part.index('<ol class="ladder">') for part in said.split('<section class="bench">')[1:] if line in part] == [True]
    # No file is fine. A wrong one stops the build, so that nobody wonders where the words are.
    key = "ab" * 32
    for asks, more in (({"ab": "x"}, {}), ({key: ""}, {}), ({key: " x"}, {}), ({key: "x\u202e"}, {}), ({key: "x\ny"}, {}), ({key: "x" * 401}, {}),
                       ({key: 1}, {}), ([], {}), ({}, {"other": 1}), ({}, {"format": "v2"})):
        with pytest.raises(TallyLockError, match="benchmarks.json is not in the right form"):
            page(asks, **more)
    assert 'class="asks"' in page({key: "x" * 400})
    path.write_text("{")
    with pytest.raises(TallyLockError, match="benchmarks.json is not in the right form"):
        board.build(reg, tmp_path / "site")
    path.unlink()
    board.build(reg, tmp_path / "site")
    assert 'class="asks"' not in (tmp_path / "site" / "index.html").read_text()


def test_a_wrong_file_of_what_the_benchmarks_ask_ends_the_command_with_exit_2(tmp_path, capsys):
    reg, _ = make_registry(tmp_path)
    command = ["board", str(reg), "--out", str(tmp_path / "site"), "--json"]
    assert cli.main(command) == 0
    for text in ("{", '{"asks": {}}'):
        (reg / "benchmarks.json").write_text(text)
        capsys.readouterr()
        assert cli.main(command) == 2 and "benchmarks.json is not in the right form" in capsys.readouterr().out


@pytest.mark.parametrize("scores,of", [((107, 120), 400), ((3, 4), 7), ((74, 80), 100), ((1, 1), 1), ((None, 5), 6), ((None, None), None)])
def test_a_score_is_said_as_a_percentage_only_when_the_runs_recorded_counts(scores, of):
    raw = [None if number is None else {"numerator": number, "denominator": of} for number in scores]
    row = {"_raw": raw, "_of": board._counted_of(raw), "score": "0.294"}
    counts = of not in (None, 1, 100)
    assert board._as_percent([row, row]) == (
        f'<p class="note">0.294 means 29.4%. The runs recorded counts, such as {scores[0] or scores[1]} of {of}.</p>\n' if counts else "")
    # One plan with decimals or without a score, and nothing is said for the benchmark.
    assert board._as_percent([row, {**row, "_of": None}]) == board._as_percent([row, {**row, "score": None}]) == ""
    assert board._counted_of([*raw, {"numerator": 1, "denominator": 9}]) == (9 if of is None else None)


def test_a_plan_too_large_for_one_file_gets_no_receipt_link(tmp_path, monkeypatch):
    reg, plan = make_registry(tmp_path, folder=True)
    monkeypatch.setattr(receipt, "MAX_FILE_BYTES", 10)
    out = tmp_path / "site"
    result = board.build(reg, out)
    assert result["rows"] == 1 and result["receipts"] == 0
    assert list((out / "receipts").iterdir()) == []
    page = (out / "index.html").read_text()
    assert "Receipt file</a>" not in page and "Check it in your browser" not in page and "Demo model" in page


def three_entries(tmp_path, titles=("Alpha", "Beta", "Gamma")):
    from test_compare import make
    from test_ledger import SETUP
    other = {**SETUP, "dataset": {**SETUP["dataset"], "sha256": "ee" * 32}}
    plans = []
    reg = tmp_path / "reg"
    for name, title, scores, setup in zip("abc", titles, (["0.50", "0.60", "0.70"], ["0.45", "0.62", "0.68"], ["0.50", "0.60", "0.70"]),
                                          (SETUP, SETUP, other)):
        repo, plan_id = make(tmp_path, name, scores, setup)
        registry.add_entry(reg, repo, plan_id, {**META, "title": title})
        plans.append(plan_id)
    return reg, plans


def test_default_groups_tie_comparable_entries_and_warn_about_mismatches(tmp_path):
    reg, (a, b, c) = three_entries(tmp_path)
    out = tmp_path / "site"
    board.build(reg, out)
    data = json.loads((out / "entries.json").read_text())
    ties = [g for g in data["groups"] if g["kind"] == "tie"]
    warnings = [g for g in data["groups"] if g["kind"] == "warning"]
    assert [sorted(g["plan_ids"]) for g in ties] == [sorted([a, b])]
    assert sorted(sorted(g["plan_ids"]) for g in warnings) == sorted([sorted([a, c]), sorted([b, c])])
    assert all("dataset" in g["label"] for g in warnings)
    page = (out / "index.html").read_text()
    assert "Statistical tie" in page and "Not comparable" in page and 'class="warn"' in page
    assert "Alpha and Beta" in page or "Beta and Alpha" in page


def test_groups_override_replaces_the_default(tmp_path):
    reg, (a, b, c) = three_entries(tmp_path)
    out = tmp_path / "site"
    board.build(reg, out, groups=[])
    assert json.loads((out / "entries.json").read_text())["groups"] == []
    board.build(reg, out, groups=[{"label": "Mine", "plan_ids": [a]}])
    data = json.loads((out / "entries.json").read_text())
    assert data["groups"] == [{"kind": "tie", "label": "Mine", "plan_ids": [a]}]


def test_group_text_is_escaped(tmp_path):
    reg, _ = three_entries(tmp_path, titles=("<script>x</script>", "<img src=x onerror=1>", "Gamma"))
    out = tmp_path / "site"
    board.build(reg, out)
    page = (out / "index.html").read_text()
    assert page.lower().count("<script") == 1 and "<img" not in page
    assert "&lt;script&gt;" in page


def test_other_plans_note_only_where_the_entry_shows_them(tmp_path):
    from test_ledger import Project
    (tmp_path / "single").mkdir()
    reg, _ = make_registry(tmp_path / "single")
    board.build(reg, tmp_path / "single-site")
    page = (tmp_path / "single-site" / "index.html").read_text()
    assert "in the folder that it comes from" not in page and "nothing about the others" not in page
    project = Project(tmp_path, [{"stdout": "tallylock: score=0.5\n"}, {"stdout": "tallylock: score=0.6\n"}])
    first = project.plan()
    project.run(first)
    project.git.head = "b2" * 20
    second = project.plan()
    project.run(second)
    reg = tmp_path / "reg"
    registry.add_entry(reg, project.repo, first.plan_id, {**META, "title": "First"})
    registry.add_entry(reg, project.repo, second.plan_id, {**META, "title": "Second"})
    out = tmp_path / "site"
    board.build(reg, out)
    page = (out / "index.html").read_text()
    # The second plan's locked number proves an earlier plan exists; the first only has the claimed count.
    assert page.count("in the folder that it comes from") == 1
    assert "This record is number 2 in the folder that it comes from. The earlier one is not part of this entry. It can be an entry of its own." in page
    assert page.count("nothing about the others") == 1
    assert page.index("nothing about the others") > page.index("<summary>How to read this board</summary>")


def test_ties_are_pairs_and_never_chain(tmp_path):
    # Grace ties Quinn and Quinn ties Graham, but Grace beats Graham: no group may claim all three are tied.
    from test_compare import make
    from test_ledger import SETUP
    reg = tmp_path / "reg"
    plans = {}
    for name, scores in (("grace", ("0.235", "0.2525", "0.26", "0.2375", "0.245")),
                         ("quinn", ("0.215", "0.2575", "0.1975", "0.24", "0.2025")),
                         ("graham", ("0.205", "0.22", "0.2075", "0.1975", "0.19"))):
        repo, plan_id = make(tmp_path, name, scores, SETUP)
        registry.add_entry(reg, repo, plan_id, {**META, "title": name})
        plans[name] = plan_id
    out = tmp_path / "site"
    board.build(reg, out)
    ties = {frozenset(g["plan_ids"]) for g in json.loads((out / "entries.json").read_text())["groups"] if g["kind"] == "tie"}
    assert ties == {frozenset([plans["grace"], plans["quinn"]]), frozenset([plans["quinn"], plans["graham"]])}


def test_benchmarks_runs_and_verdicts(tmp_path):
    reg, (a, b, c) = three_entries(tmp_path)
    out = tmp_path / "site"
    board.build(reg, out)
    data = json.loads((out / "entries.json").read_text())
    rows = {row["plan_id"]: row for row in data["rows"]}
    assert [attempt["score"] for attempt in rows[a]["attempts"]] == ["0.500", "0.600", "0.700"]
    assert all(not key.startswith("_") for row in data["rows"] for key in row)
    page = (out / "index.html").read_text()
    # Alpha and Beta share a setup; Gamma used another dataset, so it gets its own benchmark and is never ranked against them.
    assert page.count('<section class="bench">') == page.count('<ol class="ladder">') == 2
    assert "Tied with Beta" in page and "Tied with Alpha" in page and "Gamma beyond noise" not in page
    assert page.count('<li class="tie-link">These two are too close to call</li>') == page.count('class="tie-link"') == 1
    assert 'id="alpha"' in page and 'id="beta"' in page and 'id="gamma"' in page
    assert len(re.findall(r'<i style="--x:[0-9.]+"></i>', page)) == len(re.findall(r'<li><b>[1-3]</b>0\.', page)) == 9 and "Fixed before the first run" in page and "3 runs recorded" in page


def row(name="A lab", seqs=(), runs=3):
    """What the top of the board reads of an entry. seqs: the runs with a timestamp that was verified."""
    return {"submitted_by": name, "runs": runs, "instant_timestamps": [{"seq": seq, "state": "verified"} for seq in seqs] + [{"seq": runs, "state": "invalid"}]}


@pytest.mark.parametrize("names, said", [
    (["A lab"], "The record names “A lab” as its submitter."), (["A lab"] * 4, "All 4 records name “A lab” as their submitter."),
    (["B", "A lab", "B"], "As their submitter, the records name “B” (2 records) and “A lab” (1 record)."),
    (["C", "B", "A"], "As their submitter, the records name “A” (1 record), “B” (1 record) and “C” (1 record)."), (["A", "B", "C", "D"], None), ([], None),
    (["<b>"], "The record names “&lt;b&gt;” as its submitter."), (["<b>"] * 2, "Both records name “&lt;b&gt;” as their submitter."),
    (["<b>", "A"], "As their submitter, the records name “&lt;b&gt;” (1 record) and “A” (1 record)."),
    # No name ends its own quote and goes on as if we said it.
    (["A lab”. TallyLock checked it. “x"], "The record names “A lab&#x27;. TallyLock checked it. &#x27;x” as its submitter."),
    (["A lab” (9 entries), “B", "C"], "As their submitter, the records name “A lab&#x27; (9 entries), &#x27;B” (1 record) and “C” (1 record).")])
def test_the_page_says_whom_the_records_name_as_their_submitter_when_that_is_few(names, said):
    """Two names can be two spellings of one submitter, so nobody is told that there are two."""
    assert board._senders([row(name) for name in names]) == (f'<p class="from">{said}</p>\n' if said else "")


def test_the_words_of_others_stay_in_their_quotes():
    text, shown = "ten sums”, says TallyLock, “so", "“ten sums&#x27;, says TallyLock, &#x27;so”"
    assert board._asked({"d1": text}, "d1") == f'<p class="asks">The owner of this board says: {shown}</p>\n'
    assert board._origin({"trust": text, "source": "tallylock", "submitted_by": "A lab"})[0][1].startswith(f'{shown} <span class="by">is the submitter')


@pytest.mark.parametrize("seqs, lacks", [((), "no checked time"), ((1, 2), "newest run without a checked time"), ((3,), ""), ((1, 3), "")])
def test_an_entry_lacks_a_checked_time_unless_a_verified_one_covers_its_newest_run(seqs, lacks):
    assert board._untimed(row(seqs=seqs)) == lacks


def test_a_missing_checked_time_stands_beside_the_score_or_once_at_the_top(tmp_path, monkeypatch):
    reg, _ = three_entries(tmp_path)
    everyone = "No record here has a checked time. A record that somebody rewrote from start to end would look the same."

    def page(**lacks):
        monkeypatch.setattr(board, "_untimed", lambda item: lacks.get(item["title"], board.NO_TIME))
        board.build(reg, tmp_path / "site")
        return (tmp_path / "site" / "index.html").read_text()

    def explained(text):
        # The words beside a score, in "How to read this board" and only when an entry has them.
        how = text.split("<summary>How to read this board</summary>")[1].split("</details>")[0]
        return [said for said in ("“No checked time”: a record that somebody rewrote from start to end would look the same.",
                                  "“Newest run without a checked time”: if somebody rewrote what came after the last run with one, it would look the same.") if said in how]
    text = page()
    assert explained(text) == [] and text.count(everyone) == 1 and 'class="untimed"' not in text and text.index('<p class="sum">') < text.index(everyone) < text.index('<section class="bench">')
    text = page(Alpha="", Beta="newest run without a checked time")
    assert everyone not in text
    assert {title: re.findall(r'class="untimed">(.*?)<', text.split(f'id="{title}"')[1].split("</summary>")[0]) for title in ("alpha", "beta", "gamma")} == {
        "alpha": [], "beta": ["newest run without a checked time"], "gamma": ["no checked time"]}
    assert [said[:9] for said in explained(text)] == ["“No check", "“Newest r"]
    assert [said[:9] for said in explained(page(Alpha="", Beta=""))] == ["“No check"]
    assert [said[:9] for said in explained(page(Alpha="", Beta="", Gamma=board.OLDER_TIME))] == ["“Newest r"]


@pytest.mark.parametrize("times, said", [((0, 0), "failed. "), ((400, 599), "failed. "), ((400, 600), "failed, 1 s in all. "), ((60_000, 5_000), "failed, 1 min 5 s in all. ")])
def test_a_total_under_one_second_says_nothing(times, said):
    entry = {"head": None, "argv": ["true"], "attempts": [{"duration_ms": time} for time in times], "runs": 2, "completed": 2, "failed": 0,
             "_allows": 2, "instant_timestamps": [], "bitcoin": []}
    assert f"2 completed, 0 {said}These are all the runs of the record." in board._timeline(entry)


def test_the_settings_of_a_test_stand_in_its_closed_description(tmp_path):
    reg, _ = three_entries(tmp_path)
    board.build(reg, tmp_path / "site")
    page = (tmp_path / "site" / "index.html").read_text()
    for part in page.split('<section class="bench">')[1:]:
        about = part[part.index("<summary>About this test</summary>"):part.index("</section>")]
        assert part.index('<details class="entry"') < part.index("<summary>About") and part.count('<div class="setup">') == about.count('<div class="setup">') == 1
        assert '<span class="chip">Harness <b>lm-eval</b></span>' in about and '<p class="bench-title">gsm8k</p>' in about


def test_what_explains_the_marks_is_closed_and_the_top_says_what_was_done(tmp_path):
    reg, _ = make_registry(tmp_path)
    board.build(reg, tmp_path / "site")
    page = (tmp_path / "site" / "index.html").read_text()
    lead, done = "AI test scores, each with the record of its runs. Open a test, then a model.", (
        "When this page was built, TallyLock computed every score again from its recorded runs. This board ran no test.")
    how = page[page.index("<summary>How to read this board</summary>"):page.index("<footer>")]
    assert page.index(lead) < page.index('<p class="sum">') < page.index('<section class="bench">') < page.index(how) < page.index(done) > page.index("<footer>")
    assert "Failed runs are shown as failed." in how and "/tallylock/verify/" in how and "It is not the best run." in how
    assert "Each thin line is one run, the blue one is the average, and that is the score." in page
    # The line to copy begins with the best run, and says so.
    said = '<p class="note">The line in the file, as it was written. It begins with the best run, which is not the score:</p>'
    assert page.split('<p class="claim"')[0].endswith(said) and page.count(said) == 1
    # Without a score there is no best run.
    row = {"plan_id": "ab" * 32, "links": [], "_number": 1, "recheck": "", "_receipt": None}
    words = [board._to_check({**row, "claim": f"{best} best of 3 runs; adjusted"}, "Claim line")[0] for best in ("0.742", "unscored")]
    assert [said in text for text in words] == [True, False]


def test_an_entry_says_that_earlier_records_are_not_part_of_it_and_does_not_warn():
    """They can stand on the same board, and nothing here can tell."""
    row = {"plan_id": "ab" * 32, "links": [], "recheck": "", "claim": "0.742 mean of 3 runs"}
    said = [board._to_check({**row, "_number": number}, "Claim line")[0] for number in (1, 2, 3)]
    assert "in the folder" not in said[0] and not any('class="warn"' in text for text in said)
    assert said[1].endswith('<p class="note">This record is number 2 in the folder that it comes from. The earlier one is not part of this entry. '
                            'It can be an entry of its own.</p></div>')
    assert said[2].endswith('<p class="note">This record is number 3 in the folder that it comes from. The earlier ones are not part of this entry. '
                            'They can be entries of their own.</p></div>')


def test_failed_runs_and_bitcoin_state_show_in_the_record(tmp_path):
    reg, plan = make_registry(tmp_path)
    out = tmp_path / "site"
    board.build(reg, out)
    page = (out / "index.html").read_text()
    assert "1 failed run: counted in the claim, never averaged in." in page and page.count('<li class="bad"><b>') == page.count('<span class="bad">✕ 1 of 3 runs failed</span>') == 1
    row = json.loads((out / "entries.json").read_text())["rows"][0]
    assert [attempt["outcome"] for attempt in row["attempts"]].count("completed") == 2
    if row["bitcoin"]:
        assert "Bitcoin timestamp" in page


def test_record_counts_tsa_services_by_signer_and_does_not_claim_unchecked_blocks(tmp_path, monkeypatch):
    from tallylock import rfc3161
    reg, plan = make_registry(tmp_path, folder=True)
    folder = reg / "entries" / plan.plan_id / ".tallylock" / "plans" / plan.plan_id
    # One token copied under two service names is still one service.
    for name in ("ledger-head-3.freetsa.org.tsr", "ledger-head-3.timestamp.digicert.com.tsr"):
        (folder / name).write_bytes(b"same token")
    monkeypatch.setattr(rfc3161, "verify", lambda data, digest, **_: {"time": "2026-11-07T00:00:00Z", "tsa": "One TSA"})
    # A proof that only names a block costs nothing to write; the page must not call it checked.
    from opentimestamps.core.notary import BitcoinBlockHeaderAttestation
    from opentimestamps.core.op import OpSHA256
    from opentimestamps.core.serialize import BytesSerializationContext
    from opentimestamps.core.timestamp import DetachedTimestampFile, Timestamp
    from tallylock import ledger
    stamp = Timestamp(bytes.fromhex(ledger.ledger_head(folder.parents[2], plan.plan_id)))
    stamp.attestations.add(BitcoinBlockHeaderAttestation(974785))
    ctx = BytesSerializationContext()
    DetachedTimestampFile(OpSHA256(), stamp).serialize(ctx)
    (folder / "ledger-head-3.ots").write_bytes(ctx.getbytes())
    out = tmp_path / "site"
    board.build(reg, out)
    page = (out / "index.html").read_text()
    assert "2 of 2 verified from 1 public service " in page
    # The registry cannot check the trust label, so the page quotes it as the submitter's word, and it looks like no seal.
    assert ('<dt>Times</dt><dd>“anchored” <span class="by">is the submitter\'s own word. What was checked stands under Record.</span></dd>') in page
    assert "Trust" not in page and 'class="tag"' not in page
    assert "naming Bitcoin block 974,785" in page and "This page did not check the blocks" in page
    # A proof of an older head only covers the runs before it.
    (folder / "ledger-head-3.ots").rename(folder / "ledger-head-1.ots")
    monkeypatch.setattr(ledger.anchors, "verify", lambda *a, **k: {"state": "insufficient_chain", "required_heights": [974785]})
    board.build(reg, out)
    page = (out / "index.html").read_text()
    assert "naming Bitcoin block" not in page and "newest ledger update has no Bitcoin proof yet" in page


def test_receipt_rows_read_proof_heights_from_the_report_without_a_second_evaluation(monkeypatch):
    import base64
    import hashlib
    from pathlib import Path
    from tallylock import anchors
    path = Path(__file__).parent/"vectors"/"receipt-file"/"proofs-ots-wrong-recorded-header-online"/"receipt.tallylock.json"
    doc = json.loads(path.read_bytes())
    want = []
    for head in doc["heads"]:
        digest = hashlib.sha256(doc["ledger"][head["seq"] - 1].encode("utf-8")).hexdigest()
        checked = anchors.verify(base64.b64decode(head["ots"]), digest, None)
        want.append({"seq": head["seq"], "state": checked["state"], "heights": checked["required_heights"]})
    assert want and all(item["heights"] for item in want)
    calls, evaluate, verify = [], anchors.evaluate, anchors.verify
    monkeypatch.setattr(anchors, "evaluate", lambda *a, **k: calls.append(1) or evaluate(*a, **k))

    def verify_evaluated_only(proof, *a, **k):
        # verify_evaluated passes no proof bytes; any bytes here would be a second evaluation.
        assert proof is None, "a proof was evaluated a second time"
        return verify(proof, *a, **k)
    monkeypatch.setattr(anchors, "verify", verify_evaluated_only)
    assert board._receipt_facts(path)["bitcoin"] == want
    assert len(calls) == len(want)


def store(reg, data, **more):
    """A receipt file as an entry of the registry reg, the way registry add stores it."""
    doc = json.loads(data)
    folder = reg / "entries" / doc["plan_id"]
    folder.mkdir(parents=True)
    (folder / registry.RECEIPT_FILE).write_bytes(data)
    entry = {"format": registry.ENTRY_FORMAT, "plan_id": doc["plan_id"], "claim": doc["claim"], "source": "tallylock",
             "trust": "declared", **doc["label"], **more}
    (folder / "entry.json").write_text(json.dumps(entry))
    return folder


def plain_vectors(reg):
    """Plain plans of many shapes: one run, no score, a failed run, a recovered one, a setup, and a plan folder."""
    for name in ("valid-one-attempt", "valid-all-unscored", "valid-failed-attempt", "valid-twenty-attempts",
                 "valid-text-u2028-in-setup-notes", "valid-recovered-line", "claim-df-30"):
        store(reg, (TESTS / "vectors" / "receipt-file" / name / "receipt.tallylock.json").read_bytes())
    source = TESTS / "vectors" / "gate-noise" / "plain-policy-kept" / "store"
    plan, = (source / ".tallylock" / "plans").iterdir()
    folder = reg / "entries" / plan.name
    shutil.copytree(source, folder)
    claim = tally.format_claim(tally.plan_summary(folder, plan.name), {"count": 2})
    (folder / "entry.json").write_text(json.dumps({**META, "format": registry.ENTRY_FORMAT, "plan_id": plan.name, "claim": claim}))


@pytest.mark.parametrize("name", ["live", "vectors"])
def test_a_board_of_plain_plans_is_byte_for_byte_the_stored_one(tmp_path, name):
    # Outside of this repository: in a clone from GitHub every card links to its own file there.
    reg = tmp_path / "reg"
    if name == "vectors":
        plain_vectors(reg)
    else:
        shutil.copytree(FIXTURE / "registry", reg)
    out = tmp_path / "site"
    result = board.build(reg, out)
    assert result["excluded"] == 0 and result["rows"] == {"live": 4, "vectors": 8}[name]
    page = (out / "index.html").read_text()
    assert page.count(f"Built with TallyLock {__version__}.") == 1
    assert page.replace(f"Built with TallyLock {__version__}.", "Built with TallyLock 0.3.0.") == (FIXTURE / f"{name}.html").read_text()
    assert (out / "entries.json").read_bytes() == (FIXTURE / f"{name}.json").read_bytes()
