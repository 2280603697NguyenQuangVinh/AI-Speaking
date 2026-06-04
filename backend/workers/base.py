"""Base worker loop shared by all queue consumers."""
from __future__ import annotations

from typing import Any, Callable, Dict

from app.core.queue import blocking_dequeue
from app.logging.logger import get_logger


def run_worker_loop(
    *,
    queue_name: str,
    worker_name: str,
    process_job: Callable[[Dict[str, Any]], None],
    timeout: int = 5,
) -> None:
    """
    Standard worker main loop: log start, poll queue, process jobs,
    catch unhandled errors per-job.
    """
    logger = get_logger(worker_name)
    logger.info(
        f"{worker_name.upper()}_STARTED",
        extra={"extra": {"event": f"{worker_name.upper()}_STARTED"}},
    )
    while True:
        job = blocking_dequeue(queue_name, timeout=timeout)
        if job is None:
            continue
        event = f"{worker_name.upper()}_JOB_RECEIVED"
        logger.info(
            event,
            extra={"extra": {"event": event, "job": job}},
        )
        try:
            process_job(job)
        except Exception as exc:  # noqa: BLE001
            logger.error(
                f"{worker_name.upper()}_JOB_UNHANDLED_ERROR",
                extra={
                    "extra": {
                        "event": f"{worker_name.upper()}_JOB_UNHANDLED_ERROR",
                        "job": job,
                        "error": str(exc),
                    }
                },
            )
