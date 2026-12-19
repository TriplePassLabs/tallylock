"""Small readers shared by the profiles."""
from __future__ import annotations

from .engine import Item, fail, is_number, shape, value_text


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


def text_equals(value, matcher) -> bool:
    return value is not None and value_text(value) == matcher["equals"]


def tag_hit(tags, matcher) -> bool:
    return isinstance(tags, list) and matcher["equals"] in [tag for tag in tags if isinstance(tag, str)]


def metadata_hit(metadata, matcher) -> bool:
    return isinstance(metadata, dict) and matcher["key"] in metadata and text_equals(metadata[matcher["key"]], matcher)


__all__ = ["Item", "count", "fail", "is_number", "metadata_hit", "shape", "tag_hit", "text_equals", "value_text"]
