import argparse, logging, os, time
from pathlib import Path
from typing import Any
import requests
from . import analysis, config, db, sources

log = logging.getLogger("monitor")

def add(con: Any, cfg: dict[str, Any], name: str) -> None:
    name = sources.valid_city(name)
    db.add_city(con, name, *sources.geocode(name, cfg))

def update(con: Any, cfg: dict[str, Any]) -> int:
    """Обновляет все источники; сбой одного не останавливает остальные. Возвращает число ошибок."""
    known = {c[1] for c in db.cities(con)}
    for name in cfg["cities"]:
        if name not in known:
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
                rows = job()
                db.save(con, table, cid, rows)
                log.info("%s/%s: сохранено %d", name, table, len(rows))
            except sources.SourceError as e:
                log.error("%s/%s: %s", name, table, e)
                errors += 1
    return errors

def notify(text: str, timeout: int) -> bool:
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        log.error("Не заданы TELEGRAM_TOKEN и TELEGRAM_CHAT_ID")
        return False
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": text}, timeout=timeout).raise_for_status()
    except requests.RequestException as e:
        log.error("Telegram: %s", type(e).__name__)  # без URL, в нём токен
        return False
    return True

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="monitor", description="Мониторинг погоды и качества воздуха")
    p.add_argument("--config", default="config.toml")
    sub = p.add_subparsers(dest="cmd", required=True)
    for cmd in ("add-city", "remove-city"):
        sub.add_parser(cmd).add_argument("name", help="название латиницей")
    for cmd in ("list-cities", "update", "report", "outliers", "notify"):
        sub.add_parser(cmd)
    sub.add_parser("plot").add_argument("--out", default="plots")
    sub.add_parser("export").add_argument("--out", default="export.csv")
    sub.add_parser("schedule").add_argument("--minutes", type=int, default=60)
    a = p.parse_args(argv)
    if Path(".env").exists():
        for line in Path(".env").read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep:
                os.environ[key.strip()] = value.strip().strip('"')
    Path("data").mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler("data/monitor.log", encoding="utf-8")])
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
        elif a.cmd == "schedule":
            while True:
                update(con, cfg)
                time.sleep(max(a.minutes * 60, cfg["cache_ttl"]))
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
            else:
                return 0 if notify(analysis.summary(df).to_string(), cfg["timeout"]) else 1
    except sources.SourceError as e:
        log.error("%s", e)
        return 1
    except KeyboardInterrupt:
        pass
    finally:
        con.close()
    return 0
