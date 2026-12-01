
import duckdb

from config.settings import DUCKDB_PATH


def main():
    conn = duckdb.connect(
        str(DUCKDB_PATH),
        read_only=True,
    )

    try:
        print("=" * 65)
        print("DIAGNOSTICO DAS TEMPERATURAS")
        print("=" * 65)

        # Temperaturas TT06, TT07 e TT08
        query_temperaturas = """
            SELECT
                COUNT(*) AS amostras,

                MIN(TT06) AS TT06_min,
                MAX(TT06) AS TT06_max,
                AVG(TT06) AS TT06_media,

                MIN(TT07) AS TT07_min,
                MAX(TT07) AS TT07_max,
                AVG(TT07) AS TT07_media,

                MIN(TT08) AS TT08_min,
                MAX(TT08) AS TT08_max,
                AVG(TT08) AS TT08_media

            FROM process_samples
            WHERE quality_status = ?
        """

        temperaturas = conn.execute(
            query_temperaturas,
            ["VALID"],
        ).fetchdf()

        print("\nDISTRIBUICAO DAS TEMPERATURAS")
        print(temperaturas.to_string(index=False))

        # Distribuição de STEP_NO_UHT
        query_estados = """
            SELECT
                STEP_NO_UHT,
                COUNT(*) AS amostras,
                MIN(sample_timestamp) AS inicio,
                MAX(sample_timestamp) AS fim

            FROM process_samples

            WHERE quality_status = ?

            GROUP BY STEP_NO_UHT

            ORDER BY amostras DESC
        """

        estados = conn.execute(
            query_estados,
            ["VALID"],
        ).fetchdf()

        print("\nDISTRIBUICAO DOS ESTADOS UHT")
        print(estados.to_string(index=False))

        # Verificação geral do período
        query_periodo = """
            SELECT
                MIN(sample_timestamp) AS inicio,
                MAX(sample_timestamp) AS fim,
                COUNT(*) AS total_amostras

            FROM process_samples

            WHERE quality_status = ?
        """

        periodo = conn.execute(
            query_periodo,
            ["VALID"],
        ).fetchdf()

        print("\nPERIODO ANALISADO")
        print(periodo.to_string(index=False))

    finally:
        conn.close()


if __name__ == "__main__":
    main()
