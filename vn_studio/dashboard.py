from __future__ import annotations

import os
import zlib
from datetime import datetime

from PySide6.QtCore import QEvent, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from project_library import ProjectEntry


HOME_STYLE = """
QWidget#projectHome { background: #181a20; }
QFrame#homeSidebar { background: #20222a; border-right: 1px solid #30323d; }
QLabel { background: transparent; color: #f0f1f7; }
QLabel#homeBrand { font-size: 20px; font-weight: 700; }
QLabel#homeTitle { font-size: 32px; font-weight: 700; }
QLabel#homeSection { font-size: 19px; font-weight: 700; }
QLabel#projectTitle { font-size: 15px; font-weight: 700; }
QLabel#homeMuted, QLabel#projectMeta { color: #bec1d1; font-size: 12px; }
QLabel#homeEmpty { color: #bec1d1; font-size: 15px; }
QLineEdit#projectSearch {
    background: #22252d; color: #f0f1f7; placeholder-text-color: #b1b4c7;
    border: 1px solid #404354; border-radius: 7px; padding: 7px 11px;
}
QLineEdit#projectSearch:focus { border-color: #bba8ff; }
QPushButton#homePrimary, QPushButton#homeSecondary, QPushButton#homeQuiet {
    background: #292c36; color: #eef0f7; border: 1px solid #424556;
    border-radius: 7px; padding: 8px 13px; min-height: 19px;
}
QPushButton#homePrimary { background: #bcaaff; color: #20183a; border-color: #bcaaff; font-weight: 700; }
QPushButton#homePrimary:hover { background: #d2c6ff; }
QPushButton#homeSecondary:hover, QPushButton#homeQuiet:hover { background: #363a48; }
QPushButton#homeQuiet { background: transparent; }
QPushButton#homePrimary:focus, QPushButton#homeSecondary:focus, QPushButton#homeQuiet:focus { border-color: #e2d8ff; }
QPushButton#projectCard {
    background: #242732; border: 1px solid #3a3d4e; border-radius: 10px; padding: 0;
}
QPushButton#projectCard:hover { background: #2b2e3d; border-color: #8274b7; }
QPushButton#projectCard:focus { border-color: #c5b3ff; }
QScrollArea#homeScroll, QWidget#homeResults { border: 0; background: transparent; }
"""


def _label(text: str, role: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName(role)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


class _Cover(QWidget):
    """用项目路径挑选色系，绘制可随卡片宽度伸缩的分支图案。"""

    COLORS = (
        ("#302e58", "#433c72", "#d4c8ff"),
        ("#203a46", "#2d5361", "#b1e8ee"),
        ("#432c48", "#633856", "#ffd0e4"),
        ("#233c39", "#31554b", "#b9e9d3"),
    )

    def __init__(self, path: str):
        super().__init__()
        self.setFixedHeight(88)
        self.colors = self.COLORS[zlib.crc32(os.path.normcase(path).encode()) % len(self.COLORS)]

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient = QLinearGradient(0, self.height(), self.width(), 0)
        gradient.setColorAt(0, QColor(self.colors[0]))
        gradient.setColorAt(1, QColor(self.colors[1]))
        frame = QPainterPath()
        frame.addRoundedRect(0, 0, self.width(), self.height(), 6, 6)
        painter.fillPath(frame, gradient)
        painter.setClipPath(frame)
        dots = QColor(self.colors[2])
        dots.setAlpha(40)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(dots)
        for y in range(8, self.height(), 12):
            for x in range(8, self.width(), 12):
                painter.drawEllipse(QPointF(x, y), 0.75, 0.75)
        painter.translate(self.width() / 2, self.height() / 2)
        accent = QColor(self.colors[2])
        painter.setPen(QPen(accent, 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for y in (-17, 17):
            line = QPainterPath(QPointF(-24, 0))
            line.cubicTo(-9, 0, -7, y, 9, y)
            line.lineTo(24, y)
            painter.drawPath(line)
        painter.setBrush(QColor(self.colors[1]))
        for x, y in ((-24, 0), (24, -17), (24, 17)):
            painter.drawEllipse(QPointF(x, y), 5, 5)
        painter.end()


class _Card(QPushButton):
    def __init__(self, entry: ProjectEntry):
        super().__init__()
        self.setObjectName("projectCard")
        self.setAccessibleName(entry.title)
        self.setAccessibleDescription(entry.path)
        self.setToolTip(f"{entry.title}\n{entry.path}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(173)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 9, 9, 9)
        body = QWidget(self)
        body.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(body)
        details = QVBoxLayout(body)
        details.setContentsMargins(0, 0, 0, 0)
        details.setSpacing(4)
        details.addWidget(_Cover(entry.path))
        details.addSpacing(1)
        self.title = _label(entry.title, "projectTitle")
        self.filename = _label(os.path.basename(entry.path), "projectMeta")
        self._label_text = [(self.title, entry.title), (self.filename, self.filename.text())]
        for label, _ in self._label_text:
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            details.addWidget(label)
        date = datetime.fromtimestamp(entry.modified).strftime("%Y-%m-%d")
        status = f"{entry.chapters} 章" if entry.chapters is not None else "读取失败"
        meta = _label(f"{status}  ·  {date}", "projectMeta")
        meta.setToolTip("文件修改日期")
        details.addWidget(meta)
        details.addStretch()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for label, text in self._label_text:
            label.setText(label.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, event.size().width() - 20))


class ProjectDashboard(QWidget):
    new_requested = Signal()
    browse_requested = Signal()
    sample_requested = Signal()
    refresh_requested = Signal()
    resume_requested = Signal()
    project_requested = Signal(str)
    folder_requested = Signal(str)
    trash_requested = Signal(str)

    def __init__(self, directory: str, portable_dir: str):
        super().__init__()
        self.setObjectName("projectHome")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(HOME_STYLE)
        self._cards: list[tuple[str, _Card]] = []
        self._columns = 0
        self._emplaced_columns = 0
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("homeSidebar")
        sidebar.setFixedWidth(205)
        left = QVBoxLayout(sidebar)
        left.setContentsMargins(23, 31, 23, 24)
        left.setSpacing(10)
        left.addWidget(_label("VN Studio", "homeBrand"))
        left.addSpacing(17)
        left.addWidget(self._button("新建项目", "homePrimary", self.new_requested))
        left.addWidget(self._button("打开项目…", "homeSecondary", self.browse_requested))
        self.resume = self._button("返回编辑器", "homeQuiet", self.resume_requested)
        left.addWidget(self.resume)
        left.addStretch()
        left.addWidget(self._button("打开分支示例", "homeQuiet", self.sample_requested))
        layout.addWidget(sidebar)

        main = QVBoxLayout()
        main.setContentsMargins(34, 27, 32, 24)
        main.setSpacing(12)
        main.addWidget(_label("项目首页", "homeTitle"))
        main.addSpacing(8)
        toolbar = QHBoxLayout()
        toolbar.addWidget(_label("我的项目", "homeSection"))
        toolbar.addStretch()
        self.search = QLineEdit()
        self.search.setObjectName("projectSearch")
        self.search.setAccessibleName("搜索项目")
        self.search.setPlaceholderText("搜索项目")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(270)
        self.search.textChanged.connect(self._filter)
        toolbar.addWidget(self.search)
        refresh = self._button("刷新", "homeQuiet", self.refresh_requested)
        refresh.setToolTip("重新读取最近打开记录和项目文件夹")
        toolbar.addWidget(refresh)
        main.addLayout(toolbar)

        footer = QHBoxLayout()
        self.count = _label("", "homeMuted")
        footer.addWidget(self.count)
        footer.addStretch()
        source = _label("最近打开与本地项目", "homeMuted")
        source.setToolTip(f"默认项目文件夹：{directory}\n程序所在目录：{portable_dir}")
        footer.addWidget(source)
        main.addLayout(footer)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("homeScroll")
        self.scroll.setWidgetResizable(True)
        results = QWidget()
        results.setObjectName("homeResults")
        results_layout = QVBoxLayout(results)
        results_layout.setContentsMargins(0, 0, 0, 0)
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        results_layout.addLayout(self.grid)
        self.empty = _label("", "homeEmpty")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setMinimumHeight(140)
        self.empty.setWordWrap(True)
        results_layout.addWidget(self.empty)
        results_layout.addStretch()
        self.scroll.setWidget(results)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        main.addWidget(self.scroll, 1)
        layout.addLayout(main, 1)
        self.scroll.installEventFilter(self)

    @staticmethod
    def _button(text, role, signal):
        button = QPushButton(text)
        button.setObjectName(role)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(signal.emit)
        return button

    def set_projects(self, projects: list[ProjectEntry]) -> None:
        for _, card in self._cards:
            self.grid.removeWidget(card)
            card.hide()
            card.deleteLater()
        self._cards.clear()
        for project in projects:
            card = _Card(project)
            card.clicked.connect(lambda checked=False, path=project.path: self.project_requested.emit(path))
            card.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            card.customContextMenuRequested.connect(
                lambda pos, card=card, path=project.path: self._project_menu(card.mapToGlobal(pos), path)
            )
            self._cards.append((f"{project.title}\n{project.path}".casefold(), card))
        self._filter()

    def _project_menu(self, position, path: str):
        menu = QMenu(self)
        open_action = menu.addAction("打开项目")
        folder_action = menu.addAction("打开所在文件夹")
        copy_action = menu.addAction("复制项目路径")
        menu.addSeparator()
        trash_action = menu.addAction("移至回收站…")
        selected = menu.exec(position)
        menu.deleteLater()
        if selected == open_action:
            self.project_requested.emit(path)
        elif selected == folder_action:
            self.folder_requested.emit(path)
        elif selected == copy_action:
            QApplication.clipboard().setText(path)
        elif selected == trash_action:
            self.trash_requested.emit(path)

    def eventFilter(self, watched, event):
        if watched is self.scroll and event.type() == QEvent.Type.Resize:
            columns = max(1, min(5, (event.size().width() - 4) // 235))
            if columns != self._columns:
                self._columns = columns
                self._filter()
        return super().eventFilter(watched, event)

    def _filter(self):
        query = self.search.text().strip().casefold()
        columns = max(1, self._columns)
        for column in range(max(columns, self._emplaced_columns)):
            self.grid.setColumnStretch(column, int(column < columns))
        self._emplaced_columns = columns
        matched = 0
        for text, card in self._cards:
            self.grid.removeWidget(card)
            if query not in text:
                card.hide()
                continue
            row, column = divmod(matched, columns)
            self.grid.addWidget(card, row, column)
            card.show()
            matched += 1
        self.count.setText(f"{matched} 个项目")
        self.empty.setText("没有匹配的项目" if query else "还没有已保存的项目。可从左侧新建或打开项目。")
        self.empty.setVisible(matched == 0)
