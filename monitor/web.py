"""Веб-панель: python -m monitor.web"""
import base64
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from . import analysis, config, db


def page(db_path: str) -> str:
    con = db.connect(db_path)
    try:
        df = analysis.load(con)
    finally:
        con.close()
    head = ("<!doctype html><meta charset='utf-8'><title>Погода</title>"
            "<style>body{font-family:sans-serif;max-width:1000px;margin:auto;padding:16px}"
            "img{max-width:100%}td,th{padding:6px 12px;border:1px solid #ccc}"
            "table{border-collapse:collapse}</style><h1>Погода и качество воздуха</h1>")
    if df.empty:
        return head + "<p>Нет данных. Выполните: python -m monitor update</p>"
    table = analysis.summary(df).rename(columns={
        "temp": "Температура, °C", "precip": "Осадки, мм", "pm25": "PM2.5",
        "norm": "Норма, °C", "anomaly": "Отклонение, °C"}).rename_axis("Город").reset_index()
    with tempfile.TemporaryDirectory() as tmp:
        images = "".join(
            f"<img src='data:image/png;base64,{base64.b64encode(p.read_bytes()).decode()}'>"
            for p in analysis.plots(df, Path(tmp)))
    return head + table.to_html(index=False, na_rep="нет") + images


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path != "/":
            self.send_error(404)
            return
        body = page(config.load()["db_path"]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print("Панель: http://127.0.0.1:8765 (остановить: Ctrl+C)")
    try:
        HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
