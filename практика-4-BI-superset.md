# Практика 4. BI и предиктивная аналитика — вариант 1: Apache Superset в Docker

Стек: **генератор данных → ClickHouse (DWH) → Apache Superset (дашборды)**.

> Этот гайд — локальный вариант на Apache Superset в Docker. Вариант на DataLens open-source в Docker — в файле `практика-4-BI-datalens.md`. Для локального Superset DataLens не нужен: ClickHouse и Superset поднимаем в Docker, дашборды Superset строятся автоматически через API.

Это практическое занятие к лекциям **«Предиктивная аналитика в цифровой экономике» (лекция 21)** и **«Интеллектуальные системы анализа: от описательной аналитики BI к диагностической и предиктивной» (лекция 25)**. Мы собираем мини-контур аналитики интернет-магазина электроники: 17 месяцев продаж и 1 200 кредитных заявок. В этой версии **нет Python + ML**: мы делаем слой хранения на **ClickHouse**, а в BI показываем **только факт и диагностику** — описательную и диагностическую аналитику. Прогноз, скоринг и предписывающие рекомендации остаются темой лекций и самостоятельной работы.

> 🍎 **Только macOS (Docker Desktop).** Все команды выполняются подряд из одной папки.
>
> 📁 Все вспомогательные файлы практики (`schema.sql`, `generate_data.py`, `setup_superset.py`, `Dockerfile.superset`) лежат рядом в этой папке. В гайде они также создаются по шагам через heredoc, чтобы инструкцию можно было пройти с нуля.

---

## 0. Что мы строим и зачем

Два уровня зрелости из лекции 25, которые показывает эта практика:

- **Описательная (descriptive) — «что произошло?»** KPI, выручка по месяцам, доли категорий, выручка по каналам, воронка и матрица «месяц × категория» (в Superset — heatmap, в DataLens — сводная таблица).
- **Диагностическая (diagnostic) — «почему?»** аномалии дневной выручки (14.04.2026 — провал, 27.11.2026 — всплеск), разрез по каналам в дни аномалий и диагностика кредитного портфеля: доля дефолтов по возрастным группам.

> 💡 **Почему нет предиктивного слоя.** В этой версии нет Python + ML: аномалии считаются **SQL-вьюхой в ClickHouse**, а дашборды отвечают на вопросы «что произошло» и «почему». Это база перед предиктивной аналитикой: сначала — качественные данные, витрины и диагностика, потом — модели.

Схема:

```
┌────────────────────┐   CSV    ┌──────────────────┐   SQL/API   ┌────────────────────┐
│ generate_data.py   │ ───────► │ ClickHouse (DWH) │ ◄────────── │ Apache Superset        │
│ синтетика 17 мес.  │          │ таблицы + вьюхи  │ ──────────► │ 2 дашборда         │
└────────────────────┘          └──────────────────┘             └────────────────────┘
```

| Компонент | Что делает |
|---|---|
| **ClickHouse** (`clickhouse`, порт 8123) | хранилище: сырые таблицы `sales_daily`, `categories`, `funnel`, `credit_applications` и SQL-вьюхи для дашбордов |
| **Генератор** (`generate_data.py`) | создаёт `data/sales_daily.csv` (7 770 строк) и `data/credit_applications.csv` (1 200 строк), без ML-зависимостей |
| **Apache Superset** | BI-дашборды: подключение к ClickHouse, 13 чартов и два дашборда создаются автоматически через API |

### Что получится в конце

Два дашборда в Apache Superset:

1. **«BI Lab · Продажи: факт и диагностика»** — KPI (выручка ≈ 3 159 263 004 ₽, 184 174 заказа, средний чек ≈ 17 154 ₽), тренд по месяцам, доли категорий, каналы, воронка, матрица «месяц × категория», таблица аномалий (10 строк: 14.04.2026 и 27.11.2026 по 5 категориям) и таблица каналов в дни аномалий.
2. **«BI Lab · Кредитный портфель: диагностика»** — 1 200 кредитных заявок, доля дефолтов 27.0% и доля дефолтов по возрастным группам (от 33.5% до 21.1%). Это диагностика факторов риска перед будущей скоринговой моделью.

> ⚠️ В практике **нет** прогноза выручки, скоринга, вероятности дефолта и распределения бюджета — только факт и диагностика.

---

## 0.5. План на 2 часа

| Время | Блок | Что делаем | Чек-пойнт |
|---|---|---|---|
| 0:00–0:10 | Разминка | описательная и диагностическая аналитика, роль DWH и BI | — |
| 0:10–0:25 | DWH | сеть, ClickHouse, пользователь `bi`, схема `schema.sql` | `SHOW TABLES` показывает таблицы и вьюхи |
| 0:25–0:40 | Данные | генератор CSV + загрузка в ClickHouse | 7 770 строк продаж, 1 200 заявок, 10 аномалий |
| 0:40–1:05 | BI | запуск Apache Superset, подключение, датасеты | запуск Superset, init и автосборка дашбордов |
| 1:05–1:25 | BI + Разбор 1 | чарты и дашборд продаж | нашли причину провала 14.04 по каналам |
| 1:25–1:40 | BI + Разбор 2 | диагностика кредитного портфеля | увидели, в каких возрастах доля дефолтов выше |
| 1:40–2:00 | Итоги + уборка | задания §7 (включая 7.7 — меняем данные и обновляем дашборд), очистка §9 | дашборд пересчитался на новых данных, всё убрано |

> ⏱️ Самые долгие этапы: **скачивание образов** (`clickhouse/clickhouse-server:24.8-alpine`, `python:3.12-slim`, `apache/superset:4.1.1`), **сборка образа `bi-lab-superset`** (ставит `clickhouse-connect`, ~20–40 с). Скачай образы заранее (§1.3).

---

## 1. Пререквизиты

**1.1. Docker Desktop** — запущен.

**1.2. Свободные порты** `8123` (ClickHouse) и `8088` (Superset):

```bash
lsof -nP -iTCP:8123 -iTCP:8088 -sTCP:LISTEN
```

Пустой вывод = свободно.

**1.3. Скачай образы заранее:**

```bash
docker pull clickhouse/clickhouse-server:24.8-alpine
docker pull python:3.12-slim
docker pull apache/superset:4.1.1
```

**1.4. Рабочая папка:**

```bash
mkdir -p ~/bi-lab/data
cd ~/bi-lab
```

Дальше все команды — из этой папки. Файлы создаются через `cat > файл << 'EOF'` — просто копируй блок целиком.

---

## Шпаргалка: порты и доступы

| Сервис | Адрес | Логин | Пароль |
|---|---|---|---|
| **ClickHouse (DWH)** | `localhost:8123` (HTTP; из контейнеров — `clickhouse:8123`) | `bi` | `bi` |
| **Apache Superset** (порт 8088) | http://localhost:8088 | `admin` | `Password123!` |
| **Docker-сеть** | `bi-net` | — | — |

> Все локальные пароли — демо, только для практической. База — `bi`; пользователь `bi` создаётся при первом старте контейнера через переменные `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD`, `CLICKHOUSE_DB`. Без них пользователь `default` в официальном образе доступен только с `localhost`, и BI-инструмент не сможет подключиться к ClickHouse.

---

## 2. Этап 1 — сеть и хранилище (ClickHouse)

Создаём сеть, чтобы контейнеры видели друг друга по именам (`clickhouse`, `superset`):

```bash
docker network create bi-net
```

Поднимаем ClickHouse. Volume `clickhouse_data` хранит базу между перезапусками, а папка `./data` монтируется как `/data` — из неё ClickHouse загрузит CSV:

```bash
docker run -d --name clickhouse --network bi-net \
  -p 8123:8123 \
  -v clickhouse_data:/var/lib/clickhouse \
  -v "$(pwd)/data:/data" \
  -e CLICKHOUSE_USER=bi \
  -e CLICKHOUSE_PASSWORD=bi \
  -e CLICKHOUSE_DB=bi \
  -e CLICKHOUSE_DEFAULT_ACCESS_MANAGEMENT=1 \
  clickhouse/clickhouse-server:24.8-alpine
```

Ждём готовности и проверяем доступ:

```bash
until curl -sf 'http://localhost:8123/ping' | grep -q Ok; do sleep 1; done
curl -sS 'http://localhost:8123/?query=SELECT%201' --user bi:bi
```

Должно вывести `1`.

**2.1. Схема БД `schema.sql`** — четыре сырые таблицы (`categories`, `sales_daily`, `funnel`, `credit_applications`) и десять вьюх для дашбордов. Все таблицы — `MergeTree`; справочники заполняются сразу. Вьюха `v_anomalies` считает робастный z-score по медиане и MAD в окне ±7 дней по дневной выручке категории; `v_channel_anomaly_days` — выручку каналов в дни аномалий и среднее за 7 дней до них.

```bash
cat > schema.sql << 'EOF'
CREATE DATABASE IF NOT EXISTS bi;

DROP VIEW IF EXISTS bi.v_sales_kpi;
DROP VIEW IF EXISTS bi.v_sales_monthly;
DROP VIEW IF EXISTS bi.v_category_share;
DROP VIEW IF EXISTS bi.v_channel_revenue;
DROP VIEW IF EXISTS bi.v_month_category;
DROP VIEW IF EXISTS bi.v_funnel;
DROP VIEW IF EXISTS bi.v_anomalies;
DROP VIEW IF EXISTS bi.v_channel_anomaly_days;
DROP VIEW IF EXISTS bi.v_credit_kpi;
DROP VIEW IF EXISTS bi.v_credit_by_age;

DROP TABLE IF EXISTS bi.sales_daily;
DROP TABLE IF EXISTS bi.categories;
DROP TABLE IF EXISTS bi.funnel;
DROP TABLE IF EXISTS bi.credit_applications;

CREATE TABLE bi.categories (
  category   LowCardinality(String),
  margin_pct UInt8
) ENGINE = MergeTree ORDER BY category;

CREATE TABLE bi.sales_daily (
  sale_date Date,
  category  LowCardinality(String),
  channel   LowCardinality(String),
  orders    UInt32,
  units     UInt32,
  revenue   Decimal(14,2)
) ENGINE = MergeTree ORDER BY (sale_date, category, channel);

CREATE TABLE bi.funnel (
  stage_order UInt8,
  stage       String,
  users       UInt32
) ENGINE = MergeTree ORDER BY stage_order;

CREATE TABLE bi.credit_applications (
  app_id           UInt32,
  age              UInt8,
  income           Decimal(12,2),
  loan_amount      Decimal(12,2),
  term_months      UInt8,
  existing_loans   UInt8,
  employment_years UInt8,
  defaulted        UInt8
) ENGINE = MergeTree ORDER BY app_id;

INSERT INTO bi.categories (category, margin_pct) VALUES
  ('Смартфоны', 12),
  ('Ноутбуки', 15),
  ('Наушники', 35),
  ('Умные часы', 28),
  ('Аксессуары', 45);

INSERT INTO bi.funnel (stage_order, stage, users) VALUES
  (1, 'Визит', 1450000),
  (2, 'Просмотр товара', 610000),
  (3, 'Добавили в корзину', 240000),
  (4, 'Оформили заказ', 96000),
  (5, 'Оплатили', 71000);

CREATE VIEW bi.v_sales_kpi AS
SELECT sum(revenue) AS total_revenue, sum(orders) AS total_orders, round(total_revenue / total_orders, 2) AS avg_check
FROM bi.sales_daily;

CREATE VIEW bi.v_sales_monthly AS
SELECT toStartOfMonth(sale_date) AS month, sum(revenue) AS revenue, sum(orders) AS orders
FROM bi.sales_daily
GROUP BY month;

CREATE VIEW bi.v_category_share AS
SELECT category, sum(revenue) AS revenue
FROM bi.sales_daily
GROUP BY category;

CREATE VIEW bi.v_channel_revenue AS
SELECT channel, sum(revenue) AS revenue
FROM bi.sales_daily
GROUP BY channel;

CREATE VIEW bi.v_month_category AS
SELECT toStartOfMonth(sale_date) AS month, category, sum(revenue) AS revenue
FROM bi.sales_daily
GROUP BY month, category;

CREATE VIEW bi.v_funnel AS
SELECT stage_order, stage, users
FROM bi.funnel
ORDER BY stage_order;

CREATE VIEW bi.v_anomalies AS
SELECT sale_date, category, revenue, round(z_score, 2) AS z_score, direction
FROM (
  SELECT
    sale_date,
    category,
    revenue,
    med,
    (revenue - med) / (1.4826 * mad + 1e-9) AS z_score,
    if(z_score >= 0, 'всплеск', 'провал') AS direction
  FROM (
    SELECT
      sale_date,
      category,
      revenue,
      med,
      median(abs(revenue - med)) OVER w AS mad
    FROM (
      SELECT
        sale_date,
        category,
        revenue,
        median(revenue) OVER w AS med
      FROM (
        SELECT sale_date, category, sum(revenue) AS revenue
        FROM bi.sales_daily
        GROUP BY sale_date, category
      )
      WINDOW w AS (PARTITION BY category ORDER BY sale_date ROWS BETWEEN 7 PRECEDING AND 7 FOLLOWING)
    )
    WINDOW w AS (PARTITION BY category ORDER BY sale_date ROWS BETWEEN 7 PRECEDING AND 7 FOLLOWING)
  )
)
WHERE abs(z_score) >= 4 AND abs(revenue - med) / med >= 0.25
ORDER BY sale_date, category;

CREATE VIEW bi.v_channel_anomaly_days AS
SELECT
  a.sale_date,
  s.channel,
  sumIf(s.revenue, s.sale_date = a.sale_date) AS day_revenue,
  round(sumIf(s.revenue, s.sale_date < a.sale_date) / 7, 2) AS avg_week_before
FROM (SELECT DISTINCT sale_date FROM bi.v_anomalies) AS a
CROSS JOIN bi.sales_daily AS s
WHERE s.sale_date BETWEEN a.sale_date - 7 AND a.sale_date
GROUP BY a.sale_date, s.channel
ORDER BY a.sale_date, s.channel;

CREATE VIEW bi.v_credit_kpi AS
SELECT count() AS applications, sum(defaulted) AS defaults, round(100.0 * sum(defaulted) / count(), 1) AS default_rate_pct
FROM bi.credit_applications;

CREATE VIEW bi.v_credit_by_age AS
SELECT
  multiIf(age < 30, 'до 30', age < 40, '30–39', age < 50, '40–49', age < 60, '50–59', '60+') AS age_group,
  count() AS applications,
  sum(defaulted) AS defaults,
  round(100.0 * sum(defaulted) / count(), 1) AS default_rate_pct
FROM bi.credit_applications
GROUP BY age_group
ORDER BY age_group;
EOF
```

Создаём схему (скрипт идемпотентен: удаляет старые вьюхи и таблицы и создаёт заново):

```bash
docker exec -i clickhouse clickhouse-client --user bi --password bi --multiquery < schema.sql
```

Проверяем, что таблицы и вьюхи созданы:

```bash
docker exec clickhouse clickhouse-client --user bi --password bi --query "SHOW TABLES FROM bi FORMAT PrettyCompact"
```

Ожидаемо 14 объектов: таблицы `sales_daily`, `categories`, `funnel`, `credit_applications` и вьюхи `v_sales_kpi`, `v_sales_monthly`, `v_category_share`, `v_channel_revenue`, `v_month_category`, `v_funnel`, `v_anomalies`, `v_channel_anomaly_days`, `v_credit_kpi`, `v_credit_by_age`.

> 💡 Загляни глазами в справочники: `docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT * FROM bi.categories FORMAT PrettyCompact"`.

---

## 3. Этап 2 — генерируем данные и загружаем в ClickHouse

**3.1. Скрипт `generate_data.py`** (чистый Python, без зависимостей, фиксированные seed — результат воспроизводим):

- **Продажи:** 01.07.2025 – 30.11.2026, 5 категорий × 3 канала (`Сайт`, `Приложение`, `Маркетплейс`) = 7 770 строк. Внутри — тренд, сезонность (декабрьский пик, летний спад) и шум. **Два «зашитых» события**, которые потом найдут аномалии:
  - `2026-04-14` — сбой на собственных каналах: `Сайт` и `Приложение` падают до 20% (технический сбой);
  - `2026-11-27` — «Чёрная пятница»: всплеск ×3.2/×2.2 на `Сайте` и в `Приложении`, маркетплейс почти не затронут.
- **Кредитные заявки:** 1 200 строк с признаками (`age`, `income`, `loan_amount`, `term_months`, `existing_loans`, `employment_years`) и целевой `defaulted` (0/1) — пригодится для диагностики и будущего скоринга.

```bash
cat > generate_data.py << 'EOF'
import csv
import os
import random
from datetime import date, timedelta

random.seed(42)
DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)

CATEGORIES = {
    "Смартфоны": {"base_orders": 40, "avg_check": 45000},
    "Ноутбуки": {"base_orders": 25, "avg_check": 75000},
    "Наушники": {"base_orders": 90, "avg_check": 8000},
    "Умные часы": {"base_orders": 30, "avg_check": 18000},
    "Аксессуары": {"base_orders": 120, "avg_check": 2500},
}
CHANNEL_SHARES = {"Сайт": 0.35, "Приложение": 0.40, "Маркетплейс": 0.25}
MONTH_SEASON = {
    1: 0.95, 2: 0.92, 3: 1.00, 4: 0.97, 5: 0.98, 6: 0.95,
    7: 0.90, 8: 0.92, 9: 1.02, 10: 1.05, 11: 1.15, 12: 1.25,
}

START = date(2025, 7, 1)
END = date(2026, 11, 30)
OUTAGE = date(2026, 4, 14)
BLACK_FRIDAY = date(2026, 11, 27)


def multiplier(d, category, channel):
    m = 1 + 0.0006 * (d - START).days
    m *= MONTH_SEASON[d.month]
    if d == OUTAGE and channel in ("Сайт", "Приложение"):
        m *= 0.2
    if d == BLACK_FRIDAY and channel != "Маркетплейс":
        m *= 3.2 if category in ("Смартфоны", "Ноутбуки", "Наушники") else 2.2
    return m


rows = []
d = START
while d <= END:
    for category, cfg in CATEGORIES.items():
        for channel, share in CHANNEL_SHARES.items():
            value = cfg["base_orders"] * share * multiplier(d, category, channel)
            value *= random.uniform(0.88, 1.12)
            orders = max(0, round(value))
            units = 0 if orders == 0 else orders + random.randint(0, max(0, orders // 4))
            revenue = 0.0
            if orders > 0:
                revenue = round(orders * cfg["avg_check"] * random.uniform(0.97, 1.03), 2)
            rows.append([d.isoformat(), category, channel, orders, units, revenue])
    d += timedelta(days=1)

with open(os.path.join(DATA_DIR, "sales_daily.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["sale_date", "category", "channel", "orders", "units", "revenue"])
    w.writerows(rows)
print(f"sales_daily: {len(rows)} строк")

random.seed(7)
TERMS = [3, 6, 12, 18, 24, 36]
INCOMES = [25000, 35000, 45000, 60000, 80000, 100000, 120000, 150000, 200000, 250000, 320000]
apps = []
for app_id in range(1, 1201):
    age = random.randint(21, 68)
    income = round(random.choice(INCOMES) * random.uniform(0.9, 1.1), 2)
    term = random.choice(TERMS)
    loan_amount = round(min(1500000, income * random.uniform(0.5, 9)), 2)
    existing_loans = random.choices([0, 1, 2, 3], weights=[0.50, 0.30, 0.15, 0.05])[0]
    employment_years = random.randint(0, min(30, age - 20))
    burden = (loan_amount / term) / income
    z = (
        -3.0
        + 4.0 * burden
        + 0.40 * existing_loans
        - 0.05 * employment_years
        + 0.25 * (term >= 24)
        - 0.015 * (age - 35)
    )
    p_default = 1 / (1 + pow(2.718281828, -z))
    defaulted = 1 if random.random() < p_default else 0
    apps.append([app_id, age, income, loan_amount, term, existing_loans, employment_years, defaulted])

with open(os.path.join(DATA_DIR, "credit_applications.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["app_id", "age", "income", "loan_amount", "term_months",
                "existing_loans", "employment_years", "defaulted"])
    w.writerows(apps)
print(f"credit_applications: {len(apps)} строк, дефолтов: {sum(r[-1] for r in apps)}")
EOF
```

Запускаем генерацию (Python-контейнер без установки пакетов, скрипт использует только стандартную библиотеку):

```bash
docker run --rm -v "$(pwd):/app" -w /app python:3.12-slim python generate_data.py
```

Ожидаемый вывод:

```
sales_daily: 7770 строк
credit_applications: 1200 строк, дефолтов: 324
```

**3.2. Загружаем CSV в ClickHouse.** ClickHouse читает файлы из смонтированной папки `/data`; `CSVWithNames` берёт первую строку как заголовки:

```bash
docker exec clickhouse clickhouse-client --user bi --password bi --query "INSERT INTO bi.sales_daily FROM INFILE '/data/sales_daily.csv' FORMAT CSVWithNames"
```

```bash
docker exec clickhouse clickhouse-client --user bi --password bi --query "INSERT INTO bi.credit_applications FROM INFILE '/data/credit_applications.csv' FORMAT CSVWithNames"
```

Проверяем счётчики:

```bash
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT (SELECT count() FROM bi.sales_daily) AS sales, (SELECT count() FROM bi.credit_applications) AS credit_apps, (SELECT count() FROM bi.categories) AS categories, (SELECT count() FROM bi.funnel) AS funnel FORMAT PrettyCompact"
```

Должно быть: `sales = 7770`, `credit_apps = 1200`, `categories = 5`, `funnel = 5`.

Проверяем расчётные вьюхи:

```bash
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT * FROM bi.v_sales_kpi FORMAT PrettyCompact"
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT count() AS anomalies FROM bi.v_anomalies FORMAT PrettyCompact"
```

Ожидаемо: выручка `3159263003.52`, заказов `184174`, средний чек `17153.68`; аномалий — 10 строк (по 5 категорий на 14.04.2026 и 27.11.2026).

> 💡 Загляни в данные: `docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT * FROM bi.sales_daily LIMIT 5 FORMAT PrettyCompact"`.

---

## 5. Этап 4 — Superset: запуск и автопостроение дашбордов

Superset поднимаем в Docker на порту **8088**. Базовый образ `apache/superset:4.1.1` не содержит драйвер ClickHouse `clickhouse-connect`, поэтому собираем тонкий образ `bi-lab-superset` поверх него.

### 5.1. Собираем образ Superset с драйвером ClickHouse

```bash
cat > Dockerfile.superset << 'EOF'
FROM apache/superset:4.1.1
USER root
RUN pip install --no-cache-dir clickhouse-connect
USER superset
EOF
```

```bash
docker build -t bi-lab-superset -f Dockerfile.superset .
```

### 5.2. Инициализируем базу метаданных Superset

Superset хранит пользователей, подключения, чарты и дашборды в отдельном volume `superset_home`. Инициализация выполняется один раз отдельным контейнером:

```bash
docker volume create superset_home

docker run --rm --network bi-net \
  -v superset_home:/app/superset_home \
  -e SUPERSET_SECRET_KEY=bi-lab-superset-secret-key-2026-0123456789 \
  bi-lab-superset \
  bash -c "superset db upgrade && superset fab create-admin --username admin --firstname Admin --lastname Lab --email admin@example.com --password 'Password123!' && superset init"
```

> 🔑 `SUPERSET_SECRET_KEY` — демо-ключ для локальной практики. В init-контейнере и в рабочем контейнере ниже он должен совпадать.

### 5.3. Запускаем Superset и ждём health-check

```bash
docker run -d --name superset --network bi-net \
  -p 8088:8088 \
  -v superset_home:/app/superset_home \
  -e SUPERSET_SECRET_KEY=bi-lab-superset-secret-key-2026-0123456789 \
  bi-lab-superset
```

```bash
until curl -sf http://localhost:8088/health | grep -q OK; do sleep 2; done
echo "Superset готов: http://localhost:8088"
```

Логин: `admin` / `Password123!`.

### 5.4. Автопостроение: `setup_superset.py`

Скрипт обращается к API Superset **изнутри контейнера**: логинится, получает CSRF-токен, подключает ClickHouse `DWH Lab` (`clickhousedb+connect://bi:bi@clickhouse:8123/bi`), создаёт 13 виртуальных датасетов, 13 чартов и два дашборда. Повторный запуск безопасен: скрипт удаляет только прошлые объекты `BI Lab`.

```bash
cat > setup_superset.py << 'EOF'
import http.cookiejar
import json
import os
import time
import urllib.error
import urllib.request

BASE = os.getenv("SUPERSET_BASE", "http://localhost:8088")
PUBLIC_BASE = "http://localhost:8088"
USERNAME = "admin"
PASSWORD = "Password123!"
DB_NAME = "DWH Lab"

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def call(method, path, data=None, token=None, csrf=None):
    req = urllib.request.Request(BASE + path, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    if csrf:
        req.add_header("X-CSRFToken", csrf)
    payload = json.dumps(data).encode("utf-8") if data is not None else None
    time.sleep(0.1)
    try:
        with opener.open(req, payload, timeout=120) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"HTTP {exc.code} {method} {path}: {body[:800]}")


token = call("POST", "/api/v1/security/login", {
    "username": USERNAME, "password": PASSWORD, "provider": "db",
})["access_token"]
csrf_token = call("GET", "/api/v1/security/csrf_token/", token=token)["result"]


def get(path):
    return call("GET", path, token=token)


def post(path, data):
    return call("POST", path, data, token=token, csrf=csrf_token)


def put(path, data):
    return call("PUT", path, data, token=token, csrf=csrf_token)


def delete(path):
    return call("DELETE", path, token=token, csrf=csrf_token)


for dash in get("/api/v1/dashboard/?q=(page_size:100)")["result"]:
    if dash["dashboard_title"].startswith("BI Lab"):
        delete(f"/api/v1/dashboard/{dash['id']}")
for ch in get("/api/v1/chart/?q=(page_size:200)")["result"]:
    if ch["slice_name"].startswith("BI Lab ·"):
        delete(f"/api/v1/chart/{ch['id']}")
for ds in get("/api/v1/dataset/?q=(page_size:200)")["result"]:
    if ds["table_name"].startswith("BI Lab"):
        delete(f"/api/v1/dataset/{ds['id']}")

databases = get("/api/v1/database/?q=(page_size:100)")["result"]
db = next((d for d in databases if d["database_name"] == DB_NAME), None)
if db is None:
    db = post("/api/v1/database/", {
        "database_name": DB_NAME,
        "sqlalchemy_uri": "clickhousedb+connect://bi:bi@clickhouse:8123/bi",
        "expose_in_sqllab": True,
    })
    print(f"Подключение к ClickHouse создано (id={db['id']})")
else:
    print(f"Подключение к ClickHouse уже есть (id={db['id']})")
db_id = db["id"]


def metric(col, label, agg="SUM"):
    return {
        "expressionType": "SIMPLE",
        "column": {"column_name": col, "id": colinfo[col]["id"], "type": colinfo[col]["type"]},
        "aggregate": agg,
        "label": label,
    }


def create_chart(name, viz_type, sql, params_builder, query_builder):
    global colinfo
    ds = post("/api/v1/dataset/", {"database": db_id, "table_name": name, "sql": sql.strip()})
    ds_id = ds["id"]
    put(f"/api/v1/dataset/{ds_id}/refresh", {})
    full = get(f"/api/v1/dataset/{ds_id}")["result"]
    colinfo = {c["column_name"]: c for c in full["columns"]}
    form = {
        "viz_type": viz_type,
        "datasource": f"{ds_id}__table",
        "adhoc_filters": [],
        "row_limit": 1000,
        "time_range": "No filter",
        "slice_id": 0,
    }
    form.update(params_builder())
    query = {
        "columns": [],
        "metrics": [],
        "adhoc_filters": [],
        "row_limit": form["row_limit"],
        "time_range": "No filter",
    }
    query.update(query_builder())
    qc = {
        "datasource": {"id": ds_id, "type": "table"},
        "force": False,
        "queries": [query],
        "form_data": form,
        "result_format": "json",
        "result_type": "full",
    }
    chart = post("/api/v1/chart/", {
        "slice_name": name,
        "viz_type": viz_type,
        "datasource_id": ds_id,
        "datasource_type": "table",
        "params": json.dumps(form, ensure_ascii=False),
        "query_context": json.dumps(qc, ensure_ascii=False),
        "query_context_generation": True,
    })
    cid = chart["id"]
    put(f"/api/v1/chart/{cid}", {
        "query_context": json.dumps(qc, ensure_ascii=False),
        "query_context_generation": True,
    })
    data = get(f"/api/v1/chart/{cid}/data/?format=json&type=full")
    res = data["result"][0]
    status = res["status"]
    print(f"  чарт [{status}] {name}: {res['rowcount']} строк, колонки {res['colnames']}")
    return cid


print("Создаём дашборды...")


def chart_kpi(name, sql, col, label, subheader):
    def params():
        m = metric(col, label, agg="SUM")
        return {"metric": m, "subheader": subheader, "y_axis_format": "SMART_NUMBER"}
    def query():
        return {"metrics": [metric(col, label, agg="SUM")]}
    return create_chart(name, "big_number_total", sql, params, query)


def chart_line(name, sql, x, metric_col, metric_label, groupby=None, x_title="", y_title=""):
    groupby = groupby or []
    def params():
        m = metric(metric_col, metric_label)
        return {"x_axis": x, "granularity_sqla": x, "groupby": groupby, "metrics": [m],
                "x_axis_title": x_title, "y_axis_title": y_title, "y_axis_format": "SMART_NUMBER"}
    def query():
        m = metric(metric_col, metric_label)
        return {"x_axis": x, "granularity_sqla": x, "columns": [x] + groupby,
                "groupby": groupby, "metrics": [m], "is_timeseries": True, "row_limit": 1000}
    return create_chart(name, "echarts_timeseries_line", sql, params, query)


def chart_bar(name, sql, x, metric_col, metric_label, x_title="", y_title=""):
    def params():
        m = metric(metric_col, metric_label)
        return {"x_axis": x, "granularity_sqla": None, "groupby": [], "metrics": [m],
                "x_axis_title": x_title, "y_axis_title": y_title, "y_axis_format": "SMART_NUMBER"}
    def query():
        m = metric(metric_col, metric_label)
        return {"columns": [x], "metrics": [m], "is_timeseries": False, "row_limit": 1000}
    return create_chart(name, "echarts_timeseries_bar", sql, params, query)


def chart_pie(name, sql, dim, metric_col, metric_label, donut=True, limit=25):
    def params():
        m = metric(metric_col, metric_label)
        return {"groupby": [dim], "metric": m, "metrics": [m], "donut": donut,
                "show_labels": True, "label_type": "key_percent", "sort_by_metric": True,
                "row_limit": limit, "legend_type": "scroll", "legend_orientation": "right"}
    def query():
        m = metric(metric_col, metric_label)
        return {"columns": [dim], "metrics": [m], "row_limit": limit}
    return create_chart(name, "pie", sql, params, query)


def chart_table(name, sql, columns):
    def params():
        return {"query_mode": "raw", "all_columns": columns, "show_cell_bars": False,
                "page_length": 20, "order_by_cols": []}
    def query():
        return {"columns": columns, "metrics": [], "row_limit": 10000, "is_timeseries": False}
    return create_chart(name, "table", sql, params, query)


# ================= Дашборд 1: продажи — факт и диагностика =================
rev_total = chart_kpi(
    "BI Lab · Выручка, ₽",
    "SELECT total_revenue FROM bi.v_sales_kpi",
    "total_revenue", "Выручка, ₽", "за 17 месяцев")
orders_total = chart_kpi(
    "BI Lab · Заказы",
    "SELECT total_orders FROM bi.v_sales_kpi",
    "total_orders", "Заказы", "за 17 месяцев")
avg_check = chart_kpi(
    "BI Lab · Средний чек, ₽",
    "SELECT avg_check FROM bi.v_sales_kpi",
    "avg_check", "Средний чек, ₽", "выручка / заказы")

rev_month = chart_line(
    "BI Lab · Выручка по месяцам",
    "SELECT month, revenue FROM bi.v_sales_monthly ORDER BY month",
    "month", "revenue", "Выручка", x_title="Месяц", y_title="Выручка, ₽")

pie_cat = chart_pie(
    "BI Lab · Доля категорий в выручке",
    "SELECT category, revenue FROM bi.v_category_share ORDER BY revenue DESC",
    "category", "revenue", "Выручка")

bar_channel = chart_bar(
    "BI Lab · Выручка по каналам",
    "SELECT channel, revenue FROM bi.v_channel_revenue ORDER BY revenue DESC",
    "channel", "revenue", "Выручка", x_title="Канал", y_title="Выручка, ₽")


def funnel_params():
    m = metric("users", "Пользователи")
    return {"groupby": ["stage"], "metric": m, "metrics": [m], "sort_by_metric": True,
            "row_limit": 10, "label_type": "key_value_percent", "show_labels": True,
            "show_legend": False}
def funnel_query():
    m = metric("users", "Пользователи")
    return {"columns": ["stage"], "metrics": [m], "row_limit": 10}
funnel_card = create_chart(
    "BI Lab · Воронка продаж",
    "funnel",
    "SELECT stage, users FROM bi.v_funnel ORDER BY stage_order",
    funnel_params, funnel_query)


def heatmap_params():
    m = metric("revenue", "Выручка")
    return {"x_axis": "month", "groupby": ["category"], "metric": m,
            "time_grain_sqla": None, "sort_x_axis": "alpha_asc", "sort_y_axis": "alpha_asc",
            "normalize_across": "heatmap", "linear_color_scheme": "blue_white_yellow",
            "legend_type": "continuous", "show_legend": True, "show_values": False,
            "show_percentage": False, "normalized": False,
            "xscale_interval": -1, "yscale_interval": -1,
            "left_margin": "auto", "bottom_margin": "auto",
            "y_axis_format": "SMART_NUMBER"}
def heatmap_query():
    m = metric("revenue", "Выручка")
    return {"columns": ["month", "category"], "metrics": [m],
            "orderby": [["month", True], ["category", True]], "row_limit": 10000}
heatmap_card = create_chart(
    "BI Lab · Тепловая карта: категория × месяц",
    "heatmap_v2",
    "SELECT month, category, revenue FROM bi.v_month_category ORDER BY month, category",
    heatmap_params, heatmap_query)

anomalies_card = chart_table(
    "BI Lab · Аномалии выручки",
    """SELECT sale_date AS "Дата", category AS "Категория",
              ROUND(revenue) AS "Выручка, ₽", z_score AS "Z-score", direction AS "Тип"
       FROM bi.v_anomalies ORDER BY sale_date DESC, category""",
    ["Дата", "Категория", "Выручка, ₽", "Z-score", "Тип"])

channel_anomaly_card = chart_table(
    "BI Lab · Каналы в дни аномалий",
    """SELECT sale_date, channel, ROUND(day_revenue) AS day_revenue,
              ROUND(avg_week_before) AS avg_week_before
       FROM bi.v_channel_anomaly_days ORDER BY sale_date, channel""",
    ["sale_date", "channel", "day_revenue", "avg_week_before"])

# ================= Дашборд 2: кредитный портфель — диагностика =================
credit_apps = chart_kpi(
    "BI Lab · Кредитные заявки",
    "SELECT applications FROM bi.v_credit_kpi",
    "applications", "Заявок", "всего")
credit_default_rate = chart_kpi(
    "BI Lab · Доля дефолтов, %",
    "SELECT default_rate_pct FROM bi.v_credit_kpi",
    "default_rate_pct", "Доля дефолтов, %", "дефолты / заявки")

default_age = chart_bar(
    "BI Lab · Доля дефолтов по возрасту, %",
    "SELECT age_group, default_rate_pct FROM bi.v_credit_by_age ORDER BY default_rate_pct DESC",
    "age_group", "default_rate_pct", "Доля дефолтов, %",
    x_title="Возрастная группа", y_title="Доля дефолтов, %")

print({k: v for k, v in [
    ("rev_total", rev_total), ("orders_total", orders_total), ("avg_check", avg_check),
    ("rev_month", rev_month), ("pie_cat", pie_cat), ("bar_channel", bar_channel),
    ("funnel", funnel_card), ("heatmap", heatmap_card), ("anomalies", anomalies_card),
    ("channel_anomaly", channel_anomaly_card), ("credit_apps", credit_apps),
    ("credit_default_rate", credit_default_rate), ("default_age", default_age),
]})


def build_layout(rows):
    pos = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"id": "ROOT_ID", "type": "ROOT", "children": ["GRID_ID"], "meta": {}},
        "GRID_ID": {"id": "GRID_ID", "type": "GRID", "children": [], "meta": {}},
        "HEADER_ID": {"id": "HEADER_ID", "type": "HEADER", "meta": {"text": "BI Lab", "level": 0, "height": 20}},
    }
    for r, row in enumerate(rows):
        row_id = f"ROW-{r}"
        pos["GRID_ID"]["children"].append(row_id)
        children = []
        for cid, width, height in row:
            chart_node = f"CHART-{cid}"
            pos[chart_node] = {
                "id": chart_node,
                "type": "CHART",
                "children": [],
                "meta": {
                    "chartId": cid,
                    "width": width,
                    "height": height,
                    "header": {"hidden": False},
                    "description": "",
                },
            }
            children.append(chart_node)
        pos[row_id] = {
            "id": row_id,
            "type": "ROW",
            "children": children,
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        }
    return pos


def create_dashboard(title, slug, rows):
    layout = build_layout(rows)
    metadata = {
        "default_filters": "{}",
        "filter_scopes": {},
        "expanded_slices": {},
        "refresh_frequency": 0,
        "timed_refresh_immune_slices": [],
        "cross_filters_enabled": True,
        "chart_configuration": {},
    }
    metadata["positions"] = layout
    dash = post("/api/v1/dashboard/", {
        "dashboard_title": title,
        "slug": slug,
        "published": True,
        "position_json": json.dumps(layout, ensure_ascii=False),
        "json_metadata": json.dumps(metadata, ensure_ascii=False),
    })
    did = dash["id"]
    put(f"/api/v1/dashboard/{did}", {
        "json_metadata": json.dumps(metadata, ensure_ascii=False),
    })
    print(f"Дашборд: {title} -> {PUBLIC_BASE}/superset/dashboard/{did}/")
    return did


dash1 = create_dashboard("BI Lab · Продажи: факт и диагностика", "bi-lab-fact", [
    [(rev_total, 4, 45), (orders_total, 4, 45), (avg_check, 4, 45)],
    [(rev_month, 8, 60), (pie_cat, 4, 60)],
    [(bar_channel, 7, 55), (funnel_card, 5, 55)],
    [(heatmap_card, 12, 60)],
    [(anomalies_card, 7, 55), (channel_anomaly_card, 5, 55)],
])
dash2 = create_dashboard("BI Lab · Кредитный портфель: диагностика", "bi-lab-credit", [
    [(credit_apps, 6, 45), (credit_default_rate, 6, 45)],
    [(default_age, 12, 60)],
])
EOF
```

```bash
docker exec -i superset python < setup_superset.py
```

Ожидаемый вывод — 13 строк `[success]` и две ссылки:

```
...
Дашборд: BI Lab · Продажи: факт и диагностика -> http://localhost:8088/superset/dashboard/1/
Дашборд: BI Lab · Кредитный портфель: диагностика -> http://localhost:8088/superset/dashboard/2/
```

### 5.5. Открываем дашборды

1. Открой http://localhost:8088 → войди `admin` / `Password123!`.
2. **Dashboards** → **BI Lab · Продажи: факт и диагностика** (`http://localhost:8088/superset/dashboard/1/`).
3. **Dashboards** → **BI Lab · Кредитный портфель: диагностика** (`http://localhost:8088/superset/dashboard/2/`).

> 💡 Если менял SQL или хочешь посмотреть данные руками — **SQL Lab** (`http://localhost:8088/sqllab`) → база **DWH Lab**. Запросы пиши на диалекте ClickHouse.

---

## 6. Этап 5 — разбираем дашборды

### Дашборд 1: «BI Lab · Продажи: факт и диагностика»

| Панель | Вопрос бизнеса | Уровень зрелости | Тип диаграммы |
|---|---|---|---|
| Выручка, ₽ / Заказы / Средний чек | Сколько заработали? | Описательная | KPI-карточка (`big_number_total`) |
| Выручка по месяцам | Как менялась выручка? | Описательная | line (тренд) |
| Доля категорий в выручке | Кто даёт выручку? | Описательная | pie |
| Выручка по каналам | Где продаём? | Описательная | bar (сравнение) |
| Воронка продаж | Где теряем клиентов? | Описательная | funnel |
| Тепловая карта: категория × месяц | Когда и что продаётся? | Диагностическая | heatmap (ECharts `heatmap_v2`) |
| Аномалии выручки | Что выбивается из ряда? | Диагностическая | table (10 строк) |
| Каналы в дни аномалий | Почему это произошло? | Диагностическая | table (6 строк) |

Ожидаемые цифры: общая выручка ≈ **3 159 263 004 ₽**, заказов **184 174**, средний чек ≈ **17 154 ₽**. По категориям: ноутбуки 35.8%, смартфоны 34.4%, наушники 13.8%, умные часы 10.3%, аксессуары 5.7%. По каналам: приложение 40%, сайт 35%, маркетплейс ~25%.

Воронка: 1 450 000 визитов → 610 000 просмотров товара (42.1%) → 240 000 корзин (39.3%) → 96 000 оформленных заказов (40%) → 71 000 оплат (74%); сквозная конверсия ~4.9%.

**Диагностика через drill-down.** В таблице аномалий две даты: `2026-04-14` (провал во всех категориях, z-score от −16.79 до −8.35) и `2026-11-27` (всплеск во всех категориях, z-score от 16.5 до 34.2). Чтобы понять «почему», смотрим таблицу каналов:

- `2026-04-14`: сайт 425 673 ₽ против 2 067 999 ₽ в среднем за 7 дней до, приложение 488 428 ₽ против 2 390 051 ₽ — падение примерно на 80%; маркетплейс 1 519 570 ₽ против 1 485 060 ₽ — без изменений. Значит, это не «бизнес упал», а **сбой собственных каналов**.
- `2026-11-27`: сайт 8 855 979 ₽ против 2 841 887 ₽, приложение 9 963 052 ₽ против 3 058 427 ₽ — рост в 3 раза (Чёрная пятница); маркетплейс 2 002 940 ₽ против 1 930 334 ₽ — почти без изменений.

> 💡 В таблице «Каналы в дни аномалий» заголовки колонок технические (`sale_date`, `channel`, `day_revenue`, `avg_week_before`), потому что Superset плохо разбирает некоторые русские алиасы с пробелами и знаками. Смысл колонок: дата, канал, выручка в день аномалии, среднее за 7 дней до неё.

### Дашборд 2: «BI Lab · Кредитный портфель: диагностика»

| Панель | Вопрос бизнеса | Уровень зрелости | Тип диаграммы |
|---|---|---|---|
| Кредитные заявки | Сколько заявок в портфеле? | Описательная | KPI-карточка |
| Доля дефолтов, % | Какая доля заявок закончилась дефолтом? | Описательная | KPI-карточка |
| Доля дефолтов по возрасту, % | В каких возрастах риск выше? | Диагностическая | bar |

Ожидаемые цифры: заявок **1 200**, дефолтов **324**, доля дефолтов **27.0%**. По возрастным группам: до 30 лет — **33.5%** (230 заявок, 77 дефолтов), 30–39 — **26.8%** (265, 71), 40–49 — **27.9%** (247, 69), 50–59 — **25.4%** (240, 61), 60+ — **21.1%** (218, 46).

> 💡 Это **диагностика**, а не скоринг: мы не строим модель и не считаем вероятность дефолта для конкретной заявки. Мы отвечаем на вопрос «где в портфеле доля дефолтов выше и требует ли сегмент внимания перед моделированием». Для предиктивной модели понадобятся признаки, целевая переменная, train/test, метрики качества и контроль утечек — это следующий шаг после BI.

> 💡 Заметь разницу уровней: **описательная** аналитика отвечает «сколько продали» и «какова доля дефолтов», **диагностическая** — «почему упали 14 апреля» и «в каких сегментах доля дефолтов выше». Предиктивной и предписывающей аналитики в этой практике нет.

---

## 7. Самостоятельные задания

Выполняй в консоли (`docker exec clickhouse clickhouse-client --user bi --password bi --query "..."`) или в SQL Lab Superset (**SQL Lab → база `DWH Lab`**).

**7.1. Подтверди причину провала 14.04.2026 по каналам:**

```bash
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT channel, sumIf(revenue, sale_date = '2026-04-14') AS on_outage_day, round(sumIf(revenue, sale_date BETWEEN '2026-04-07' AND '2026-04-13') / 7) AS avg_week_before FROM bi.sales_daily WHERE sale_date BETWEEN '2026-04-07' AND '2026-04-14' GROUP BY channel ORDER BY channel FORMAT PrettyCompact"
```

**7.2. Разложи выручку по месяцам с ростом месяц к месяцу (MoM), найди просадки:**

```bash
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT month, revenue, round(100.0 * (revenue / nullIf(prev_revenue, 0) - 1), 1) AS mom_pct FROM (SELECT month, revenue, lagInFrame(revenue) OVER (ORDER BY month) AS prev_revenue FROM bi.v_sales_monthly) ORDER BY month FORMAT PrettyCompact"
```

**7.3. Посчитай конверсию между шагами воронки:**

```bash
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT stage, users, round(100.0 * users / nullIf(lagInFrame(users) OVER (ORDER BY stage_order), 0), 1) AS step_conversion_pct FROM bi.v_funnel ORDER BY stage_order FORMAT PrettyCompact"
```

**7.4. Поэкспериментируй с порогом аномалий:** в `schema.sql` во вьюхе `v_anomalies` замени условие `abs(z_score) >= 4` на `>= 3` (или `>= 5`) и пересоздай схему и данные по §2–3. Сколько строк станет в `v_anomalies`? Почему робастный z-score по медиане и MAD устойчивее обычного z-score по среднему, особенно когда в данных есть Чёрная пятница?

**7.5. Диагностика кредитного портфеля по доходу:** посчитай долю дефолтов по группам дохода и объясни, какой сегмент выглядит рискованнее:

```bash
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT multiIf(income < 50000, 'до 50k', income < 100000, '50-99k', '100k+') AS income_group, count() AS applications, sum(defaulted) AS defaults, round(100.0 * sum(defaulted) / count(), 1) AS default_rate_pct FROM bi.credit_applications GROUP BY income_group ORDER BY default_rate_pct DESC FORMAT PrettyCompact"
```

**7.6. Собери свой чарт в Superset руками:** открой **SQL Lab** (`http://localhost:8088/sqllab`) → подключение **DWH Lab** → напиши запрос, например выручку по месяцам в разрезе каналов:

```sql
SELECT toStartOfMonth(sale_date) AS month, channel, sum(revenue) AS revenue
FROM bi.sales_daily
GROUP BY month, channel
ORDER BY month, channel
```

→ **Create chart** или **Save → Save as dataset** и затем **Charts → + Chart** → выбери датасет и тип визуализации (line/bar/pie) → **Save** → добавь чарт на дашборд. Это те самые шаги «подключение → датасет → чарт → дашборд» из лекции 25.

**7.7. Живое обновление: меняем данные — дашборд обновляется.** Убедимся, что дашборд — не статичная картинка, а слой поверх ClickHouse: поменяем даты событий в генераторе, перезальём таблицы и обновим страницу.

1. В `generate_data.py` замени две даты:

```bash
sed -i '' 's/OUTAGE = date(2026, 4, 14)/OUTAGE = date(2026, 5, 15)/' generate_data.py
sed -i '' 's/BLACK_FRIDAY = date(2026, 11, 27)/BLACK_FRIDAY = date(2026, 10, 30)/' generate_data.py
grep -nE '^(OUTAGE|BLACK_FRIDAY)' generate_data.py
```

Должно вывести `OUTAGE = date(2026, 5, 15)` и `BLACK_FRIDAY = date(2026, 10, 30)`.

2. Перегенерируй CSV и перезалей таблицы. **Обязательно `TRUNCATE` перед вставкой** — иначе строки продублируются (7 770 → 15 540) и KPI удвоится:

```bash
docker run --rm -v "$(pwd):/app" -w /app python:3.12-slim python generate_data.py
docker exec clickhouse clickhouse-client --user bi --password bi --query "TRUNCATE TABLE bi.sales_daily"
docker exec clickhouse clickhouse-client --user bi --password bi --query "TRUNCATE TABLE bi.credit_applications"
docker exec clickhouse clickhouse-client --user bi --password bi --query "INSERT INTO bi.sales_daily FROM INFILE '/data/sales_daily.csv' FORMAT CSVWithNames"
docker exec clickhouse clickhouse-client --user bi --password bi --query "INSERT INTO bi.credit_applications FROM INFILE '/data/credit_applications.csv' FORMAT CSVWithNames"
```

3. Проверь, что новые даты появились во вьюхах:

```bash
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT sale_date, count() AS categories, min(z_score) AS min_z, max(z_score) AS max_z FROM bi.v_anomalies GROUP BY sale_date ORDER BY sale_date FORMAT PrettyCompact"
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT * FROM bi.v_sales_kpi FORMAT PrettyCompact"
```

Ожидаемо:

| sale_date | categories | min_z | max_z |
|---|---|---|---|
| 2026-05-15 | 5 | -20.09 | -10.68 |
| 2026-10-30 | 5 | 18.85 | 32.22 |

`v_sales_kpi`: `total_revenue = 3157527679.92`, `total_orders = 184166`, `avg_check = 17145`.

4. Обнови страницу дашборда (**F5** / **Cmd+R**; если браузер показывает старые цифры — **Cmd+Shift+R** или кнопка **Обновить** на дашборде). Пересобирать чарты и запускать `setup_superset.py` не нужно: они читают таблицы и вьюхи ClickHouse при каждом запросе.

Что должно измениться на дашборде 1:
- KPI: выручка ≈ **3 157 527 680 ₽**, заказы **184 166**, средний чек **17 145 ₽**;
- таблица аномалий: вместо 14.04 и 27.11 теперь **15.05.2026** (провал) и **30.10.2026** (всплеск) по 5 категорий;
- таблица каналов: те же новые даты, у провала 15.05 сайт и приложение просели, маркетплейс почти не изменился;
- линейный график и матрица «месяц × категория»: апрель стал выше, май ниже, октябрь вырос, ноябрь снизился.

> 💡 Это и есть главный признак живого BI-контура: данные изменились в DWH — дашборд пересчитался без правок чартов.

**Вопросы для обсуждения:**

- Почему детектор аномалий не срабатывает на обычном сезонном спаде и срабатывает на 14.04.2026? Что изменилось бы при простом z-score по среднему?
- Какие ещё разрезы стоит добавить в дашборд продаж, чтобы быстрее находить причину аномалий (день недели, город, устройство, промо)?
- Какие данные и проверки нужны, чтобы перейти от диагностики кредитного портфеля к скоринговой модели? Какие риски (утечка целевой переменной, смещение выборки, маленькие сегменты, предвзятость)?
- Чем отличаются локальный Superset и локальный DataLens open-source для реального проекта (язык и удобство UI, набор типов чартов, зависимость от Highcharts/D3, подключение к БД, совместная работа, стоимость владения)?
- Что изменилось на дашборде после задания 7.7 и почему не пришлось пересобирать чарты?

---

## 8. Если что-то пошло не так

- **`docker network create bi-net`: сеть уже существует** — значит, остатки прошлого запуска: либо продолжай, либо сделай полную уборку (§9) и начни заново.
- **Порт 8123 или 8088 занят** — проверь `lsof -nP -iTCP:8123 -iTCP:8088 -sTCP:LISTEN`, останови занявший процесс или перезапусти контейнеры на других портах (и поправь URL/подключение).
- **ClickHouse: `Authentication failed` / `password is incorrect` при запросе с `--user bi --password bi`** — контейнер запущен без переменных `CLICKHOUSE_USER`/`CLICKHOUSE_PASSWORD`. Официальный образ разрешает пользователю `default` только `localhost`, поэтому пересоздай контейнер с переменными из §2: `docker rm -f clickhouse && docker volume rm clickhouse_data`, затем §2–3 заново.
- **`curl .../ping` долго не отвечает** — посмотри логи: `docker logs clickhouse | tail -n 50`; первый старт может занять 10–20 с.
- **`docker exec clickhouse clickhouse-client ...`: Connection refused** — контейнер ещё стартует или остановлен; проверь `docker ps`, дождись `ping` (§2).
- **`INSERT ... FROM INFILE '/data/...'`: file not found** — контейнер `clickhouse` должен быть запущен с монтированием `-v "$(pwd)/data:/data"`, а CSV должны лежать в `~/bi-lab/data` (запускай генератор из `~/bi-lab`, иначе не увидит `data`).
- **`schema.sql`: ошибка синтаксиса или зависимостей вьюх** — запускай именно `docker exec -i clickhouse clickhouse-client --user bi --password bi --multiquery < schema.sql`; скрипт удаляет старые вьюхи и таблицы и создаёт заново. После пересоздания схемы данные нужно загрузить заново (§3.2).
- **`v_anomalies` пуста или в ней не 10 строк** — проверь, что загрузились 7 770 строк продаж и что запущена актуальная `schema.sql`; вьюха использует оконные функции ClickHouse 24.8.
- **`docker build -t bi-lab-superset -f Dockerfile.superset .` падает** — нужен интернет для `pip install clickhouse-connect`; проверь доступ в сеть и повтори сборку (слои кешируются).
- **Superset: подключение к ClickHouse падает с `AUTHENTICATION_FAILED`** — проверь, что ClickHouse запущен с `CLICKHOUSE_USER=bi`, `CLICKHOUSE_PASSWORD=bi`, `CLICKHOUSE_DB=bi`, и что в URI `clickhousedb+connect://bi:bi@clickhouse:8123/bi`. Если контейнер ClickHouse пересоздавали без этих переменных — вернись к §2.
- **Superset долго не отвечает / `/health` не OK** — первый старт после `superset init` может занять до 60 с; смотри `docker logs superset | tail -n 50`.
- **Не пускает в Superset (`admin` / `Password123!`)** — проверь, что выполнил §5.2 (`superset db upgrade`, `create-admin`, `init`) до старта контейнера и что используется тот же volume `superset_home` и тот же `SUPERSET_SECRET_KEY`.
- **`setup_superset.py`: HTTP 4xx/5xx** — скрипт запускается **внутри контейнера** (`docker exec -i superset python < setup_superset.py`) и ходит на `http://localhost:8088`; проверь, что Superset запущен и отвечает `/health`, а в скрипте указан верный пароль `admin`. Если запускаешь скрипт снаружи — задай `SUPERSET_BASE=http://localhost:8088`.
- **`429 TOO MANY REQUESTS`** — сработал rate limiter Superset при частых API-запросах. Подожди минуту и перезапусти скрипт (в нём уже есть пауза `time.sleep(0.1)`); повторный запуск не создаст дублей.
- **`403 ... Custom SQL fields cannot contain sub-queries` на табличном чарте** — известная особенность Superset при разборе SQL-колонок: не используй в названиях колонок виртуального датасета запятые/пробелы/спецсимволы в таблицах, которые Superset не может разобрать (в скрипте для таблицы каналов используются безопасные `sale_date`, `channel`, `day_revenue`, `avg_week_before`). Если правишь SQL датасета вручную — переименуй колонки в простые идентификаторы.
- **Heatmap пишет `Unexpected error`** — в Superset 4.1.1 есть legacy-плагин `heatmap` и новый ECharts-плагин `heatmap_v2`; в скрипте используется `heatmap_v2`. При ручном создании выбирай ECharts-heatmap или используй скрипт.
- **Чарт пустой** — сначала должны быть созданы вьюхи и загружены данные (§2–3). Проверь: `docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT (SELECT count() FROM bi.sales_daily) AS sales, (SELECT count() FROM bi.credit_applications) AS credit_apps, (SELECT count() FROM bi.v_anomalies) AS anomalies FORMAT PrettyCompact"`.
- **Хочу пересоздать данные с нуля** — выполни `schema.sql` заново (§2), затем загрузку CSV (§3.2) и при желании пересоздай Superset (`docker rm -f superset && docker volume rm superset_home`, затем §5.2–5.4).
- **Хочу пересоздать только дашборды Superset** — просто ещё раз запусти `docker exec -i superset python < setup_superset.py`: скрипт пересоздаст объекты `BI Lab`.

---

## 9. Остановить и удалить всё

```bash
docker rm -f clickhouse superset
docker network rm bi-net
docker volume rm clickhouse_data superset_home
docker image rm bi-lab-superset
rm -rf ~/bi-lab
```

Чтобы просто приостановить — `docker stop clickhouse superset` (данные в volume `clickhouse_data` и папка `~/bi-lab` сохранятся; после `docker start clickhouse superset` можно продолжить).

> 💡 Образы `clickhouse/clickhouse-server:24.8-alpine`, `apache/superset:4.1.1`, `python:3.12-slim` остаются в Docker — их можно использовать на следующих занятиях. Полная уборка образа Superset: `docker image rm apache/superset:4.1.1`.
