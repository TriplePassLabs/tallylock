"""cases-jsonl-v1: one JSON object a line, one line a case (docs/roadmap/V0.3_IMPORT_PROFILES.md, section 2)."""
from __future__ import annotations

from ._common import Item, count, id_text, is_integer, metadata_hit, shape, tag_hit
from .engine import Model, cost_sum, cost_value


JSON_LINES = True
LINE_ROWS = True
BOOLEANS = True
RUN_REF = False
_KNOWN = ("case", "pass", "scores", "error", "cost_usd", "human", "tags", "metadata", "run")
_TYPES = (("pass", bool, "true or false"), ("scores", dict, "an object of name to number"), ("error", str, "text"),
          ("tags", list, "an array of text"), ("metadata", dict, "an object"), ("run", str, "text"))


def hint(reason: str, data: bytes) -> str:
    if reason == "import_duplicate_export":
        return 'If this was a new run, write a new "run" value on its lines for each run, such as the start time.'
    if reason == "import_duplicate_case":
        return "Write a new file for each run; do not add to the old one."
    return ""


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
                                   "metadata": lambda m: metadata_hit(line.get("metadata"), m)}, ())])
        if any(m["field"] == "event_name" and m["equals"] == "human" for m in matchers):
            total += int(line.get("human") or 0)
        return total


def _check(line, row: int) -> None:
    shape(isinstance(line.get("case"), str) or is_integer(line.get("case")),
          f'row {row} has no "case": every line needs a case ID, as text or a whole number')
    for name, kind, words in _TYPES:
        shape(line.get(name) is None or isinstance(line[name], kind), f'row {row}: "{name}" is not {words}')
    human = line.get("human")
    shape(human is None or isinstance(human, bool) or is_integer(human) and human >= 0,
          f'row {row}: "human" is not true, false or a whole number of 0 or more')
    shape(any(line.get(name) is not None for name in ("pass", "scores", "error")),
          f'row {row} has none of "pass", "scores" and "error": give at least one')


def parse(values: list, lock: dict) -> Model:
    rows, runs = [], set()
    strings = []
    shape(not isinstance(values[0][0], list), "this file is one JSON array. Write one JSON object a line instead")
    for index, line in enumerate(values[0], 1):
        shape(isinstance(line, dict), f"row {index} is not a JSON object")
        _check(line, index)
        strings += [line["case"], line.get("run"), *(line.get("scores") or ())]
        if line.get("run"):
            runs.add(line["run"])
        rows.append(_Row(line))
    model = Model(rows, len(rows), strings, known_keys=frozenset(_KNOWN))
    if len(runs) > 1:
        model.value_errors.append('this file holds lines with different "run" values. Write a new file for each run; '
                                  "do not add to the old one")
    model.declared["run_ref"] = next(iter(runs), None)
    return model


def advice(model: Model) -> list[str]:
    """What `lock new` says about a reference file before the first run is counted."""
    if model.declared["run_ref"] is None:
        return ['No line has "run". Two runs with the same results then give the same file, and the second is refused as '
                'a copy. Write a new "run" value for each run, such as the start time.']
    return []
