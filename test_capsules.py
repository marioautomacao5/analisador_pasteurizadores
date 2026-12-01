
import duckdb

from config.settings import DUCKDB_PATH
from analytics.capsules import create_capsules_from_intervals


def main():

    conn = duckdb.connect(
        str(DUCKDB_PATH),
        read_only=False,
    )

    try:

        result = create_capsules_from_intervals(
            conn=conn,
            run_id="RUN_TEST_STATE_001",
            study_id="TEST_STUDY_001",
            condition_id="TEST_CONDITION_001",
            capsule_type="TEST_CAPSULE",
            merge_gap_seconds=0,
        )

        print("\n" + "=" * 55)
        print("RESULTADO DA CRIAÇÃO DE CAPSULES")
        print("=" * 55)

        for key, value in result.items():

            if key != "capsules":
                print(f"{key}: {value}")

        print("\nCAPSULES:")

        for capsule in result["capsules"][:10]:
            print(
                capsule["capsule_type"],
                capsule["start_timestamp"],
                "->",
                capsule["end_timestamp"],
            )

    finally:
        conn.close()


if __name__ == "__main__":
    main()
