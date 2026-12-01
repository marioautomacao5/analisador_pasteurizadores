
import json
import duckdb

from config.settings import DUCKDB_PATH
from analytics.batch_analysis import run_study
from analytics.indicators import calculate_indicators


STUDY_ID = "TEST_STUDY_001"

CONDITION_ID = "TEST_CONDITION_TT06_LOW"

START = "2026-12-01 00:00:00"
END = "2026-12-01 01:00:00"


def main():
    conn = duckdb.connect(str(DUCKDB_PATH))

    try:
        print("=" * 65)
        print("TESTES FINAIS DO MOTOR ANALYTICS")
        print("=" * 65)

        # --------------------------------------------------
        # 1. GUARDAR A CONFIGURACAO ORIGINAL
        # --------------------------------------------------

        original = conn.execute(
            """
            SELECT condition_ids
            FROM study_definitions
            WHERE study_id = ?
            """,
            [STUDY_ID],
        ).fetchone()

        if original is None:
            raise RuntimeError("Estudo não encontrado.")

        original_conditions = original[0]

        if isinstance(original_conditions, str):
            original_conditions = json.loads(original_conditions)

        # --------------------------------------------------
        # 2. CADASTRAR SEGUNDA CONDICAO
        # --------------------------------------------------

        expression = {
            "operator": "less_than",
            "signal": "TT06",
            "value": 35,
        }

        conn.execute(
            """
            INSERT INTO condition_definitions (
                condition_id,
                name,
                description,
                expression,
                active,
                created_at,
                updated_at
            )
            VALUES (
                ?, ?, ?, CAST(? AS JSON), TRUE, now(), now()
            )
            ON CONFLICT (condition_id)
            DO UPDATE SET
                name = excluded.name,
                description = excluded.description,
                expression = excluded.expression,
                active = TRUE,
                updated_at = now()
            """,
            [
                CONDITION_ID,
                "TT06 abaixo de 35 graus",
                "Condição técnica para validar múltiplas condições.",
                json.dumps(expression),
            ],
        )

        test_conditions = list(original_conditions)

        if CONDITION_ID not in test_conditions:
            test_conditions.append(CONDITION_ID)

        conn.execute(
            """
            UPDATE study_definitions
            SET
                condition_ids = CAST(? AS JSON),
                updated_at = now()
            WHERE study_id = ?
            """,
            [
                json.dumps(test_conditions),
                STUDY_ID,
            ],
        )

        print("\n[OK] Segunda condição cadastrada.")

        # --------------------------------------------------
        # 3. VALIDAR FILTRO TEMPORAL E MULTIPLAS CONDICOES
        # --------------------------------------------------

        expected_samples = conn.execute(
            """
            SELECT COUNT(*)
            FROM process_samples
            WHERE quality_status = 'VALID'
              AND sample_timestamp >= ?
              AND sample_timestamp <= ?
            """,
            [START, END],
        ).fetchone()[0]

        print("\nAmostras esperadas no período:", expected_samples)

        if expected_samples == 0:
            raise RuntimeError(
                "O período escolhido não possui amostras."
            )

        result = run_study(
            conn=conn,
            study_id=STUDY_ID,
            start_timestamp=START,
            end_timestamp=END,
            valid_only=True,
            persist=True,
        )

        run_id = result["run_id"]

        print("\n[TESTE 1] FILTRO TEMPORAL")
        print("Amostras esperadas:", expected_samples)
        print(
            "Amostras registradas:",
            result["source_period"]["rows_processed"],
        )

        assert (
            result["source_period"]["rows_processed"]
            == expected_samples
        ), "Falha no filtro temporal."

        print("[OK] Filtro temporal.")

        # --------------------------------------------------
        # 4. VALIDAR MULTIPLAS CONDICOES
        # --------------------------------------------------

        intervals = conn.execute(
            """
            SELECT condition_id, COUNT(*)
            FROM condition_intervals
            WHERE run_id = ?
            GROUP BY condition_id
            ORDER BY condition_id
            """,
            [run_id],
        ).fetchall()

        capsules = conn.execute(
            """
            SELECT COUNT(*)
            FROM capsules
            WHERE run_id = ?
              AND study_id = ?
            """,
            [run_id, STUDY_ID],
        ).fetchone()[0]

        print("\n[TESTE 2] MULTIPLAS CONDICOES")
        print("Intervalos por condição:", intervals)
        print("Total de cápsulas:", capsules)

        assert len(intervals) == 2, (
            "As duas condições não foram processadas."
        )

        assert capsules >= 2, (
            "Não foram criadas cápsulas para as condições."
        )

        print("[OK] Múltiplas condições.")

        # --------------------------------------------------
        # 5. VALIDAR INDICADORES
        # --------------------------------------------------

        indicator_count = conn.execute(
            """
            SELECT COUNT(*)
            FROM indicator_values
            WHERE run_id = ?
            """,
            [run_id],
        ).fetchone()[0]

        print("\n[TESTE 3] INDICADORES")
        print("Indicadores persistidos:", indicator_count)

        assert indicator_count >= 2, (
            "Indicadores não foram calculados para todas as cápsulas."
        )

        print("[OK] Cálculo dos indicadores.")

        # --------------------------------------------------
        # 6. VALIDAR IDEMPOTENCIA DOS INDICADORES
        # --------------------------------------------------

        repeated = calculate_indicators(
            conn=conn,
            run_id=run_id,
            study_id=STUDY_ID,
            valid_only=True,
        )

        indicator_count_after = conn.execute(
            """
            SELECT COUNT(*)
            FROM indicator_values
            WHERE run_id = ?
            """,
            [run_id],
        ).fetchone()[0]

        print("\n[TESTE 4] IDEMPOTENCIA")
        print("Novos resultados:", repeated["results_inserted"])
        print(
            "Resultados já existentes:",
            repeated["results_already_existing"],
        )
        print("Registros antes:", indicator_count)
        print("Registros depois:", indicator_count_after)

        assert indicator_count_after == indicator_count, (
            "A reexecução duplicou indicadores."
        )

        assert repeated["results_inserted"] == 0, (
            "A reexecução inseriu resultados duplicados."
        )

        print("[OK] Idempotência dos indicadores.")

        # --------------------------------------------------
        # 7. VALIDAR AGREGACOES
        # --------------------------------------------------

        aggregation_count = conn.execute(
            """
            SELECT COUNT(*)
            FROM study_results
            WHERE run_id = ?
              AND result_type = 'AGGREGATION'
            """,
            [run_id],
        ).fetchone()[0]

        print("\n[TESTE 5] AGREGACOES")
        print("Agregações persistidas:", aggregation_count)

        assert aggregation_count > 0, (
            "Nenhuma agregação foi persistida."
        )

        print("[OK] Persistência das agregações.")

        # --------------------------------------------------
        # 8. VALIDAR STATUS DA EXECUCAO
        # --------------------------------------------------

        execution = conn.execute(
            """
            SELECT status, rows_processed, error_message
            FROM study_runs
            WHERE run_id = ?
            """,
            [run_id],
        ).fetchone()

        print("\n[TESTE 6] REGISTRO DA EXECUCAO")
        print("Status:", execution[0])
        print("Amostras:", execution[1])
        print("Erro:", execution[2])

        assert execution[0] == "SUCCESS"
        assert execution[2] is None

        print("[OK] Registro da execução.")

        print("\n" + "=" * 65)
        print("TODOS OS TESTES EXECUTADOS COM SUCESSO")
        print("=" * 65)

        print("Run ID:", run_id)

    finally:
        # Restaura a configuração original do estudo.
        conn.execute(
            """
            UPDATE study_definitions
            SET
                condition_ids = CAST(? AS JSON),
                updated_at = now()
            WHERE study_id = ?
            """,
            [
                json.dumps(original_conditions),
                STUDY_ID,
            ],
        )

        conn.close()


if __name__ == "__main__":
    main()
