"""Local Raw-sheet report. Source timestamps are client wall time."""

import json
from io import BytesIO
from pathlib import Path
from xml.dom import minidom
from zipfile import ZIP_DEFLATED, ZipFile

import openpyxl
import pandas as pd

from .raw_audit import EXTRA, evaluate

COLUMNS = [
    "Ticket Id",
    "Created Time",
    "Resolved Time",
    "Type",
    "Status",
    "First Response Status",
    "Resolution Status",
    "Category",
    "Sub-Category",
    "Requester Location",
    "Department",
    "Source",
    "Agent",
    "Survey Result",
]


def extract(file):
    d = pd.read_excel(file, sheet_name="Raw", dtype=object)
    missing = set(COLUMNS) - set(d)
    if missing:
        raise ValueError("Missing fields: " + ", ".join(sorted(missing)))
    fields = COLUMNS + [k for k in EXTRA if k in d]
    d = d[fields].dropna(subset=["Ticket Id"]).copy()
    for k in ["Created Time", "Resolved Time"]:
        d[k] = pd.to_datetime(d[k], format="mixed", errors="raise")
    if d["Created Time"].isna().any():
        raise ValueError("Missing creation timestamp")
    for k in set(fields) - {"Created Time", "Resolved Time"}:
        d[k] = d[k].astype("string").fillna("").astype(str).str.strip()
    d = d[d["Ticket Id"] != ""]
    n = len(d)
    d = d.drop_duplicates()
    if d["Ticket Id"].duplicated().any():
        raise ValueError(
            "Conflicting records share a ticket ID. Reconcile the export before reporting."
        )
    if d.empty:
        raise ValueError("No populated tickets")
    d["CM"] = d["Created Time"].dt.to_period("M")
    d["RM"] = d["Resolved Time"].dt.to_period("M")
    d["Days"] = (d["Resolved Time"] - d["Created Time"]).dt.total_seconds() / 86400
    if d.Days.lt(0).any():
        raise ValueError("Resolution precedes creation")
    return d, n - len(d)


def ratio(x, y):
    return x / y if y else None


def fmt(x):
    return "N/A" if pd.isna(x) else f"{x:.1%}"


def stats(d, month):
    months = pd.period_range(end=month, periods=3, freq="M")
    labels = months.strftime("%b-%y").tolist()
    r = [d[d.RM == m] for m in months]
    c = [d[d.CM == m] for m in months]
    now = r[-1]
    if now.empty:
        raise ValueError("No resolutions for this month")
    charts = {}
    for j, kind in enumerate(["Incident", "Service Request"]):
        cohorts = [x[x.Type == kind] for x in r]
        for k, key in enumerate(["First Response Status", "Resolution Status"]):
            met = [int(x[key].eq("Within SLA").sum()) for x in cohorts]
            fail = [int(x[key].eq("SLA Violated").sum()) for x in cohorts]
            charts[1 + 2 * j + k] = (
                labels,
                {
                    "Met": met,
                    "Breached": fail,
                    "SLA %": [ratio(x, x + y) for x, y in zip(met, fail, strict=True)],
                    "Target (95%)": [0.95] * 3,
                },
            )
        created = [int(x.Type.eq(kind).sum()) for x in c]
        resolved = list(map(len, cohorts))
        charts[6 + j] = (
            labels,
            {
                "Created": created,
                "Resolved": resolved,
                "Burn Rate %": [
                    ratio(x, y) for x, y in zip(resolved, created, strict=True)
                ],
            },
        )
    breaches = [
        now[now[key] == "SLA Violated"]["Sub-Category"]
        .replace("", "Unknown")
        .value_counts()
        for key in ["First Response Status", "Resolution Status"]
    ]
    names = pd.concat(breaches, axis=1).sum(axis=1).nlargest(6).index.tolist()
    charts[5] = (
        names + ["Other"],
        {
            name: [int(s.get(x, 0)) for x in names]
            + [int(s[~s.index.isin(names)].sum())]
            for name, s in zip(["Response", "Resolution"], breaches, strict=True)
        },
    )
    charts[8] = (
        labels,
        {
            k: [int(x.Source.eq(k).sum()) for x in r]
            for k in ["Portal", "Employee Onboarding", "Phone"]
        },
    )
    for i, key, n in [
        (9, "Category", 3),
        (10, "Sub-Category", 10),
        (11, "Requester Location", 10),
        (12, "Department", 8),
    ]:
        series = now[key].replace("", "Unknown")
        if i == 11:
            lookup = Path("data/private/locations.json")
            mapping = (
                json.loads(lookup.read_text(encoding="utf-8"))
                if lookup.exists()
                else {}
            )
            series = series.str.replace(r"\.0$", "", regex=True).replace(mapping)
        top = series.value_counts().head(n)
        charts[i] = (top.index.tolist(), {"Tickets": top.tolist()})
    agents = now.Agent.replace("", "Unassigned").value_counts().head(14).index.tolist()
    charts[13] = (
        agents,
        {
            label: [int(x.Agent.replace("", "Unassigned").eq(a).sum()) for a in agents]
            for label, x in zip(labels, r, strict=True)
        },
    )
    charts[15] = (
        labels,
        {
            k: [int(x["Survey Result"].eq(v).sum()) for x in r]
            for k, v in [
                ("Satisfied", "2/2"),
                ("Partly satisfied", "1/2"),
                ("Dissatisfied", "0/2"),
            ]
        },
    )
    return charts, r


def narrative(d, charts, r, manual):
    labels = charts[1][0]
    _, prev, m = labels

    def v(i, key, j=-1):
        return charts[i][1][key][j]

    def survey(j):
        a, b, c = [x[j] for x in charts[15][1].values()]
        return a + b + c, fmt(ratio(2 * a + b, 2 * (a + b + c)))

    n, score = survey(-1)
    pn, ps = survey(-2)
    total = len(r[-1])
    open_t = d[d.RM.isna()]
    dep = int(open_t.Status.eq("Third Party Dependent").sum())
    rate = fmt(ratio(n, total))
    inc, sr = [v(i, "Resolved") for i in (6, 7)]
    a, b = [v(i, "Created") for i in (6, 7)]
    resp = v(1, "Breached") + v(3, "Breached")
    res = v(2, "Breached") + v(4, "Breached")

    def top(i):
        return f"{charts[i][0][0]} ({v(i, 'Tickets', 0)})"

    def mt(j):
        x = r[j].Days.mean()
        return f"{x:.2f} days" if pd.notna(x) else "N/A"

    def sla(i, j=-1):
        return fmt(v(i, "SLA %", j))

    lead = charts[13][0][0]
    portal, boarding, phone = charts[8][1].keys()
    unclassified = total - sum(v(8, k) for k in charts[8][1])
    surveytext = f"{n} of {total} resolved tickets"
    summary = {
        0: f"Executive Summary – {m} at a Glance",
        2: f"The team resolved {total} tickets. Incident response reached {sla(1)} and service request response reached {sla(3)} against a 95% target.",
        6: total,
        7: f"{prev}: {len(r[-2])}",
        26: fmt(v(6, "Burn Rate %")),
        27: f"{a} created / {inc} resolved",
        30: "Elapsed MTTR",
        31: mt(-1),
        32: f"{prev}: {mt(-2)}",
        36: score,
        37: f"{n} responses ({rate})",
        40: "Open at extract",
        41: len(open_t),
        42: f"{dep} third-party dependencies",
        45: [
            "Ticket flow",
            "",
            f"The team resolved {inc} incidents and {sr} service requests against {a + b} new tickets.",
        ],
        47: [
            "What needs attention",
            "",
            f"{resp} responses and {res} resolutions missed SLA. Review ticket ownership and escalation times.",
        ],
        49: [
            "Service priorities",
            "",
            f"Check {dep} third-party cases.",
            f"Review {charts[10][0][0]} demand.",
            "Follow up on low survey ratings.",
        ],
    }
    for i, key in [(1, 11), (2, 16), (3, 21)]:
        summary[key] = sla(i)
        summary[key + 1] = f"{prev}: {sla(i, -2)}"
    return {
        1: {2: r[-1].RM.iloc[0].strftime("%b-%Y")},
        3: summary,
        5: {
            2: f"{m} incident response reached {sla(1)} and resolution reached {sla(2)}. Service request response reached {sla(3)} and resolution reached {sla(4)}. The target is 95%."
        },
        6: {
            0: f"SLA Breach Summary – {m}",
            2: [
                "",
                f"Response breaches – {resp}",
                f"Incidents accounted for {v(1, 'Breached')} misses.",
                f"Service requests accounted for {v(3, 'Breached')} misses.",
                "",
                f"Resolution breaches – {res}",
                f"{v(2, 'Breached')} incidents missed the target.",
                f"{v(4, 'Breached')} requests missed the target.",
                "",
                "Review handoffs and set escalation reminders.",
            ],
        },
        8: {
            2: [
                "Ticket flow",
                f"Incidents reached a {fmt(v(6, 'Burn Rate %'))} burn rate with {a} created and {inc} resolved.",
                f"Service requests reached {fmt(v(7, 'Burn Rate %'))} with {b} created and {sr} resolved.",
                f"The team resolved {total} tickets in {m}.",
                "Counts use separate creation and resolution dates.",
            ]
        },
        9: {
            0: f"Ticket Sources – {m}",
            2: "Review common phone requests for self-service opportunities.",
            4: [
                "Channel mix",
                f"Portal users logged {v(8, portal)} tickets.",
                f"Phone calls accounted for {v(8, phone)} tickets.",
                f"Other channels outside the chart added {unclassified}.",
                "",
                "Employee onboarding",
                f"Onboarding accounted for {v(8, boarding)} tickets.",
                f"The previous month recorded {v(8, boarding, -2)}.",
            ],
        },
        11: {
            2: [
                f"{top(9)} led demand.",
                "Review the most frequent requests in this category.",
                "Prioritize repeatable fixes for the service desk.",
            ]
        },
        12: {
            2: f"{top(10)} led the subcategories. Review recurring symptoms and document the most effective fixes."
        },
        13: {
            2: f"{top(11)} led recorded demand. The export includes {r[-1]['Requester Location'].eq('').sum()} tickets without a location code."
        },
        14: {
            0: f"Departmental Demand – {m}",
            2: f"{top(12)} accounted for the most resolved tickets.",
            4: [
                "Demand",
                "",
                "Review the most frequent requests with the department lead.",
                "",
                "",
                "Capacity",
                "",
                "Compare intake with available coverage.",
                "",
                "Next step",
                "",
                "Prepare guidance for repeated requests.",
            ],
        },
        16: {
            2: [
                f"{lead} recorded the most resolutions in {m} with {v(13, m, 0)} tickets.",
                "Review case complexity before reallocating work.",
            ]
        },
        18: {
            1: [
                f"Confirm owners for {dep} third-party dependencies.",
                f"Review recurring {charts[10][0][0]} issues.",
                f"Investigate {resp} response breaches.",
                f"Check {res} missed resolution targets.",
                "Review service request handoffs.",
                "Verify category and location codes.",
                "Follow up on low survey ratings.",
                "Share repeat fixes with the service desk.",
            ]
        },
        20: {},
        21: {
            0: "Voice of the Customer – CSAT",
            2: f"{n} customers responded in {m}. The score weights fully satisfied responses at two points and partly satisfied responses at one.",
            5: f"CSAT Score – {m}",
            6: score,
            7: f"{prev}: {ps}",
            11: n,
            12: f"{prev}: {pn}",
            16: rate,
            17: surveytext,
        },
    }


def nodes(root, tag):
    return list(root.getElementsByTagName(tag))


def remove(el):
    el.parentNode.removeChild(el)


def put(el, value):
    for child in list(el.childNodes):
        remove(child)
    el.appendChild(el.ownerDocument.createTextNode(str(value)))


def write_chart(xml, labels, columns):
    doc = minidom.parseString(xml)
    series = nodes(doc, "c:ser") + nodes(doc, "c15:ser")
    if len(series) != len(columns):
        raise ValueError("Use the original 22-slide MPR template")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(["Period", *columns])
    for row in zip(labels, *columns.values(), strict=True):
        ws.append(row)
    for row in ws:
        for cell in row:
            if cell.data_type == "f":
                cell.data_type = "s"
    for index, (s, (name, values)) in enumerate(
        zip(series, columns.items(), strict=True)
    ):
        col = chr(66 + index)
        for tag, data, ref in [
            ("tx", [name], f"${col}$1"),
            ("cat", labels, f"$A$2:$A${len(labels) + 1}"),
            ("val", values, f"${col}$2:${col}${len(labels) + 1}"),
        ]:
            part = nodes(s, "c:" + tag)[0]
            for f in nodes(part, "c:f"):
                put(f, "Sheet1!" + ref)
            count = nodes(part, "c:ptCount")[0]
            count.setAttribute("val", str(len(data)))
            for pt in nodes(part, "c:pt"):
                remove(pt)
            parent = count.parentNode
            for j, x in enumerate(data):
                if x is None:
                    continue
                pt = doc.createElement("c:pt")
                pt.setAttribute("idx", str(j))
                value = doc.createElement("c:v")
                put(value, x)
                pt.appendChild(value)
                parent.appendChild(pt)
    for t in nodes(doc, "a:t"):
        if t.firstChild:
            put(
                t, t.firstChild.data.replace("Created vs Closed", "Created vs Resolved")
            )
    out = BytesIO()
    wb.save(out)
    return doc.toxml(encoding="UTF-8"), out.getvalue()


def audit_table(doc, result):
    rows = nodes(doc, "a:tr")
    capacity = len(rows) - 2
    agents = result.agents
    data = [("Technician", "Check score", "Tickets")]
    shown = agents if len(agents) <= capacity else agents.iloc[: capacity - 1]
    data.extend((row.Agent, fmt(row.Score), row.Tickets) for row in shown.itertuples())
    if len(agents) > capacity:
        rest = agents.iloc[capacity - 1 :].sum(numeric_only=True)
        data.append(
            ("Other agents", fmt(ratio(rest.Met, rest.Decided)), int(rest.Tickets))
        )
    for row in rows[len(data) : -1]:
        remove(row)
    data.append(("All agents", fmt(result.score), len(result.tickets)))
    for row, values in zip(nodes(doc, "a:tr"), data, strict=True):
        for cell, value in zip(nodes(row, "a:tc"), values, strict=True):
            for j, t in enumerate(nodes(cell, "a:t")):
                put(t, value if not j else "")


def make_deck(template, d, month, manual=False):
    import re
    from posixpath import normpath

    charts, r = stats(d, month)
    with ZipFile(template) as z:
        if (
            len(
                [k for k in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+.xml", k)]
            )
            != 22
        ):
            raise ValueError("Select the reference MPR presentation with 22 slides.")
        if manual:
            original = minidom.parseString(z.read("ppt/slides/slide20.xml"))
            title = "".join(
                t.firstChild.data
                for t in nodes(nodes(original, "p:sp")[0], "a:t")
                if t.firstChild
            )
            if charts[1][0][-1] not in title:
                raise ValueError(
                    "Audit month mismatch. Disable manual results or provide a matching template."
                )
        edits = narrative(d, charts, r, manual)
        changes = {}
        if not manual:
            result = evaluate(r[-1])
            rules = result.rules
            cols = {
                "Met": rules.Met.tolist(),
                "Failed": rules.Failed.tolist(),
                "Score": [None if pd.isna(x) else x for x in rules.Score],
            }
            chart, book = write_chart(
                z.read("ppt/charts/chart14.xml"), rules.Check.tolist(), cols
            )
            changes["ppt/charts/chart14.xml"] = chart
            relations = "ppt/charts/_rels/chart14.xml.rels"
            rel = minidom.parseString(z.read(relations))
            link = next(
                x for x in nodes(rel, "Relationship") if x.getAttribute("Id") == "rId3"
            )
            link.setAttribute(
                "Type",
                "http://schemas.openxmlformats.org/officeDocument/2006/relationships/package",
            )
            link.setAttribute("Target", "../embeddings/Audit.xlsx")
            if link.hasAttribute("TargetMode"):
                link.removeAttribute("TargetMode")
            changes[relations] = rel.toxml(encoding="UTF-8")
            t = result.tickets
            edits[20] = {
                0: f"Automated Ticket Quality Audit – {charts[1][0][-1]}",
                2: [
                    f"{len(t)} resolutions • {fmt(result.score)} of decided checks passed • {fmt(result.coverage)} coverage • {int((t.Failures > 0).sum())} tickets with failures.",
                    f"{int((t['Review flags'] > 0).sum())} tickets need review. The score excludes undecided checks. Verify classification and conversation quality manually.",
                ],
            }
            edits[18][1][5] = (
                f"Review {int((t['Review flags'] > 0).sum())} flagged tickets and correct missing evidence."
            )

        for i, (labels, cols) in charts.items():
            path = f"ppt/charts/chart{i}.xml"
            changes[path], xlsx = write_chart(z.read(path), labels, cols)
            rel = minidom.parseString(z.read(f"ppt/charts/_rels/chart{i}.xml.rels"))
            target = next(
                x.getAttribute("Target")
                for x in nodes(rel, "Relationship")
                if x.getAttribute("Target").endswith(".xlsx")
            )
            changes[normpath("ppt/charts/" + target)] = xlsx
        for i, fields in edits.items():
            path = f"ppt/slides/slide{i}.xml"
            doc = minidom.parseString(z.read(path))
            shapes = nodes(doc, "p:sp")
            for key, value in fields.items():
                lines = value if isinstance(value, list) else [value]
                for j, para in enumerate(nodes(shapes[key], "a:p")):
                    for k, run in enumerate(nodes(para, "a:t")):
                        put(run, lines[j] if k == 0 and j < len(lines) else "")
            for tag in ["a:hlinkClick", "a:hlinkMouseOver"]:
                for el in nodes(doc, tag):
                    remove(el)
            if i == 20 and not manual:
                audit_table(doc, result)
            changes[path] = doc.toxml(encoding="UTF-8")
        out = BytesIO()
        with ZipFile(out, "w", ZIP_DEFLATED) as dest:
            if not manual:
                dest.writestr("ppt/embeddings/Audit.xlsx", book)
            for path in z.namelist():
                if not manual and path == "ppt/embeddings/Audit.xlsx":
                    continue
                data = changes.get(path) if path in changes else z.read(path)
                if path.endswith(".rels") and b'TargetMode="External"' in data:
                    doc = minidom.parseString(data)
                    for el in nodes(doc, "Relationship"):
                        if el.getAttribute("TargetMode") == "External":
                            remove(el)
                    data = doc.toxml(encoding="UTF-8")
                if (manual and path == "ppt/charts/chart14.xml") or path.startswith(
                    "ppt/notesSlides/notesSlide"
                ):
                    doc = minidom.parseString(data)
                    for el in nodes(doc, "c:externalData"):
                        remove(el)
                    if "notesSlides" in path or not manual:
                        for tag in ["a:t", "c:v", "c:f"]:
                            for el in nodes(doc, tag):
                                put(el, "")
                    data = doc.toxml(encoding="UTF-8")
                dest.writestr(path, data)
    return out.getvalue()
