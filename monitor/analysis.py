import sqlite3
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

def load(con: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql("""SELECT c.name city, w.day, w.temp, w.precip, a.pm25, n.temp norm
        FROM weather w JOIN cities c ON c.id=w.city_id
        LEFT JOIN air_quality a ON a.city_id=w.city_id AND a.day=w.day
        LEFT JOIN climate_norms n ON n.city_id=w.city_id AND n.month=CAST(substr(w.day,6,2) AS INTEGER)
        ORDER BY c.name, w.day""", con, parse_dates=["day"])

def rolling(df: pd.DataFrame, window: int = 7) -> pd.Series:
    return df.groupby("city")["temp"].transform(lambda s: s.rolling(window, min_periods=1).mean())

def outliers(df: pd.DataFrame, z: float = 2.0) -> pd.DataFrame:
    g = df.groupby("city")["temp"]
    score = (df["temp"] - g.transform("mean")) / g.transform("std")
    return df[score.abs() > z]

def summary(df: pd.DataFrame) -> pd.DataFrame:
    s = df.groupby("city").agg(temp=("temp", "mean"), precip=("precip", "sum"),
                               pm25=("pm25", "mean"), norm=("norm", "mean"))
    s["anomaly"] = s["temp"] - s["norm"]
    return s.astype(float).round(1)

def plots(df: pd.DataFrame, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    s = summary(df)
    data = [("temperature.png", "Среднесуточная температура, °C", df.pivot(index="day", columns="city", values="temp"), "line"),
            ("rolling.png", "Скользящее среднее за 7 дней, °C", df.assign(r=rolling(df)).pivot(index="day", columns="city", values="r"), "line"),
            ("precipitation.png", "Сумма осадков, мм", s["precip"], "bar")]
    paths = []
    for name, title, frame, kind in data:
        ax = frame.plot(kind=kind, figsize=(10, 5), title=title)
        ax.figure.tight_layout()
        ax.figure.savefig(out / name)
        plt.close(ax.figure)
        paths.append(out / name)
    return paths
