"""1B conformance vectors: RFC 3161 tokens, OpenTimestamps proofs and provider replies (spec 1B, Part 8).

Each family's expected.json is the Python reference's own result, and each generator regenerates byte for byte.
"""
import importlib.util
import json
from pathlib import Path
import sys

import pytest


VECTORS = Path(__file__).parent/"vectors"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, VECTORS/f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return sys.modules[name]


RFC3161 = _load("make_rfc3161_vectors")
OTS = _load("make_ots_vectors")
HEADERS = _load("make_header_vectors")


def _cases(folder):
    return sorted(path for path in (VECTORS/folder).iterdir() if path.is_dir())


def _expected(case):
    return json.loads((case/"expected.json").read_text())


@pytest.mark.parametrize("case", _cases("rfc3161"), ids=lambda path: path.name)
def test_rfc3161_vectors(case):
    assert RFC3161.expected(*RFC3161.load(case)) == _expected(case)


@pytest.mark.parametrize("case", _cases("ots"), ids=lambda path: path.name)
def test_ots_vectors(case):
    assert OTS.expected(*OTS.load(case)) == _expected(case)


@pytest.mark.parametrize("case", _cases("headers"), ids=lambda path: path.name)
def test_provider_vectors(case):
    request, replies, evidence = HEADERS.load(case)
    want = _expected(case)
    got = HEADERS.run(request, replies, evidence)
    if "note" in want:
        plain = {url: [{**item, "retry_after": None} for item in items] for url, items in replies.items()}
        got = {**got, "note": want["note"], "without_retry_after": HEADERS.run(request, plain)}
    assert got == want


def test_families_cover_every_kind():
    kinds = {_expected(case)["kind"] for case in _cases("rfc3161")}
    assert kinds == {None, "malformed", "rejected", "unsupported", "imprint", "digest", "untrusted", "binding",
                     "signature", "expired"}
    ots = {item.get("kind") for case in _cases("ots") for item in _expected(case).values()}
    assert ots == {None, "malformed", "unsupported", "digest_mismatch", "no_witness", "contradicted"}
    online = {_expected(case)["kind"] for case in _cases("headers")}
    assert online == {None, "deadline", "unreadable", "malformed_reply", "http_status", "still_failing", "wait_too_long",
                      "header_mismatch", "work", "link", "difficulty", "table_too_old", "disagree", "tips_apart",
                      "too_many_heights", "too_many_headers"}


@pytest.mark.parametrize("module, folder", [(RFC3161, "rfc3161"), (OTS, "ots"), (HEADERS, "headers")])
def test_generators_regenerate_byte_identical(tmp_path, module, folder):
    module.generate(tmp_path/folder)
    fresh = {path.relative_to(tmp_path/folder): path for path in (tmp_path/folder).rglob("*") if path.is_file()}
    committed = {path.relative_to(VECTORS/folder): path for path in (VECTORS/folder).rglob("*")
                 if path.is_file() and path.name != "README.md"}
    assert sorted(fresh) == sorted(committed)
    assert [name for name in fresh if fresh[name].read_bytes() != committed[name].read_bytes()] == []
