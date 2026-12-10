"""An editable writing reference dock, independent of the chapter tree."""
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QFrame, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
    QSplitter, QStackedWidget, QVBoxLayout, QWidget,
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
        self.pages = QStackedWidget(self)
        layout.addWidget(self.pages, 1)

        self.editor_page = QWidget(self.pages)
        editor_layout = QVBoxLayout(self.editor_page)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        toolbar = QHBoxLayout()
        toolbar.addWidget(self._button("＋ 新条目", self.add_entry))
        self.up = self._button("上移", lambda: self.move_entry(-1))
        self.down = self._button("下移", lambda: self.move_entry(1))
        toolbar.addWidget(self.up)
        toolbar.addWidget(self.down)
        toolbar.addStretch()
        toolbar.addWidget(self._button("简洁写作", window.toggle_concise_mode))
        toolbar.addWidget(self._button("小窗 / 停靠", window.toggle_outline_float))
        editor_layout.addLayout(toolbar)
        self.follow = QCheckBox("只看当前章节及全局条目")
        self.follow.setChecked(True)
        self.follow.toggled.connect(lambda _: self.refresh())
        editor_layout.addWidget(self.follow)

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
        editor_layout.addWidget(split, 1)
        self.hint = QLabel()
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setWordWrap(True)
        editor_layout.addWidget(self.hint)
        self.pages.addWidget(self.editor_page)

        self.reference_page = QWidget(self.pages)
        reference_layout = QVBoxLayout(self.reference_page)
        reference_layout.setContentsMargins(4, 8, 4, 4)
        self.reference_selector = QComboBox(self.reference_page)
        self.reference_selector.setAccessibleName("当前章节的写作提示")
        self.reference_selector.currentIndexChanged.connect(self._select_reference)
        reference_layout.addWidget(self.reference_selector)
        self.reference_title = QLabel(self.reference_page)
        self.reference_title.setObjectName("title")
        self.reference_title.setWordWrap(True)
        self.reference_title.setTextFormat(Qt.TextFormat.PlainText)
        reference_layout.addWidget(self.reference_title)
        self.reference_text = QPlainTextEdit(self.reference_page)
        self.reference_text.setAccessibleName("写作参照内容")
        self.reference_text.setReadOnly(True)
        self.reference_text.setPlaceholderText("为当前章节添加一条写作提示，它会显示在这里。")
        self.reference_text.setFrameShape(QFrame.Shape.NoFrame)
        reference_layout.addWidget(self.reference_text, 1)
        self.reference_hint = QLabel(self.reference_page)
        self.reference_hint.setObjectName("hint")
        self.reference_hint.setWordWrap(True)
        self.reference_hint.setTextFormat(Qt.TextFormat.PlainText)
        reference_layout.addWidget(self.reference_hint)
        self.edit_reference = self._button("打开大纲管理", self._edit_reference)
        reference_layout.addWidget(self.edit_reference)
        self.pages.addWidget(self.reference_page)
        self.compact = False
        self._saved_follow = None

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
        self._refresh_reference(visible, self.entry.id if self.entry else None)

    def set_compact(self, compact: bool):
        if compact == self.compact:
            return
        self.compact = compact
        self.pages.setCurrentWidget(self.reference_page if compact else self.editor_page)
        if compact:
            self._saved_follow = self.follow.isChecked()
            self.follow.setChecked(True)
            self.refresh()
        elif self._saved_follow is not None:
            saved_follow, self._saved_follow = self._saved_follow, None
            self.follow.setChecked(saved_follow)
            self.refresh()

    def _refresh_reference(self, entries, selected_id):
        selected = selected_id or (entries[0].id if entries else None)
        with QSignalBlocker(self.reference_selector):
            self.reference_selector.clear()
            for entry in entries:
                title = entry.title or "未命名条目"
                chapter = self.window.project.chapter_by_id(entry.chapter_id)
                scope = chapter.title if chapter else "全局"
                self.reference_selector.addItem(f"{title}  ·  {scope}", entry.id)
            index = self.reference_selector.findData(selected)
            self.reference_selector.setCurrentIndex(index if index >= 0 else (0 if entries else -1))
        entry = next((item for item in entries if item.id == self.reference_selector.currentData()), None)
        self.reference_title.setText(entry.title if entry else "本章节暂无写作提示")
        self.reference_text.setPlainText(entry.text if entry else "")
        chapter = self.window.project.chapter_by_id(self.chapter_id)
        self.reference_hint.setText(f"参照章节：{chapter.title}" if chapter else "显示全局写作提示")
        self.edit_reference.setEnabled(True)

    def _select_reference(self, index):
        entry_id = self.reference_selector.itemData(index) if index >= 0 else None
        if not entry_id:
            return
        row = next((i for i in range(self.entries.count())
                    if self.entries.item(i).data(Qt.ItemDataRole.UserRole) == entry_id), -1)
        if row >= 0:
            self.entries.setCurrentRow(row)

    def _edit_reference(self):
        self.window.exit_concise_mode(show_outline=True)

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
        if entry:
            index = self.reference_selector.findData(entry.id)
            if index >= 0 and index != self.reference_selector.currentIndex():
                with QSignalBlocker(self.reference_selector):
                    self.reference_selector.setCurrentIndex(index)
            self.reference_title.setText(entry.title or "未命名条目")
            self.reference_text.setPlainText(entry.text)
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
            self.reference_title.setText(text or "未命名条目")
            index = self.reference_selector.findData(self.entry.id)
            if index >= 0:
                chapter = self.window.project.chapter_by_id(self.entry.chapter_id)
                scope = chapter.title if chapter else "全局"
                self.reference_selector.setItemText(index, f"{text or '未命名条目'}  ·  {scope}")
            self._label(self.entries.currentItem(), self.entry)
            self._changed()

    def _edit_text(self):
        if self.entry and not self.loading:
            self.entry.text = self.text.toPlainText()
            self.reference_text.setPlainText(self.entry.text)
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
