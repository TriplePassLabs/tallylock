"""inspect-log-v1: an Inspect AI JSON log, one epoch (docs/roadmap/V0.3_IMPORT_PROFILES.md, section 3).

Written against inspect-ai 0.3.298, log format version 2. adapters/inspect_log.py is the older declared-only reader."""
from __future__ import annotations

from decimal import Decimal

from ..adapters._json import Constant
from ._common import Item, count, declare, fail, id_text, is_integer, is_number, kind, metadata_hit, shape, text_equals
from .engine import Model, cost_sum, cost_value


JSON_LINES = False
BOOLEANS = True
RUN_REF = True
RULES_03 = True
CONSTANTS = True
_LETTERS = {"C": 1, "I": 0, "P": Decimal("0.5"), "N": 0}
# EvalSample fields in inspect_ai/log/_log.py; anything else is listed in ignored_keys.
_KNOWN = ("id", "epoch", "input", "choices", "target", "description", "sandbox", "files", "setup", "messages", "output",
          "scores", "metadata", "store", "events", "timelines", "model_usage", "role_usage", "model_fallbacks",
          "sentinel_stats", "started_at", "completed_at", "total_time", "working_time", "uuid", "invalidation", "error",
          "error_retries", "attachments", "events_data", "limit", "turn_count", "token_limit", "token_limit_type",
          "token_limit_usage", "message_limit", "time_limit")
_CONVERT = "inspect log convert --to json --output-dir converted"


def replay_message(seq: str) -> str:
    return (f"This log has the same Inspect eval ID as attempt {seq}: it is that run, scored or written again. "
            "Run the eval again for a new attempt.")


def hint(reason: str, data: bytes) -> str:
    if reason == "import_malformed_json" and data.startswith(b"PK"):
        return f"This is a .eval file. Convert it: {_CONVERT} LOG.eval (or run the eval with --log-format json)."
    return ""


class _Row:
    def __init__(self, sample):
        self.case_id = id_text(sample["id"])
        self.keys = list(sample)
        # A scorer that raises also lands in the sample's error; an invalidated sample was marked as not valid.
        self.task_error = sample.get("error") is not None or sample.get("invalidation") is not None
        self.success = None
        self._sample = sample

    def _scores(self):
        """Every (name, value, edited), an object value also member by member as name/key."""
        for name, score in (self._sample.get("scores") or {}).items():
            value, edited = score.get("value"), bool(score.get("history"))
            yield name, value, edited
            if isinstance(value, dict):
                for key, item in value.items():
                    yield f"{name}/{key}", item, edited

    def names(self):
        return [name for name, value, _ in self._scores() if not isinstance(value, dict)]

    def items(self, name, source, kind):
        found = []
        for own, value, edited in self._scores():
            if own != name or source == "human" and not edited or source == "automated" and edited:
                continue
            if kind == "score" and isinstance(value, str):
                value = _LETTERS.get(value, value)
            found.append(Item(value, isinstance(value, Constant) and value.name == "NaN", edited))
        return found

    def cost(self, scope):
        sample = self._sample
        usage = sample.get("model_usage")
        prices = [entry.get("total_cost") for entry in (usage or {}).values()]
        values = [None if raw is None else cost_value(raw, rounded=True) for raw in prices]
        if sample.get("error_retries") or usage is None:
            return None
        if not usage and any(event.get("event") == "model" for event in sample.get("events") or ()):
            return None
        return cost_sum(values)

    def interventions(self, matchers):
        sample = self._sample

        def spans():
            yield {"metadata": lambda m: metadata_hit(sample.get("metadata"), m, exact=True)}, ()
            for event in sample.get("events") or ():
                yield {"event_name": lambda m, e=event: e.get("event") == m["equals"],
                       "attribute": lambda m, e=event: text_equals(e.get(m["key"]), m, exact=True)}, ()
        return count(matchers, spans())


def _objects(value, message: str) -> None:
    shape(all(isinstance(item, dict) for item in value), message)


def _check(sample) -> None:
    shape(isinstance(sample, dict), "a sample is not an object")
    shape(isinstance(sample.get("id"), str) or is_integer(sample.get("id")), "a sample's id is not text or a whole number")
    shape(is_integer(sample.get("epoch")), "a sample has no epoch")
    for name, kind in (("scores", dict), ("metadata", dict), ("model_usage", dict), ("events", list),
                       ("error_retries", list)):
        shape(sample.get(name) is None or isinstance(sample[name], kind), f"a sample's {name} has the wrong JSON type")
    for name in ("scores", "model_usage"):
        _objects((sample.get(name) or {}).values(), f"an entry of a sample's {name} is not an object")
    _objects(sample.get("events") or (), "an event is not an object")
    shape(all(score.get("history") is None or isinstance(score["history"], list)
              for score in (sample.get("scores") or {}).values()), "a score's history is not an array")


def started(values: list) -> list:
    return [values[0]["eval"].get("created")]


def parse(values: list, lock: dict) -> Model:
    log = values[0][0]
    kind(isinstance(log, dict) and is_integer(log.get("version")), "an Inspect AI log is one JSON object with a version")
    if log["version"] != 2:
        fail("import_unknown_version", "this Inspect AI log is not format version 2. Convert it with a current Inspect: "
             f"{_CONVERT} LOG")
    spec, samples = log.get("eval"), log.get("samples")
    kind(isinstance(spec, dict) and isinstance(log.get("status"), str), "the log has no eval section or no status")
    # An eval that broke before its first sample has none either.
    shape(samples is not None, "this log holds no samples. Run the eval again without --no-log-samples", lasting=log["status"] == "success")
    shape(isinstance(samples, list), "the log's samples are not an array")
    for sample in samples:
        _check(sample)
    config = spec.get("config")
    epochs = config.get("epochs") if isinstance(config, dict) else None
    kind(not (is_number(epochs) and epochs != 1) and all(sample["epoch"] == 1 for sample in samples),
         "this log holds more than one epoch. One attempt is one epoch: run inspect eval TASK --epochs 1 --log-format "
         "json once for each attempt (tallylock run --repeat N)")
    strings = [text for sample in samples for text in (sample["id"], *(sample.get("scores") or ()))]
    model = Model([_Row(sample) for sample in samples],
                  len(samples) + sum(len(sample.get("events") or ()) for sample in samples), strings,
                  known_keys=frozenset(_KNOWN))
    if log["status"] == "started":
        model.value_errors.append("this log's status is started: the eval is still running, or it was killed. Wait for "
                                  "it to end, or run it again")
    packages, dataset = spec.get("packages"), spec.get("dataset")
    declare(model, "tool_version", packages.get("inspect_ai") if isinstance(packages, dict) else None)
    declare(model, "run_ref", spec.get("eval_id"))
    declare(model, "dataset_ref", dataset.get("name") if isinstance(dataset, dict) else None)
    return model


def advice(model: Model) -> list[str]:
    return []
