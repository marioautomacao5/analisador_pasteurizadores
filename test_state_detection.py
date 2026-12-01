
import duckdb

from config.settings import DUCKDB_PATH
from analytics.state_detection import detect_state_intervals


def main():

    conn = duckdb.connect(
        str(DUCKDB_PATH),
        read_only=False,
    )

    try:
        result = detect_state_intervals(
            conn=conn,
            condition_id="TEST_CONDITION_001",
            run_id="RUN_TEST_STATE_001",
            valid_only=True,
            max_gap_seconds=120,
        )

        print("\n" + "=" * 55)
        print("RESULTADO DA SEGMENTAÇÃO")
        print("=" * 55)

        for key, value in result.items():
            if key != "intervals":
                print(f"{key}: {value}")

        print("\nINTERVALOS IDENTIFICADOS:")

        for interval in result["intervals"][:10]:
            print(
                interval["start_timestamp"],
                "->",
                interval["end_timestamp"],
                "|",
                interval["duration_seconds"],
                "segundos",
            )

    finally:
        conn.close()


if __name__ == "__main__":
    main()
