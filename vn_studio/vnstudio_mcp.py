"""Local stdio tools for saved VN Studio projects."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict

from mcp_activity import record_activity
from storage import LoadError, MATERIAL_TEMPLATE, Project, SaveConflict, load, save

Kind = Literal["bg", "bgm", "sfx"]
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif"}
AUDIO_TYPES = {".ogg", ".mp3", ".wav", ".m4a", ".flac"}


class MaterialInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file: str
    kind: Kind
    name: str | None = None


def require_chapter(project: Project, chapter_id: str):
    chapter = project.chapter_by_id(chapter_id)
    if chapter is None:
        raise ValueError(f"章节不存在: {chapter_id}")
    return chapter


def nonempty(text: str, label: str) -> str:
    if not text.strip():
        raise ValueError(f"{label}不能为空")
    return text.strip()


def make_server(project_roots: list[Path]) -> FastMCP:
    roots = tuple(root.resolve() for root in project_roots)
    server = FastMCP("VNStudio", instructions=(
        "先找出已保存的 VN Studio 项目。用 get_project 获取章节、素材、连线与写作大纲。"
        "每次写入都要传最近一次读取或成功写入返回的 revision。遇到版本冲突，重新读取并核对修改。"
        "画布与思维导图共用自由连线。章节层级用 move_chapter，写作提示用 edit_outline 关联章节。"
    ))
    read_only = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
    edit = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)
    replace = ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=False)

    def project_path(path: str) -> Path:
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            raise ValueError("请传项目文件的绝对路径")
        candidate = candidate.resolve(strict=True)
        if candidate.suffix.lower() != ".json" or not candidate.is_file():
            raise ValueError("请选择已保存的 VN Studio JSON 项目")
        if not any(candidate.is_relative_to(root) for root in roots):
            raise ValueError("项目文件不在 MCP 配置的项目目录中")
        return candidate

    def editable(path: str, revision: str) -> tuple[Path, Project]:
        target = project_path(path)
        project = load(target, require_chapters=True, recover=False)
        if project.disk_revision != revision:
            raise SaveConflict("项目版本已变更，请重新读取并核对后再写入")
        return target, project

    def commit(target: Path, project: Project, tool: str, result: dict[str, Any], *,
               chapter_id: str | None = None, count: int | None = None) -> dict[str, Any]:
        save(project, target, expected_revision=project.disk_revision)
        record_activity(target, tool, chapter_id=chapter_id, count=count)
        return {**result, "revision": project.disk_revision}

    @server.tool(annotations=read_only)
    def list_projects() -> dict[str, Any]:
        """List saved VN Studio projects inside the configured project folders and their subfolders."""
        projects = {}
        for root in roots:
            if not root.is_dir():
                continue
            for path in sorted(root.rglob("*.json")):
                try:
                    target = project_path(str(path))
                    project = load(target, require_chapters=True, recover=False)
                except (OSError, ValueError, LoadError):
                    continue
                projects[str(target)] = {"path": str(target), "title": project.title}
        return {"roots": [str(root) for root in roots], "projects": list(projects.values())}

    @server.tool(annotations=read_only)
    def get_project(path: str) -> dict[str, Any]:
        """Read a project's revision, chapter IDs, characters, material bindings, outline and canvas links. Read body text separately with read_chapter."""
        project = load(project_path(path), require_chapters=True, recover=False)
        result = project.to_dict()
        for chapter in result["chapters"]:
            del chapter["content"]
        return {**result, "revision": project.disk_revision}

    @server.tool(annotations=read_only)
    def read_chapter(path: str, chapter_id: str) -> dict[str, Any]:
        """Read a chapter's script and its linked writing prompts."""
        project = load(project_path(path), require_chapters=True, recover=False)
        chapter = require_chapter(project, chapter_id)
        prompts = [vars(entry) for entry in project.outline if entry.chapter_id == chapter_id]
        return {"chapter": chapter.to_dict(), "outline": prompts, "revision": project.disk_revision}

    @server.tool(annotations=edit)
    def create_chapter(path: str, revision: str, title: str, text: str = "",
                       parent_id: str = "", summary: str = "") -> dict[str, Any]:
        """Create a chapter or scene with initial script and optional parent, and return its ID."""
        target, project = editable(path, revision)
        chapter = project.new_chapter(nonempty(title, "章节标题"), parent_id)
        chapter.content = text
        chapter.summary = summary
        return commit(target, project, "create_chapter", {"chapter_id": chapter.id}, chapter_id=chapter.id)

    @server.tool(annotations=replace)
    def write_chapter(path: str, revision: str, chapter_id: str, text: str,
                      mode: Literal["append", "replace", "replace_text"] = "append",
                      old_text: str | None = None) -> dict[str, Any]:
        """Append script, replace the whole chapter, or replace a single exact match of old_text (replace_text)."""
        target, project = editable(path, revision)
        chapter = require_chapter(project, chapter_id)
        if mode == "append":
            separator = "\n" if chapter.content and text and not chapter.content.endswith("\n") and not text.startswith("\n") else ""
            chapter.content += separator + text
        elif mode == "replace_text":
            if not old_text:
                raise ValueError("局部替换需要提供原文")
            start = chapter.content.find(old_text)
            if start < 0 or chapter.content.find(old_text, start + 1) >= 0:
                raise ValueError("局部替换要求原文仅匹配一次")
            chapter.content = chapter.content[:start] + text + chapter.content[start + len(old_text):]
        else:
            chapter.content = text
        return commit(target, project, "write_chapter",
                      {"chapter_id": chapter.id, "characters": len(chapter.content)}, chapter_id=chapter.id)

    @server.tool(annotations=replace)
    def import_materials(path: str, revision: str, files: list[MaterialInput],
                         overwrite_binding: bool = False) -> dict[str, Any]:
        """Batch register local images (bg) or audio (bgm/sfx) and bind the original files. Use the returned markup in a script. Pass an existing name to bind or update it."""
        target, project = editable(path, revision)
        if not files:
            raise ValueError("至少需要提供一个素材")
        imported = []
        seen = set()
        for item in files:
            original = Path(item.file).expanduser()
            if not original.is_absolute():
                original = target.parent / original
            if os.name == "nt" and original.drive.startswith("\\\\"):
                raise ValueError("请选择本机素材文件")
            source = original.resolve(strict=True)
            allowed = IMAGE_TYPES if item.kind == "bg" else AUDIO_TYPES
            if (os.name == "nt" and source.drive.startswith("\\\\")) or not source.is_file() or source.suffix.lower() not in allowed:
                raise ValueError(f"素材类型与文件不匹配: {source.name}")
            name = nonempty(source.stem if item.name is None else item.name, "素材名")
            if any(char in name for char in "[]\r\n"):
                raise ValueError("素材名不能包含方括号或换行")
            key = item.kind, name
            if key in seen:
                raise ValueError(f"同一批次存在重复素材: {name}")
            seen.add(key)
            previous = project.material_file(*key)
            if previous and previous != str(source) and not overwrite_binding:
                raise ValueError(f"素材已有文件绑定: {name}")
            project.add_material(*key)
            project.set_material_file(*key, str(source))
            imported.append({"kind": item.kind, "name": name, "file": str(source),
                             "markup": MATERIAL_TEMPLATE.format(kind=item.kind, name=name)})
        return commit(target, project, "import_materials", {"imported": imported}, count=len(imported))

    @server.tool(annotations=edit)
    def move_chapter(path: str, revision: str, chapter_id: str, parent_id: str = "") -> dict[str, Any]:
        """Move a chapter and its descendants under another chapter. An empty parent_id moves it to the top level and updates the mind map's hierarchy edge."""
        target, project = editable(path, revision)
        project.set_chapter_parent(chapter_id, parent_id)
        return commit(target, project, "move_chapter",
                      {"chapter_id": chapter_id, "parent_id": parent_id}, chapter_id=chapter_id)

    @server.tool(annotations=edit)
    def connect_chapters(path: str, revision: str, from_id: str, to_id: str) -> dict[str, Any]:
        """Create a directed free link shared by the canvas and mind map. If canvas flow is enabled, this is also a story route."""
        target, project = editable(path, revision)
        require_chapter(project, from_id)
        require_chapter(project, to_id)
        if not project.add_link(from_id, to_id):
            raise ValueError("不能连接到自身，且同向连线不能重复")
        return commit(target, project, "connect_chapters",
                      {"link": project.links[-1], "use_canvas_flow": project.use_canvas_flow}, chapter_id=to_id)

    @server.tool(annotations=replace)
    def disconnect_chapters(path: str, revision: str, link_id: str) -> dict[str, Any]:
        """Remove a canvas/mind-map free link by ID. Use move_chapter for chapter hierarchy edges."""
        target, project = editable(path, revision)
        if not project.remove_link(link_id):
            raise ValueError("自由连线不存在")
        return commit(target, project, "disconnect_chapters", {"removed": link_id})

    @server.tool(annotations=replace)
    def edit_outline(path: str, revision: str, entry_id: str | None = None,
                     title: str | None = None, text: str | None = None,
                     chapter_id: str | None = None, position: int | None = None) -> dict[str, Any]:
        """Create or update a writing outline entry. Omit an existing field to keep it. Set chapter_id to an empty string to unlink, or position to a zero-based order."""
        target, project = editable(path, revision)
        if chapter_id:
            require_chapter(project, chapter_id)
        if entry_id is None:
            entry = project.new_outline_entry(nonempty(title or "", "大纲标题"), text or "", chapter_id or "")
        else:
            entry = next((item for item in project.outline if item.id == entry_id), None)
            if entry is None:
                raise ValueError("大纲条目不存在")
            if title is not None:
                entry.title = nonempty(title, "大纲标题")
            if text is not None:
                entry.text = text
            if chapter_id is not None:
                entry.chapter_id = chapter_id
        if position is not None:
            if not 0 <= position < len(project.outline):
                raise ValueError("大纲条目位置超出范围")
            project.outline.remove(entry)
            project.outline.insert(position, entry)
        return commit(target, project, "edit_outline", {"entry": vars(entry)}, chapter_id=entry.chapter_id or None)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, action="append",
                        help="Allow access to saved projects under this directory. Repeat as needed.")
    args = parser.parse_args()
    roots = args.project_root or [Path.home() / "Documents" / "VNStudioProjects"]
    make_server(roots).run(transport="stdio")


if __name__ == "__main__":
    main()
