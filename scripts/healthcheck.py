#!/usr/bin/env python3
"""Generic heartbeat healthcheck script for systemd / monitoring cron."""

import os
import sys
import time
from pathlib import Path

HEARTBEAT_FILE = Path(os.environ.get("TDS_HEARTBEAT_FILE", "/opt/tds-p2-agent/data/heartbeat"))
MAX_AGE_SECONDS = int(os.environ.get("TDS_HEARTBEAT_MAX_AGE", "120"))


def main() -> int:
    if not HEARTBEAT_FILE.exists():
        print(f"UNHEALTHY: heartbeat file missing at {HEARTBEAT_FILE}")
        return 1
    try:
        ts = int(HEARTBEAT_FILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError) as e:
        print(f"UNHEALTHY: invalid heartbeat ({e})")
        return 1
    age = max(0, int(time.time()) - ts)
    if age > MAX_AGE_SECONDS:
        print(f"UNHEALTHY: heartbeat stale ({age}s > {MAX_AGE_SECONDS}s)")
        return 1
    print(f"HEALTHY: heartbeat age {age}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
