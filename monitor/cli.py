import argparse, logging, os, time
from pathlib import Path
from typing import Any
from . import analysis, config, db, sources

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
    update(con, cfg)
    df = analysis.load(con)
    con.close()
    if df.empty:
        log.error("Нет данных")
        return 1
    print(analysis.summary(df).to_string())
    print(analysis.outliers(df)[["city", "day", "temp"]].to_string(index=False))
    print(*analysis.plots(df, Path("plots")), sep="\n")
    return 0
