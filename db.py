from __future__ import annotations

import sys

from storage import db as storage_db
from storage.db import (
    DB_PATH,
    AnalysisRecord,
    PostChange,
    PostRecord,
    connect,
    init_db,
    init_update_items,
    insert_analysis,
    latest_rows_for_urls,
    make_content_hash,
    replace_update_items,
    summary_rows,
    upsert_post,
)

__all__ = [
    "DB_PATH",
    "AnalysisRecord",
    "PostChange",
    "PostRecord",
    "connect",
    "init_db",
    "init_update_items",
    "insert_analysis",
    "latest_rows_for_urls",
    "make_content_hash",
    "replace_update_items",
    "summary_rows",
    "upsert_post",
]

sys.modules[__name__] = storage_db
