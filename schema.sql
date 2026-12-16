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
