
import os
from pathlib import Path

from dotenv import load_dotenv


# ============================================================
# DIRETORIO RAIZ DO PROJETO
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


# ============================================================
# CONFIGURACOES SQL SERVER
# ============================================================

SQL_SERVER = os.getenv(
    "SQL_SERVER",
    "192.168.1.230,52926"
)

SQL_DATABASE = os.getenv(
    "SQL_DATABASE",
    "BD_Instrumentos_PZ_PET"
)

SQL_USER = os.getenv("SQL_USER", "")

SQL_PASSWORD = os.getenv("SQL_PASSWORD", "")

SQL_DRIVER = os.getenv(
    "SQL_DRIVER",
    "ODBC Driver 18 for SQL Server"
)

SQL_TIMEOUT = int(
    os.getenv("SQL_TIMEOUT", "30")
)


# ============================================================
# CONFIGURACOES DUCKDB
# ============================================================

DUCKDB_PATH = BASE_DIR / os.getenv(
    "DUCKDB_PATH",
    "data/analytics.duckdb"
)


# ============================================================
# CONFIGURACOES CDC
# ============================================================

CDC_CAPTURE_INSTANCE = os.getenv(
    "CDC_CAPTURE_INSTANCE",
    "dbo_PZ_PET"
)

CDC_RETENTION_MINUTES = int(
    os.getenv("CDC_RETENTION_MINUTES", "10080")
)


# ============================================================
# CONFIGURACOES AQUISICAO
# ============================================================

ACQUISITION_INTERVAL = int(
    os.getenv("ACQUISITION_INTERVAL", "60")
)

BATCH_SIZE = int(
    os.getenv("BATCH_SIZE", "1000")
)


# ============================================================
# LOGS
# ============================================================

LOG_LEVEL = os.getenv(
    "LOG_LEVEL",
    "INFO"
)

LOG_PATH = BASE_DIR / os.getenv(
    "LOG_PATH",
    "logs/acquisition.log"
)


# ============================================================
# VALIDACAO
# ============================================================

def validate_settings():

    if not SQL_USER:
        raise ValueError(
            "SQL_USER nao foi configurado no arquivo .env"
        )

    if not SQL_PASSWORD:
        raise ValueError(
            "SQL_PASSWORD nao foi configurado no arquivo .env"
        )

    if SQL_TIMEOUT <= 0:
        raise ValueError("SQL_TIMEOUT deve ser positivo.")

    if ACQUISITION_INTERVAL <= 0:
        raise ValueError(
            "ACQUISITION_INTERVAL deve ser positivo."
        )

    if BATCH_SIZE <= 0:
        raise ValueError("BATCH_SIZE deve ser positivo.")

    if CDC_RETENTION_MINUTES <= 0:
        raise ValueError(
            "CDC_RETENTION_MINUTES deve ser positivo."
        )


def get_sqlserver_connection_string():

    return (
        f"DRIVER={{{SQL_DRIVER}}};"
        f"SERVER=tcp:{SQL_SERVER};"
        f"DATABASE={SQL_DATABASE};"
        f"UID={SQL_USER};"
        f"PWD={SQL_PASSWORD};"
        "Encrypt=yes;"
        "TrustServerCertificate=yes;"
        f"Connection Timeout={SQL_TIMEOUT};"
    )
