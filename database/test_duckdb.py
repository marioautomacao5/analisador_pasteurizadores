
from datetime import datetime

from database.duckdb_writer import DuckDBWriter


def main():
    db = DuckDBWriter()

    try:
        db.initialize()

        # Evento sintético: não altera o SQL Server.
        start_lsn = bytes.fromhex("0000062a0003902700a3")
        seqval = bytes.fromhex("0000062a000390270002")

        event = {
            "__$start_lsn": start_lsn,
            "__$seqval": seqval,
            "__$operation": 2,
            "__$update_mask": None,
            "E3TimeStamp": datetime(2026, 11, 30, 17, 8, 15),
            "STEP_NO_UHT": 0,
            "TT01": 25.5
        }

        checkpoint_lsn = start_lsn

        db.save_batch(
            events=[event],
            capture_instance="dbo_PZ_PET",
            checkpoint_lsn=checkpoint_lsn
        )

        print("\nSTATUS APÓS GRAVAÇÃO")
        print(db.get_status())

        print("\nCHECKPOINT GRAVADO")
        checkpoint = db.get_checkpoint("dbo_PZ_PET")
        print(checkpoint.hex() if checkpoint else None)

        print("\nTESTE DE RECUPERAÇÃO")
        print(
            "Evento persistido:",
            db.connect().execute(
                "SELECT COUNT(*) FROM cdc_events"
            ).fetchone()[0]
        )

    finally:
        db.close()


if __name__ == "__main__":
    main()
