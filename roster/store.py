"""SQLite storage for master data, leaves and saved rosters.

Everything an operations manager configures lives in the database, so new
brands, processes, employees and rules can be added from the UI without
changing code.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager

import pandas as pd

from . import sample_data as sd

DB_PATH = os.environ.get("ROSTER_DB_PATH", os.path.join(os.path.dirname(__file__), "..", "data", "roster.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS pods (
    pod TEXT PRIMARY KEY,
    pod_lead TEXT
);
CREATE TABLE IF NOT EXISTS processes (
    process TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT
);
CREATE TABLE IF NOT EXISTS employees (
    employee TEXT PRIMARY KEY,
    pod TEXT NOT NULL,
    weekly_offs INTEGER NOT NULL DEFAULT 1,
    preferred_off TEXT DEFAULT '',
    max_consecutive INTEGER NOT NULL DEFAULT 6,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS brands (
    brand TEXT PRIMARY KEY,
    pod TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS requirements (
    brand TEXT NOT NULL,
    process TEXT NOT NULL,
    calendar TEXT NOT NULL,
    min_staff INTEGER NOT NULL DEFAULT 1,
    workload REAL NOT NULL DEFAULT 0.5,
    PRIMARY KEY (brand, process)
);
CREATE TABLE IF NOT EXISTS assignments (
    employee TEXT NOT NULL,
    brand TEXT NOT NULL,
    process TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'Primary',
    PRIMARY KEY (employee, brand, process)
);
CREATE TABLE IF NOT EXISTS holidays (
    date TEXT PRIMARY KEY,
    name TEXT
);
CREATE TABLE IF NOT EXISTS leaves (
    employee TEXT NOT NULL,
    date TEXT NOT NULL,
    type TEXT NOT NULL,
    note TEXT DEFAULT '',
    PRIMARY KEY (employee, date)
);
CREATE TABLE IF NOT EXISTS rosters (
    month TEXT NOT NULL,
    employee TEXT NOT NULL,
    date TEXT NOT NULL,
    status TEXT NOT NULL,
    duties TEXT DEFAULT '',
    PRIMARY KEY (month, employee, date)
);
"""

TABLE_KEYS = {
    "pods": ["pod"],
    "processes": ["process"],
    "employees": ["employee"],
    "brands": ["brand"],
    "requirements": ["brand", "process"],
    "assignments": ["employee", "brand", "process"],
    "holidays": ["date"],
    "leaves": ["employee", "date"],
}


@contextmanager
def connect(path: str | None = None):
    path = path or DB_PATH
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    con = sqlite3.connect(path)
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init_db(path: str | None = None, force: bool = False) -> None:
    """Create tables; load the sample dataset if the database is empty (or force=True)."""
    with connect(path) as con:
        con.executescript(SCHEMA)
        empty = con.execute("SELECT COUNT(*) FROM employees").fetchone()[0] == 0
        if not (empty or force):
            return
        for t in list(TABLE_KEYS) + ["rosters"]:
            con.execute(f"DELETE FROM {t}")
        con.executemany("INSERT INTO pods VALUES (?,?)", sd.PODS)
        con.executemany("INSERT INTO processes VALUES (?,?,?)", sd.PROCESSES)
        con.executemany(
            "INSERT INTO employees (employee,pod,weekly_offs,preferred_off,max_consecutive,active) VALUES (?,?,?,?,?,1)",
            sd.EMPLOYEES,
        )
        brand_procs: dict[str, list[str]] = {}
        for brand, pod, reqs in sd.BRANDS:
            con.execute("INSERT INTO brands VALUES (?,?)", (brand, pod))
            brand_procs[brand] = [r[0] for r in reqs]
            for proc, cal, mn, load in reqs:
                con.execute("INSERT INTO requirements VALUES (?,?,?,?,?)", (brand, proc, cal, mn, load))
        rows = []
        for role, src in (("Primary", sd.PRIMARY), ("Backup", sd.BACKUP)):
            for emp, brand, proc in src:
                procs = brand_procs[brand] if proc == "*" else [proc]
                for p in procs:
                    rows.append((emp, brand, p, role))
        # Pod leads can step in for any brand in their pod as a last-resort backup.
        for pod, lead in sd.PODS:
            for brand, bpod, reqs in sd.BRANDS:
                if bpod == pod:
                    for r in reqs:
                        rows.append((lead, brand, r[0], "Pod lead"))
        con.executemany("INSERT OR IGNORE INTO assignments VALUES (?,?,?,?)", rows)
        con.executemany("INSERT INTO holidays VALUES (?,?)", sd.HOLIDAYS)
        con.executemany("INSERT INTO leaves VALUES (?,?,?,?)", sd.LEAVES)
        # pre-built rosters for the sample months, so the app opens instantly
        seed_dir = os.path.join(os.path.dirname(__file__), "seed_rosters")
        if os.path.isdir(seed_dir):
            for f in sorted(os.listdir(seed_dir)):
                if f.endswith(".csv"):
                    r = pd.read_csv(seed_dir + "/" + f, keep_default_na=False)
                    con.executemany("INSERT INTO rosters VALUES (?,?,?,?,?)",
                                    [(f[:-4], x.employee, x.date, x.status, x.duties) for x in r.itertuples()])


def load_table(name: str, path: str | None = None) -> pd.DataFrame:
    with connect(path) as con:
        return pd.read_sql_query(f"SELECT * FROM {name}", con)


def save_table(name: str, df: pd.DataFrame, path: str | None = None) -> None:
    """Replace a master-data table with the edited dataframe."""
    keys = TABLE_KEYS[name]
    df = df.dropna(subset=keys)
    for k in keys:
        df = df[df[k].astype(str).str.strip() != ""]
    df = df.drop_duplicates(subset=keys, keep="last")
    with connect(path) as con:
        con.execute(f"DELETE FROM {name}")
        if len(df):
            cols = ",".join(df.columns)
            q = ",".join("?" * len(df.columns))
            con.executemany(f"INSERT INTO {name} ({cols}) VALUES ({q})", df.itertuples(index=False, name=None))


def load_all(path: str | None = None) -> dict[str, pd.DataFrame]:
    return {t: load_table(t, path) for t in TABLE_KEYS}


def save_roster(month: str, roster: pd.DataFrame, path: str | None = None) -> None:
    """roster columns: employee, date, status, duties"""
    with connect(path) as con:
        con.execute("DELETE FROM rosters WHERE month=?", (month,))
        con.executemany(
            "INSERT INTO rosters VALUES (?,?,?,?,?)",
            [(month, r.employee, str(r.date), r.status, r.duties) for r in roster.itertuples()],
        )


def load_roster(month: str, path: str | None = None) -> pd.DataFrame | None:
    with connect(path) as con:
        df = pd.read_sql_query(
            "SELECT employee,date,status,duties FROM rosters WHERE month=?", con, params=(month,)
        )
    return df if len(df) else None
