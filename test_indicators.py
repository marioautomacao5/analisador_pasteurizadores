
import duckdb

from config.settings import DUCKDB_PATH
from analytics.indicators import calculate_indicators


def main():

    conn = duckdb.connect(
        str(DUCKDB_PATH),
        read_only=False,
    )

    try:

        result = calculate_indicators(
            conn=conn,
            run_id="RUN_TEST_STATE_001",
            study_id="TEST_STUDY_001",
            indicator_ids=["TEST_INDICATOR_001"],
            valid_only=True,
        )

        print("\n" + "=" * 55)
        print("RESULTADO DO CÁLCULO DOS INDICADORES")
        print("=" * 55)

        for key, value in result.items():

            if key != "results":
                print(f"{key}: {value}")

        print("\nRESULTADOS:")

        for item in result["results"][:10]:
            print(
                "Indicador:", item["indicator_id"],
                "| Capsule:", item["capsule_id"],
                "| Valor:", item["value"],
                "| Amostras:", item["sample_count"],
            )

    finally:
        conn.close()


if __name__ == "__main__":
    main()
