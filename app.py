
import logging
import time

from config import settings
from acquisition.incremental_reader import IncrementalReader


def configure_logging():

    settings.LOG_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    logging.basicConfig(
        level=getattr(
            logging,
            settings.LOG_LEVEL.upper(),
            logging.INFO
        ),
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
            logging.FileHandler(
                settings.LOG_PATH,
                encoding="utf-8"
            ),
            logging.StreamHandler()
        ],
        force=True
    )


def is_interruption_error(error):
    """
    Identifica interrupções que podem ser convertidas
    pelo DuckDB em RuntimeError: Query interrupted.
    """

    visited = set()
    current = error

    while current is not None:

        if id(current) in visited:
            break

        visited.add(id(current))

        if isinstance(current, KeyboardInterrupt):
            return True

        message = str(current).lower()

        interruption_messages = (
            "query interrupted",
            "operation interrupted",
            "interrupted"
        )

        if any(
            item in message
            for item in interruption_messages
        ):
            return True

        current = (
            current.__cause__
            if current.__cause__ is not None
            else current.__context__
        )

    return False


def main():

    settings.validate_settings()
    configure_logging()

    logger = logging.getLogger("pasteurizacao")

    acquisition = None

    logger.info("=" * 60)
    logger.info("PASTEURIZACAO ANALYTICS")
    logger.info("Iniciando aquisição incremental CDC")
    logger.info("=" * 60)

    try:

        acquisition = IncrementalReader()

        while True:

            started_at = time.perf_counter()

            try:

                result = acquisition.acquire_once()

                logger.info(
                    "Aquisição concluída | "
                    "Status: %s | "
                    "Lidos: %s | "
                    "Inseridos: %s | "
                    "Lotes: %s | "
                    "Preparação: %s s | "
                    "Gravação: %s s | "
                    "Tempo total: %s s | "
                    "Taxa: %s eventos/s",
                    result["status"],
                    result.get("events_read", 0),
                    result.get("events_inserted", 0),
                    result.get("batches_read", 0),
                    result.get("prepare_seconds", 0),
                    result.get("write_seconds", 0),
                    result.get("elapsed_seconds", 0),
                    result.get("events_per_second", 0)
                )

            except Exception as error:

                if is_interruption_error(error):

                    logger.warning(
                        "Interrupção detectada durante a aquisição. "
                        "A aplicação será encerrada sem nova tentativa."
                    )

                    break

                logger.exception(
                    "Falha na aquisição incremental."
                )

            elapsed = time.perf_counter() - started_at

            wait_time = max(
                0,
                settings.ACQUISITION_INTERVAL - elapsed
            )

            if wait_time > 0:

                logger.info(
                    "Próxima aquisição em %.1f segundos.",
                    wait_time
                )

                time.sleep(wait_time)

    except KeyboardInterrupt:

        logger.warning(
            "Encerramento solicitado pelo operador."
        )

    finally:

        if acquisition is not None:

            try:
                acquisition.close()

            except Exception:

                logger.exception(
                    "Erro ao encerrar os recursos da aquisição."
                )

        logger.info("Conexões encerradas.")
        logger.info("Aplicação finalizada.")


if __name__ == "__main__":
    main()
