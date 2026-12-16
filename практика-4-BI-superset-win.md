# Практика 4 (Windows). BI и предиктивная аналитика — вариант 1: Apache Superset в Docker

Стек: **генератор данных → ClickHouse (DWH) → Apache Superset (дашборды)**.

> Этот гайд — локальный вариант на Apache Superset в Docker. Windows-вариант на DataLens open-source в Docker — в файле `практика-4-BI-datalens-win.md`. Для локального Superset DataLens не нужен: ClickHouse и Superset поднимаем в Docker, дашборды Superset строятся автоматически через API.

Это практическое занятие к лекциям **«Предиктивная аналитика в цифровой экономике» (лекция 21)** и **«Интеллектуальные системы анализа: от описательной аналитики BI к диагностической и предиктивной» (лекция 25)**. Мы собираем мини-контур аналитики интернет-магазина электроники: 17 месяцев продаж и 1 200 кредитных заявок. В этой версии **нет Python + ML**: мы делаем слой хранения на **ClickHouse**, а в BI показываем **только факт и диагностику** — описательную и диагностическую аналитику. Прогноз, скоринг и предписывающие рекомендации остаются темой лекций и самостоятельной работы.

> 🪟 **Только Windows (Docker Desktop).** Все команды — в **PowerShell** (подойдёт и «Windows PowerShell» 5.1, и «PowerShell 7»; CMD не подойдёт — там другой синтаксис). macOS-версия: `практика-4-BI-superset.md`.
>
> 📁 Все вспомогательные файлы практики (`schema.sql`, `generate_data.py`, `setup_superset.py`, `Dockerfile.superset`) лежат в этой же папке; в §1.4 они копируются в рабочую папку `$HOME\bi-lab`.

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

```powershell
Get-NetTCPConnection -LocalPort 8123,8088 -State Listen -ErrorAction SilentlyContinue
```

Пустой вывод = свободно.

**1.3. Скачай образы заранее:**

```powershell
docker pull clickhouse/clickhouse-server:24.8-alpine
docker pull python:3.12-slim
docker pull apache/superset:4.1.1
```

**1.4. Рабочая папка.** Открой PowerShell в папке практики (где лежат `schema.sql`, `generate_data.py`, `setup_superset.py`, `Dockerfile.superset`): в Проводнике ПКМ по папке → **Открыть в терминале**. Создай рабочую папку и скопируй в неё готовые файлы:

```powershell
New-Item -ItemType Directory -Force "$HOME\bi-lab\data" | Out-Null
Copy-Item -Path ".\schema.sql", ".\generate_data.py", ".\setup_superset.py", ".\Dockerfile.superset" -Destination "$HOME\bi-lab" -Force
Set-Location "$HOME\bi-lab"
```

Дальше все команды — из этой папки. В PowerShell нет bash-heredoc `<<`, поэтому файлы не набираем вручную: они уже лежат в папке практики и скопированы в `$HOME\bi-lab`. Если используешь перенос строки PowerShell, символ продолжения — обратная кавычка `` ` `` в конце строки (без пробела после неё).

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

```powershell
docker network create bi-net
```

Поднимаем ClickHouse. Volume `clickhouse_data` хранит базу между перезапусками, а папка `./data` монтируется как `/data` — из неё ClickHouse загрузит CSV:

```powershell
docker run -d --name clickhouse --network bi-net `
  -p 8123:8123 `
  -v clickhouse_data:/var/lib/clickhouse `
  -v "${PWD}/data:/data" `
  -e CLICKHOUSE_USER=bi `
  -e CLICKHOUSE_PASSWORD=bi `
  -e CLICKHOUSE_DB=bi `
  -e CLICKHOUSE_DEFAULT_ACCESS_MANAGEMENT=1 `
  clickhouse/clickhouse-server:24.8-alpine
```

> 💡 В PowerShell `${PWD}` подставляет текущую папку в формате Windows; Docker Desktop сам преобразует путь для контейнера.

Ждём готовности и проверяем доступ:

```powershell
do { Start-Sleep -Seconds 1 } until ((curl.exe -sf http://localhost:8123/ping) -match 'Ok')
curl.exe -sS "http://localhost:8123/?query=SELECT%201" --user bi:bi
```

> ⚠️ Именно **`curl.exe`**, а не `curl`: в PowerShell `curl` — это алиас `Invoke-WebRequest`, у него другие флаги и `-fs` не сработает.

Должно вывести `1`.

**2.1. Схема БД `schema.sql`** — четыре сырые таблицы (`categories`, `sales_daily`, `funnel`, `credit_applications`) и десять вьюх для дашбордов. Все таблицы — `MergeTree`; справочники заполняются сразу. Вьюха `v_anomalies` считает робастный z-score по медиане и MAD в окне ±7 дней по дневной выручке категории; `v_channel_anomaly_days` — выручку каналов в дни аномалий и среднее за 7 дней до них.

Файл `schema.sql` уже лежит в папке практики и скопирован в `$HOME\bi-lab` в §1.4 — создавать его заново не нужно.

Создаём схему (скрипт идемпотентен: удаляет старые вьюхи и таблицы и создаёт заново):

В PowerShell нет перенаправления `<`, поэтому копируем файл внутрь контейнера и запускаем `clickhouse-client` через `sh -c` внутри контейнера:

```powershell
docker cp schema.sql clickhouse:/tmp/schema.sql
docker exec clickhouse sh -c "clickhouse-client --user bi --password bi --multiquery < /tmp/schema.sql"
```

Проверяем, что таблицы и вьюхи созданы:

```powershell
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

Файл `generate_data.py` уже лежит в папке практики и скопирован в `$HOME\bi-lab` в §1.4 — создавать его заново не нужно.

Запускаем генерацию (Python-контейнер без установки пакетов, скрипт использует только стандартную библиотеку):

```powershell
docker run --rm -v "${PWD}:/app" -w /app python:3.12-slim python generate_data.py
```

Ожидаемый вывод:

```
sales_daily: 7770 строк
credit_applications: 1200 строк, дефолтов: 324
```

**3.2. Загружаем CSV в ClickHouse.** ClickHouse читает файлы из смонтированной папки `/data`; `CSVWithNames` берёт первую строку как заголовки:

```powershell
docker exec clickhouse clickhouse-client --user bi --password bi --query "INSERT INTO bi.sales_daily FROM INFILE '/data/sales_daily.csv' FORMAT CSVWithNames"
```

```powershell
docker exec clickhouse clickhouse-client --user bi --password bi --query "INSERT INTO bi.credit_applications FROM INFILE '/data/credit_applications.csv' FORMAT CSVWithNames"
```

Проверяем счётчики:

```powershell
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT (SELECT count() FROM bi.sales_daily) AS sales, (SELECT count() FROM bi.credit_applications) AS credit_apps, (SELECT count() FROM bi.categories) AS categories, (SELECT count() FROM bi.funnel) AS funnel FORMAT PrettyCompact"
```

Должно быть: `sales = 7770`, `credit_apps = 1200`, `categories = 5`, `funnel = 5`.

Проверяем расчётные вьюхи:

```powershell
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT * FROM bi.v_sales_kpi FORMAT PrettyCompact"
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT count() AS anomalies FROM bi.v_anomalies FORMAT PrettyCompact"
```

Ожидаемо: выручка `3159263003.52`, заказов `184174`, средний чек `17153.68`; аномалий — 10 строк (по 5 категорий на 14.04.2026 и 27.11.2026).

> 💡 Загляни в данные: `docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT * FROM bi.sales_daily LIMIT 5 FORMAT PrettyCompact"`.

---

## 5. Этап 4 — Superset: запуск и автопостроение дашбордов

Superset поднимаем в Docker на порту **8088**. Базовый образ `apache/superset:4.1.1` не содержит драйвер ClickHouse `clickhouse-connect`, поэтому собираем тонкий образ `bi-lab-superset` поверх него.

### 5.1. Собираем образ Superset с драйвером ClickHouse

Файл `Dockerfile.superset` уже лежит в папке практики и скопирован в `$HOME\bi-lab` в §1.4. Его содержимое:

```dockerfile
FROM apache/superset:4.1.1
USER root
RUN pip install --no-cache-dir clickhouse-connect
USER superset
```

```powershell
docker build -t bi-lab-superset -f Dockerfile.superset .
```

### 5.2. Инициализируем базу метаданных Superset

Superset хранит пользователей, подключения, чарты и дашборды в отдельном volume `superset_home`. Инициализация выполняется один раз отдельным контейнером:

```powershell
docker volume create superset_home

docker run --rm --network bi-net `
  -v superset_home:/app/superset_home `
  -e SUPERSET_SECRET_KEY=bi-lab-superset-secret-key-2026-0123456789 `
  bi-lab-superset `
  bash -c "superset db upgrade && superset fab create-admin --username admin --firstname Admin --lastname Lab --email admin@example.com --password 'Password123!' && superset init"
```

> 🔑 `SUPERSET_SECRET_KEY` — демо-ключ для локальной практики. В init-контейнере и в рабочем контейнере ниже он должен совпадать.

### 5.3. Запускаем Superset и ждём health-check

```powershell
docker run -d --name superset --network bi-net `
  -p 8088:8088 `
  -v superset_home:/app/superset_home `
  -e SUPERSET_SECRET_KEY=bi-lab-superset-secret-key-2026-0123456789 `
  bi-lab-superset
```

```powershell
do { Start-Sleep -Seconds 2 } until (curl.exe -sf http://localhost:8088/health)
Write-Host "Superset готов: http://localhost:8088"
```

Логин: `admin` / `Password123!`.

### 5.4. Автопостроение: `setup_superset.py`

Скрипт обращается к API Superset **изнутри контейнера**: логинится, получает CSRF-токен, подключает ClickHouse `DWH Lab` (`clickhousedb+connect://bi:bi@clickhouse:8123/bi`), создаёт 13 виртуальных датасетов, 13 чартов и два дашборда. Повторный запуск безопасен: скрипт удаляет только прошлые объекты `BI Lab`.

Файл `setup_superset.py` уже лежит в папке практики и скопирован в `$HOME\bi-lab` в §1.4 — создавать его заново не нужно.

```powershell
docker cp setup_superset.py superset:/tmp/setup_superset.py
docker exec superset python /tmp/setup_superset.py
```

> 💡 В PowerShell нет перенаправления `<`, поэтому файл копируется внутрь контейнера и запускается оттуда — так кириллица в названиях чартов не пострадает от кодировки PowerShell.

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

```powershell
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT channel, sumIf(revenue, sale_date = '2026-04-14') AS on_outage_day, round(sumIf(revenue, sale_date BETWEEN '2026-04-07' AND '2026-04-13') / 7) AS avg_week_before FROM bi.sales_daily WHERE sale_date BETWEEN '2026-04-07' AND '2026-04-14' GROUP BY channel ORDER BY channel FORMAT PrettyCompact"
```

**7.2. Разложи выручку по месяцам с ростом месяц к месяцу (MoM), найди просадки:**

```powershell
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT month, revenue, round(100.0 * (revenue / nullIf(prev_revenue, 0) - 1), 1) AS mom_pct FROM (SELECT month, revenue, lagInFrame(revenue) OVER (ORDER BY month) AS prev_revenue FROM bi.v_sales_monthly) ORDER BY month FORMAT PrettyCompact"
```

**7.3. Посчитай конверсию между шагами воронки:**

```powershell
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT stage, users, round(100.0 * users / nullIf(lagInFrame(users) OVER (ORDER BY stage_order), 0), 1) AS step_conversion_pct FROM bi.v_funnel ORDER BY stage_order FORMAT PrettyCompact"
```

**7.4. Поэкспериментируй с порогом аномалий:** в `schema.sql` во вьюхе `v_anomalies` замени условие `abs(z_score) >= 4` на `>= 3` (или `>= 5`) и пересоздай схему и данные по §2–3. Сколько строк станет в `v_anomalies`? Почему робастный z-score по медиане и MAD устойчивее обычного z-score по среднему, особенно когда в данных есть Чёрная пятница?

**7.5. Диагностика кредитного портфеля по доходу:** посчитай долю дефолтов по группам дохода и объясни, какой сегмент выглядит рискованнее:

```powershell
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

```powershell
$text = Get-Content generate_data.py -Raw -Encoding UTF8
$text = $text -replace 'OUTAGE = date\(2026, 4, 14\)', 'OUTAGE = date(2026, 5, 15)'
$text = $text -replace 'BLACK_FRIDAY = date\(2026, 11, 27\)', 'BLACK_FRIDAY = date(2026, 10, 30)'
Set-Content -Path generate_data.py -Value $text -Encoding UTF8
Select-String -Path generate_data.py -Pattern '^(OUTAGE|BLACK_FRIDAY)'
```

Должно вывести `OUTAGE = date(2026, 5, 15)` и `BLACK_FRIDAY = date(2026, 10, 30)`.

2. Перегенерируй CSV и перезалей таблицы. **Обязательно `TRUNCATE` перед вставкой** — иначе строки продублируются (7 770 → 15 540) и KPI удвоится:

```powershell
docker run --rm -v "${PWD}:/app" -w /app python:3.12-slim python generate_data.py
docker exec clickhouse clickhouse-client --user bi --password bi --query "TRUNCATE TABLE bi.sales_daily"
docker exec clickhouse clickhouse-client --user bi --password bi --query "TRUNCATE TABLE bi.credit_applications"
docker exec clickhouse clickhouse-client --user bi --password bi --query "INSERT INTO bi.sales_daily FROM INFILE '/data/sales_daily.csv' FORMAT CSVWithNames"
docker exec clickhouse clickhouse-client --user bi --password bi --query "INSERT INTO bi.credit_applications FROM INFILE '/data/credit_applications.csv' FORMAT CSVWithNames"
```

3. Проверь, что новые даты появились во вьюхах:

```powershell
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT sale_date, count() AS categories, min(z_score) AS min_z, max(z_score) AS max_z FROM bi.v_anomalies GROUP BY sale_date ORDER BY sale_date FORMAT PrettyCompact"
docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT * FROM bi.v_sales_kpi FORMAT PrettyCompact"
```

Ожидаемо:

| sale_date | categories | min_z | max_z |
|---|---|---|---|
| 2026-05-15 | 5 | -20.09 | -10.68 |
| 2026-10-30 | 5 | 18.85 | 32.22 |

`v_sales_kpi`: `total_revenue = 3157527679.92`, `total_orders = 184166`, `avg_check = 17145`.

4. Обнови страницу дашборда (**F5** / **Ctrl+R**; если браузер показывает старые цифры — **Ctrl+Shift+R** или кнопка **Обновить** на дашборде). Пересобирать чарты и запускать `setup_superset.py` не нужно: они читают таблицы и вьюхи ClickHouse при каждом запросе.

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
- **Порт 8123 или 8088 занят** — проверь `Get-NetTCPConnection -LocalPort 8123,8088 -State Listen -ErrorAction SilentlyContinue`, останови занявший процесс или перезапусти контейнеры на других портах (и поправь URL/подключение).
- **ClickHouse: `Authentication failed` / `password is incorrect` при запросе с `--user bi --password bi`** — контейнер запущен без переменных `CLICKHOUSE_USER`/`CLICKHOUSE_PASSWORD`. Официальный образ разрешает пользователю `default` только `localhost`, поэтому пересоздай контейнер с переменными из §2: `docker rm -f clickhouse; docker volume rm clickhouse_data`, затем §2–3 заново.
- **`curl .../ping` долго не отвечает** — посмотри логи: `docker logs --tail 50 clickhouse`; первый старт может занять 10–20 с.
- **`docker exec clickhouse clickhouse-client ...`: Connection refused** — контейнер ещё стартует или остановлен; проверь `docker ps`, дождись `ping` (§2).
- **`INSERT ... FROM INFILE '/data/...'`: file not found** — контейнер `clickhouse` должен быть запущен с монтированием `-v "${PWD}/data:/data"`, а CSV должны лежать в `$HOME\bi-lab\data` (запускай генератор из `$HOME\bi-lab`, иначе не увидит `data`).
- **`schema.sql`: ошибка синтаксиса или зависимостей вьюх** — запускай именно `docker cp schema.sql clickhouse:/tmp/schema.sql` и затем `docker exec clickhouse sh -c "clickhouse-client --user bi --password bi --multiquery < /tmp/schema.sql"`; скрипт удаляет старые вьюхи и таблицы и создаёт заново. После пересоздания схемы данные нужно загрузить заново (§3.2).
- **`v_anomalies` пуста или в ней не 10 строк** — проверь, что загрузились 7 770 строк продаж и что запущена актуальная `schema.sql`; вьюха использует оконные функции ClickHouse 24.8.
- **`docker build -t bi-lab-superset -f Dockerfile.superset .` падает** — нужен интернет для `pip install clickhouse-connect`; проверь доступ в сеть и повтори сборку (слои кешируются).
- **Superset: подключение к ClickHouse падает с `AUTHENTICATION_FAILED`** — проверь, что ClickHouse запущен с `CLICKHOUSE_USER=bi`, `CLICKHOUSE_PASSWORD=bi`, `CLICKHOUSE_DB=bi`, и что в URI `clickhousedb+connect://bi:bi@clickhouse:8123/bi`. Если контейнер ClickHouse пересоздавали без этих переменных — вернись к §2.
- **Superset долго не отвечает / `/health` не OK** — первый старт после `superset init` может занять до 60 с; смотри `docker logs --tail 50 superset`.
- **Не пускает в Superset (`admin` / `Password123!`)** — проверь, что выполнил §5.2 (`superset db upgrade`, `create-admin`, `init`) до старта контейнера и что используется тот же volume `superset_home` и тот же `SUPERSET_SECRET_KEY`.
- **`setup_superset.py`: HTTP 4xx/5xx** — скрипт запускается **внутри контейнера** (`docker cp setup_superset.py superset:/tmp/setup_superset.py`, затем `docker exec superset python /tmp/setup_superset.py`) и ходит на `http://localhost:8088`; проверь, что Superset запущен и отвечает `/health`, а в скрипте указан верный пароль `admin`. Если запускаешь скрипт снаружи — задай `$env:SUPERSET_BASE = "http://localhost:8088"`.
- **`429 TOO MANY REQUESTS`** — сработал rate limiter Superset при частых API-запросах. Подожди минуту и перезапусти скрипт (в нём уже есть пауза `time.sleep(0.1)`); повторный запуск не создаст дублей.
- **`403 ... Custom SQL fields cannot contain sub-queries` на табличном чарте** — известная особенность Superset при разборе SQL-колонок: не используй в названиях колонок виртуального датасета запятые/пробелы/спецсимволы в таблицах, которые Superset не может разобрать (в скрипте для таблицы каналов используются безопасные `sale_date`, `channel`, `day_revenue`, `avg_week_before`). Если правишь SQL датасета вручную — переименуй колонки в простые идентификаторы.
- **Heatmap пишет `Unexpected error`** — в Superset 4.1.1 есть legacy-плагин `heatmap` и новый ECharts-плагин `heatmap_v2`; в скрипте используется `heatmap_v2`. При ручном создании выбирай ECharts-heatmap или используй скрипт.
- **Чарт пустой** — сначала должны быть созданы вьюхи и загружены данные (§2–3). Проверь: `docker exec clickhouse clickhouse-client --user bi --password bi --query "SELECT (SELECT count() FROM bi.sales_daily) AS sales, (SELECT count() FROM bi.credit_applications) AS credit_apps, (SELECT count() FROM bi.v_anomalies) AS anomalies FORMAT PrettyCompact"`.
- **Хочу пересоздать данные с нуля** — выполни `schema.sql` заново (§2), затем загрузку CSV (§3.2) и при желании пересоздай Superset (`docker rm -f superset; docker volume rm superset_home`, затем §5.2–5.4).
- **Хочу пересоздать только дашборды Superset** — просто ещё раз запусти `docker cp setup_superset.py superset:/tmp/setup_superset.py` и `docker exec superset python /tmp/setup_superset.py`: скрипт пересоздаст объекты `BI Lab`.

---

## 9. Остановить и удалить всё

```powershell
docker rm -f clickhouse superset
docker network rm bi-net
docker volume rm clickhouse_data superset_home
docker image rm bi-lab-superset
Remove-Item -Recurse -Force "$HOME\bi-lab" -ErrorAction SilentlyContinue
```

Чтобы просто приостановить — `docker stop clickhouse superset` (данные в volume `clickhouse_data` и папка `$HOME\bi-lab` сохранятся; после `docker start clickhouse superset` можно продолжить).

> 💡 Образы `clickhouse/clickhouse-server:24.8-alpine`, `apache/superset:4.1.1`, `python:3.12-slim` остаются в Docker — их можно использовать на следующих занятиях. Полная уборка образа Superset: `docker image rm apache/superset:4.1.1`.
