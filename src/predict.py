import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    auc,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.preprocessing import OneHotEncoder

FEATURES = [
    "client",
    "site",
    "ticket_type",
    "priority",
    "impact",
    "urgency",
    "source",
    "weekday",
    "hour",
]


def split(d):
    d = d.sort_values("created")
    cutoff = d.created.quantile(0.8)
    # Require known outcomes before the boundary, including for late resolutions.
    known = d.resolution_sla.isin(["Met", "Breach"])
    return d[known & (d.resolved < cutoff)], d[known & (d.created >= cutoff)]


def train(d):
    train, test = split(d)
    y = train.resolution_sla.eq("Breach")
    actual = test.resolution_sla.eq("Breach")
    if min(y.nunique(), actual.nunique()) < 2 or len(test) < 20:
        raise ValueError(
            "Select a longer period with both SLA outcomes and at least 20 scored holdout tickets."
        )
    encoder = OneHotEncoder(handle_unknown="ignore")

    def features(frame):
        return frame[FEATURES].astype(str)

    x = encoder.fit_transform(features(train))
    z = encoder.transform(features(test))
    results = []
    for name, m in [
        ("Logistic", LogisticRegression(max_iter=500)),
        (
            "Forest",
            RandomForestClassifier(
                n_estimators=65, min_samples_leaf=10, random_state=42
            ),
        ),
        ("Boosting", GradientBoostingClassifier(n_estimators=60, random_state=42)),
    ]:
        m.fit(x, y)
        prob = m.predict_proba(z)[:, 1]
        pred = prob >= 0.5
        precision, recall, _ = precision_recall_curve(actual, prob)
        results.append(
            dict(
                Model=name,
                Train=len(y),
                Test=len(actual),
                Accuracy=accuracy_score(actual, pred),
                Precision=precision_score(actual, pred, zero_division=0),
                Recall=recall_score(actual, pred),
                F1=f1_score(actual, pred),
                ROC_AUC=roc_auc_score(actual, prob),
                PR_AUC=auc(recall, precision),
                Matrix=str(confusion_matrix(actual, pred).tolist()),
            )
        )
    importance = pd.Series(
        m.feature_importances_, index=encoder.get_feature_names_out()
    ).nlargest(12)
    risk = d.loc[
        d.resolved.isna() & d.resolution_sla.eq("Running"),
        ["ticket_id", "priority", "technician"],
    ].copy()
    if len(risk):
        risk["Probability"] = m.predict_proba(
            encoder.transform(features(d.loc[risk.index]))
        )[:, 1]
        risk["Risk"] = np.select(
            [risk.Probability >= 0.5, risk.Probability >= 0.25],
            ["High", "Medium"],
            "Low",
        )
        risk["Action"] = risk.Risk.map(
            {
                "High": "Escalate to shift lead",
                "Medium": "Confirm owner and next checkpoint",
                "Low": "Monitor deadline",
            }
        )
        risk = risk.sort_values("Probability", ascending=False)
    return pd.DataFrame(results).round(4), importance, risk


def forecast(d):
    s = d.set_index("created").resample("D").size()
    if len(s) < 60:
        raise ValueError("At least 60 days of observations required.")

    def project(history):
        future = pd.date_range(history.index[-1] + pd.Timedelta(days=1), periods=30)
        return pd.DataFrame(
            {
                "Weekday": history.tail(56)
                .groupby(history.tail(56).index.weekday)
                .mean()
                .loc[future.weekday]
                .values,
                "Baseline": history.tail(28).mean(),
            },
            index=future,
        )

    error = project(s.iloc[:-30]).sub(s.iloc[-30:], axis=0)
    return project(s), pd.DataFrame(
        {"MAE": error.abs().mean(), "RMSE": (error**2).mean() ** 0.5}
    ).round(2)
