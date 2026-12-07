
"""
Orquestrador de estudos analíticos.

Fluxo:
1. Recupera a definição do estudo.
2. Identifica o período de dados disponível.
3. Cria o registro da execução.
4. Detecta intervalos para cada condição.
5. Gera cápsulas analíticas.
6. Calcula indicadores.
7. Consolida os resultados.
8. Finaliza a execução como SUCCESS ou FAILED.
"""

import json
import logging

from datetime import datetime
from uuid import uuid4

from analytics.schema import create_analytics_schema
from analytics.repository import get_study
from analytics.state_detection import detect_state_intervals
from analytics.capsules import create_capsules_from_intervals
from analytics.indicators import calculate_indicators
from analytics.agregations import aggregate_indicators


logger = logging.getLogger(__name__)


# ============================================================
# NORMALIZAÇÃO E UTILITÁRIOS
# ============================================================

def _normalize_timestamp(value, field_name):
    """
    Aceita datetime, string ISO ou None e retorna datetime.
    """

    if value is None:
        return None

    if isinstance(value, datetime):
        return value

    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.strip())
        except ValueError as exc:
            raise ValueError(
                f"{field_name} inválido: {value!r}. "
                "Utilize YYYY-MM-DD HH:MM:SS ou formato ISO."
            ) from exc

    raise TypeError(
        f"{field_name} deve ser datetime, string ISO ou None."
    )


def _decode_json(value, default=None):
    """
    Converte valores JSON retornados pelo DuckDB.
    """

    if value is None:
        return default

    if isinstance(value, (dict, list)):
        return value

    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return default

    return default


def _get_config_value(config, key, default=None):
    """
    Recupera uma configuração do estudo.
    """

    config = _decode_json(config, {})

    if not isinstance(config, dict):
        return default

    return config.get(key, default)


# ============================================================
# DEFINIÇÃO DO ESTUDO
# ============================================================

def _get_study(conn, study_id):
    """
    Recupera e valida a definição do estudo.
    """

    study = get_study(conn, study_id)

    if study is None:
        raise ValueError(
            f"Estudo não encontrado: {study_id}"
        )

    if hasattr(study, "to_dict"):
        study = study.to_dict()

    elif not isinstance(study, dict):
        raise TypeError(
            "O repositório retornou uma definição de estudo inválida."
        )

    if not study.get("active", True):
        raise ValueError(
            f"O estudo {study_id} está inativo."
        )

    return study


# ============================================================
# PERÍODO DOS DADOS DE ORIGEM
# ============================================================

def _get_source_period(
    conn,
    start_timestamp=None,
    end_timestamp=None,
    valid_only=True,
):
    """
    Identifica o período e a quantidade de amostras disponíveis.

    O filtro de qualidade só é aplicado quando valid_only=True.
    """

    conditions = [
        "sample_timestamp IS NOT NULL"
    ]

    params = []

    if valid_only:
        conditions.append("quality_status = ?")
        params.append("VALID")

    if start_timestamp is not None:
        conditions.append("sample_timestamp >= ?")
        params.append(start_timestamp)

    if end_timestamp is not None:
        conditions.append("sample_timestamp <= ?")
        params.append(end_timestamp)

    where_clause = " AND ".join(conditions)

    query = f"""
        SELECT
            MIN(sample_timestamp) AS source_start,
            MAX(sample_timestamp) AS source_end,
            COUNT(*) AS rows_processed
        FROM analytical_samples
        WHERE {where_clause}
    """

    row = conn.execute(
        query,
        params,
    ).fetchone()

    return {
        "source_start": row[0],
        "source_end": row[1],
        "rows_processed": int(row[2] or 0),
    }


# ============================================================
# CONTROLE DAS EXECUÇÕES
# ============================================================

def _create_run(
    conn,
    study_id,
    study_version,
    source_period,
):
    """
    Cria o registro inicial da execução.
    """

    run_id = str(uuid4())

    conn.execute(
        """
        INSERT INTO study_runs (
            run_id,
            study_id,
            study_version,
            started_at,
            finished_at,
            status,
            source_start,
            source_end,
            rows_processed,
            error_message
        )
        VALUES (
            ?, ?, ?, ?, NULL, ?, ?, ?, ?, NULL
        )
        """,
        [
            run_id,
            study_id,
            study_version,
            datetime.now(),
            "RUNNING",
            source_period["source_start"],
            source_period["source_end"],
            source_period["rows_processed"],
        ],
    )

    return run_id


def _finish_run(
    conn,
    run_id,
    status,
    error_message=None,
):
    """
    Finaliza uma execução.
    """

    conn.execute(
        """
        UPDATE study_runs
        SET
            finished_at = ?,
            status = ?,
            error_message = ?
        WHERE run_id = ?
        """,
        [
            datetime.now(),
            status,
            error_message,
            run_id,
        ],
    )


# ============================================================
# CONSULTAS AUXILIARES
# ============================================================

def _count_records(
    conn,
    table_name,
    run_id,
    extra_condition=None,
    extra_params=None,
):
    """
    Conta registros associados a uma execução.

    A lista de tabelas permitidas evita interpolação
    de identificadores arbitrários na consulta.
    """

    allowed_tables = {
        "condition_intervals",
        "capsules",
        "indicator_values",
        "study_results",
    }

    if table_name not in allowed_tables:
        raise ValueError(
            f"Tabela não permitida: {table_name}"
        )

    query = f"""
        SELECT COUNT(*)
        FROM {table_name}
        WHERE run_id = ?
    """

    params = [run_id]

    if extra_condition:
        query += f" AND ({extra_condition})"
        params.extend(extra_params or [])

    result = conn.execute(
        query,
        params,
    ).fetchone()

    return int(result[0] or 0)


# ============================================================
# EXECUÇÃO DO ESTUDO
# ============================================================

def run_study(
    conn,
    study_id,
    start_timestamp=None,
    end_timestamp=None,
    valid_only=True,
    persist=True,
):
    """
    Executa um estudo analítico completo.

    Parâmetros
    ----------
    conn:
        Conexão DuckDB aberta.

    study_id:
        Identificador do estudo cadastrado.

    start_timestamp:
        Data inicial. Aceita datetime, string ISO ou None.

    end_timestamp:
        Data final. Aceita datetime, string ISO ou None.

    valid_only:
        Quando True, utiliza somente amostras VALID.

    persist:
        Controla a persistência da agregação final.

    Retorno
    -------
    dict:
        Resumo da execução e resultados calculados.
    """

    run_id = None

    try:
        # ----------------------------------------------------
        # 1. NORMALIZAÇÃO DAS DATAS
        # ----------------------------------------------------

        start_timestamp = _normalize_timestamp(
            start_timestamp,
            "start_timestamp",
        )

        end_timestamp = _normalize_timestamp(
            end_timestamp,
            "end_timestamp",
        )

        if (
            start_timestamp is not None
            and end_timestamp is not None
            and start_timestamp > end_timestamp
        ):
            raise ValueError(
                "start_timestamp não pode ser posterior "
                "a end_timestamp."
            )

        # ----------------------------------------------------
        # 2. PREPARAÇÃO DO SCHEMA E ESTUDO
        # ----------------------------------------------------

        create_analytics_schema(conn)

        study = _get_study(
            conn,
            study_id,
        )

        condition_ids = study.get("condition_ids") or []
        indicator_ids = study.get("indicator_ids") or []

        config = _decode_json(
            study.get("config"),
            {},
        )

        study_version = study.get(
            "version",
            "1.0.0",
        )

        max_gap_seconds = float(
            _get_config_value(
                config,
                "max_gap_seconds",
                120.0,
            )
        )

        merge_gap_seconds = float(
            _get_config_value(
                config,
                "merge_gap_seconds",
                0.0,
            )
        )

        capsule_type = _get_config_value(
            config,
            "capsule_type",
            "CONDITION",
        )

        aggregation = _get_config_value(
            config,
            "aggregation",
            "mean",
        )

        group_by = _get_config_value(
            config,
            "group_by",
            ["indicator"],
        )

        # Normaliza o agrupamento para lista.
        if isinstance(group_by, str):
            group_by = [group_by]

        if not isinstance(group_by, list) or not group_by:
            group_by = ["indicator"]

        # ----------------------------------------------------
        # 3. IDENTIFICAÇÃO DO PERÍODO DE ORIGEM
        # ----------------------------------------------------

        source_period = _get_source_period(
            conn=conn,
            start_timestamp=start_timestamp,
            end_timestamp=end_timestamp,
            valid_only=valid_only,
        )

        if source_period["rows_processed"] == 0:
            raise ValueError(
                "Nenhuma amostra encontrada para o período informado."
            )

        logger.info(
            "Período de origem identificado: %s até %s | "
            "Amostras: %s",
            source_period["source_start"],
            source_period["source_end"],
            source_period["rows_processed"],
        )

        # ----------------------------------------------------
        # 4. CRIAÇÃO DA EXECUÇÃO
        # ----------------------------------------------------

        run_id = _create_run(
            conn=conn,
            study_id=study_id,
            study_version=study_version,
            source_period=source_period,
        )

        logger.info(
            "Iniciando estudo %s | run_id=%s",
            study_id,
            run_id,
        )

        # ----------------------------------------------------
        # 5. DETECÇÃO DOS INTERVALOS
        # ----------------------------------------------------

        condition_results = []

        for condition_id in condition_ids:

            logger.info(
                "Detectando intervalos: %s",
                condition_id,
            )

            detect_state_intervals(
                conn=conn,
                condition_id=condition_id,
                run_id=run_id,
                start_timestamp=start_timestamp,
                end_timestamp=end_timestamp,
                valid_only=valid_only,
                max_gap_seconds=max_gap_seconds,
            )

            interval_count = conn.execute(
                """
                SELECT COUNT(*)
                FROM condition_intervals
                WHERE run_id = ?
                  AND condition_id = ?
                """,
                [
                    run_id,
                    condition_id,
                ],
            ).fetchone()[0]

            condition_results.append(
                {
                    "condition_id": condition_id,
                    "intervals_created": int(interval_count),
                }
            )

        # ----------------------------------------------------
        # 6. CRIAÇÃO DAS CÁPSULAS
        # ----------------------------------------------------

        capsule_results = []

        for condition_id in condition_ids:

            logger.info(
                "Criando cápsulas para condição: %s",
                condition_id,
            )

            create_capsules_from_intervals(
                conn=conn,
                run_id=run_id,
                study_id=study_id,
                condition_id=condition_id,
                capsule_type=capsule_type,
                merge_gap_seconds=merge_gap_seconds,
            )

            capsule_count = conn.execute(
                """
                SELECT COUNT(*)
                FROM capsules
                WHERE run_id = ?
                AND study_id = ?
                AND json_extract_string(
                    metadata,
                    '$.anchor_condition_id'
                ) = ?
                """,
                [
                    run_id,
                    study_id,
                    condition_id,
                ],
            ).fetchone()[0]

            capsule_results.append(
                {
                    "condition_id": condition_id,
                    "capsules_created": int(capsule_count),
                }
            )

        # ----------------------------------------------------
        # 7. CÁLCULO DOS INDICADORES
        # ----------------------------------------------------

        indicator_results = {
            "indicators_requested": 0,
            "capsules_found": 0,
            "results_calculated": 0,
            "results_inserted": 0,
            "results_already_existing": 0,
            "results": [],
        }

        if indicator_ids:

            logger.info(
                "Calculando indicadores do estudo %s",
                study_id,
            )

            indicator_results = calculate_indicators(
                conn=conn,
                run_id=run_id,
                study_id=study_id,
                indicator_ids=indicator_ids,
                valid_only=valid_only,
            )

        # ----------------------------------------------------
        # 8. AGREGAÇÃO DOS RESULTADOS
        # ----------------------------------------------------

        aggregation_results = None

        if indicator_ids:

            logger.info(
                "Consolidando resultados do estudo %s",
                study_id,
            )

            aggregation_results = aggregate_indicators(
                conn=conn,
                study_id=study_id,
                aggregation=aggregation,
                group_by=group_by,
                indicator_ids=indicator_ids,
                run_id=run_id,
                start_timestamp=start_timestamp,
                end_timestamp=end_timestamp,
                persist=persist,
            )

        # ----------------------------------------------------
        # 9. CONTAGEM FINAL
        # ----------------------------------------------------

        total_intervals = _count_records(
            conn,
            "condition_intervals",
            run_id,
        )

        total_capsules = _count_records(
            conn,
            "capsules",
            run_id,
        )

        total_indicator_values = _count_records(
            conn,
            "indicator_values",
            run_id,
        )

        total_study_results = _count_records(
            conn,
            "study_results",
            run_id,
        )

        # ----------------------------------------------------
        # 10. FINALIZAÇÃO
        # ----------------------------------------------------

        _finish_run(
            conn=conn,
            run_id=run_id,
            status="SUCCESS",
        )

        logger.info(
            "Estudo %s finalizado com sucesso. "
            "Intervalos=%s | Cápsulas=%s | Indicadores=%s",
            study_id,
            total_intervals,
            total_capsules,
            total_indicator_values,
        )

        return {
            "run_id": run_id,
            "study_id": study_id,
            "study_version": study_version,
            "status": "SUCCESS",
            "source_period": source_period,
            "conditions": condition_results,
            "capsules": capsule_results,
            "indicators": indicator_results,
            "aggregation": aggregation_results,
            "summary": {
                "rows_processed": source_period["rows_processed"],
                "conditions_processed": len(condition_ids),
                "intervals_created": total_intervals,
                "capsules_created": total_capsules,
                "indicator_values_created": total_indicator_values,
                "study_results_created": total_study_results,
            },
        }

    except Exception as exc:

        logger.exception(
            "Erro durante execução do estudo %s",
            study_id,
        )

        if run_id is not None:
            try:
                _finish_run(
                    conn=conn,
                    run_id=run_id,
                    status="FAILED",
                    error_message=str(exc)[:4000],
                )

            except Exception:
                logger.exception(
                    "Não foi possível atualizar o status "
                    "da execução %s",
                    run_id,
                )

        raise
