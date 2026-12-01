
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


def create_process_samples_table(conn, inventory):
    """
    Cria a tabela larga de amostras.

    Uma linha representa um evento elegível do CDC.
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
        data_type = resolve_duckdb_type(info["types"])

        columns.append(
            f"{quote_identifier(tag_name)} {data_type}"
        )

    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS process_samples (
            {", ".join(columns)}
        )
    """)

    # Confirma que uma tabela preexistente possui o esquema esperado.
    existing_columns = {
        row[1]
        for row in conn.execute(
            "PRAGMA table_info('process_samples')"
        ).fetchall()
    }

    expected_columns = set(CONTROL_COLUMNS) | set(inventory)

    missing_columns = expected_columns - existing_columns

    if missing_columns:
        raise RuntimeError(
            "A tabela process_samples já existe, mas está "
            "incompleta ou possui esquema incompatível. "
            f"Colunas ausentes: {sorted(missing_columns)}. "
            "Não foram feitas alterações automáticas no esquema."
        )


def build_insert_sql(inventory):
    """
    Gera o INSERT a partir do catálogo de sinais.
    """

    all_columns = CONTROL_COLUMNS + list(inventory.keys())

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

        # Preserva o timestamp original como texto.
        "json_extract_string(e.payload, '$.E3TimeStamp')",

        # Converte para TIMESTAMP sem descartar a amostra.
        """
        TRY_CAST(
            json_extract_string(e.payload, '$.E3TimeStamp')
            AS TIMESTAMP
        )
        """,

        # Registra a qualidade temporal da amostra.
        """
        CASE
            WHEN TRY_CAST(
                json_extract_string(e.payload, '$.E3TimeStamp')
                AS TIMESTAMP
            ) IS NULL
            THEN 'INVALID_TIMESTAMP'
            ELSE 'VALID'
        END
        """
    ]

    for tag_name, info in inventory.items():
        data_type = resolve_duckdb_type(info["types"])

        json_path = '$."' + tag_name + '"'
        json_path_sql = quote_sql_string(json_path)

        if data_type == "VARCHAR":
            expression = (
                f"json_extract_string(e.payload, {json_path_sql})"
            )
        else:
            expression = (
                f"TRY_CAST("
                f"json_extract(e.payload, {json_path_sql}) "
                f"AS {data_type})"
            )

        select_expressions.append(expression)

    select_sql = ", ".join(select_expressions)

    return f"""
        INSERT INTO process_samples (
            {columns_sql}
        )
        SELECT
            {select_sql}
        FROM cdc_events e
        WHERE e.operation IN (2, 4)
        ON CONFLICT (event_key) DO NOTHING
    """


def process_samples():
    """
    Executa a transformação incremental CDC -> process_samples.
    """

    print("\n" + "=" * 60)
    print("PROCESSAMENTO DE AMOSTRAS")
    print("=" * 60)

    print(f"Banco: {DUCKDB_PATH}")

    conn = duckdb.connect(str(DUCKDB_PATH))

    transaction_started = False

    try:
        conn.execute("BEGIN TRANSACTION")
        transaction_started = True

        # 1. Descobre os 101 sinais e sincroniza o catálogo.
        inventory = sync_signal_mapping(conn)

        print(f"Tags identificadas: {len(inventory)}")

        # 2. Cria a tabela de amostras.
        create_process_samples_table(conn, inventory)

        # 3. Transforma os eventos elegíveis.
        insert_sql = build_insert_sql(inventory)

        conn.execute(insert_sql)

        # 4. Confirma a transação.
        conn.execute("COMMIT")
        transaction_started = False

        print("Transformação concluída.")

        # 5. Valida os dados já persistidos.
        report = validate_process_samples(conn, inventory)

        print_quality_report(report)

        return report

    except Exception:
        if transaction_started:
            conn.execute("ROLLBACK")

        raise

    finally:
        conn.close()


if __name__ == "__main__":
    process_samples()
