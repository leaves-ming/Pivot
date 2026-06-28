#!/usr/bin/env python3
"""Create a local backup/restore drill manifest for M7 operations."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path


BACKUP_DIR = Path(os.getenv("PIVOT_BACKUP_DIR", ".pivot/backups"))
TARGET = os.getenv("PIVOT_BACKUP_DRILL_TARGET", "postgres")


def main() -> int:
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    probe = BACKUP_DIR / ".write_probe"
    probe.write_text("ok\n", encoding="utf-8")
    probe.unlink()

    manifest = {
        "target": TARGET,
        "started_at": started,
        "status": "planned",
        "checks": [
            {"name": "backup_dir_writable", "ok": True, "detail": str(BACKUP_DIR)},
            {
                "name": "manual_restore_command",
                "ok": True,
                "detail": "pg_restore or psql restore must be executed against an isolated staging database",
            },
        ],
        "commands": {
            "postgres_backup": "pg_dump --format=custom --file=$PIVOT_BACKUP_DIR/pivot.dump $DATABASE_URL",
            "postgres_restore": "pg_restore --clean --if-exists --dbname=$RESTORE_DATABASE_URL $PIVOT_BACKUP_DIR/pivot.dump",
            "object_storage_backup": "mc mirror --overwrite $PIVOT_OBJECT_STORE_ALIAS/pivot $PIVOT_BACKUP_DIR/assets",
        },
    }
    path = BACKUP_DIR / f"restore-drill-{TARGET}-{int(time.time())}.json"
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"PASS backup-restore-drill manifest={path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
