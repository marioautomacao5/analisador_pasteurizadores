from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import DUCKDB_PATH
from services.db import database, exists
from services.catalog import catalog, period


def main():
    print("Raiz:", ROOT)
    print("DuckDB:", DUCKDB_PATH)
    with database(True) as conn:
        required = ["cdc_events", "process_samples", "signal_mapping"]
        for table in required:
            ok = exists(conn, table)
            print(f"{table}: {'OK' if ok else 'AUSENTE'}")
            if not ok:
                raise SystemExit(f"Tabela obrigatória ausente: {table}")
        print("Período:", period(conn))
        print("Sinais analíticos:", len(catalog(conn, True)))
        print("Tabelas analíticas:", [r[0] for r in conn.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main' AND table_name IN ('condition_definitions','formula_definitions','study_definitions','study_runs','condition_intervals','capsules','indicator_values') ORDER BY table_name").fetchall()])
    print("Diagnóstico concluído. Esta verificação não altera o banco.")

if __name__ == "__main__":
    main()
