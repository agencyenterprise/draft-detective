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
    """A surviving group keeps its IDs. Deletions can remove any subset.
    A split keeps the original ID and gives additional parts fresh IDs.
    """
    revised_layers = revised.layers()
    for prefix, items in prior.layers().items():
        old_ids = {item.id for item in items}
        current = _groups(revised_layers[prefix])
        for key, before in _groups(items).items():
            after = current.get(key, set())
            if after <= before or (before <= after and not (after - before) & old_ids):
                continue
            raise WorkflowAbortedError(
                "A revision renumbered existing items. Preserve "
                + ", ".join(sorted(before))
                + " for the same source. Use fresh IDs for additional parts."
            )
