import json
import hashlib
from pathlib import Path
from datetime import date, datetime
from decimal import Decimal

import duckdb

from config import settings


def json_default(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()

    if isinstance(value, Decimal):
        return float(value)

    raise TypeError(
        f"Tipo não serializável em JSON: {type(value).__name__}"
    )


class DuckDBWriter:

    def __init__(self):
        self.db_path = Path(settings.DUCKDB_PATH)
        self.connection = None
        self.transaction_open = False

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

    def get_checkpoint(self, capture_instance):

        conn = self.connect()

        row = conn.execute("""
            SELECT last_lsn
            FROM acquisition_checkpoint
            WHERE capture_instance = ?;
        """, [capture_instance]).fetchone()

        return bytes(row[0]) if row and row[0] else None

    def begin_transaction(self):

        if self.transaction_open:
            raise RuntimeError(
                "Já existe uma transação DuckDB aberta."
            )

        self.connect().execute("BEGIN TRANSACTION")
        self.transaction_open = True

    def insert_events(self, events):

        if not self.transaction_open:
            raise RuntimeError(
                "A gravação exige uma transação aberta."
            )

        if not events:
            return 0

        records = []

        for event in events:

            start_lsn = bytes(event["__$start_lsn"])
            seqval = bytes(event["__$seqval"])
            operation = int(event["__$operation"])

            update_mask = event.get("__$update_mask")

            if update_mask is not None:
                update_mask = bytes(update_mask)

            payload = {
                key: value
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
                default=json_default
            )

            records.append((
                event_key,
                start_lsn,
                seqval,
                operation,
                update_mask,
                payload_json
            ))

        self.connection.executemany("""
            INSERT INTO cdc_events (
                event_key,
                start_lsn,
                seqval,
                operation,
                update_mask,
                payload
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (event_key) DO NOTHING;
        """, records)

        return len(records)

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
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT (capture_instance)
            DO UPDATE SET
                last_lsn = excluded.last_lsn,
                updated_at = now();
        """, [
            capture_instance,
            bytes(checkpoint_lsn)
        ])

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

    def get_status(self):

        conn = self.connect()

        events = conn.execute("""
            SELECT COUNT(*) FROM cdc_events;
        """).fetchone()[0]

        checkpoints = conn.execute("""
            SELECT COUNT(*) FROM acquisition_checkpoint;
        """).fetchone()[0]

        return {
            "database": str(self.db_path),
            "events": events,
            "checkpoints": checkpoints
        }

    def close(self):

        if self.connection is not None:

            if self.transaction_open:
                self.rollback()

            self.connection.close()
            self.connection = None
