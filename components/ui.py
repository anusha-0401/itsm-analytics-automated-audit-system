import pandas as pd
import plotly.express as px
import streamlit as st

from src.analysis import insights, trend
from src.core import metrics


def chart(t, x, y, title, line=False):
    if t.empty:
        st.caption("No matching records")
        return
    fig = (
        px.bar(
            t,
            x=x,
            y=y,
            barmode="group",
            color_discrete_sequence=["#2464db", "#06a790", "#ed9148"],
        )
        if not line
        else px.line(
            t, x=x, y=y, markers=True, color_discrete_sequence=["#2464db", "#06a790"]
        )
    )
    fig.update_layout(
        height=325,
        title=title,
        xaxis_title=None,
        yaxis_title=None,
        legend_title=None,
        legend_orientation="h",
        legend_y=-0.23,
        margin=dict(l=48, r=10, t=55, b=15),
        plot_bgcolor="white",
    )
    fig.update_yaxes(gridcolor="#e6edf6")
    st.plotly_chart(fig, width="stretch", theme=None)


def counts(d, key, title):
    t = (
        d[key]
        .replace("", "Unknown")
        .value_counts()
        .head(15)
        .rename_axis(key)
        .reset_index(name="Tickets")
    )
    chart(t, key, "Tickets", title)


def grid(t, name):
    st.dataframe(t, hide_index=True, width="stretch")
    st.download_button(
        "Download " + name,
        t.to_csv(index=False).encode("utf-8-sig"),
        name + ".csv",
        "text/csv",
    )


def kpis(curr, prev):
    for i, (key, value) in enumerate(curr.items()):
        if i % 4 == 0:
            cols = st.columns(4)
        diff = value - prev[key]
        inverse = key in ["MTTA h", "MTTR h", "Open", "Pending", "Reopen %"]
        cols[i % 4].metric(
            key,
            "—" if pd.isna(value) else (f"{value:,.0f}" if i < 4 else f"{value:.2f}"),
            None if pd.isna(diff) else f"{diff:+.2f}",
            border=True,
            delta_color="off" if i == 0 else ("inverse" if inverse else "normal"),
            help="Absolute change vs comparison period. Percent metrics use percentage points.",
        )


def overview(d, c, a, start, end, prior, cycle):
    current = metrics(d, start, end)
    prev = metrics(d, *prior) if prior[0] != prior[1] else current * float("nan")
    kpis(current, prev)
    x, y = st.columns([1.7, 1])
    with x:
        chart(
            trend(d, start, end, cycle), "From", ["Created", "Resolved"], "Ticket flow"
        )
    with y:
        counts(c, "priority", "Demand by priority")
    st.subheader("Operations brief")
    for s in insights(current, prev, a, c):
        st.write("• " + s)


def analytics(d, c, r, start, end, cycle):
    t = trend(d, start, end, cycle)
    chart(t, "From", ["Created", "Resolved"], "Created and resolved")
    chart(t, "From", "Burn rate %", "Burn rate · %", True)
    st.write("Last three reporting months through selection end")
    st.dataframe(
        trend(d, max(start, (end - pd.DateOffset(months=3))), end, cycle).tail(3)
    )
    keys = [
        "site",
        "workgroup",
        "technician",
        "ticket_type",
        "priority",
        "category",
        "sub_category",
        "weekday",
        "hour",
        "source",
    ]
    for i, key in enumerate(keys):
        if i % 2 == 0:
            cols = st.columns(2)
        with cols[i % 2]:
            counts(c, key, key.replace("_", " ").title())
    if len(c):
        heat = pd.crosstab(c.weekday, c.hour).reindex(
            [
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
                "Sunday",
            ],
            fill_value=0,
        )
        st.plotly_chart(
            px.imshow(
                heat,
                aspect="auto",
                title="Peak demand · IST",
                color_continuous_scale="Blues",
            )
        )
    from src.analysis import repeats

    st.write("Most frequent repeated incidents")
    st.dataframe(repeats(c))
    key = st.selectbox("Drill into", keys)
    selected = st.multiselect("Values", c[key].unique())
    grid(c[c[key].isin(selected)] if selected else c, "created tickets")
    grid(r, "resolutions")


def monitor(c, t):
    from src.analysis import pareto
    from src.core import compliance

    for col, k in zip(st.columns(2), ["response", "resolution"], strict=False):
        rate = compliance(c[k + "_sla"])
        if pd.isna(rate):
            col.info("No completed SLA decisions")
        else:
            (col.success if rate >= 95 else col.warning if rate >= 90 else col.error)(
                f"{k.title()} compliance · {rate:.1f}%"
            )
    chart(
        t,
        "From",
        ["Response SLA %", "Resolution SLA %"],
        "Monthly compliance · %",
        True,
    )
    b = c.assign(
        Response=c.response_sla.eq("Breach"), Resolution=c.resolution_sla.eq("Breach")
    )
    for key in ["priority", "technician", "workgroup", "site"]:
        tab = (
            b.groupby(key)
            .agg(
                Response=("Response", "sum"),
                Resolution=("Resolution", "sum"),
                Compliance=("resolution_sla", compliance),
            )
            .reset_index()
        )
        chart(tab, key, ["Response", "Resolution"], "Breach count by " + key)
        if key == "site":
            st.dataframe(tab)
    missed = b[b.Response | b.Resolution]
    st.write("Breach Pareto · pending reason or recorded cause, association only")
    st.dataframe(
        pareto(
            missed.pending_reason.where(missed.pending_reason.ne(""), missed.root_cause)
        )
    )
    grid(missed, "missed targets")
    approaching = pd.Series(False, index=c.index)
    for key in ["response", "resolution"]:
        approaching |= c[key + "_sla"].eq("Running") & (
            c[key + "_remaining"] <= 0.25 * c[key + "_target"]
        )
    st.subheader("Final 25% of allowance")
    grid(
        c.loc[
            approaching,
            [
                "ticket_id",
                "priority",
                "technician",
                "response_remaining",
                "resolution_remaining",
            ],
        ],
        "approaching deadlines",
    )


def review(db, c, a, overrides):
    from src.analysis import findings
    from src.core import FAIL, MET, NA, REVIEW, RULE
    from src.store import override

    st.metric("Mean coverage", f"{c.coverage.mean():.2f}%")
    grid(findings(a), "rule results")
    for key in ["technician", "client"]:
        st.dataframe(c.groupby(key).audit_score.agg(["mean", "size"]))
    check = st.selectbox("Inspect rule", a.columns)
    state = st.multiselect("Current verdict", [REVIEW, FAIL, MET, NA])
    rows = c.join(a.add_prefix("check_"))
    if state:
        rows = rows[a[check].isin(state)]
    conf = RULE["confidence"]
    rows = rows.copy()
    rows["confidence"] = [
        conf["evidence"]
        if (i, check) in overrides
        else conf["unknown"]
        if v == NA
        else conf["heuristic"]
        if v == REVIEW
        else conf["reference"]
        if check in ["category", "workgroup", "ticket_type", "sub_category", "quality"]
        else conf["evidence"]
        for i, v in zip(rows.ticket_id, rows["check_" + check], strict=False)
    ]
    st.caption(
        RULE["actions"][check]
        + " · Confidence is a rule weight of evidence, not a probability."
    )
    grid(rows, "audit detail")
    if rows.empty:
        return
    ticket = st.selectbox("Review ticket", rows.ticket_id)
    st.write(
        rows[rows.ticket_id == ticket][
            ["subject", "description", "remarks", "check_" + check, "confidence"]
        ]
    )
    result = st.radio(
        "Auditor decision", [MET, FAIL, NA, REVIEW], horizontal=True, index=None
    )
    if st.button("Save decision", disabled=result is None):
        override(db, ticket, check, result)
        st.session_state.pop("dashboard_cache", None)
        st.rerun()


def team(d, c, start, end, prior):
    from src.analysis import scores

    t = scores(d, start, end, "technician")
    if t.empty:
        return
    grid(t, "technician scorecard")
    chart(t, "technician", "Workload %", "Assigned share · %")
    st.write("Complexity proxy · impact 1 and priority mix")
    st.dataframe(pd.crosstab(c.technician, c.priority))
    st.write("Comparison period")
    st.dataframe(scores(d, *prior, "technician"))
    st.write("Monthly detail")
    st.dataframe(
        c.groupby(["technician", "created_month"]).agg(
            Assigned=("ticket_id", "size"),
            MTTA=("response_h", "mean"),
            Audit=("audit_score", "mean"),
        )
    )


def backlog(b, end, t):
    from src.analysis import ageing

    chart(t, "From", "Open", "Unresolved at period end", True)
    b = ageing(b, end)
    if b.empty:
        st.success("No backlog at cutoff")
        return
    for k in ["technician", "workgroup", "site", "priority", "pending_reason"]:
        st.write(k.replace("_", " ").title())
        st.dataframe(
            pd.crosstab(b[k].replace("", "Unspecified"), b.bucket, dropna=False)
        )
    st.write("Third-party dependencies")
    st.dataframe(b[b.pending_reason == "Third party"])
    st.write("Critical pending")
    st.dataframe(b[b.priority.eq("P1") & b.status.eq("Pending")])
    grid(b, "ageing")


def causes(c):
    from src.analysis import clusters, pareto, repeats

    st.subheader("Inferred patterns · TF-IDF and clustering")
    st.dataframe(clusters(c[c.ticket_type == "Incident"]))
    grid(repeats(c), "repeat incidents")
    st.subheader("Recorded root causes · no inference")
    grid(pareto(c.root_cause), "cause Pareto")


def predict(c):
    from src.predict import train

    return train(c)


def models(c):
    from src.predict import forecast

    st.warning(
        "Estimates at intake. Synthetic validation does not establish production accuracy. Use a broad, unfiltered period. Status and other retrospective filters can bias evaluation."
    )
    try:
        with st.spinner("Training on earlier tickets…"):
            results, importance, risk = predict(c)
        st.write("Chronological holdout · matrix [[TN, FP], [FN, TP]]")
        st.dataframe(results)
        st.write("Gradient boosting · feature importance")
        st.bar_chart(importance)
        st.write("Live queue · high risk ≥ 50%")
        grid(risk, "intake risk")
    except ValueError as e:
        st.info(str(e))
    try:
        future, errors = forecast(c)
        st.subheader("Next 30 days · weekday mean vs flat baseline")
        st.line_chart(future)
        st.write("Last 30 days · backtest error")
        st.dataframe(errors)
    except ValueError as e:
        st.info(str(e))
