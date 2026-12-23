import logging
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .demo import CAT


def config(name: str):
    return yaml.safe_load(Path(f"config/{name}.yml").read_text())


RULE = config("audit")
NA = "Not Applicable"
REVIEW = "Manual Review Required"
FAIL = "Not Met"
MET = "Met"
DATES = ["created", "first_response", "resolved", "closed", "pause_start", "pause_end"]
REQUIRED = ["ticket_id", "created", "status", "priority", "client", "ticket_type"]
FIELDS = DATES + [
    "ticket_id",
    "client",
    "site",
    "ticket_type",
    "subject",
    "description",
    "category",
    "sub_category",
    "item",
    "priority",
    "severity",
    "impact",
    "urgency",
    "status",
    "technician",
    "workgroup",
    "remarks",
    "pending_reason",
    "reopens",
    "csat",
    "source",
    "root_cause",
]
BUCKETS = [
    "0–24 Hours",
    "1–2 Days",
    "3–5 Days",
    "6–10 Days",
    "11–15 Days",
    "16–30 Days",
    "Above 30 Days",
]


def period(month, mode="Calendar"):
    start = pd.Timestamp(month)
    return (
        (
            start - pd.offsets.MonthBegin() + pd.Timedelta(days=20),
            start + pd.Timedelta(days=20),
        )
        if mode == "21 → 20"
        else (start, start + pd.offsets.MonthBegin())
    )


def elapsed(start, end, policy):
    if policy["calendar"] == "elapsed":
        return (end - start).dt.total_seconds().clip(lower=0) / 3600
    lo, hi = policy["business_hours"]
    cal = np.busdaycalendar(holidays=policy["holidays"])

    def integral(t):
        day = t.fillna(pd.Timestamp("2000-01-01")).values.astype("datetime64[D]")
        return np.busday_count("2000-01-01", day, busdaycal=cal) * (
            hi - lo
        ) + np.is_busday(day, busdaycal=cal) * (
            (t - t.dt.normalize()).dt.total_seconds() / 3600 - lo
        ).clip(0, hi - lo)

    return (integral(end) - integral(start)).clip(lower=0)


def sla(d, policy):
    targets = d.priority.map(policy["targets"])
    for rule in policy.get("exceptions", []):
        mask = (
            (d.client == rule["client"])
            & (d.priority == rule["priority"])
            & (d.ticket_type == rule["ticket_type"])
        )
        targets.loc[mask] = targets[mask].map(lambda _, rule=rule: rule["hours"])
    for key, col in [("response", "first_response"), ("resolution", "resolved")]:
        end = d[col].fillna(d.snapshot)
        pause = elapsed(
            d.pause_start.clip(lower=d.created),
            d.pause_end.fillna(end).clip(upper=end),
            policy,
        ).fillna(0)
        spent = (elapsed(d.created, end, policy) - pause).clip(lower=0)
        target = d[key + "_target"] = (
            targets.str[0 if key == "response" else 1]
            if targets.notna().any()
            else np.nan
        )
        d[key + "_remaining"] = target - spent
        d[key + "_sla"] = np.select(
            [pd.isna(target), spent > target, d[col].isna()],
            [NA, "Breach", "Running"],
            MET,
        )
    return d


def transform(raw: pd.DataFrame, asof=None, policy=None):
    missing = set(REQUIRED) - set(raw)
    if missing:
        raise ValueError(f"Missing required columns {sorted(missing)}")
    d = raw.reindex(columns=FIELDS).copy()
    log = {"received": len(d)}
    for col in FIELDS:
        s = d[col].astype("string").str.strip().replace("", pd.NA)
        if col in DATES:
            t = pd.to_datetime(s, format="mixed", errors="coerce", utc=True)
            log["invalid_" + col] = int((s.notna() & t.isna()).sum())
            d[col] = t.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        elif col in ["csat", "impact", "urgency", "reopens"]:
            d[col] = pd.to_numeric(s, errors="coerce").astype(float)
        else:
            d[col] = s.fillna("").astype(object)
    d.priority = d.priority.str.upper()
    d.status = d.status.str.title()
    d.ticket_type = d.ticket_type.str.title().replace("Service Request", "Request")
    d.csat = d.csat.where(d.csat.between(1, 5))
    now = (
        pd.Timestamp(asof)
        if asof is not None
        else pd.Timestamp.now("Asia/Kolkata").tz_localize(None)
    )
    d = d[d.created.notna() & (d.created <= now) & d.ticket_id.ne("")].copy()
    log["duplicate_ids"] = int(d.ticket_id.duplicated().sum())
    d = d.drop_duplicates("ticket_id").reset_index(drop=True)
    if d.empty:
        raise ValueError("No valid tickets at this snapshot")
    for col in DATES[1:]:
        bad = (d[col] < d.created) | (d[col] > now)
        if col == "resolved":
            bad |= d.resolved < d.first_response
        if col == "closed":
            bad |= d.closed < d.resolved
        if col == "pause_end":
            bad |= d.pause_end < d.pause_start
        log["invalid_" + col] += int(bad.sum())
        d.loc[bad, col] = pd.NaT
        if col == "pause_end":
            d.loc[bad, "pause_start"] = pd.NaT
    d["snapshot"] = now
    for col in ["created", "resolved"]:
        d[col + "_month"] = d[col].dt.strftime("%Y-%m")
    d["week"] = d.created.dt.strftime("%G-W%V")
    d["weekday"] = d.created.dt.day_name()
    d["hour"] = d.created.dt.hour
    for col, key in [("first_response", "response_h"), ("resolved", "resolution_h")]:
        d[key] = (d[col] - d.created).dt.total_seconds() / 3600
    d["age_h"] = (d.resolved.fillna(now) - d.created).dt.total_seconds() / 3600
    d["bucket"] = pd.cut(
        d.age_h, [-1, 24, 48, 120, 240, 360, 720, np.inf], labels=BUCKETS
    ).astype(str)
    d["duplicate"] = d.duplicated(
        ["client", "site", "created", "description"], keep=False
    ) & d.description.ne("")
    log.update(
        loaded=len(d),
        duplicate_candidates=int(d.duplicate.sum()),
        missing_category=int(d.category.eq("").sum()),
        missing_response=int(d.first_response.isna().sum()),
    )
    logging.getLogger(__name__).info("ETL %s", log)
    return sla(d, policy or config("policy")), log


def audit(d, overrides=None):
    a = pd.DataFrame(index=d.index)
    for i, key in enumerate(
        ["item", "category", "sub_category", "workgroup", "ticket_type"]
    ):
        if not i:
            continue
        expected = d.item.map({x[0]: x[i] for x in CAT})
        a[key] = np.select(
            [d[key].eq(""), expected.isna(), expected.eq(d[key])],
            [FAIL, REVIEW, MET],
            FAIL,
        )
    valid = d.impact.isin([1, 2, 3]) & d.urgency.isin([1, 2, 3])
    a["priority"] = np.where(
        valid,
        np.where(
            (
                "P"
                + (d.impact + d.urgency - 1)
                .clip(upper=4)
                .fillna(0)
                .astype(int)
                .astype(str)
            )
            == d.priority,
            MET,
            FAIL,
        ),
        REVIEW,
    )
    for key in ["response", "resolution"]:
        a[key] = d[key + "_sla"].replace({"Breach": FAIL, "Running": NA})
    done = d.resolved.notna()
    weak = d.remarks.str.lower().str.strip(" .!").isin(RULE["weak"]) | d.remarks.eq("")
    a["remarks"] = np.where(done, np.where(d.remarks.eq(""), FAIL, MET), NA)
    a["quality"] = np.select(
        [~done, weak, d.remarks.str.split().str.len() < RULE["minimum_words"]],
        [NA, FAIL, REVIEW],
        MET,
    )
    a["closure"] = np.where(
        d.status == "Closed", np.where(d.closed.notna() & done & ~weak, MET, FAIL), NA
    )
    a["duplicate"] = np.where(d.duplicate | d.description.eq(""), REVIEW, MET)
    a["reopen"] = np.where(d.reopens.isna(), NA, np.where(d.reopens > 0, FAIL, MET))
    if overrides:
        for (ticket, key), value in overrides.items():
            a.loc[d.ticket_id == ticket, key] = value
    w = pd.Series(RULE["weights"])
    eligible = a.isin([MET, FAIL]).mul(w).sum(axis=1)
    d = d.copy()
    d["audit_score"] = 100 * a.eq(MET).mul(w).sum(axis=1) / eligible.replace(0, np.nan)
    d["coverage"] = (
        100 * a.isin([MET, FAIL]).sum(axis=1) / a.ne(NA).sum(axis=1).replace(0, np.nan)
    )
    return d, a


def pct(x, y):
    return 100 * x / y if y else np.nan


def compliance(s):
    return pct(s.eq(MET).sum(), s.isin([MET, "Breach", FAIL]).sum())


def scope(d, start, end):
    return (
        d[d.created.between(start, end, inclusive="left")],
        d[d.resolved.between(start, end, inclusive="left")],
        d[(d.created < end) & (d.resolved.isna() | (d.resolved >= end))],
    )


def metrics(d, start, end):
    c, r, b = scope(d, start, end)
    return pd.Series(
        {
            "Created": len(c),
            "Resolved": len(r),
            "Open": len(b),
            "Pending": b.status.eq("Pending").sum(),
            "Burn rate %": pct(len(r), len(c)),
            "MTTR h": r.resolution_h.mean(),
            "MTTA h": c.response_h.mean(),
            "Response SLA %": compliance(c.response_sla),
            "Resolution SLA %": compliance(c.resolution_sla),
            "Audit %": c.audit_score.mean(),
            "Reopen %": pct((c.reopens > 0).sum(), c.reopens.count()),
            "CSAT / 5": c.csat.mean(),
        }
    )
