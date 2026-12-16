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
