"""The Markdown tables of reports/calibration.md (ticket #120; spec #108's outline,
sections 1, 3 and 5–8; D107).

The bundle fixture holds results as the calibration calls return them (synthetic
Paranal, La Silla and Tolar data; provenance removed); the expected Markdown was
rendered once from it and read through by hand.
"""

from __future__ import annotations

import json
from pathlib import Path

from astroseeing.calibration.report import gated_table, report_tables, summary_section

FIXTURES = Path(__file__).parent / "fixtures" / "calibration"


def bundle() -> dict:
    return json.loads((FIXTURES / "report_bundle.json").read_text())


def test_the_report_tables_render_from_a_results_fixture_as_saved():
    expected = (FIXTURES / "report_expected.md").read_text()
    assert report_tables(bundle()) == expected


def test_every_table_row_has_as_many_cells_as_its_header():
    for line_block in report_tables(bundle()).split("\n\n"):
        lines = [x for x in line_block.splitlines() if x.startswith("|")]
        if not lines:
            continue
        widths = {x.replace("\\|", "").count("|") for x in lines}
        assert len(widths) == 1, line_block


def test_a_fallback_result_says_provisional_and_why():
    b = bundle()
    gate = b["held_out"]["models"]["osborn_sarazin"]["gate"]
    gate["checks"] = gate["checks"][:1] + gate["checks"][3:5]
    gate.update(plan="no_tmt", provisional=True, passed=True)
    text = summary_section(b["held_out"])
    assert "**Osborn–Sarazin: pass** (3 of 3 checks pass; all 3 must)." in text
    assert "**Provisional:**" in text and "untested" in text


def test_an_interval_that_crosses_the_limit_is_said_in_the_table():
    gate = {
        "checks": [
            {
                "site": "paranal",
                "kind": "total",
                "limit": 0.15,
                "nights": 40,
                "bias": 0.12,
                "interval": [0.08, 0.17],
                "passed": True,
                "crosses_limit": True,
                "status": "judged",
            }
        ]
    }
    row = gated_table(gate).splitlines()[-1]
    assert row == (
        "| total seeing, paranal | 40 | +0.120 | +0.080 to +0.170 | 0.15 | pass | "
        "interval crosses the limit |"
    )
