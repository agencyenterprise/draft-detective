"""A small report and a sound map of it, for the reasoning map's tests."""

import copy
import json
from typing import Any

REPORT_PATH = "/attachments/report.md"

REPORT = """# Housing Report

## Methods

We surveyed 2,000 renters in 2024 using the national panel.

## Findings

In the 2024 survey, 38 percent of renters spent more than 30 percent of
their income on rent. Rents rose faster than wages in every region we stud-
ied.

## Conclusions

Housing has become unaffordable for most renters.

## Recommendations

States should expand rental assistance.
"""

MAP: dict[str, Any] = {
    "report": REPORT_PATH,
    "audience": "State housing officials.",
    "data": [{"id": "D1", "text": "The 2024 national renter panel survey."}],
    "facts": [
        # Listed out of report order on purpose: F1 comes later in the report.
        {
            "id": "F1",
            "section": "Findings",
            "text": "Rents rose faster than wages in every region [the authors] studied.",
            "anchor": "Rents rose faster than wages in every region we studied.",
            "derived": {"method": "comparison of rent and wage growth", "data": ["D1"]},
        },
        {
            "id": "F2",
            "section": "Findings",
            "text": "In the 2024 survey, 38 percent of renters spent more than 30 percent of their income on rent.",
            "anchor": "In the 2024 survey, 38 percent of renters spent more than 30 percent of their income on rent.",
            "derived": {"method": "survey tabulation", "data": ["D1"]},
        },
    ],
    "claims": [
        {
            "id": "C1",
            "section": "Conclusions",
            "text": "Housing has become unaffordable for most renters.",
            "anchor": "Housing has become unaffordable for most renters.",
            "rests_on": ["F1", "F2"],
            "because": {
                "reason": "a household is cost-burdened above 30 percent",
                "basis": "stated",
                "where": "Methods",
            },
        }
    ],
    "recommendations": [
        {
            "id": "R1",
            "section": "Recommendations",
            "text": "States should expand rental assistance.",
            "anchor": "States should expand rental assistance.",
            "rests_on": ["C1"],
            "because": {
                "reason": "assistance lowers the rent burden",
                "basis": "inferred",
            },
        }
    ],
}


def a_map(**changes: Any) -> dict[str, Any]:
    """A deep copy of the sound map, with top-level keys replaced."""

    return {**copy.deepcopy(MAP), **changes}


def as_json(value: dict[str, Any]) -> str:
    return json.dumps(value, indent=2)
