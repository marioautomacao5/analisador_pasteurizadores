
import json
import duckdb

from config.settings import DUCKDB_PATH
from analytics.batch_analysis import run_study


def main():
    conn = duckdb.connect(str(DUCKDB_PATH))

    try:
        condition_id = "TEST_CONDITION_001"

        # Atualiza a condição para identificar o estado PARADO.
        expression = {
            "operator": "equal",
            "signal": "STEP_NO_UHT",
            "value": 0,
        }

        conn.execute(
            """
            UPDATE condition_definitions
            SET
                expression = CAST(? AS JSON),
                name = ?,
                description = ?,
                updated_at = now()
            WHERE condition_id = ?
            """,
            [
                json.dumps(expression),
                "Pasteurizador parado",
                "Identifica amostras com STEP_NO_UHT igual a zero.",
                condition_id,
            ],
        )

        print("Condição de teste atualizada.")

        # Executa o estudo completo.
        result = run_study(
            conn=conn,
            study_id="TEST_STUDY_001",
            valid_only=True,
            persist=True,
        )

        print("\n=== RESULTADO DO ESTUDO ===")
        print(json.dumps(
            result,
            indent=4,
            default=str,
            ensure_ascii=False,
        ))

        # Consulta os resultados efetivamente persistidos.
        print("\n=== INTERVALOS ===")
        print(conn.execute(
            """
            SELECT
                condition_id,
                start_timestamp,
                end_timestamp,
                duration_seconds
            FROM condition_intervals
            WHERE run_id = ?
            """,
            [result["run_id"]],
        ).fetchdf().to_string(index=False))

        print("\n=== CAPSULAS ===")
        print(conn.execute(
            """
            SELECT
                capsule_id,
                capsule_type,
                start_timestamp,
                end_timestamp
            FROM capsules
            WHERE run_id = ?
            """,
            [result["run_id"]],
        ).fetchdf().to_string(index=False))

        print("\n=== INDICADORES ===")
        print(conn.execute(
            """
            SELECT
                indicator_id,
                value,
                sample_count,
                start_timestamp,
                end_timestamp
            FROM indicator_values
            WHERE run_id = ?
            """,
            [result["run_id"]],
        ).fetchdf().to_string(index=False))

        print("\n=== RESULTADOS CONSOLIDADOS ===")
        print(conn.execute(
            """
            SELECT
                result_type,
                result_key,
                result_value
            FROM study_results
            WHERE run_id = ?
            """,
            [result["run_id"]],
        ).fetchdf().to_string(index=False))

    finally:
        conn.close()


if __name__ == "__main__":
    main()
