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


def _verify_layer(items: list[MapItem], revised: list[MapItem]) -> None:
    previous, current = _groups(items), _groups(revised)
    old_ids = {item.id for item in items}
    # Identify moves across the whole layer before checking any one group.
    matched: set[str] = set()
    for key, before in previous.items():
        matched.update(before & current.get(key, set()))

    for key, before in previous.items():
        after = current.get(key, set())
        if after <= before:
            continue  # unchanged or deleted, including removal of duplicates
        # An intact assertion must keep an original ID even if two items
        # share an anchor. Otherwise a swap of their IDs would go unnoticed.
        displaced = key[0] == "pair" and before.isdisjoint(after)
        recycled = not (after & old_ids) <= matched
        renumbered = not after <= old_ids and before.isdisjoint(matched)
        if displaced or recycled or renumbered:
            raise WorkflowAbortedError(
                "A revision renumbered existing items. Preserve "
                + ", ".join(sorted(before))
                + " for the same source. Use fresh IDs for additional parts."
            )


def verify_ids(prior: ReasoningMap, revised: ReasoningMap) -> None:
    """Allow moves supported by unchanged text or source, and splits with fresh IDs."""
    revised_layers = revised.layers()
    for prefix, items in prior.layers().items():
        _verify_layer(items, revised_layers[prefix])
