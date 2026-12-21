"""Poll durable organization schedules and run due DriftWatch monitoring cycles."""

import logging
import os
import time

from main import run_due_monitoring_schedules

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
POLL_SECONDS = max(5, int(os.getenv("DRIFTWATCH_SCHEDULER_POLL_SECONDS", "30")))


def main() -> None:
    logging.info("DriftWatch scheduler started; polling every %s seconds", POLL_SECONDS)
    while True:
        try:
            for run in run_due_monitoring_schedules():
                logging.info("Monitoring run %s completed with status=%s findings=%s routed=%s",
                             run["id"], run["status"], run["findings_count"], run["routed_count"])
        except Exception:
            logging.exception("Scheduler poll failed")
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
