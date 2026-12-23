import json
import os

import pandas as pd
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import StaticPool

from .core import DATES, transform
from .demo import generate

ACTION = [
    "action_id",
    "client",
    "issue",
    "parameter",
    "root_cause",
    "corrective",
    "preventive",
    "owner",
    "priority",
    "target",
    "status",
    "completion",
    "remarks",
]


def memory_database(source=None):
    """Create an independent SQLite connection for each Streamlit session."""
    db = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    if source is None:
        initialize(db)
    else:
        with source.connect() as original, db.connect() as target:
            original.connection.driver_connection.backup(
                target.connection.driver_connection
            )
    return db


def connect(url=None):
    db = create_engine(url or os.getenv("ITSM_DB", "sqlite:///database/service.db"))
    return initialize(db)


def initialize(db):
    with db.begin() as c:
        for query in [
            "create table if not exists actions ("
            + ", ".join(
                x + " text" + (" primary key" if x == "action_id" else "")
                for x in ACTION
            )
            + ")",
            "create table if not exists overrides(ticket_id text,parameter text,result text,primary key(ticket_id,parameter))",
            "create table if not exists runs(run_at text default current_timestamp,summary text)",
        ]:
            c.exec_driver_sql(query)
    return db


def load(db, d, log):
    with db.begin() as c:
        d.to_sql("incoming", c, index=False, if_exists="replace", chunksize=1000)
        c.exec_driver_sql("drop table if exists tickets")
        c.exec_driver_sql("alter table incoming rename to tickets")
        c.exec_driver_sql("create unique index ticket_key on tickets(ticket_id)")
        c.exec_driver_sql("delete from overrides")
        c.execute(
            text("insert into runs(summary) values (:log)"), dict(log=json.dumps(log))
        )


def bootstrap(db, export=False):
    if export or not inspect(db).has_table("tickets"):
        raw = generate()
        d, log = transform(raw, "2026-01-01")
        load(db, d, log)
        if export:
            raw[d.filter(regex="_(sla|target)$").columns] = d.filter(
                regex="_(sla|target)$"
            )
            raw.sample(250, random_state=42).to_csv(
                "data/sample/tickets.csv", index=False
            )
            raw.to_csv("data/tickets.csv", index=False)
            raw.to_excel("data/tickets.xlsx", index=False, engine="openpyxl")
            print(log)


def read(db):
    d = pd.read_sql("tickets", db, parse_dates=DATES + ["snapshot"])
    with db.connect() as c:
        return d, {
            (t, p): v for t, p, v in c.exec_driver_sql("select * from overrides")
        }


def override(db, ticket, key, value):
    with db.begin() as c:
        c.exec_driver_sql(
            "insert or replace into overrides values(?,?,?)", (ticket, key, value)
        )


def save(db, row):
    if not all(row.get(x) for x in ["action_id", "client", "issue", "owner", "target"]):
        raise ValueError("ID, client, issue, owner and target required")
    with db.begin() as c:
        c.exec_driver_sql(
            "insert or replace into actions values("
            + ",".join("?" for _ in ACTION)
            + ")",
            tuple(str(row.get(k, "")) for k in ACTION),
        )


def actions(db):
    t = pd.read_sql("actions", db)
    t["overdue"] = (
        pd.to_datetime(t.target) < pd.Timestamp.today().normalize()
    ) & t.status.ne("Complete")
    return t


if __name__ == "__main__":
    bootstrap(connect(), True)
