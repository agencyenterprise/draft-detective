"""Ids in the report's order: R1 is the report's first recommendation, F1 its first fact.

Two mappings of the same report then give the same item the same id far more often,
which is what the user and the stability checks compare by. Each layer is sorted by
where its items' anchors sit in the report; a data source without an anchor sits
where the first fact derived from it does. Items with no place keep their order,
after the placed ones. Every link is rewritten to the new ids.
"""

import re

from lib.agents.reasoning_map.schema import MapItem, ReasoningMap

_UNPLACED = 10**12
_ID = re.compile(r"\b[RCFD][0-9]+\b")


def in_report_order(m: ReasoningMap) -> ReasoningMap:
    """A copy of the map with each layer renumbered by position; ``lines`` must be
    filled in (``check_map`` does)."""

    first_use = {
        d: _position(f)
        for f in sorted(m.facts, key=_position, reverse=True)
        for d in (f.derived.data if f.derived else [])
    }
    renamed: dict[str, str] = {}
    layers = {}
    for prefix, layer in m.layers().items():
        places = [_position(item) for item in layer]
        if prefix == "D":
            places = [
                first_use.get(item.id, _UNPLACED) if place == _UNPLACED else place
                for item, place in zip(layer, places, strict=True)
            ]
        order = sorted(range(len(layer)), key=lambda i: (places[i], i))
        ordered = [layer[i] for i in order]
        for n, item in enumerate(ordered, start=1):
            renamed[item.id] = f"{prefix}{n}"
        layers[prefix] = ordered
    return _relabeled(m, layers, renamed)


def _position(item: MapItem) -> int:
    """Where the item's anchor starts in the report, by character: items that share
    a line (a paragraph, a table row) are ordered too."""

    return item.offset if item.offset is not None else _UNPLACED


def _relabeled(
    m: ReasoningMap, layers: dict[str, list[MapItem]], renamed: dict[str, str]
) -> ReasoningMap:
    def new(ids: list[str]) -> list[str]:
        return [renamed.get(i, i) for i in ids]

    def retagged(text: str | None) -> str | None:
        """Ids the mapper wrote in prose ("F2 and F3 show…"), renamed with the rest;
        the report's own words (text, anchor, where, cited, method) are left as
        they are."""

        if not text:
            return text
        return _ID.sub(lambda hit: renamed.get(hit.group(0), hit.group(0)), text)

    def copy(item: MapItem) -> dict:
        data = item.model_dump()
        data["id"] = renamed[item.id]
        if "rests_on" in data:
            data["rests_on"] = new(data["rests_on"])
        if data.get("derived"):
            data["derived"]["data"] = new(data["derived"]["data"])
        # Only the mapper's own reasoning is retagged: "where", "cited" and the
        # method quote the report's references ("Appendix Table C2"), which a
        # map id's spelling can match by chance.
        if data.get("because"):
            data["because"]["reason"] = retagged(data["because"]["reason"])
        return data

    dumped = m.model_dump()
    dumped["notes"], dumped["audience"] = retagged(m.notes), retagged(m.audience)
    for prefix, name in (
        ("D", "data"),
        ("F", "facts"),
        ("C", "claims"),
        ("R", "recommendations"),
    ):
        dumped[name] = [copy(i) for i in layers[prefix]]
    return ReasoningMap.model_validate(dumped)
