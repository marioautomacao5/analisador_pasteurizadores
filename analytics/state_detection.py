
import hashlib
import json
from datetime import datetime
from typing import Any

import duckdb

from analytics.conditions import (
    _build_expression,
    _get_available_signals,
)


def _build_interval_id(
    run_id: str,
    condition_id: str,
    start_timestamp: datetime,
) -> str:
    """
    Gera um identificador determinístico para evitar duplicações
    quando o mesmo processamento for executado novamente.
    """

    raw = (
        f"{run_id}|{condition_id}|"
        f"{start_timestamp.isoformat()}"
    )

    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _close_interval(
    intervals: list[dict],
    run_id: str,
    condition_id: str,
    start_timestamp: datetime,
    end_timestamp: datetime,
    start_event_key: str,
    end_event_key: str,
    sample_count: int,
    close_reason: str,
) -> None:
    """
    Finaliza um intervalo identificado.
    """

    duration_seconds = max(
        0.0,
        (end_timestamp - start_timestamp).total_seconds(),
    )

    interval_id = _build_interval_id(
        run_id,
        condition_id,
        start_timestamp,
    )

    metadata = {
        "start_event_key": start_event_key,
        "end_event_key": end_event_key,
        "sample_count": sample_count,
        "close_reason": close_reason,
    }

    intervals.append({
        "interval_id": interval_id,
        "run_id": run_id,
        "condition_id": condition_id,
        "start_timestamp": start_timestamp,
        "end_timestamp": end_timestamp,
        "duration_seconds": duration_seconds,
        "metadata": json.dumps(metadata),
    })


def detect_state_intervals(
    conn: duckdb.DuckDBPyConnection,
    condition_id: str,
    run_id: str,
    start_timestamp: datetime | None = None,
    end_timestamp: datetime | None = None,
    valid_only: bool = True,
    max_gap_seconds: float = 120.0,
) -> dict:
    """
    Identifica intervalos contínuos nos quais uma condição é verdadeira.

    Regras:
    - A primeira amostra verdadeira inicia o intervalo.
    - A primeira amostra falsa encerra o intervalo.
    - Uma lacuna temporal superior a max_gap_seconds encerra
      o intervalo anterior e inicia uma nova avaliação.
    - Um intervalo ainda ativo no final dos dados é marcado
      como right_censored.
    - Intervalos são persistidos em condition_intervals.
    """

    if not isinstance(condition_id, str) or not condition_id.strip():
        raise ValueError("condition_id precisa ser informado.")

    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id precisa ser informado.")

    if not isinstance(valid_only, bool):
        raise TypeError("valid_only precisa ser booleano.")

    if max_gap_seconds <= 0:
        raise ValueError("max_gap_seconds precisa ser maior que zero.")

    if (
        start_timestamp is not None
        and not isinstance(start_timestamp, datetime)
    ):
        raise TypeError("start_timestamp deve ser datetime ou None.")

    if (
        end_timestamp is not None
        and not isinstance(end_timestamp, datetime)
    ):
        raise TypeError("end_timestamp deve ser datetime ou None.")

    if (
        start_timestamp is not None
        and end_timestamp is not None
        and start_timestamp >= end_timestamp
    ):
        raise ValueError(
            "start_timestamp deve ser anterior a end_timestamp."
        )

    # 1. Recupera a condição cadastrada
    condition = conn.execute("""
        SELECT expression, active
        FROM condition_definitions
        WHERE condition_id = ?
    """, [condition_id]).fetchone()

    if condition is None:
        raise ValueError(
            f"Condição '{condition_id}' não encontrada."
        )

    expression, active = condition

    if not active:
        raise ValueError(
            f"A condição '{condition_id}' está inativa."
        )

    if isinstance(expression, str):
        expression = json.loads(expression)

    # 2. Valida os sinais e monta a expressão
    available_signals = _get_available_signals(conn)

    sql_expression, expression_params = _build_expression(
        expression,
        available_signals, start_timestamp, end_timestamp,
    )

    # 3. Monta os filtros
    filters = ["sample_timestamp IS NOT NULL"]
    filter_params: list[Any] = []

    if valid_only:
        filters.append("quality_status = 'VALID'")

    if start_timestamp is not None:
        filters.append("sample_timestamp >= ?")
        filter_params.append(start_timestamp)

    if end_timestamp is not None:
        filters.append("sample_timestamp < ?")
        filter_params.append(end_timestamp)

    where_clause = " AND ".join(filters)

    # 4. Busca as amostras em ordem cronológica
    rows = conn.execute(
        f"""
        SELECT
            event_key,
            sample_timestamp,
            COALESCE(({sql_expression}), FALSE) AS condition_result

        FROM analytical_samples

        WHERE {where_clause}

        ORDER BY sample_timestamp, event_key
        """,
        expression_params + filter_params,
    ).fetchall()

    # 5. Detecta intervalos
    intervals: list[dict] = []

    active_interval = False

    interval_start = None
    interval_start_event = None

    last_true_timestamp = None
    last_true_event = None

    sample_count = 0

    previous_timestamp = None

    transitions_to_true = 0
    transitions_to_false = 0
    gaps_detected = 0

    for event_key, timestamp, condition_result in rows:

        # Identifica lacunas na aquisição
        if (
            active_interval
            and previous_timestamp is not None
            and (timestamp - previous_timestamp).total_seconds()
            > max_gap_seconds
        ):
            _close_interval(
                intervals=intervals,
                run_id=run_id,
                condition_id=condition_id,
                start_timestamp=interval_start,
                end_timestamp=last_true_timestamp,
                start_event_key=interval_start_event,
                end_event_key=last_true_event,
                sample_count=sample_count,
                close_reason="data_gap",
            )

            active_interval = False
            interval_start = None
            interval_start_event = None
            last_true_timestamp = None
            last_true_event = None
            sample_count = 0

            gaps_detected += 1

        if condition_result:
            if not active_interval:
                active_interval = True

                interval_start = timestamp
                interval_start_event = event_key

                sample_count = 0
                transitions_to_true += 1

            last_true_timestamp = timestamp
            last_true_event = event_key

            sample_count += 1

        else:
            if active_interval:
                _close_interval(
                    intervals=intervals,
                    run_id=run_id,
                    condition_id=condition_id,
                    start_timestamp=interval_start,
                    end_timestamp=timestamp,
                    start_event_key=interval_start_event,
                    end_event_key=event_key,
                    sample_count=sample_count,
                    close_reason="condition_false",
                )

                active_interval = False
                interval_start = None
                interval_start_event = None
                last_true_timestamp = None
                last_true_event = None
                sample_count = 0

                transitions_to_false += 1

        previous_timestamp = timestamp

    # 6. Fecha intervalo que permaneceu ativo no final da consulta
    if active_interval:
        _close_interval(
            intervals=intervals,
            run_id=run_id,
            condition_id=condition_id,
            start_timestamp=interval_start,
            end_timestamp=last_true_timestamp,
            start_event_key=interval_start_event,
            end_event_key=last_true_event,
            sample_count=sample_count,
            close_reason="right_censored",
        )

    # 7. Persiste os intervalos
    inserted_count = 0

    if intervals:
        conn.execute("BEGIN TRANSACTION")

        try:
            for interval in intervals:
                result = conn.execute("""
                    INSERT INTO condition_intervals (
                        interval_id,
                        run_id,
                        condition_id,
                        start_timestamp,
                        end_timestamp,
                        duration_seconds,
                        metadata
                    )
                    VALUES (?, ?, ?, ?, ?, ?, CAST(? AS JSON))
                    ON CONFLICT (interval_id) DO NOTHING
                    RETURNING interval_id
                """, [
                    interval["interval_id"],
                    interval["run_id"],
                    interval["condition_id"],
                    interval["start_timestamp"],
                    interval["end_timestamp"],
                    interval["duration_seconds"],
                    interval["metadata"],
                ]).fetchone()

                if result is not None:
                    inserted_count += 1

            conn.execute("COMMIT")

        except Exception:
            conn.execute("ROLLBACK")
            raise

    # 8. Retorna resumo da execução
    total_duration = sum(
        interval["duration_seconds"]
        for interval in intervals
    )

    return {
        "run_id": run_id,
        "condition_id": condition_id,
        "total_samples": len(rows),
        "intervals_detected": len(intervals),
        "intervals_inserted": inserted_count,
        "intervals_already_existing": (
            len(intervals) - inserted_count
        ),
        "transitions_to_true": transitions_to_true,
        "transitions_to_false": transitions_to_false,
        "gaps_detected": gaps_detected,
        "total_duration_seconds": round(total_duration, 3),
        "intervals": intervals,
    }
