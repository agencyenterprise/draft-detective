"""``reasoning-map.md``, the readable map, rendered from ``reasoning-map.json``.

The user, the map's checkers and every later step read this file, in the format
``steps/reasoning-map.md`` shows, so nothing downstream changes with the JSON. What
an item supports is computed here from what rests on it.
"""

from collections import defaultdict

from lib.agents.reasoning_map.schema import AnchoredItem, Claim, MapItem, ReasoningMap

INTRO = "How the report reasons, from its data up to its recommendations."


def render_map(m: ReasoningMap) -> str:
    supports = _supports(m)
    parts = ["# Reasoning map", INTRO]
    if m.notes.strip():
        parts.append(m.notes.strip())
    if m.audience.strip():
        parts += ["## Audience", m.audience.strip()]
    sections: list[tuple[str, list[MapItem]]] = [
        ("Data", list(m.data)),
        ("Facts", list(m.facts)),
        ("Claims", list(m.claims)),
        ("Recommendations", list(m.recommendations)),
    ]
    for title, layer in sections:
        if layer:
            parts += [f"## {title}", "\n".join(_line(i, supports) for i in layer)]
    return "\n\n".join(parts) + "\n"


def _supports(m: ReasoningMap) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    for f in m.facts:
        for d in f.derived.data if f.derived else []:
            out[d].append(f.id)
    for item in [*m.claims, *m.recommendations]:
        for target in item.rests_on:
            out[target].append(item.id)
    return out


def _line(item: MapItem, supports: dict[str, list[str]]) -> str:
    links = []
    if isinstance(item, Claim):
        if item.rests_on:
            links.append(f"Rests on {', '.join(item.rests_on)}.")
        b = item.because
        basis = f"stated, {b.where}" if b.basis == "stated" and b.where else b.basis
        links.append(f"Because: {_sentence(b.reason, end=False)} ({basis}).")
    derived = getattr(item, "derived", None)
    cited = getattr(item, "cited", None)
    if derived:
        links.append(
            f"Derived: {_sentence(derived.method, end=False)} over {', '.join(derived.data)}."
        )
    elif cited:
        links.append(f"Cited: {_sentence(cited, end=False)}.")
    if supports.get(item.id):
        links.append(f"Supports {', '.join(supports[item.id])}.")
    return f"- **{item.id}{_where(item)}.** {_sentence(item.text)} {' '.join(links)}".rstrip()


def _where(item: MapItem) -> str:
    # An asterisk inside the bold label would end it early for the page's parser.
    place = (
        [" ".join(item.section.replace("*", "").split())]
        if isinstance(item, AnchoredItem)
        else []
    )
    if item.lines:
        span = (
            item.lines.start
            if item.lines.start == item.lines.end
            else f"{item.lines.start}–{item.lines.end}"
        )
        place.append(f"line{'s' if item.lines.start != item.lines.end else ''} {span}")
    return f" ({'; '.join(place)})" if place else ""


def _sentence(text: str, end: bool = True) -> str:
    """One line of text; with ``end``, closed by punctuation so the links that follow
    it read as separate sentences, and the page can tell them apart."""

    text = " ".join(text.split())
    if not end:
        return text.rstrip(".")
    return text if text.endswith((".", "?", "!", '"', "”", ")")) else text + "."
