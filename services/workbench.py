"""Serviços adicionais de exploração, limpeza, busca e alinhamento.

Não altera cdc_events nem process_samples. Persistência própria usa tabelas ui_*.
"""
import json
import uuid
import numpy as np
import pandas as pd
from services.catalog import catalog
from services.db import exists


def _identifier(name):
    return '"' + str(name).replace('"', '""') + '"'


def save_cleansing_recipe(conn, name, signal, method, window, parameters=None):
    conn.execute("""CREATE TABLE IF NOT EXISTS ui_cleansing_recipes(
        recipe_id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL, signal_name VARCHAR NOT NULL,
        method VARCHAR NOT NULL, window_size INTEGER NOT NULL, parameters JSON,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    rid = str(uuid.uuid4())
    conn.execute("INSERT INTO ui_cleansing_recipes VALUES (?, ?, ?, ?, ?, CAST(? AS JSON), CURRENT_TIMESTAMP)",
                 [rid, name, signal, method, int(window), json.dumps(parameters or {})])
    return rid


def list_cleansing_recipes(conn):
    if not exists(conn, "ui_cleansing_recipes"):
        return pd.DataFrame()
    return conn.execute("SELECT * FROM ui_cleansing_recipes ORDER BY created_at DESC").df()


def cleanse(df, method, window=9, interpolation_limit=None):
    out = df.copy()
    out["value"] = pd.to_numeric(out["value"], errors="coerce")
    if method == "Mediana móvel":
        out["processed"] = out.value.rolling(int(window), center=True, min_periods=1).median()
    elif method == "Média móvel":
        out["processed"] = out.value.rolling(int(window), center=True, min_periods=1).mean()
    elif method == "Interpolação linear":
        out["processed"] = out.value.interpolate(method="linear", limit=interpolation_limit, limit_direction="both")
    elif method == "Hampel (remoção de outliers)":
        med = out.value.rolling(int(window), center=True, min_periods=3).median()
        mad = (out.value - med).abs().rolling(int(window), center=True, min_periods=3).median()
        threshold = 3.0 * 1.4826 * mad.replace(0, np.nan)
        out["processed"] = out.value.mask((out.value - med).abs() > threshold).interpolate(limit_direction="both")
    else:
        raise ValueError("Método de limpeza não reconhecido.")
    out["delta"] = out.processed - out.value
    return out


def value_search(conn, signal, operator, value=None, minimum=None, maximum=None,
                 start=None, end=None, limit=10000):
    valid = {x["tag_name"] for x in catalog(conn)}
    if signal not in valid:
        raise ValueError("Sinal não encontrado no catálogo analítico.")
    ops = {"Maior que": ">", "Maior ou igual": ">=", "Menor que": "<", "Menor ou igual": "<=", "Igual": "=", "Diferente": "!=", "Entre": "BETWEEN", "Nulo": "IS NULL", "Não nulo": "IS NOT NULL"}
    if operator not in ops:
        raise ValueError("Operador inválido.")
    col = _identifier(signal)
    filters = ["sample_timestamp IS NOT NULL", "quality_status='VALID'"]
    params = []
    if start is not None:
        filters.append("sample_timestamp >= ?"); params.append(start)
    if end is not None:
        filters.append("sample_timestamp <= ?"); params.append(end)
    op = ops[operator]
    if op in ("IS NULL", "IS NOT NULL"):
        filters.append(f"{col} {op}")
    elif op == "BETWEEN":
        if minimum is None or maximum is None or float(minimum) > float(maximum):
            raise ValueError("Informe limites válidos para o intervalo.")
        filters.append(f"TRY_CAST({col} AS DOUBLE) BETWEEN ? AND ?")
        params.extend([float(minimum), float(maximum)])
    else:
        if value is None:
            raise ValueError("Informe o valor de comparação.")
        filters.append(f"TRY_CAST({col} AS DOUBLE) {op} ?")
        params.append(float(value))
    params.append(int(limit))
    return conn.execute(f"""SELECT sample_timestamp, TRY_CAST({col} AS DOUBLE) AS value
        FROM analytical_samples WHERE {' AND '.join(filters)}
        ORDER BY sample_timestamp LIMIT ?""", params).df()


def list_runs(conn):
    if not exists(conn, "study_runs"):
        return pd.DataFrame()
    return conn.execute("SELECT * FROM study_runs ORDER BY started_at DESC LIMIT 200").df()


def intervals_for_run(conn, run_id):
    if not exists(conn, "condition_intervals"):
        return pd.DataFrame()
    return conn.execute("""SELECT ci.interval_id,ci.condition_id,cd.name AS condition_name,
        ci.start_timestamp,ci.end_timestamp,ci.duration_seconds,ci.metadata
        FROM condition_intervals ci LEFT JOIN condition_definitions cd USING(condition_id)
        WHERE ci.run_id=? ORDER BY ci.start_timestamp""", [run_id]).df()


def capsules_for_run(conn, run_id=None, capsule_type=None):
    if not exists(conn, "capsules"):
        return pd.DataFrame()
    q = "SELECT capsule_id,run_id,study_id,capsule_type,start_timestamp,end_timestamp,metadata FROM capsules WHERE end_timestamp IS NOT NULL"
    p = []
    if run_id:
        q += " AND run_id=?"; p.append(run_id)
    if capsule_type:
        q += " AND capsule_type=?"; p.append(capsule_type)
    q += " ORDER BY start_timestamp DESC"
    return conn.execute(q, p).df()


def aligned_capsule_curves(conn, capsule_ids, signal, points=101):
    from services.profile_service import capsule_curve
    curves = []
    for cid in capsule_ids:
        c = capsule_curve(conn, cid, signal, points)
        c = c.rename(columns={"value": cid})
        curves.append(c.set_index("relative_percent"))
    if not curves:
        return pd.DataFrame()
    return pd.concat(curves, axis=1).reset_index()


def deviation_summary(df):
    if df.empty:
        return {"points": 0, "outside": 0, "percentage": 0.0, "max_abs_deviation": None}
    outside = int(df["outside_band"].sum())
    return {"points": len(df), "outside": outside,
            "percentage": round(100 * outside / len(df), 2),
            "max_abs_deviation": float(df["deviation"].abs().max())}


def persist_cleansed_series(conn, name, signal, method, window, df, parameters=None):
    """Persiste uma série tratada em camada UI isolada; nunca atualiza process_samples."""
    conn.execute("""CREATE TABLE IF NOT EXISTS ui_cleansing_runs(
        run_id VARCHAR PRIMARY KEY, name VARCHAR, signal_name VARCHAR, method VARCHAR,
        window_size INTEGER, row_count BIGINT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS ui_cleansed_samples(
        run_id VARCHAR, sample_timestamp TIMESTAMP, original_value DOUBLE, processed_value DOUBLE)""")
    rid=str(uuid.uuid4())
    rows=[(rid, r.sample_timestamp, None if pd.isna(r.value) else float(r.value), None if pd.isna(r.processed) else float(r.processed)) for r in df.itertuples()]
    conn.execute("BEGIN")
    try:
        conn.execute("INSERT INTO ui_cleansing_runs VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)", [rid,name,signal,method,int(window),len(rows)])
        from services.lineage import record
        record(conn,rid,"cleansing",[signal],{"method":method,"window":window,"parameters":parameters})
        if rows: conn.executemany("INSERT INTO ui_cleansed_samples VALUES (?, ?, ?, ?)", rows)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK"); raise
    return rid


def materialize_formula(conn, formula_id, start=None, end=None):
    """Calcula e persiste um sinal derivado em tabelas ui_* isoladas."""
    from analytics.formulas import build_formula_sql
    formula=build_formula_sql(conn,formula_id)
    filters=["ps.sample_timestamp IS NOT NULL", "ps.quality_status='VALID'"]
    params=list(formula["params"])
    if start is not None: filters.append("ps.sample_timestamp>=?"); params.append(start)
    if end is not None: filters.append("ps.sample_timestamp<=?"); params.append(end)
    rows=conn.execute(f"SELECT ps.event_key, ps.sample_timestamp, {formula['sql_expression']} AS value FROM analytical_samples ps WHERE {' AND '.join(filters)} ORDER BY ps.sample_timestamp", params).fetchall()
    conn.execute("""CREATE TABLE IF NOT EXISTS ui_derived_signal_runs(
        run_id VARCHAR PRIMARY KEY, formula_id VARCHAR, formula_name VARCHAR, unit VARCHAR,
        row_count BIGINT, start_timestamp TIMESTAMP, end_timestamp TIMESTAMP,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS ui_derived_signal_values(
        run_id VARCHAR, event_key VARCHAR, sample_timestamp TIMESTAMP, value DOUBLE)""")
    rid=str(uuid.uuid4())
    conn.execute("BEGIN")
    try:
        conn.execute("INSERT INTO ui_derived_signal_runs VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)", [rid,formula_id,formula["formula_name"],formula.get("unit"),len(rows),rows[0][1] if rows else None,rows[-1][1] if rows else None])
        from services.lineage import record, references
        record(conn,rid,"formula",references(formula["expression"]),{"formula_id":formula_id,"expression":formula["expression"],"unit":formula.get("unit")})
        if rows: conn.executemany("INSERT INTO ui_derived_signal_values VALUES (?, ?, ?, ?)", [(rid,r[0],r[1],None if r[2] is None else float(r[2])) for r in rows])
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK"); raise
    return {"run_id":rid,"formula_id":formula_id,"rows":len(rows)}


def list_derived_runs(conn):
    if not exists(conn,"ui_derived_signal_runs"): return pd.DataFrame()
    return conn.execute("SELECT * FROM ui_derived_signal_runs ORDER BY created_at DESC").df()


def list_cleansed_runs(conn):
    if not exists(conn,"ui_cleansing_runs"): return pd.DataFrame()
    return conn.execute("SELECT * FROM ui_cleansing_runs ORDER BY created_at DESC").df()
