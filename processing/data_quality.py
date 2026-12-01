
from processing.signal_mapping import resolve_duckdb_type


def quote_identifier(name):
    return '"' + name.replace('"', '""') + '"'


def quote_sql_string(value):
    return "'" + value.replace("'", "''") + "'"


def validate_process_samples(conn, inventory):
    """
    Valida a integridade da camada process_samples.
    """

    source_count = conn.execute("""
        SELECT COUNT(*)
        FROM cdc_events
        WHERE operation IN (2, 4)
    """).fetchone()[0]

    sample_count = conn.execute("""
        SELECT COUNT(*)
        FROM process_samples
    """).fetchone()[0]

    invalid_timestamps = conn.execute("""
        SELECT COUNT(*)
        FROM process_samples
        WHERE sample_timestamp IS NULL
    """).fetchone()[0]

    duplicate_events = conn.execute("""
        SELECT COUNT(*)
        FROM (
            SELECT event_key
            FROM process_samples
            GROUP BY event_key
            HAVING COUNT(*) > 1
        ) d
    """).fetchone()[0]

    missing_events = conn.execute("""
        SELECT COUNT(*)
        FROM cdc_events e
        LEFT JOIN process_samples p
            ON p.event_key = e.event_key
        WHERE e.operation IN (2, 4)
          AND p.event_key IS NULL
    """).fetchone()[0]

    # Verifica se algum valor não nulo no JSON virou NULL
    # durante a conversão para o tipo da coluna.
    conversion_checks = []

    for tag_name, info in inventory.items():
        resolve_duckdb_type(info["types"])

        column = quote_identifier(tag_name)
        json_path = '$."' + tag_name + '"'
        json_path_sql = quote_sql_string(json_path)

        conversion_checks.append(f"""
            SUM(
                CASE
                    WHEN json_type(
                        json_extract(e.payload, {json_path_sql})
                    ) IS NOT NULL
                    AND json_type(
                        json_extract(e.payload, {json_path_sql})
                    ) <> 'NULL'
                    AND p.{column} IS NULL
                    THEN 1
                    ELSE 0
                END
            )
        """)

    conversion_sql = " + ".join(conversion_checks)

    conversion_errors = conn.execute(f"""
        SELECT COALESCE({conversion_sql}, 0)
        FROM cdc_events e
        INNER JOIN process_samples p
            ON p.event_key = e.event_key
        WHERE e.operation IN (2, 4)
    """).fetchone()[0]

    catalog_count = conn.execute("""
        SELECT COUNT(*)
        FROM signal_mapping
    """).fetchone()[0]

    return {
        "source_events": source_count,
        "processed_samples": sample_count,
        "catalog_tags": catalog_count,
        "invalid_timestamps": invalid_timestamps,
        "duplicate_events": duplicate_events,
        "missing_events": missing_events,
        "signal_conversion_errors": conversion_errors,
        "counts_match": source_count == sample_count,
        "validation_passed": (
            source_count == sample_count
            and invalid_timestamps == 0
            and duplicate_events == 0
            and missing_events == 0
            and conversion_errors == 0
            and catalog_count == len(inventory)
        )
    }


def print_quality_report(report):
    print("\n" + "=" * 60)
    print("VALIDACAO DA CAMADA PROCESS_SAMPLES")
    print("=" * 60)

    for key, value in report.items():
        print(f"{key}: {value}")

    print("=" * 60)

    if report["validation_passed"]:
        print("RESULTADO: VALIDACAO APROVADA")
    else:
        print("RESULTADO: EXISTEM PENDENCIAS DE VALIDACAO")
