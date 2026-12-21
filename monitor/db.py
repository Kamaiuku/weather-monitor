import sqlite3
from pathlib import Path
from typing import Any, Iterable

MIGRATIONS = Path(__file__).parent.parent / "migrations"

def connect(path: str) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys = ON")
    version = con.execute("PRAGMA user_version").fetchone()[0]
    for n, file in enumerate(sorted(MIGRATIONS.glob("*.sql")), 1):
        if n > version:
            con.executescript(f"BEGIN;{file.read_text()};PRAGMA user_version={n};COMMIT;")
    return con

def add_city(con: sqlite3.Connection, name: str, lat: float, lon: float) -> None:
    with con:
        con.execute("INSERT OR IGNORE INTO cities(name,lat,lon) VALUES(?,?,?)", (name, lat, lon))

def cities(con: sqlite3.Connection) -> list[tuple[int, str, float, float]]:
    return con.execute("SELECT id,name,lat,lon FROM cities ORDER BY name").fetchall()

def remove_city(con: sqlite3.Connection, name: str) -> bool:
    with con:
        return con.execute("DELETE FROM cities WHERE name=?", (name,)).rowcount > 0

def save(con: sqlite3.Connection, table: str, city_id: int, rows: Iterable[tuple[Any, ...]]) -> None:
    if table not in {"weather", "air_quality", "climate_norms"}:
        raise ValueError(table)
    with con:
        for row in rows:
            marks = ",".join("?" * (len(row) + 1))
            con.execute(f"INSERT OR REPLACE INTO {table} VALUES({marks})", (city_id, *row))
