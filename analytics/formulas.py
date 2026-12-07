
import json
import math
from typing import Any

import duckdb

from analytics.conditions import _get_available_signals


SUPPORTED_OPERATORS = {
    "add",
    "subtract",
    "multiply",
    "divide",
    "abs",
    "sqrt",
    "power",
    "round",
    "min",
    "max",
}


def _quote_identifier(identifier: str) -> str:
    """
    Protege identificadores SQL.
    """

    if not isinstance(identifier, str) or not identifier.strip():
        raise ValueError("Identificador SQL inválido.")

    return '"' + identifier.replace('"', '""') + '"'


def _build_formula_expression(
    expression: dict,
    available_signals: set[str],
) -> tuple[str, list]:
    """
    Converte uma expressão estruturada em uma expressão SQL.

    Exemplos:

    Sinal:
        {"signal": "TT06"}

    Constante:
        {"value": 10}

    Subtração:
        {
            "operator": "subtract",
            "left": {"signal": "TT06"},
            "right": {"signal": "TT07"}
        }

    Divisão:
        {
            "operator": "divide",
            "left": {"signal": "FT01"},
            "right": {"value": 100}
        }
    """

    if not isinstance(expression, dict):
        raise ValueError(
            "A expressão da fórmula precisa ser um objeto JSON."
        )

    # 1. Referência a um sinal
    if "signal" in expression:

        signal = expression["signal"]

        if not isinstance(signal, str) or not signal.strip():
            raise ValueError("Nome de sinal inválido.")

        if signal not in available_signals:
            raise ValueError(
                f"Sinal '{signal}' não existe ou não está "
                "habilitado para análise."
            )

        column = _quote_identifier(signal)

        return f"TRY_CAST(ps.{column} AS DOUBLE)", []

    # 2. Constante numérica
    if "value" in expression:

        value = expression["value"]

        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(
                "O valor constante da fórmula precisa ser numérico e finito."
            )

        return "CAST(? AS DOUBLE)", [value]

    # 3. Operação matemática
    operator = expression.get("operator")

    if operator not in SUPPORTED_OPERATORS:
        raise ValueError(
            f"Operador matemático não suportado: {operator}"
        )

    # Operações binárias
    binary_operators = {
        "add": "+",
        "subtract": "-",
        "multiply": "*",
        "min": None,
        "max": None,
    }

    if operator in binary_operators:

        if "left" not in expression or "right" not in expression:
            raise ValueError(
                f"O operador '{operator}' exige left e right."
            )

        left_sql, left_params = _build_formula_expression(
            expression["left"],
            available_signals,
        )

        right_sql, right_params = _build_formula_expression(
            expression["right"],
            available_signals,
        )

        if operator == "min":
            sql = f"LEAST(({left_sql}), ({right_sql}))"

        elif operator == "max":
            sql = f"GREATEST(({left_sql}), ({right_sql}))"

        else:
            sql = (
                f"(({left_sql}) "
                f"{binary_operators[operator]} "
                f"({right_sql}))"
            )

        return sql, left_params + right_params

    # Divisão protegida contra divisão por zero
    if operator == "divide":

        if "left" not in expression or "right" not in expression:
            raise ValueError(
                "O operador 'divide' exige left e right."
            )

        left_sql, left_params = _build_formula_expression(
            expression["left"],
            available_signals,
        )

        right_sql, right_params = _build_formula_expression(
            expression["right"],
            available_signals,
        )

        sql = (
            f"(({left_sql}) / "
            f"NULLIF(({right_sql}), 0))"
        )

        return sql, left_params + right_params

    # Operações unárias
    if operator in {"abs", "sqrt"}:

        if "operand" not in expression:
            raise ValueError(
                f"O operador '{operator}' exige operand."
            )

        operand_sql, params = _build_formula_expression(
            expression["operand"],
            available_signals,
        )

        if operator == "abs":
            sql = f"ABS({operand_sql})"

        else:
            # Raiz quadrada somente para valores >= 0
            sql = (
                f"CASE WHEN ({operand_sql}) >= 0 "
                f"THEN SQRT({operand_sql}) "
                f"ELSE NULL END"
            )

            # O SQL contém duas ocorrências da expressão
            params = params + params

        return sql, params

    # Potência
    if operator == "power":

        if "base" not in expression or "exponent" not in expression:
            raise ValueError(
                "O operador 'power' exige base e exponent."
            )

        base_sql, base_params = _build_formula_expression(
            expression["base"],
            available_signals,
        )

        exponent_sql, exponent_params = _build_formula_expression(
            expression["exponent"],
            available_signals,
        )

        sql = f"POWER(({base_sql}), ({exponent_sql}))"

        return sql, base_params + exponent_params

    # Arredondamento
    if operator == "round":

        if "operand" not in expression:
            raise ValueError(
                "O operador 'round' exige operand."
            )

        decimals = expression.get("decimals", 2)

        if (
            isinstance(decimals, bool)
            or not isinstance(decimals, int)
            or decimals < 0
            or decimals > 10
        ):
            raise ValueError(
                "decimals precisa ser um inteiro entre 0 e 10."
            )

        operand_sql, params = _build_formula_expression(
            expression["operand"],
            available_signals,
        )

        sql = f"ROUND(({operand_sql}), {decimals})"

        return sql, params

    raise ValueError(
        f"Não foi possível construir a operação '{operator}'."
    )


def build_formula_sql(
    conn: duckdb.DuckDBPyConnection,
    formula_id: str,
) -> dict:
    """
    Recupera uma fórmula cadastrada e gera sua expressão SQL.

    Esta função também poderá ser utilizada pelo módulo indicators.py.
    """

    if not isinstance(formula_id, str) or not formula_id.strip():
        raise ValueError("formula_id precisa ser informado.")

    row = conn.execute("""
        SELECT
            formula_id,
            name,
            expression,
            unit,
            active
        FROM formula_definitions
        WHERE formula_id = ?
    """, [formula_id]).fetchone()

    if row is None:
        raise ValueError(
            f"Fórmula '{formula_id}' não encontrada."
        )

    formula_id, name, expression, unit, active = row

    if not active:
        raise ValueError(
            f"A fórmula '{formula_id}' está inativa."
        )

    if isinstance(expression, str):
        expression = json.loads(expression)

    if not isinstance(expression, dict):
        raise ValueError(
            "A definição da fórmula não contém um JSON válido."
        )

    available_signals = _get_available_signals(conn)

    sql_expression, params = _build_formula_expression(
        expression,
        available_signals,
    )

    return {
        "formula_id": formula_id,
        "formula_name": name,
        "expression": expression,
        "unit": unit,
        "sql_expression": sql_expression,
        "params": params,
    }


def evaluate_formula(
    conn: duckdb.DuckDBPyConnection,
    formula_id: str,
    start_timestamp=None,
    end_timestamp=None,
    capsule_id: str | None = None,
    valid_only: bool = True,
    sample_limit: int = 100,
) -> dict:
    """
    Avalia uma fórmula sobre as amostras de processo.

    Permite:
    - Filtrar por período.
    - Filtrar por capsule.
    - Considerar somente amostras válidas.
    - Consultar valores calculados por amostra.

    Não grava resultados. A persistência dos indicadores
    será responsabilidade de indicators.py.
    """

    if (
        start_timestamp is not None
        and not hasattr(start_timestamp, "isoformat")
    ):
        raise TypeError(
            "start_timestamp precisa ser datetime ou None."
        )

    if (
        end_timestamp is not None
        and not hasattr(end_timestamp, "isoformat")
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

    if not isinstance(valid_only, bool):
        raise TypeError("valid_only precisa ser booleano.")

    if (
        isinstance(sample_limit, bool)
        or not isinstance(sample_limit, int)
        or sample_limit < 0
    ):
        raise ValueError(
            "sample_limit precisa ser um inteiro >= 0."
        )

    if capsule_id is not None and (
        not isinstance(capsule_id, str) or not capsule_id.strip()
    ):
        raise ValueError("capsule_id inválido.")

    # 1. Recupera e prepara a fórmula
    formula = build_formula_sql(
        conn=conn,
        formula_id=formula_id,
    )

    sql_expression = formula["sql_expression"]
    expression_params = formula["params"]

    # 2. Monta os filtros
    filters = ["ps.sample_timestamp IS NOT NULL"]
    filter_params = []

    if valid_only:
        filters.append("ps.quality_status = 'VALID'")

    if start_timestamp is not None:
        filters.append("ps.sample_timestamp >= ?")
        filter_params.append(start_timestamp)

    if end_timestamp is not None:
        filters.append("ps.sample_timestamp < ?")
        filter_params.append(end_timestamp)

    if capsule_id is not None:
        filters.append("""
            EXISTS (
                SELECT 1
                FROM capsules c
                WHERE c.capsule_id = ?
                  AND ps.sample_timestamp >= c.start_timestamp
                  AND ps.sample_timestamp <= c.end_timestamp
            )
        """)
        filter_params.append(capsule_id)

    where_clause = " AND ".join(filters)

    # 3. Calcula estatísticas da fórmula
    summary = conn.execute(
        f"""
        SELECT
            COUNT(*) AS total_samples,

            COUNT(calculated_value) AS calculated_samples,

            AVG(calculated_value) AS average_value,

            MIN(calculated_value) AS minimum_value,

            MAX(calculated_value) AS maximum_value

        FROM (
            SELECT
                {sql_expression} AS calculated_value

            FROM analytical_samples ps

            WHERE {where_clause}
        ) calculated
        """,
        expression_params + filter_params,
    ).fetchone()

    (
        total_samples,
        calculated_samples,
        average_value,
        minimum_value,
        maximum_value,
    ) = summary

    # 4. Recupera valores individuais de exemplo
    sample_preview = []

    if sample_limit > 0:

        rows = conn.execute(
            f"""
            SELECT
                ps.event_key,
                ps.sample_timestamp,
                {sql_expression} AS calculated_value

            FROM analytical_samples ps

            WHERE {where_clause}

            ORDER BY ps.sample_timestamp

            LIMIT ?
            """,
            expression_params + filter_params + [sample_limit],
        ).fetchall()

        sample_preview = [
            {
                "event_key": row[0],
                "sample_timestamp": row[1],
                "value": row[2],
            }
            for row in rows
        ]

    # 5. Retorna resultado padronizado
    return {
        "formula_id": formula["formula_id"],
        "formula_name": formula["formula_name"],
        "unit": formula["unit"],
        "total_samples": total_samples,
        "calculated_samples": calculated_samples,
        "null_results": total_samples - calculated_samples,
        "average_value": average_value,
        "minimum_value": minimum_value,
        "maximum_value": maximum_value,
        "sample_preview": sample_preview,
    }
