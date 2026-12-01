
import duckdb

from config.settings import DUCKDB_PATH
from analytics.schema import create_analytics_schema


def main():
    conn = duckdb.connect(str(DUCKDB_PATH))

    try:
        create_analytics_schema(conn)

        tables = conn.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'main'
            ORDER BY table_name
        """).fetchall()

        print("\nTABELAS DO BANCO:")
        for table in tables:
            print(f"- {table[0]}")

        print("\nSchema analítico criado com sucesso.")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
