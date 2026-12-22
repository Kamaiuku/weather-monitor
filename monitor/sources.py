"""Источники: Open-Meteo (API, JSON) и Wikipedia (HTML)."""
import hashlib, io, logging, re, time
from pathlib import Path
from typing import Any
import pandas as pd
import requests

log = logging.getLogger(__name__)

class SourceError(Exception):
    """Данные получить или разобрать не удалось."""

def valid_city(name: str) -> str:
    name = name.strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z \-]{1,40}", name):
        raise SourceError("Название города: латиница, от 2 символов")
    return name

def fetch(url: str, cfg: dict[str, Any], params: dict[str, Any] | None = None) -> str:
    full = requests.Request("GET", url, params=params).prepare().url or url
    cache = Path(cfg["cache_dir"]) / hashlib.sha256(full.encode()).hexdigest()
    if cache.exists() and time.time() - cache.stat().st_mtime < cfg["cache_ttl"]:
        return cache.read_text(encoding="utf-8")
    for attempt in range(1, cfg["retries"] + 1):
        try:
            r = requests.get(full, timeout=cfg["timeout"], headers={"User-Agent": "weather-monitor/1.0 (study)"})
            r.raise_for_status()
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(r.text, encoding="utf-8")
            return r.text
        except requests.RequestException as e:
            log.warning("Попытка %d/%d: %s", attempt, cfg["retries"], e)
            if attempt < cfg["retries"]:
                time.sleep(2 ** (attempt - 1))
    if cache.exists():
        log.warning("Нет сети, использую устаревший кэш: %s", url)
        return cache.read_text(encoding="utf-8")
    raise SourceError(f"Источник недоступен: {url}")

def _json(text: str) -> dict[str, Any]:
    import json
    try:
        data = json.loads(text)
    except ValueError as e:
        raise SourceError("Ответ не является JSON") from e
    if not isinstance(data, dict):
        raise SourceError("Неожиданный формат JSON")
    return data

def geocode(name: str, cfg: dict[str, Any]) -> tuple[float, float]:
    data = _json(fetch("https://geocoding-api.open-meteo.com/v1/search", cfg, {"name": name, "count": 1}))
    try:
        hit = data["results"][0]
        return float(hit["latitude"]), float(hit["longitude"])
    except (KeyError, IndexError, TypeError, ValueError) as e:
        raise SourceError(f"Город не найден: {name}") from e

def weather(lat: float, lon: float, cfg: dict[str, Any]) -> list[tuple[str, float | None, float | None]]:
    data = _json(fetch("https://api.open-meteo.com/v1/forecast", cfg, {
        "latitude": lat, "longitude": lon, "timezone": "auto", "past_days": cfg["past_days"],
        "forecast_days": 1, "daily": "temperature_2m_mean,precipitation_sum"}))
    try:
        d = data["daily"]
        rows = zip(d["time"], d["temperature_2m_mean"], d["precipitation_sum"], strict=True)
        return [(a, x, p) for a, x, p in rows
                if (x is None or -90 <= x <= 60) and (p is None or p >= 0)]
    except (KeyError, TypeError, ValueError) as e:
        raise SourceError("Неожиданный формат погоды") from e

def air(lat: float, lon: float, cfg: dict[str, Any]) -> list[tuple[str, float | None]]:
    data = _json(fetch("https://air-quality-api.open-meteo.com/v1/air-quality", cfg, {
        "latitude": lat, "longitude": lon, "timezone": "auto", "past_days": cfg["past_days"],
        "forecast_days": 1, "hourly": "pm2_5"}))
    try:
        h = data["hourly"]
        s = pd.Series(h["pm2_5"], index=[t[:10] for t in h["time"]], dtype=float)
    except (KeyError, TypeError, ValueError) as e:
        raise SourceError("Неожиданный формат качества воздуха") from e
    return [(str(day), float(v)) for day, v in s.groupby(level=0).mean().dropna().items()]

def _num(value: object) -> float | None:
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)", str(value).replace("−", "-"))
    return float(m.group(1)) if m else None

def parse_climate(html: str) -> list[tuple[int, float | None, float | None]]:
    try:
        tables = pd.read_html(io.StringIO(html), match="Daily mean", flavor="lxml")
    except ValueError as e:
        raise SourceError("Климатическая таблица не найдена") from e
    rows = {str(r[0]).lower(): r[1:13] for r in tables[0].itertuples(index=False)}
    temp = next((v for k, v in rows.items() if k.startswith("daily mean")), None)
    rain = next((v for k, v in rows.items() if k.startswith("average precipitation mm")
                 or k.startswith("average rainfall mm")), None)
    if temp is None or rain is None or len(temp) < 12:
        raise SourceError("В таблице нет нужных строк")
    return [(m + 1, _num(temp[m]), _num(rain[m])) for m in range(12)]

def climate(name: str, cfg: dict[str, Any]) -> list[tuple[int, float | None, float | None]]:
    return parse_climate(fetch(f"https://en.wikipedia.org/wiki/{name.replace(' ', '_')}", cfg))
