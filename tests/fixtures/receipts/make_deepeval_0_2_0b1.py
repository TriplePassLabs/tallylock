"""Write deepeval-0.2.0b1.tallylock.json with the TallyLock 0.2.0b1 CLI (commit bb9f983), as a release would.

Run once at bb9f983 in the worker: bash .planning/worker.sh script tests/fixtures/receipts/make_deepeval_0_2_0b1.py OUTDIR
It locks the DeepEval fixture as docs/IMPORTS.md does, imports test_run_llm.json once with --no-tsa --no-anchor and
exports the receipt file. git is replaced by the fixed fake of tests/test_ledger.py (head a1a1...), because the
worker image has no git. The committed file is the output of that run; later versions never rewrite it.
"""
from __future__ import annotations

import io
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
TESTS = HERE.parent.parent
for _path in (TESTS.parent/"src", TESTS):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from tallylock import __version__, cli, ledger  # noqa: E402
from test_ledger import FakeGit  # noqa: E402

RULES = {"pass-rule.json": {"conditions": [{"name": "Exact Match", "source": "any", "test": ">=", "value": "1"},
                                           {"name": "Concise", "source": "any", "test": ">=", "value": "0.5"}]},
         "cost.json": {"currency": "USD", "basis": "lock_declared", "scope": "task"},
         "interventions.json": {"matchers": [{"field": "tag", "equals": "human-approved"},
                                             {"field": "metadata", "key": "handoff", "equals": "human"}]}}


def main(out: Path) -> None:
    assert __version__ == "0.2.0b1", __version__
    repo = out/"repo"
    (repo/"exports").mkdir(parents=True)
    (repo/"rules").mkdir()
    (repo/"exports"/"test_run_llm.json").write_bytes((TESTS/"fixtures"/"imports"/"deepeval"/"test_run_llm.json").read_bytes())
    for name, value in RULES.items():
        (repo/"rules"/name).write_text(json.dumps(value))
    cli._repo = lambda: repo
    ledger._git = FakeGit()
    import os
    os.chdir(repo)
    captured = io.BytesIO()
    sys.stdout = io.TextIOWrapper(captured, encoding="utf-8")
    codes = [cli.main(["lock", "new", "--profile", "deepeval-test-run-v1", "--cases-from", "exports/test_run_llm.json",
                       "--name", "arith regression set", "--pass-rule", "rules/pass-rule.json", "--cost", "rules/cost.json",
                       "--interventions", "rules/interventions.json", "--out", "lock.json", "--json"]),
             cli.main(["import", "deepeval-test-run-v1", "exports/test_run_llm.json", "--lock", "lock.json", "--no-tsa",
                       "--no-anchor", "--json"])]
    plan = ledger.list_plans(repo)[0]
    codes.append(cli.main(["export", plan[:8], "--format", "receipt", "--out", str(out/"deepeval-0.2.0b1.tallylock.json"),
                           "--json"]))
    sys.stdout.flush()
    printed = captured.getvalue().decode()
    sys.stdout = sys.__stdout__
    print(printed)
    assert codes == [0, 0, 0], codes


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
