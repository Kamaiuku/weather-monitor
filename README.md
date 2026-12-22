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

Тесты: `pytest --cov=monitor`

Docker: `docker build -t weather .`, затем `docker run -v "$PWD/data:/app/data" weather`

## Архитектура
```mermaid
flowchart TD
  A[Open-Meteo API] --> S[sources.py: повторы, кэш]
  W[Wikipedia] --> S
  S --> D[(SQLite)]
  D --> N[analysis.py: pandas]
  N --> T[Терминал]
  N --> V[Веб-панель]
  N --> C[CSV]
  N --> G[Telegram]
  CLI[cli.py: команды] --> S
  CLI --> N
```

## Схема базы данных
```mermaid
erDiagram
  cities ||--o{ weather : has
  cities ||--o{ air_quality : has
  cities ||--o{ climate_norms : has
  cities { int id PK
    text name
    real lat
    real lon }
  weather { int city_id FK
    text day
    real temp
    real precip }
  air_quality { int city_id FK
    text day
    real pm25 }
  climate_norms { int city_id FK
    int month
    real temp
    real precip }
```
Миграции лежат в `migrations/`, версия базы хранится в `PRAGMA user_version`.

## Устойчивость
- Запрос повторяется до 3 раз с паузой 1 и 2 секунды.
- Ответы кэшируются на час; без сети используется последний сохранённый ответ.
- Сбой одного источника не останавливает остальные.
- Название города и значения погоды проверяются.
- Журнал пишется в `data/monitor.log`.
