
import duckdb

from config.settings import DUCKDB_PATH
from analytics.formulas import evaluate_formula


def main():

    conn = duckdb.connect(
        str(DUCKDB_PATH),
        read_only=True,
    )

    try:

        result = evaluate_formula(
            conn=conn,
            formula_id="TEST_FORMULA_001",
            valid_only=True,
            sample_limit=10,
        )

        print("\n" + "=" * 55)
        print("RESULTADO DA AVALIAÇÃO DA FÓRMULA")
        print("=" * 55)

        for key, value in result.items():

            if key != "sample_preview":
                print(f"{key}: {value}")

        print("\nAMOSTRAS CALCULADAS:")

        for sample in result["sample_preview"]:
            print(
                sample["sample_timestamp"],
                "|",
                sample["value"],
            )

    finally:
        conn.close()


if __name__ == "__main__":
    main()
