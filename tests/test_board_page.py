"""The page of the Receipts Board (0.3.10): tests, their models, one record. What a reader sees closed, what the owner may say, and what no data can break."""
import hashlib
import html
from html.parser import HTMLParser
import json
import re
import shutil

from pathlib import Path
import pytest

from test_board import FIXTURE, TESTS
from test_board_lock import CASES, FAILED, GENERATOR, KILLED, LOCKS, SETUP, built, cards, judged, lock_of, plan, put, runs, sections, stamped, text_of
from test_board_lock import services  # noqa: F401
from tallylock import board, boardlock, cli, registry
from tallylock.errors import TallyLockError


def plain(name, scores, *, setup=None, dataset="Speed", version=None, model=None, seed=0):
    """A plan without a lock. scores: (number, of how many) for each run, or None for a run without a score."""
    manifest = GENERATOR.base.plan(max(1, len(scores)))
    manifest["metadata"]["tallylock_plan"]["head"] = hashlib.sha1(f"{name} {seed}".encode()).hexdigest()
    if setup is None:
        setup = {**SETUP, "dataset": {"name": dataset, "version": version or "1"}, "model": {"name": model or name}}
    if setup:
        manifest["metadata"]["tallylock_plan"]["setup"] = setup
    doc = GENERATOR.base.Builder(None).doc([{"score": score} for score in scores], manifest=manifest, outputs=(1,))
    return {**doc, "label": {"title": name, "submitted_by": "alice", "links": []}}


def lines(page):
    """The closed line of each test, as a reader sees it."""
    return [text_of(part.split("</summary>")[0]) for part in sections(page)]


def dots(section):
    return [float(place) for place in re.findall(r'<u style="--x:([0-9.]+)"></u>', section.split("</summary>")[0])]


def buttons(section):
    return [html.unescape(label) for label in re.findall(r'<button type="button" aria-pressed="[a-z]+">(.*?)</button>', section)]


def words_file(reg, *tests, **owner):
    reg.mkdir(exist_ok=True)
    (reg/"board.json").write_text(json.dumps({"format": registry.WORDS_FORMAT, "tests": list(tests), **({"owner": owner} if owner else {})}))


class Tree(HTMLParser):
    """Every element closed where it was opened, and each id once."""
    VOID = {"meta", "link", "br"}

    def __init__(self, page):
        super().__init__()
        self.open, self.ids, self.closed_in = [], [], {}
        self.feed(page)
        assert self.open == []

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if tag not in self.VOID:
            self.open.append((tag, attributes.get("class")))
        if "id" in attributes:
            self.ids.append(attributes["id"])
            self.closed_in[attributes["id"]] = [css for name, css in self.open if name == "details"]

    def handle_endtag(self, tag):
        assert self.open and self.open.pop()[0] == tag, tag


def mixed(reg):
    """A board with what the page has to bear: two settings, a similar name, plain numbers, no setup, a failed run, no score, one run."""
    cold = {**SETUP, "decoding": {**SETUP["decoding"], "temperature": "0"}}
    other = lock_of(["case-xx", *CASES[1:]])
    for title, lock, specs, setup in (
            ("Alpha", lock_of(), runs(17, FAILED, 16, 17, KILLED), SETUP), ("Beta", lock_of(), runs(16, 16, 15), SETUP), ("Gamma", lock_of(), runs(12), SETUP),
            ("Delta", lock_of(), [FAILED, KILLED], SETUP), ("Alpha", lock_of(), runs(19, 19, 19), cold), ("Else", other, runs(2, 2), None)):
        put(reg, plan(lock, specs, title=title, setup=setup and {**setup, "model": {"name": title}}))
    for doc in (plain("Fast", [(1274, 1), (1200, 1)]), plain("Slow", [(99, 1), (101, 1)]), plain("Counts", [(107, 400), (120, 400)], dataset="Counted"),
                plain("Nobody", [(1, 2), (1, 2)], setup={}), plain("Nothing", [None, None], dataset="Empty")):
        put(reg, doc)
    return reg


# 1, 2, 6, 7 and 12: one page from the generator, that holds together, asks nobody and needs no script.

def test_the_page_is_whole_and_asks_no_other_site(tmp_path):
    result, page, data = built(mixed(tmp_path/"reg"), tmp_path/"site")
    assert result["excluded"] == 0 and result["rows"] == len(cards(page)) == 11
    tree = Tree(page)
    assert len(set(tree.ids)) == len(tree.ids)
    # Each record stands inside its test, and nothing but the script closes a list or a record.
    assert all(tree.closed_in[slug] == ["test", "entry"] for slug in cards(page))
    assert not re.search(r"<details[^>]* open| hidden(?!>Copy)", page.split("<main>")[1].split("<script>")[0])
    assert page.count("<script") == 1 and not re.search(r"@import|url\(|<img|<link", page)
    assert not re.search(r"""(?:src|href)=["'](?:https?:)?//(?!example\.org)""", page)
    # The CSS hides a list only when the script has said that it runs.
    hides = re.findall(r"([^{}]*)\{[^{}]*display: none;?[^{}]*\}", re.sub(r"/\*.*?\*/", "", board._STYLE, flags=re.S))
    assert [rule.strip() for rule in hides if ".set" in rule or ".old" in rule or ".in" in rule] == [".js .set.off"]
    paper = board._STYLE.split("@media print {")[1].split("\n}")[0]
    assert "details::details-content { display: block; content-visibility: visible;" in paper and ".js .set.off { display: block; }" in paper
    assert "prefers-reduced-motion: reduce" in board._STYLE and "prefers-reduced-motion: reduce" in board._SCRIPT
    assert "::details-content" not in board._STYLE.replace("details::details-content { display: block;", "")
    # Nobody has to believe the page: every number of the data is on it.
    text = html.unescape(page)
    assert all(row["claim"] in text and row["recheck"] in text for row in data["rows"])
    assert all(attempt["score"] is None or attempt["score"] in text for row in data["rows"] for attempt in row["attempts"])


def test_an_old_link_still_opens_the_same_record(tmp_path):
    """The names were given out plan by plan, in the order that the page had. Two records with one title must not swap their links."""
    reg = mixed(tmp_path/"reg")
    _, page, data = built(reg, tmp_path/"site")
    plans = {slug: re.search(r'id="claim:([0-9a-f]{12})"', card)[1] for slug, card in cards(page).items()}
    # With 0.3.9 the ranking with the most plans gave out its names first, so the cold Alpha had the second name.
    alphas = {slug: next(row for row in data["rows"] if row["plan_id"].startswith(plan)) for slug, plan in plans.items() if slug.startswith("alpha")}
    assert {slug: row["setup"]["decoding"]["temperature"] for slug, row in alphas.items()} == {"alpha": "0.7", "alpha-2": "0"}
    # Under two locks the older one came first, and without a checked time the one with the first name. The score never decided.
    for name, passed in (("a set", 5), ("b set", 20)):
        lock = LOCKS.build("cases-jsonl-v1", CASES, name, {"conditions": [{"name": "pass", "source": "any", "test": "==", "value": "1"}]})
        put(tmp_path/"two", plan(lock, runs(passed, passed), title="Same"))
    two = cards(built(tmp_path/"two", tmp_path/"site-two")[1])
    assert "25.0%" in two["same"] and "100.0%" in two["same-2"]
    words_file(reg, {"sha256": LOCKS.digest(lock_of()), "name": "First"})
    again = built(reg, tmp_path/"again")[1]
    assert {slug: re.search(r'id="claim:([0-9a-f]{12})"', card)[1] for slug, card in cards(again).items()} == plans and list(cards(again)) != list(cards(page))


def test_no_title_can_take_the_link_of_a_test_or_of_a_button(tmp_path):
    titles = ["test:golden-set", "test-golden-set", "claim:x", "Test: golden set", "test"]
    for number, title in enumerate(titles):
        put(tmp_path/"reg", plan(lock_of(), runs(10 + number, 11), title=title))
    page = built(tmp_path/"reg", tmp_path/"site")[1]
    tree = Tree(page)
    assert "test:golden-set" in tree.ids and tree.closed_in["test:golden-set"] == ["test"]
    assert len(set(tree.ids)) == len(tree.ids) and all(re.fullmatch("[a-z0-9-]+", slug) for slug in cards(page))


# 4, 5, 10 and 11: what the closed lines say.

def test_a_closed_test_says_its_models_its_runs_and_its_scale(tmp_path):
    page = built(mixed(tmp_path/"reg"), tmp_path/"site")[1]
    said = sorted(lines(page))
    assert said == sorted(["Counted 28% 1 model, 2 runs", "Empty no score 1 model, 2 runs", "No setup recorded 50% 1 record, 2 runs",
                           "Speed 100.000 to 1237.000 2 models, 4 runs, own scale",
                           "golden set Not the only test with a name like this 60% to 83% 4 models, 14 runs", "golden set Not the only test with a name like this 10% 1 record, 2 runs"])
    # Every dot is one of them, on a scale from 0 to 100, or on the test's own.
    assert "Each dot is one record<span class=\"most\">, in percent from 0 to 100</span>." in page
    found = {re.search("<h2>(.*?)</h2>", part)[1]: part for part in sections(page)}
    assert dots(found["Counted"]) == [28.4] and dots(found["No setup recorded"]) == [50] and dots(found["Empty"]) == []
    speed = found["Speed"]
    assert dots(speed) == [float(place) for place in re.findall(r'<u style="--x:([0-9.]+)"></u></span><span class="num">', speed)] and dots(speed)[0] > dots(speed)[1]


@pytest.mark.parametrize("scores, says", [
    ([(107, 400), (120, 400)], "28.4%"), ([(3, 4), (3, 4)], "75.0%"), ([(1, 1), (1, 1)], "1.000"), ([(74, 100), (74, 100)], "0.740"), ([(500, 400), (500, 400)], "1.250"),
    ([(1, 3), (3, 4)], "0.542")])
def test_a_score_is_in_percent_only_when_every_run_counted_a_share_of_one_number(tmp_path, scores, says):
    """0.74 can be anything. 5 of 4, and a third beside a quarter, are no share of the cases of one test."""
    put(tmp_path/"reg", plain("One", scores))
    page = built(tmp_path/"reg", tmp_path/"site")[1]
    card, = cards(page).values()
    share = says.endswith("%")
    assert f'<span class="num">{says}</span>' in card and ("own scale" in page.split("<script>")[0]) != share
    assert ("The scale is zoomed in." in page) == share and ("These scores are no percentages, so the test has a scale of its own." in page) != share
    assert ("%" in text_of(card).replace("95% range", "").replace("95% CI", "")) == share and ("means" in card) == share


def test_a_test_without_a_score_takes_no_scale_from_the_others(tmp_path):
    for doc in (plain("Counts", [(107, 400), (120, 400)]), plain("Nothing", [None, None], dataset="Empty")):
        put(tmp_path/"reg", doc)
    page = built(tmp_path/"reg", tmp_path/"site")[1]
    assert '<span class="wide" aria-hidden="true"><span>0%</span><span>100%</span></span>' in page and "own scale" not in page.split("<script>")[0]
    assert '<span class="num">no score</span>' in page and "No run has a score, so there is no average. The record has 2 runs." in page


def test_one_record_without_counts_makes_the_whole_test_plain(tmp_path):
    for doc in (plain("Counts", [(107, 400), (120, 400)]), plain("Decimal", [(74, 100), (73, 100)])):
        put(tmp_path/"reg", doc)
    page = built(tmp_path/"reg", tmp_path/"site")[1]
    assert re.findall(r'<span class="num">(.*?)</span>', page) == ["0.735", "0.284"] and lines(page) == ["Speed 0.284 to 0.735 2 models, 4 runs, own scale"]


@pytest.mark.parametrize("text, whole, full", [
    ("0.996", "99.6%", "99.6%"), ("0.995", "99.5%", "99.5%"), ("0.994", "99%", "99.4%"), ("0.004", "0.4%", "0.4%"), ("1.000", "100%", "100.0%"),
    ("0.000", "0%", "0.0%"), ("0.625", "63%", "62.5%"), ("0.29412", "29%", "29.412%")])
def test_a_rounded_number_never_says_all_or_nothing_when_it_was_not(text, whole, full):
    assert (board._whole(text, True), board._figure(text, True)) == (whole, full)
    assert board._whole(text, False) == board._figure(text, False) == text


def test_the_line_of_a_model_says_what_is_missing(tmp_path, services):  # noqa: F811
    reg = tmp_path/"reg"
    put(reg, stamped(plan(lock_of(), runs(12, 14, 13), title="Stamped"), services[0], "20261106120000Z"))
    put(reg, plan(lock_of(), [*runs(17), FAILED, KILLED, *runs(16, tag="b"), FAILED], title="Failed twice"))
    put(reg, plain("No score", [(1, 2), None, (1, 2)]))
    page = built(reg, tmp_path/"site")[1]
    closed = {slug: text_of(card.split("</summary>")[0]) for slug, card in cards(page).items()}
    assert closed["failed-twice"] == "Failed twice ✕ 2 of 5 runs failed, ✕ 1 of 5 runs aborted, no checked time 82.5%"
    assert closed["stamped"] == "Stamped newest run without a checked time 65.0%"
    assert closed["no-score"] == "No score 1 run without a score, no checked time 50.0%"


def test_neighbours_say_when_nobody_can_tell_them_apart(tmp_path):
    """Silence reads as clearly apart. So each pair of neighbours that is not says so, also beside plain plans and one with a single run."""
    page = built(mixed(tmp_path/"reg"), tmp_path/"site")[1]
    warm = next(part for part in sections(page) if 'id="alpha"' in part).split('<ol class="ladder">')[1]
    assert re.findall(r'<li class="tie-link">(.*?)</li>|<details class="entry" id="(.*?)"', warm) == [
        ("", "alpha"), ("These two are too close to call", ""), ("", "beta"), ("Not enough runs to tell these two apart", ""), ("", "gamma"),
        ("Not enough runs to tell these two apart", ""), ("", "delta")]
    reg = tmp_path/"plain"
    for doc in (plain("A", [(9, 1), (10, 1), (11, 1)]), plain("B", [(9, 1), (10, 1), (10, 1)]), plain("C", [(2, 1), (3, 1), (2, 1)]), plain("D", [(1, 1)])):
        put(reg, doc)
    page = built(reg, tmp_path/"site-plain")[1]
    assert re.findall(r'<li class="tie-link">(.*?)</li>|<details class="entry" id="(.*?)"', page) == [
        ("", "a"), ("These two are too close to call", ""), ("", "b"), ("", "c"), ("Not enough runs to tell these two apart", ""), ("", "d")]
    # What cannot be compared at all is counted at the end of the page.
    assert "Ties and warnings: 1 pair too close to call</summary>" in page


def test_what_is_not_comparable_and_what_did_not_verify_stands_on_the_page(tmp_path):
    reg = tmp_path/"reg"
    for name, version in (("A", "1"), ("B", "2")):
        put(reg, plain(name, [(9, 1), (10, 1), (11, 1)], setup={**SETUP, "dataset": {"name": "D", "sha256": "dd" * 32}, "harness": {"name": "h", "version": version}}))
    broken = reg/"entries"/("ab" * 32)
    broken.mkdir()
    (broken/"entry.json").write_text("{}")
    page = built(reg, tmp_path/"site")[1]
    assert "Ties and warnings: 1 pair not comparable</summary>" in page and re.search(r"\(differs in harness\)</strong>: (A and B|B and A)</li>", page)
    after = page.split('<div class="after">')[1]
    assert after.index("<h2>Could not verify</h2>") < after.index("<code>abababababab</code>") < after.index("Ties and warnings")
    assert not any("Could not verify" in part for part in sections(page))


# 8 and 15: many tests, many models, and what the buttons say.

def test_a_setting_has_its_button_and_names_what_differs(tmp_path):
    cold = {**SETUP, "decoding": {**SETUP["decoding"], "temperature": "0"}}
    long = {**SETUP, "decoding": {"temperature": "0.7", "stop": "a stop word that is far too long for any button on a phone"}}
    reg = tmp_path/"reg"
    for title, setup in (("Warm", SETUP), ("Cold", cold)):
        put(reg, plan(lock_of(), runs(12, 14), title=title, setup=setup))
    section, = sections(built(reg, tmp_path/"one")[1])
    assert sorted(buttons(section)) == ["Temperature 0", "Temperature 0.7"] and section.count('aria-pressed="true"') == 1
    assert "Temperature sets how freely a model picks its words." in section
    # Each button shows the list in the same place: the line above it says the same.
    said = [re.search(r"Settings: temperature <?.*?([0-9.]+)", text_of(part))[1] for part in section.split('<div class="set">')[1:]]
    assert [f"Temperature {value}" for value in said] == buttons(section)
    for title, setup in (("Long", long), ("Unknown", None)):
        put(reg, plan(lock_of(), runs(12, 14), title=title, setup=setup))
    section, = sections(built(reg, tmp_path/"two")[1])
    assert sorted(buttons(section)) == ["Settings not recorded", "max_tokens 100, temperature 0", "max_tokens 100, temperature 0.7", "stop a stop word that is far too long for any b…"]


@pytest.mark.parametrize("own, labels", [
    ([({}, {"temperature": "0.7"}), ({}, {"temperature": "0"})], ["Temperature 0.7", "Temperature 0"]),
    ([({}, {"a": "1", "top_p": "1"}), ({}, {"a": "1", "top_p": "0.9"})], ["Top_p 1", "Top_p 0.9"]),
    ([({}, {"a": "1", "b": "1"}), ({}, {"a": "1", "b": "2"}), ({}, {"a": "2", "b": "1"})], ["a 1, b 1", "a 1, b 2", "a 2, b 1"]),
    ([({}, {"a": "1"}), (None, {})], ["Settings recorded", "Settings not recorded"]),
    ([({}, {}), ({}, {})], ["Settings 1", "Settings 2"]),
    ([({}, {"a": "1", "temperature": "0.7"}), ({}, {"a": "2", "temperature": "0"})], ["Temperature 0.7", "Temperature 0"]),
    ([({}, {"a": "1"}), ({}, {"b": "2"})], ["a 1", "b 2"]),
    ([({}, {"a": "x" * 50 + "1", "b": "1"}), ({}, {"a": "x" * 50 + "2", "b": "1"}), ({}, {"a": "y", "b": "2"})], [f"1: a {'x' * 45}…", f"2: a {'x' * 45}…", "a y, b 2"])])
def test_two_buttons_never_say_the_same(own, labels):
    assert boardlock._labels([(setup, facts, []) for setup, facts in own]) == labels


def test_metrics_and_entries_without_a_rank_have_their_place(tmp_path):
    lock, reg = lock_of(profile="deepeval-test-run-v2"), tmp_path/"reg"
    for title, limit, held in (("Strict", "0.7", True), ("Easy", "0.5", True), ("Odd", "0.5", False)):
        put(reg, plan(lock, judged(runs(12, 14), ("Correctness", limit), held=held), title=title, setup=SETUP))
    section, = sections(built(reg, tmp_path/"site")[1])
    assert sorted(buttons(section)) == ["“Correctness” 0.5 (20 cases)", "“Correctness” 0.7 (20 cases)"]
    # No button leads to the entry without a rank: it always stands below, with the reason in front.
    assert section.count('<div class="set">') == 2 and section.count('<div class="apart">') == 1
    apart = section.split('<div class="apart">')[1]
    assert apart.index("<b>Not ranked:</b> the DeepEval metrics of this entry did not fit into the record") < apart.index('id="odd"')


def test_a_model_is_a_dot_once_when_it_has_two_settings(tmp_path):
    """The dots are those of the first setting only when each model has that one. Else every record is a dot, and the line counts records."""
    cold = {**SETUP, "decoding": {"temperature": "0"}}
    reg = tmp_path/"reg"

    def add(title, model, setup, passed):
        put(reg, plan(lock_of(), runs(passed, passed), title=title, setup={**setup, "model": {"name": model}}))
    for title, model, setup, passed in (("A", "a", SETUP, 10), ("B", "b", SETUP, 12), ("A cold", "a", cold, 18)):
        add(title, model, setup, passed)
    _, page, _ = built(reg, tmp_path/"one")
    assert lines(page) == ["golden set 50% to 60% 2 models, 6 runs"] and dots(sections(page)[0]) == [60, 50] and "Each dot is one model" in page
    add("C cold", "c", cold, 19)
    _, page, _ = built(reg, tmp_path/"two")
    assert lines(page) == ["golden set 50% to 95% 4 records, 8 runs"] and sorted(dots(sections(page)[0])) == [50, 60, 90, 95] and "Each dot is one record" in page
    # Two records of one model in one list are two dots, so nobody can call them two models, or one.
    for number in (10, 14):
        put(tmp_path/"twice", plan(lock_of(), runs(number, number), title=f"A {number}", setup={**SETUP, "model": {"name": "a"}}))
    assert lines(built(tmp_path/"twice", tmp_path/"three")[1]) == ["golden set 50% to 70% 2 records, 4 runs"]
    # The first list can be the one without a score.
    for title, model, setup, specs in (("A", "a", SETUP, [FAILED]), ("B", "b", SETUP, [KILLED]), ("A cold", "a", cold, runs(10))):
        put(tmp_path/"none", plan(lock_of(), specs, title=title, setup={**setup, "model": {"name": model}}))
    assert lines(built(tmp_path/"none", tmp_path/"four")[1]) == ["golden set 50% 2 models, 3 runs"]


def test_many_tests_and_many_models_stay_one_short_line_each(tmp_path):
    reg = tmp_path/"reg"
    for number in range(20):
        put(reg, plain(f"Model {number}", [(number, 40), (number + 1, 40)], dataset=f"Test {number}"))
    for number in range(40):
        put(reg, plain(f"Other {number}", [(number, 50), (number + 1, 50)], dataset="Test 0", model=f"m{number}"))
    result, page, _ = built(reg, tmp_path/"site")
    assert result["rows"] == 60 and len(sections(page)) == 20 and len(cards(page)) == 60 and len(page.encode()) < 500_000
    assert max(len(line) for line in lines(page)) < 60 and "Test 0 1% to 79% 41 models, 82 runs" in lines(page)
    assert sorted(len(dots(part)) for part in sections(page)) == [1] * 19 + [41]
    Tree(page)


# 12: odd data.

@pytest.mark.parametrize("scores", [[(1, 2)], [(1, 2)] * 3, [None], [None, (0, 1)], [(0, 1), (0, 1)], [(10**12, 1), (1, 10**6)], [(1, 10**9), (1, 10**9)], [(1, 10**9)], [(10**15, 1), (10**15 + 1, 1)]])
def test_odd_scores_do_not_stop_the_board(tmp_path, scores):
    put(tmp_path/"reg", plain("Odd", scores))
    put(tmp_path/"reg", plain("Other", scores, seed=1, dataset="Else"))
    result, page, _ = built(tmp_path/"reg", tmp_path/"site")
    assert result["rows"] == 2 and result["excluded"] == 0
    Tree(page)
    places = [float(place) for place in re.findall(r"--x:([^\";]+)\"", page)]
    assert all(0 <= place <= 100 for place in places) and "nan" not in page.split("<script>")[0].lower().replace("nano", "")


@pytest.mark.parametrize("axis", [(0.0, 1.0), (0.2, 0.3), (-5.4, 5.4), (99.0, 1337.0), (0.4999, 0.5001), (-1e12, 1e12)])
def test_a_scale_has_two_to_five_round_numbers(axis):
    found = board._ticks(axis, False)
    assert 2 <= len(found) <= 5 and len({text for text, _ in found}) == len(found)
    assert [float(text.replace(",", "")) for text, _ in found] == pytest.approx([axis[0] + float(place) / 100 * (axis[1] - axis[0]) for _, place in found], abs=(axis[1] - axis[0]) / 5000)


def test_long_numbers_on_a_scale_leave_each_other_room():
    assert board._apart([("60%", "5.00"), ("70%", "35.00"), ("80%", "65.00")]) == [("60%", "5.00"), ("70%", "35.00"), ("80%", "65.00")]
    long = [(f"99,999,999,9{k}0", f"{20 * k}.00") for k in range(5)]
    assert board._apart(long) == [long[0], long[4]] and board._apart([]) == [] and board._apart([("9" * 60, "1.00"), ("9" * 60, "99.00")]) == [("9" * 60, "1.00")]


def test_a_number_at_the_end_of_a_scale_leans_inwards():
    """Half of it would stand outside of a small screen, and the page could then be moved sideways."""
    assert [("edge" in board._label("99.0%", place)) for place in ("0.00", "7.99", "8.00", "50.00", "92.00", "92.01", "100.00")] == [True, True, False, False, False, True, True]
    assert board._label("70%", "50.00") == '<i style="--x:50.00">70%</i>'
    assert re.search(r"\.axis \.own i, \.axis \.edge \{ transform: translateX\(calc\(var\(--x\) \* -1%\)\); \}", board._STYLE if hasattr(board, "_STYLE") else Path(board.__file__).read_text())


def test_a_record_without_a_receipt_file_has_no_dead_button():
    """One that is too large for a file of its own is checked in its folder."""
    assert board._in_browser({"_receipt": None}) == "" and "Receipt file" in board._in_browser({"_receipt": "abc.tallylock.json", "_check": "../verify/"})


# 3, 9 and 13: the words of the owner.

OURS = {"sha256": "dd" * 32, "name": "Short", "kind": "Two words", "about": "One sentence.", "order": "Not a ranking."}


def test_a_board_without_words_says_nothing_in_the_name_of_an_owner(tmp_path):
    page = built(mixed(tmp_path/"reg"), tmp_path/"site")[1]
    assert '<header class="top">' not in page and "Schibsted Grotesk" in page and "@font-face" not in page and "<link" not in page
    assert "Triple" not in page and "our own" not in page and "luck" not in page and "words of whoever keeps this board" not in page
    assert "Sorted by score." in page and "All models of a list have the same recorded prompt and settings." in page


def test_the_words_of_the_owner_stand_where_they_belong(tmp_path):
    reg, lock = tmp_path/"reg", lock_of()
    put(reg, plan(lock, runs(12, 14), title="Model on the golden set", setup=SETUP))
    put(reg, plain("Other", [(1, 2), (1, 2)]))
    words_file(reg, {**OURS, "sha256": LOCKS.digest(lock)}, {"sha256": "ab" * 32, "name": "Not on this board"}, home={"text": "MY::LAB", "accent": "::", "link": "https://example.org/"},
               links=[{"text": "How to submit", "link": "/submit/#here"}], note="All of it is ours.", font="/assets/a.woff2", icon="/icon.svg", address="https://example.org/board/")
    (reg/"benchmarks.json").write_text(json.dumps({"format": registry.BENCHMARKS_FORMAT, "asks": {LOCKS.digest(lock): "Twenty sums."}}))
    _, page, data = built(reg, tmp_path/"site")
    Tree(page)
    ours, other = sections(page)
    assert 'id="test:short"' in ours and "<h2>Short</h2><span class=\"kind\">Two words</span>" in ours and "Not on this board" not in page
    assert ours.index('<p class="what">One sentence.</p>') < ours.index('<ol class="ladder">') < ours.index("Not a ranking.")
    about = ours[ours.index("<summary>About this test</summary>"):]
    assert '<p class="bench-title">golden set</p>' in about and "Twenty sums." in about and "Twenty sums." not in ours[:ours.index("<summary>About")]
    assert "Sorted by score" not in ours and "Sorted by score" in other and "<h2>Speed</h2>" in other
    assert '<header class="top"><a class="home" href="https://example.org/">MY<i>::</i>LAB</a><nav><a href="/submit/#here">How to submit</a></nav></header>' in page
    assert board._top({"home": {"text": "A", "link": "/"}}) == '<header class="top"><a class="home" href="/">A</a></header>\n'
    head, foot = page.split("</head>")[0], page.split("<footer>")[1]
    assert '<link rel="icon" href="/icon.svg">' in head and '<link rel="canonical" href="https://example.org/board/">' in head and "src: url(/assets/a.woff2)" in head
    assert foot.startswith("\n<p>All of it is ours. When this page was built") and "As their submitter" not in foot and "All 2" not in foot
    how = page[page.index("<summary>How to read this board</summary>"):page.index("<footer>")]
    assert "are the words of whoever keeps this board. TallyLock does not check them." in how and "Both records name “alice” as their submitter." in how
    assert "The owner of this board chose the order of the tests." in how
    # The data is what TallyLock found, and nothing of what the owner says.
    assert "Short" not in json.dumps(data) and "example.org/board" not in json.dumps(data)


def test_the_order_is_the_owners_then_the_oldest_time_and_never_the_number_of_records(tmp_path, services):  # noqa: F811
    reg, sums = tmp_path/"reg", {}
    for name, moment, records in (("Old", "20261101120000Z", 1), ("Middle", "20261110120000Z", 5), ("New", "20261120120000Z", 1), ("None", None, 6)):
        lock = LOCKS.build("cases-jsonl-v1", [f"{name} {number}" for number in range(20)], name, {"conditions": [{"name": "pass", "source": "any", "test": "==", "value": "1"}]})
        sums[name] = LOCKS.digest(lock)
        for number in range(records):
            doc = plan(lock, runs(10, 11, tag=f"{name}{number}"), title=f"{name} {number}")
            put(reg, stamped(doc, services[0], moment) if moment else doc)

    def order(place):
        page = built(reg, tmp_path/place)[1]
        return re.findall(r"<h2>(.*?)</h2>", page), "chose the order" in page
    assert order("a") == (["Old", "Middle", "New", "None"], False)
    words_file(reg, {"sha256": sums["New"]}, {"sha256": sums["Old"]})
    assert order("b") == (["New", "Old", "Middle", "None"], True)
    words_file(reg)
    assert order("c") == (["Old", "Middle", "New", "None"], False)


TWIN, WARNS = "Not the only test with a name like this", "Another benchmark on this board has the same name, or one that looks like it. They are not the same: "


def named_lock(name, cases=CASES):
    return LOCKS.build("cases-jsonl-v1", cases, name, {"conditions": [{"name": "pass", "source": "any", "test": "==", "value": "1"}]})


def on_dataset(title, sha256, name="Speed", scores=((1, 2), (1, 2))):
    """A plain plan that says that it ran on the dataset with this digest. Nobody checks that."""
    return plain(title, list(scores), setup={**SETUP, "dataset": {"name": name, "sha256": sha256}, "model": {"name": title}})


@pytest.mark.parametrize("long, short, theirs, theirs_short, alike", [
    ("GSM8K, 1,319 questions", "GSM8K", "GSM8K", None, True), ("GSM8K, 1,319 questions", "GSM8K", "g5m-8k", None, False), ("GSM8K, 1,319 questions", "GSM8K", "gsm-8K", None, True),
    ("GSM8K, 1,319 questions", "GSM8K", "GSM8K: 1319 questions", None, True), ("Long one", "GSM8K", "Another", "GSM8K", True), ("Long one", "Short one", "Another", "Long one", True),
    ("GSM8K, 1,319 questions", "GSM8K", "Speed", None, False), ("GSM8K, 1,319 questions", "GSM8K", "Speed", "Fast", False)])
def test_a_name_of_the_owner_and_a_name_of_the_record_that_look_the_same_are_told(tmp_path, long, short, theirs, theirs_short, alike):
    """A stranger's lock can have the short name that the owner gave to another test, with 20 easy cases behind it."""
    reg, ours, other = tmp_path/"reg", named_lock(long), named_lock(theirs, [f"easy-{number}" for number in range(20)])
    put(reg, plan(ours, runs(12, 14), title="Ours"))
    put(reg, plan(other, runs(20, 20), title="Stranger"))
    words_file(reg, {"sha256": LOCKS.digest(ours), "name": short}, *([{"sha256": LOCKS.digest(other), "name": theirs_short}] if theirs_short else []))
    page = built(reg, tmp_path/"site")[1]
    assert [(TWIN in line, part.count(WARNS + "compare the lock.")) for line, part in zip(lines(page), sections(page))] == [(alike, int(alike))] * 2


@pytest.mark.parametrize("theirs, alike", [("GSM8K", True), ("gsm 8k", True), ("gsm8k-main", True), ("Speed", False)])
def test_a_plain_test_with_the_name_of_a_test_of_the_owner_says_so_too(tmp_path, theirs, alike):
    """The tests of the owner can be plain ones. Two plain tests say nothing about a name that they share, unless the owner speaks for one of them."""
    reg = tmp_path/"reg"
    put(reg, on_dataset("Ours", "aa" * 32, "gsm8k-main"))
    put(reg, on_dataset("Stranger", "bb" * 32, theirs))
    assert "looks like it" not in built(reg, tmp_path/"bare")[1]
    words_file(reg, {"sha256": "aa" * 32, "name": "GSM8K"})
    page = built(reg, tmp_path/"site")[1]
    assert [(TWIN in line, part.count(WARNS + "compare the dataset.")) for line, part in zip(lines(page), sections(page))] == [(alike, int(alike))] * 2
    assert [re.findall("Dataset <b>(.*?)</b>", part) for part in sections(page)] == [["aa" * 6], ["bb" * 6]]
    # Whoever speaks for both knows that they have one name.
    words_file(reg, {"sha256": "aa" * 32, "name": "GSM8K"}, {"sha256": "bb" * 32})
    assert "looks like it" not in built(reg, tmp_path/"both")[1]
    # Beside a lock, a plain test says that it has none.
    put(reg, plan(named_lock("GSM8K"), runs(20, 20), title="Lock"))
    ours = sections(built(reg, tmp_path/"lock")[1])[0]
    assert ours.count(WARNS + "this one has no lock.") == 1


def test_no_record_on_our_dataset_hides_a_name_with_another_one(tmp_path):
    """The best record gives the long name of a plain test. The names of the others count too."""
    reg = tmp_path/"reg"
    put(reg, on_dataset("Ours", "aa" * 32, "Sums"))
    put(reg, on_dataset("Stranger", "aa" * 32, "Something else", ((2, 2), (2, 2))))
    put(reg, plan(named_lock("sums"), runs(20, 20), title="Lock"))
    assert sorted(TWIN in line for line in lines(built(reg, tmp_path/"site")[1])) == [True, True]


def test_a_plain_plan_with_the_digest_of_our_lock_gets_no_word_and_no_place_of_the_owner(tmp_path):
    """Anyone can write any digest into setup.dataset.sha256. The digest of a lock that is on the board belongs to that lock."""
    reg, first, second = tmp_path/"reg", named_lock("Ours, the long name"), named_lock("Second", ["a", "b"])
    put(reg, plan(first, runs(12, 14), title="First"))
    put(reg, plan(second, runs(1, 1, cases=2), title="Second"))
    put(reg, on_dataset("Stranger", LOCKS.digest(first), "A name", ((2, 2), (2, 2))))
    words_file(reg, {**OURS, "sha256": LOCKS.digest(first)}, {"sha256": LOCKS.digest(second)})
    (reg/"benchmarks.json").write_text(json.dumps({"format": registry.BENCHMARKS_FORMAT, "asks": {LOCKS.digest(first): "Twenty sums."}}))
    page = built(reg, tmp_path/"site")[1]
    assert re.findall(r"<h2>(.*?)</h2>", page) == ["Short", "Second", "A name"]
    assert re.findall(r'id="(test:[^"]+)"', page) == ["test:short", "test:second", "test:a-name"]
    assert [page.count(text) for text in ("Two words", "One sentence.", "Not a ranking.", "Twenty sums.")] == [1, 1, 1, 1]
    theirs = sections(page)[2]
    assert "Stranger" in theirs and "The owner of this board says" not in theirs and "Sorted by score." in theirs
    # A plain test with a digest of its own keeps its words.
    words_file(reg, {**OURS, "sha256": "cc" * 32})
    put(reg, on_dataset("Plain", "cc" * 32, "Plain name"))
    page = built(reg, tmp_path/"plain")[1]
    assert re.findall(r"<h2>(.*?)</h2>", page)[0] == "Short" and "Two words" in sections(page)[0]


def test_words_that_no_test_has_leave_no_sentence_about_the_owner(tmp_path):
    """After a typing error in a digest nobody chose an order, and no short name stands on the page."""
    reg, lock = tmp_path/"reg", named_lock("Sums")
    put(reg, plan(lock, runs(12, 14), title="One"))
    put(reg, plain("Other", [(1, 2), (1, 2)]))
    words_file(reg)
    without = built(reg, tmp_path/"without")[1]
    words_file(reg, {**OURS, "sha256": "ab" * 32})
    page = built(reg, tmp_path/"typo")[1]
    assert "chose the order" not in page and "words of whoever keeps this board" not in page
    assert "The tests stand in the order of their oldest checked time, not of their scores." in page and page == without


GOOD = {"format": registry.WORDS_FORMAT, "tests": [OURS], "owner": {
    "home": {"text": "A::B", "accent": "::", "link": "https://example.org/"}, "links": [{"text": "x", "link": "/a/b.html#c"}] * 6, "note": "n", "font": "/a.woff2", "icon": "/i.svg", "address": "https://example.org/b/"}}


@pytest.mark.parametrize("value", [GOOD, {"format": registry.WORDS_FORMAT}, {"format": registry.WORDS_FORMAT, "tests": [], "owner": {}}, {**GOOD, "tests": [{"sha256": "ab" * 32}]},
                                   {**GOOD, "owner": {"home": {"text": "A", "link": "/"}}}, {**GOOD, "owner": {"links": [{"text": "x", "link": "https://a.example:8000/p?q=1&r=%20#s"}]}}])
def test_words_in_the_right_form(tmp_path, value):
    (tmp_path/"board.json").write_text(json.dumps(value))
    assert registry.words(tmp_path) == value


def owner(**change):
    return {**GOOD, "owner": {**GOOD["owner"], **change}}


@pytest.mark.parametrize("value", [
    [], "x", {}, {**GOOD, "format": "tallylock.registry-board.v2"}, {**GOOD, "more": 1}, {**GOOD, "tests": {}}, {**GOOD, "tests": [{"name": "x"}]}, {**GOOD, "tests": [OURS, OURS]},
    {**GOOD, "tests": [{**OURS, "sha256": "DD" * 32}]}, {**GOOD, "tests": [{**OURS, "sha256": 5}]}, {**GOOD, "tests": [{**OURS, "color": "red"}]},
    *({**GOOD, "tests": [{**OURS, key: text}]} for key, most in (("name", 40), ("kind", 60), ("about", 400), ("order", 300)) for text in ("x" * (most + 1), "", " x", "a\u202eb", "a\nb", None, 5)),
    {**GOOD, "owner": []}, owner(more="x"), owner(home="x"), owner(home={"text": "x"}), owner(home={"text": "A", "accent": "B", "link": "/"}), owner(home={"text": "A", "link": "/", "x": 1}),
    owner(links={}), owner(links=[{"text": "x", "link": "/"}] * 7), owner(links=[{"text": "x" * 41, "link": "/"}]), owner(links=[{"text": "x", "link": "/", "accent": "x"}]),
    *(owner(links=[{"text": "x", "link": link}]) for link in ("javascript:alert(1)", "http://example.org/", "//evil.example/", "data:text/html,x", "https://", "https://a b/", "x", "", 5, 'https://example.org/"', "https://user@evil.example/", "/" + "a" * 400)),
    *(owner(**{name: place}) for name in ("font", "icon") for place in ("https://example.org/a.woff2", "//evil.example/a", "/a b", "/a)", "/a\"", "/a;b", "a.woff2", "", 5, None)),
    owner(address="/board/"), owner(address="http://example.org/"), owner(address=None), owner(note="x" * 401), owner(note=" "), owner(note=5)])
def test_words_in_another_form_end_the_command_with_exit_2_and_never_reach_a_page(tmp_path, capsys, value):
    put(tmp_path/"reg", plan(lock_of(), runs(12, 14), title="One"))
    (tmp_path/"reg"/"board.json").write_text(json.dumps(value))
    assert cli.main(["board", str(tmp_path/"reg"), "--out", str(tmp_path/"site")]) == 2
    assert "board.json is not in the right form" in capsys.readouterr().err and not (tmp_path/"site"/"index.html").exists()
    # It is the business of the board alone.
    assert cli.main(["registry", "verify", str(tmp_path/"reg")]) == 0


@pytest.mark.parametrize("raw", [b"", b"{", b"\xff\xfe", b"[" * 100000])
def test_a_file_of_words_that_is_no_json(tmp_path, raw):
    (tmp_path/"board.json").write_bytes(raw)
    with pytest.raises(TallyLockError, match="board.json is not in the right form") as error:
        registry.words(tmp_path)
    assert error.value.code == 2


def test_the_words_of_the_owner_are_text_and_no_markup(tmp_path):
    lock, evil = lock_of(), '"><script>x</script>'
    put(tmp_path/"reg", plan(lock, runs(12, 14), title="One"))
    words_file(tmp_path/"reg", {"sha256": LOCKS.digest(lock), "name": evil, "kind": evil, "about": evil, "order": evil}, note=evil, home={"text": evil, "accent": "<", "link": "/"},
               links=[{"text": evil, "link": "/"}])
    page = built(tmp_path/"reg", tmp_path/"site")[1]
    Tree(page)
    assert page.count("<script") == 1 and evil not in page and page.count("&lt;script&gt;x&lt;/script&gt;") >= 6


def test_the_words_stand_in_a_file_of_their_own_because_an_older_version_stops_at_a_new_key(tmp_path):
    """0.3.9 reads registry/benchmarks.json with the same closed form, so a new key there would stop it. It never opens board.json."""
    (tmp_path/"benchmarks.json").write_text(json.dumps({"format": registry.BENCHMARKS_FORMAT, "asks": {}, "names": {}}))
    with pytest.raises(TallyLockError, match="benchmarks.json is not in the right form"):
        registry.benchmarks(tmp_path)
    assert registry.words(tmp_path) == {}


def test_the_example_in_the_protocol_is_in_the_right_form():
    text = (TESTS.parent/"docs"/"PROTOCOL.md").read_text()
    example, = re.findall(r"#### The words of a board.*?```json\n(.*?)```", text, re.S)
    assert registry._words(json.loads(example.replace('"SHA256"', f'"{"ab" * 32}"')))


def test_the_public_registry_of_the_fixture_reads_the_same_with_and_without_words(tmp_path):
    """Words change the page and nothing else."""
    shutil.copytree(FIXTURE/"registry", tmp_path/"reg")
    before = built(tmp_path/"reg", tmp_path/"a")
    words_file(tmp_path/"reg", {**OURS, "sha256": "8cfbd91929fb90d6a281cfbcfc1c87548b3a91f6e938e6d34ce9145aec82f913"}, note="Ours.")
    after = built(tmp_path/"reg", tmp_path/"b")
    assert before[0] == after[0] or {**before[0], "out": None} == {**after[0], "out": None}
    assert before[2] == after[2] and (tmp_path/"a"/"entries.json").read_bytes() == (tmp_path/"b"/"entries.json").read_bytes()
    assert before[1] != after[1] and set(cards(before[1])) == set(cards(after[1]))
