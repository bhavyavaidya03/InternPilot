import logging
import signal
import time

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.automation_service import record_worker_heartbeat, run_worker_cycle

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("internpilot.worker")


def main() -> None:
    """Run the independent persistent InternPilot background worker loop."""
    settings = get_settings()
    running = True

    def _handle_stop(_signum: int, _frame: object) -> None:
        nonlocal running
        logger.info("Shutdown signal received; stopping worker gracefully...")
        running = False

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    logger.info("InternPilot worker '%s' started (poll=%ss)", settings.WORKER_ID, settings.WORKER_POLL_INTERVAL_SECONDS)

    while running:
        with SessionLocal() as db:
            try:
                processed = run_worker_cycle(db, worker_id=settings.WORKER_ID)
                if processed:
                    logger.info("Processed %d background task(s)", processed)
            except Exception as exc:
                logger.exception("Worker cycle error: %s", exc)
        time.sleep(settings.WORKER_POLL_INTERVAL_SECONDS)

    with SessionLocal() as db:
        record_worker_heartbeat(db, worker_id=settings.WORKER_ID, status="stopped")
    logger.info("Worker '%s' stopped.", settings.WORKER_ID)


if __name__ == "__main__":
    main()
