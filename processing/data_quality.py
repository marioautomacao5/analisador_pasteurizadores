from processing.signal_mapping import resolve_duckdb_type


def quote_identifier(name):
    return '"' + name.replace('"', '""') + '"'


def quote_sql_string(value):
    return "'" + value.replace("'", "''") + "'"


def validate_process_samples(conn, inventory):
    """
    Valida a integridade da camada process_samples.
    Considera somente sinais operacionais.
    """

    operational_inventory = {
        name: info
        for name, info in inventory.items()
        if not name.endswith("_Quality")
    }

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

    conversion_checks = []

    for tag_name, info in operational_inventory.items():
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

    if conversion_checks:
        conversion_sql = " + ".join(conversion_checks)

        conversion_errors = conn.execute(f"""
            SELECT COALESCE({conversion_sql}, 0)
            FROM cdc_events e
            INNER JOIN process_samples p
                ON p.event_key = e.event_key
            WHERE e.operation IN (2, 4)
        """).fetchone()[0] or 0
    else:
        conversion_errors = 0

    catalog_count = conn.execute("""
        SELECT COUNT(*)
        FROM signal_mapping
    """).fetchone()[0]

    quality_columns = [
        row[1]
        for row in conn.execute(
            "PRAGMA table_info('process_samples')"
        ).fetchall()
        if row[1].endswith("_Quality")
    ]

    quality_catalog_count = conn.execute("""
        SELECT COUNT(*)
        FROM signal_mapping
        WHERE right(tag_name, 8) = '_Quality'
    """).fetchone()[0]

    return {
        "source_events": source_count,
        "processed_samples": sample_count,
        "catalog_tags": catalog_count,
        "operational_tags": len(operational_inventory),
        "invalid_timestamps": invalid_timestamps,
        "duplicate_events": duplicate_events,
        "missing_events": missing_events,
        "signal_conversion_errors": conversion_errors,
        "quality_columns_remaining": len(quality_columns),
        "quality_catalog_entries_remaining": quality_catalog_count,
        "counts_match": source_count == sample_count,
        "validation_passed": (
            source_count == sample_count
            and invalid_timestamps == 0
            and duplicate_events == 0
            and missing_events == 0
            and conversion_errors == 0
            and catalog_count == len(operational_inventory)
            and len(quality_columns) == 0
            and quality_catalog_count == 0
        )
    }


def print_quality_report(report):
    print("\n" + "=" * 65)
    print("VALIDACAO DA CAMADA PROCESS_SAMPLES")
    print("=" * 65)

    for key, value in report.items():
        print(f"{key}: {value}")

    print("=" * 65)

    if report["validation_passed"]:
        print("RESULTADO: VALIDACAO APROVADA")
    else:
        print("RESULTADO: EXISTEM PENDENCIAS DE VALIDACAO")