"""VN Studio —— 数据模型与 JSON 存储层。

项目文件为单个 .json:
{
  "version": 1,
  "title": 项目名,
  "characters": [角色名...],
  "materials": {"bg": [...], "bgm": [...], "sfx": [...]},
  "chapters": [
    {"id": "..", "parent": "父章节id或空", "title": "..",
     "summary": "..", "content": ".."}
  ]
}
章节在 JSON 中的顺序 = 章节树先序遍历顺序(拖拽后由 UI 重排)。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from filelock import FileLock

VERSION = 1
MATERIAL_KINDS = ("bg", "bgm", "sfx")
MATERIAL_LABELS = {"bg": "背景", "bgm": "音乐", "sfx": "音效"}


@dataclass
class Chapter:
    id: str
    title: str
    content: str = ""
    summary: str = ""
    parent: str = ""          # 父章节 id,空串表示顶层

    def to_dict(self) -> dict:
        return {"id": self.id, "parent": self.parent, "title": self.title,
                "summary": self.summary, "content": self.content}

    @classmethod
    def from_dict(cls, d: dict) -> "Chapter":
        parent = d.get("parent", "")
        # 旧 QAction 把未勾选状态 False 传给了新增章节参数。
        if parent is False or parent is None:
            parent = ""
        return cls(id=d.get("id") or uuid.uuid4().hex,
                   parent=parent,
                   title=d.get("title", "未命名章节"),
                   summary=d.get("summary", ""),
                   content=d.get("content", ""))


@dataclass
class OutlineEntry:
    id: str
    title: str
    text: str = ""
    chapter_id: str = ""


@dataclass
class Project:
    title: str = "未命名项目"
    characters: list[str] = field(default_factory=list)
    materials: dict = field(default_factory=lambda: {k: [] for k in MATERIAL_KINDS})
    material_files: dict = field(default_factory=dict)  # {kind: {name: 文件路径}}
    links: list[dict] = field(default_factory=list)  # 画布自由连线[{id,from,to,kind}]
    chapters: list[Chapter] = field(default_factory=list)
    use_canvas_flow: bool = True   # 缺省的旧项目保持画布连线仅用于规划
    outline: list[OutlineEntry] = field(default_factory=list)
    disk_revision: str | None = field(default=None, init=False, repr=False, compare=False)
    backup_recovery_path: str | None = field(default=None, init=False, repr=False, compare=False)

    # ---------- 画布自由连线(多对多,任意章节间) ----------
    def add_link(self, from_id: str, to_id: str, kind: str = "flow") -> bool:
        """新增自由连线;同向重复返回 False。"""
        if from_id == to_id:
            return False
        for lk in self.links:
            if lk["from"] == from_id and lk["to"] == to_id:
                return False
        self.links.append({"id": uuid.uuid4().hex, "from": from_id,
                           "to": to_id, "kind": kind})
        return True

    def remove_link(self, link_id: str) -> bool:
        before = len(self.links)
        self.links = [lk for lk in self.links if lk["id"] != link_id]
        return len(self.links) != before

    # ---------- 章节 ----------
    def chapter_by_id(self, cid: str) -> Chapter | None:
        for c in self.chapters:
            if c.id == cid:
                return c
        return None

    def new_chapter(self, title: str, parent: str = "") -> Chapter:
        ch = Chapter(id=uuid.uuid4().hex, title=title, parent=parent)
        if parent:
            index = {item.id: i for i, item in enumerate(self.chapters)}
            descendants = collect_subtree(self.chapters, parent)
            if not descendants:
                raise ValueError("父章节不存在")
            self.chapters.insert(index[descendants[-1].id] + 1, ch)
        else:
            self.chapters.append(ch)
        return ch

    def remove_chapter(self, cid: str) -> list[str]:
        """删除章节及其全部子孙,返回被删 id 列表。"""
        dead = set()

        def collect(cid_: str):
            if cid_ in dead:
                return
            dead.add(cid_)
            for c in self.chapters:
                if c.parent == cid_:
                    collect(c.id)

        collect(cid)
        self.chapters = [c for c in self.chapters if c.id not in dead]
        self.links = [lk for lk in self.links
                      if lk["from"] not in dead and lk["to"] not in dead]
        for entry in self.outline:
            if entry.chapter_id in dead:
                entry.chapter_id = ""
        return list(dead)

    def new_outline_entry(self, title: str, text: str = "", chapter_id: str = "") -> OutlineEntry:
        if chapter_id and not self.chapter_by_id(chapter_id):
            raise ValueError("关联章节不存在")
        entry = OutlineEntry(uuid.uuid4().hex, title, text, chapter_id)
        self.outline.append(entry)
        return entry

    def set_chapter_parent(self, chapter_id: str, parent_id: str) -> None:
        chapter = self.chapter_by_id(chapter_id)
        if chapter is None or (parent_id and self.chapter_by_id(parent_id) is None):
            raise ValueError("章节不存在")
        subtree = collect_subtree(self.chapters, chapter_id)
        ids = {item.id for item in subtree}
        if parent_id in ids:
            raise ValueError("不能把章节移到自身或子章节下")
        if chapter.parent == parent_id:
            return
        self.chapters = [item for item in self.chapters if item.id not in ids]
        if parent_id:
            last = collect_subtree(self.chapters, parent_id)[-1]
            index = self.chapters.index(last) + 1
        else:
            index = len(self.chapters)
        chapter.parent = parent_id
        self.chapters[index:index] = subtree

    # ---------- 角色 ----------
    def add_character(self, name: str) -> bool:
        name = name.strip()
        if not name or name in self.characters:
            return False
        self.characters.append(name)
        return True

    def remove_character(self, name: str) -> bool:
        if name in self.characters:
            self.characters.remove(name)
            return True
        return False

    # ---------- 素材 ----------
    def add_material(self, kind: str, name: str) -> bool:
        name = name.strip()
        if kind not in self.materials or not name or name in self.materials[kind]:
            return False
        self.materials[kind].append(name)
        return True

    def remove_material(self, kind: str, name: str) -> bool:
        if kind in self.materials and name in self.materials[kind]:
            self.materials[kind].remove(name)
            self.set_material_file(kind, name, "")   # 连带移除文件关联
            return True
        return False

    # ---------- 素材文件关联 ----------
    def material_file(self, kind: str, name: str) -> str:
        return self.material_files.get(kind, {}).get(name, "")

    def set_material_file(self, kind: str, name: str, path: str):
        """设置/更新素材关联文件;path 为空表示移除关联。"""
        files = self.material_files.setdefault(kind, {})
        if path:
            files[name] = path
        else:
            files.pop(name, None)

    # ---------- 序列化 ----------
    def to_dict(self) -> dict:
        return {
            "version": VERSION,
            "title": self.title,
            "characters": self.characters,
            "materials": {k: self.materials.get(k, []) for k in MATERIAL_KINDS},
            "material_files": self.material_files,
            "links": self.links,
            "use_canvas_flow": self.use_canvas_flow,
            "chapters": [c.to_dict() for c in self.chapters],
            "outline": [vars(entry).copy() for entry in self.outline],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        """从字典构建 Project,带版本与结构校验。

        版本不匹配或关键结构缺失时抛出 ValueError(而非静默接受),
        由调用方(load)决定是否回退到 .bak 或报错。
        """
        if not isinstance(d, dict):
            raise ValueError("项目数据格式错误:期望 JSON 对象")
        version = d.get("version", VERSION)
        if version != VERSION:
            raise ValueError(f"项目版本 {version} 不受支持,当前版本为 {VERSION}")
        p = cls(title=str(d.get("title", "未命名项目")),
                use_canvas_flow=d.get("use_canvas_flow") is True)
        characters = d.get("characters", [])
        p.characters = [str(c) for c in characters] if isinstance(characters, list) else []
        mats = d.get("materials", {})
        if isinstance(mats, dict):
            for kind in MATERIAL_KINDS:
                entries = mats.get(kind)
                if isinstance(entries, list):
                    p.materials[kind] = [name for name in entries if isinstance(name, str)]
        mf = d.get("material_files", {})
        if isinstance(mf, dict):
            p.material_files = {
                kind: {name: path for name, path in files.items() if isinstance(path, str)}
                for kind, files in mf.items() if kind in MATERIAL_KINDS and isinstance(files, dict)
            }
        links = d.get("links", [])
        if isinstance(links, list):
            for lk in links:
                if not isinstance(lk, dict):
                    continue
                if not all(isinstance(lk.get(key), str) and lk[key] for key in ("from", "to")):
                    continue
                link_id = lk.get("id")
                p.links.append({"id": link_id if isinstance(link_id, str) and link_id else uuid.uuid4().hex,
                                "from": lk["from"], "to": lk["to"], "kind": lk.get("kind", "flow")})
        chapters = d.get("chapters", [])
        if not isinstance(chapters, list):
            raise ValueError("章节列表格式错误")
        for raw in chapters:
            if not isinstance(raw, dict):
                raise ValueError("章节格式错误")
            chapter = Chapter.from_dict(raw)
            if not all(isinstance(value, str) for value in vars(chapter).values()):
                raise ValueError("章节字段必须为文本")
            p.chapters.append(chapter)
        # 旧版可能将子树写成非连续顺序，载入时整理成大纲先序。
        ids = {chapter.id for chapter in p.chapters}
        if len(ids) != len(p.chapters):
            raise ValueError("存在重复的章节 ID")
        children: dict[str, list[Chapter]] = {}
        for chapter in p.chapters:
            if chapter.parent and chapter.parent not in ids:
                raise ValueError(f"章节「{chapter.title}」的父章节不存在")
            children.setdefault(chapter.parent, []).append(chapter)
        ordered = []
        pending = list(reversed(children.get("", [])))
        while pending:
            chapter = pending.pop()
            ordered.append(chapter)
            pending.extend(reversed(children.get(chapter.id, [])))
        if len(ordered) != len(p.chapters):
            raise ValueError("章节大纲存在循环")
        p.chapters = ordered
        outline = d.get("outline", [])
        if not isinstance(outline, list):
            raise ValueError("写作大纲格式错误")
        outline_ids = set()
        for raw in outline:
            if not isinstance(raw, dict):
                raise ValueError("写作大纲条目格式错误")
            entry = OutlineEntry(raw.get("id", ""), raw.get("title", ""),
                                 raw.get("text", ""), raw.get("chapter_id", ""))
            if not all(isinstance(value, str) for value in vars(entry).values()):
                raise ValueError("写作大纲字段必须为文本")
            if not entry.id or entry.id in outline_ids:
                raise ValueError("写作大纲条目 ID 无效或重复")
            if entry.chapter_id and entry.chapter_id not in ids:
                raise ValueError("写作大纲关联的章节不存在")
            outline_ids.add(entry.id)
            p.outline.append(entry)
        return p


# --------------------------------------------------------------------------
# 文件读写(原子写入 + 自动 .bak 备份 + 加载防御)
# --------------------------------------------------------------------------

def load(path: str, *, require_chapters: bool = False, recover: bool = True) -> Project:
    """加载项目文件。

    失败时按顺序尝试:原始文件 → .bak 备份。解析/校验失败抛出
    LoadError(带原因),由调用方决定如何提示用户。
    """
    path = os.fspath(path)
    errors = []
    primary_revision = None
    for candidate in ((path, path + ".bak") if recover else (path,)):
        try:
            raw = Path(candidate).read_bytes()
            if candidate == path:
                primary_revision = _revision(raw)
            data = json.loads(raw.decode("utf-8-sig"))
            if require_chapters and (not isinstance(data, dict) or "chapters" not in data):
                raise ValueError("缺少 VN Studio 章节列表")
            project = Project.from_dict(data)
        except (OSError, ValueError) as error:
            errors.append(f"{candidate}: {error}")
            continue
        project.disk_revision = primary_revision
        if candidate != path:
            project.backup_recovery_path = path_key(path)
        return project
    raise LoadError("; ".join(errors))


class LoadError(Exception):
    """项目文件加载失败(解析错误 / 版本不兼容 / 结构损坏)。"""


def path_key(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


class SaveConflict(ValueError):
    """The project on disk has changed since it was read."""


def _revision(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def file_revision(path: str) -> str | None:
    try:
        return _revision(Path(path).read_bytes())
    except FileNotFoundError:
        return None


_UNCHECKED = object()


def save(project: Project, path: str, *, expected_revision=_UNCHECKED) -> None:
    path = os.path.realpath(path)
    # The lock covers the revision check, backup, and atomic replacement for all writers.
    with FileLock(path + ".lock", timeout=2):
        if expected_revision is not _UNCHECKED and file_revision(path) != expected_revision:
            raise SaveConflict("磁盘上的项目已有更新。请重新打开项目，或另存当前修改。")
        _save_atomic(project, path)


def _save_atomic(project: Project, path: str) -> None:
    """原子保存，替换主文件之前，主文件始终留在原位。"""
    path = os.fspath(path)
    directory = os.path.dirname(os.path.abspath(path))
    raw = json.dumps(project.to_dict(), ensure_ascii=False, indent=2).encode("utf-8")
    fd, pending = tempfile.mkstemp(prefix=".vnstudio_", suffix=".tmp", dir=directory)
    backup = None
    key = path_key(path)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
        if os.path.exists(path) and key != project.backup_recovery_path:
            backup_fd, backup = tempfile.mkstemp(prefix=".vnstudio_bak_", suffix=".tmp", dir=directory)
            with os.fdopen(backup_fd, "wb") as target, open(path, "rb") as source:
                shutil.copyfileobj(source, target)
                target.flush()
                os.fsync(target.fileno())
            os.replace(backup, path + ".bak")
        os.replace(pending, path)
    finally:
        for temp_path in (pending, backup):
            if temp_path:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
    project.disk_revision = _revision(raw)
    if key == project.backup_recovery_path:
        project.backup_recovery_path = None


# --------------------------------------------------------------------------
# 示例项目(首次运行演示用)
# --------------------------------------------------------------------------

def demo_project() -> Project:
    p = Project(title="示例项目 · 星祭之约")
    p.characters = ["藤原千夏", "黑羽奏", "水无月玲"]

    ch1 = p.new_chapter("序章 · 雨夜的鸟居")
    ch1.summary = "夏末雨夜,少年在神社鸟居前遇见了自称看得见「那个」的少女。"
    ch1.content = (
        "雨脚敲打着朱红的鸟居,夏末的蝉鸣在夜色里渐渐沉寂。\n\n"
        "[bg:神社参道]\n"
        "[bgm:ame_no_yoru]\n\n"
        "藤原千夏:「……你,看得到我吗?」\n"
        "黑羽奏:「哈?你在说什么——」\n\n"
        "话音未落,少女身后的灯笼齐齐熄灭。她的瞳孔里,浮着一枚淡蓝的纹章。\n"
        "[bgm:kokoro]"
    )

    ch2 = p.new_chapter("第一章 · 转学生")
    ch2.summary = "转学生水无月玲,与千夏同班——却仿佛从不认识她。"
    ch2.content = (
        "[bg:旧校舍教室]\n\n"
        "班主任:「这位是今天转来的水无月同学,大家欢迎。」\n"
        "黑羽奏:「诶,又一个转学生?」\n\n"
        "水无月玲:「(低语)……藤原……千夏?」\n"
        "藤原千夏:「……你认识我?」\n"
        "[bgm:matsuri]"
    )

    ch3 = p.new_chapter("第一章 · 放学后的屋顶")
    ch3.parent = ch2.id
    ch3.summary = "屋顶的黄昏,三人对质:千夏早已不在人世。"
    ch3.content = (
        "[bg:校舍屋顶]\n\n"
        "黑羽奏:「你说千夏三年前就……那现在站在这里的又是谁?」\n"
        "水无月玲:「她不是人。她是被神社封印的『星祭之灵』。」\n\n"
        "黄昏的光线里,千夏的影子一点一点变得透明。\n"
        "[bgm:kokoro]"
    )

    p.materials["bg"] = ["神社参道", "旧校舍教室", "校舍屋顶", "夏祭会场", "神社本殿"]
    p.materials["bgm"] = ["ame_no_yoru", "matsuri", "kokoro", "silence"]
    p.materials["sfx"] = ["雨声", "蝉鸣", "灯笼熄灭", "心跳"]
    return p


def route_demo_project() -> Project:
    project = demo_project()
    entry, transfer, roof = project.chapters
    transfer.content += "\n\n[choice:放学后，你要去哪里？]"
    roof.title = "去屋顶找千夏"
    classroom = project.new_chapter("留在教室问玲", transfer.id)
    classroom.content = "水无月玲：你可以在祭典开始前找到她。\n她把一张画着鸟居的地图递给我。"
    ending = project.new_chapter("尾声 · 祭典前夜")
    ending.content = "两条路最终把我带回了鸟居。\n天快亮了。"
    for source, target in ((entry, transfer), (roof, ending), (classroom, ending)):
        project.add_link(source.id, target.id)
    return project


# 供 UI 使用的常量
# 对话插入格式,可切换三种样式(「」内置 / 「」外置 / 无引号)
DIALOGUE_STYLES = {
    "inner": ("引号内置", "{name}:「」"),
    "outer": ("引号外置", "「{name}」:「」"),
    "plain": ("无引号", "{name}: "),
}
DIALOGUE_DEFAULT_STYLE = "inner"


def dialogue_template(style: str) -> str:
    return DIALOGUE_STYLES.get(style, DIALOGUE_STYLES[DIALOGUE_DEFAULT_STYLE])[1]


MATERIAL_TEMPLATE = "[{kind}:{name}]"   # 素材标记格式


def collect_subtree(chapters: list[Chapter], cid: str) -> list[Chapter]:
    """按大纲先序取出指定章节和其子孙。"""
    indexed = {chapter.id: chapter for chapter in chapters}
    if cid not in indexed:
        return []
    children: dict[str, list[str]] = {}
    for chapter in chapters:
        children.setdefault(chapter.parent, []).append(chapter.id)
    pending = [cid]
    seen = set()
    result = []
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        result.append(indexed[current])
        pending.extend(reversed(children.get(current, [])))
    return result
