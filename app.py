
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
        format=(
            "%(asctime)s | %(levelname)s | %(message)s"
        ),
        handlers=[
            logging.FileHandler(
                settings.LOG_PATH,
                encoding="utf-8"
            ),
            logging.StreamHandler()
        ]
    )


def main():

    settings.validate_settings()
    configure_logging()

    logger = logging.getLogger("pasteurizacao")

    logger.info("=" * 60)
    logger.info("PASTEURIZACAO ANALYTICS")
    logger.info("Iniciando aquisição incremental CDC")
    logger.info("=" * 60)

    acquisition = IncrementalReader()

    try:

        while True:

            started_at = time.monotonic()

            try:

                result = acquisition.acquire_once()

                logger.info(
                    "Aquisição: %s | Eventos: %s | Detalhes: %s",
                    result["status"],
                    result["events_read"],
                    result
                )

            except Exception:

                logger.exception(
                    "Falha na aquisição incremental."
                )

            elapsed = time.monotonic() - started_at

            wait_time = max(
                0,
                settings.ACQUISITION_INTERVAL - elapsed
            )

            time.sleep(wait_time)

    except KeyboardInterrupt:

        logger.info(
            "Encerramento solicitado pelo operador."
        )

    finally:

        acquisition.close()

        logger.info(
            "Conexões encerradas."
        )


if __name__ == "__main__":
    main()
