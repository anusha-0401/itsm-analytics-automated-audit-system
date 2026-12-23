import os

import pandas as pd
import streamlit as st

from components import forms, powerpoint, ui
from src import store
from src.analysis import trend
from src.core import RULE, audit, config, period, scope, sla
from src.reports import excel, pdf, tables

st.set_page_config(page_title="Relay · Service operations", layout="wide")
st.markdown(
    """<style>.block-container{padding-top:3.6rem;max-width:1520px}
[data-testid=stMetric]{background:linear-gradient(120deg,#f7faff,#ffffff);border-radius:14px;border-color:#d7e4f5}
[data-testid=stMetricValue]{font-weight:650;letter-spacing:-1px}
h1{letter-spacing:-1.4px}section[data-testid=stSidebar] label{font-size:14px}
</style>""",
    unsafe_allow_html=True,
)


@st.cache_resource
def demo_source():
    source = store.memory_database()
    store.bootstrap(source)
    return source


def database():
    if "database" not in st.session_state:
        if os.environ.get("ITSM_DB"):
            db = store.connect()
            store.bootstrap(db)
        else:
            db = store.memory_database(demo_source())
        st.session_state.database = db
    return st.session_state.database


def dataset(policy, rules):
    cached = st.session_state.get("dashboard_cache")
    if cached is None or cached[:2] != (policy, rules):
        with st.spinner("Calculating service metrics…"):
            d, o = store.read(database())
            d, a = audit(sla(d, policy), o)
            cached = (policy, rules, d, a, o)
            st.session_state.dashboard_cache = cached
    return cached[2:]


db = database()
pages = [
    "Executive Overview",
    "Data Upload",
    "Ticket Analytics",
    "SLA Performance",
    "Automated Audit",
    "Technician Performance",
    "Ticket Ageing",
    "Root Cause Analysis",
    "Predictive Analytics",
    "Action Tracker",
    "MPR Report Generator",
    "Settings",
]
with st.sidebar:
    st.markdown("## ◈  Relay")
    st.caption("SERVICE OPERATIONS   /   ITSM")
    if not os.environ.get("ITSM_DB"):
        st.caption("Public demo · Session-only changes. Use synthetic data only.")
        st.link_button(
            "View on GitHub",
            "https://github.com/anusha-0401/itsm-analytics-automated-audit-system",
        )
    page = st.radio("Workspace", pages, label_visibility="collapsed")
    i = pages.index(page)
st.title(page)
if i in (1, 10):
    options = [
        "PowerPoint from Raw workbook",
        "Dashboard data import" if i == 1 else "Dashboard Excel and PDF",
    ]
    if (
        st.radio("Workflow", options, horizontal=True, index=0 if i == 10 else 1)
        == options[0]
    ):
        powerpoint.panel()
        st.stop()
if i == 1:
    forms.upload(db)
    st.stop()
base = config("policy")
if i == 11:
    st.write("Session SLA policy · permanent defaults in config/policy.yml")
    with st.form("policy"):
        current = st.session_state.get("policy", base)
        kind = st.radio(
            "Clock",
            ["elapsed", "business"],
            index=int(current["calendar"] == "business"),
        )
        hours = st.slider(
            "Weekday hours · IST", 0, 24, tuple(current["business_hours"])
        )
        holidays = st.text_input(
            "Holidays · comma-separated ISO dates", ",".join(current["holidays"])
        )
        targets = st.data_editor(
            pd.DataFrame(current["targets"], index=["Response h", "Resolution h"])
        )
        exceptions = st.data_editor(
            pd.DataFrame(
                [
                    dict(
                        client=x["client"],
                        priority=x["priority"],
                        ticket_type=x["ticket_type"],
                        response=x["hours"][0],
                        resolution=x["hours"][1],
                    )
                    for x in current["exceptions"]
                ],
                columns=["client", "priority", "ticket_type", "response", "resolution"],
            ),
            num_rows="dynamic",
        )
        if st.form_submit_button("Apply policy"):
            try:
                if (
                    hours[0] >= hours[1]
                    or targets.isna().any().any()
                    or targets.min().min() <= 0
                    or exceptions.isna().any().any()
                    or (exceptions[["response", "resolution"]].min().min() <= 0)
                ):
                    raise ValueError("Check hours and targets")
                st.session_state.policy = dict(
                    calendar=kind,
                    business_hours=list(hours),
                    holidays=[
                        str(pd.Timestamp(x.strip()).date())
                        for x in holidays.split(",")
                        if x.strip()
                    ],
                    targets=targets.to_dict("list"),
                    exceptions=[
                        dict(
                            client=x.client,
                            priority=x.priority,
                            ticket_type=x.ticket_type,
                            hours=[x.response, x.resolution],
                        )
                        for x in exceptions.itertuples()
                    ],
                )
                st.success("Policy applied")
            except ValueError as e:
                st.error(str(e))
    st.write("Audit rules · config/audit.yml")
    st.json(RULE)
    st.stop()
policy = st.session_state.get("policy", base)
d, a, o = dataset(policy, RULE)
snapshot = d.snapshot.iloc[0]
first = d.created.min().normalize()
last = d.created.max().normalize()
with st.sidebar:
    st.divider()
    mode = st.selectbox(
        "Reporting period", ["Full history", "Calendar", "21 → 20", "Custom"]
    )
    cycle = mode == "21 → 20"
    if mode in ("Calendar", "21 → 20"):
        months = (
            pd.period_range(first, last + pd.Timedelta(days=31), freq="M")
            .astype(str)
            .tolist()
        )
        month = st.selectbox("Ending month", months, index=len(months) - 2)
        start, end = period(month, mode)
        prior = period(str(pd.Period(month, "M") - 1), mode)
    elif mode == "Custom":
        dates = st.date_input("Inclusive range", (first, last))
        if len(dates) != 2:
            st.stop()
        start, end = (
            pd.Timestamp(dates[0]),
            pd.Timestamp(dates[1]) + pd.Timedelta(days=1),
        )
        prior = (start - (end - start), start)
    else:
        start, end, prior = first, snapshot, (first - (snapshot - first), first)
    clients = st.multiselect("Client", sorted(d.client.unique()))
    if clients:
        d = d[d.client.isin(clients)]
    if i != 9:
        for key in [
            "site",
            "technician",
            "workgroup",
            "priority",
            "ticket_type",
            "category",
            "status",
        ]:
            values = st.multiselect(
                key.replace("_", " ").title(), sorted(d[key].unique())
            )
            if values:
                d = d[d[key].isin(values)]
if i == 9:
    forms.tracker(db, clients)
    st.stop()
if d.empty or start >= snapshot:
    st.info("No observations. Widen your selection.")
    st.stop()
end = min(end, snapshot)
if mode == "Full history":
    prior = (first, first)
st.caption(
    f"{start:%d %b %Y} – {end - pd.Timedelta(microseconds=1):%d %b %Y}   ·   IST   /   {policy['calendar'].title()} hours   /   Snapshot {snapshot:%d %b %Y %H:%M}"
)
c, r, b = scope(d, start, end)
a = a.loc[c.index]
if i == 0:
    if mode == "Full history":
        st.caption(
            "Full history · select a calendar month for month-over-month changes"
        )
        prior = (first, first)
    else:
        st.caption(
            f"Change vs {prior[0]:%d %b %Y} – {prior[1] - pd.Timedelta(days=1):%d %b %Y}"
        )
    ui.overview(d, c, a, start, end, prior, cycle)
elif i == 2:
    ui.analytics(d, c, r, start, end, cycle)
elif i == 3:
    ui.monitor(c, trend(d, start, end, cycle))
elif i == 6:
    ui.backlog(b, end, trend(d, start, end, cycle))
elif i == 5:
    ui.team(d, c, start, end, prior)
elif c.empty:
    st.info("No tickets created in the selected period.")
elif i == 4:
    ui.review(db, c, a, o)
elif i == 7:
    ui.causes(c)
elif i == 8:
    ui.models(c)
elif i == 10:
    title = f"{', '.join(clients) or 'All clients'} | {start:%d %b %Y} - {end - pd.Timedelta(microseconds=1):%d %b %Y}"
    st.write(title)
    st.caption(
        "Use Calendar or 21 → 20 for a monthly comparison. Actions are filtered by client only."
    )
    actions = store.actions(db)
    if clients:
        actions = actions[actions.client.isin(clients)]
    with st.spinner("Preparing performance pack…"):
        pack = tables(d, a, start, end, prior, cycle, actions)
        st.dataframe(pack["KPI scorecard"])
        st.download_button("Download Excel", excel(pack, title), "MPR.xlsx")
        st.download_button("Download PDF", pdf(pack, title), "MPR.pdf")
