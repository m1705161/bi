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
