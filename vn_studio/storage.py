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
章节在 JSON 中的顺序 = 大纲树先序遍历顺序(拖拽后由 UI 重排)。
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
import uuid
from dataclasses import dataclass, field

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
        return cls(id=d.get("id") or uuid.uuid4().hex,
                   parent=d.get("parent", ""),
                   title=d.get("title", "未命名章节"),
                   summary=d.get("summary", ""),
                   content=d.get("content", ""))


@dataclass
class Project:
    title: str = "未命名项目"
    characters: list[str] = field(default_factory=list)
    materials: dict = field(default_factory=lambda: {k: [] for k in MATERIAL_KINDS})
    material_files: dict = field(default_factory=dict)  # {kind: {name: 文件路径}}
    links: list[dict] = field(default_factory=list)  # 画布自由连线[{id,from,to,kind}]
    chapters: list[Chapter] = field(default_factory=list)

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
        # 追加到所属父级的末尾:找该父级的最后一个兄弟位置
        idx = len(self.chapters)
        for i, c in enumerate(self.chapters):
            if c.parent == parent:
                idx = i + 1
        self.chapters.insert(idx, ch)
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
        return list(dead)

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
            "chapters": [c.to_dict() for c in self.chapters],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        p = cls(title=d.get("title", "未命名项目"))
        p.characters = list(d.get("characters", []))
        mats = d.get("materials", {})
        p.materials = {k: list(mats.get(k, [])) for k in MATERIAL_KINDS}
        mf = d.get("material_files", {})
        p.material_files = {k: dict(v) for k, v in mf.items()}
        p.links = list(d.get("links", []))
        p.chapters = [Chapter.from_dict(c) for c in d.get("chapters", [])]
        return p


# --------------------------------------------------------------------------
# 文件读写(原子写入 + 自动 .bak 备份)
# --------------------------------------------------------------------------

def load(path: str) -> Project:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return Project.from_dict(data)


def save(project: Project, path: str) -> None:
    """原子保存:先写临时文件再替换;保留上一版为 <name>.bak。"""
    text = json.dumps(project.to_dict(), ensure_ascii=False, indent=2)
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".vnstudio_", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        if os.path.exists(path):
            try:
                os.replace(path, path + ".bak")
            except OSError:
                pass  # 备份失败不阻塞保存
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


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
    """取某章节及其全部子孙(列表按先序遍历,子树连续)。"""
    out: list[Chapter] = []
    started = False
    d0 = 0
    for c in chapters:
        if c.id == cid:
            started = True
            out.append(c)
            d0 = _depth_of(chapters, cid)
            continue
        if started:
            if _depth_of(chapters, c.id) <= d0:
                break
            out.append(c)
    return out


def _depth_of(chapters: list[Chapter], cid: str) -> int:
    cache: dict[str, int] = {}

    def depth(c: Chapter) -> int:
        if c.id in cache:
            return cache[c.id]
        d = 0 if not c.parent else depth(
            chapters[next(i for i, x in enumerate(chapters) if x.id == c.parent)]) + 1
        cache[c.id] = d
        return d

    c = chapters[next(i for i, x in enumerate(chapters) if x.id == cid)]
    return depth(c)
