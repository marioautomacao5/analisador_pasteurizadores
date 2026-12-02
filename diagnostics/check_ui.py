from config.settings import DUCKDB_PATH
from services.db import database,exists
from services.catalog import catalog,period
def main():
    print("DuckDB:",DUCKDB_PATH)
    with database(True) as conn:
        for table in ["cdc_events","process_samples","signal_mapping"]:
            print(f"{table}: {'OK' if exists(conn,table) else 'AUSENTE'}")
        if exists(conn,"process_samples") and exists(conn,"signal_mapping"):
            print("Período:",period(conn))
            print("Sinais analíticos:",len(catalog(conn,True)))
        else:
            raise SystemExit("Base ainda não está preparada para a interface.")
if __name__=="__main__":main()
