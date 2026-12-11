
import json

from analytics.models import (
    ConditionDefinition,
    FormulaDefinition,
    IndicatorDefinition,
    StudyDefinition,
)


def _json(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False
    )


def _decode_json(value):
    if value is None:
        return None

    if isinstance(value, str):
        return json.loads(value)

    return value


def _fetch_one(conn, sql, params=()):
    cursor = conn.execute(sql, params)
    row = cursor.fetchone()

    if row is None:
        return None

    columns = [item[0] for item in cursor.description]
    return dict(zip(columns, row))


def _fetch_all(conn, sql, params=()):
    cursor = conn.execute(sql, params)
    columns = [item[0] for item in cursor.description]

    return [
        dict(zip(columns, row))
        for row in cursor.fetchall()
    ]


# ==========================================================
# CONDITIONS
# ==========================================================

def save_condition(conn, definition: ConditionDefinition):
    definition.validate()

    conn.execute("""
        INSERT INTO condition_definitions (
            condition_id,
            name,
            description,
            expression,
            active,
            updated_at
        )
        VALUES (?, ?, ?, CAST(? AS JSON), ?, now())

        ON CONFLICT (condition_id)
        DO UPDATE SET
            name = EXCLUDED.name,
            description = EXCLUDED.description,
            expression = EXCLUDED.expression,
            active = EXCLUDED.active,
            updated_at = now()
    """, [
        definition.condition_id,
        definition.name,
        definition.description,
        _json(definition.expression),
        definition.active,
    ])


def get_condition(conn, condition_id):
    result = _fetch_one(conn, """
        SELECT *
        FROM condition_definitions
        WHERE condition_id = ?
    """, [condition_id])

    if result:
        result["expression"] = _decode_json(result["expression"])

    return result


def list_conditions(conn, active_only=False):
    sql = "SELECT * FROM condition_definitions"

    if active_only:
        sql += " WHERE active = TRUE"

    sql += " ORDER BY created_at DESC NULLS LAST, lower(condition_id), condition_id"

    results = _fetch_all(conn, sql)

    for result in results:
        result["expression"] = _decode_json(result["expression"])

    return results


# ==========================================================
# FORMULAS
# ==========================================================

def save_formula(conn, definition: FormulaDefinition):
    definition.validate()

    conn.execute("""
        INSERT INTO formula_definitions (
            formula_id,
            name,
            description,
            expression,
            unit,
            active,
            updated_at
        )
        VALUES (?, ?, ?, CAST(? AS JSON), ?, ?, now())

        ON CONFLICT (formula_id)
        DO UPDATE SET
            name = EXCLUDED.name,
            description = EXCLUDED.description,
            expression = EXCLUDED.expression,
            unit = EXCLUDED.unit,
            active = EXCLUDED.active,
            updated_at = now()
    """, [
        definition.formula_id,
        definition.name,
        definition.description,
        _json(definition.expression),
        definition.unit,
        definition.active,
    ])


def get_formula(conn, formula_id):
    result = _fetch_one(conn, """
        SELECT *
        FROM formula_definitions
        WHERE formula_id = ?
    """, [formula_id])

    if result:
        result["expression"] = _decode_json(result["expression"])

    return result


def list_formulas(conn, active_only=False):
    sql = "SELECT * FROM formula_definitions"

    if active_only:
        sql += " WHERE active = TRUE"

    sql += " ORDER BY created_at DESC NULLS LAST, lower(formula_id), formula_id"

    results = _fetch_all(conn, sql)

    for result in results:
        result["expression"] = _decode_json(result["expression"])

    return results


# ==========================================================
# INDICATORS
# ==========================================================

def save_indicator(conn, definition: IndicatorDefinition):
    definition.validate()

    formula = get_formula(conn, definition.formula_id)

    if formula is None:
        raise ValueError(
            f"Fórmula não encontrada: {definition.formula_id}"
        )

    conn.execute("""
        INSERT INTO indicator_definitions (
            indicator_id,
            name,
            formula_id,
            aggregation,
            description,
            unit,
            active,
            updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, now())

        ON CONFLICT (indicator_id)
        DO UPDATE SET
            name = EXCLUDED.name,
            formula_id = EXCLUDED.formula_id,
            aggregation = EXCLUDED.aggregation,
            description = EXCLUDED.description,
            unit = EXCLUDED.unit,
            active = EXCLUDED.active,
            updated_at = now()
    """, [
        definition.indicator_id,
        definition.name,
        definition.formula_id,
        definition.aggregation,
        definition.description,
        definition.unit,
        definition.active,
    ])


def get_indicator(conn, indicator_id):
    return _fetch_one(conn, """
        SELECT *
        FROM indicator_definitions
        WHERE indicator_id = ?
    """, [indicator_id])


def list_indicators(conn, active_only=False):
    sql = """
        SELECT
            i.*,
            f.name AS formula_name
        FROM indicator_definitions i
        LEFT JOIN formula_definitions f
            ON i.formula_id = f.formula_id
    """

    if active_only:
        sql += " WHERE i.active = TRUE"

    sql += " ORDER BY i.created_at DESC NULLS LAST, lower(i.indicator_id), i.indicator_id"

    return _fetch_all(conn, sql)


# ==========================================================
# STUDIES
# ==========================================================

def save_study(conn, definition: StudyDefinition):
    definition.validate()

    for condition_id in definition.condition_ids:
        if get_condition(conn, condition_id) is None:
            raise ValueError(
                f"Condição não encontrada: {condition_id}"
            )

    for formula_id in definition.formula_ids:
        if get_formula(conn, formula_id) is None:
            raise ValueError(
                f"Fórmula não encontrada: {formula_id}"
            )

    for indicator_id in definition.indicator_ids:
        if get_indicator(conn, indicator_id) is None:
            raise ValueError(
                f"Indicador não encontrado: {indicator_id}"
            )

    conn.execute("""
        INSERT INTO study_definitions (
            study_id,
            name,
            version,
            description,
            condition_ids,
            formula_ids,
            indicator_ids,
            config,
            active,
            updated_at
        )
        VALUES (
            ?, ?, ?, ?,
            CAST(? AS JSON),
            CAST(? AS JSON),
            CAST(? AS JSON),
            CAST(? AS JSON),
            ?,
            now()
        )

        ON CONFLICT (study_id)
        DO UPDATE SET
            name = EXCLUDED.name,
            version = EXCLUDED.version,
            description = EXCLUDED.description,
            condition_ids = EXCLUDED.condition_ids,
            formula_ids = EXCLUDED.formula_ids,
            indicator_ids = EXCLUDED.indicator_ids,
            config = EXCLUDED.config,
            active = EXCLUDED.active,
            updated_at = now()
    """, [
        definition.study_id,
        definition.name,
        definition.version,
        definition.description,
        _json(definition.condition_ids),
        _json(definition.formula_ids),
        _json(definition.indicator_ids),
        _json(definition.config),
        definition.active,
    ])


def get_study(conn, study_id):
    result = _fetch_one(conn, """
        SELECT *
        FROM study_definitions
        WHERE study_id = ?
    """, [study_id])

    if result:
        for field in (
            "condition_ids",
            "formula_ids",
            "indicator_ids",
            "config",
        ):
            result[field] = _decode_json(result[field])

    return result


def list_studies(conn, active_only=False):
    sql = "SELECT * FROM study_definitions"

    if active_only:
        sql += " WHERE active = TRUE"

    sql += " ORDER BY created_at DESC NULLS LAST, lower(study_id), study_id"

    results = _fetch_all(conn, sql)

    for result in results:
        for field in (
            "condition_ids",
            "formula_ids",
            "indicator_ids",
            "config",
        ):
            result[field] = _decode_json(result[field])

    return results
