import os, json
from pathlib import Path
from dotenv import load_dotenv
ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env.central", override=True)
PATH = ROOT / os.getenv("CENTRAL_DUCKDB_PATH","data/central_service_test.duckdb")
if PATH.resolve() in {(ROOT/"data/analytics.duckdb").resolve(),(ROOT/"data/analitics.duckdb").resolve()}:
    raise ValueError("Esta versão exige banco isolado.")
from central_service.registry import load
SOURCES = load(ROOT / "sources.json")
if len({s["source_id"] for s in SOURCES}) != len(SOURCES):
    raise ValueError("source_id duplicado")
ENABLED = os.getenv("CENTRAL_ENABLE_ACQUISITION","false").lower()=="true"
PORT = int(os.getenv("CENTRAL_PORT","8765"))
POLL = max(1,int(os.getenv("CENTRAL_POLL_SECONDS","60")))
BATCH = max(1,int(os.getenv("CENTRAL_BATCH_SIZE","1000")))
