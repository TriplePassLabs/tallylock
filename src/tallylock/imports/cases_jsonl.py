"""cases-jsonl-v1: one JSON object a line, one line a case (docs/roadmap/V0.3_IMPORT_PROFILES.md, section 2)."""
from __future__ import annotations

import io

from ..adapters import _json
from ..errors import TallyLockError
from . import engine
from ._common import Item, count, fail, id_text, is_integer, kind, metadata_hit, shape, tag_hit
from .engine import Model, cost_sum, cost_value


JSON_LINES = True
BOOLEANS = True
RUN_REF = False
RULES_03 = True
MAX_LINE_BYTES = 1024 * 1024
_BLANK = b" \t\r\n"
_KNOWN = ("case", "pass", "scores", "error", "cost_usd", "human", "tags", "metadata", "run")
_TYPES = (("pass", bool, "true or false"), ("scores", dict, "an object of name to number"), ("error", str, "text"),
          ("tags", list, "an array of text"), ("metadata", dict, "an object"), ("run", str, "text"))


def hint(reason: str, data: bytes) -> str:
    if reason == "import_duplicate_export":
        return ('If this was a new run, write a new "run" value for each run, such as the start time, or let tallylock run '
                "--import run your eval: it names each run itself.")
    if reason in ("import_malformed_json", "import_too_large") and data[:4096].lstrip().startswith(b"["):
        return "This looks like one JSON array. Write one JSON object a line instead."
    if reason == "import_duplicate_case":
        return "Write a new file for each run; do not add to the old one."
    return ""


class Header(dict):
    """The first line of a cases file when it only names the run: {"run": "..."}."""


def _header(data: bytes) -> tuple[Header | None, int]:
    """The header line and where the rest of the file starts (1.4.2, step 2)."""
    end = 0
    for line in io.BytesIO(data):
        end += len(line)
        if line.strip(_BLANK):
            try:
                value = _json.loads(line)
            except TallyLockError:
                return None, 0
            if isinstance(value, dict) and list(value) == ["run"] and isinstance(value["run"], str) and value["run"]:
                return Header(value), end
            return None, 0
    return None, 0


def _values(data: bytes, found: int) -> tuple[list, bool]:
    """The rest of the file, with found lines that are not blank: one value, or one value a line (steps 3 to 5)."""
    if found > 1 and len(data) <= MAX_LINE_BYTES:
        return _json.loads_whole_or_lines(data)
    return _json.loads_lines(data), found > 1


def read(data: bytes) -> tuple[list, bool]:
    """Check 4 and the line limits (1.4.2): the header if there is one, then every row; and whether they are JSON
    Lines."""
    found = 0
    for line in io.BytesIO(data):
        if len(line) - line.endswith(b"\n") > MAX_LINE_BYTES:
            fail("import_too_large", "the file has a line over 1 MiB")
        found += bool(line.strip(_BLANK))
    if found > engine.MAX_ITEMS:
        fail("import_too_large", "the file holds more than 1,000,000 lines")
    header, start = _header(data)
    if found == (header is not None):
        fail("import_malformed_json", "the file is empty: the eval wrote no line")
    try:
        values, lines = _values(data[start:], found - (header is not None))
    except TallyLockError as error:
        engine.not_json(error, data[:start].count(b"\n"))
    return (values, lines) if header is None else ([header, *values], True)


def names_run(values: list) -> bool:
    """Whether the header or a row names the run, with whatever type (2.4)."""
    return any(isinstance(value, dict) and value.get("run") not in (None, "") for value in values)


class _Row:
    def __init__(self, line):
        self.case_id = id_text(line["case"])
        self.keys = list(line)
        self.task_error = bool(line.get("error"))
        self.success = line.get("pass")
        self._line = line

    def names(self):
        return [*(self._line.get("scores") or ()), *(["pass"] if self.success is not None else [])]

    def items(self, name, source, kind):
        scores = self._line.get("scores") or {}
        found = [Item(scores[name])] if name in scores else []
        if name == "pass" and self.success is not None:
            found.append(Item(self.success))
        return found

    def cost(self, scope):
        raw = self._line.get("cost_usd")
        return cost_sum([None if raw is None else cost_value(raw, rounded=True)])

    def interventions(self, matchers):
        line = self._line
        total = count(matchers, [({"tag": lambda m: tag_hit(line.get("tags"), m),
                                   "metadata": lambda m: metadata_hit(line.get("metadata"), m, exact=True)}, ())])
        if any(m["field"] == "event_name" and m["equals"] == "human" for m in matchers):
            total += int(line.get("human") or 0)
        return total


def _check(line, row: int, other: bool) -> None:
    shape(isinstance(line.get("case"), str) or is_integer(line.get("case")),
          f'row {row} has no "case": every line needs a case ID, as text or a whole number', lasting=other)
    for name, kind, words in _TYPES:
        shape(line.get(name) is None or isinstance(line[name], kind), f'row {row}: "{name}" is not {words}')
    human = line.get("human")
    shape(human is None or isinstance(human, bool) or is_integer(human) and human >= 0,
          f'row {row}: "human" is not true, false or a whole number of 0 or more')
    shape(any(line.get(name) is not None for name in ("pass", "scores", "error")),
          f'row {row} has none of "pass", "scores" and "error": give at least one')


def parse(values: list, lock: dict) -> Model:
    found = list(values[0])
    runs = {found.pop(0)["run"]} if isinstance(found[0], Header) else set()
    rows = []
    kind(not isinstance(found[0], list), "this file is one JSON array. Write one JSON object a line instead")
    other = not any(isinstance(line, dict) and "case" in line for line in found)  # No row is one of ours.
    for index, line in enumerate(found, 1):
        shape(isinstance(line, dict), f"row {index} is not a JSON object", lasting=other)
        _check(line, index, other)
        if line.get("run"):
            runs.add(line["run"])
        rows.append(_Row(line))
    model = Model(rows, len(rows), known_keys=frozenset(_KNOWN))
    if len(runs) > 1:
        model.value_errors.append('this file holds lines with different "run" values. Write a new file for each run; '
                                  "do not add to the old one")
        model.lasting = True
    model.declared["run_ref"] = next(iter(runs), None)
    return model


def advice(model: Model) -> list[str]:
    return []
