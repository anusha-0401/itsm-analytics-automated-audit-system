from io import BytesIO

import openpyxl
import pandas as pd

from src.core import FAIL, MET, NA, REVIEW
from src.raw_audit import evaluate, workbook


def sample(notes):
    return pd.DataFrame(
        {
            "Ticket Id": range(len(notes)),
            "Agent": "A",
            "Resolution Note": notes,
            "Type": "Incident",
            "Category": "Support",
            "Item": "Laptop",
            "Sub-Category": "Devices",
            "Agent interactions": "1",
            "Priority": "Low",
            "Urgency": "Medium",
            "Impact": "Low",
            "First Response Status": "Within SLA",
            "Resolution Status": "Within SLA",
        }
    )


def test_notes():
    text = "Installed the updated drivers and verified network connectivity"
    a = evaluate(
        sample(
            [
                "",
                "Done",
                text,
                text,
                "The user has confirmed that this is not resolved",
                "Installed patch and verified connectivity with the requester",
            ]
        )
    )
    assert list(a.tickets["Note detail"]) == [NA, FAIL, REVIEW, REVIEW, REVIEW, MET]
    assert a.tickets.iloc[0]["Note present"] == FAIL


def test_denominators():
    d = sample(
        ["Completed installation and tested network connectivity with requester"]
    )
    d["First Response Status"] = ""
    d["Resolution Status"] = "SLA Violated"
    d["Agent interactions"] = 0
    a = evaluate(d)
    assert a.score == 6 / 7 and a.coverage == 7 / 8
    assert a.tickets.iloc[0]["Interaction log"] == REVIEW
    assert a.tickets.iloc[0]["Response SLA"] == NA
    assert a.agents.Tickets.sum() == 1


def test_catalogue_review():
    d = sample(["OK"] * 21)
    d.loc[1, "Sub-Category"] = "Unknown"
    a = evaluate(d)
    assert a.tickets.loc[1, "Subcategory & item"] == REVIEW
    assert a.tickets.loc[1, "Failures"] == 1


def test_export():
    d = sample(["Done"])
    d["Agent"] = "=1+1"
    a = evaluate(d.drop(columns=["Priority"]))
    assert a.tickets.loc[0, "Priority inputs"] == REVIEW
    wb = openpyxl.load_workbook(BytesIO(workbook(a)))
    assert wb["Exceptions"].max_row == 2
    assert wb["Tickets"]["B2"].data_type == "s"
