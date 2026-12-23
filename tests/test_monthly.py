from io import BytesIO

import pandas as pd
import pytest

from src.monthly import COLUMNS, extract, narrative, stats


def test_raw():
    row = dict.fromkeys(COLUMNS, "Example")
    row.update(
        {
            "Ticket Id": 123,
            "Created Time": "2026-09-30 23:59:00",
            "Resolved Time": "2026-10-01 01:00:00",
            "Source": "Phone",
            "First Response Status": "Within SLA",
            "Resolution Status": "SLA Violated",
            "Type": "Incident",
            "Survey Result": "1/2",
        }
    )
    f = BytesIO()
    pd.DataFrame([row, row]).to_excel(f, sheet_name="Raw", index=False)
    f.seek(0)
    d, removed = extract(f)
    assert removed == 1
    charts, r = stats(d, pd.Period("2026-10", "M"))
    assert charts[6][1]["Created"] == [0, 1, 0]
    assert charts[6][1]["Resolved"] == [0, 0, 1]
    assert charts[1][1]["SLA %"][-1] == 1
    assert charts[2][1]["SLA %"][-1] == 0
    assert narrative(d, charts, r, False)[21][6] == "50.0%"


def test_bad_raw():
    f = BytesIO()
    pd.DataFrame({"Ticket Id": [1]}).to_excel(f, sheet_name="Raw")
    f.seek(0)
    with pytest.raises(ValueError, match="Missing fields"):
        extract(f)
