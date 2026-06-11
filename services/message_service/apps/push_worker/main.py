import logging
import os
import time
from pathlib import Path

from dotenv import load_dotenv

from services.message_service.apps.push_worker.outbox.processor import process_outbox

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


def run_loop():
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    logger.info(
        "push-worker configured aws_region=%s ddb_outbox_table=%s ddb_endpoint_url=%s",
        os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION"),
        os.getenv("DDB_OUTBOX_TABLE"),
        os.getenv("DDB_ENDPOINT_URL"),
    )
    while True:
        process_outbox()
        time.sleep(1)


if __name__ == "__main__":
    run_loop()
