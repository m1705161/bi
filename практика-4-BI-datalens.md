# Практика 4. BI и предиктивная аналитика — вариант 2: DataLens open-source в Docker

Стек: **генератор данных → ClickHouse (DWH) → DataLens (open-source) (дашборды)**.

> Этот гайд — локальный вариант на DataLens open-source в Docker. Локальный вариант на Apache Superset в Docker — в файле `практика-4-BI-superset.md`. Аккаунт Яндекс Облака не нужен: ClickHouse, генератор и DataLens поднимаем локально в Docker, DataLens подключается к ClickHouse напрямую по Docker-сети.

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
│ generate_data.py   │ ───────► │ ClickHouse (DWH) │ ◄────────── │ DataLens (open-source)        │
│ синтетика 17 мес.  │          │ таблицы + вьюхи  │ ──────────► │ 2 дашборда         │
└────────────────────┘          └──────────────────┘             └────────────────────┘
```

| Компонент | Что делает |
|---|---|
| **ClickHouse** (`clickhouse`, порт 8123) | хранилище: сырые таблицы `sales_daily`, `categories`, `funnel`, `credit_applications` и SQL-вьюхи для дашбордов |
| **Генератор** (`generate_data.py`) | создаёт `data/sales_daily.csv` (7 770 строк) и `data/credit_applications.csv` (1 200 строк), без ML-зависимостей |
| **DataLens (open-source)** | BI-дашборды: прямое подключение к ClickHouse, 10 датасетов, 14 чартов и два дашборда собираются вручную в UI |

### Что получится в конце

Два дашборда в DataLens (open-source):

1. **«Продажи и аномалии»** — KPI (выручка ≈ 3 159 263 004 ₽, 184 174 заказа, средний чек ≈ 17 154 ₽), тренд по месяцам, доли категорий, каналы, воронка, матрица «месяц × категория», таблица аномалий (10 строк: 14.04.2026 и 27.11.2026 по 5 категориям) и таблица каналов в дни аномалий.
2. **«Онлайн-кредит»** — 1 200 кредитных заявок, доля дефолтов 27.0% и доля дефолтов по возрастным группам (от 33.5% до 21.1%). Это диагностика факторов риска перед будущей скоринговой моделью.

> ⚠️ В практике **нет** прогноза выручки, скоринга, вероятности дефолта и распределения бюджета — только факт и диагностика.

---

## 0.5. План на 2 часа

| Время | Блок | Что делаем | Чек-пойнт |
|---|---|---|---|
| 0:00–0:10 | Разминка | описательная и диагностическая аналитика, роль DWH и BI | — |
| 0:10–0:25 | DWH | сеть, ClickHouse, пользователь `bi`, схема `schema.sql` | `SHOW TABLES` показывает таблицы и вьюхи |
| 0:25–0:40 | Данные | генератор CSV + загрузка в ClickHouse | 7 770 строк продаж, 1 200 заявок, 10 аномалий |
| 0:40–1:05 | BI | запуск DataLens (open-source), подключение, датасеты | запуск DataLens в Docker, подключение ClickHouse, датасеты |
| 1:05–1:25 | BI + Разбор 1 | чарты и дашборд продаж | нашли причину провала 14.04 по каналам |
| 1:25–1:40 | BI + Разбор 2 | диагностика кредитного портфеля | увидели, в каких возрастах доля дефолтов выше |
| 1:40–2:00 | Итоги + уборка | задания §7 (включая 7.7 — меняем данные и обновляем дашборд), очистка §9 | дашборд пересчитался на новых данных, всё убрано |

> ⏱️ Самые долгие этапы: **скачивание образов** (`clickhouse/clickhouse-server:24.8-alpine`, `python:3.12-slim`), **скачивание образов DataLens и первый запуск стека** (9 контейнеров, может занять несколько минут). Скачай образы заранее (§1.3).

---

## 1. Пререквизиты

**1.1. Docker Desktop** — запущен.

**1.2. Свободные порты** `8123` (ClickHouse) и `8080` (DataLens):

```bash
lsof -nP -iTCP:8123 -iTCP:8080 -sTCP:LISTEN
```

Пустой вывод = свободно.

**1.3. Скачай образы заранее:**

```bash
docker pull clickhouse/clickhouse-server:24.8-alpine
docker pull python:3.12-slim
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
| **DataLens (open-source)** | http://localhost:8080 | `admin` | `admin` |
| **Docker-сеть** | `bi-net` | — | — |

> Все локальные пароли — демо, только для практической. База — `bi`; пользователь `bi` создаётся при первом старте контейнера через переменные `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD`, `CLICKHOUSE_DB`. Без них пользователь `default` в официальном образе доступен только с `localhost`, и BI-инструмент не сможет подключиться к ClickHouse.

---

## 2. Этап 1 — сеть и хранилище (ClickHouse)

Создаём сеть, чтобы контейнеры видели друг друга по именам (`clickhouse`):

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

## 5. Этап 4 — поднимаем DataLens open-source в Docker и подключаем ClickHouse

DataLens есть в **open-source**: его можно поставить локально в Docker, без аккаунта Яндекс Облака. ClickHouse и DataLens живут в соседних контейнерах, поэтому DataLens подключается к ClickHouse **напрямую** по HTTP (`clickhouse:8123`) — никакие CSV и облачные коннекторы не нужны.

> 💡 В open-source DataLens есть два режима визуализаций: с Highcharts (`HC=1`, внешний CDN `code.highcharts.com`) и без него — на D3. В проверенном локальном запуске мы **не включаем Highcharts** (`HC=0`): не зависим от внешнего CDN, а для наших дашбордов хватает D3-типов. Поэтому чарты собираем только из проверенных типов: **Indicator**, **Line chart**, **Pie/Donut chart**, **Pivot table**, **Table**. Столбчатые/баровые диаграммы с текстовыми категориями в нашей сборке зависали — их не используем.

> 📌 Интерфейс DataLens может быть на русском или английском в зависимости от языка браузера. Ниже названия кнопок даны как в английской локали, в скобках — смысл по-русски.

### 5.1. Запускаем DataLens локально

Возвращаемся в `~/bi-lab` (там уже лежат `schema.sql`, `generate_data.py` и работающий ClickHouse из §2–3):

```bash
cd ~/bi-lab
git clone --depth 1 https://github.com/datalens-tech/datalens.git
cd datalens
```

Запускаем стек DataLens **без Highcharts** (образы скачаются при первом запуске — это 9 контейнеров, может занять несколько минут):

```bash
HC=0 docker compose up -d
docker compose ps
```

Ждём, пока контейнеры поднимутся, и открываем в браузере **http://localhost:8080**. Логин и пароль по умолчанию: **`admin` / `admin`**.

Если UI долго висит на загрузке, открой консоль браузера: ошибки вида `code.highcharts.com ... 403` и `Highcharts is not defined` означают, что стек запущен с `HC=1`. Перезапусти без Highcharts:

```bash
cd ~/bi-lab/datalens
docker compose down
HC=0 docker compose up -d
```

> 💡 Порт UI по умолчанию `8080`. Если он занят, можно задать другой: `UI_PORT=8081 HC=0 docker compose up -d`.

**Подключаем ClickHouse к сети DataLens.** Compose создаёт сеть `datalens_default` (проект называется `datalens` — по имени папки). Подключим к ней контейнер `clickhouse`, чтобы DataLens видел хост `clickhouse`:

```bash
docker network connect datalens_default clickhouse
docker network inspect datalens_default | grep -o '"Name": "[^"]*"'
```

В выводе должны быть `clickhouse` и контейнеры DataLens.

### 5.2. Создаём воркбук и подключение к ClickHouse

1. Войди в DataLens под `admin` / `admin`.
2. Открой **Collections and workbooks** (Коллекции и воркбуки) → **Create** → **Workbook** (Воркбук). Название — `BI Lab`. Открой воркбук.
3. Нажми **Create connection** (Создать подключение) → выбери **ClickHouse**.
4. Заполни форму:
   - **Hostname**: `clickhouse`
   - **HTTP interface port**: `8123`
   - **Username**: `bi`
   - **Password**: `bi`
   - **Advanced connection settings** → переключи **TLS** в **Off**.
   
   > ⚠️ Порт именно `8123` (HTTP), а не `8443`. TLS для локального ClickHouse нужно выключить: с включённым TLS проверка падает с ошибкой вида `HTTPSConnectionPool ... WRONG_VERSION_NUMBER`.
5. Нажми **Check connection** (Проверить подключение) — должно быть успешно. Затем **Save changes** / **Create connection**, имя подключения — `BI Lab ClickHouse`.
6. На странице подключения слева должен появиться список таблиц и вьюх `bi.*` (в том числе `bi.v_sales_kpi`, `bi.v_anomalies`, `bi.v_credit_by_age`).

### 5.3. Создаём датасеты

В DataLens датасет создаётся **перетаскиванием** таблицы/вьюхи из левого списка в центральную область (клик по имени сам по себе ничего не делает).

Для каждого пункта таблицы ниже:

1. Открой подключение `BI Lab ClickHouse`.
2. **Перетащи** вьюху из списка слева в центральную область («Drag and drop tables to create links»).
3. Нажми **Save** → введи имя датасета → **Create**.

| Датасет (имя при сохранении) | Вьюха ClickHouse |
|---|---|
| `sales_kpi` | `bi.v_sales_kpi` |
| `sales_monthly` | `bi.v_sales_monthly` |
| `category_share` | `bi.v_category_share` |
| `channel_revenue` | `bi.v_channel_revenue` |
| `month_category` | `bi.v_month_category` |
| `funnel` | `bi.v_funnel` |
| `anomalies` | `bi.v_anomalies` |
| `channel_anomaly_days` | `bi.v_channel_anomaly_days` |
| `credit_kpi` | `bi.v_credit_kpi` |
| `credit_by_age` | `bi.v_credit_by_age` |

> 💡 Числовые поля в списке датасета могут отображаться в разделе Dimensions — это нормально: в мастере чарта при перетаскивании в секцию показателя DataLens сам применяет сумму. Если поле не принимается как показатель, открой датасет, выбери поле и задай агрегацию **Sum**.

> 💡 Датасет `sales_kpi` переиспользуется для трёх индикаторов, `credit_kpi` — для трёх индикаторов; отдельные датасеты под каждый KPI создавать не нужно.

### 5.4. Собираем чарты в мастере (Wizard)

Для каждого чарта:

1. Открой нужный датасет (или в воркбуке нажми **Create chart** и выбери датасет).
2. Нажми **Create chart** — мастер откроется в новой вкладке (если браузер блокирует вкладку, разреши всплывающие окна).
3. Вверху мастера нажми текущий тип диаграммы (по умолчанию **Column chart**) и выбери нужный тип.
4. Перетащи поля из левой панели в секции:
   - **Indicator**: поле → **Measure**.
   - **Line chart**: `month` → **X**, `revenue` → **Y**.
   - **Pie chart / Donut chart**: категория → **Categories**, показатель → **Measures**.
   - **Pivot table**: `month` → **Rows**, `category` → **Columns**, `revenue` → **Measures**.
   - **Table**: поля → **Columns** (новые поля встают левее уже добавленных; порядок можно поправить перетаскиванием или добавлять в обратном порядке).
5. Нажми **Save** → введи имя чарта → **Save**.

> 💡 Имена чартов ниже — простые, без символов `·` и `₽`: в проверенной версии с ними сохранение падало с `Failed to save chart`. Если сохранение не проходит, упрости имя (убери спецсимволы) и попробуй снова.

#### Дашборд 1 — «Продажи и аномалии» (10 чартов)

| Чарт | Датасет | Тип | Секции и поля |
|---|---|---|---|
| `Выручка` | `sales_kpi` | Indicator | **Measure**: `total_revenue` |
| `Заказы` | `sales_kpi` | Indicator | **Measure**: `total_orders` |
| `Средний чек` | `sales_kpi` | Indicator | **Measure**: `avg_check` |
| `Выручка по месяцам` | `sales_monthly` | Line chart | **X**: `month`; **Y**: `revenue` |
| `Доля категорий` | `category_share` | Pie chart | **Categories**: `category`; **Measures**: `revenue` |
| `Выручка по каналам` | `channel_revenue` | Donut chart | **Categories**: `channel`; **Measures**: `revenue` |
| `Выручка по месяцам и категориям` | `month_category` | Pivot table | **Rows**: `month`; **Columns**: `category`; **Measures**: `revenue` |
| `Воронка` | `funnel` | Table | **Columns**: `stage_order`, `stage`, `users` |
| `Аномалии` | `anomalies` | Table | **Columns**: `sale_date`, `category`, `revenue`, `z_score`, `direction` |
| `Дни аномалий по каналам` | `channel_anomaly_days` | Table | **Columns**: `sale_date`, `channel`, `day_revenue`, `avg_week_before` |

#### Дашборд 2 — «Онлайн-кредит» (4 чарта)

| Чарт | Датасет | Тип | Секции и поля |
|---|---|---|---|
| `Заявки` | `credit_kpi` | Indicator | **Measure**: `applications` |
| `Дефолты` | `credit_kpi` | Indicator | **Measure**: `defaults` |
| `Доля дефолтов` | `credit_kpi` | Indicator | **Measure**: `default_rate_pct` |
| `Дефолтность по возрастным группам` | `credit_by_age` | Table | **Columns**: `age_group`, `applications`, `defaults`, `default_rate_pct` |

Проверь пару чартов сразу:

- `Выручка` должен показать **3 159 263 003,52**.
- `Аномалии` — 10 строк: по 5 категорий на **14.04.2026** (провал) и **27.11.2026** (всплеск).
- `Доля дефолтов` — **27,00**.

### 5.5. Собираем два дашборда

1. Открой воркбук `BI Lab` → **Create dashboard** (Создать дашборд).
2. В пустом дашборде внизу есть панель блоков **Chart / Selector / Text / Header**. Для каждого чарта:
   - нажми **Chart** (Чарт) на нижней панели;
   - в панели справа нажми **Select** (Выбрать) и выбери чарт по имени (список отсортирован по новизне; если чартов много — прокрути);
   - нажми **Add** (Добавить) — чарт появится на дашборде.
3. Добавь все 10 чартов дашборда 1. Нажми **Save** → в модальном окне **Create dashboard** введи имя **`Продажи и аномалии`** → **Create**. Откроется URL вида `http://localhost:8080/...-prodazhi-i-anomalii`.
4. Вернись в воркбук `BI Lab` → **Create dashboard** и собери второй дашборд из 4 чартов кредитного портфеля. Имя — **`Онлайн-кредит`**.

> 💡 Если нужно добавить чарт в уже созданный дашборд: открой дашборд → **Edit** → если появилось окно про параллельное редактирование, нажми **Edit anyway** → **Chart → Select → Add** → **Save**.

Проверь результат на дашборде **«Продажи и аномалии»**:
- индикаторы: выручка **3 159 263 003,52**, заказы **184 174**, средний чек **17 153,68**;
- линейный график: 17 месяцев с июля 2025 по ноябрь 2026;
- таблица аномалий: **14.04.2026** и **27.11.2026**, по 5 категорий на дату;
- сводная таблица «месяц × категория»: 17 строк месяцев и 5 колонок категорий.

На дашборде **«Онлайн-кредит»**:
- заявки **1 200**, дефолты **324**, доля дефолтов **27,00**;
- таблица по возрастам: 5 строк (`до 30`, `30–39`, `40–49`, `50–59`, `60+`).

### 5.6. Как это устроено

```
ClickHouse (bi)  ← HTTP 8123, пользователь bi/bi, TLS Off
      ▲
      │ прямой запрос к вьюхам bi.v_*
DataLens open-source (Docker, localhost:8080)
      ▲
      │ воркбук BI Lab → 10 датасетов → 14 чартов → 2 дашборда
```

- DataLens **не копирует** данные: датасеты и чарты читают вьюхи ClickHouse при каждом обновлении.
- Поэтому после изменения данных в ClickHouse (задание 7.7) **не нужно** заново загружать CSV, пересоздавать датасеты или чарты — достаточно обновить страницу дашборда.
- Стек DataLens и ClickHouse — демо для локальной практики; для продакшена нужны постоянные секреты (см. `./init.sh --hc` в README DataLens), резервные копии, контроль доступа и мониторинг.

> 💡 Если локальный DataLens не нужен, просто останови его (`docker compose stop` в `~/bi-lab/datalens`) и продолжай работать с ClickHouse; данные в ClickHouse от этого не пострадают.

---

## 6. Этап 5 — разбираем дашборды

### Дашборд 1: «Продажи и аномалии»

| Панель (чарт) | Вопрос бизнеса | Уровень зрелости | Тип в DataLens |
|---|---|---|---|
| Выручка / Заказы / Средний чек | Сколько заработали? | Описательная | индикаторы |
| Выручка по месяцам | Как менялась выручка? | Описательная | линейная диаграмма |
| Доля категорий | Кто даёт выручку? | Описательная | круговая диаграмма |
| Выручка по каналам | Где продаём? | Описательная | кольцевая диаграмма |
| Воронка | Где теряем клиентов? | Описательная | таблица шагов воронки |
| Выручка по месяцам и категориям | Когда и что продаётся? | Диагностическая | сводная таблица |
| Аномалии | Что выбивается из ряда? | Диагностическая | таблица |
| Дни аномалий по каналам | Почему это произошло? | Диагностическая | таблица |

Ожидаемые цифры: общая выручка ≈ **3 159 263 004 ₽**, заказов **184 174**, средний чек ≈ **17 154 ₽**. По категориям: ноутбуки 35.8%, смартфоны 34.4%, наушники 13.8%, умные часы 10.3%, аксессуары 5.7%. По каналам: приложение 40%, сайт 35%, маркетплейс ~25%.

Воронка (таблица `Воронка`): 1 450 000 визитов → 610 000 просмотров товара (42.1%) → 240 000 корзин (39.3%) → 96 000 оформленных заказов (40%) → 71 000 оплат (74%); сквозная конверсия ~4.9%.

**Диагностика через drill-down.** В таблице аномалий две даты: `14.04.2026` (провал во всех категориях, z-score от −16.79 до −8.35) и `27.11.2026` (всплеск во всех категориях, z-score от 16.5 до 34.2). Чтобы понять «почему», смотрим таблицу каналов:

- `14.04.2026`: сайт 425 673 ₽ против 2 067 999 ₽ в среднем за 7 дней до, приложение 488 428 ₽ против 2 390 051 ₽ — падение примерно на 80%; маркетплейс 1 519 570 ₽ против 1 485 060 ₽ — без изменений. Значит, это не «бизнес упал», а **сбой собственных каналов**.
- `27.11.2026`: сайт 8 855 979 ₽ против 2 841 887 ₽, приложение 9 963 052 ₽ против 3 058 427 ₽ — рост в 3 раза (Чёрная пятница); маркетплейс 2 002 940 ₽ против 1 930 334 ₽ — почти без изменений.

### Дашборд 2: «Онлайн-кредит»

| Панель (чарт) | Вопрос бизнеса | Уровень зрелости | Тип в DataLens |
|---|---|---|---|
| Заявки | Сколько заявок в портфеле? | Описательная | индикатор |
| Дефолты | Сколько заявок закончилось дефолтом? | Описательная | индикатор |
| Доля дефолтов | Какая доля заявок закончилась дефолтом? | Описательная | индикатор |
| Дефолтность по возрастным группам | В каких возрастах риск выше? | Диагностическая | таблица |

Ожидаемые цифры: заявок **1 200**, дефолтов **324**, доля дефолтов **27,0%**. По возрастным группам: до 30 лет — **33,5%** (230 заявок, 77 дефолтов), 30–39 — **26,8%** (265, 71), 40–49 — **27,9%** (247, 69), 50–59 — **25,4%** (240, 61), 60+ — **21,1%** (218, 46).

> 💡 Это **диагностика**, а не скоринг: мы не строим модель и не считаем вероятность дефолта для конкретной заявки. Мы отвечаем на вопрос «где в портфеле доля дефолтов выше и требует ли сегмент внимания перед моделированием». Для предиктивной модели понадобятся признаки, целевая переменная, train/test, метрики качества и контроль утечек — это следующий шаг после BI.

> 💡 Заметь разницу уровней: **описательная** аналитика отвечает «сколько продали» и «какова доля дефолтов», **диагностическая** — «почему упали 14 апреля» и «в каких сегментах доля дефолтов выше». Предиктивной и предписывающей аналитики в этой практике нет.

---

## 7. Самостоятельные задания

Выполняй SQL-запросы в консоли ClickHouse (`docker exec clickhouse clickhouse-client --user bi --password bi --query "..."`) из папки `~/bi-lab`. Результаты новых запросов можно оформить новым чартом в DataLens.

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

**7.6. Собери свой чарт в DataLens руками:** открой воркбук `BI Lab` → датасет `sales_monthly` → **Create chart** → тип **Line chart** → **X**: `month`, **Y**: `revenue` → **Save** (например, `Выручка по месяцам вручную`) → добавь чарт на дашборд через **Edit → Chart → Select → Add** → **Save**. Это те самые шаги «подключение → датасет → чарт → дашборд» из лекции 25.

**7.7. Живое обновление: меняем данные — дашборд обновляется.** Убедимся, что дашборд DataLens — не статичная картинка: поменяем даты событий в генераторе, перезальём таблицы в ClickHouse и увидим новые цифры на дашборде. **Пересобирать датасеты и чарты не нужно** — они читают вьюхи ClickHouse напрямую.

1. Перейди в `~/bi-lab` и замени две даты в `generate_data.py`:

```bash
cd ~/bi-lab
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

3. Проверь новые даты и KPI в ClickHouse:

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

4. Открой в браузере дашборд **«Продажи и аномалии»** и обнови страницу (F5 / кнопка обновления). Если открыт старый таб — переключись на него и обнови.

Что должно измениться на дашборде 1:
- индикаторы: выручка ≈ **3 157 527 679,92 ₽**, заказы **184 166**, средний чек **17 145**;
- таблица `Аномалии`: вместо 14.04 и 27.11 теперь **15.05.2026** (провал) и **30.10.2026** (всплеск) по 5 категорий;
- таблица `Дни аномалий по каналам`: новые даты, у провала 15.05 сайт и приложение просели, маркетплейс почти не изменился;
- линейный график и сводная таблица: апрель стал выше, май ниже, октябрь вырос, ноябрь снизился.

> 💡 Если дашборд всё ещё показывает старые цифры: обнови страницу, проверь, что ClickHouse действительно вернул новые значения запросом выше, и при необходимости уменьши **Cache TTL in seconds** в настройках подключения `BI Lab ClickHouse` (например, до `0`) → **Save changes**, затем обнови дашборд. В проверенном локальном запуске данные обновились сразу после перезагрузки страницы.

**Вопросы для обсуждения:**

- Почему детектор аномалий не срабатывает на обычном сезонном спаде и срабатывает на 14.04.2026? Что изменилось бы при простом z-score по среднему?
- Какие ещё разрезы стоит добавить в дашборд продаж, чтобы быстрее находить причину аномалий (день недели, город, устройство, промо)?
- Какие данные и проверки нужны, чтобы перейти от диагностики кредитного портфеля к скоринговой модели? Какие риски (утечка целевой переменной, смещение выборки, маленькие сегменты, предвзятость)?
- Чем отличаются локальный Superset и локальный DataLens open-source для реального проекта (язык и удобство UI, набор типов чартов, зависимость от Highcharts/D3, подключение к БД, совместная работа, стоимость владения)?
- Что изменилось на дашборде после задания 7.7 и почему не пришлось пересобирать чарты?

---

## 8. Если что-то пошло не так

- **`docker network create bi-net`: сеть уже существует** — значит, остатки прошлого запуска: либо продолжай, либо сделай полную уборку (§9) и начни заново.
- **Порт 8123 или 8080 занят** — проверь `lsof -nP -iTCP:8123 -iTCP:8080 -sTCP:LISTEN`; останови занявший процесс или задай `UI_PORT=8081` для DataLens.
- **ClickHouse: `Authentication failed` / `password is incorrect` при запросе с `--user bi --password bi`** — контейнер запущен без переменных `CLICKHOUSE_USER`/`CLICKHOUSE_PASSWORD`. Официальный образ разрешает пользователю `default` только `localhost`, поэтому пересоздай контейнер с переменными из §2: `docker rm -f clickhouse && docker volume rm clickhouse_data`, затем §2–3 заново.
- **`curl .../ping` долго не отвечает** — посмотри логи: `docker logs clickhouse | tail -n 50`; первый старт может занять 10–20 с.
- **`docker exec clickhouse clickhouse-client ...`: Connection refused** — контейнер ещё стартует или остановлен; проверь `docker ps`, дождись `ping` (§2).
- **`INSERT ... FROM INFILE '/data/...'`: file not found** — контейнер `clickhouse` должен быть запущен с монтированием `-v "$(pwd)/data:/data"`, а CSV должны лежать в `~/bi-lab/data` (запускай генератор из `~/bi-lab`, иначе не увидит `data`).
- **`schema.sql`: ошибка синтаксиса или зависимостей вьюх** — запускай именно `docker exec -i clickhouse clickhouse-client --user bi --password bi --multiquery < schema.sql`; скрипт удаляет старые вьюхи и таблицы и создаёт заново. После пересоздания схемы данные нужно загрузить заново (§3.2).
- **`v_anomalies` пуста или в ней не 10 строк** — проверь, что загрузились 7 770 строк продаж и что запущена актуальная `schema.sql`; вьюха использует оконные функции ClickHouse 24.8.
- **DataLens: UI висит на загрузке, в консоли `code.highcharts.com` 403 / `Highcharts is not defined`** — стек запущен с `HC=1` в сети, где внешний CDN недоступен. Перезапусти без Highcharts: `cd ~/bi-lab/datalens && docker compose down && HC=0 docker compose up -d`. Используй типы чартов из §5.4 (Indicator, Line, Pie/Donut, Pivot table, Table).
- **DataLens: не удаётся войти `admin/admin`** — это дефолт локального compose; если ты запускал `./init.sh` и генерировал случайные секреты, пароль лежит в `.env`/выводе скрипта. Для практики проще пересоздать локальный стек по §5.1.
- **DataLens: Check connection падает с `WRONG_VERSION_NUMBER`/SSL** — в форме подключения включён TLS. Открой **Advanced connection settings** → **TLS Off**; порт должен быть `8123`.
- **DataLens: Check connection не находит хост `clickhouse`** — контейнер ClickHouse не подключён к сети DataLens: выполни `docker network connect datalens_default clickhouse` (и проверь `docker network inspect datalens_default`).
- **DataLens: таблица не добавляется в датасет** — её нужно **перетащить** из левого списка в центральную область, а не кликнуть.
- **DataLens: числовое поле не попадает в показатель / чарт пустой** — в датасете открой поле и задай агрегацию **Sum**; в мастере перетаскивай поле именно в секцию Measure/Measures/Y.
- **DataLens: `Failed to save chart`** — упрости имя чарта, убери символы `·`, `₽` и другие спецзнаки; подожди пару секунд и нажми Save ещё раз.
- **DataLens: столбчатая/барная диаграмма с текстовыми категориями зависает или не строится** — в локальной D3-сборке используем проверенные типы из §5.4; каналы показываем Donut chart, воронку — таблицей, возрастные группы — таблицей, матрицу — сводной таблицей.
- **DataLens: не открывается новая вкладка при Create chart / Create dashboard** — разреши всплывающие окна для `localhost:8080` или открой объект из списка воркбука.
- **DataLens: в Edit появляется окно «Edit anyway»** — подтверди **Edit anyway**, это предупреждение о параллельном редактировании/блокировке.
- **DataLens: дашборд показывает старые цифры после обновления ClickHouse** — обнови страницу; проверь новые значения SQL-запросом; уменьши **Cache TTL in seconds** в подключении (например, `0`) → **Save changes**; пересобирать чарты не нужно.
- **DataLens: не хватает места / долго стартует** — первый запуск тянет образы 9 контейнеров; посмотри `docker compose ps` и логи `docker compose logs -f ui` в `~/bi-lab/datalens`.
- **Хочу пересоздать данные с нуля** — выполни `schema.sql` заново (§2), затем загрузку CSV (§3.2); DataLens подхватит новые данные из ClickHouse без пересборки чартов (обнови страницу дашборда).

---

## 9. Остановить и удалить всё

Сначала отключим ClickHouse от сети DataLens, затем остановим и удалим стек DataLens вместе с его volume:

```bash
cd ~/bi-lab
docker network disconnect datalens_default clickhouse 2>/dev/null || true
cd ~/bi-lab/datalens
docker compose down -v
cd ~/bi-lab
docker network rm datalens_default 2>/dev/null || true
```

Теперь удаляем ClickHouse и рабочую папку:

```bash
docker rm -f clickhouse
docker network rm bi-net
docker volume rm clickhouse_data
rm -rf ~/bi-lab
```

Чтобы просто приостановить работу без удаления — останови DataLens и ClickHouse:

```bash
cd ~/bi-lab/datalens && docker compose stop
docker stop clickhouse
```

Данные ClickHouse в volume `clickhouse_data` и папка `~/bi-lab` (включая клон DataLens и дашборды в volume стека) сохранятся; после `docker start clickhouse` и `cd ~/bi-lab/datalens && HC=0 docker compose up -d` можно продолжить (не забудь снова проверить, что ClickHouse в сети `datalens_default`: `docker network connect datalens_default clickhouse`).
