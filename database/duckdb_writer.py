
import hashlib
import json
import math
import time

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import duckdb
import pandas as pd

from config import settings


class DuckDBWriter:
    """
    Persistência dos eventos CDC no DuckDB.

    - Preparação dos dados em memória.
    - Inserção em lote via DataFrame.
    - Deduplicação por event_key.
    - Transação atômica dos eventos e checkpoint.
    - Métricas separadas de preparação e gravação.
    """

    BATCH_VIEW = "_cdc_batch"

    def __init__(self):
        self.db_path = Path(settings.DUCKDB_PATH)
        self.connection = None
        self.transaction_open = False

        self.last_insert_metrics = {
            "prepare_seconds": 0.0,
            "write_seconds": 0.0,
            "events_received": 0,
            "events_inserted": 0,
            "events_duplicate_in_batch": 0
        }

    # ---------------------------------------------------------
    # CONEXÃO
    # ---------------------------------------------------------

    def connect(self):
        if self.connection is None:
            self.db_path.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            self.connection = duckdb.connect(
                database=str(self.db_path)
            )

        return self.connection

    def initialize(self):
        conn = self.connect()

        conn.execute("""
            CREATE TABLE IF NOT EXISTS cdc_events (
                event_key VARCHAR PRIMARY KEY,
                start_lsn BLOB NOT NULL,
                seqval BLOB NOT NULL,
                operation UTINYINT NOT NULL,
                update_mask BLOB,
                payload JSON NOT NULL,
                received_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS acquisition_checkpoint (
                capture_instance VARCHAR PRIMARY KEY,
                last_lsn BLOB,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

    # ---------------------------------------------------------
    # NORMALIZAÇÃO
    # ---------------------------------------------------------

    @staticmethod
    def normalize_value(value):

        if value is None:
            return None

        if isinstance(value, (datetime, date)):
            return value.isoformat()

        if isinstance(value, Decimal):
            return float(value)

        if isinstance(value, float):
            if not math.isfinite(value):
                return None
            return value

        if isinstance(value, bytes):
            return value.hex()

        if isinstance(value, dict):
            return {
                str(key): DuckDBWriter.normalize_value(item)
                for key, item in value.items()
            }

        if isinstance(value, (list, tuple)):
            return [
                DuckDBWriter.normalize_value(item)
                for item in value
            ]

        if hasattr(value, "item"):
            return DuckDBWriter.normalize_value(value.item())

        return value

    @staticmethod
    def build_event_key(start_lsn, seqval, operation):

        raw_key = (
            bytes(start_lsn).hex()
            + "|"
            + bytes(seqval).hex()
            + "|"
            + str(int(operation))
        )

        return hashlib.sha256(
            raw_key.encode("utf-8")
        ).hexdigest()

    # ---------------------------------------------------------
    # CHECKPOINT
    # ---------------------------------------------------------

    def get_checkpoint(self, capture_instance):

        conn = self.connect()

        row = conn.execute("""
            SELECT last_lsn
            FROM acquisition_checkpoint
            WHERE capture_instance = ?;
        """, [capture_instance]).fetchone()

        if row is None or row[0] is None:
            return None

        return bytes(row[0])

    def update_checkpoint(self, capture_instance, checkpoint_lsn):
        if not self.transaction_open:
            raise RuntimeError(
                "Checkpoint exige uma transação aberta."
            )

        self.connection.execute("""
            INSERT INTO acquisition_checkpoint (
                capture_instance,
                last_lsn,
                updated_at
            )
            VALUES (?, ?, ?)
            ON CONFLICT (capture_instance)
            DO UPDATE SET
                last_lsn = excluded.last_lsn,
                updated_at = excluded.updated_at;
        """, [
            capture_instance,
            bytes(checkpoint_lsn),
            datetime.now()
        ])
    # ---------------------------------------------------------
    # TRANSAÇÕES
    # ---------------------------------------------------------

    def begin_transaction(self):

        if self.transaction_open:
            raise RuntimeError(
                "Já existe uma transação DuckDB aberta."
            )

        self.connect().execute("BEGIN TRANSACTION")
        self.transaction_open = True

    def commit(self):

        if self.transaction_open:
            self.connection.execute("COMMIT")
            self.transaction_open = False

    def rollback(self):

        if self.transaction_open:
            try:
                self.connection.execute("ROLLBACK")
            finally:
                self.transaction_open = False

    # ---------------------------------------------------------
    # PREPARAÇÃO DOS EVENTOS
    # ---------------------------------------------------------

    def prepare_records(self, events):

        records = []

        for event in events:

            start_lsn = bytes(event["__$start_lsn"])
            seqval = bytes(event["__$seqval"])
            operation = int(event["__$operation"])

            update_mask = event.get("__$update_mask")

            if update_mask is not None:
                update_mask = bytes(update_mask)

            payload = {
                key: self.normalize_value(value)
                for key, value in event.items()
                if not key.startswith("__$")
            }

            event_key = self.build_event_key(
                start_lsn,
                seqval,
                operation
            )

            payload_json = json.dumps(
                payload,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":")
            )

            records.append({
                "event_key": event_key,
                "start_lsn": start_lsn,
                "seqval": seqval,
                "operation": operation,
                "update_mask": update_mask,
                "payload": payload_json
            })

        return records

    # ---------------------------------------------------------
    # INSERÇÃO EM LOTE
    # ---------------------------------------------------------

    def insert_events(self, events):

        if not self.transaction_open:
            raise RuntimeError(
                "A gravação exige uma transação aberta."
            )

        if not events:
            return 0

        # FASE 1: preparação dos dados
        prepare_started = time.perf_counter()

        records = self.prepare_records(events)

        dataframe = pd.DataFrame.from_records(
            records,
            columns=[
                "event_key",
                "start_lsn",
                "seqval",
                "operation",
                "update_mask",
                "payload"
            ]
        )

        received_count = len(dataframe)

        # Evita tentar inserir duas linhas com a mesma chave
        # dentro do mesmo comando SQL.
        dataframe = dataframe.drop_duplicates(
            subset=["event_key"],
            keep="first"
        )

        duplicate_in_batch = received_count - len(dataframe)

        prepare_seconds = (
            time.perf_counter() - prepare_started
        )

        if dataframe.empty:
            self.last_insert_metrics = {
                "prepare_seconds": prepare_seconds,
                "write_seconds": 0.0,
                "events_received": received_count,
                "events_inserted": 0,
                "events_duplicate_in_batch": duplicate_in_batch
            }
            return 0

        # FASE 2: gravação no DuckDB
        write_started = time.perf_counter()

        conn = self.connection
        registered = False

        try:
            conn.register(
                self.BATCH_VIEW,
                dataframe
            )
            registered = True

            result = conn.execute("""
                INSERT INTO cdc_events (
                    event_key,
                    start_lsn,
                    seqval,
                    operation,
                    update_mask,
                    payload
                )

                SELECT
                    event_key,
                    start_lsn,
                    seqval,
                    operation,
                    update_mask,
                    CAST(payload AS JSON)

                FROM _cdc_batch

                ON CONFLICT (event_key) DO NOTHING

                RETURNING event_key;
            """)

            inserted_count = len(result.fetchall())

        finally:
            if registered:
                try:
                    conn.unregister(self.BATCH_VIEW)
                except Exception:
                    pass

        write_seconds = (
            time.perf_counter() - write_started
        )

        self.last_insert_metrics = {
            "prepare_seconds": round(prepare_seconds, 4),
            "write_seconds": round(write_seconds, 4),
            "events_received": received_count,
            "events_inserted": inserted_count,
            "events_duplicate_in_batch": duplicate_in_batch
        }

        return inserted_count

    # ---------------------------------------------------------
    # DIAGNÓSTICO
    # ---------------------------------------------------------

    def get_status(self):

        conn = self.connect()

        events = conn.execute("""
            SELECT COUNT(*)
            FROM cdc_events;
        """).fetchone()[0]

        checkpoints = conn.execute("""
            SELECT COUNT(*)
            FROM acquisition_checkpoint;
        """).fetchone()[0]

        return {
            "database": str(self.db_path),
            "events": events,
            "checkpoints": checkpoints
        }

    def get_checkpoint_status(self):

        conn = self.connect()

        rows = conn.execute("""
            SELECT
                capture_instance,
                hex(last_lsn) AS last_lsn,
                updated_at
            FROM acquisition_checkpoint;
        """).fetchall()

        return [
            {
                "capture_instance": row[0],
                "last_lsn": row[1],
                "updated_at": row[2]
            }
            for row in rows
        ]

    # ---------------------------------------------------------
    # ENCERRAMENTO
    # ---------------------------------------------------------

    def close(self):

        if self.connection is not None:

            if self.transaction_open:
                self.rollback()

            self.connection.close()
            self.connection = None
