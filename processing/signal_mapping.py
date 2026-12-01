
from datetime import datetime, timezone


def create_signal_mapping_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS signal_mapping (
            tag_name VARCHAR PRIMARY KEY,
            data_type VARCHAR NOT NULL,
            source_json_types VARCHAR NOT NULL,
            description VARCHAR,
            unit VARCHAR,
            process_area VARCHAR,
            signal_function VARCHAR,
            engineering_min DOUBLE,
            engineering_max DOUBLE,
            is_analytical BOOLEAN DEFAULT TRUE,
            validation_status VARCHAR DEFAULT 'PENDING',
            source VARCHAR,
            updated_at TIMESTAMP
        )
    """)


def discover_signal_types(conn):
    """
    Descobre os campos e tipos JSON dos eventos elegíveis.
    """

    rows = conn.execute("""
        SELECT
            j.key AS tag_name,
            j.type AS json_type,
            COUNT(*) AS occurrences
        FROM cdc_events e,
             json_each(e.payload) j
        WHERE e.operation IN (2, 4)
        GROUP BY j.key, j.type
        ORDER BY j.key, j.type
    """).fetchall()

    inventory = {}

    for tag_name, json_type, occurrences in rows:
        inventory.setdefault(tag_name, {
            "types": set(),
            "occurrences": 0
        })

        inventory[tag_name]["types"].add(json_type)
        inventory[tag_name]["occurrences"] += occurrences

    return inventory


def resolve_duckdb_type(json_types):
    """
    Resolve os tipos JSON para tipos DuckDB.
    """

    types = set(json_types)
    types.discard("NULL")

    if not types:
        raise ValueError("Campo sem tipo JSON identificável.")

    if types == {"VARCHAR"}:
        return "VARCHAR"

    if types == {"DOUBLE"}:
        return "DOUBLE"

    if types == {"BIGINT"}:
        return "BIGINT"

    if types == {"UBIGINT"}:
        return "UBIGINT"

    if types == {"BIGINT", "UBIGINT"}:
        return "HUGEINT"

    if types == {"BOOLEAN"}:
        return "BOOLEAN"

    raise ValueError(
        f"Combinação de tipos não tratada: {sorted(types)}"
    )


def sync_signal_mapping(conn):
    """
    Sincroniza o inventário dos sinais.

    Metadados preenchidos manualmente não são sobrescritos.
    """

    create_signal_mapping_table(conn)

    inventory = discover_signal_types(conn)

    if not inventory:
        raise RuntimeError(
            "Nenhum sinal encontrado em cdc_events."
        )

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    records = []

    for tag_name, info in inventory.items():
        json_types = sorted(info["types"])
        data_type = resolve_duckdb_type(json_types)

        records.append((
            tag_name,
            data_type,
            ",".join(json_types),
            now
        ))

    conn.executemany("""
        INSERT INTO signal_mapping (
            tag_name,
            data_type,
            source_json_types,
            updated_at
        )
        VALUES (?, ?, ?, ?)
        ON CONFLICT (tag_name) DO NOTHING
    """, records)

    # Atualiza somente os campos gerados automaticamente.
    conn.executemany("""
        UPDATE signal_mapping
        SET
            data_type = ?,
            source_json_types = ?,
            updated_at = ?
        WHERE tag_name = ?
    """, [
        (data_type, json_types, updated_at, tag_name)
        for tag_name, data_type, json_types, updated_at in records
    ])

    return inventory
