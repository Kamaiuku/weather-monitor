import argparse, logging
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

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="monitor", description="Мониторинг погоды и качества воздуха")
    p.add_argument("--config", default="config.toml")
    sub = p.add_subparsers(dest="cmd", required=True)
    for cmd in ("add-city", "remove-city"):
        sub.add_parser(cmd).add_argument("name", help="название латиницей")
    for cmd in ("list-cities", "update", "report", "outliers"):
        sub.add_parser(cmd)
    sub.add_parser("plot").add_argument("--out", default="plots")
    sub.add_parser("export").add_argument("--out", default="export.csv")
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = config.load(a.config)
    con = db.connect(cfg["db_path"])
    try:
        if a.cmd == "add-city":
            add(con, cfg, a.name)
        elif a.cmd == "remove-city":
            return 0 if db.remove_city(con, a.name) else 1
        elif a.cmd == "list-cities":
            for _, name, lat, lon in db.cities(con):
                print(f"{name}: {lat}, {lon}")
        elif a.cmd == "update":
            return 1 if update(con, cfg) else 0
        else:
            df = analysis.load(con)
            if df.empty:
                log.error("Нет данных, сначала выполните update")
                return 1
            if a.cmd == "report":
                print(analysis.summary(df).to_string())
            elif a.cmd == "outliers":
                print(analysis.outliers(df)[["city", "day", "temp"]].to_string(index=False))
            elif a.cmd == "plot":
                print(*analysis.plots(df, Path(a.out)), sep="\n")
            elif a.cmd == "export":
                df.to_csv(a.out, index=False)
    except sources.SourceError as e:
        log.error("%s", e)
        return 1
    finally:
        con.close()
    return 0
