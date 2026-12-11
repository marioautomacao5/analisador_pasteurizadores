"""Cálculo discreto de sinais industriais em camada isolada ui_*.

Integração trapezoidal e derivadas em timestamps reais (inclusive irregulares).
Nunca escreve em process_samples, cdc_events ou signal_mapping.
"""
from __future__ import annotations

import json
import uuid
import numpy as np
import pandas as pd


_TIME_FACTORS = {"seconds": 1.0, "minutes": 60.0, "hours": 3600.0}


def _quote(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def _validate_frame(df: pd.DataFrame) -> pd.DataFrame:
    required = {"sample_timestamp", "value"}
    if not required.issubset(df.columns):
        raise ValueError("DataFrame precisa conter sample_timestamp e value.")
    out = df.copy().reset_index(drop=True)
    out["sample_timestamp"] = pd.to_datetime(out["sample_timestamp"], errors="coerce")
    out["value"] = pd.to_numeric(out["value"], errors="coerce").astype(float)
    if out.sample_timestamp.isna().any():
        raise ValueError("Existem timestamps inválidos; corrija a qualidade antes do cálculo.")
    if not out.sample_timestamp.is_monotonic_increasing:
        raise ValueError("A série precisa estar ordenada cronologicamente.")
    return out


def _segments(df: pd.DataFrame, active: np.ndarray, max_gap_seconds: float):
    ts = df.sample_timestamp.to_numpy(dtype="datetime64[ns]").astype(np.int64) / 1e9
    if len(ts): ts = ts - ts[0]  # reduz perda de precisão em timestamps epoch grandes
    groups, current = [], []
    for i in range(len(df)):
        valid = bool(active[i]) and np.isfinite(df.value.iloc[i])
        if not valid:
            if current: groups.append(current); current = []
            continue
        if current:
            dt = ts[i] - ts[current[-1]]
            if dt <= 0 or dt > max_gap_seconds:
                groups.append(current); current = []
        current.append(i)
    if current: groups.append(current)
    return ts, groups


def calculate_discrete(df: pd.DataFrame, operation: str, *, order: int = 1,
                       time_unit: str = "minutes", max_gap_seconds: float = 300.0,
                       initial_value: float = 0.0, active_mask=None) -> pd.DataFrame:
    """Retorna value calculado. Derivadas são calculadas por segmento sem cruzar gaps."""
    out = _validate_frame(df)
    if operation not in {"integral", "derivative"}:
        raise ValueError("operation deve ser integral ou derivative.")
    if time_unit not in _TIME_FACTORS:
        raise ValueError("Unidade temporal inválida.")
    if not np.isfinite(max_gap_seconds) or max_gap_seconds <= 0:
        raise ValueError("O gap máximo precisa ser maior que zero.")
    if int(order) != order or order < 1 or order > 5:
        raise ValueError("A ordem deve estar entre 1 e 5.")
    if operation == "integral" and not np.isfinite(initial_value):
        raise ValueError("Valor inicial da integral precisa ser finito.")
    if active_mask is None:
        active = np.ones(len(out), dtype=bool)
    else:
        active = np.asarray(active_mask, dtype=bool)
        if len(active) != len(out): raise ValueError("active_mask incompatível com a série.")
    seconds_per_unit = _TIME_FACTORS[time_unit]
    ts, groups = _segments(out, active, float(max_gap_seconds))
    result = np.full(len(out), np.nan, dtype=float)

    for idx in groups:
        y = out.value.to_numpy(dtype=float)[idx]
        t = ts[idx] / seconds_per_unit
        if operation == "integral":
            for _ in range(int(order)):
                y = np.r_[float(initial_value), float(initial_value) + np.cumsum(0.5*(y[:-1]+y[1:])*np.diff(t))]
            result[idx] = y
        else:
            d = y.copy()
            for _ in range(int(order)):
                if len(idx) < 2:
                    d[:] = np.nan
                    break
                if len(idx) == 2:
                    slope = (d[1] - d[0]) / (t[1] - t[0])
                    d = np.array([slope, slope], dtype=float)
                else:
                    d = np.gradient(d, t, edge_order=2 if len(idx) >= 3 else 1)
            result[idx] = d
    out["source_value"] = out["value"].copy()
    out["value"] = result
    out["active"] = active
    return out


def load_signal_series(conn, signal: str, start=None, end=None, limit=250000) -> pd.DataFrame:
    from services.catalog import catalog
    available = {x["tag_name"] for x in catalog(conn, True)}
    if signal not in available:
        raise ValueError("Sinal não encontrado ou não habilitado no catálogo analítico.")
    filters = ["sample_timestamp IS NOT NULL", "quality_status='VALID'"]
    params = []
    if start is not None: filters.append("sample_timestamp >= ?"); params.append(start)
    if end is not None: filters.append("sample_timestamp <= ?"); params.append(end)
    params.append(int(limit))
    return conn.execute(f"""SELECT event_key, sample_timestamp,
        TRY_CAST({_quote(signal)} AS DOUBLE) AS value
        FROM analytical_samples WHERE {' AND '.join(filters)}
        ORDER BY sample_timestamp, event_key LIMIT ?""", params).df()


def _condition_mask(conn, condition_id, df):
    if not condition_id: return np.ones(len(df), dtype=bool)
    row = conn.execute("SELECT expression, active FROM condition_definitions WHERE condition_id=?", [condition_id]).fetchone()
    if row is None: raise ValueError(f"Condition '{condition_id}' não encontrada.")
    if not row[1]: raise ValueError("A Condition selecionada está inativa.")
    from analytics.conditions import _build_expression, _get_available_signals
    expression = row[0]
    if isinstance(expression, str): expression = json.loads(expression)
    sql, params = _build_expression(expression, _get_available_signals(conn), df.sample_timestamp.iloc[0].to_pydatetime(), df.sample_timestamp.iloc[-1].to_pydatetime())
    # Consulta em lote e usa event_key para preservar correspondência exata
    # mesmo quando há timestamps repetidos. Evita uma consulta por amostra.
    matched = conn.execute(
        f"SELECT event_key FROM analytical_samples WHERE quality_status='VALID' "
        f"AND sample_timestamp>=? AND sample_timestamp<=? AND COALESCE(({sql}), FALSE)",
        [df.sample_timestamp.iloc[0], df.sample_timestamp.iloc[-1]] + params,
    ).fetchall()
    matched_keys = {str(row[0]) for row in matched}
    return np.asarray([str(k) in matched_keys for k in df.event_key.tolist()], dtype=bool)


def calculate_from_database(conn, signal, operation, start=None, end=None, *, order=1,
                             time_unit="minutes", max_gap_seconds=300.0,
                             initial_value=0.0, condition_id=None, limit=250000):
    df=load_signal_series(conn, signal, start, end, limit)
    if df.empty: raise ValueError("Não há amostras válidas no período selecionado.")
    mask=_condition_mask(conn, condition_id, df)
    result=calculate_discrete(df, operation, order=order, time_unit=time_unit,
                              max_gap_seconds=max_gap_seconds, initial_value=initial_value,
                              active_mask=mask)
    result["event_key"] = df.event_key.values
    return result


def persist_calculus_run(conn, *, name, signal, operation, result, unit=None,
                         order=1, time_unit="minutes", max_gap_seconds=300.0,
                         condition_id=None, initial_value=0.0):
    conn.execute("""CREATE TABLE IF NOT EXISTS ui_calculus_runs(
        run_id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL, source_signal VARCHAR NOT NULL,
        operation VARCHAR NOT NULL, derivative_order INTEGER, time_unit VARCHAR NOT NULL,
        max_gap_seconds DOUBLE, condition_id VARCHAR, initial_value DOUBLE, unit VARCHAR,
        row_count BIGINT, valid_count BIGINT, start_timestamp TIMESTAMP,
        end_timestamp TIMESTAMP, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS ui_calculus_values(
        run_id VARCHAR, event_key VARCHAR, sample_timestamp TIMESTAMP,
        source_value DOUBLE, derived_value DOUBLE, active BOOLEAN)""")
    rid=str(uuid.uuid4())
    rows=[]
    for r in result.itertuples(index=False):
        source=None if pd.isna(r.source_value) else float(r.source_value)
        derived=None if pd.isna(r.value) else float(r.value)
        rows.append((rid, str(r.event_key), r.sample_timestamp, source, derived, bool(r.active)))
    conn.execute("BEGIN")
    try:
        conn.execute("INSERT INTO ui_calculus_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)",
            [rid,name,signal,operation,int(order),
             time_unit,float(max_gap_seconds),condition_id,float(initial_value),unit,len(rows),
             int(result.value.notna().sum()),result.sample_timestamp.iloc[0],result.sample_timestamp.iloc[-1]])
        from services.lineage import record, references
        parents=[signal]
        expression=None
        if condition_id:
            row=conn.execute("SELECT expression FROM condition_definitions WHERE condition_id=?",[condition_id]).fetchone()
            if row is None: raise ValueError("Condição de origem inexistente")
            expression=row[0]
            parents.extend(references(expression))
        record(conn,rid,"calculus",parents,{"operation":operation,"order":order,"time_unit":time_unit,"max_gap_seconds":max_gap_seconds,"condition_id":condition_id,"condition_expression":expression,"initial_value":initial_value,"unit":unit})
        if rows: conn.executemany("INSERT INTO ui_calculus_values VALUES (?,?,?,?,?,?)",rows)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK"); raise
    return {"run_id":rid,"rows":len(rows),"valid_values":int(result.value.notna().sum())}


def list_calculus_runs(conn):
    from services.db import exists
    if not exists(conn,"ui_calculus_runs"): return pd.DataFrame()
    return conn.execute("SELECT * FROM ui_calculus_runs ORDER BY created_at DESC").df()
