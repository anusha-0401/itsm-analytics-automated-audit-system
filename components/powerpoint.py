from io import BytesIO
from pathlib import Path
from xml.parsers.expat import ExpatError
from zipfile import BadZipFile

import streamlit as st

from src.monthly import extract, make_deck, stats
from src.raw_audit import evaluate, workbook


def panel():
    st.subheader("PowerPoint monthly review")
    st.caption(
        "Use the Raw worksheet for this report. This workflow is separate from the dashboard and keeps the current SQLite data unchanged."
    )
    file = st.file_uploader("Raw ticket workbook", type=["xlsx"], key="monthly_raw")
    local = Path("data/private/template.pptx")
    if local.exists():
        st.caption(
            "Local 22-slide reference loaded. Upload a replacement only if the layout is unchanged."
        )
    template = st.file_uploader(
        "PowerPoint reference", type=["pptx"], key="monthly_template"
    )
    if not file:
        return
    try:
        d, duplicates = extract(BytesIO(file.getvalue()))
        choices = sorted(d.CM.unique(), reverse=True)
        month = st.selectbox(
            "Review month", choices, format_func=lambda m: m.strftime("%B %Y")
        )
        charts, r = stats(d, month)
        st.caption(
            f"{len(d):,} unique tickets · {duplicates} duplicate rows removed · {len(r[-1]):,} resolved in {month} · {d.RM.isna().sum()} unresolved at extract"
        )
        st.write(
            "Three-month review", dict(zip(charts[1][0], map(len, r), strict=True))
        )
        st.caption(
            "Uses source SLA decisions, elapsed MTTR in days and weighted survey scores. Missing locations default to Unknown. No dashboard filters apply."
        )
        if not template and not local.exists():
            st.info("Upload the reference deck to continue.")
            return
        manual = st.checkbox(
            "Retain verified manual audit results from the matching month in the reference deck",
            value=False,
        )
        if not manual:
            result = evaluate(r[-1])
            st.subheader("Automated quality audit")
            st.caption(
                f"{len(result.tickets)} resolutions · {result.score:.1%} of decided checks passed · {result.coverage:.1%} coverage. Review flags and non-applicable checks are excluded from scoring."
            )
            st.dataframe(result.rules, hide_index=True)
            st.download_button(
                "Download ticket audit",
                workbook(result),
                f"Audit-{month}.xlsx",
                on_click="ignore",
            )
            st.caption(
                "This screens recorded evidence. Confirm service classification, priority policy and conversation quality manually."
            )
        if st.button("Generate PowerPoint", type="primary"):
            with st.spinner("Updating slides and embedded workbooks…"):
                content = make_deck(
                    BytesIO(template.getvalue()) if template else local,
                    d,
                    month,
                    manual,
                )
            st.download_button(
                "Download PowerPoint",
                content,
                f"MPR-{month}.pptx",
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                on_click="ignore",
            )
    except (
        KeyError,
        ValueError,
        IndexError,
        StopIteration,
        BadZipFile,
        ExpatError,
        AttributeError,
    ) as exc:
        st.error(f"Check the Raw sheet and reference layout. {exc}")
