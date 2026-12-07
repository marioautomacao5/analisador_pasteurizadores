from contextlib import contextmanager
from config.settings import DUCKDB_PATH
import duckdb

@contextmanager
def database(read_only=False):
    path = DUCKDB_PATH
    if not path.exists():
        raise FileNotFoundError(f"DuckDB não encontrado: {path}")
    conn = duckdb.connect(str(path), read_only=read_only)
    try:
        from services.derived_catalog import prepare
        prepare(conn)
        yield conn
    finally:
        conn.close()

def exists(conn, table):
    return conn.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='main' AND table_name=?", [table]).fetchone()[0] > 0

def require(conn, *tables):
    missing = [t for t in tables if not exists(conn, t)]
    if missing:
        raise RuntimeError("Tabelas ausentes: " + ", ".join(missing))

def cols(conn, table):
    if not exists(conn, table): return []
    return [r[1] for r in conn.execute(f"PRAGMA table_info('{table}')").fetchall()]
