from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from storage import LoadError, load, path_key


@dataclass(frozen=True)
class ProjectEntry:
    path: str
    title: str
    chapters: int | None
    modified: float


def recent_paths(settings) -> list[str]:
    try:
        paths = json.loads(str(settings.value("recent_projects", "[]")))
    except ValueError:
        return []
    if not isinstance(paths, list):
        return []
    return [path for path in paths if isinstance(path, str) and os.path.isabs(path)]


def record_project(settings, path: str) -> None:
    path = os.path.abspath(path)
    key = path_key(path)
    paths = [entry for entry in recent_paths(settings) if path_key(entry) != key]
    settings.setValue("recent_projects", json.dumps([path, *paths]))


def forget_project(settings, path: str) -> None:
    key = path_key(path)
    paths = [entry for entry in recent_paths(settings) if path_key(entry) != key]
    settings.setValue("recent_projects", json.dumps(paths))


def list_projects(directory: str, recent: list[str], portable_dir: str) -> list[ProjectEntry]:
    """合并已知路径与本地项目目录，优先显示最近打开的项目。"""
    seen: set[str] = set()

    def inspect(path: str, known: bool) -> ProjectEntry | None:
        key = path_key(path)
        if key in seen:
            return None
        seen.add(key)
        main = Path(path)
        backup = Path(path + ".bak")
        try:
            existing = main if main.is_file() else backup
            if not existing.is_file():
                return None
            modified = existing.stat().st_mtime
        except OSError:
            return None
        try:
            project = load(path, require_chapters=not known)
        except LoadError:
            # 已知项目保留可点击入口，以便显示引擎给出的读取错误。
            return ProjectEntry(path, main.stem, None, modified) if known else None
        if project.backup_recovery_path:
            try:
                modified = backup.stat().st_mtime
            except OSError:
                pass
        return ProjectEntry(path, project.title or main.stem, len(project.chapters), modified)

    ordered = [entry for path in recent if (entry := inspect(path, known=True))]
    discovered = []
    roots = ((directory, True), (portable_dir, False))
    for root, recursive in roots:
        for folder, _, names in os.walk(root):
            for name in names:
                lower = name.lower()
                if lower.endswith(".json.bak"):
                    name = name[:-4]
                elif not lower.endswith(".json"):
                    continue
                if entry := inspect(os.path.join(folder, name), known=False):
                    discovered.append(entry)
            if not recursive:
                break
    discovered.sort(key=lambda entry: (-entry.modified, entry.title.casefold(), entry.path))
    return ordered + discovered
