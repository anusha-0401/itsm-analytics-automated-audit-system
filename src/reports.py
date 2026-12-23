from io import BytesIO
from xml.sax.saxutils import escape

import pandas as pd
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .analysis import ageing, findings, insights, pareto, repeats, scores, trend
from .core import metrics, scope


def tables(d, a, start, end, prior, cycle, actions):
    c, r, b = scope(d, start, end)
    now, prev = metrics(d, start, end), metrics(d, *prior)
    if prior[0] == prior[1]:
        prev = now * float("nan")
    flow = trend(d, start, end, cycle)
    group = {
        k.title(): scores(d, start, end, k) for k in ["site", "workgroup", "technician"]
    }
    return {
        "Executive brief": pd.DataFrame({"Observation": insights(now, prev, a, c)}),
        "KPI scorecard": pd.DataFrame(
            {"Current": now, "Prior": prev, "Change": now - prev}
        )
        .rename_axis("Measure")
        .reset_index(),
        "Flow": flow[["From", "Created", "Resolved", "Open"]],
        "SLA": flow[["From", "Response SLA %", "Resolution SLA %"]],
        **group,
        "Audit": findings(a),
        "Ageing": ageing(b, end)
        .bucket.value_counts(sort=False)
        .rename_axis("Age")
        .reset_index(name="Open"),
        "Repeat incidents": repeats(c),
        "Recorded causes": pareto(c.root_cause),
        "Action plan": actions,
    }


def excel(tables, title):
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for name, t in tables.items():
            t.to_excel(writer, sheet_name=name, index=False, startrow=2)
            ws = writer.sheets[name]
            ws["A1"] = title + "  |  " + name
            ws["A1"].font = Font(size=14, bold=True, color="153766")
            ws.row_dimensions[1].height = 26
            ws.freeze_panes = "B4"
            ws.auto_filter.ref = f"A3:{get_column_letter(len(t.columns))}{len(t) + 3}"
            ws.sheet_view.showGridLines = False
            for col in ws.columns:
                width = max([len(str(cell.value)) for cell in col[2:]] + [14])
                ws.column_dimensions[col[0].column_letter].width = min(
                    110 if len(t.columns) == 1 else 56, width + 4
                )
                for cell in col[2:]:
                    if cell.data_type == "f":
                        cell.data_type = "s"
                    cell.alignment = Alignment(vertical="center", wrap_text=True)
                    if cell.row == 3:
                        cell.font = Font(color="FFFFFF", bold=True)
                        cell.fill = PatternFill("solid", fgColor="154687")
                    elif cell.row % 2 == 0:
                        cell.fill = PatternFill("solid", fgColor="EDF5FF")
                    if isinstance(cell.value, float):
                        cell.number_format = "0.00"
            for i in range(3, len(t) + 4):
                ws.row_dimensions[i].height = 38
            if name in ["Flow", "SLA"] and len(t):
                chart = BarChart()
                chart.title = name + " by period"
                chart.add_data(
                    Reference(ws, min_row=3, max_row=len(t) + 3, min_col=2, max_col=3),
                    titles_from_data=True,
                )
                chart.set_categories(
                    Reference(ws, min_row=4, max_row=len(t) + 3, min_col=1)
                )
                ws.add_chart(chart, "F4")
                if name == "SLA":
                    ws.conditional_formatting.add(
                        "B4:C" + str(len(t) + 3),
                        ColorScaleRule(
                            start_type="num",
                            start_value=75,
                            start_color="FFBBBB",
                            end_type="num",
                            end_value=100,
                            end_color="9DE5CB",
                        ),
                    )
    return buf.getvalue()


def pdf(tables, title):
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=42,
        rightMargin=42,
        topMargin=66,
        bottomMargin=38,
    )
    styles = getSampleStyleSheet()
    small = ParagraphStyle(
        "cell", fontSize=8, leading=10, textColor=colors.HexColor("#152f52")
    )

    def header(canvas, doc):
        canvas.setFillColorRGB(0.05, 0.15, 0.29)
        canvas.rect(0, 548, 842, 48, fill=1, stroke=0)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 13)
        canvas.drawString(42, 566, "SERVICE OPERATIONS   /   Monthly performance")
        canvas.setFont("Helvetica", 10)
        canvas.drawRightString(798, 566, title[:68])
        canvas.setFillColor(colors.grey)
        canvas.drawString(42, 18, "IST    /    Dashes indicate unavailable measures")
        canvas.drawRightString(798, 18, "Page " + str(doc.page))

    story = []
    for name, t in tables.items():
        if name in ["Flow", "Site", "Audit", "Repeat incidents", "Action plan"]:
            story.append(PageBreak())
        story.append(Paragraph(name, styles["Heading2"]))
        if t.empty:
            story.append(Paragraph("No matching records.", small))
            continue
        if name in ["Flow", "SLA"]:
            p = Drawing(740, 100)
            t = t.tail(12)
            scale = 65 / max(1, t.iloc[:, 1:3].max().max())
            for i, (label, x, y, *_) in enumerate(t.values):
                for j, val in enumerate([x, y]):
                    if pd.notna(val):
                        p.add(
                            Rect(
                                12 + i * 60 + j * 17,
                                16,
                                15,
                                val * scale,
                                strokeColor=None,
                                fillColor=colors.HexColor(["#2367DE", "#00A689"][j]),
                            )
                        )
                p.add(String(10 + i * 60, 3, label[2:], fontSize=8))
            p.add(
                String(
                    10,
                    86,
                    f"Blue: {t.columns[1]}     Green: {t.columns[2]}    |    Last 12 periods",
                    fontSize=9,
                )
            )
            story.append(p)
        if name in ["Site", "Workgroup", "Technician"]:
            t = t.iloc[:, [0, 1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12]]

        def cell(v):
            return Paragraph(
                escape(
                    "-"
                    if pd.isna(v)
                    else f"{v:.2f}"
                    if isinstance(v, float)
                    else str(v)
                ),
                small,
            )

        weights = [
            4
            if k in ["Issue", "Recommendation", "Action", "corrective", "preventive"]
            else 2
            if i == 0
            else 1
            for i, k in enumerate(t.columns)
        ]
        table = Table(
            [[cell(k) for k in t.columns]]
            + [[cell(x) for x in row] for row in t.itertuples(index=False, name=None)],
            colWidths=[740 * w / sum(weights) for w in weights],
            repeatRows=1,
            splitInRow=1,
        )
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#BCD9FA")),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#EEF5FC")],
                    ),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.extend([table, Spacer(1, 8)])
    doc.build(story, onFirstPage=header, onLaterPages=header)
    return buf.getvalue()
