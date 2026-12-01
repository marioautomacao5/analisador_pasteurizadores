
import json
from datetime import datetime
from typing import Any

import duckdb


SUPPORTED_OPERATORS = {
    "greater_than",
    "greater_equal",
    "less_than",
    "less_equal",
    "equal",
    "not_equal",
    "between",
    "is_null",
    "is_not_null",
    "and",
    "or",
    "not",
}


def _quote_identifier(identifier: str) -> str:
    """
    Protege identificadores SQL, como nomes de tags.
    """
    if not isinstance(identifier, str) or not identifier.strip():
        raise ValueError("Identificador SQL inválido.")

    return '"' + identifier.replace('"', '""') + '"'


def _get_available_signals(conn: duckdb.DuckDBPyConnection) -> set[str]:
    """
    Retorna somente os sinais analíticos existentes em process_samples.
    """

    catalog_signals = {
        row[0]
        for row in conn.execute("""
            SELECT tag_name
            FROM signal_mapping
            WHERE is_analytical = TRUE
        """).fetchall()
    }

    sample_columns = {
        row[0]
        for row in conn.execute("""
            SELECT column_name
            FROM information_schema.columns
            WHERE table_name = 'process_samples'
        """).fetchall()
    }

    available = catalog_signals.intersection(sample_columns)

    if not available:
        raise ValueError(
            "Nenhum sinal analítico disponível em process_samples."
        )

    return available


def _validate_period(
    start_timestamp: datetime | None,
    end_timestamp: datetime | None,
) -> None:
    """
    Valida o intervalo temporal solicitado.
    """

    if start_timestamp is not None and not isinstance(
        start_timestamp, datetime
    ):
        raise TypeError("start_timestamp deve ser datetime ou None.")

    if end_timestamp is not None and not isinstance(
        end_timestamp, datetime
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


def _validate_signal(
    signal: Any,
    available_signals: set[str],
) -> str:
    """
    Verifica se a tag existe e está habilitada para análise.
    """

    if not isinstance(signal, str) or not signal.strip():
        raise ValueError("A expressão precisa informar um sinal válido.")

    if signal not in available_signals:
        raise ValueError(
            f"Sinal '{signal}' não existe ou não está habilitado "
            "para análise em signal_mapping."
        )

    return signal


def _build_expression(
    expression: dict,
    available_signals: set[str],
) -> tuple[str, list]:
    """
    Converte uma expressão estruturada em SQL parametrizado.

    Exemplos:

    {"operator": "greater_than", "signal": "TT06", "value": 90}

    {
        "operator": "and",
        "conditions": [
            {"operator": "greater_than", "signal": "TT06", "value": 90},
            {"operator": "less_than", "signal": "TT07", "value": 40}
        ]
    }
    """

    if not isinstance(expression, dict):
        raise ValueError("A expressão precisa ser um objeto JSON.")

    operator = expression.get("operator")

    if operator not in SUPPORTED_OPERATORS:
        raise ValueError(f"Operador não suportado: {operator}")

    # Operadores lógicos
    if operator in ("and", "or"):
        conditions = expression.get("conditions")

        if not isinstance(conditions, list) or len(conditions) < 2:
            raise ValueError(
                f"O operador '{operator}' exige pelo menos "
                "duas condições."
            )

        parts = []
        params = []

        for condition in conditions:
            sql, condition_params = _build_expression(
                condition,
                available_signals,
            )
            parts.append(f"({sql})")
            params.extend(condition_params)

        logical_operator = " AND " if operator == "and" else " OR "

        return logical_operator.join(parts), params

    if operator == "not":
        condition = expression.get("condition")

        sql, params = _build_expression(
            condition,
            available_signals,
        )

        return f"NOT ({sql})", params

    # Operadores que utilizam um sinal
    signal = _validate_signal(
        expression.get("signal"),
        available_signals,
    )

    column = _quote_identifier(signal)

    if operator == "is_null":
        return f"{column} IS NULL", []

    if operator == "is_not_null":
        return f"{column} IS NOT NULL", []

    # Operadores de comparação
    comparisons = {
        "greater_than": ">",
        "greater_equal": ">=",
        "less_than": "<",
        "less_equal": "<=",
        "equal": "=",
        "not_equal": "!=",
    }

    if operator in comparisons:
        if "value" not in expression:
            raise ValueError(
                f"O operador '{operator}' exige o campo 'value'."
            )

        return (
            f"{column} {comparisons[operator]} ?",
            [expression["value"]],
        )

    # Intervalo
    if operator == "between":
        if "minimum" not in expression or "maximum" not in expression:
            raise ValueError(
                "O operador 'between' exige minimum e maximum."
            )

        minimum = expression["minimum"]
        maximum = expression["maximum"]

        if not isinstance(minimum, (int, float)):
            raise ValueError("minimum precisa ser numérico.")

        if not isinstance(maximum, (int, float)):
            raise ValueError("maximum precisa ser numérico.")

        if minimum > maximum:
            raise ValueError(
                "minimum não pode ser maior que maximum."
            )

        return (
            f"{column} BETWEEN ? AND ?",
            [minimum, maximum],
        )

    raise ValueError(f"Não foi possível construir: {operator}")


def evaluate_condition(
    conn: duckdb.DuckDBPyConnection,
    condition_id: str,
    start_timestamp: datetime | None = None,
    end_timestamp: datetime | None = None,
    valid_only: bool = True,
    sample_limit: int = 1000,
) -> dict:
    """
    Avalia uma condição armazenada em condition_definitions.

    Retorna:
        condition_id
        condition_name
        total_samples
        matching_samples
        non_matching_samples
        match_percentage
        first_timestamp
        last_timestamp
        sample_preview
    """

    if not isinstance(condition_id, str) or not condition_id.strip():
        raise ValueError("condition_id precisa ser informado.")

    if not isinstance(valid_only, bool):
        raise TypeError("valid_only precisa ser booleano.")

    if not isinstance(sample_limit, int) or sample_limit < 0:
        raise ValueError("sample_limit precisa ser um inteiro >= 0.")

    _validate_period(start_timestamp, end_timestamp)

    # 1. Recupera a definição da condição
    row = conn.execute("""
        SELECT
            condition_id,
            name,
            expression,
            active
        FROM condition_definitions
        WHERE condition_id = ?
    """, [condition_id]).fetchone()

    if row is None:
        raise ValueError(
            f"Condição '{condition_id}' não encontrada."
        )

    condition_id, condition_name, expression, active = row

    if not active:
        raise ValueError(
            f"A condição '{condition_id}' está inativa."
        )

    # DuckDB pode retornar JSON como string
    if isinstance(expression, str):
        expression = json.loads(expression)

    if not isinstance(expression, dict):
        raise ValueError(
            "A definição da condição não contém um JSON válido."
        )

    # 2. Valida os sinais disponíveis
    available_signals = _get_available_signals(conn)

    # 3. Constrói a expressão SQL
    sql_expression, expression_params = _build_expression(
        expression,
        available_signals,
    )

    # 4. Constrói os filtros temporais e de qualidade
    filters = []
    filter_params = []

    if valid_only:
        filters.append("quality_status = 'VALID'")

    if start_timestamp is not None:
        filters.append("sample_timestamp >= ?")
        filter_params.append(start_timestamp)

    if end_timestamp is not None:
        filters.append("sample_timestamp < ?")
        filter_params.append(end_timestamp)

    where_clause = (
        " AND ".join(filters)
        if filters
        else "TRUE"
    )

    # 5. Calcula os resultados da avaliação
    #
    # A expressão aparece no SELECT antes dos filtros no WHERE.
    # Portanto, expression_params precisa vir primeiro.
    result = conn.execute(
        f"""
        SELECT
            COUNT(*) AS total_samples,

            COUNT(*) FILTER (
                WHERE COALESCE(({sql_expression}), FALSE)
            ) AS matching_samples,

            MIN(sample_timestamp) AS first_timestamp,

            MAX(sample_timestamp) AS last_timestamp

        FROM process_samples

        WHERE {where_clause}
        """,
        expression_params + filter_params,
    ).fetchone()

    total_samples = result[0] or 0
    matching_samples = result[1] or 0
    first_timestamp = result[2]
    last_timestamp = result[3]

    non_matching_samples = total_samples - matching_samples

    match_percentage = (
        matching_samples / total_samples * 100
        if total_samples > 0
        else 0.0
    )

    # 6. Recupera amostras de exemplo
    sample_preview = []

    if sample_limit > 0:
        sample_preview = conn.execute(
            f"""
            SELECT
                event_key,
                sample_timestamp,
                COALESCE(({sql_expression}), FALSE) AS condition_result

            FROM process_samples

            WHERE {where_clause}

            ORDER BY sample_timestamp

            LIMIT ?
            """,
            expression_params + filter_params + [sample_limit],
        ).fetchall()

    # 7. Resultado padronizado
    return {
        "condition_id": condition_id,
        "condition_name": condition_name,
        "total_samples": total_samples,
        "matching_samples": matching_samples,
        "non_matching_samples": non_matching_samples,
        "match_percentage": round(match_percentage, 4),
        "first_timestamp": first_timestamp,
        "last_timestamp": last_timestamp,
        "sample_preview": [
            {
                "event_key": item[0],
                "sample_timestamp": item[1],
                "condition_result": item[2],
            }
            for item in sample_preview
        ],
    }
