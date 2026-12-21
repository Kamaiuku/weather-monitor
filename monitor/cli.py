import logging
from . import config, sources

def main() -> int:
    logging.basicConfig(level=logging.INFO)
    cfg = config.load()
    for name in cfg["cities"]:
        try:
            lat, lon = sources.geocode(name, cfg)
            day, temp, rain = sources.weather(lat, lon, cfg)[-1]
            print(f"{name}: {day}, {temp} °C, {rain} мм")
        except sources.SourceError as e:
            logging.error("%s: %s", name, e)
    return 0
