
import duckdb

from config.settings import DUCKDB_PATH

from analytics.models import (
    ConditionDefinition,
    FormulaDefinition,
    IndicatorDefinition,
    StudyDefinition,
)

from analytics.schema import create_analytics_schema

from analytics.repository import (
    save_condition,
    save_formula,
    save_indicator,
    save_study,
    list_conditions,
    list_formulas,
    list_indicators,
    list_studies,
)


def main():
    conn = duckdb.connect(str(DUCKDB_PATH))

    try:
        create_analytics_schema(conn)

        # 1. Condição
        condition = ConditionDefinition(
            condition_id="TEST_CONDITION_001",
            name="Condição de teste",
            description="Teste de persistência",
            expression={
                "operator": "greater_than",
                "signal": "TT06",
                "value": 90
            }
        )

        save_condition(conn, condition)

        # 2. Fórmula
        formula = FormulaDefinition(
            formula_id="TEST_FORMULA_001",
            name="Diferença de temperatura",
            expression={
                "operator": "subtract",
                "left": {"signal": "TT06"},
                "right": {"signal": "TT07"}
            },
            unit="°C"
        )

        save_formula(conn, formula)

        # 3. Indicador
        indicator = IndicatorDefinition(
            indicator_id="TEST_INDICATOR_001",
            name="Diferença média de temperatura",
            formula_id="TEST_FORMULA_001",
            aggregation="mean",
            unit="°C"
        )

        save_indicator(conn, indicator)

        # 4. Estudo
        study = StudyDefinition(
            study_id="TEST_STUDY_001",
            name="Estudo de teste do motor",
            version="1.0.0",
            condition_ids=["TEST_CONDITION_001"],
            formula_ids=["TEST_FORMULA_001"],
            indicator_ids=["TEST_INDICATOR_001"]
        )

        save_study(conn, study)

        # Consultas
        print("\nCONDIÇÕES:")
        print(list_conditions(conn))

        print("\nFÓRMULAS:")
        print(list_formulas(conn))

        print("\nINDICADORES:")
        print(list_indicators(conn))

        print("\nESTUDOS:")
        print(list_studies(conn))

        print("\nTESTE CONCLUÍDO.")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
