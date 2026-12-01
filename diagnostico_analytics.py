
import duckdb

from config.settings import DUCKDB_PATH


def main():
    conn = duckdb.connect(str(DUCKDB_PATH), read_only=True)

    try:
        print("\n=== ESTUDO CADASTRADO ===")

        print(conn.execute("""
            SELECT
                study_id,
                name,
                condition_ids,
                formula_ids,
                indicator_ids,
                config,
                active
            FROM study_definitions
        """).fetchdf().to_string(index=False))

        print("\n=== CONDICOES CADASTRADAS ===")

        print(conn.execute("""
            SELECT
                condition_id,
                name,
                expression,
                active
            FROM condition_definitions
        """).fetchdf().to_string(index=False))

        print("\n=== FORMULAS CADASTRADAS ===")

        print(conn.execute("""
            SELECT
                formula_id,
                name,
                expression,
                unit,
                active
            FROM formula_definitions
        """).fetchdf().to_string(index=False))

        print("\n=== INDICADORES CADASTRADOS ===")

        print(conn.execute("""
            SELECT
                indicator_id,
                name,
                formula_id,
                aggregation,
                unit,
                active
            FROM indicator_definitions
        """).fetchdf().to_string(index=False))

        print("\n=== CADASTRO DO SINAL STEP_NO_UHT ===")

        print(conn.execute("""
            SELECT *
            FROM signal_mapping
            WHERE tag_name = 'STEP_NO_UHT'
        """).fetchdf().to_string(index=False))

    finally:
        conn.close()


if __name__ == "__main__":
    main()
