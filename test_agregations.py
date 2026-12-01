
import duckdb

from config.settings import DUCKDB_PATH
from analytics.agregations import aggregate_indicators


def main():

    conn = duckdb.connect(
        str(DUCKDB_PATH),
        read_only=False,
    )

    try:

        result = aggregate_indicators(
            conn=conn,
            study_id="TEST_STUDY_001",
            aggregation="mean",
            group_by=["indicator", "capsule_type"],
            persist=True,
        )

        print("\n" + "=" * 55)
        print("RESULTADO DAS AGREGAÇÕES")
        print("=" * 55)

        for key, value in result.items():

            if key != "results":
                print(f"{key}: {value}")

        print("\nRESULTADOS:")

        for item in result["results"]:
            print(item["result_value"])

    finally:
        conn.close()


if __name__ == "__main__":
    main()
