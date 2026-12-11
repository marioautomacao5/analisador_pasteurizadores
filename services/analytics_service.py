from analytics.schema import create_analytics_schema
from analytics.models import ConditionDefinition, FormulaDefinition, IndicatorDefinition, StudyDefinition
from analytics import repository
from analytics.conditions import evaluate_condition
from analytics.formulas import evaluate_formula
from analytics.batch_analysis import run_study
from services.db import exists


def init(conn):
    create_analytics_schema(conn)


def definitions(conn):
    if not exists(conn, "condition_definitions"):
        return {"conditions": [], "formulas": [], "indicators": [], "studies": []}
    return {"conditions": repository.list_conditions(conn), "formulas": repository.list_formulas(conn),
            "indicators": repository.list_indicators(conn), "studies": repository.list_studies(conn)}


def put_condition(conn, cid, name, expression, description="", create_only=False):
    init(conn)
    # API holds the per-equipment lock for this entire operation.
    if create_only and repository.get_condition(conn, cid) is not None:
        raise ValueError("ID existente: selecione para editar")
    repository.save_condition(conn, ConditionDefinition(cid, name, expression, description))


def put_formula(conn, fid, name, expression, description="", unit=None):
    init(conn); repository.save_formula(conn, FormulaDefinition(fid, name, expression, description, unit))


def put_indicator(conn, iid, name, fid, aggregation="mean", description="", unit=None):
    init(conn); repository.save_indicator(conn, IndicatorDefinition(iid, name, fid, aggregation, description, unit))


def put_study(conn, sid, name, conditions, formulas=None, indicators=None, description="", config=None):
    init(conn)
    repository.save_study(conn, StudyDefinition(sid, name, description=description,
        condition_ids=conditions, formula_ids=formulas or [], indicator_ids=indicators or [], config=config or {}))


def eval_condition(conn, cid, start=None, end=None):
    return evaluate_condition(conn, cid, start_timestamp=start, end_timestamp=end, valid_only=True)


def eval_formula(conn, fid, start=None, end=None):
    return evaluate_formula(conn, fid, start_timestamp=start, end_timestamp=end, valid_only=True, sample_limit=5000)


def run(conn, sid, start=None, end=None):
    return run_study(conn, sid, start_timestamp=start, end_timestamp=end, valid_only=True, persist=True)
