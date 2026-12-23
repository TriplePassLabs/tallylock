"""Small readers shared by the profiles."""
from __future__ import annotations

import json

from .engine import Item, fail, is_number, kind, shape, value_text


def count(matchers: list, spans) -> int:
    """Count items that match at least one matcher. spans yields (span_fields, events) where span_fields maps a
    matcher field to a callable(matcher) -> bool, and events is a list of event names."""
    total = 0
    for fields, events in spans:
        if any(m["field"] in fields and fields[m["field"]](m) for m in matchers):
            total += 1
        names = [m["equals"] for m in matchers if m["field"] == "event_name"]
        total += sum(1 for event in events if event in names)
    return total


def text_equals(value, matcher, *, exact: bool = False) -> bool:
    return value is not None and value_text(value, exact=exact) == matcher["equals"]


def tag_hit(tags, matcher) -> bool:
    return isinstance(tags, list) and matcher["equals"] in [tag for tag in tags if isinstance(tag, str)]


def metadata_hit(metadata, matcher, *, exact: bool = False) -> bool:
    return (isinstance(metadata, dict) and matcher["key"] in metadata
            and text_equals(metadata[matcher["key"]], matcher, exact=exact))


def is_integer(value) -> bool:
    """An integer token: no fraction part, no exponent part."""
    return isinstance(value, int) and not isinstance(value, bool)


def id_text(value) -> str:
    """A case ID given as text or as an integer token."""
    return value if isinstance(value, str) else str(value)


def declare(model, name: str, value) -> None:
    """One declared value of a 0.3 profile (1.7): absent or empty is null, anything but text is a value error."""
    if value is not None and not isinstance(value, str):
        model.value_errors.append(f"the export's {name} is not text")
    elif value:
        model.declared[name] = value


def shown(names, limit: int = 8) -> str:
    """Names from a file for a message: distinct, in byte order, escaped, clipped."""
    names = sorted(set(names), key=lambda name: name.encode("utf-8"))
    texts = [json.dumps(name if len(name) <= 60 else name[:57] + "...") for name in names[:limit]]
    return ", ".join(texts) + (f" and {len(names) - limit} more" if len(names) > limit else "") if texts else "none"


__all__ = ["Item", "count", "declare", "fail", "id_text", "is_integer", "is_number", "kind", "metadata_hit", "shape", "shown",
           "tag_hit", "text_equals", "value_text"]
