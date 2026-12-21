import argparse, logging, os, time
from pathlib import Path
from typing import Any
from . import config, db, sources

log = logging.getLogger("monitor")

def add(con: Any, cfg: dict[str, Any], name: str) -> None:
    db.add_city(con, name, *sources.geocode(name, cfg))

def update(con: Any, cfg: dict[str, Any]) -> int:
    """Обновляет все источники; сбой одного не останавливает остальные. Возвращает число ошибок."""
    if not db.cities(con):
        for name in cfg["cities"]:
            try:
                add(con, cfg, name)
            except sources.SourceError as e:
                log.error("%s: %s", name, e)
    errors = 0
    for cid, name, lat, lon in db.cities(con):
        jobs = [("weather", lambda: sources.weather(lat, lon, cfg)),
                ("air_quality", lambda: sources.air(lat, lon, cfg)),
                ("climate_norms", lambda: sources.climate(name, cfg))]
        for table, job in jobs:
            try:
                db.save(con, table, cid, job())
            except sources.SourceError as e:
                log.error("%s/%s: %s", name, table, e)
                errors += 1
    return errors

def main() -> int:
    logging.basicConfig(level=logging.INFO)
    cfg = config.load()
    con = db.connect(cfg["db_path"])
    errors = update(con, cfg)
    count = con.execute("SELECT COUNT(*) FROM weather").fetchone()[0]
    print(f"Записей о погоде в базе: {count}")
    con.close()
    return 1 if errors else 0
