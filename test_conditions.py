
import duckdb

from config.settings import DUCKDB_PATH
from analytics.conditions import evaluate_condition


def main():
    conn = duckdb.connect(str(DUCKDB_PATH), read_only=True)

    try:
        result = evaluate_condition(
            conn=conn,
            condition_id="TEST_CONDITION_001",
            valid_only=True,
            sample_limit=10,
        )

        print("\n" + "=" * 55)
        print("RESULTADO DA AVALIAÇÃO")
        print("=" * 55)

        for key, value in result.items():
            if key != "sample_preview":
                print(f"{key}: {value}")

        print("\nAMOSTRAS DE EXEMPLO:")

        for sample in result["sample_preview"]:
            print(sample)

    finally:
        conn.close()


if __name__ == "__main__":
    main()
