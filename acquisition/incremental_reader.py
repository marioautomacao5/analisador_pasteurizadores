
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

        # -----------------------------------------------------
        # CONSULTA DOS LIMITES CDC
        # -----------------------------------------------------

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
                "events_inserted": 0,
                "checkpoint": (
                    last_checkpoint.hex()
                    if last_checkpoint else None
                )
            }

        from_lsn, to_lsn = interval

        logger.info(
            "Iniciando intervalo CDC: %s até %s",
            from_lsn.hex(),
            to_lsn.hex()
        )

        # -----------------------------------------------------
        # CONTADORES
        # -----------------------------------------------------

        events_read = 0
        events_inserted = 0
        batches_read = 0

        prepare_total = 0.0
        write_total = 0.0

        started_at = time.perf_counter()

        # -----------------------------------------------------
        # TRANSAÇÃO DUCKDB
        # -----------------------------------------------------

        self.duck_writer.begin_transaction()

        try:

            for batch in self.sql_reader.iter_batches(
                from_lsn,
                to_lsn
            ):

                batch_started = time.perf_counter()

                inserted = self.duck_writer.insert_events(batch)

                metrics = self.duck_writer.last_insert_metrics

                batches_read += 1
                events_read += len(batch)
                events_inserted += inserted

                prepare_total += metrics["prepare_seconds"]
                write_total += metrics["write_seconds"]

                batch_elapsed = (
                    time.perf_counter() - batch_started
                )

                logger.info(
                    "Lote %s | Lidos: %s | Inseridos: %s | "
                    "Duplicados no lote: %s | "
                    "Preparação: %.3f s | "
                    "Gravação: %.3f s | "
                    "Processamento: %.3f s",
                    batches_read,
                    len(batch),
                    inserted,
                    metrics["events_duplicate_in_batch"],
                    metrics["prepare_seconds"],
                    metrics["write_seconds"],
                    batch_elapsed
                )

            # -------------------------------------------------
            # CHECKPOINT SOMENTE APÓS LEITURA COMPLETA
            # -------------------------------------------------

            self.duck_writer.update_checkpoint(
                self.capture_instance,
                to_lsn
            )

            self.duck_writer.commit()

            elapsed = time.perf_counter() - started_at

            rate = (
                events_read / elapsed
                if elapsed > 0 else 0
            )

            return {
                "status": "sucesso",
                "events_read": events_read,
                "events_inserted": events_inserted,
                "batches_read": batches_read,
                "prepare_seconds": round(prepare_total, 3),
                "write_seconds": round(write_total, 3),
                "elapsed_seconds": round(elapsed, 3),
                "events_per_second": round(rate, 2),
                "from_lsn": from_lsn.hex(),
                "to_lsn": to_lsn.hex()
            }

        except BaseException:

            # Inclui interrupções durante a leitura ou gravação.
            self.duck_writer.rollback()

            raise

    def close(self):

        self.duck_writer.close()
