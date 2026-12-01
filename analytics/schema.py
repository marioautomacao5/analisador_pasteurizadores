
def create_analytics_schema(conn):
    """
    Cria as tabelas do motor analítico no DuckDB.

    Não altera cdc_events, process_samples ou signal_mapping.
    """

    statements = [

        # --------------------------------------------------
        # DEFINIÇÕES
        # --------------------------------------------------

        """
        CREATE TABLE IF NOT EXISTS condition_definitions (
            condition_id VARCHAR PRIMARY KEY,
            name VARCHAR NOT NULL,
            description VARCHAR,
            expression JSON NOT NULL,
            active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,

        """
        CREATE TABLE IF NOT EXISTS formula_definitions (
            formula_id VARCHAR PRIMARY KEY,
            name VARCHAR NOT NULL,
            description VARCHAR,
            expression JSON NOT NULL,
            unit VARCHAR,
            active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,

        """
        CREATE TABLE IF NOT EXISTS indicator_definitions (
            indicator_id VARCHAR PRIMARY KEY,
            name VARCHAR NOT NULL,
            formula_id VARCHAR NOT NULL,
            aggregation VARCHAR NOT NULL,
            description VARCHAR,
            unit VARCHAR,
            active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,

        """
        CREATE TABLE IF NOT EXISTS study_definitions (
            study_id VARCHAR PRIMARY KEY,
            name VARCHAR NOT NULL,
            version VARCHAR NOT NULL,
            description VARCHAR,
            condition_ids JSON NOT NULL,
            formula_ids JSON NOT NULL,
            indicator_ids JSON NOT NULL,
            config JSON NOT NULL,
            active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,

        # --------------------------------------------------
        # EXECUÇÕES
        # --------------------------------------------------

        """
        CREATE TABLE IF NOT EXISTS study_runs (
            run_id VARCHAR PRIMARY KEY,
            study_id VARCHAR NOT NULL,
            study_version VARCHAR NOT NULL,
            started_at TIMESTAMP NOT NULL,
            finished_at TIMESTAMP,
            status VARCHAR NOT NULL,
            source_start TIMESTAMP,
            source_end TIMESTAMP,
            rows_processed BIGINT DEFAULT 0,
            error_message VARCHAR
        )
        """,

        # --------------------------------------------------
        # RESULTADOS ANALÍTICOS
        # --------------------------------------------------

        """
        CREATE TABLE IF NOT EXISTS condition_intervals (
            interval_id VARCHAR PRIMARY KEY,
            run_id VARCHAR NOT NULL,
            condition_id VARCHAR NOT NULL,
            start_timestamp TIMESTAMP NOT NULL,
            end_timestamp TIMESTAMP,
            duration_seconds DOUBLE,
            metadata JSON
        )
        """,

        """
        CREATE TABLE IF NOT EXISTS capsules (
            capsule_id VARCHAR PRIMARY KEY,
            run_id VARCHAR NOT NULL,
            study_id VARCHAR NOT NULL,
            capsule_type VARCHAR NOT NULL,
            start_timestamp TIMESTAMP NOT NULL,
            end_timestamp TIMESTAMP,
            metadata JSON
        )
        """,

        """
        CREATE TABLE IF NOT EXISTS indicator_values (
            result_id VARCHAR PRIMARY KEY,
            run_id VARCHAR NOT NULL,
            indicator_id VARCHAR NOT NULL,
            capsule_id VARCHAR,
            start_timestamp TIMESTAMP,
            end_timestamp TIMESTAMP,
            value DOUBLE,
            sample_count BIGINT,
            metadata JSON
        )
        """,

        """
        CREATE TABLE IF NOT EXISTS study_results (
            result_id VARCHAR PRIMARY KEY,
            run_id VARCHAR NOT NULL,
            study_id VARCHAR NOT NULL,
            result_type VARCHAR NOT NULL,
            result_key VARCHAR,
            result_value JSON,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,
    ]

    for statement in statements:
        conn.execute(statement)
