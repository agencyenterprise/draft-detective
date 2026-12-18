"""Keep references stable across corrections and the final review."""

from collections import defaultdict

from lib.agents.reasoning_map.anchors import normalize
from lib.agents.reasoning_map.schema import MapItem, ReasoningMap
from lib.workflows.models import WorkflowAbortedError

# Index wording and source separately, plus the exact pair to distinguish
# assertions that share a sentence or a table title.
type Key = tuple[str, str] | tuple[str, str, str]


def _groups(items: list[MapItem]) -> dict[Key, set[str]]:
    groups: dict[Key, set[str]] = defaultdict(set)
    for item in items:
        groups[("text", item.text)].add(item.id)
        if anchor := getattr(item, "anchor", None):
            source = normalize(anchor).text
            groups[("anchor", source)].add(item.id)
            groups[("pair", item.text, source)].add(item.id)
    return groups


def _matches(
    previous: dict[Key, set[str]], current: dict[Key, set[str]]
) -> tuple[set[str], set[str]]:
    """Match IDs across the whole layer before considering any single citation."""
    unchanged: set[str] = set()
    matched: set[str] = set()
    for key, before in previous.items():
        kept = before & current.get(key, set())
        matched.update(kept)
        if key[0] == "pair":
            unchanged.update(kept)
    return unchanged, matched


def _verify_layer(items: list[MapItem], revised: list[MapItem]) -> None:
    previous, current = _groups(items), _groups(revised)
    old_ids = {item.id for item in items}
    unchanged, matched = _matches(previous, current)
    for key, before in previous.items():
        after = current.get(key, set())
        if after <= before:
            continue  # unchanged or deleted, including removal of duplicates
        # Set unchanged siblings aside. An item can move onto their source
        # even if its wording also changes. If the original assertion itself
        # changes, a split needs fresh IDs for its additional parts.
        remaining = before - unchanged
        if not remaining:
            continue
        displaced = key[0] == "pair" and before.isdisjoint(after)
        recycled = bool((after & old_ids) - matched)
        renumbered = bool(after - old_ids) and bool(remaining - matched)
        if displaced or recycled or renumbered:
            raise WorkflowAbortedError(
                "A revision renumbered existing items. Preserve "
                + ", ".join(sorted(remaining))
                + " for the same source. Use fresh IDs for additional parts."
            )


def verify_ids(prior: ReasoningMap, revised: ReasoningMap) -> None:
    """Allow moves supported by unchanged text or source, and splits with fresh IDs."""
    revised_layers = revised.layers()
    for prefix, items in prior.layers().items():
        _verify_layer(items, revised_layers[prefix])
