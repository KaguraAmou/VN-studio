"""VN Studio —— storage.py 数据模型单元测试。

运行: python -m pytest tests/ -v
依赖: pytest (pip install pytest)
"""
from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from storage import (  # noqa: E402
    LoadError, Project, VERSION, collect_subtree, load, save,
)


# --------------------------------------------------------------------------
# Chapter / Project 数据模型
# --------------------------------------------------------------------------

def test_chapter_roundtrip():
    p = Project(title="测试项目")
    ch = p.new_chapter("第一章")
    ch.summary = "摘要"
    ch.content = "正文"
    d = p.to_dict()
    p2 = Project.from_dict(d)
    assert p2.title == "测试项目"
    assert len(p2.chapters) == 1
    assert p2.chapters[0].title == "第一章"
    assert p2.chapters[0].summary == "摘要"
    assert p2.chapters[0].content == "正文"
    assert p2.chapters[0].id == ch.id


def test_version_is_emitted():
    d = Project().to_dict()
    assert d["version"] == VERSION


def test_from_dict_missing_fields_have_defaults():
    p = Project.from_dict({})
    assert p.title == "未命名项目"
    assert p.characters == []
    assert p.chapters == []
    assert p.links == []


def test_from_dict_unsupported_version_raises():
    with pytest.raises(ValueError, match="版本"):
        Project.from_dict({"version": VERSION + 99})


def test_from_dict_non_dict_raises():
    with pytest.raises(ValueError):
        Project.from_dict("not a dict")


def test_from_dict_tolerates_wrong_field_types():
    # 损坏但可容忍的数据:字段类型错误不应崩溃
    p = Project.from_dict({
        "version": VERSION,
        "title": 123,
        "characters": "oops",
        "materials": None,
        "material_files": "bad",
        "links": [None, "x"],
    })
    assert p.title == "123"
    assert p.characters == []
    assert p.materials == {"bg": [], "bgm": [], "sfx": []}
    assert p.links == []


def test_new_chapter_order_and_parent():
    p = Project()
    a = p.new_chapter("A")
    b = p.new_chapter("B", parent=a.id)
    c = p.new_chapter("C")
    assert [x.title for x in p.chapters] == ["A", "B", "C"]
    assert b.parent == a.id


def test_remove_chapter_removes_descendants():
    p = Project()
    a = p.new_chapter("A")
    b = p.new_chapter("B", parent=a.id)
    c = p.new_chapter("C", parent=b.id)
    d = p.new_chapter("D")
    p.add_link(a.id, d.id)
    dead = p.remove_chapter(a.id)
    assert set(dead) == {a.id, b.id, c.id}
    assert [x.title for x in p.chapters] == ["D"]
    assert p.links == []


def test_character_and_material_ops():
    p = Project()
    assert p.add_character("  林晚  ")
    assert p.characters == ["林晚"]
    assert not p.add_character("林晚")     # 重复
    assert not p.add_character("   ")
    assert p.remove_character("林晚")
    assert p.add_material("bg", "教室")
    assert p.add_material("bg", "教室") is False  # 重复
    assert p.add_material("badkind", "x") is False  # 非法类别
    p.set_material_file("bg", "教室", "C:/x.png")
    assert p.material_file("bg", "教室") == "C:/x.png"
    assert p.remove_material("bg", "教室")
    assert p.material_file("bg", "教室") == ""


def test_links():
    p = Project()
    assert p.add_link("a", "b")
    assert not p.add_link("a", "b")   # 同向重复
    assert not p.add_link("a", "a")   # 自环
    assert p.remove_link(p.links[0]["id"])


# --------------------------------------------------------------------------
# collect_subtree
# --------------------------------------------------------------------------

def test_collect_subtree_returns_contiguous_children():
    p = Project()
    a = p.new_chapter("A")
    b = p.new_chapter("B", parent=a.id)
    c = p.new_chapter("C", parent=b.id)
    # 无同层干扰项,确保子树连续
    sub = collect_subtree(p.chapters, a.id)
    assert [x.id for x in sub] == [a.id, b.id, c.id]


def test_collect_subtree_unknown_id_returns_empty():
    p = Project()
    p.new_chapter("A")
    assert collect_subtree(p.chapters, "nope") == []


# --------------------------------------------------------------------------
# load / save(原子写入 + 备份 + 防御)
# --------------------------------------------------------------------------

def test_save_and_load_roundtrip(tmp_path):
    path = str(tmp_path / "proj.json")
    p = Project(title="往返")
    p.new_chapter("第一章")
    save(p, path)
    assert os.path.exists(path)
    loaded = load(path)
    assert loaded.title == "往返"
    assert len(loaded.chapters) == 1


def test_save_creates_bak(tmp_path):
    path = str(tmp_path / "proj.json")
    save(Project(title="v1"), path)
    save(Project(title="v2"), path)
    assert os.path.exists(path + ".bak")
    assert json.load(open(path + ".bak", encoding="utf-8"))["title"] == "v1"


def test_load_corrupt_json_raises(tmp_path):
    path = str(tmp_path / "bad.json")
    with open(path, "w", encoding="utf-8") as f:
        f.write("{ not json !")
    with pytest.raises(LoadError):
        load(path)


def test_load_unsupported_version_raises(tmp_path):
    path = str(tmp_path / "v99.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"version": 99, "title": "x"}, f)
    with pytest.raises(LoadError):
        load(path)


def test_load_falls_back_to_bak(tmp_path):
    path = str(tmp_path / "proj.json")
    # 第一次 save:创建文件
    save(Project(title="v1"), path)
    # 第二次 save:创建 .bak(v1 的备份)
    save(Project(title="好版本"), path)
    with open(path, "w", encoding="utf-8") as f:
        f.write("corrupted!!!")
    loaded = load(path)   # 原始文件损坏 → 自动回退 .bak(存的是 v1)
    assert loaded.title == "v1"


def test_failed_replace_leaves_original_and_backup_readable(tmp_path, monkeypatch):
    path = tmp_path / "project.json"
    save(Project(title="现有版本"), path)
    original_replace = os.replace

    def reject_main(source, destination):
        if destination == str(path):
            raise PermissionError("目标不可写")
        return original_replace(source, destination)

    monkeypatch.setattr(os, "replace", reject_main)
    with pytest.raises(PermissionError):
        save(Project(title="新版本"), path)
    assert load(path).title == "现有版本"
    assert load(str(path) + ".bak").title == "现有版本"
    assert not list(tmp_path.glob(".vnstudio_*.tmp"))


def test_recovered_backup_is_preserved_when_saving(tmp_path):
    path = tmp_path / "project.json"
    backup = tmp_path / "project.json.bak"
    save(Project(title="可读备份"), backup)
    path.write_bytes(b"\xff invalid encoding")
    loaded = load(path)
    assert loaded.backup_recovery_path
    loaded.title = "继续写作"
    save(loaded, path)
    assert not loaded.backup_recovery_path
    assert load(path).title == "继续写作"
    assert load(backup).title == "可读备份"


def test_legacy_subtree_order_and_canvas_setting():
    project = Project.from_dict({"chapters": [
        {"id": "parent"}, {"id": "sibling", "parent": False}, {"id": "child", "parent": "parent"},
    ], "links": [{"id": "link", "from": "parent", "to": "sibling"}]})
    assert [chapter.id for chapter in project.chapters] == ["parent", "child", "sibling"]
    assert project.chapters[-1].parent == ""
    assert not project.use_canvas_flow
    assert Project().use_canvas_flow
    assert not Project.from_dict(project.to_dict()).use_canvas_flow


@pytest.mark.parametrize("chapters", ["broken", [{"id": "a", "parent": "a"}],
                                    [{"id": "a"}, {"id": "a"}]])
def test_structurally_invalid_chapters_are_rejected(chapters):
    with pytest.raises(ValueError):
        Project.from_dict({"chapters": chapters})
