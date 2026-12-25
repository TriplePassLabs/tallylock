"""Exported plan bundles and a registry of entries that each verify on their own."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil

from . import canonical, claims, ledger, started, tally
from .errors import TallyLockError
from .filesystem import FINDER_FILE
from .stamps import PENDING_FILE
from .terminal import named


ENTRY_FORMAT = "tallylock.registry-entry.v1"
REPORT_FORMAT = "tallylock.registry-verification.v1"
MIGRATION_FORMAT = "tallylock.registry-migration.v1"
RECEIPT_FILE = "receipt.tallylock.json"
BENCHMARKS_FILE = "benchmarks.json"
BENCHMARKS_FORMAT = "tallylock.registry-benchmarks.v1"
ASKS_LIMIT = 400
WORDS_FILE, WORDS_FORMAT = "board.json", "tallylock.registry-board.v1"
TRUSTS = ("anchored", "signed", "declared")
MAX_BUNDLE_BYTES = 512 * 1024 * 1024
MAX_BUNDLE_FILES = 100000
_ENTRY_LIMIT = 64 * 1024
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_REQUIRED = {"source", "trust", "title", "submitted_by"}
_OPTIONAL = {"links", "claim"}
_LIMITS = {"source": 64, "title": 200, "submitted_by": 100, "claim": 1000}


def _require(condition, message, code=2):
    if not condition:
        raise TallyLockError(message, code=code)


def _plan_directory(root: Path, plan_id: str) -> Path:
    _require(isinstance(plan_id, str) and _HEX.fullmatch(plan_id), "plan IDs are 64 lowercase hex characters")
    return Path(root)/".tallylock"/"plans"/plan_id


def _check_tree(source: Path) -> None:
    """Allow only regular files and directories, within size and count limits."""
    files = size = 0
    for current, directories, names in os.walk(source, followlinks=False):
        for name in directories + names:
            path = Path(current)/name
            _require(not path.is_symlink(), "bundles cannot contain links")
            if name in names:
                _require(path.is_file(), "bundles can only contain regular files")
                files += 1
                size += path.stat().st_size
    _require(files <= MAX_BUNDLE_FILES and size <= MAX_BUNDLE_BYTES, "this plan is too large to export")


def _local(folder, names) -> list[str]:
    """What a bundle leaves behind: the list of stamps still to come, and files the macOS Finder added."""
    return [name for name in names if name in (PENDING_FILE, started.FILE, FINDER_FILE)] if "artifacts" not in Path(folder).parts else []


def whole(repo: Path, plan_id: str) -> None:
    """Refuse to pass on a plan with an attempt that is not in its ledger yet."""
    notice = started.notice(_plan_directory(repo, plan_id))
    _require(notice is None, notice, code=3)


def export(repo: Path, plan_id: str, out_dir: Path) -> Path:
    """Copy one plan into a bundle directory whose root verifies like a repo root."""
    source = _plan_directory(repo, plan_id)
    _require(source.is_dir() and not source.is_symlink() and (source/"manifest.json").is_file(),
             f"plan {plan_id[:8]} was not found")
    out_dir = Path(out_dir)
    _require(not out_dir.exists() or (out_dir.is_dir() and not any(out_dir.iterdir())),
             "the output folder must be new or empty")
    _check_tree(source)
    target = _plan_directory(out_dir, plan_id)
    target.parent.mkdir(parents=True)
    try:
        shutil.copytree(source, target, symlinks=True, ignore=_local)
    except BaseException:
        shutil.rmtree(out_dir/".tallylock", ignore_errors=True)
        raise
    return out_dir


def _text(value, name):
    if name == "title":
        # Titles become receipt-file labels, so they follow the receipt label text rule.
        from .receipt import text_ok
        _require(text_ok(value, _LIMITS[name]), f"{name} must be plain text on one line, at most {_LIMITS[name]} characters")
        return value
    _require(isinstance(value, str) and value.strip() == value and value and value.isprintable(),
             f"{name} must be plain text on one line")
    _require(len(value) <= _LIMITS[name], f"{name} is too long")
    return value


def _meta(meta: dict) -> dict:
    _require(isinstance(meta, dict) and _REQUIRED <= set(meta) <= _REQUIRED | _OPTIONAL,
             "entry details need source, trust, title and submitted_by, and may add links and claim")
    clean = {name: _text(meta[name], name) for name in ("source", "title", "submitted_by")}
    _require(meta["trust"] in TRUSTS, "trust must be anchored, signed or declared")
    clean["trust"] = meta["trust"]
    links = meta.get("links", [])
    _require(isinstance(links, list) and len(links) <= 10, "links must be a short list")
    for link in links:
        _require(isinstance(link, str) and link.isprintable() and re.fullmatch(r"https?://[^\s<>\"']{1,500}", link),
                 "links must be http or https addresses without hidden characters")
    clean["links"] = list(links)
    if "claim" in meta:
        clean["claim"] = _text(meta["claim"], "claim")
    return clean


def place_in_repo(claim: str) -> tuple[int, int]:
    """(number of the plan, plans in its repository) as a claim line or claim set says it."""
    groups = claims.parse_set(claim)[0][1]
    return int(groups["plan_number"]), int(groups["plans"])


def _info(root: Path, plan_id: str) -> dict:
    return ledger.load_plan(root, plan_id)["metadata"]["tallylock_plan"]


def _check_facts(info: dict) -> None:
    """The commit and the setup of a plan must be readable, because the board reads them. A receipt file passes its own
    checks with any."""
    _require(isinstance(info.get("head"), str | None), "the commit of the plan is not text", code=3)
    if "setup" in info:
        ledger.validate_setup(info["setup"])


def _check_timestamps(tokens: list[dict]) -> None:
    """tallylock verify fails a file with a damaged or forged timestamp, so no such entry goes on the board."""
    from . import receipt
    _require(not receipt.damaged({"tokens": tokens}), "a timestamp of this plan is damaged or not genuine", code=3)


def _claim_set(plan_id: str, manifest: dict, row: dict, data: claims.Attempts | None, plans: int) -> str:
    """The whole claim set of a plan with a lock at its latest ledger head, as export writes it."""
    _require(data is not None, f"the case results do not match the lock: {row['reason']}")
    number, head = manifest["metadata"]["tallylock_plan"]["plan_number"], claims.ledger_head(canonical.dumps(data.entries[-1]))
    return claims.claim_set(data, data.tail(plan_id, number, plans, head))


def _own_claim(source: Path, plan_id: str) -> str:
    """The claim that a receipt file of the plan carries: one classic line, or the claim set of a plan with a lock."""
    if "lock" not in _info(source, plan_id):
        return tally.format_claim(tally.plan_summary(source, plan_id), tally.repo_summary(source))
    entries = ledger.verify_ledger(source, plan_id)["ledger"]
    _require(entries, "this plan has no attempts yet", code=3)
    return _claim_set(plan_id, *claims.repo_attempts(source, plan_id, entries), ledger.numbered(source))


def _check_whole(plan_id: str, claim: str, manifest: dict, row: dict, data: claims.Attempts | None) -> None:
    """A plan with a lock needs more than a true claim: every line of its claim set, all at the latest ledger head."""
    _require(claim == _claim_set(plan_id, manifest, row, data, place_in_repo(claim)[1]),
             "the claim of a plan with a lock must be its whole claim set at the latest ledger head, as in its receipt file", code=3)


def _check_entry(root: Path, plan_id: str, claim: str) -> dict:
    """Verify the ledger and the claim; a bundle holds one plan, so the plan count is noted, not rechecked."""
    checked = ledger.verify_ledger(root, plan_id)
    info = _info(root, plan_id)
    locked = "lock" in info
    verdict = (claims.check_set if locked else tally.check_claim)(root, claim, bundle=True)
    if verdict["plan_id"] != plan_id:
        return {"ok": False, "reason": "the claim names a different plan"}
    if verdict["verdict"] == "match" and verdict["seq"] != checked["entries"]:
        # An older head is a true claim about fewer runs; the board must show every run, so it needs the latest.
        return {"ok": False, "reason": f"the claim covers {verdict['seq']} of {checked['entries']} runs; "
                                       "claim the latest ledger head"}
    if verdict["verdict"] == "match":
        _check_facts(info)
        _check_timestamps(checked["instant_timestamps"])
        if locked:
            _check_whole(plan_id, claim, *claims.repo_attempts(root, plan_id, checked["ledger"]))
        return {"ok": True, "other_plans_not_in_bundle": place_in_repo(claim)[1] > 1}
    item = verdict["reasons"][0]
    return {"ok": False, "reason": f"the claim does not match the ledger: {item['field']} says {item['claimed']}, ledger says {item['actual']}"}


def _label(entry: dict) -> dict:
    return {"title": entry["title"], "submitted_by": entry["submitted_by"], "links": entry["links"]}


def _receipt_bytes(source: Path, plan_id: str, entry: dict) -> bytes:
    """The receipt file for an entry: the call the board makes, never with outputs. Raises code 4 when the plan
    cannot be one file."""
    from . import receipt
    data, info = receipt.build(source, plan_id, label=_label(entry), plans=place_in_repo(entry["claim"])[1])
    _require(info["claim"] == entry["claim"], "the receipt file's claim differs from the entry claim", code=3)
    return data


def _publish(entries: Path, final: Path, fill) -> None:
    """Fill a staging folder, then rename it into place; a failure leaves nothing behind."""
    staging = entries/f".adding-{secrets.token_hex(8)}"
    try:
        fill(staging)
        os.rename(staging, final)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def _write_entry(folder: Path, entry: dict) -> None:
    (folder/"entry.json").write_text(json.dumps(entry, indent=2, sort_keys=True) + "\n")


def add_entry(registry: Path, bundle_or_repo: Path, plan_id: str, meta: dict, *, folder: bool = False) -> dict:
    """Verify one plan and store it under entries/<plan_id> with entry.json.

    The entry is a receipt file (entry.json and receipt.tallylock.json). A plan that cannot be one file
    (exit 4), or folder=True, stores the plan folder as before; the result then says why under "stored".
    """
    clean = _meta(meta)
    source = Path(bundle_or_repo)
    whole(source, plan_id)
    claim = clean.get("claim")
    if claim is None:
        claim = _text(_own_claim(source, plan_id), "claim")
    result = _check_entry(source, plan_id, claim)
    _require(result["ok"], result.get("reason", "the plan does not verify"), code=3)
    entries = Path(registry)/"entries"
    final = entries/plan_id
    _require(not final.exists(), f"plan {plan_id[:8]} is already in this registry")
    entry = {"format": ENTRY_FORMAT, "plan_id": plan_id, "claim": claim, "source": clean["source"],
             "trust": clean["trust"], "title": clean["title"], "submitted_by": clean["submitted_by"],
             "links": clean["links"]}
    data, stored = None, "plan folder: requested"
    if not folder:
        try:
            data = _receipt_bytes(source, plan_id, entry)
        except TallyLockError as error:
            if error.code != 4:
                raise
            stored = f"plan folder: {error.message}"

    def fill(staging):
        if data is None:
            export(source, plan_id, staging)
        else:
            staging.mkdir(parents=True)
            (staging/RECEIPT_FILE).write_bytes(data)
        _write_entry(staging, entry)
    entries.mkdir(parents=True, exist_ok=True)
    _publish(entries, final, fill)
    return entry if data is not None else {**entry, "stored": stored}


def read_entry(registry: Path, plan_id: str) -> dict:
    path = Path(registry)/"entries"/plan_id/"entry.json"
    _require(path.is_file() and not path.is_symlink() and path.stat().st_size <= _ENTRY_LIMIT, "entry.json is missing or too large")
    entry = json.loads(path.read_bytes())
    _require(isinstance(entry, dict) and set(entry) == {"format", "plan_id", "claim", "source", "trust", "title",
                                                       "submitted_by", "links"}
             and entry["format"] == ENTRY_FORMAT and entry["plan_id"] == plan_id,
             "entry.json is not a registry entry for this plan")
    _meta({k: v for k, v in entry.items() if k not in ("format", "plan_id")})
    return entry


def entry_kind(folder: Path) -> str:
    """receipt (exactly entry.json and receipt.tallylock.json) or folder (entry.json and .tallylock/)."""
    names = set(os.listdir(folder))
    receipt_file, plan_folder = RECEIPT_FILE in names, ".tallylock" in names
    _require(receipt_file != plan_folder, "the entry must hold either a receipt file or a plan folder")
    if plan_folder:
        return "folder"
    _require(names == {"entry.json", RECEIPT_FILE}, "a receipt entry holds only entry.json and receipt.tallylock.json")
    for name in names:
        path = folder/name
        _require(path.is_file() and not path.is_symlink(), "a receipt entry holds only regular files")
    return "receipt"


def _check_receipt_entry(folder: Path, plan_id: str, entry: dict) -> dict:
    """6.3: the receipt file verifies offline, matches its claim and the entry, and is for this plan."""
    from . import receipt
    report, state = receipt.verify_state(receipt._read(folder/RECEIPT_FILE), check_proofs=True)
    if report["integrity"] != "intact":
        return {"ok": False, "reason": f"the receipt file is {report['integrity']}: {report['message']}"}
    if report.get("proof_mismatch"):
        return {"ok": False, "reason": f"a proof does not match: {report['proof_mismatch']}"}
    if report["plan_id"] != plan_id:
        return {"ok": False, "reason": "the receipt file is for a different plan"}
    if report["import"]["state"] == "inconsistent":
        return {"ok": False, "reason": f"the case results do not match the lock: {report['import']['reason']}"}
    doc = state["doc"]
    if doc["claim"] != entry["claim"]:
        return {"ok": False, "reason": "the receipt file's claim differs from entry.json"}
    if report["claim"]["state"] != "match":
        return {"ok": False, "reason": f"the claim does not match the receipt file ({report['claim']['state']})"}
    if doc["label"] != _label(entry):
        return {"ok": False, "reason": "the receipt file's label differs from entry.json"}
    info = state["manifest"]["metadata"]["tallylock_plan"]
    _check_facts(info)
    _check_timestamps(report["time"].get("tokens", []))
    if "lock" in info:
        _check_whole(plan_id, entry["claim"], *receipt.claim_inputs(state))
    return {"ok": True, "other_plans_not_in_bundle": place_in_repo(entry["claim"])[1] > 1,
            "summary": receipt_summary(doc)}


def receipt_summary(doc: dict) -> dict:
    """The tally summary of a receipt file's ledger, in the shape tally.plan_summary gives for a folder."""
    entries = [canonical.loads(line.encode("utf-8")) for line in doc["ledger"]]
    manifest = canonical.loads(doc["plan"].encode("utf-8"))
    return tally._summary(doc["plan_id"], manifest["metadata"]["tallylock_plan"]["plan_number"], entries)


def _leftovers(root: Path) -> list[str]:
    """Staging and retired folders a crashed migrate left in entries/."""
    if not root.is_dir():
        return []
    return sorted(path.name for path in root.iterdir() if path.name.startswith((".migrating-", ".retired-")))


def benchmarks(registry: Path) -> dict[str, str]:
    """One plain sentence for each benchmark, by the SHA-256 of its dataset file or of its lock. The file is optional, and it
    holds the words of whoever keeps the registry: nothing checks them."""
    path = Path(registry)/BENCHMARKS_FILE
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        value = None
    asks = value.get("asks") if isinstance(value, dict) and set(value) == {"format", "asks"} and value["format"] == BENCHMARKS_FORMAT else None
    _require(isinstance(asks, dict) and all(_HEX.fullmatch(key) and isinstance(text, str) and _plain(text) for key, text in asks.items()),
             f"{BENCHMARKS_FILE} is not in the right form: it needs format {BENCHMARKS_FORMAT}, and in asks one sentence of at most "
             f"{ASKS_LIMIT} characters for the SHA-256 of a dataset file or of a lock", code=2)
    return asks


_WORDS = {"name": 40, "kind": 60, "about": 400, "order": 300}  # What the owner of a board says of one test, and the most characters.
_PLACE = re.compile(r"/(?!/)[A-Za-z0-9._~/-]{0,199}")  # On the site of the board itself.
_PAGE = re.compile(r"/(?!/)[A-Za-z0-9._~/#?=&%+@:-]*")
_WEB = re.compile(r"https://[a-z0-9.-]+(?::[0-9]+)?(?:/[A-Za-z0-9._~/#?=&%+@:-]*)?")


def words(registry: Path) -> dict:
    """board.json: what only the owner of a board can say, for its page: a short name and a description for each test, their order, and the
    name, the links and the note of the owner. All of it is optional, and nothing checks it. It is a file of its own, because a TallyLock
    before 0.3.10 stops at a key of benchmarks.json that it does not know, and never looks at this one."""
    path = Path(registry)/WORDS_FILE
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        value = None
    _require(_words(value), f"{WORDS_FILE} is not in the right form: see \"The words of a board\" in docs/PROTOCOL.md", code=2)
    return value


def _words(value) -> bool:
    def some(item, allowed, needed=()):
        return isinstance(item, dict) and set(needed) <= set(item) <= {*allowed, *needed}

    def said(item, limit):
        return isinstance(item, str) and len(item) <= limit and _plain(item)

    def link(item, *more):
        return some(item, more, ("text", "link")) and said(item["text"], 40) and isinstance(item["link"], str) and len(item["link"]) <= 300 and bool(
            _PAGE.fullmatch(item["link"]) or _WEB.fullmatch(item["link"]))
    if not some(value, ("tests", "owner"), ("format",)) or value["format"] != WORDS_FORMAT:
        return False
    tests, owner = value.get("tests", []), value.get("owner", {})
    if not isinstance(tests, list) or not all(some(test, _WORDS, ("sha256",)) and isinstance(test["sha256"], str) and _HEX.fullmatch(test["sha256"])
                                              and all(said(test[name], limit) for name, limit in _WORDS.items() if name in test) for test in tests):
        return False
    if len({test["sha256"] for test in tests}) != len(tests) or not some(owner, ("home", "links", "note", "font", "icon", "address")):
        return False
    home, links = owner.get("home"), owner.get("links", [])
    return (("home" not in owner or link(home, "accent") and ("accent" not in home or said(home["accent"], 40) and home["accent"] in home["text"]))
            and isinstance(links, list) and len(links) <= 6 and all(link(item) for item in links) and ("note" not in owner or said(owner["note"], 400))
            and all(isinstance(owner[name], str) and _PLACE.fullmatch(owner[name]) for name in ("font", "icon") if name in owner)
            and ("address" not in owner or isinstance(owner["address"], str) and len(owner["address"]) <= 300 and bool(_WEB.fullmatch(owner["address"]))))


def _plain(text: str) -> bool:
    from . import gatewords
    return 0 < len(text) <= ASKS_LIMIT and text == text.strip() and gatewords.visible(text) == text


def verify_registry(registry: Path) -> dict:
    """Reverify every entry with the ledger and claim checks; entries that fail are reported, never hidden."""
    root = Path(registry)/"entries"
    results = []
    names = sorted(path.name for path in root.iterdir() if path.name != FINDER_FILE) if root.is_dir() else []
    for name in names:
        if not _HEX.fullmatch(name) or not (root/name).is_dir():
            continue
        item = {"plan_id": name, "ok": False}
        try:
            kind = item["kind"] = entry_kind(root/name)
            if kind == "folder":
                _check_tree(root/name)
            entry = read_entry(registry, name)
            if kind == "receipt":
                item.update(_check_receipt_entry(root/name, name, entry))
                if item["ok"]:
                    item["entry"] = entry
            else:
                item.update(_check_entry(root/name, name, entry["claim"]))
                if item["ok"]:
                    item.update(entry=entry, summary=tally.plan_summary(root/name, name))
        except TallyLockError as error:
            item["reason"] = error.message
        except (OSError, ValueError, RecursionError):
            item["reason"] = "the entry could not be read"
        results.append(item)
    verified = sum(1 for item in results if item["ok"])
    leftovers = [{"name": name, "reason": "a registry migrate that did not finish left this folder; "
                                          "compare it with its entry and remove it"} for name in _leftovers(root)]
    return {"format": REPORT_FORMAT, "verified": verified, "failed": len(results) - verified, "entries": results,
            "leftovers": leftovers}


def migrate(registry: Path, *, dry_run: bool = False) -> dict:
    """Convert every folder entry that verifies into a receipt-file entry (6.5); others stay folders and are listed.

    Each conversion builds the receipt as registry add does, verifies it as registry verify does, checks that its
    tally summary equals the folder's, and swaps a staging copy into place; the old folder goes only after the swap.
    """
    root = Path(registry)/"entries"
    leftovers = _leftovers(root)
    _require(not leftovers, "registry migrate will not run while a migration that did not finish left folders in "
                            f"entries/: {', '.join(map(named, leftovers))}. Compare each with its entry, remove it, then run again.")
    report = verify_registry(registry)
    migrated, kept = [], []
    for item in report["entries"]:
        name = item["plan_id"]
        if item.get("kind") != "folder":
            continue
        if not item["ok"]:
            kept.append({"plan_id": name, "reason": item.get("reason", "the entry does not verify")})
            continue
        folder = root/name
        try:
            data = _receipt_bytes(folder, name, item["entry"])
            staging = root/f".migrating-{secrets.token_hex(8)}"
            staging.mkdir()
            try:
                (staging/RECEIPT_FILE).write_bytes(data)
                shutil.copyfile(folder/"entry.json", staging/"entry.json")
                checked = _check_receipt_entry(staging, name, item["entry"])
                _require(checked["ok"], checked.get("reason", "the receipt file does not verify"))
                _require(checked["summary"] == item["summary"], "the receipt file's tally differs from the folder's")
                if not dry_run:
                    retired = root/f".retired-{secrets.token_hex(8)}"
                    os.rename(folder, retired)
                    try:
                        os.rename(staging, folder)
                    except BaseException:
                        os.rename(retired, folder)
                        raise
                    shutil.rmtree(retired)
            finally:
                shutil.rmtree(staging, ignore_errors=True)
        except TallyLockError as error:
            kept.append({"plan_id": name, "reason": error.message})
            continue
        migrated.append({"plan_id": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    return {"format": MIGRATION_FORMAT, "dry_run": dry_run, "migrated": migrated, "kept_as_folders": kept,
            "already_receipts": sum(1 for item in report["entries"] if item.get("kind") == "receipt")}
