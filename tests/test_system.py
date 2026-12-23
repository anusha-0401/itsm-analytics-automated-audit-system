from io import BytesIO
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from src import core, predict, reports, store
from src.demo import generate


@pytest.fixture(scope="module")
def sample():
    return core.audit(core.transform(generate(600), "2026-01-01")[0])


def test_generator():
    d = generate(300)
    assert d.equals(generate(300)) and d.created.dt.month.nunique() == 12


def test_mapping():
    with pytest.raises(ValueError):
        core.transform(pd.DataFrame())


def test_invalid_and_duplicates():
    d = generate(110)
    d.loc[0, "created"] = pd.NaT
    clean, log = core.transform(pd.concat([d, d.tail(1)]), "2026-01-01")
    assert log["duplicate_ids"] == 1 and len(clean) == 109 and clean.duplicate.any()


def test_timezone():
    d = generate(1)
    clean, _ = core.transform(d, "2026-01-01")
    assert clean.created.iloc[0] == d.created.iloc[0] + pd.Timedelta(minutes=330)


def test_period():
    assert core.period("2025-02", "21 → 20") == (
        pd.Timestamp("2025-01-21"),
        pd.Timestamp("2025-02-21"),
    )


def test_clock():
    p = core.config("policy")
    p.update(calendar="business", holidays=["2025-01-06"])
    s = pd.Series([pd.Timestamp("2025-01-03 17:00")])
    assert core.elapsed(s, s + pd.Timedelta(hours=89), p)[0] == 2


def test_pause():
    raw = generate(1)
    raw["created"] = pd.Timestamp("2025-01-02")
    raw["first_response"] = raw.created + pd.Timedelta(hours=2)
    raw["pause_start"] = raw.created
    raw["pause_end"] = raw.created + pd.Timedelta(hours=1)
    raw["priority"] = "P2"
    assert core.transform(raw, "2026-01-01")[0].response_sla.iloc[0] == "Met"


def test_empty(sample):
    d = sample[0].iloc[:0]
    assert pd.isna(core.metrics(d, *core.period("2025-01"))["Burn rate %"])


def test_audit(sample):
    d = sample[0].copy()
    d["remarks"] = "Checked"
    d["item"] = "unknown"
    d["category"] = "Other"
    d["resolved"] = d.created
    _, a = core.audit(d, {(d.ticket_id.iloc[0], "quality"): core.MET})
    assert (
        a.quality.iloc[0] == core.MET
        and a.quality.iloc[1] == core.FAIL
        and a.category.eq(core.REVIEW).all()
    )


def test_database(sample):
    db = store.connect("sqlite://")
    store.load(db, sample[0], {})
    store.override(db, "T", "quality", core.MET)
    d, o = store.read(db)
    assert len(d) == 600 and o["T", "quality"] == core.MET


def test_actions():
    db = store.connect("sqlite://")
    row = dict(action_id="a", client="x", owner="x", issue="delay", target="2020-01-01")
    store.save(db, row)
    assert store.actions(db).overdue.iloc[0]
    store.save(db, dict(row, status="Complete"))
    assert not store.actions(db).overdue.any()


def test_leakage(sample):
    train, test = predict.split(sample[0])
    assert train.resolved.max() < test.created.min()
    assert set(predict.FEATURES) <= set(
        "client site ticket_type priority impact urgency source weekday hour".split()
    )


def test_sql(sample):
    db = store.connect("sqlite://")
    d = sample[0]
    store.load(db, d, {})
    results = [
        pd.read_sql(q, db)
        for q in Path("sql/portfolio.sql").read_text().split(";")
        if q.strip()
    ]
    assert len(results) >= 30
    k = core.metrics(d, pd.Timestamp("2025-01-01"), pd.Timestamp("2026-01-01")).drop(
        "Audit %"
    )
    assert [r.iloc[0, 0] for r in results[:11]] == pytest.approx(k.tolist())
    for r in results[11:23]:
        assert dict(r.values) == d[r.columns[0]].value_counts().to_dict()
    assert results[29].iloc[:, 1].sum() == len(d)
    assert results[29].iloc[:, 2].sum() == d.resolved.count()


def test_reports(sample):
    d, a = sample
    start, end = core.period("2025-12")
    pack = reports.tables(
        d,
        a[d.created >= start],
        start,
        end,
        core.period("2025-11"),
        False,
        store.actions(store.connect("sqlite://")),
    )
    wb = openpyxl.load_workbook(BytesIO(reports.excel(pack, "Demo")))
    assert len(wb.sheetnames) == 12 and wb["Flow"]._charts
    assert reports.pdf(pack, "Demo").startswith(b"%PDF")


def test_event_dates(sample):
    d = sample[0].iloc[:1].copy()
    d["created"] = pd.Timestamp("2025-01-31")
    d["resolved"] = pd.Timestamp("2025-02-03")
    jan = core.metrics(d, *core.period("2025-01"))
    feb = core.metrics(d, *core.period("2025-02"))
    assert (jan.Created, jan.Open, jan.Resolved) == (1, 1, 0)
    assert (feb.Created, feb.Open, feb.Resolved) == (0, 0, 1)


@pytest.mark.parametrize("ext", ["csv", "xlsx"])
def test_import(ext):
    raw = generate(20)
    buf = BytesIO()
    if ext == "csv":
        raw.to_csv(buf, index=False)
    else:
        raw.to_excel(buf, index=False)
    buf.seek(0)
    data = (pd.read_csv if ext == "csv" else pd.read_excel)(buf, dtype=str)
    data.loc[0, "first_response"] = "invalid"
    d, log = core.transform(data, "2026-01-01")
    assert (
        len(d) == 20
        and log["invalid_first_response"] == 1
        and pd.isna(d.first_response.iloc[0])
    )
