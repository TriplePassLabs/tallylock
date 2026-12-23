"""Importers of 0.2 step 2: the shared vectors (spec 7.1), regeneration, determinism and the lock table."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


VECTORS = Path(__file__).parent/"vectors"
ROOT = VECTORS/"import"
CASE_DIRS = sorted(path for path in ROOT.glob("*/*") if path.is_dir())


def _load(name):
    spec = importlib.util.spec_from_file_location(name, VECTORS/f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


GENERATOR = _load("make_import_vectors")


@pytest.mark.parametrize("case", CASE_DIRS, ids=lambda path: f"{path.parent.name}/{path.name}")
def test_every_importer_vector_gives_its_expected_result(case):
    expected = json.loads((case/"expected.json").read_text())
    assert GENERATOR.verdict(case) == expected
    if expected["outcome"] == "completed":
        data = GENERATOR.case_results(case)
        assert data == (case/"case-results.json").read_bytes()
        assert hashlib.sha256(data).hexdigest() == expected["case_results_sha256"]


def test_importer_vectors_regenerate_byte_identical(tmp_path):
    GENERATOR.generate(tmp_path/"out")
    fresh = {path.relative_to(tmp_path/"out"): path for path in (tmp_path/"out").rglob("*") if path.is_file()}
    committed = {path.relative_to(ROOT): path for path in ROOT.rglob("*") if path.is_file() and path.name != "README.md"}
    assert sorted(fresh) == sorted(committed)
    assert [name for name in fresh if fresh[name].read_bytes() != committed[name].read_bytes()] == []


def test_every_profile_covers_the_reason_codes_it_can_produce():
    found = {}
    for case in CASE_DIRS:
        found.setdefault(case.parent.name, set()).add(json.loads((case/"expected.json").read_text())["reason"])
    shared = {None, "import_too_large", "import_duplicate_export", "import_malformed_json", "import_wrong_shape",
              "import_unknown_version", "import_bad_case_id", "import_duplicate_case", "import_bad_cost",
              "import_no_rows", "lock_invalid"}
    extra = {"phoenix-experiment-v1": set(), "langsmith-runs-v1": {"import_bad_value"},
             "braintrust-events-v1": {"import_bad_value"}, "deepeval-test-run-v1": {"import_bad_value"},
             "otlp-json-v1": {"import_bad_value"}, "cases-jsonl-v1": {"import_bad_value"},
             "inspect-log-v1": {"import_bad_value"}, "promptfoo-results-v1": {"import_bad_value"},
             "deepeval-test-run-v2": {"import_bad_value"}}
    # Braintrust exports carry no version marker (spec 2.3): another shape is import_wrong_shape.
    # cases-jsonl-v1 has no version marker either, and a promptfoo case ID that breaks the rule becomes a digest (0.3).
    absent = {"braintrust-events-v1": {"import_unknown_version"}, "cases-jsonl-v1": {"import_unknown_version"},
              "promptfoo-results-v1": {"import_bad_case_id"}}
    assert set(found) == set(extra)
    for profile, reasons in found.items():
        assert reasons >= (shared | extra[profile]) - absent.get(profile, set()), profile
        assert not reasons & absent.get(profile, set()), profile


def test_positive_imports_are_deterministic_across_hash_seeds():
    script = ("import json, sys; sys.path[:0] = [sys.argv[1], sys.argv[2]]; import make_import_vectors as g; "
              "from pathlib import Path; out = {}\n"
              "for case in sorted(Path(sys.argv[3]).glob('*/*')):\n"
              "    if json.loads((case/'expected.json').read_text())['outcome'] == 'completed':\n"
              "        out[str(case)] = [g.case_results(case).hex(), g.case_results(case).hex()]\n"
              "print(json.dumps(out))")
    runs = []
    for seed in ("0", "1"):
        done = subprocess.run([sys.executable, "-c", script, str(Path(__file__).parent.parent/"src"), str(VECTORS),
                               str(ROOT)], capture_output=True, env={**os.environ, "PYTHONHASHSEED": seed}, check=True)
        runs.append(json.loads(done.stdout))
    assert runs[0] == runs[1] and runs[0]
    assert all(first == second for first, second in runs[0].values())
    for case, (value, _) in runs[0].items():
        assert bytes.fromhex(value) == (Path(case)/"case-results.json").read_bytes()
