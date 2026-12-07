"""Local, bounded history shared by the desktop and VN Studio MCP processes."""
from __future__ import annotations

import hashlib
import logging
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from storage import path_key

log = logging.getLogger(__name__)

READ_TOOLS = {
    "list_projects": "查找已保存项目",
    "get_project": "读取项目结构",
    "read_chapter": "读取章节正文",
}
WRITE_TOOLS = {
    "create_chapter": "新建章节",
    "write_chapter": "编辑正文",
    "import_materials": "导入并绑定素材",
    "move_chapter": "调整章节层级",
    "connect_chapters": "添加画布 / 思维导图连线",
    "disconnect_chapters": "移除画布 / 思维导图连线",
    "edit_outline": "编辑写作大纲",
}
RECENT_LIMIT = 30
TOTAL_LIMIT = 2000


@dataclass(frozen=True)
class Activity:
    id: int
    time: str
    tool: str
    chapter_id: str | None
    count: int | None


def activity_db() -> Path:
    if override := os.environ.get("VNSTUDIO_ACTIVITY_DB"):
        return Path(override).expanduser().resolve()
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / "VNStudio" / "mcp-activity.sqlite3"


def _project_key(project_path: str | Path) -> str:
    return hashlib.sha256(os.fsencode(path_key(project_path))).hexdigest()


def record_activity(project_path: str | Path, tool: str, *, chapter_id: str | None = None,
                    count: int | None = None) -> None:
    """Best effort after a successful save. Store no prose, titles or file paths."""
    try:
        database = activity_db()
        database.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(database, timeout=0.5)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS activity (
                    id INTEGER PRIMARY KEY,
                    project_key TEXT NOT NULL,
                    time TEXT NOT NULL,
                    tool TEXT NOT NULL,
                    chapter_id TEXT,
                    count INTEGER
                )
            """)
            connection.execute("CREATE INDEX IF NOT EXISTS activity_project ON activity (project_key, id)")
            connection.execute(
                "INSERT INTO activity (project_key, time, tool, chapter_id, count) VALUES (?, ?, ?, ?, ?)",
                (_project_key(project_path), datetime.now(timezone.utc).isoformat(), tool, chapter_id, count),
            )
            connection.execute("""
                DELETE FROM activity WHERE id <= (
                    SELECT id FROM activity ORDER BY id DESC LIMIT 1 OFFSET ?
                )
            """, (TOTAL_LIMIT,))
    except (OSError, sqlite3.Error, ValueError):
        log.warning("Could not record VN Studio MCP activity", exc_info=True)


def recent_activity(project_path: str | Path) -> list[Activity]:
    database = activity_db()
    if not database.exists():
        return []
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=0.1)) as connection:
        # Another process may have created the database but not committed its first write yet.
        if not connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'activity' AND type = 'table'").fetchone():
            return []
        rows = connection.execute(
            "SELECT id, time, tool, chapter_id, count FROM activity WHERE project_key = ? ORDER BY id DESC LIMIT ?",
            (_project_key(project_path), RECENT_LIMIT),
        )
        return [Activity(*row) for row in rows]
