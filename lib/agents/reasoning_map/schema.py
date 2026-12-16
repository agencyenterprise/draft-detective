"""The reasoning map's type: what a mapper writes to ``reasoning-map.json``.

A map reconstructs how a report reasons, in four layers: data, the facts drawn from
them or cited, the claims argued from the facts, and the recommendations argued from
the claims (``skills/live-reports/steps/reasoning-map.md``). Each claim, fact and
recommendation carries an ``anchor``: the report's own words it comes from, copied
verbatim, so code can find where it sits in the report. Where an item sits
(``lines``) is computed by code, never taken from the model, and what an item
supports is the reverse of what rests on it, so the map doesn't state it twice.
"""

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

Basis = Literal["stated", "inferred", "not explicit"]
Kind = Literal["quote", "table", "figure"]

# A table's or figure's number as its title opens: "Table 2", "Figure A.1", "Exhibit 3".
_LABEL = re.compile(r"\W*((?:Table|Figure|Exhibit|Chart)\s+[A-Z]?[\d.]*\d[a-z]?)", re.I)


def title_label(title: str) -> str | None:
    """The number a table's or figure's title opens with ("Table 2"), if it has one."""

    found = _LABEL.match(title)
    return found.group(1) if found else None


class _Strict(BaseModel):
    # A misspelled field is an error the mapper hears about, not a silent drop.
    model_config = ConfigDict(extra="forbid")


class Because(_Strict):
    """Why a claim or recommendation follows from what it rests on."""

    reason: str = Field(min_length=1)
    basis: Basis
    where: str | None = Field(
        default=None, description="Where the report states the reason, when stated."
    )


class Derived(_Strict):
    """A fact the authors inferred: by what method, over which data."""

    method: str = Field(min_length=1)
    data: list[str] = Field(min_length=1)


class Lines(_Strict):
    """Where an anchor sits in the report, 1-indexed and inclusive."""

    start: int
    end: int


class MapItem(_Strict):
    id: str
    text: str = Field(
        min_length=1, description="The report's sentence, edits in brackets."
    )
    lines: Lines | None = Field(default=None, description="Computed by code.")
    # Where the anchor starts in the report, to order items that share a line.
    _offset: int | None = PrivateAttr(default=None)

    def set_offset(self, offset: int) -> None:
        self._offset = offset

    @property
    def offset(self) -> int | None:
        return self._offset


class AnchoredItem(MapItem):
    section: str = Field(min_length=1, description="The heading the sentence is under.")
    anchor: str = Field(
        min_length=1,
        description=(
            "The report's words this item comes from, copied verbatim: the sentence "
            "(or consecutive sentences), or a table's or figure's title."
        ),
    )


class DataSource(MapItem):
    """A dataset or series derived facts come from; anchored when the report names
    it in a sentence worth pointing to."""

    anchor: str | None = None


class Fact(AnchoredItem):
    """Evidence a claim rests on: a sentence the report states (``quote``), or a
    sentence of the mapper's own reporting a table's or figure's figures, anchored to
    its title and named by its ``label``."""

    kind: Kind = "quote"
    label: str | None = Field(
        default=None,
        description=(
            'The table or figure the fact reports, as the report numbers it ("Table 2", '
            '"Figure 1"): set for a table or figure fact whose title is numbered.'
        ),
    )
    derived: Derived | None = None
    cited: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _from_table(cls, data: Any) -> Any:
        """Maps written before ``kind`` marked a table's or figure's fact with
        ``from_table``: read it as that kind, labelled by its title's opening words."""

        if not isinstance(data, dict) or "from_table" not in data:
            return data
        data = dict(data)
        if data.pop("from_table") and "kind" not in data:
            label = title_label(str(data.get("anchor") or ""))
            data["kind"] = "figure" if label and label[0] in "Ff" else "table"
            data.setdefault("label", label)
        return data


class Claim(AnchoredItem):
    # Empty for a conclusion the report states without evidence: the "because"
    # then says so (not explicit), and the map's checks judge it.
    rests_on: list[str] = []
    because: Because


class Recommendation(Claim):
    pass


class ReasoningMap(_Strict):
    report: str = Field(description="The report's path, as attached.")
    audience: str = ""
    notes: str = Field(default="", description="Scope and reading notes, if any.")
    data: list[DataSource] = []
    facts: list[Fact] = []
    claims: list[Claim] = []
    recommendations: list[Recommendation] = []

    def layers(self) -> dict[str, list[MapItem]]:
        """Each layer by its id prefix, from the bottom up."""

        return {
            "D": list(self.data),
            "F": list(self.facts),
            "C": list(self.claims),
            "R": list(self.recommendations),
        }

    def items(self) -> list[MapItem]:
        return [item for layer in self.layers().values() for item in layer]
