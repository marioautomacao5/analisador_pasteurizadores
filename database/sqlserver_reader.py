
import re
import pyodbc

from config import settings


class SQLServerCDCReader:

    def __init__(self):

        self.capture_instance = settings.CDC_CAPTURE_INSTANCE

        if not re.fullmatch(
            r"[A-Za-z0-9_]+",
            self.capture_instance
        ):
            raise ValueError("Capture instance inválida.")

        self.function_name = (
            "cdc.fn_cdc_get_all_changes_"
            + self.capture_instance
        )

    def connect(self):

        connection = pyodbc.connect(
            settings.get_sqlserver_connection_string(),
            timeout=settings.SQL_TIMEOUT,
            autocommit=True
        )

        connection.timeout = settings.SQL_TIMEOUT

        return connection

    def get_lsn_bounds(self):

        connection = self.connect()

        try:
            cursor = connection.cursor()

            cursor.execute("""
                SELECT
                    sys.fn_cdc_get_min_lsn(?) AS min_lsn,
                    sys.fn_cdc_get_max_lsn() AS max_lsn;
            """, self.capture_instance)

            row = cursor.fetchone()

            if row is None:
                raise RuntimeError(
                    "Não foi possível consultar os limites CDC."
                )

            return {
                "min_lsn": bytes(row.min_lsn)
                if row.min_lsn is not None else None,

                "max_lsn": bytes(row.max_lsn)
                if row.max_lsn is not None else None
            }

        finally:
            connection.close()

    def increment_lsn(self, lsn):

        connection = self.connect()

        try:
            cursor = connection.cursor()

            cursor.execute("""
                SELECT sys.fn_cdc_increment_lsn(?);
            """, bytes(lsn))

            row = cursor.fetchone()

            if row is None or row[0] is None:
                raise RuntimeError(
                    "Não foi possível incrementar o LSN."
                )

            return bytes(row[0])

        finally:
            connection.close()

    def iter_batches(self, from_lsn, to_lsn):

        connection = self.connect()
        cursor = None

        try:
            cursor = connection.cursor()

            query = f"""
                SELECT *
                FROM {self.function_name}(
                    ?, ?, 'all'
                )
                ORDER BY
                    __$start_lsn,
                    __$seqval,
                    __$operation;
            """

            cursor.execute(
                query,
                bytes(from_lsn),
                bytes(to_lsn)
            )

            columns = [
                column[0]
                for column in cursor.description
            ]

            while True:

                rows = cursor.fetchmany(
                    settings.BATCH_SIZE
                )

                if not rows:
                    break

                batch = [
                    dict(zip(columns, row))
                    for row in rows
                ]

                yield batch

        finally:
            if cursor is not None:
                cursor.close()

            connection.close()
