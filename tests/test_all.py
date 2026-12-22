import json
import pytest, requests
from monitor import analysis, cli, db, sources

CFG = {"cache_ttl": 100, "timeout": 1, "retries": 3, "past_days": 2, "cities": ["A"]}
HTML = "<table>" + "".join(f"<tr><td>{n}</td>" + f"<td>{v}</td>" * 13 + "</tr>" for n, v in
    [("Daily mean °C (°F)", "−5.5 (22.1)"), ("Average precipitation mm (inches)", "20 (0.8)")]) + "</table>"

@pytest.fixture
def cfg(tmp_path):
    return CFG | {"cache_dir": str(tmp_path / "c"), "db_path": str(tmp_path / "w.db")}

@pytest.fixture
def con(cfg):
    c = db.connect(cfg["db_path"]); db.add_city(c, "A", 1, 2); yield c; c.close()

class Resp:
    text = "ok"
    def raise_for_status(self): pass

def reply(mp, data):
    mp.setattr(sources, "fetch", lambda *a, **k: data if isinstance(data, str) else json.dumps(data))

def test_retry_then_cache(cfg, monkeypatch):
    calls = []
    def get(*a, **k):
        calls.append(1)
        if len(calls) < 2: raise requests.Timeout()
        return Resp()
    monkeypatch.setattr(requests, "get", get); monkeypatch.setattr(sources.time, "sleep", lambda s: None)
    assert sources.fetch("http://x", cfg) == sources.fetch("http://x", cfg) == "ok"
    assert len(calls) == 2

def test_network_failure(cfg, monkeypatch):
    def get(*a, **k): raise requests.ConnectionError()
    monkeypatch.setattr(requests, "get", get); monkeypatch.setattr(sources.time, "sleep", lambda s: None)
    with pytest.raises(sources.SourceError): sources.fetch("http://x", cfg)

@pytest.mark.parametrize("bad", ["<html>", "[1]", "{}"])
def test_bad_format(cfg, monkeypatch, bad):
    reply(monkeypatch, bad)
    with pytest.raises(sources.SourceError): sources.weather(1, 2, cfg)

def test_apis(cfg, monkeypatch):
    reply(monkeypatch, {"results": [{"latitude": 1, "longitude": 2}],
        "daily": {"time": ["2026-01-01"], "temperature_2m_mean": [3], "precipitation_sum": [0]},
        "hourly": {"time": ["2026-01-01T00:00", "2026-01-01T01:00"], "pm2_5": [10, 20]}})
    assert sources.geocode("A", cfg) == (1, 2)
    assert sources.weather(1, 2, cfg) == [("2026-01-01", 3, 0)]
    assert sources.air(1, 2, cfg) == [("2026-01-01", 15)]

def test_parse_climate():
    assert sources.parse_climate(HTML)[0] == (1, -5.5, 20)

def test_parse_climate_missing():
    with pytest.raises(sources.SourceError): sources.parse_climate("<table><tr><td>1</td></tr></table>")

def test_migrations_once(cfg, con):
    assert db.connect(cfg["db_path"]).execute("PRAGMA user_version").fetchone()[0] == 2

def test_no_duplicates_and_cascade(con):
    for t in (1, 2): db.save(con, "weather", 1, [("2026-01-01", t, 0)])
    assert con.execute("SELECT temp FROM weather").fetchall() == [(2,)]
    assert db.remove_city(con, "A") and not con.execute("SELECT * FROM weather").fetchall()

def test_bad_table(con):
    with pytest.raises(ValueError): db.save(con, "x", 1, [])

def fill(con):
    db.save(con, "weather", 1, [(f"2026-01-{d:02}", 30 if d == 10 else 0, 1) for d in range(1, 11)])
    db.save(con, "climate_norms", 1, [(1, -1, 5)])

def test_analysis(con):
    fill(con); df = analysis.load(con)
    assert len(analysis.outliers(df)) == 1
    assert analysis.rolling(df).iloc[-1] == pytest.approx(30 / 5)
    assert analysis.summary(df).loc["A", "anomaly"] == 4

def test_plots(con, tmp_path):
    fill(con)
    assert all(p.stat().st_size for p in analysis.plots(analysis.load(con), tmp_path / "p"))

def test_update_survives_errors(con, cfg, monkeypatch):
    reply(monkeypatch, "{}")
    assert cli.update(con, cfg) == 3

def test_notify(monkeypatch):
    monkeypatch.delenv("TELEGRAM_TOKEN", raising=False)
    assert not cli.notify("x", 1)
    monkeypatch.setenv("TELEGRAM_TOKEN", "t"); monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    monkeypatch.setattr(requests, "post", lambda *a, **k: Resp())
    assert cli.notify("x", 1)

def test_cli(con, cfg, monkeypatch, tmp_path):
    monkeypatch.setattr(cli.config, "load", lambda p: cfg)
    assert cli.main(["report"]) == 1
    fill(con)
    for args in (["report"], ["outliers"], ["list-cities"], ["plot", "--out", str(tmp_path / "p")],
                 ["export", "--out", str(tmp_path / "e.csv")], ["remove-city", "A"]):
        assert cli.main(args) == 0


def test_valid_city():
    assert sources.valid_city(" Pavlodar ") == "Pavlodar"
    for bad in ("", "1", "123", "A", "x;drop"):
        with pytest.raises(sources.SourceError): sources.valid_city(bad)

def test_stale_cache_without_network(cfg, monkeypatch):
    def get(*a, **k): raise requests.ConnectionError()
    monkeypatch.setattr(requests, "get", get); monkeypatch.setattr(sources.time, "sleep", lambda s: None)
    cache = sources.Path(cfg["cache_dir"]); cache.mkdir(parents=True)
    import hashlib; url = requests.Request("GET", "http://x").prepare().url
    (cache / hashlib.sha256(url.encode()).hexdigest()).write_text("old")
    assert sources.fetch("http://x", cfg | {"cache_ttl": -1}) == "old"

def test_unrealistic_values_dropped(cfg, monkeypatch):
    reply(monkeypatch, {"daily": {"time": ["a", "b", "c"], "temperature_2m_mean": [3, 500, 4],
                                  "precipitation_sum": [0, 0, -1]}})
    assert sources.weather(1, 2, cfg) == [("a", 3, 0)]

def test_web_page(con, cfg):
    from monitor import web
    assert "Нет данных" in web.page(cfg["db_path"])
    fill(con)
    html = web.page(cfg["db_path"])
    assert html.count("<img") == 3 and "<table" in html

def test_config_load(tmp_path):
    from monitor import config
    f = tmp_path / "c.toml"; f.write_text('db_path = "x"\n')
    assert config.load(str(f)) == {"db_path": "x"}

def test_cities_from_config_added(con, cfg, monkeypatch):
    monkeypatch.setattr(sources, "geocode", lambda *a: (1.0, 2.0))
    reply(monkeypatch, "{}")
    cli.update(con, cfg | {"cities": ["A", "Bb"]})
    assert [c[1] for c in db.cities(con)] == ["A", "Bb"]
