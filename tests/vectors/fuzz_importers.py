"""Importer fuzz (spec 7.4, Python only): mutate the recorded exports and check that every import either
succeeds deterministically or fails with a reason code of 1.10, never another exception, never past 10 seconds,
never past 1 GiB. Run it on a separate machine, not a shared server:

    python3 tests/vectors/fuzz_importers.py --count 50000 --seed 1 > fuzz.log

With --dump DIR it also writes each changed export with its result, for the profiles that the check page reads again. Then
`node tests/js/fuzz_importers.mjs DIR` says whether the page's own importers give the same results, byte for byte.
"""
from __future__ import annotations

import argparse
import base64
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

from tallylock import canonical, importrow  # noqa: E402
from tallylock.imports import engine, lock as locks, name_run, run  # noqa: E402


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
        ("cases", locks.build("cases-jsonl-v1", [f"c{n}" for n in range(1, 9)], "set", rule("pass"),
                              cost=dict(usd, scope="task_and_eval"), interventions={"matchers": [
                                  {"field": "event_name", "equals": "human"}, {"field": "tag", "equals": "slow"}]}),
         [cases_file()]),
        ("named", locks.build("cases-jsonl-v1", [f"c{n}" for n in range(1, 9)], "set", rule("acc"), cost=usd),
         [b'{"run": "r1"}\n' + cases_file().replace(b', "run": "r1"', b"")]),
        ("inspect", locks.build("inspect-log-v1", [f"arith-{n}" for n in range(1, 9)], "set",
                                {"conditions": rule("exact")["conditions"] + rule("rubric/tone")["conditions"]},
                                cost=dict(usd, scope="task_and_eval"), interventions={"matchers": [
                                    {"field": "attribute", "key": "source", "equals": "human-handoff"}]}),
         [slim_log()]),
        ("promptfoo", locks.build("promptfoo-results-v1", [f"arith-{n}" for n in range(1, 9)], "set", rule("success", "automated"),
                                  cost=usd, interventions={"matchers": [{"field": "metadata", "key": "level", "equals": "2"}]}),
         [(F/"promptfoo/rated.json").read_bytes()]),
        ("grid", locks.build("promptfoo-results-v1", grid_names(), "set", rule("score"), cost=usd),
         [(F/"promptfoo/grid.json").read_bytes()]),
        *(own_verdict(name, usd) for name in ("groups", "batch", "classes", "expects", "trace")),
    ]


def own_verdict(name: str, usd: dict) -> tuple:
    """A recorded file of DeepEval, with a metric for the whole case where there is one, under the rule of its own verdict."""
    path = F/"deepeval"/"v2"/f"{name}-metric.json"
    data = (path if path.exists() else path.with_name(f"{name}.json")).read_bytes()
    run = json.loads(data)
    cases = [case["name"] for case in [*run["testCases"], *run.get("conversationalTestCases", ())]]
    matchers = [{"field": "tag", "equals": "slow"}, {"field": "metadata", "key": "level", "equals": "2"}]
    return name, locks.build("deepeval-test-run-v2", cases, "set", {"conditions": [
        {"name": "success", "source": "any", "test": "==", "value": "1"}]}, cost=dict(usd, scope="task_and_eval"),
        interventions={"matchers": matchers}), [data]


def grid_names() -> list[str]:
    return [json.dumps([{"question": q}, p, r], separators=(",", ":")) for q in ("2+2", "3*3")
            for p in ("table-a", "table-b") for r in ("short", "polite")]


def cases_file() -> bytes:
    """A cases file with every field of the profile."""
    rows = [{"case": f"c{n}", "pass": n % 3 > 0, "scores": {"acc": n / 7, "len": n}, "cost_usd": n / 9000, "human": n % 2 == 0,
             "tags": ["slow", "sums"], "metadata": {"topic": "sums", "level": n}, "run": "r1"} for n in range(1, 8)]
    rows += [{"case": 8, "error": "timed out", "human": 2}, {"case": "c8", "error": "", "scores": {"pass": 1}}]
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


def slim_log() -> bytes:
    """The recorded Inspect log without its events but the few the importer can count, so more changes reach the rest."""
    log = json.loads((F/"inspect/run-1.json").read_bytes())
    for sample in log["samples"]:
        sample["events"] = [event for event in sample["events"] if event["event"] in ("info", "approval", "model")][:2]
        for name in ("messages", "output", "attachments", "error", "events_data"):
            if name in sample:
                sample[name] = {"message": "cut"}
    return json.dumps(log).encode()


# A Python float cannot hold a long decimal: encode writes one of LONG where this number stands.
MARK = 0.987654321
LONG = [b"0.1" + b"0" * 29 + b"1", b"0.1234567890123456785000000000001", b"999999999.99999999999999999999", b"1e-30",
        b"0.123456789012345678", b"1234567890123456789012345678.95", b"0.5000000000000000000000000000000000001"]
SPECIAL = [MARK, MARK, None, True, False, 0, -1, 1e308, "", "x" * 300, "​", [], {}, "NaN", "1e9", 10 ** 30, -0.0, "LLM",
           "HUMAN", "error", "dataset", "gen_ai.evaluation.result", 2, "0" * 32]
NAMES = ["error", "score", "name", "trace_id", "origin", "tags", "zz", "span_id"]
# What the 0.3 profiles read, for their targets.
NEW_SPECIAL = SPECIAL + ["C", "P", "", "started", "human", "\ud83d", float("nan"), float("-inf"), 0.1 + 0.2, 1e-30, 1.0,
                         {"acc": 1}, [{}], {"graderError": True}, {"type": "human"}, {"cached": True}, "r2"]
NEW_NAMES = ["pass", "scores", "error", "run", "human", "cost_usd", "history", "invalidation", "error_retries", "epoch", "id",
             "model_usage", "description", "vars", "label", "metadata", "componentResults", "cached", "repeatIndex", "zz"]
NEW = ("cases", "named", "inspect", "promptfoo", "grid")
OWN_SPECIAL = NEW_SPECIAL + ["ERRORED", "success", "Contains", 0.5, 0.7, -0.5, 1e-7, 1e30, [{"name": "success", "score": 1, "threshold": 0.5}],
                             [{"name": "Contains", "error": "x"}], {"success": False, "score": 0}, {"level": 2, "topic": "x"}, ["slow"]]
OWN_NAMES = ["success", "flaky", "threshold", "score", "error", "name", "metricsData", "classifications", "expectationsData", "trace", "agentSpans",
             "toolSpans", "status", "tokenCost", "evaluationCost", "tags", "metadata", "identifier", "datasetAlias", "conversationalTestCases", "zz"]
OWN = ("groups", "batch", "classes", "expects", "trace")


def mutate_value(value, rng, special=SPECIAL, names=NAMES):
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
        return rng.choice(special)
    node = rng.choice(found)
    keys = list(node) if isinstance(node, dict) else list(range(len(node)))
    action = rng.randrange(6)
    if not keys or action == 0:
        if isinstance(node, dict):
            node[rng.choice(names)] = rng.choice(special)
        else:
            node.append(copy.deepcopy(rng.choice(node)) if node else rng.choice(special))
        return value
    key = rng.choice(keys)
    if action == 1:
        del node[key]
    elif action == 2:
        node[key] = rng.choice(special)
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
            node[key] = rng.choice(special)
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
    data = "\n".join(map(json.dumps, value)) if lines else json.dumps(value, indent=rng.choice([None, 1]))
    return data.encode().replace(str(MARK).encode(), rng.choice(LONG))


def result_problem(data, lock):
    """What a verifier would say about these case results (I3, I6), or None."""
    value = canonical.loads(data)
    problem = importrow.shape_problem(value, lock)
    if problem is None and not all(item is None or importrow.cost_ok(item) for item in value["cost"] or ()):
        problem = "cost"
    return problem


def same_but_named(plain, named) -> bool:
    """The header line that `run --import` adds changes only the source (0.3 import profiles, 1.4.2)."""
    if plain.reason is not None or named.reason is not None:
        return plain.reason == named.reason
    left, right = canonical.loads(plain.case_results), canonical.loads(named.case_results)
    return {**left, "source": None} == {**right, "source": None} \
        and left["source"]["ignored_keys"] == right["source"]["ignored_keys"]


class Timeout(Exception):
    pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=50000)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--targets", help="Only these targets, separated by commas")
    parser.add_argument("--dump", type=Path, help="A new folder for the changed exports and their results")
    args = parser.parse_args()
    rng = random.Random(args.seed)
    found = [item for item in targets() if args.targets is None or item[0] in args.targets.split(",")]
    parsed = []
    for name, lock, files in found:
        values = []
        for data in files:
            text = data.decode()
            lines = name in ("otlp", "cases", "named")
            values.append(([json.loads(line) for line in text.splitlines() if line.strip()] if lines
                           else json.loads(text), lines))
        parsed.append(values)
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(Timeout()))
    counts, crashes, slowest = {}, [], 0.0
    if args.dump:
        args.dump.mkdir(parents=True)
        (args.dump/"locks.json").write_text(json.dumps({name: lock for name, lock, _ in found}))
        dumped = (args.dump/"exports.jsonl").open("w")
    for index in range(args.count):
        which = index % len(found)
        name, lock, files = found[which]
        files = list(files)
        slot = rng.randrange(len(files))
        choices = (OWN_SPECIAL, OWN_NAMES) if name in OWN else (NEW_SPECIAL, NEW_NAMES) if name in NEW else (SPECIAL, NAMES)
        if rng.random() < 0.5:
            value, lines = parsed[which][slot]
            if lines:
                value = list(value)
                line = rng.randrange(len(value))
                value[line] = mutate_value(value[line], rng, *choices)
            else:
                for _ in range(rng.randrange(1, 5) if name in OWN else 1):
                    value = mutate_value(value, rng, *choices)
            files[slot] = encode(value, lines, rng)
        else:
            files[slot] = mutate_bytes(files[slot], rng)
        started = time.monotonic()
        signal.alarm(10)
        try:
            first = run(lock, files)
            second = run(lock, files)
            named = name_run(lock, files[0], "the run") if name in ("cases", "named") else files[0]
            third = first if named is files[0] else run(lock, [named])
        except Timeout:
            crashes.append({"index": index, "target": name, "error": "timeout"})
            continue
        except Exception as error:  # noqa: BLE001 - the fuzz records every unexpected exception
            crashes.append({"index": index, "target": name, "error": f"{type(error).__name__}: {error}"[:300]})
            continue
        finally:
            signal.alarm(0)
        slowest = max(slowest, time.monotonic() - started)
        if args.dump and name in OWN + NEW:
            print(json.dumps({"index": index, "target": name, "export": base64.b64encode(files[0]).decode(), "reason": first.reason,
                              "results": first.case_results and first.case_results.decode()}), file=dumped)
        if first.case_results != second.case_results or first.reason != second.reason:
            crashes.append({"index": index, "target": name, "error": "nondeterministic"})
        elif not same_but_named(first, third):
            crashes.append({"index": index, "target": name, "error": "the added header line changed the result"})
        elif first.reason is not None and first.reason not in engine.REASONS:
            crashes.append({"index": index, "target": name, "error": f"unknown reason {first.reason}"})
        elif first.message is not None and not first.message.isprintable():
            crashes.append({"index": index, "target": name, "error": "message not printable"})
        elif first.reason is None and result_problem(first.case_results, lock) is not None:
            crashes.append({"index": index, "target": name, "error": f"case results: {result_problem(first.case_results, lock)}"})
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
