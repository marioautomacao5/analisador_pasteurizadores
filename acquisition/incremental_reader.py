
import logging
import time

from config import settings
from database.sqlserver_reader import SQLServerCDCReader
from database.duckdb_writer import DuckDBWriter
from acquisition.checkpoint import CheckpointManager


logger = logging.getLogger("pasteurizacao")


class IncrementalReader:
    def __init__(self):
        self.sql_reader = SQLServerCDCReader()
        self.duck_writer = DuckDBWriter()
        self.capture_instance = settings.CDC_CAPTURE_INSTANCE
        self.duck_writer.initialize()

    def acquire_once(self):
        bounds = self.sql_reader.get_lsn_bounds()
        min_lsn = bounds["min_lsn"]
        max_lsn = bounds["max_lsn"]

        last_checkpoint = self.duck_writer.get_checkpoint(
            self.capture_instance
        )

        interval = CheckpointManager.calculate_interval(
            last_checkpoint=last_checkpoint,
            min_lsn=min_lsn,
            max_lsn=max_lsn,
            increment_function=self.sql_reader.increment_lsn
        )

        if interval is None:
            return {
                "status": "sem_novos_eventos",
                "events_read": 0,
                "checkpoint": (
                    last_checkpoint.hex() if last_checkpoint else None
                )
            }

        from_lsn, to_lsn = interval

        logger.info(
            "Iniciando intervalo CDC: %s até %s",
            from_lsn.hex(),
            to_lsn.hex()
        )

        events_read = 0
        batches_read = 0
        started_at = time.monotonic()

        self.duck_writer.begin_transaction()

        try:
            for batch in self.sql_reader.iter_batches(
                from_lsn,
                to_lsn
            ):
                self.duck_writer.insert_events(batch)

                batches_read += 1
                events_read += len(batch)

                elapsed = time.monotonic() - started_at
                rate = events_read / elapsed if elapsed > 0 else 0

                logger.info(
                    "Progresso CDC | Lotes: %s | "
                    "Eventos lidos: %s | Taxa: %.1f eventos/s | "
                    "Tempo: %.1f s",
                    batches_read,
                    events_read,
                    rate,
                    elapsed
                )

            self.duck_writer.update_checkpoint(
                self.capture_instance,
                to_lsn
            )

            self.duck_writer.commit()

            elapsed = time.monotonic() - started_at

            return {
                "status": "sucesso",
                "events_read": events_read,
                "batches_read": batches_read,
                "elapsed_seconds": round(elapsed, 2),
                "from_lsn": from_lsn.hex(),
                "to_lsn": to_lsn.hex()
            }

        except Exception:
            self.duck_writer.rollback()
            raise

    def close(self):
        self.duck_writer.close()
