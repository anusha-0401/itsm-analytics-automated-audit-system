import uuid

import pandas as pd
import streamlit as st

from src.core import FIELDS, REQUIRED, RULE, transform
from src.store import actions, load, save

from .ui import grid


def upload(db):
    st.caption(
        "UTC or offset-aware timestamps · the first Excel sheet is used. Import replaces tickets and audit overrides. Actions remain."
    )
    st.dataframe(pd.read_sql("select * from runs order by rowid desc limit 10", db))
    f = st.file_uploader("Ticket extract", type=["csv", "xlsx"])
    if not f:
        return
    try:
        f.seek(0)
        raw = (pd.read_excel if f.name.lower().endswith("xlsx") else pd.read_csv)(
            f, dtype=str
        )
        raw.columns = [str(k).strip().lower().replace(" ", "_") for k in raw.columns]
        if not raw.columns.is_unique:
            raise ValueError("Duplicate column names")
        mapping = {}
        with st.expander("Map source fields"):
            options = ["—"] + list(raw)
            for key in FIELDS:
                val = st.selectbox(
                    key + (" *" if key in REQUIRED else ""),
                    options,
                    index=options.index(key) if key in options else 0,
                    key="map" + key,
                )
                if val != "—":
                    mapping[key] = raw[val]
        d, log = transform(pd.DataFrame(mapping))
        st.json(log)
        st.dataframe(d.head())
        if st.checkbox("Replace current tickets and reset audit reviews") and st.button(
            "Import dataset"
        ):
            load(db, d, log)
            st.session_state.pop("dashboard_cache", None)
            st.success("Imported")
    except (ValueError, OSError, KeyError, TypeError) as e:
        st.error(f"Import failed · {e}")


def tracker(db, clients):
    a = actions(db)
    if clients:
        a = a[a.client.isin(clients)]
    filter_by = st.multiselect(
        "Action status", ["Open", "In progress", "Complete", "Overdue"]
    )
    if filter_by:
        a = a[a.status.isin(filter_by) | (a.overdue & ("Overdue" in filter_by))]
    grid(a, "actions")
    key = st.selectbox("Add or edit", ["New"] + a.action_id.tolist())
    row = {} if key == "New" else a[a.action_id == key].iloc[0].to_dict()
    with st.form("action"):
        out = {"action_id": row.get("action_id", uuid.uuid4().hex[:10])}
        for k in [
            "client",
            "issue",
            "root_cause",
            "corrective",
            "preventive",
            "owner",
            "remarks",
        ]:
            out[k] = st.text_input(k.title(), row.get(k, ""))
        for k, opts in [
            ("parameter", list(RULE["weights"]) + ["Other"]),
            ("priority", ["P1", "P2", "P3", "P4"]),
            ("status", ["Open", "In progress", "Complete"]),
        ]:
            out[k] = st.selectbox(
                k.title(), opts, index=opts.index(row.get(k, opts[0]))
            )
        out["target"] = st.date_input(
            "Target date", pd.Timestamp(row.get("target", "today"))
        )
        out["completion"] = st.date_input(
            "Completion date",
            pd.Timestamp(row["completion"]) if row.get("completion") else None,
        )
        if st.form_submit_button("Save action"):
            if out["status"] == "Complete":
                out["completion"] = out["completion"] or pd.Timestamp.today().date()
            else:
                out["completion"] = ""
            try:
                save(db, out)
                st.rerun()
            except ValueError as e:
                st.error(str(e))
