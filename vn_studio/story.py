"""共享剧本语法和路线解析，不依赖 Qt。"""
from __future__ import annotations

import re
from pathlib import Path
from collections import defaultdict, deque
from dataclasses import dataclass

from storage import Chapter, Project

_CHOICE = re.compile(r"\[choice(?::(.*))?\]")
_MATERIAL = re.compile(r"\[(bg|bgm|sfx):(.+)\]")
_QUOTED = re.compile(r"(?:「([^」]+)」|([^:：]+))\s*[:：]\s*「(.*)」")
_PLAIN = re.compile(r"([^:：]+)\s*[:：]\s*(.*)")


@dataclass(frozen=True)
class Beat:
    line: int
    kind: str
    text: str
    speaker: str = ""


def parse_script(content: str, characters=()) -> tuple[Beat, ...]:
    roles = set(characters)
    beats = []
    for number, raw in enumerate(content.split("\n"), 1):
        text = raw.strip()
        if not text:
            continue
        if match := _CHOICE.fullmatch(text):
            beat = Beat(number, "choice", (match[1] or "").strip())
        elif (match := _MATERIAL.fullmatch(text)) and match[2].strip():
            beat = Beat(number, match[1], match[2].strip())
        elif re.match(r"\[(?:choice|bg|bgm|sfx)(?=[:\]\s]|$)", text):
            beat = Beat(number, "invalid", text)
        elif (match := _QUOTED.fullmatch(text)) and not text.startswith("["):
            beat = Beat(number, "say", match[3], (match[1] or match[2]).strip())
        elif (match := _PLAIN.fullmatch(text)) and match[1].strip() in roles:
            beat = Beat(number, "say", match[2], match[1].strip())
        else:
            beat = Beat(number, "say", text)
        beats.append(beat)
    return tuple(beats)


@dataclass(frozen=True)
class Issue:
    severity: str
    chapter_id: str
    line: int
    message: str


@dataclass(frozen=True)
class Scene:
    chapter: Chapter
    beats: tuple[Beat, ...]
    options: tuple[str, ...]
    next_id: str | None


class Story:
    def __init__(self, project: Project):
        self.scenes: dict[str, Scene] = {}
        self.issues: list[Issue] = []
        ids = {chapter.id for chapter in project.chapters}
        children = defaultdict(list)
        for chapter in project.chapters:
            children[chapter.parent].append(chapter.id)
        explicit = defaultdict(list)
        for link in project.links if project.use_canvas_flow else ():
            if link.get("kind", "flow") != "flow":
                continue
            source, target = link.get("from"), link.get("to")
            if source not in ids or target not in ids:
                self.issues.append(Issue("error", source if source in ids else "", 1,
                                         "画布连线指向不存在的章节。"))
            elif target not in explicit[source]:
                explicit[source].append(target)
        for chapter in project.chapters:
            cid = chapter.id
            beats = parse_script(chapter.content, project.characters)
            markers = [beat for beat in beats if beat.kind == "choice"]
            options = ()
            next_id = None
            if markers:
                # 保留旧项目的子章节顺序，再加入画布上画出的额外路线。
                options = tuple(dict.fromkeys(children[cid] + explicit[cid]))
                if not options:
                    self.issues.append(Issue("error", cid, markers[0].line,
                                             "选择肢没有选项。请添加子章节或画布连线。"))
                if len(markers) > 1:
                    self.issues.append(Issue("error", cid, markers[1].line,
                                             "一个章节只能有一个选择肢。请拆成多个章节。"))
                if markers[0] != beats[-1]:
                    self.issues.append(Issue("error", cid, markers[0].line,
                                             "选择肢必须放在章节最后。请把后续内容移入选项章节。"))
            elif len(explicit[cid]) == 1:
                next_id = explicit[cid][0]
            elif len(explicit[cid]) > 1:
                self.issues.append(Issue("error", cid, 1,
                                         "画布有多条出线。请在正文末尾插入 [choice]。"))
            for beat in beats:
                if beat.kind == "invalid":
                    self.issues.append(Issue("error", cid, beat.line, "标记格式不完整。"))
                elif beat.kind in ("bg", "bgm", "sfx"):
                    asset = project.material_file(beat.kind, beat.text)
                    if asset:
                        try:
                            available = Path(asset).is_file()
                        except (OSError, ValueError):
                            available = False
                        if not available:
                            self.issues.append(Issue("warning", cid, beat.line,
                                                     f"找不到素材「{beat.text}」关联的文件。"))
                    elif beat.text not in project.materials.get(beat.kind, []):
                        self.issues.append(Issue("warning", cid, beat.line,
                                                 f"素材「{beat.text}」未登记到素材库。"))
            self.scenes[cid] = Scene(chapter, beats, options, next_id)
        self._check_silent_loops()

    def _check_silent_loops(self):
        visited = set()
        for start in self.scenes:
            trail = set()
            cid = start
            while cid is not None and cid not in visited:
                if cid in trail:
                    self.issues.append(Issue("error", cid, 1, "存在没有对白或选择的自动跳转循环。"))
                    break
                scene = self.scenes[cid]
                if any(beat.kind in ("say", "choice") for beat in scene.beats):
                    break
                trail.add(cid)
                cid = scene.next_id
            visited.update(trail)

    def reachable(self, start_ids) -> set[str]:
        pending = deque(start_ids)
        seen = set()
        while pending:
            cid = pending.popleft()
            if cid in seen or cid not in self.scenes:
                continue
            seen.add(cid)
            scene = self.scenes[cid]
            pending.extend(scene.options)
            if scene.next_id:
                pending.append(scene.next_id)
        return seen

    def diagnostics(self, entry=None, scope=None) -> list[Issue]:
        ids = set(self.scenes) if scope is None else set(scope)
        issues = [issue for issue in self.issues if not issue.chapter_id or issue.chapter_id in ids]
        if entry:
            unreachable = ids - self.reachable((entry,))
            issues.extend(Issue("warning", cid, 1, "从所选入口无法到达此章节。")
                          for cid in self.scenes if cid in unreachable)
        return issues


class Playthrough:
    """逐条推进，保存当前位置用于回退。"""

    def __init__(self, story: Story, entry: str):
        self.story = story
        self.entry = entry
        self.restart()

    def restart(self):
        self.chapter_id, self.index = self.entry, 0
        self.history: list[tuple[str, int]] = []
        self._settle()

    @property
    def scene(self) -> Scene:
        return self.story.scenes[self.chapter_id]

    @property
    def beat(self) -> Beat | None:
        beats = self.scene.beats
        return beats[self.index] if self.index < len(beats) else None

    def _settle(self):
        seen = set()
        while self.beat is None and self.scene.next_id:
            if self.chapter_id in seen:
                raise ValueError("空章节循环")
            seen.add(self.chapter_id)
            self.chapter_id, self.index = self.scene.next_id, 0

    def advance(self, option: str | None = None):
        beat = self.beat
        if beat is None:
            return
        if beat.kind == "choice" and option not in self.scene.options:
            raise ValueError("请选择有效分支")
        self.history.append((self.chapter_id, self.index))
        if beat.kind == "choice":
            self.chapter_id, self.index = option, 0
        else:
            self.index += 1
        self._settle()

    def back(self):
        if self.history:
            self.chapter_id, self.index = self.history.pop()
