
import hashlib
import json
from datetime import datetime
from typing import Any

import duckdb

from analytics.formulas import build_formula_sql


SUPPORTED_AGGREGATIONS = {
    "mean",
    "sum",
    "min",
    "max",
    "count",
    "first",
    "last",
    "std",
    "duration",
}


def _generate_result_id(
    run_id: str,
    indicator_id: str,
    capsule_id: str,
) -> str:
    """
    Gera identificador determinístico do resultado.
    """

    raw = f"{run_id}|{indicator_id}|{capsule_id}"

    return hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()


def _decode_json(value: Any) -> Any:
    """
    Converte JSON retornado pelo DuckDB em objeto Python.
    """

    if isinstance(value, str):
        return json.loads(value)

    return value


def _get_aggregation_sql(
    aggregation: str,
) -> str:
    """
    Retorna a expressão SQL da agregação.
    """

    aggregations = {
        "mean": "AVG(calculated_value)",
        "sum": "SUM(calculated_value)",
        "min": "MIN(calculated_value)",
        "max": "MAX(calculated_value)",
        "count": "COUNT(calculated_value)",
        "first": "FIRST(calculated_value ORDER BY sample_timestamp)",
        "last": "LAST(calculated_value ORDER BY sample_timestamp)",
        "std": "STDDEV_SAMP(calculated_value)",
    }

    if aggregation not in aggregations:
        raise ValueError(
            f"Agregação não suportada: {aggregation}"
        )

    return aggregations[aggregation]


def _get_study(
    conn: duckdb.DuckDBPyConnection,
    study_id: str,
) -> dict:
    """
    Recupera a definição do estudo.
    """

    row = conn.execute("""
        SELECT
            study_id,
            name,
            indicator_ids,
            active
        FROM study_definitions
        WHERE study_id = ?
    """, [study_id]).fetchone()

    if row is None:
        raise ValueError(
            f"Estudo '{study_id}' não encontrado."
        )

    if not row[3]:
        raise ValueError(
            f"Estudo '{study_id}' está inativo."
        )

    indicator_ids = _decode_json(row[2])

    if not isinstance(indicator_ids, list):
        raise ValueError(
            "indicator_ids do estudo precisa ser uma lista."
        )

    return {
        "study_id": row[0],
        "name": row[1],
        "indicator_ids": indicator_ids,
    }


def _get_indicator(
    conn: duckdb.DuckDBPyConnection,
    indicator_id: str,
) -> dict:
    """
    Recupera a definição do indicador.
    """

    row = conn.execute("""
        SELECT
            indicator_id,
            name,
            formula_id,
            aggregation,
            description,
            unit,
            active
        FROM indicator_definitions
        WHERE indicator_id = ?
    """, [indicator_id]).fetchone()

    if row is None:
        raise ValueError(
            f"Indicador '{indicator_id}' não encontrado."
        )

    if not row[6]:
        raise ValueError(
            f"Indicador '{indicator_id}' está inativo."
        )

    aggregation = row[3]

    if aggregation not in SUPPORTED_AGGREGATIONS:
        raise ValueError(
            f"Agregação não suportada: {aggregation}"
        )

    return {
        "indicator_id": row[0],
        "name": row[1],
        "formula_id": row[2],
        "aggregation": aggregation,
        "description": row[4],
        "unit": row[5],
    }


def _calculate_capsule_indicator(
    conn: duckdb.DuckDBPyConnection,
    formula: dict,
    capsule: dict,
    aggregation: str,
    valid_only: bool,
) -> dict:
    """
    Calcula um indicador dentro de uma capsule.
    """

    filters = [
        "ps.sample_timestamp IS NOT NULL",
        "ps.sample_timestamp >= ?",
        "ps.sample_timestamp <= ?",
    ]

    filter_params = [
        capsule["start_timestamp"],
        capsule["end_timestamp"],
    ]

    if valid_only:
        filters.append("ps.quality_status = 'VALID'")

    where_clause = " AND ".join(filters)

    sql_expression = formula["sql_expression"]
    expression_params = formula["params"]

    # A duração é calculada diretamente pela capsule.
    # A fórmula continua sendo utilizada para contar
    # as amostras válidas dentro do intervalo.
    if aggregation == "duration":
        aggregation_sql = "NULL"
    else:
        aggregation_sql = _get_aggregation_sql(aggregation)

    row = conn.execute(
        f"""
        SELECT
            COUNT(*) AS total_samples,
            COUNT(calculated_value) AS calculated_samples,
            {aggregation_sql} AS indicator_value

        FROM (
            SELECT
                ps.sample_timestamp,
                {sql_expression} AS calculated_value

            FROM analytical_samples ps

            WHERE {where_clause}
        ) samples
        """,
        expression_params + filter_params,
    ).fetchone()

    total_samples = row[0] or 0
    calculated_samples = row[1] or 0

    if aggregation == "duration":
        indicator_value = (
            capsule["end_timestamp"]
            - capsule["start_timestamp"]
        ).total_seconds()
    else:
        indicator_value = row[2]

    return {
        "total_samples": total_samples,
        "calculated_samples": calculated_samples,
        "value": indicator_value,
    }


def calculate_indicators(
    conn: duckdb.DuckDBPyConnection,
    run_id: str,
    study_id: str,
    indicator_ids: list[str] | None = None,
    valid_only: bool = True,
) -> dict:
    """
    Calcula e persiste indicadores por capsule.

    Se indicator_ids não for informado, calcula todos os
    indicadores cadastrados no estudo.

    Resultados são gravados em indicator_values.

    A função é idempotente para a combinação:
        run_id + indicator_id + capsule_id
    """

    # 1. Valida parâmetros
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id precisa ser informado.")

    if not isinstance(study_id, str) or not study_id.strip():
        raise ValueError("study_id precisa ser informado.")

    if not isinstance(valid_only, bool):
        raise TypeError("valid_only precisa ser booleano.")

    # 2. Recupera o estudo
    study = _get_study(
        conn=conn,
        study_id=study_id,
    )

    # 3. Define os indicadores a calcular
    if indicator_ids is None:
        indicator_ids = study["indicator_ids"]

    if not isinstance(indicator_ids, list) or not indicator_ids:
        raise ValueError(
            "O estudo não possui indicadores para calcular."
        )

    if len(indicator_ids) != len(set(indicator_ids)):
        raise ValueError(
            "A lista contém indicadores duplicados."
        )

    for indicator_id in indicator_ids:
        if indicator_id not in study["indicator_ids"]:
            raise ValueError(
                f"O indicador '{indicator_id}' não está "
                f"associado ao estudo '{study_id}'."
            )

    # 4. Recupera capsules da execução
    capsule_rows = conn.execute("""
        SELECT
            capsule_id,
            capsule_type,
            start_timestamp,
            end_timestamp,
            metadata
        FROM capsules
        WHERE run_id = ?
          AND study_id = ?
        ORDER BY start_timestamp
    """, [
        run_id,
        study_id,
    ]).fetchall()

    capsules = []

    for row in capsule_rows:

        if row[2] is None or row[3] is None:
            continue

        if row[3] < row[2]:
            raise ValueError(
                f"Capsule '{row[0]}' possui período inválido."
            )

        capsules.append({
            "capsule_id": row[0],
            "capsule_type": row[1],
            "start_timestamp": row[2],
            "end_timestamp": row[3],
            "metadata": _decode_json(row[4]),
        })

    if not capsules:
        return {
            "run_id": run_id,
            "study_id": study_id,
            "indicators_requested": len(indicator_ids),
            "capsules_found": 0,
            "results_calculated": 0,
            "results_inserted": 0,
            "results_already_existing": 0,
            "results": [],
        }

    # 5. Calcula os indicadores
    results = []

    for indicator_id in indicator_ids:

        indicator = _get_indicator(
            conn=conn,
            indicator_id=indicator_id,
        )

        formula = build_formula_sql(
            conn=conn,
            formula_id=indicator["formula_id"],
        )

        for capsule in capsules:

            calculation = _calculate_capsule_indicator(
                conn=conn,
                formula=formula,
                capsule=capsule,
                aggregation=indicator["aggregation"],
                valid_only=valid_only,
            )

            # Não grava resultados sem amostras calculáveis.
            if calculation["calculated_samples"] == 0:
                continue

            result_id = _generate_result_id(
                run_id=run_id,
                indicator_id=indicator_id,
                capsule_id=capsule["capsule_id"],
            )

            metadata = {
                "indicator_name": indicator["name"],
                "formula_id": indicator["formula_id"],
                "formula_name": formula["formula_name"],
                "aggregation": indicator["aggregation"],
                "unit": indicator["unit"] or formula["unit"],
                "capsule_type": capsule["capsule_type"],
                "total_samples": calculation["total_samples"],
                "calculated_samples": calculation[
                    "calculated_samples"
                ],
                "valid_only": valid_only,
            }

            results.append({
                "result_id": result_id,
                "run_id": run_id,
                "indicator_id": indicator_id,
                "capsule_id": capsule["capsule_id"],
                "start_timestamp": capsule["start_timestamp"],
                "end_timestamp": capsule["end_timestamp"],
                "value": float(calculation["value"]),
                "sample_count": calculation[
                    "calculated_samples"
                ],
                "metadata": json.dumps(metadata),
            })

    # 6. Persiste resultados
    inserted_count = 0

    if results:
        conn.execute("BEGIN TRANSACTION")

        try:

            for result in results:

                inserted = conn.execute("""
                    INSERT INTO indicator_values (
                        result_id,
                        run_id,
                        indicator_id,
                        capsule_id,
                        start_timestamp,
                        end_timestamp,
                        value,
                        sample_count,
                        metadata
                    )
                    VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, CAST(? AS JSON)
                    )
                    ON CONFLICT (result_id) DO NOTHING
                    RETURNING result_id
                """, [
                    result["result_id"],
                    result["run_id"],
                    result["indicator_id"],
                    result["capsule_id"],
                    result["start_timestamp"],
                    result["end_timestamp"],
                    result["value"],
                    result["sample_count"],
                    result["metadata"],
                ]).fetchone()

                if inserted is not None:
                    inserted_count += 1

            conn.execute("COMMIT")

        except Exception:
            conn.execute("ROLLBACK")
            raise

    # 7. Retorna resumo
    return {
        "run_id": run_id,
        "study_id": study_id,
        "indicators_requested": len(indicator_ids),
        "capsules_found": len(capsules),
        "results_calculated": len(results),
        "results_inserted": inserted_count,
        "results_already_existing": (
            len(results) - inserted_count
        ),
        "results": results,
    }
