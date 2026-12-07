"""MCP catalog and per-project activity dock."""
from __future__ import annotations

import sqlite3
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QLabel, QListWidget, QListWidgetItem, QPushButton, QTabWidget, QVBoxLayout, QWidget,
)

from mcp_activity import Activity, READ_TOOLS, RECENT_LIMIT, WRITE_TOOLS, recent_activity
from storage import Project


class McpPanel(QWidget):
    chapter_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.filepath: str | None = None
        self._entries: list[tuple[Activity, str]] = []
        self._chapter_ids: set[str] = set()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        tabs = QTabWidget(self)
        layout.addWidget(tabs)

        activity_page = QWidget(tabs)
        activity_layout = QVBoxLayout(activity_page)
        self.status = self._hint()
        self.status.setAccessibleName("MCP 活动状态")
        activity_layout.addWidget(self.status)
        self.activity_list = QListWidget(activity_page)
        self.activity_list.setAccessibleName("当前项目的 MCP 写入记录")
        self.activity_list.setSpacing(2)
        self.activity_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.activity_list.currentItemChanged.connect(self._update_jump)
        self.activity_list.itemActivated.connect(self._jump_to_chapter)
        activity_layout.addWidget(self.activity_list, 1)
        self.jump = QPushButton("定位章节", activity_page)
        self.jump.setEnabled(False)
        self.jump.clicked.connect(lambda: self._jump_to_chapter(self.activity_list.currentItem()))
        activity_layout.addWidget(self.jump)
        tabs.addTab(activity_page, "项目活动")

        tools_page = QWidget(tabs)
        tools_layout = QVBoxLayout(tools_page)
        intro = self._hint()
        intro.setText("在 Codex 或 Antigravity 中配置 VN Studio MCP 后，可通过 Agent 调用以下工具。")
        tools_layout.addWidget(intro)
        self.tool_list = QListWidget(tools_page)
        self.tool_list.setAccessibleName("VN Studio MCP 工具")
        self.tool_list.setSpacing(2)
        self.tool_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for tools, mode in ((READ_TOOLS, "读取"), (WRITE_TOOLS, "写入")):
            for tool, label in tools.items():
                self.tool_list.addItem(f"{label} · {mode}\n{tool}")
        tools_layout.addWidget(self.tool_list, 1)
        tabs.addTab(tools_page, "可用工具")
        self.setMinimumSize(270, 290)

    def _hint(self) -> QLabel:
        label = QLabel(self)
        label.setObjectName("hint")
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        return label

    def refresh(self, filepath: str | None, project: Project, *, pending: bool = False):
        if filepath != self.filepath:
            self.filepath = filepath
            self._entries = []
            self.activity_list.clear()
        events = []
        if not filepath:
            message = "先保存项目。Agent 写入后，记录会显示在这里。"
        else:
            try:
                events = recent_activity(filepath)
            except (OSError, sqlite3.Error, ValueError):
                self.status.setText("暂时无法读取 MCP 活动，面板会自动重试。")
                return
            if pending:
                message = "磁盘有更新。桌面草稿仍未保存，正文尚未合并。"
            elif events:
                message = f"当前项目的成功写入（最多 {RECENT_LIMIT} 条）"
            else:
                message = "当前项目暂无 MCP 写入记录。"
        self.status.setText(message)
        titles = {chapter.id: chapter.title for chapter in project.chapters}
        entries = [(event, titles.get(event.chapter_id, "")) for event in events]
        self._chapter_ids = set(titles)
        if entries == self._entries:
            self._update_jump(self.activity_list.currentItem())
            return
        selected = self.activity_list.currentItem()
        selected_id = selected.data(Qt.ItemDataRole.UserRole + 1) if selected else None
        scroll = self.activity_list.verticalScrollBar()
        position = scroll.value()
        self._entries = entries
        self.activity_list.clear()
        for event, title in entries:
            time = datetime.fromisoformat(event.time).astimezone().strftime("%m-%d %H:%M:%S")
            operation = WRITE_TOOLS.get(event.tool, event.tool)
            if event.count is not None:
                operation += f"（{event.count} 项）"
            if title:
                operation += f" · {' '.join(title.split())}"
            item = QListWidgetItem(f"{operation}\n{time}", self.activity_list)
            item.setToolTip(event.tool)
            item.setData(Qt.ItemDataRole.UserRole, event.chapter_id)
            item.setData(Qt.ItemDataRole.UserRole + 1, event.id)
            if event.id == selected_id:
                self.activity_list.setCurrentItem(item)
        scroll.setValue(position)
        self._update_jump(self.activity_list.currentItem())

    def _chapter_for(self, item: QListWidgetItem | None) -> str | None:
        chapter_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        return chapter_id if chapter_id in self._chapter_ids else None

    def _update_jump(self, item: QListWidgetItem | None, previous=None):
        self.jump.setEnabled(self._chapter_for(item) is not None)

    def _jump_to_chapter(self, item: QListWidgetItem | None):
        if chapter_id := self._chapter_for(item):
            self.chapter_requested.emit(chapter_id)
