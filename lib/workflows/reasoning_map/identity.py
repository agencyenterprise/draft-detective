"""Keep references stable across corrections and the final review."""

from collections import defaultdict

from lib.agents.reasoning_map.anchors import normalize
from lib.agents.reasoning_map.schema import MapItem, ReasoningMap
from lib.workflows.models import WorkflowAbortedError


def _groups(items: list[MapItem]) -> dict[tuple[str, str], set[str]]:
    groups: dict[tuple[str, str], set[str]] = defaultdict(set)
    for item in items:
        groups[("text", item.text)].add(item.id)
        if anchor := getattr(item, "anchor", None):
            # Several facts can share a table title or one sentence.
            groups[("anchor", normalize(anchor).text)].add(item.id)
    return groups


def verify_ids(prior: ReasoningMap, revised: ReasoningMap) -> None:
    """A split needs fresh IDs. An existing item can move onto a shared
    anchor if it retains its text, or share text if it retains its anchor."""
    revised_layers = revised.layers()
    for prefix, items in prior.layers().items():
        previous = _groups(items)
        current = _groups(revised_layers[prefix])
        # Only IDs that lost both their text and anchor could be recycled.
        unmatched = {item.id for item in items}
        for key, before in previous.items():
            unmatched.difference_update(before & current.get(key, set()))
        for key, before in previous.items():
            after = current.get(key, set())
            if after <= before or (before <= after and after.isdisjoint(unmatched)):
                continue
            raise WorkflowAbortedError(
                "A revision renumbered existing items. Preserve "
                + ", ".join(sorted(before))
                + " for the same source. Use fresh IDs for additional parts."
            )
