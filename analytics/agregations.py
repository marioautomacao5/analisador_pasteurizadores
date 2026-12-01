
import hashlib
import json
from datetime import datetime
from typing import Any

import duckdb


SUPPORTED_AGGREGATIONS = {
    "mean",
    "weighted_mean",
    "sum",
    "min",
    "max",
    "count",
    "std",
    "median",
    "first",
    "last",
    "duration",
}

SUPPORTED_GROUPINGS = {
    "indicator",
    "study",
    "run",
    "capsule",
    "capsule_type",
    "day",
    "week",
    "month",
}


def _generate_result_id(
    study_id: str,
    result_key: str,
    aggregation: str,
) -> str:
    """
    Gera identificador determinístico para o resultado consolidado.
    """

    raw = f"{study_id}|{result_key}|{aggregation}"

    return hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()


def _validate_period(
    start_timestamp: datetime | None,
    end_timestamp: datetime | None,
) -> None:

    if (
        start_timestamp is not None
        and not isinstance(start_timestamp, datetime)
    ):
        raise TypeError(
            "start_timestamp precisa ser datetime ou None."
        )

    if (
        end_timestamp is not None
        and not isinstance(end_timestamp, datetime)
    ):
        raise TypeError(
            "end_timestamp precisa ser datetime ou None."
        )

    if (
        start_timestamp is not None
        and end_timestamp is not None
        and start_timestamp >= end_timestamp
    ):
        raise ValueError(
            "start_timestamp deve ser anterior a end_timestamp."
        )


def _build_grouping_sql(
    group_by: list[str],
) -> tuple[list[str], list[str]]:
    """
    Constrói as dimensões de agrupamento permitidas.
    """

    if not isinstance(group_by, list) or not group_by:
        raise ValueError(
            "group_by precisa ser uma lista não vazia."
        )

    if any(item not in SUPPORTED_GROUPINGS for item in group_by):
        invalid = [
            item for item in group_by
            if item not in SUPPORTED_GROUPINGS
        ]

        raise ValueError(
            f"Dimensões de agrupamento não suportadas: {invalid}"
        )

    if len(group_by) != len(set(group_by)):
        raise ValueError(
            "group_by contém dimensões duplicadas."
        )

    expressions = {
        "indicator": "iv.indicator_id",
        "study": "c.study_id",
        "run": "iv.run_id",
        "capsule": "iv.capsule_id",
        "capsule_type": "c.capsule_type",
        "day": "CAST(iv.start_timestamp AS DATE)",
        "week": "DATE_TRUNC('week', iv.start_timestamp)",
        "month": "DATE_TRUNC('month', iv.start_timestamp)",
    }

    select_parts = []
    group_parts = []

    for dimension in group_by:
        expression = expressions[dimension]

        select_parts.append(
            f"{expression} AS {dimension}"
        )

        group_parts.append(expression)

    return select_parts, group_parts


def _build_aggregation_sql(
    aggregation: str,
) -> str:
    """
    Retorna a expressão SQL da agregação.
    """

    expressions = {
        "mean": "AVG(iv.value)",
        "weighted_mean": """
            SUM(iv.value * iv.sample_count)
            / NULLIF(SUM(iv.sample_count), 0)
        """,
        "sum": "SUM(iv.value)",
        "min": "MIN(iv.value)",
        "max": "MAX(iv.value)",
        "count": "COUNT(iv.value)",
        "std": "STDDEV_SAMP(iv.value)",
        "median": "MEDIAN(iv.value)",
        "first": """
            FIRST(iv.value ORDER BY iv.start_timestamp)
        """,
        "last": """
            LAST(iv.value ORDER BY iv.end_timestamp)
        """,
        "duration": """
            SUM(
                EPOCH(iv.end_timestamp)
                - EPOCH(iv.start_timestamp)
            )
        """,
    }

    if aggregation not in expressions:
        raise ValueError(
            f"Agregação não suportada: {aggregation}"
        )

    return expressions[aggregation]


def aggregate_indicators(
    conn: duckdb.DuckDBPyConnection,
    study_id: str,
    aggregation: str = "mean",
    group_by: list[str] | None = None,
    indicator_ids: list[str] | None = None,
    run_id: str | None = None,
    start_timestamp: datetime | None = None,
    end_timestamp: datetime | None = None,
    persist: bool = True,
) -> dict:
    """
    Consolida indicadores já calculados em indicator_values.

    Permite agrupar resultados por:
        indicator
        study
        run
        capsule
        capsule_type
        day
        week
        month

    A persistência é realizada em study_results.
    """

    # 1. Validações
    if not isinstance(study_id, str) or not study_id.strip():
        raise ValueError("study_id precisa ser informado.")

    if aggregation not in SUPPORTED_AGGREGATIONS:
        raise ValueError(
            f"Agregação inválida: {aggregation}"
        )

    if not isinstance(persist, bool):
        raise TypeError("persist precisa ser booleano.")

    _validate_period(
        start_timestamp,
        end_timestamp,
    )

    if group_by is None:
        group_by = ["indicator"]

    if indicator_ids is not None:

        if not isinstance(indicator_ids, list) or not indicator_ids:
            raise ValueError(
                "indicator_ids precisa ser uma lista não vazia ou None."
            )

        if any(
            not isinstance(item, str) or not item.strip()
            for item in indicator_ids
        ):
            raise ValueError(
                "Todos os indicator_ids precisam ser válidos."
            )

        if len(indicator_ids) != len(set(indicator_ids)):
            raise ValueError(
                "indicator_ids contém valores duplicados."
            )

    if run_id is not None and (
        not isinstance(run_id, str) or not run_id.strip()
    ):
        raise ValueError("run_id inválido.")

    # 2. Verifica o estudo
    study = conn.execute("""
        SELECT study_id, active
        FROM study_definitions
        WHERE study_id = ?
    """, [study_id]).fetchone()

    if study is None:
        raise ValueError(
            f"Estudo '{study_id}' não encontrado."
        )

    if not study[1]:
        raise ValueError(
            f"Estudo '{study_id}' está inativo."
        )

    # 3. Monta dimensões de agrupamento
    select_parts, group_parts = _build_grouping_sql(
        group_by
    )

    aggregation_sql = _build_aggregation_sql(
        aggregation
    )

    select_clause = ", ".join(select_parts)
    group_clause = ", ".join(group_parts)

    # 4. Monta os filtros
    filters = ["c.study_id = ?"]
    params: list[Any] = [study_id]

    if run_id is not None:
        filters.append("iv.run_id = ?")
        params.append(run_id)

    if start_timestamp is not None:
        filters.append("iv.start_timestamp >= ?")
        params.append(start_timestamp)

    if end_timestamp is not None:
        filters.append("iv.start_timestamp < ?")
        params.append(end_timestamp)

    if indicator_ids is not None:
        placeholders = ", ".join(
            "?" for _ in indicator_ids
        )

        filters.append(
            f"iv.indicator_id IN ({placeholders})"
        )

        params.extend(indicator_ids)

    where_clause = " AND ".join(filters)

    # 5. Executa a consolidação
    sql = f"""
        SELECT
            {select_clause},

            {aggregation_sql} AS aggregated_value,

            COUNT(*) AS result_count,

            SUM(COALESCE(iv.sample_count, 0))
                AS total_samples,

            MIN(iv.start_timestamp) AS first_timestamp,

            MAX(iv.end_timestamp) AS last_timestamp

        FROM indicator_values iv

        INNER JOIN capsules c
            ON c.capsule_id = iv.capsule_id

        WHERE {where_clause}
          AND iv.value IS NOT NULL

        GROUP BY {group_clause}

        ORDER BY {group_clause}
    """

    rows = conn.execute(
        sql,
        params,
    ).fetchall()

    # 6. Constrói resultados
    results = []

    for row in rows:

        dimensions = {
            dimension: row[index]
            for index, dimension in enumerate(group_by)
        }

        aggregated_value = row[len(group_by)]

        result_count = row[len(group_by) + 1]
        total_samples = row[len(group_by) + 2]

        first_timestamp = row[len(group_by) + 3]
        last_timestamp = row[len(group_by) + 4]

        result_key = json.dumps(
            {
                "dimensions": dimensions,
                "aggregation": aggregation,
            },
            sort_keys=True,
            default=str,
        )

        result_value = {
            "dimensions": dimensions,
            "aggregation": aggregation,
            "value": aggregated_value,
            "result_count": result_count,
            "total_samples": total_samples,
            "first_timestamp": first_timestamp,
            "last_timestamp": last_timestamp,
        }

        result_id = _generate_result_id(
            study_id,
            result_key,
            aggregation,
        )

        results.append({
            "result_id": result_id,
            "study_id": study_id,
            "result_key": result_key,
            "result_value": result_value,
        })

    # 7. Persiste os resultados
    persisted_count = 0

    if persist and results:

        conn.execute("BEGIN TRANSACTION")

        try:

            for result in results:

                conn.execute("""
                    INSERT INTO study_results (
                        result_id,
                        run_id,
                        study_id,
                        result_type,
                        result_key,
                        result_value,
                        created_at
                    )
                    VALUES (
                        ?, ?, ?, ?, ?, CAST(? AS JSON), now()
                    )

                    ON CONFLICT (result_id)
                    DO UPDATE SET
                        run_id = excluded.run_id,
                        result_value = excluded.result_value,
                        created_at = now()

                """, [
                    result["result_id"],
                    run_id,
                    study_id,
                    "AGGREGATION",
                    result["result_key"],
                    json.dumps(
                        result["result_value"],
                        default=str,
                    ),
                ])

                persisted_count += 1

            conn.execute("COMMIT")

        except Exception:
            conn.execute("ROLLBACK")
            raise

    # 8. Retorna o resultado
    return {
        "study_id": study_id,
        "run_id": run_id,
        "aggregation": aggregation,
        "group_by": group_by,
        "results_count": len(results),
        "persisted_count": persisted_count,
        "results": results,
    }
