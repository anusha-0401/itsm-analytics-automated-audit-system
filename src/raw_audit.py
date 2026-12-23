"""Evidence checks for the Raw export, independent of the demo catalogue."""

from dataclasses import dataclass
from io import BytesIO

import numpy as np
import openpyxl
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill

from .core import FAIL, MET, NA, REVIEW, RULE

EXTRA = [
    "Resolution Note",
    "Item",
    "Priority",
    "Impact",
    "Urgency",
    "Agent interactions",
    "Customer interactions",
]
GUIDE = {
    "Note present": "Record the resolution in the ticket.",
    "Note detail": "Check the fix and outcome. Replace generic text with case-specific evidence.",
    "Resolution SLA": "Check escalation timing and dependency delays.",
    "Type valid": "Confirm incident or service request against the intake.",
    "Category filled": "Select the service category.",
    "Response SLA": "Check the initial response and source SLA status.",
    "Interaction log": "Check the conversation history and document user contact.",
    "Subcategory & item": "Check the item against the subcategory and service catalogue.",
    "Priority inputs": "Check priority, impact and urgency against the client matrix.",
}


@dataclass
class Audit:
    tickets: pd.DataFrame
    rules: pd.DataFrame
    agents: pd.DataFrame
    score: float
    coverage: float


def evaluate(d: pd.DataFrame) -> Audit:
    if d.empty:
        raise ValueError("No resolved tickets to audit")
    d = d.reset_index(drop=True)
    checks = pd.DataFrame(index=d.index)
    reasons = {}

    def field(k):
        return (
            d.get(k, pd.Series("", index=d.index))
            .fillna("")
            .astype(str)
            .str.strip()
            .str.lower()
        )

    def record(name, value, reason):
        checks[name] = value
        if isinstance(reason, str):
            reason = pd.Series(reason, index=d.index)
        reasons[name] = pd.Series(reason, index=d.index).where(
            checks[name].isin([FAIL, REVIEW]), ""
        )

    def required(keys):
        if not set(keys) <= set(d):
            return np.repeat(REVIEW, len(d))
        return np.where(
            pd.concat(
                [
                    field(k).isin(["", "-", "none", "n/a", "not specified"])
                    for k in keys
                ],
                axis=1,
            ).any(axis=1),
            FAIL,
            MET,
        )

    note = (
        field("Resolution Note")
        .str.replace(r"<[^>]*>", " ", regex=True)
        .str.replace(r"\W+", " ", regex=True)
        .str.strip()
    )
    missing = note.eq("")
    weak = note.isin(RULE["weak"]) | note.str.split().str.len().lt(
        RULE["minimum_words"]
    )
    repeated = note.duplicated(keep=False)
    evidence = note.str.contains(
        r"\b(?:confirmed|verified|tested|validated|working|successful|resolved|restored|completed|fixed)\b"
    )
    uncertain = note.str.contains(
        r"\b(?:not|never|still)\s+(?:yet\s+)?(?:verified|tested|working|fixed|resolved|completed|restored|confirmed)|\b(?:unresolved|awaiting confirmation|pending confirmation)\b"
    )
    evidence &= ~uncertain
    record(
        "Note present",
        np.where(missing, FAIL, MET) if "Resolution Note" in d else REVIEW,
        "Missing resolution note or field",
    )
    record(
        "Note detail",
        np.select(
            [missing, uncertain, weak, repeated, ~evidence],
            [NA, REVIEW, FAIL, REVIEW, REVIEW],
            MET,
        ),
        np.select(
            [uncertain, weak, repeated],
            [
                "Check unresolved or uncertain outcome",
                "Generic or short note",
                "Identical note on multiple tickets",
            ],
            "Confirm outcome evidence",
        ),
    )
    for col, label in [
        ("Resolution Status", "Resolution SLA"),
        ("First Response Status", "Response SLA"),
    ]:
        s = field(col)
        record(
            label,
            s.map(
                {
                    "within sla": MET,
                    "sla violated": FAIL,
                    "": NA,
                    "n/a": NA,
                    "not applicable": NA,
                }
            ).fillna(REVIEW),
            np.where(
                s.eq("sla violated"), "Target missed", "Unrecognized SLA decision"
            ),
        )
    record(
        "Type valid",
        np.select(
            [field("Type").eq(""), field("Type").isin(["incident", "service request"])],
            [FAIL, MET],
            REVIEW,
        ),
        "Missing or unfamiliar type",
    )
    record("Category filled", required(["Category"]), "Missing category")
    record(
        "Subcategory & item",
        required(["Sub-Category", "Item"]),
        "Missing subcategory or item",
    )
    priority = ["Priority", "Impact", "Urgency"]
    valid = pd.concat(
        [
            field(k).isin(["low", "medium", "high", "urgent", "critical"])
            for k in priority
        ],
        axis=1,
    ).all(axis=1)
    record(
        "Priority inputs",
        np.where(valid, MET, np.where(required(priority) == FAIL, FAIL, REVIEW)),
        "Missing or unfamiliar priority inputs",
    )
    interaction = pd.to_numeric(field("Agent interactions"), errors="coerce")
    record(
        "Interaction log",
        np.where(interaction.gt(0), MET, REVIEW),
        "No recorded agent interaction",
    )
    # A frequent historical association signals a review candidate, never a confirmed error.
    for parent, child, rule in [
        ("Item", "Sub-Category", "Subcategory & item"),
        ("Sub-Category", "Category", "Category filled"),
    ]:
        x, y = field(parent), field(child)
        counts = pd.crosstab(x, y)
        if counts.empty:
            continue
        strong = (counts.sum(axis=1) >= 20) & (
            counts.max(axis=1) >= counts.sum(axis=1) * 0.95
        )
        typical = x.map(counts[strong].idxmax(axis=1))
        flag = x.ne("") & typical.notna() & y.ne(typical) & checks[rule].eq(MET)
        checks.loc[flag, rule] = REVIEW
        reasons[rule].loc[flag] = "Unusual catalogue pairing"
    checks = checks[list(GUIDE)]
    passed = checks.eq(MET)
    decided = checks.isin([MET, FAIL])
    applicable = checks.ne(NA)

    def fraction(a, b):
        return a.div(b.replace(0, np.nan))

    ticket = d[["Ticket Id", "Agent", "Type"]].copy()
    ticket["Score"] = fraction(passed.sum(axis=1), decided.sum(axis=1))
    ticket["Coverage"] = fraction(decided.sum(axis=1), applicable.sum(axis=1))
    ticket["Failures"] = checks.eq(FAIL).sum(axis=1)
    ticket["Review flags"] = checks.eq(REVIEW).sum(axis=1)
    ticket["Findings"] = pd.DataFrame(reasons).apply(
        lambda row: " | ".join(x for x in row if x), axis=1
    )
    ticket = ticket.join(checks)
    rules = (
        pd.DataFrame(
            {
                "Met": passed.sum(),
                "Failed": checks.eq(FAIL).sum(),
                "Review": checks.eq(REVIEW).sum(),
                "N/A": checks.eq(NA).sum(),
                "Score": fraction(passed.sum(), decided.sum()),
                "Action": pd.Series(GUIDE),
            }
        )
        .rename_axis("Check")
        .reset_index()
    )
    agg = (
        pd.DataFrame(
            {
                "Met": passed.sum(axis=1),
                "Decided": decided.sum(axis=1),
                "Applicable": applicable.sum(axis=1),
                "Tickets": 1,
            }
        )
        .groupby(ticket.Agent.replace("", "Unassigned"))
        .sum()
        .sort_values("Tickets", ascending=False)
    )
    agg["Score"] = fraction(agg.Met, agg.Decided)
    agg["Coverage"] = fraction(agg.Decided, agg.Applicable)

    def rate(a, b):
        return a / b if b else np.nan

    return Audit(
        ticket,
        rules,
        agg.reset_index(),
        rate(passed.values.sum(), decided.values.sum()),
        rate(decided.values.sum(), applicable.values.sum()),
    )


def workbook(result: Audit) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    t = result.tickets
    for name, data in [
        ("Checks", result.rules),
        ("Agents", result.agents),
        ("Exceptions", t[(t.Failures + t["Review flags"]) > 0]),
        ("Tickets", t),
    ]:
        ws = wb.create_sheet(name)
        ws.append(list(data.columns))
        for row in data.itertuples(index=False, name=None):
            ws.append([None if pd.isna(v) else v for v in row])
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions
        for col in ws.columns:
            title = col[0].value
            ws.column_dimensions[col[0].column_letter].width = (
                68
                if title in ("Findings", "Action")
                else 30
                if title in ("Agent", "Check")
                else 24
            )
            for cell in col:
                if cell.data_type == "f":
                    cell.data_type = "s"
                if cell.row == 1:
                    cell.fill = PatternFill("solid", fgColor="163759")
                    cell.font = Font(color="FFFFFF", bold=True)
                elif title in ("Score", "Coverage"):
                    cell.number_format = "0.0%"
                elif title in ("Findings", "Action"):
                    cell.alignment = Alignment(wrap_text=True)
                    ws.row_dimensions[cell.row].height = 30 + 15 * (
                        len(str(cell.value)) // 60
                    )
                elif cell.value in (FAIL, REVIEW):
                    cell.fill = PatternFill(
                        "solid", fgColor="FFD8CC" if cell.value == FAIL else "FFF0BE"
                    )
    out = BytesIO()
    wb.save(out)
    return out.getvalue()
