# Мониторинг погоды и качества воздуха

Пять городов: температура, осадки, PM2.5 (Open-Meteo API) и климатические нормы (HTML-таблицы Wikipedia).

## Установка и запуск
Нужен Python 3.11+.

    pip install -r requirements.txt
    python -m monitor update

## Команды
    python -m monitor add-city Pavlodar
    python -m monitor remove-city Pavlodar
    python -m monitor list-cities
    python -m monitor report
    python -m monitor outliers
    python -m monitor plot --out plots
    python -m monitor export --out export.csv
    python -m monitor notify      # TELEGRAM_TOKEN и TELEGRAM_CHAT_ID в переменных окружения
    python -m monitor schedule --minutes 60
    python -m monitor.web         # http://127.0.0.1:8765

Тесты: `pytest --cov=monitor`

Docker: `docker build -t weather .`, затем `docker run -v "$PWD/data:/app/data" weather`

## Архитектура
```mermaid
flowchart LR
  API[Open-Meteo API] --> S[sources: кэш, повторы]
  W[Wikipedia HTML] --> S
  S --> DB[(SQLite)]
  DB --> A[analysis: pandas, matplotlib]
  CLI[cli] --> S
  CLI --> A
  A --> O[отчёт, графики, CSV, Telegram]
```
Таблицы `weather`, `air_quality`, `climate_norms` ссылаются на `cities`. Миграции: файлы в `migrations/`, номер версии в `PRAGMA user_version`.
