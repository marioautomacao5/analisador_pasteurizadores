import duckdb
from config.settings import DUCKDB_PATH

conn = duckdb.connect(str(DUCKDB_PATH), read_only=True)

tables = [
    row[0]
    for row in conn.execute("SHOW TABLES").fetchall()
]

print("\nTABELAS:")
for table in tables:
    print("-", table)

print("\nTABELAS DE CHECKPOINT:")

for table in tables:
    if "checkpoint" in table.lower():
        print(f"\nESTRUTURA: {table}")
        print(conn.execute(
            f'DESCRIBE "{table}"'
        ).fetchdf().to_string(index=False))

        print(f"\nREGISTROS: {table}")
        print(conn.execute(
            f'SELECT * FROM "{table}" LIMIT 10'
        ).fetchdf().to_string(index=False))

conn.close()
