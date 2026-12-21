import logging
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("fx-scheduler")


def run_fetch_once():
    logger.info("Məzənnə yükləmə skripti başladılır...")
    res = subprocess.run([sys.executable, "src/fetch_rates.py"], check=False)
    if res.returncode == 0:
        logger.info("Məzənnə yükləmə uğurla bitdi.")
    else:
        logger.error("fetch_rates.py xəta kodu ilə bitdi: %s", res.returncode)


def seconds_until_next_run(fetch_time_str: str) -> float:
    now = datetime.now()
    try:
        hour_str, min_str = fetch_time_str.strip().split(":", 1)
        target = now.replace(hour=int(hour_str), minute=int(min_str), second=0, microsecond=0)
    except Exception:
        target = now.replace(hour=9, minute=0, second=0, microsecond=0)

    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def main():
    # Konteyner qalxanda ilk dəfə dərhal məzənnələri çək
    run_fetch_once()

    fetch_time_str = os.getenv("FETCH_TIME", "09:00")
    while True:
        sleep_sec = seconds_until_next_run(fetch_time_str)
        logger.info("Növbəti avtomatik çəkim %.0f saniyə sonra icra olunacaq.", sleep_sec)
        time.sleep(max(sleep_sec, 10.0))
        run_fetch_once()


if __name__ == "__main__":
    main()
