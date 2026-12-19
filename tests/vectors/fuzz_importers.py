"""Importer fuzz (spec 7.4, Python only): mutate the recorded exports and check that every import either
succeeds deterministically or fails with a reason code of 1.10, never another exception, never past 10 seconds,
never past 1 GiB. Run it on a separate machine, not a shared server:

    python3 tests/vectors/fuzz_importers.py --count 50000 --seed 1 > fuzz.log
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import random
import resource
import signal
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent/"src"))

from tallylock.imports import engine, lock as locks, run  # noqa: E402


F = HERE.parent/"fixtures"/"imports"


def targets():
    """(name, lock, [file bytes]) for each recorded or provisional export."""
    def rule(name, source="any"):
        return {"conditions": [{"name": name, "source": source, "test": ">=", "value": "0.5"}]}
    phoenix = json.loads((F/"phoenix/meta.json").read_text())["example_ids"]
    deepeval = [case["name"] for case in json.loads((F/"deepeval/test_run_llm.json").read_text())["testCases"]]
    langsmith = json.loads((F/"langsmith/meta.json").read_text())["example_ids"]
    braintrust = json.loads((F/"braintrust/meta.json").read_text())["example_ids"]
    usd = {"currency": "USD", "basis": "lock_declared", "scope": "task"}
    return [
        ("phoenix", locks.build("phoenix-experiment-v1", phoenix, "set", rule("exact"), cost=usd,
                                interventions={"matchers": [{"field": "event_name", "equals": "human.approval"}]}),
         [(F/"phoenix/experiment.json").read_bytes(), (F/"phoenix/spans.json").read_bytes()]),
        ("deepeval", locks.build("deepeval-test-run-v1", deepeval, "set", rule("Exact Match"),
                                 cost=dict(usd, scope="task_and_eval"),
                                 interventions={"matchers": [{"field": "tag", "equals": "human-approved"}]}),
         [(F/"deepeval/test_run_llm.json").read_bytes()]),
        ("otlp", locks.build("otlp-json-v1", [f"case-0{n}" for n in range(1, 8)], "set", rule("exact"), cost=usd,
                             interventions={"matchers": [{"field": "event_name", "equals": "human.approval"}]},
                             options={"case_id_attribute": "tl.case_id", "cost_attribute": "tl.cost_usd"}),
         [(F/"otlp/traces.jsonl").read_bytes(), (F/"otlp/logs.jsonl").read_bytes()]),
        ("langsmith", locks.build("langsmith-runs-v1", langsmith, "set", rule("correctness"), cost=usd,
                                  interventions={"matchers": [{"field": "tag", "equals": "human-in-the-loop"}]}),
         [(F/"langsmith/runs.json").read_bytes(), (F/"langsmith/feedback.json").read_bytes()]),
        ("braintrust", locks.build("braintrust-events-v1", braintrust, "set", rule("exact"),
                                   cost=dict(usd, scope="task_and_eval"),
                                   interventions={"matchers": [{"field": "span_type", "equals": "tool"}]}),
         [(F/"braintrust/events.json").read_bytes()]),
    ]


SPECIAL = [None, True, False, 0, -1, 1e308, "", "x" * 300, "​", [], {}, "NaN", "1e9", 10 ** 30, -0.0, "LLM",
           "HUMAN", "error", "dataset", "gen_ai.evaluation.result", 2, "0" * 32]


def mutate_value(value, rng):
    """One structural change somewhere in a parsed JSON value."""
    value = copy.deepcopy(value)
    nodes = [value]
    found = []
    while nodes:
        node = nodes.pop()
        if isinstance(node, (dict, list)):
            found.append(node)
            nodes.extend(node.values() if isinstance(node, dict) else node)
    if not found:
        return rng.choice(SPECIAL)
    node = rng.choice(found)
    keys = list(node) if isinstance(node, dict) else list(range(len(node)))
    action = rng.randrange(6)
    if not keys or action == 0:
        if isinstance(node, dict):
            node[rng.choice(["error", "score", "name", "trace_id", "origin", "tags", "zz", "span_id"])] = rng.choice(SPECIAL)
        else:
            node.append(copy.deepcopy(rng.choice(node)) if node else rng.choice(SPECIAL))
        return value
    key = rng.choice(keys)
    if action == 1:
        del node[key]
    elif action == 2:
        node[key] = rng.choice(SPECIAL)
    elif action == 3 and isinstance(node, list):
        node.insert(key, copy.deepcopy(node[key]))
    elif action == 4:
        node[key] = [node[key]] if rng.random() < 0.5 else {"wrapped": node[key]}
    else:
        if isinstance(node[key], str) and node[key]:
            text = node[key]
            index = rng.randrange(len(text))
            node[key] = text[:index] + rng.choice(["A", "", "\\", "0", text[index].upper()]) + text[index + 1:]
        else:
            node[key] = rng.choice(SPECIAL)
    return value


def mutate_bytes(data: bytes, rng) -> bytes:
    data = bytearray(data)
    for _ in range(rng.randrange(1, 4)):
        kind = rng.randrange(4)
        index = rng.randrange(len(data) or 1)
        if kind == 0 and data:
            data[index] = rng.randrange(256)
        elif kind == 1:
            data[index:index] = bytes([rng.choice(b'{}[]",:0e-\\\x00\xff ')])
        elif kind == 2 and data:
            del data[index:index + rng.randrange(1, 8)]
        else:
            data = data[:index]
    return bytes(data)


def encode(value, lines, rng) -> bytes:
    if lines:
        return b"\n".join(json.dumps(item).encode() for item in value)
    return json.dumps(value, indent=rng.choice([None, 1])).encode()


class Timeout(Exception):
    pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=50000)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    found = targets()
    parsed = []
    for name, lock, files in found:
        values = []
        for data in files:
            text = data.decode()
            lines = name == "otlp"
            values.append(([json.loads(line) for line in text.splitlines() if line.strip()] if lines
                           else json.loads(text), lines))
        parsed.append(values)
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(Timeout()))
    counts, crashes, slowest = {}, [], 0.0
    for index in range(args.count):
        which = index % len(found)
        name, lock, files = found[which]
        files = list(files)
        slot = rng.randrange(len(files))
        if rng.random() < 0.5:
            value, lines = parsed[which][slot]
            if lines:
                value = list(value)
                line = rng.randrange(len(value))
                value[line] = mutate_value(value[line], rng)
            else:
                value = mutate_value(value, rng)
            files[slot] = encode(value, lines, rng)
        else:
            files[slot] = mutate_bytes(files[slot], rng)
        started = time.monotonic()
        signal.alarm(10)
        try:
            first = run(lock, files)
            second = run(lock, files)
        except Timeout:
            crashes.append({"index": index, "target": name, "error": "timeout"})
            continue
        except Exception as error:  # noqa: BLE001 - the fuzz records every unexpected exception
            crashes.append({"index": index, "target": name, "error": f"{type(error).__name__}: {error}"[:300]})
            continue
        finally:
            signal.alarm(0)
        slowest = max(slowest, time.monotonic() - started)
        if first.case_results != second.case_results or first.reason != second.reason:
            crashes.append({"index": index, "target": name, "error": "nondeterministic"})
        elif first.reason is not None and first.reason not in engine.REASONS:
            crashes.append({"index": index, "target": name, "error": f"unknown reason {first.reason}"})
        key = f"{name} {first.reason or 'completed'}"
        counts[key] = counts.get(key, 0) + 1
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_bytes = peak if sys.platform == "darwin" else peak * 1024
    print(json.dumps({"inputs": args.count, "seed": args.seed, "crashes": len(crashes), "examples": crashes[:20],
                      "slowest_seconds": round(slowest, 3), "peak_rss_bytes": peak_bytes,
                      "outcomes": dict(sorted(counts.items()))}, indent=1))
    return 1 if crashes or slowest > 10 or peak_bytes > 1 << 30 else 0


if __name__ == "__main__":
    sys.exit(main())
