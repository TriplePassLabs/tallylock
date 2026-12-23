"""What an import may hold in memory, for each byte of an export that is accepted.

Each file is one of the recorded exports with one hostile value added where the profile does not look, about 512 KiB of
it. The limits are bytes of memory for each byte of the file, a fifth over what Python 3.11 to 3.14 need. A file of
64 MiB, the largest that is read, needs 64 times as much. Most of it is the parsed value itself; a second copy of the
normalized form, or a list of everything still to visit, breaks a limit. The profiles of 0.3 also refuse a file with
too many values, and must do that before it is parsed."""
import importlib.util
import json
from pathlib import Path
import re
import tracemalloc

import pytest

from tallylock.imports import engine, name_run, run


VECTORS = Path(__file__).parent/"vectors"
SIZE = 512 * 1024
# Fill: its repeated unit and its limit. Nested arrays cost most for their two bytes a level, 1e60 is written as 61
# digits, and the first character of the last one makes Python hold the text in four bytes a character.
FILLS = {"nested-arrays": (b"[" * 100 + b"]" * 100, 56), "empty-objects": (b"{}", 32), "long-numbers": (b"1e60", 34),
         "wide-text": ('"\U0001F600",{}'.encode() + b",{}" * 200, 34)}


def _targets():
    spec = importlib.util.spec_from_file_location("fuzz_importers", VECTORS/"fuzz_importers.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {name: (lock, files) for name, lock, files in module.targets()}


TARGETS = _targets()


def filled(name, unit: bytes) -> list[bytes]:
    """The profile's first file with an unknown member that holds an array of SIZE bytes, or for a cases file, which
    may not have such a line, two rows of half that size."""
    first, *rest = TARGETS[name][1]
    if name in ("cases", "named"):
        rows = [b'{"case":"x%d","pass":true,"z":[%s]}\n' % (n, b",".join([unit] * ((SIZE // 2 - 99) // (len(unit) + 1))))
                for n in range(2)]
        return [first + b"".join(rows)]
    lines = first.decode().splitlines()
    value = json.loads(lines[0] if name == "otlp" else first)
    (value[0] if isinstance(value, list) else value)["zz"] = "FILL"
    data = json.dumps(value).encode().replace(b'"FILL"', b"[" + b",".join([unit] * (SIZE // (len(unit) + 1))) + b"]")
    return ["\n".join([data.decode(), *lines[1:]]).encode() if name == "otlp" else data, *rest]


def peak(name, files) -> float:
    """The most memory one import holds at once, for each byte of its files."""
    tracemalloc.start()
    try:
        outcome = run(TARGETS[name][0], files)
        assert outcome.reason is None, outcome.message
        return tracemalloc.get_traced_memory()[1] / sum(map(len, files))
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize("fill", FILLS)
@pytest.mark.parametrize("name", TARGETS)
def test_an_accepted_file_needs_memory_in_proportion_to_its_size(name, fill):
    unit, limit = FILLS[fill]
    found = peak(name, filled(name, unit))
    assert found < limit, f"{found:.1f} bytes of memory for each byte of the file"


def test_otlp_events_without_a_name_are_not_kept():
    lock, (first, *rest) = TARGETS["otlp"]
    lines = [json.loads(line) for line in first.decode().splitlines()]
    lines[0]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["events"] = "FILL"
    text = "\n".join(map(json.dumps, lines)).encode().replace(b'"FILL"', b"[" + b"{}," * (SIZE // 3) + b"{}]")
    assert peak("otlp", [text, *rest]) < FILLS["empty-objects"][1]


@pytest.mark.parametrize("name", ["cases", "named", "inspect", "promptfoo", "grid"])
def test_a_file_with_too_many_values_is_refused_before_it_is_parsed(name, monkeypatch):
    files = filled(name, b"[" * 100 + b"]" * 100)
    monkeypatch.setattr(engine, "MAX_SEPARATORS", SIZE // 4)
    run(TARGETS[name][0], files)  # Once before it counts: the first call loads the code for the format.
    tracemalloc.start()
    try:
        assert run(TARGETS[name][0], files).reason == "import_too_large"
        assert name_run(TARGETS[name][0], files[0], "a run") is files[0]
        assert tracemalloc.get_traced_memory()[1] < len(files[0])
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize("name", ["cases", "named", "inspect", "promptfoo", "grid"])
def test_a_file_at_the_limit_on_values_is_accepted_and_one_more_is_not(name, monkeypatch):
    lock, files = TARGETS[name]
    count = len(re.findall(rb"[,\[{]", re.sub(rb'"(?:[^"\\]|\\.)*"', b"", files[0])))
    monkeypatch.setattr(engine, "MAX_SEPARATORS", count)
    assert run(lock, files).reason is None
    monkeypatch.setattr(engine, "MAX_SEPARATORS", count - 1)
    assert run(lock, files).reason == "import_too_large"


@pytest.mark.parametrize("name", ["phoenix", "langsmith", "braintrust", "deepeval", "otlp"])
def test_the_profiles_of_0_2_have_no_limit_on_values(name, monkeypatch):
    """0.2.0 had none, and a published profile never changes its results."""
    monkeypatch.setattr(engine, "MAX_SEPARATORS", 1)
    assert run(TARGETS[name][0], TARGETS[name][1]).reason is None


def test_a_long_variable_of_a_promptfoo_test_is_not_held_as_text():
    lock, (data,) = TARGETS["promptfoo"]
    value = json.loads(data)
    test = value["results"]["results"][0]["testCase"]
    test["description"], test["vars"] = "", {"q": "FILL"}
    text = json.dumps(value).encode().replace(b'"FILL"', b"[" + b"1e60," * (SIZE // 5) + b"0]")
    assert peak("promptfoo", [text]) < FILLS["long-numbers"][1]
