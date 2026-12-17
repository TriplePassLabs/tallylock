"""Export bundles and the registry of verified entries."""
import json
import os
import shutil

import pytest

from test_ledger import Project, three_runs, edit_line, ledger_lines, rewrite
from tallylock import ledger, registry, tally
from tallylock.errors import TallyLockError


def claim_for(repo, plan_id):
    return tally.format_claim(tally.plan_summary(repo, plan_id), tally.repo_summary(repo))


META = {"source": "tallylock", "trust": "anchored", "title": "Demo model", "submitted_by": "alice",
        "links": ["https://example.org/paper"]}


def test_export_makes_a_bundle_that_verifies_on_its_own(tmp_path):
    project, plan, _ = three_runs(tmp_path)
    bundle = tmp_path / "bundle"
    registry.export(project.repo, plan.plan_id, bundle)
    assert (bundle / ".tallylock" / "plans" / plan.plan_id / "ledger.jsonl").is_file()
    shutil.rmtree(project.repo)
    checked = ledger.verify_ledger(bundle, plan.plan_id)
    assert checked["entries"] == 3
    assert not (bundle / ".tallylock" / "plans" / plan.plan_id / "ledger.jsonl").is_symlink()


def test_export_refuses_existing_output_unknown_plans_and_symlinks(tmp_path):
    project, plan, _ = three_runs(tmp_path)
    taken = tmp_path / "taken"
    taken.mkdir()
    (taken / "file").write_text("x")
    with pytest.raises(TallyLockError):
        registry.export(project.repo, plan.plan_id, taken)
    with pytest.raises(TallyLockError):
        registry.export(project.repo, "0" * 64, tmp_path / "o1")
    with pytest.raises(TallyLockError):
        registry.export(project.repo, "not-an-id", tmp_path / "o2")
    outside = tmp_path / "secret.txt"
    outside.write_text("private")
    os.symlink(outside, plan.directory / "link")
    with pytest.raises(TallyLockError):
        registry.export(project.repo, plan.plan_id, tmp_path / "o3")
    assert not (tmp_path / "o3").exists()


def test_add_entry_stores_bundle_and_entry_json(tmp_path):
    project, plan, _ = three_runs(tmp_path)
    reg = tmp_path / "reg"
    entry = registry.add_entry(reg, project.repo, plan.plan_id, META)
    assert entry["format"] == "tallylock.registry-entry.v1"
    assert set(entry) == {"format", "plan_id", "claim", "source", "trust", "title", "submitted_by", "links"}
    assert entry["claim"] == claim_for(project.repo, plan.plan_id)
    saved = json.loads((reg / "entries" / plan.plan_id / "entry.json").read_text())
    assert saved == entry
    report = registry.verify_registry(reg)
    assert report["format"] == "tallylock.registry-verification.v1"
    assert report["verified"] == 1 and report["failed"] == 0
    assert report["entries"][0]["plan_id"] == plan.plan_id and report["entries"][0]["ok"] is True


def test_a_claim_at_an_earlier_ledger_head_is_refused(tmp_path):
    # Picking the head where the numbers looked best would hide the later runs behind the board's headline.
    project, plan, _ = three_runs(tmp_path)
    entries = ledger.verify_ledger(project.repo, plan.plan_id)["ledger"]
    early = tally.format_claim_fields(tally._fields(tally._summary(plan.plan_id, 1, entries[:1]), 1))
    assert tally.check_claim(project.repo, early)["verdict"] == "match"
    with pytest.raises(TallyLockError) as error:
        registry.add_entry(tmp_path / "reg", project.repo, plan.plan_id, {**META, "claim": early})
    assert "covers 1 of 3 runs" in error.value.message
    reg = tmp_path / "reg2"
    registry.add_entry(reg, project.repo, plan.plan_id, META)
    entry = json.loads((reg / "entries" / plan.plan_id / "entry.json").read_text())
    (reg / "entries" / plan.plan_id / "entry.json").write_text(json.dumps({**entry, "claim": early}))
    assert registry.verify_registry(reg)["failed"] == 1


def test_add_entry_accepts_an_exported_bundle(tmp_path):
    project, plan, _ = three_runs(tmp_path)
    bundle = tmp_path / "bundle"
    registry.export(project.repo, plan.plan_id, bundle)
    reg = tmp_path / "reg"
    registry.add_entry(reg, bundle, plan.plan_id, META)
    assert registry.verify_registry(reg)["verified"] == 1


def test_add_entry_validates_metadata_and_refuses_duplicates(tmp_path):
    project, plan, _ = three_runs(tmp_path)
    reg = tmp_path / "reg"
    for bad in ({**META, "trust": "great"}, {**META, "title": ""}, {**META, "title": "x" * 500},
                {**META, "links": ["javascript:alert(1)"]}, {**META, "extra": 1},
                {k: v for k, v in META.items() if k != "source"}, {**META, "claim": "made up"}):
        with pytest.raises(TallyLockError):
            registry.add_entry(reg, project.repo, plan.plan_id, bad)
    assert not (reg / "entries" / plan.plan_id).exists()
    registry.add_entry(reg, project.repo, plan.plan_id, META)
    with pytest.raises(TallyLockError):
        registry.add_entry(reg, project.repo, plan.plan_id, META)


def test_add_entry_refuses_a_ledger_that_does_not_verify(tmp_path):
    project, plan, _ = three_runs(tmp_path)
    lines = ledger_lines(plan)
    rewrite(plan, [lines[0], edit_line(lines[1], exit_code=0), lines[2]])
    with pytest.raises(TallyLockError):
        registry.add_entry(tmp_path / "reg", project.repo, plan.plan_id, META)


def test_verify_registry_flags_edited_entries_and_claims(tmp_path):
    project, plan, _ = three_runs(tmp_path)
    reg = tmp_path / "reg"
    registry.add_entry(reg, project.repo, plan.plan_id, META)
    entry_file = reg / "entries" / plan.plan_id / "entry.json"
    entry = json.loads(entry_file.read_text())
    entry["claim"] = entry["claim"].replace("0.742 best", "0.999 best")
    entry_file.write_text(json.dumps(entry))
    report = registry.verify_registry(reg)
    assert report["verified"] == 0 and report["failed"] == 1
    assert report["entries"][0]["ok"] is False and report["entries"][0]["reason"]


def test_verify_registry_flags_a_tampered_ledger_and_junk_entries(tmp_path):
    project, plan, _ = three_runs(tmp_path)
    reg = tmp_path / "reg"
    registry.add_entry(reg, project.repo, plan.plan_id, META, folder=True)
    bundle_ledger = reg / "entries" / plan.plan_id / ".tallylock" / "plans" / plan.plan_id / "ledger.jsonl"
    lines = bundle_ledger.read_bytes().splitlines(keepends=True)
    bundle_ledger.write_bytes(b"".join([lines[0], edit_line(lines[1], exit_code=0), lines[2]]))
    junk = reg / "entries" / ("f" * 64)
    junk.mkdir()
    (junk / "entry.json").write_text("{not json")
    (reg / "entries" / "stray.txt").write_text("ignore me")
    report = registry.verify_registry(reg)
    assert report["failed"] == 2 and report["verified"] == 0
    assert all(item["ok"] is False for item in report["entries"])


def test_claims_from_multi_plan_repos_verify_and_say_other_plans_are_absent(tmp_path):
    project = Project(tmp_path, [{"stdout": "tallylock: score=0.5\n"}, {"stdout": "tallylock: score=0.6\n"}])
    plan = project.plan()
    project.run(plan)
    project.git.head = "b2" * 20
    second = project.plan()
    project.run(second)
    assert second.plan_id != plan.plan_id
    reg = tmp_path / "reg"
    entry = registry.add_entry(reg, project.repo, second.plan_id, META)
    assert "2 of 2 in repo" in entry["claim"]
    report = registry.verify_registry(reg)
    assert report["verified"] == 1
    assert report["entries"][0]["other_plans_not_in_bundle"] is True


def test_titles_follow_the_receipt_label_text_rule(tmp_path):
    """1B (r2 resolution 21): a title is valid exactly when it is a valid receipt label title."""
    from tallylock import receipt
    for title in ("Private use  glyph", "Plain ASCII title", "x" * 200):
        assert receipt.text_ok(title, 200) and registry._text(title, "title") == title
    for title in ("zero​width", "no break", " leading", "x" * 201, "", "tab\tinside"):
        assert not receipt.text_ok(title, 200)
        with pytest.raises(TallyLockError):
            registry._text(title, "title")


def test_export_reads_the_score_file_without_following_links(tmp_path, monkeypatch):
    from tallylock import receipt
    project, plan, _ = three_runs(tmp_path)
    # Isolate the export reader from the ledger check, which refuses links on its own.
    monkeypatch.setattr(ledger, "verify_ledger", lambda repo, plan_id: {"entries": 3})
    # A link anywhere on the path, here the artifacts folder itself, is refused; 0.2.0a1 checked only the file.
    artifacts = plan.directory / "attempts" / "run-1" / "artifacts"
    moved = tmp_path / "elsewhere"
    artifacts.rename(moved)
    artifacts.symlink_to(moved, target_is_directory=True)
    assert (artifacts / "score.json").is_file()
    with pytest.raises(TallyLockError):
        receipt.build(project.repo, plan.plan_id)
    artifacts.unlink()
    moved.rename(artifacts)
    assert receipt.build(project.repo, plan.plan_id)[1]["attempts_in_file"] == 3


# 1B receipt-file entries (Part 6) and migration.

def tree(root):
    return {str(path.relative_to(root)): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


def test_receipt_entry_is_stored_and_verifies(tmp_path):
    from tallylock import receipt
    project, plan, _ = three_runs(tmp_path)
    reg = tmp_path / "reg"
    entry = registry.add_entry(reg, project.repo, plan.plan_id, META)
    folder = reg / "entries" / plan.plan_id
    assert sorted(path.name for path in folder.iterdir()) == ["entry.json", "receipt.tallylock.json"]
    data = (folder / "receipt.tallylock.json").read_bytes()
    label = {"title": META["title"], "submitted_by": META["submitted_by"], "links": META["links"]}
    assert data == receipt.build(project.repo, plan.plan_id, label=label, plans=1)[0]
    assert json.loads(data)["claim"] == entry["claim"] and json.loads(data)["attempts"][0]["outputs"] is None
    report = registry.verify_registry(reg)
    item = report["entries"][0]
    assert report["verified"] == 1 and item["kind"] == "receipt" and item["other_plans_not_in_bundle"] is False
    assert item["summary"] == tally.plan_summary(project.repo, plan.plan_id) and item["entry"] == entry


@pytest.mark.parametrize("change, reason", [
    (lambda entry: {**entry, "claim": entry["claim"].replace("0.742 best", "0.999 best")}, "claim differs"),
    (lambda entry: {**entry, "title": "Another title"}, "label differs"),
    (lambda entry: {**entry, "links": []}, "label differs"),
])
def test_receipt_entry_must_match_entry_json(tmp_path, change, reason):
    project, plan, _ = three_runs(tmp_path)
    reg = tmp_path / "reg"
    registry.add_entry(reg, project.repo, plan.plan_id, META)
    path = reg / "entries" / plan.plan_id / "entry.json"
    path.write_text(json.dumps(change(json.loads(path.read_text()))))
    item = registry.verify_registry(reg)["entries"][0]
    assert item["ok"] is False and reason in item["reason"]


def test_entry_folders_hold_one_kind_and_nothing_else(tmp_path):
    project, plan, _ = three_runs(tmp_path)
    reg = tmp_path / "reg"
    registry.add_entry(reg, project.repo, plan.plan_id, META)
    folder = reg / "entries" / plan.plan_id
    (folder / "notes.txt").write_text("extra")
    assert "only entry.json and receipt.tallylock.json" in registry.verify_registry(reg)["entries"][0]["reason"]
    (folder / "notes.txt").unlink()
    registry.export(project.repo, plan.plan_id, tmp_path / "bundle")
    shutil.copytree(tmp_path / "bundle" / ".tallylock", folder / ".tallylock")
    assert "either a receipt file or a plan folder" in registry.verify_registry(reg)["entries"][0]["reason"]
    (folder / "receipt.tallylock.json").unlink()
    assert registry.verify_registry(reg)["verified"] == 1          # now a plain folder entry
    shutil.rmtree(folder / ".tallylock")
    assert "either a receipt file or a plan folder" in registry.verify_registry(reg)["entries"][0]["reason"]


def test_add_falls_back_to_a_plan_folder_when_the_plan_cannot_be_one_file(tmp_path, monkeypatch):
    from tallylock import receipt
    project, plan, _ = three_runs(tmp_path)
    monkeypatch.setattr(receipt, "MAX_FILE_BYTES", 1000)
    reg = tmp_path / "reg"
    entry = registry.add_entry(reg, project.repo, plan.plan_id, META)
    assert entry["stored"].startswith("plan folder: too_large")
    assert (reg / "entries" / plan.plan_id / ".tallylock").is_dir()
    assert json.loads((reg / "entries" / plan.plan_id / "entry.json").read_text()) == {
        key: value for key, value in entry.items() if key != "stored"}


def test_mixed_registry_gives_the_same_board(tmp_path):
    from tallylock import board
    project, plan, _ = three_runs(tmp_path)
    folders, mixed = tmp_path / "folders", tmp_path / "mixed"
    registry.add_entry(folders, project.repo, plan.plan_id, META, folder=True)
    registry.add_entry(mixed, project.repo, plan.plan_id, META)
    board.build(folders, tmp_path / "site-a")
    board.build(mixed, tmp_path / "site-b")
    a = json.loads((tmp_path / "site-a" / "entries.json").read_text())
    b = json.loads((tmp_path / "site-b" / "entries.json").read_text())
    for row in a["rows"] + b["rows"]:
        row.pop("recheck")
        for stamp in row["instant_timestamps"]:
            stamp.pop("tsa")
    assert a == b
    assert tree(tmp_path / "site-a" / "receipts") == tree(tmp_path / "site-b" / "receipts")
    assert "tallylock verify REGISTRY/entries/" in (tmp_path / "site-b" / "index.html").read_text()


def test_migrate_converts_folder_entries_and_dry_run_writes_nothing(tmp_path):
    from tallylock import board
    project, plan, _ = three_runs(tmp_path)
    reg = tmp_path / "reg"
    registry.add_entry(reg, project.repo, plan.plan_id, META, folder=True)
    board.build(reg, tmp_path / "before")
    before = tree(reg)
    report = registry.migrate(reg, dry_run=True)
    assert report["dry_run"] is True and [item["plan_id"] for item in report["migrated"]] == [plan.plan_id]
    assert tree(reg) == before
    report = registry.migrate(reg)
    folder = reg / "entries" / plan.plan_id
    assert sorted(path.name for path in folder.iterdir()) == ["entry.json", "receipt.tallylock.json"]
    assert (folder / "entry.json").read_bytes() == before[f"entries/{plan.plan_id}/entry.json"]
    receipt_bytes = (folder / "receipt.tallylock.json").read_bytes()
    assert receipt_bytes == (tmp_path / "before" / "receipts" / f"{plan.plan_id[:8]}.tallylock.json").read_bytes()
    assert registry.verify_registry(reg)["verified"] == 1
    board.build(reg, tmp_path / "after")
    assert tree(tmp_path / "after" / "receipts") == tree(tmp_path / "before" / "receipts")
    again = registry.migrate(reg)
    assert again["migrated"] == [] and again["already_receipts"] == 1 and list((reg / "entries").iterdir()) == [folder]


def test_migrate_keeps_entries_that_cannot_convert(tmp_path, monkeypatch):
    from tallylock import receipt
    project, plan, _ = three_runs(tmp_path)
    reg = tmp_path / "reg"
    registry.add_entry(reg, project.repo, plan.plan_id, META, folder=True)
    before = tree(reg)
    monkeypatch.setattr(receipt, "MAX_FILE_BYTES", 1000)
    report = registry.migrate(reg)
    assert report["migrated"] == [] and report["kept_as_folders"][0]["reason"].startswith("too_large")
    assert tree(reg) == before


@pytest.mark.parametrize("leftover", [".migrating-0123456789abcdef", ".retired-0123456789abcdef"])
def test_unfinished_migration_folders_are_problems_and_block_migrate(tmp_path, leftover):
    from tallylock import cli
    project, plan, _ = three_runs(tmp_path)
    reg = tmp_path / "reg"
    registry.add_entry(reg, project.repo, plan.plan_id, META, folder=True)
    clean = registry.verify_registry(reg)
    assert clean["leftovers"] == [] and clean["verified"] == 1
    (reg / "entries" / leftover).mkdir()
    (reg / "entries" / leftover / "entry.json").write_text("{}")
    report = registry.verify_registry(reg)
    assert report["verified"] == 1 and [item["name"] for item in report["leftovers"]] == [leftover]
    assert cli.main(["registry", "verify", "--json", str(reg)]) == 3
    before = tree(reg)
    for dry_run in (True, False):
        with pytest.raises(TallyLockError) as error:
            registry.migrate(reg, dry_run=dry_run)
        assert leftover in error.value.message and error.value.code == 2
    assert cli.main(["registry", "migrate", "--json", str(reg)]) == 2
    assert tree(reg) == before
    shutil.rmtree(reg / "entries" / leftover)
    assert registry.migrate(reg)["migrated"][0]["plan_id"] == plan.plan_id
