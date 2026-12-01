
from config import settings

from database.sqlserver_reader import SQLServerCDCReader
from database.duckdb_writer import DuckDBWriter
from acquisition.checkpoint import CheckpointManager


class IncrementalReader:

    def __init__(self):

        self.sql_reader = SQLServerCDCReader()
        self.duck_writer = DuckDBWriter()

        self.capture_instance = (
            settings.CDC_CAPTURE_INSTANCE
        )

        self.duck_writer.initialize()

    def acquire_once(self):

        bounds = self.sql_reader.get_lsn_bounds()

        min_lsn = bounds["min_lsn"]
        max_lsn = bounds["max_lsn"]

        last_checkpoint = (
            self.duck_writer.get_checkpoint(
                self.capture_instance
            )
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
                    last_checkpoint.hex()
                    if last_checkpoint else None
                )
            }

        from_lsn, to_lsn = interval

        events_read = 0

        self.duck_writer.begin_transaction()

        try:

            for batch in self.sql_reader.iter_batches(
                from_lsn,
                to_lsn
            ):

                self.duck_writer.insert_events(batch)

                events_read += len(batch)

            self.duck_writer.update_checkpoint(
                self.capture_instance,
                to_lsn
            )

            self.duck_writer.commit()

        except Exception:

            self.duck_writer.rollback()
            raise

        return {
            "status": "sucesso",
            "events_read": events_read,
            "from_lsn": from_lsn.hex(),
            "to_lsn": to_lsn.hex()
        }

    def close(self):
        self.duck_writer.close()
