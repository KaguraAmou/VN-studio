"""试玩与剧本检查对话框。"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QPlainTextEdit, QPushButton, QVBoxLayout,
)

from story import Playthrough, Story


class StoryCheckDialog(QDialog):
    def __init__(self, story: Story, entry: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("剧本检查")
        self.resize(690, 430)
        self.target = None
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("可达性入口"))
        self.entry = QComboBox()
        self.entry.addItem("项目首章", next(iter(story.scenes)))
        if entry != next(iter(story.scenes)):
            self.entry.addItem("当前章节", entry)
        top.addWidget(self.entry, 1)
        layout.addLayout(top)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        self.items = QListWidget()
        self.items.setWordWrap(True)
        layout.addWidget(self.items, 1)
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.jump = QPushButton("定位到编辑器")
        close = QPushButton("关闭")
        buttons.addWidget(self.jump)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.jump.clicked.connect(self._jump)
        close.clicked.connect(self.reject)
        self.items.currentItemChanged.connect(lambda *_: self._update_jump())
        self.items.itemDoubleClicked.connect(lambda *_: self._jump())
        self.entry.currentIndexChanged.connect(lambda: self._fill(story))
        self._fill(story)

    def _fill(self, story):
        self.items.clear()
        issues = story.diagnostics(self.entry.currentData())
        errors = sum(issue.severity == "error" for issue in issues)
        self.summary.setText(f"{errors} 处错误 · {len(issues) - errors} 条提醒" if issues else "未发现剧本问题")
        for issue in sorted(issues, key=lambda item: item.severity != "error"):
            scene = story.scenes.get(issue.chapter_id)
            where = f"{scene.chapter.title} · 第 {issue.line} 行" if scene else "项目"
            severity = "错误" if issue.severity == "error" else "提醒"
            item = QListWidgetItem(f"{severity} · {where}\n{issue.message}")
            if scene:
                item.setData(Qt.ItemDataRole.UserRole, (issue.chapter_id, issue.line))
            self.items.addItem(item)
        self.items.setCurrentRow(0)
        self._update_jump()

    def _update_jump(self):
        item = self.items.currentItem()
        self.jump.setEnabled(bool(item and item.data(Qt.ItemDataRole.UserRole)))

    def _jump(self):
        item = self.items.currentItem()
        if item and (target := item.data(Qt.ItemDataRole.UserRole)):
            self.target = target
            self.accept()


class PlayDialog(QDialog):
    def __init__(self, story: Story, current: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("剧本试玩")
        self.resize(650, 435)
        self.story = story
        self.run = None
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("起点"))
        self.entry = QComboBox()
        first = next(iter(story.scenes))
        self.entry.addItem("项目首章", first)
        if current != first:
            self.entry.addItem("当前章节", current)
            self.entry.setCurrentIndex(1)
        top.addWidget(self.entry, 1)
        layout.addLayout(top)
        self.context = QLabel()
        self.context.setTextFormat(Qt.TextFormat.PlainText)
        self.context.setWordWrap(True)
        layout.addWidget(self.context)
        self.text = QPlainTextEdit()
        self.text.setObjectName("storyReading")
        self.text.setReadOnly(True)
        layout.addWidget(self.text, 1)
        self.options = QListWidget()
        self.options.setWordWrap(True)
        self.options.setMaximumHeight(125)
        layout.addWidget(self.options)
        row = QHBoxLayout()
        self.restart = QPushButton("重新开始")
        self.back = QPushButton("上一步")
        self.advance = QPushButton("继续")
        self.advance.setDefault(True)
        row.addWidget(self.restart)
        row.addStretch()
        row.addWidget(self.back)
        row.addWidget(self.advance)
        layout.addLayout(row)
        self.restart.clicked.connect(self._start)
        self.back.clicked.connect(self._back)
        self.advance.clicked.connect(self._advance)
        self.options.itemActivated.connect(lambda *_: self._advance())
        self.entry.currentIndexChanged.connect(self._start)
        self._start()

    def _start(self):
        entry = self.entry.currentData()
        errors = [issue for issue in self.story.diagnostics(scope=self.story.reachable((entry,)))
                  if issue.severity == "error"]
        if errors:
            self.run = None
            self.context.setText("当前路线有需要修复的问题")
            self.text.setPlainText("\n".join(issue.message for issue in errors[:5])
                                   + "\n\n在「剧本 → 剧本检查」中可以定位到原文。")
            self.options.hide()
            self.back.setEnabled(False)
            self.advance.setEnabled(False)
            return
        self.run = Playthrough(self.story, entry)
        self._render()

    def _render(self):
        scene = self.run.scene
        beat = self.run.beat
        self.context.setText(scene.chapter.title + (f" · 第 {beat.line} 行" if beat else ""))
        self.options.clear()
        self.options.setVisible(bool(beat and beat.kind == "choice"))
        if beat is None:
            text = "此路线已结束。"
        elif beat.kind == "choice":
            text = beat.text or "请选择接下来的路线。"
            for cid in scene.options:
                item = QListWidgetItem(self.story.scenes[cid].chapter.title)
                item.setData(Qt.ItemDataRole.UserRole, cid)
                self.options.addItem(item)
            self.options.setCurrentRow(0)
        elif beat.kind == "say":
            text = f"{beat.speaker}\n\n{beat.text}" if beat.speaker else beat.text
        else:
            kind = {"bg": "背景", "bgm": "音乐", "sfx": "音效"}[beat.kind]
            text = f"{kind} · {beat.text}"
        self.text.setPlainText(text)
        self.back.setEnabled(bool(self.run.history))
        self.advance.setEnabled(beat is not None)
        self.advance.setText("选择路线" if self.options.count() else "继续")

    def _back(self):
        self.run.back()
        self._render()

    def _advance(self):
        if self.run and self.run.beat:
            item = self.options.currentItem()
            self.run.advance(item.data(Qt.ItemDataRole.UserRole) if item else None)
            self._render()
