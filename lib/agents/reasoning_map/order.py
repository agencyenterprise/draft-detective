"""Ids in the report's order: R1 is the report's first recommendation, F1 its first fact.

Two mappings of the same report then give the same item the same id far more often,
which is what the user and the stability checks compare by. Each layer is sorted by
where its items' anchors sit in the report; a data source without an anchor sits
where the first fact derived from it does. Items with no place keep their order,
after the placed ones. Every link is rewritten to the new ids.
"""

from lib.agents.reasoning_map.schema import MapItem, ReasoningMap

_UNPLACED = 10**9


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
    return item.lines.start if item.lines else _UNPLACED


def _relabeled(
    m: ReasoningMap, layers: dict[str, list[MapItem]], renamed: dict[str, str]
) -> ReasoningMap:
    def new(ids: list[str]) -> list[str]:
        return [renamed.get(i, i) for i in ids]

    def copy(item: MapItem) -> dict:
        data = item.model_dump()
        data["id"] = renamed[item.id]
        if "rests_on" in data:
            data["rests_on"] = new(data["rests_on"])
        if data.get("derived"):
            data["derived"]["data"] = new(data["derived"]["data"])
        return data

    dumped = m.model_dump()
    for prefix, name in (
        ("D", "data"),
        ("F", "facts"),
        ("C", "claims"),
        ("R", "recommendations"),
    ):
        dumped[name] = [copy(i) for i in layers[prefix]]
    return ReasoningMap.model_validate(dumped)
