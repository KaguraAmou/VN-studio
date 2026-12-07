"""An editable writing reference dock, independent of the chapter tree."""
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
    QSplitter, QVBoxLayout, QWidget,
)


class OutlinePanel(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.entry = None
        self.chapter_id = None
        self.loading = False
        self.setMinimumWidth(280)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        toolbar = QHBoxLayout()
        toolbar.addWidget(self._button("＋ 新条目", self.add_entry))
        self.up = self._button("上移", lambda: self.move_entry(-1))
        self.down = self._button("下移", lambda: self.move_entry(1))
        toolbar.addWidget(self.up)
        toolbar.addWidget(self.down)
        toolbar.addStretch()
        toolbar.addWidget(self._button("小窗 / 停靠", window.toggle_outline_float))
        layout.addLayout(toolbar)
        self.follow = QCheckBox("只看当前章节及全局条目")
        self.follow.setChecked(True)
        self.follow.toggled.connect(lambda _: self.refresh())
        layout.addWidget(self.follow)

        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        self.entries = QListWidget()
        self.entries.setAccessibleName("写作大纲条目")
        self.entries.setMinimumHeight(72)
        self.entries.currentItemChanged.connect(self._select_entry)
        split.addWidget(self.entries)
        details = QWidget()
        detail_layout = QVBoxLayout(details)
        detail_layout.setContentsMargins(0, 4, 0, 0)
        fields = QFormLayout()
        self.title = QLineEdit()
        self.title.setAccessibleName("大纲条目标题")
        self.title.setPlaceholderText("给这个情节点起个名字")
        self.title.textChanged.connect(self._edit_title)
        fields.addRow("标题", self.title)
        self.chapter = QComboBox()
        self.chapter.setAccessibleName("关联章节")
        self.chapter.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.chapter.currentIndexChanged.connect(self._edit_chapter)
        fields.addRow("章节", self.chapter)
        detail_layout.addLayout(fields)
        self.text = QPlainTextEdit()
        self.text.setAccessibleName("写作提示")
        self.text.setPlaceholderText("写下目标、关键情节、伏笔或下一段的写作提示…")
        self.text.textChanged.connect(self._edit_text)
        detail_layout.addWidget(self.text, 1)
        actions = QHBoxLayout()
        self.jump = self._button("定位章节", self._jump)
        self.delete = self._button("删除条目", self._delete)
        actions.addWidget(self.jump)
        actions.addStretch()
        actions.addWidget(self.delete)
        detail_layout.addLayout(actions)
        split.addWidget(details)
        split.setSizes([145, 420])
        layout.addWidget(split, 1)
        self.hint = QLabel()
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

    @staticmethod
    def _button(text, callback):
        button = QPushButton(text)
        button.clicked.connect(callback)
        return button

    def set_current_chapter(self, chapter_id):
        self.chapter_id = chapter_id
        self.refresh(prefer_chapter=True)

    def refresh(self, selected_id=None, *, prefer_chapter=False):
        project = self.window.project
        if selected_id is None and self.entry:
            selected_id = self.entry.id
        entries = project.outline
        visible = [entry for entry in entries if not self.follow.isChecked()
                   or not entry.chapter_id or entry.chapter_id == self.chapter_id]
        linked = [entry for entry in visible if entry.chapter_id and entry.chapter_id == self.chapter_id]
        if prefer_chapter and linked:
            selected_id = linked[0].id
        row = next((index for index, entry in enumerate(visible) if entry.id == selected_id), 0)
        with QSignalBlocker(self.entries):
            self.entries.clear()
            for entry in visible:
                item = QListWidgetItem()
                item.setData(Qt.ItemDataRole.UserRole, entry.id)
                self._label(item, entry)
                self.entries.addItem(item)
            if visible:
                self.entries.setCurrentRow(row)
        self._select_entry(self.entries.currentItem())
        chapter = project.chapter_by_id(self.chapter_id)
        if not entries:
            self.hint.setText("添加全局条目，或把写作提示关联到当前章节。")
        elif self.follow.isChecked() and chapter:
            self.hint.setText(f"当前章节：{chapter.title} · {len(linked)} 条专属提示")
        else:
            self.hint.setText(f"显示 {len(visible)} / {len(entries)} 条")

    def _label(self, item, entry):
        chapter = self.window.project.chapter_by_id(entry.chapter_id)
        title = entry.title or "未命名条目"
        scope = chapter.title if chapter else "全局"
        item.setText(f"{title}  ·  {scope}")
        item.setToolTip(f"{title}\n{scope}")

    def _select_entry(self, current, previous=None):
        project = self.window.project
        entry_id = current.data(Qt.ItemDataRole.UserRole) if current else None
        self.entry = next((entry for entry in project.outline if entry.id == entry_id), None)
        entry = self.entry
        self.loading = True
        try:
            self.title.setText(entry.title if entry else "")
            self.chapter.clear()
            self.chapter.addItem("全局 · 所有章节", "")
            paths = {"": ""}
            for chapter in project.chapters:
                parent_path = paths.get(chapter.parent, "")
                chapter_path = f"{parent_path} / {chapter.title}" if parent_path else chapter.title
                paths[chapter.id] = chapter_path
                self.chapter.addItem(chapter_path, chapter.id)
            self.chapter.setCurrentIndex(self.chapter.findData(entry.chapter_id) if entry else 0)
            self.text.setPlainText(entry.text if entry else "")
        finally:
            self.loading = False
        for widget in (self.title, self.chapter, self.text, self.delete):
            widget.setEnabled(entry is not None)
        self.jump.setEnabled(bool(entry and entry.chapter_id))
        self.up.setEnabled(self.entries.currentRow() > 0)
        self.down.setEnabled(entry is not None and self.entries.currentRow() < self.entries.count() - 1)

    def _changed(self):
        self.window.dirty = True
        self.window._update_window()

    def _edit_title(self, text):
        if self.entry and not self.loading:
            self.entry.title = text
            self._label(self.entries.currentItem(), self.entry)
            self._changed()

    def _edit_text(self):
        if self.entry and not self.loading:
            self.entry.text = self.text.toPlainText()
            self._changed()

    def _edit_chapter(self, index):
        if self.entry and not self.loading and index >= 0:
            self.entry.chapter_id = self.chapter.itemData(index)
            self._changed()
            if self.entry.chapter_id and self.entry.chapter_id != self.chapter_id:
                self.follow.setChecked(False)
            self.refresh()

    def add_entry(self):
        entry = self.window.project.new_outline_entry("新条目", chapter_id=self.chapter_id or "")
        self._changed()
        self.refresh(entry.id)
        self.title.setFocus()
        self.title.selectAll()

    def move_entry(self, step):
        row = self.entries.currentRow() + step
        neighbor = self.entries.item(row) if row >= 0 else None
        if not self.entry or neighbor is None:
            return
        entries = self.window.project.outline
        neighbor_id = neighbor.data(Qt.ItemDataRole.UserRole)
        index = next(index for index, entry in enumerate(entries) if entry.id == neighbor_id)
        entries.remove(self.entry)
        entries.insert(index, self.entry)
        selected = self.entry.id
        self._changed()
        self.refresh(selected)

    def _jump(self):
        if self.entry and self.entry.chapter_id:
            self.window.open_chapter(self.entry.chapter_id)
            self.window.editor.setFocus()

    def _delete(self):
        if self.entry and QMessageBox.question(self, "删除大纲条目", f"删除「{self.entry.title}」？") == QMessageBox.StandardButton.Yes:
            self.window.project.outline.remove(self.entry)
            self._changed()
            self.refresh()
