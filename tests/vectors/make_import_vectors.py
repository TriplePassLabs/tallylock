"""Write the importer conformance vectors of 0.2 step 2 (spec 7.1) with no network and no clock.

Run it in the worker: bash .planning/worker.sh script tests/vectors/make_import_vectors.py [PROFILE ...]
Each profile's cases live in tests/vectors/import_cases/<module>.py; see tests/vectors/import/README.md.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
for _path in (HERE.parent.parent/"src", HERE, HERE/"import_cases"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from tallylock import canonical  # noqa: E402
from tallylock.adapters import _json  # noqa: E402
from tallylock.errors import TallyLockError  # noqa: E402
from tallylock.imports import Prior, engine, lock as locks, run  # noqa: E402


sys.modules.setdefault("make_import_vectors", sys.modules[__name__])
OUT = HERE/"import"
CASES = HERE/"import_cases"
FIXTURES = HERE.parent/"fixtures"/"imports"


@dataclass
class Case:
    """One vector: a lock, input files by name (1-export.json, 2-spans.json ...), an optional prior, the intent."""
    name: str
    lock: dict
    files: dict
    outcome: str
    reason: str | None = None
    prior: dict | None = None
    recipe: dict | None = None
    raw_lock: bytes | None = None
    notes: list = field(default_factory=list)


def dumps(value, *, indent=1) -> bytes:
    return json.dumps(value, indent=indent, ensure_ascii=False).encode("utf-8") + b"\n"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalized_sha(lock: dict, data: bytes) -> str:
    from tallylock.imports import normalized_sha256
    return normalized_sha256(lock, data)


def materialize(case_dir: Path) -> list[bytes]:
    """The input files in name order; a recipe.json expands one of them (for cases too large to commit)."""
    names = sorted(path.name for path in case_dir.iterdir() if path.name[:2] in ("1-", "2-"))
    files = {name: (case_dir/name).read_bytes() for name in names}
    recipe_path = case_dir/"recipe.json"
    if recipe_path.exists():
        recipe = json.loads(recipe_path.read_text())
        data = files[recipe["file"]]
        if "expand" in recipe:
            marker, char, count = recipe["expand"]
            data = data.replace(marker.encode(), char.encode() * count)
        if "pad_spaces_to" in recipe:
            data = data + b" " * (recipe["pad_spaces_to"] - len(data))
        files[recipe["file"]] = data
    return [files[name] for name in names]


def priors(case_dir: Path) -> list[Prior]:
    path = case_dir/"prior.json"
    if not path.exists():
        return []
    value = json.loads(path.read_text())
    lists = [value.get("files", []), value.get("normalized", []), value.get("run_refs", [])]
    size = max(len(items) for items in lists)
    pad = [items + [None] * (size - len(items)) for items in lists]
    return [Prior(index + 1, *(items[index] for items in pad)) for index in range(size)]


@contextmanager
def one_version():
    """Every result names the TallyLock that wrote it. One fixed name here, so that a release leaves the vectors alone."""
    real, engine.__version__ = engine.__version__, "0.2.0"
    try:
        yield
    finally:
        engine.__version__ = real


@one_version()
def verdict(case_dir: Path) -> dict:
    """expected.json for one case, from the Python reference."""
    try:
        lock = locks.loads((case_dir/"lock.json").read_bytes())
    except TallyLockError as error:
        return {"outcome": "lock_refused", "reason": "lock_invalid", "case_results_sha256": None,
                "field": error.message.rsplit(" at ", 1)[-1]}
    outcome = run(lock, materialize(case_dir), priors(case_dir))
    if outcome.reason is not None:
        return {"outcome": "failed", "reason": outcome.reason, "case_results_sha256": None}
    return {"outcome": "completed", "reason": None, "case_results_sha256": sha(outcome.case_results)}


@one_version()
def case_results(case_dir: Path) -> bytes | None:
    lock = locks.loads((case_dir/"lock.json").read_bytes())
    return run(lock, materialize(case_dir), priors(case_dir)).case_results


def modules() -> dict:
    """Each profile's case module, by profile ID."""
    found = {}
    for path in sorted(CASES.glob("*.py")):
        if path.name.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location(f"import_cases_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        found[module.PROFILE] = module
    return found


def write_case(directory: Path, case: Case) -> None:
    directory.mkdir(parents=True)
    (directory/"lock.json").write_bytes(case.raw_lock if case.raw_lock is not None else canonical.dumps(case.lock))
    for name, data in case.files.items():
        (directory/name).write_bytes(data)
    if case.prior is not None:
        (directory/"prior.json").write_bytes(dumps(case.prior))
    if case.recipe is not None:
        (directory/"recipe.json").write_bytes(dumps(case.recipe))


def generate(out: Path = OUT, profiles=None) -> list[str]:
    """Write every case of the named profiles (all when None), replacing old ones; check each against its intent."""
    written = []
    for profile, module in modules().items():
        if profiles and profile not in profiles:
            continue
        root = out/profile
        if root.exists():
            shutil.rmtree(root)
        names = set()
        for case in module.cases():
            assert case.name not in names, case.name
            names.add(case.name)
            write_case(root/case.name, case)
            result = verdict(root/case.name)
            if (result["outcome"], result["reason"]) != (case.outcome, case.reason):
                raise SystemExit(f"{profile}/{case.name}: expected {(case.outcome, case.reason)}, "
                                 f"got {(result['outcome'], result['reason'])}")
            if result["outcome"] == "completed":
                (root/case.name/"case-results.json").write_bytes(case_results(root/case.name))
            (root/case.name/"expected.json").write_bytes(dumps(result, indent=2))
            written.append(f"{profile}/{case.name}")
    return written


if __name__ == "__main__":
    done = generate(profiles=sys.argv[1:] or None)
    print(f"wrote {len(done)} importer cases to {OUT}")
