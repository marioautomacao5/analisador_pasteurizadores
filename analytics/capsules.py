
import hashlib
import json
from datetime import datetime

import duckdb


def _generate_capsule_id(
    run_id: str,
    study_id: str,
    capsule_type: str,
    first_interval_id: str,
    last_interval_id: str,
) -> str:
    """
    Gera um identificador determinístico para a capsule.
    """

    raw = (
        f"{run_id}|{study_id}|{capsule_type}|"
        f"{first_interval_id}|{last_interval_id}"
    )

    return hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()


def _group_intervals(
    intervals: list[dict],
    merge_gap_seconds: float,
) -> list[list[dict]]:
    """
    Agrupa intervalos temporalmente próximos.

    Intervalos sobrepostos ou separados por uma distância
    menor ou igual a merge_gap_seconds pertencem ao mesmo grupo.
    """

    if not intervals:
        return []

    groups = []
    current_group = [intervals[0]]

    current_end = intervals[0]["end_timestamp"]

    for interval in intervals[1:]:

        gap_seconds = (
            interval["start_timestamp"] - current_end
        ).total_seconds()

        if gap_seconds <= merge_gap_seconds:
            current_group.append(interval)

            if interval["end_timestamp"] > current_end:
                current_end = interval["end_timestamp"]

        else:
            groups.append(current_group)
            current_group = [interval]
            current_end = interval["end_timestamp"]

    groups.append(current_group)

    return groups


def create_capsules_from_intervals(
    conn: duckdb.DuckDBPyConnection,
    run_id: str,
    study_id: str,
    condition_id: str,
    capsule_type: str,
    merge_gap_seconds: float = 0,
) -> dict:
    """
    Cria capsules a partir dos intervalos de uma condição.

    Parâmetros:
        conn:
            Conexão DuckDB.

        run_id:
            Identificador da execução analítica.

        study_id:
            Identificador do estudo.

        condition_id:
            Condição que define os intervalos de referência.

        capsule_type:
            Classificação da capsule.
            Exemplos: PRODUCTION_CYCLE, CIP_CYCLE, BATCH.

        merge_gap_seconds:
            Distância máxima entre intervalos para agrupamento.
            Zero agrupa apenas intervalos sobrepostos ou adjacentes.

    Retorno:
        Resumo da criação e lista de capsules.
    """

    # 1. Validações
    required_fields = {
        "run_id": run_id,
        "study_id": study_id,
        "condition_id": condition_id,
        "capsule_type": capsule_type,
    }

    for field, value in required_fields.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} precisa ser informado.")

    if (
        isinstance(merge_gap_seconds, bool)
        or not isinstance(merge_gap_seconds, (int, float))
        or merge_gap_seconds < 0
    ):
        raise ValueError(
            "merge_gap_seconds precisa ser numérico e >= 0."
        )

    # 2. Verifica se o estudo existe
    study = conn.execute("""
        SELECT study_id, active
        FROM study_definitions
        WHERE study_id = ?
    """, [study_id]).fetchone()

    if study is None:
        raise ValueError(
            f"Estudo '{study_id}' não encontrado."
        )

    if not study[1]:
        raise ValueError(
            f"Estudo '{study_id}' está inativo."
        )

    # 3. Recupera os intervalos da condição
    rows = conn.execute("""
        SELECT
            interval_id,
            start_timestamp,
            end_timestamp,
            duration_seconds,
            metadata

        FROM condition_intervals

        WHERE run_id = ?
          AND condition_id = ?

        ORDER BY start_timestamp, end_timestamp, interval_id
    """, [
        run_id,
        condition_id,
    ]).fetchall()

    intervals = []

    for row in rows:

        interval_id = row[0]
        start = row[1]
        end = row[2]

        if start is None or end is None:
            continue

        if end < start:
            raise ValueError(
                f"Intervalo '{interval_id}' possui datas inválidas."
            )

        intervals.append({
            "interval_id": interval_id,
            "start_timestamp": start,
            "end_timestamp": end,
            "duration_seconds": row[3],
            "metadata": row[4],
        })

    if not intervals:
        return {
            "run_id": run_id,
            "study_id": study_id,
            "condition_id": condition_id,
            "capsules_detected": 0,
            "capsules_inserted": 0,
            "capsules_already_existing": 0,
            "capsules": [],
        }

    # 4. Agrupa os intervalos
    groups = _group_intervals(
        intervals=intervals,
        merge_gap_seconds=float(merge_gap_seconds),
    )

    capsules = []

    for group in groups:

        first = group[0]
        last = group[-1]

        capsule_start = min(
            item["start_timestamp"] for item in group
        )

        capsule_end = max(
            item["end_timestamp"] for item in group
        )

        source_interval_ids = [
            item["interval_id"] for item in group
        ]

        capsule_id = _generate_capsule_id(
            run_id=run_id,
            study_id=study_id,
            capsule_type=capsule_type,
            first_interval_id=first["interval_id"],
            last_interval_id=last["interval_id"],
        )

        metadata = {
            "anchor_condition_id": condition_id,
            "source_interval_ids": source_interval_ids,
            "interval_count": len(group),
            "merge_gap_seconds": float(merge_gap_seconds),
            "duration_seconds": (
                capsule_end - capsule_start
            ).total_seconds(),
        }

        capsules.append({
            "capsule_id": capsule_id,
            "run_id": run_id,
            "study_id": study_id,
            "capsule_type": capsule_type,
            "start_timestamp": capsule_start,
            "end_timestamp": capsule_end,
            "metadata": json.dumps(metadata),
        })

    # 5. Persiste as capsules
    inserted_count = 0

    conn.execute("BEGIN TRANSACTION")

    try:

        for capsule in capsules:

            result = conn.execute("""
                INSERT INTO capsules (
                    capsule_id,
                    run_id,
                    study_id,
                    capsule_type,
                    start_timestamp,
                    end_timestamp,
                    metadata
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, CAST(? AS JSON)
                )
                ON CONFLICT (capsule_id) DO NOTHING
                RETURNING capsule_id
            """, [
                capsule["capsule_id"],
                capsule["run_id"],
                capsule["study_id"],
                capsule["capsule_type"],
                capsule["start_timestamp"],
                capsule["end_timestamp"],
                capsule["metadata"],
            ]).fetchone()

            if result is not None:
                inserted_count += 1

        conn.execute("COMMIT")

    except Exception:
        conn.execute("ROLLBACK")
        raise

    # 6. Retorna o resultado
    return {
        "run_id": run_id,
        "study_id": study_id,
        "condition_id": condition_id,
        "capsules_detected": len(capsules),
        "capsules_inserted": inserted_count,
        "capsules_already_existing": (
            len(capsules) - inserted_count
        ),
        "capsules": capsules,
    }
