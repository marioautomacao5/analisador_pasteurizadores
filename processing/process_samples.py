import duckdb

from config.settings import DUCKDB_PATH

from processing.signal_mapping import (
    sync_signal_mapping,
    resolve_duckdb_type
)

from processing.data_quality import (
    validate_process_samples,
    print_quality_report
)


BATCH_SIZE = 1000

CONTROL_COLUMNS = [
    "event_key",
    "source_start_lsn",
    "source_seqval",
    "source_operation",
    "received_at",
    "source_timestamp",
    "sample_timestamp",
    "quality_status"
]


def quote_identifier(name):
    return '"' + name.replace('"', '""') + '"'


def quote_sql_string(value):
    return "'" + value.replace("'", "''") + "'"


def build_json_expression(tag_name, data_type, alias="e"):
    json_path = '$."' + tag_name + '"'
    json_path_sql = quote_sql_string(json_path)

    if data_type == "VARCHAR":
        return (
            f"json_extract_string("
            f"{alias}.payload, {json_path_sql})"
        )

    return (
        f"TRY_CAST("
        f"json_extract_string("
        f"{alias}.payload, {json_path_sql}) "
        f"AS {data_type})"
    )


def create_process_samples_table(conn, inventory):
    """
    Cria a tabela ou adiciona somente sinais operacionais ausentes.
    """

    columns = [
        "event_key VARCHAR PRIMARY KEY",
        "source_start_lsn BLOB",
        "source_seqval BLOB",
        "source_operation UTINYINT",
        "received_at TIMESTAMP",
        "source_timestamp VARCHAR",
        "sample_timestamp TIMESTAMP",
        "quality_status VARCHAR",
        "processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP"
    ]

    for tag_name, info in inventory.items():
        if tag_name.endswith("_Quality"):
            continue

        data_type = resolve_duckdb_type(info["types"])

        columns.append(
            f"{quote_identifier(tag_name)} {data_type}"
        )

    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS process_samples (
            {", ".join(columns)}
        )
    """)

    existing_columns = {
        row[1]
        for row in conn.execute(
            "PRAGMA table_info('process_samples')"
        ).fetchall()
    }

    missing_control = set(CONTROL_COLUMNS) - existing_columns

    if missing_control:
        raise RuntimeError(
            "Colunas de controle ausentes em process_samples: "
            f"{sorted(missing_control)}"
        )

    added_columns = []

    for tag_name, info in inventory.items():

        if tag_name.endswith("_Quality"):
            continue

        if tag_name in existing_columns:
            continue

        data_type = resolve_duckdb_type(info["types"])

        conn.execute(f"""
            ALTER TABLE process_samples
            ADD COLUMN {quote_identifier(tag_name)} {data_type}
        """)

        added_columns.append(tag_name)

    # Proteção adicional: não manter colunas de qualidade.
    quality_columns = [
        name
        for name in existing_columns
        if name.endswith("_Quality")
    ]

    for name in quality_columns:
        conn.execute(f"""
            ALTER TABLE process_samples
            DROP COLUMN {quote_identifier(name)}
        """)

    return added_columns


def build_insert_sql(inventory):
    """
    Gera o INSERT somente com os sinais operacionais.
    """

    operational_tags = [
        tag_name
        for tag_name in inventory
        if not tag_name.endswith("_Quality")
    ]

    all_columns = CONTROL_COLUMNS + operational_tags

    columns_sql = ", ".join(
        quote_identifier(column)
        for column in all_columns
    )

    select_expressions = [
        "e.event_key",
        "e.start_lsn",
        "e.seqval",
        "e.operation",
        "e.received_at",

        """
        json_extract_string(
            e.payload,
            '$.E3TimeStamp'
        )
        """,

        """
        TRY_CAST(
            json_extract_string(
                e.payload,
                '$.E3TimeStamp'
            ) AS TIMESTAMP
        )
        """,

        """
        CASE
            WHEN TRY_CAST(
                json_extract_string(
                    e.payload,
                    '$.E3TimeStamp'
                ) AS TIMESTAMP
            ) IS NULL
            THEN 'INVALID_TIMESTAMP'
            ELSE 'VALID'
        END
        """
    ]

    for tag_name in operational_tags:
        data_type = resolve_duckdb_type(
            inventory[tag_name]["types"]
        )

        select_expressions.append(
            build_json_expression(tag_name, data_type)
        )

    select_sql = ", ".join(select_expressions)

    return f"""
        INSERT INTO process_samples (
            {columns_sql}
        )
        SELECT
            {select_sql}
        FROM cdc_events e
        INNER JOIN batch_event_keys b
            ON b.event_key = e.event_key
        WHERE e.operation IN (2, 4)
        ON CONFLICT (event_key) DO NOTHING
    """


def create_pending_batches(conn):
    """
    Materializa somente as chaves ainda não processadas.
    A tabela temporária desaparece ao fechar a conexão.
    """

    conn.execute("""
        CREATE TEMP TABLE pending_event_keys AS
        SELECT
            e.event_key,
            ROW_NUMBER() OVER (
                ORDER BY
                    e.received_at,
                    e.start_lsn,
                    e.seqval
            ) AS sequence_number
        FROM cdc_events e
        WHERE e.operation IN (2, 4)
          AND NOT EXISTS (
              SELECT 1
              FROM process_samples p
              WHERE p.event_key = e.event_key
          )
    """)

    conn.execute("""
        CREATE TEMP TABLE batch_event_keys (
            event_key VARCHAR PRIMARY KEY
        )
    """)

    return conn.execute("""
        SELECT COUNT(*)
        FROM pending_event_keys
    """).fetchone()[0]


def process_pending_batches(conn, inventory):
    """
    Insere eventos em lotes independentes.
    Cada lote tem sua própria transação.
    """

    pending_count = create_pending_batches(conn)

    print(f"Eventos pendentes: {pending_count:,}")

    if pending_count == 0:
        print("Nenhum evento pendente.")
        return 0

    insert_sql = build_insert_sql(inventory)

    last_sequence = 0
    total_inserted = 0
    batch_number = 0

    while True:

        rows = conn.execute("""
            SELECT sequence_number, event_key
            FROM pending_event_keys
            WHERE sequence_number > ?
            ORDER BY sequence_number
            LIMIT ?
        """, [last_sequence, BATCH_SIZE]).fetchall()

        if not rows:
            break

        batch_number += 1
        last_sequence = rows[-1][0]

        try:
            conn.execute("BEGIN TRANSACTION")

            conn.execute("DELETE FROM batch_event_keys")

            conn.executemany("""
                INSERT INTO batch_event_keys (event_key)
                VALUES (?)
            """, [(row[1],) for row in rows])

            conn.execute(insert_sql)

            inserted = conn.execute("""
                SELECT COUNT(*)
                FROM process_samples p
                INNER JOIN batch_event_keys b
                    ON b.event_key = p.event_key
            """).fetchone()[0]

            conn.execute("COMMIT")

            total_inserted += inserted

            print(
                f"Lote {batch_number}: "
                f"{inserted} registros confirmados | "
                f"Total: {total_inserted:,}/{pending_count:,}"
            )

        except Exception:
            conn.execute("ROLLBACK")
            raise

    return total_inserted


def process_samples():
    print("\n" + "=" * 65)
    print("PROCESSAMENTO DE AMOSTRAS")
    print("=" * 65)

    print(f"Banco: {DUCKDB_PATH}")
    print(f"Tamanho do lote: {BATCH_SIZE}")

    conn = duckdb.connect(str(DUCKDB_PATH))

    try:
        # 1. Descobre somente os sinais operacionais.
        inventory = sync_signal_mapping(conn)

        print(f"Sinais operacionais identificados: {len(inventory)}")

        # 2. Cria a tabela e adiciona os sinais ausentes.
        conn.execute("BEGIN TRANSACTION")

        try:
            added_columns = create_process_samples_table(
                conn,
                inventory
            )

            conn.execute("COMMIT")

        except Exception:
            conn.execute("ROLLBACK")
            raise

        print(f"Novas colunas adicionadas: {added_columns}")

        # 3. Recupera eventos pendentes em lotes.
        total_inserted = process_pending_batches(
            conn,
            inventory
        )

        print("\nTransformação dos eventos concluída.")
        print(f"Novos registros inseridos: {total_inserted:,}")

        # 4. Valida a camada persistida.
        report = validate_process_samples(
            conn,
            inventory
        )

        print_quality_report(report)

        return report

    finally:
        conn.close()


if __name__ == "__main__":
    process_samples()