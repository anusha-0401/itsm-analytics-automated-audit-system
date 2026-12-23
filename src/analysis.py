import numpy as np
import pandas as pd

from .core import FAIL, MET, NA, REVIEW, RULE, compliance, metrics, scope
from .demo import CAT


def trend(d, start, end, cycle=False):
    offset = pd.Timedelta(days=20 if cycle else 0)
    edges = list(pd.date_range((start - offset).normalize(), end, freq="MS") + offset)
    edges = [start] + [e for e in edges if start < e < end] + [end]
    return (
        pd.DataFrame(
            {
                str(a.date()): metrics(d, a, b)
                for a, b in zip(edges, edges[1:], strict=False)
            }
        )
        .T.rename_axis("From")
        .reset_index()
    )


def scores(d, start, end, key):
    rows = {}
    for label, g in d.groupby(key):
        c, r, b = scope(g, start, end)
        if len(c) + len(r) + len(b):
            rows[label or "Unknown"] = dict(
                metrics(g, start, end),
                **{
                    "High impact": c.impact.eq(1).sum(),
                    "Workload %": 100
                    * len(c)
                    / max(1, d.created.between(start, end, inclusive="left").sum()),
                    "CSAT n": c.csat.count(),
                },
            )
    return pd.DataFrame(rows).T.rename_axis(key).reset_index().round(2)


def findings(a):
    return (
        pd.DataFrame(
            {
                k: {
                    "Met": x.eq(MET).sum(),
                    "Failed": x.eq(FAIL).sum(),
                    "Review": x.eq(REVIEW).sum(),
                    "N/A": x.eq(NA).sum(),
                    "Compliance %": compliance(x),
                    "Action": RULE["actions"][k],
                }
                for k, x in a.items()
            }
        )
        .T.rename_axis("Rule")
        .reset_index()
        .sort_values("Failed", ascending=False)
        .round(2)
    )


def pareto(s):
    t = (
        s.replace("", "Unknown")
        .value_counts()
        .rename_axis("Issue")
        .reset_index(name="Count")
    )
    t["Cumulative %"] = 100 * t.Count.cumsum() / max(len(s), 1)
    return t


def repeats(c):
    t = pareto(c.loc[c.ticket_type == "Incident", "subject"])
    t["Recommendation"] = (
        t.Issue.str.split(" / ")
        .str[0]
        .map({row[0]: row[-1] for row in CAT})
        .fillna("Review related tickets with the service owner")
    )
    return t[t.Count > 1].head(10)


def clusters(c):
    from sklearn.cluster import KMeans
    from sklearn.feature_extraction.text import TfidfVectorizer

    text = (
        (c.subject + " " + c.description)
        .str.lower()
        .str.replace("[^a-z ]", " ", regex=True)
    )
    if not text.str.contains(r"[a-z]{2}").any():
        return pd.DataFrame()
    v = TfidfVectorizer(max_features=3000)
    x = v.fit_transform(text)
    m = KMeans(n_clusters=min(10, len(np.unique(text))), random_state=42, n_init=3).fit(
        x
    )
    return pd.DataFrame(
        [
            {
                "Cluster": i,
                "Count": int((m.labels_ == i).sum()),
                "Keywords": ", ".join(
                    v.get_feature_names_out()[center.argsort()[::-1][:5]]
                ),
                "Example": text.iloc[np.where(m.labels_ == i)[0][0]],
            }
            for i, center in enumerate(m.cluster_centers_)
            if i in m.labels_
        ]
    ).sort_values("Count", ascending=False)


def ageing(b, end):
    from .core import BUCKETS

    return b.assign(
        age_h=(min(end, b.snapshot.max()) - b.created).dt.total_seconds() / 3600
    ).assign(
        bucket=lambda x: pd.cut(
            x.age_h, [-1, 24, 48, 120, 240, 360, 720, np.inf], labels=BUCKETS
        )
    )


def insights(current, prev, a, c):
    f = findings(a)
    out = [
        f"{current.Created:.0f} created and {current.Resolved:.0f} resolved. Open at cutoff: {current.Open:.0f}."
    ]
    for k in ["Resolution SLA %", "Audit %", "Reopen %"]:
        if pd.notna(current[k]):
            delta = current[k] - prev[k]
            out.append(
                f"{k[:-2]}: {current[k]:.1f}%"
                + (f" ({delta:+.1f} points vs prior)." if pd.notna(delta) else ".")
            )
    if f.Failed.sum():
        row = f.iloc[0]
        out.append(f"{row.Rule}: {row.Failed} failed checks. {row.Action}.")
    t = repeats(c)
    if len(t):
        out.append(
            f"{t.iloc[0].Issue} ({t.iloc[0].Count} incidents). {t.iloc[0].Recommendation}."
        )
    if current.Pending:
        out.append(
            f"{current.Pending:.0f} pending at cutoff. Confirm owners and next updates."
        )
    return out
