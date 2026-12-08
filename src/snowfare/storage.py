"""Histórico completo em SQLite (data/prices.db, fora do git)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from snowfare.providers.base import Offer

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    query_date TEXT NOT NULL,
    provider TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',
    offers INTEGER NOT NULL DEFAULT 0,
    errors INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id),
    queried_at TEXT NOT NULL,
    query_date TEXT NOT NULL,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    depart_date TEXT NOT NULL,
    return_date TEXT NOT NULL,
    price REAL NOT NULL,
    currency TEXT NOT NULL,
    airline TEXT,
    flight_number TEXT,
    stops INTEGER,
    duration_min INTEGER,
    link TEXT,
    provider TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_prices_dest_day ON prices(destination, query_date);
CREATE TABLE IF NOT EXISTS alerts_sent (
    key TEXT PRIMARY KEY,
    sent_at TEXT NOT NULL,
    destination TEXT NOT NULL,
    price REAL NOT NULL,
    reasons TEXT NOT NULL
);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def start_run(con, started_at: str, query_date: str, provider: str) -> int:
    cur = con.execute("INSERT INTO runs(started_at, query_date, provider) VALUES (?,?,?)",
                      (started_at, query_date, provider))
    con.commit()
    return cur.lastrowid


def finish_run(con, run_id: int, status: str, offers: int, errors: int) -> None:
    con.execute("UPDATE runs SET status=?, offers=?, errors=? WHERE id=?", (status, offers, errors, run_id))
    con.commit()


def insert_offers(con, run_id: int, queried_at: str, query_date: str, provider: str,
                  offers: list[Offer]) -> None:
    con.executemany(
        """INSERT INTO prices(run_id, queried_at, query_date, origin, destination, depart_date,
           return_date, price, currency, airline, flight_number, stops, duration_min, link, provider)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        [(run_id, queried_at, query_date, o.origin, o.destination, o.depart_date, o.return_date,
          o.price, o.currency, o.airline, o.flight_number, o.stops, o.duration_min, o.link, provider)
         for o in offers])
    con.commit()


def daily_mins(con, origin: str, currency: str) -> dict[str, list[tuple[str, float]]]:
    """{destino: [(dia_da_consulta, menor_preço), ...]} em ordem cronológica."""
    rows = con.execute(
        """SELECT destination, query_date, MIN(price) AS p FROM prices
           WHERE origin=? AND currency=? GROUP BY destination, query_date
           ORDER BY destination, query_date""", (origin, currency))
    out: dict[str, list[tuple[str, float]]] = {}
    for r in rows:
        out.setdefault(r["destination"], []).append((r["query_date"], r["p"]))
    return out


def offers_on(con, origin: str, currency: str, query_date: str) -> list[dict]:
    rows = con.execute(
        """SELECT * FROM prices WHERE origin=? AND currency=? AND query_date=?
           ORDER BY price""", (origin, currency, query_date))
    return [dict(r) for r in rows]


def latest_query_date(con, origin: str, currency: str) -> str | None:
    r = con.execute("SELECT MAX(query_date) AS d FROM prices WHERE origin=? AND currency=?",
                    (origin, currency)).fetchone()
    return r["d"] if r else None


def all_prices(con, origin: str, currency: str) -> list[dict]:
    rows = con.execute(
        """SELECT query_date, destination, depart_date, return_date, price, currency, airline,
                  stops, flight_number FROM prices WHERE origin=? AND currency=?
           ORDER BY query_date, destination, price""", (origin, currency))
    return [dict(r) for r in rows]


def alert_already_sent(con, key: str) -> bool:
    return con.execute("SELECT 1 FROM alerts_sent WHERE key=?", (key,)).fetchone() is not None


def mark_alert_sent(con, key: str, sent_at: str, destination: str, price: float, reasons: str) -> None:
    con.execute("INSERT OR IGNORE INTO alerts_sent VALUES (?,?,?,?,?)",
                (key, sent_at, destination, price, reasons))
    con.commit()
