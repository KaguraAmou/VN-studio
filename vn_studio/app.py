"""VN Studio —— 主窗口:章节停靠面板 + 正文编辑器 + 素材库 + 全套快捷键。"""
from __future__ import annotations

import logging
import os
import sys
from datetime import datetime

from PySide6.QtCore import QFile, QPoint, QPointF, QSize, Qt, QSignalBlocker, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QAction, QActionGroup, QBrush, QColor, QCursor, QDesktopServices, QFont, QIcon,
    QKeySequence, QPainter, QPainterPath, QPainterPathStroker, QPalette,
    QPen, QTextCursor,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QDockWidget, QFileDialog, QFrame,
    QGraphicsEllipseItem, QGraphicsItem, QGraphicsPathItem,
    QGraphicsProxyWidget, QGraphicsScene, QGraphicsView, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
    QMessageBox, QPlainTextEdit, QPushButton, QStackedWidget, QTabWidget, QTextBrowser,
    QToolBar, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
    QWidget,
)

import theme
from app_settings import app_settings
from mcp_ui import McpPanel
from outline_ui import OutlinePanel
from dashboard import ProjectDashboard
from project_library import forget_project, list_projects, recent_paths, record_project
from dialogs import (
    ExportDialog, FindBar, MaterialManager, QuickPickDialog, SearchDialog,
)
from story import Story, parse_script
from story_ui import PlayDialog, StoryCheckDialog
from storage import (
    DIALOGUE_DEFAULT_STYLE, DIALOGUE_STYLES, MATERIAL_LABELS,
    MATERIAL_TEMPLATE, MATERIAL_KINDS, LoadError, Project, SaveConflict,
    dialogue_template, file_revision, load, path_key, route_demo_project, save,
)

log = logging.getLogger(__name__)

# 可安全打开的外部文件扩展名白名单(素材关联文件)
_SAFE_OPEN_EXTS = frozenset({
    "png", "jpg", "jpeg", "bmp", "webp", "gif",          # 图片
    "ogg", "mp3", "wav", "m4a", "flac",                  # 音频
    "wmv", "mp4", "mkv", "webm", "mov", "avi",           # 视频
    "txt", "md",                                          # 文本(便于快速查看)
})


# --------------------------------------------------------------------------
# 状态栏组件:本地时钟 + 番茄钟
# --------------------------------------------------------------------------

class ClockLabel(QLabel):
    """本地时间,每秒与系统同步。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("clock")
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        self._tick()

    def _tick(self):
        self.setText(datetime.now().strftime("%H:%M:%S"))


class _PomodoroLabel(QLabel):
    """可点击的番茄钟时间标签(点击弹出倒计时输入)。"""

    clicked = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class PomodoroWidget(QWidget):
    """番茄钟:工作/休息倒计时,时间标签点击可直接输入分钟数。"""

    DEFAULT_WORK_MIN = 25
    DEFAULT_REST_MIN = 5

    def __init__(self, parent=None):
        super().__init__(parent)
        self.settings = app_settings()
        self.work_min = int(self.settings.value(
            "pomodoro/work_min", self.DEFAULT_WORK_MIN))
        self.rest_min = int(self.settings.value(
            "pomodoro/rest_min", self.DEFAULT_REST_MIN))
        self.mode = "work"          # work / rest
        self.running = False
        self.remain = self.work_min * 60

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(4)

        self.label = _PomodoroLabel(self)
        self.label.setObjectName("pomodoro")
        self.label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.label.setToolTip("点击可输入倒计时(分钟)")
        self.label.clicked.connect(self._prompt_duration)
        lay.addWidget(self.label)

        self.btn_start = QPushButton("开始", self)
        self.btn_start.setObjectName("pomoBtn")
        self.btn_start.clicked.connect(self._toggle)
        lay.addWidget(self.btn_start)

        self.btn_mode = QPushButton("工作", self)
        self.btn_mode.setObjectName("pomoBtn")
        self.btn_mode.setToolTip("切换 工作/休息 模式")
        self.btn_mode.clicked.connect(self._switch_mode)
        lay.addWidget(self.btn_mode)

        self.btn_reset = QPushButton("重置", self)
        self.btn_reset.setObjectName("pomoBtn")
        self.btn_reset.clicked.connect(self._reset)
        lay.addWidget(self.btn_reset)

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        self._update_text()

    # -- 内部 ----------------------------------------------------------
    def _tick(self):
        if self.running:
            self.remain -= 1
            if self.remain <= 0:
                self.remain = 0
                self._complete()
        self._update_text()

    def _complete(self):
        self.running = False
        self.btn_start.setText("开始")
        QApplication.beep()
        finished = "工作" if self.mode == "work" else "休息"
        nxt = "休息" if self.mode == "work" else "工作"
        self._set_mode("rest" if self.mode == "work" else "work")
        sb = self.window().statusBar() if self.window() else None
        if sb:
            sb.showMessage(f"🍅 番茄钟: {finished}完成!开始 {nxt} 吧", 8000)

    def _set_mode(self, mode: str):
        self.mode = mode
        self.remain = (self.rest_min if mode == "rest" else self.work_min) * 60
        self.btn_mode.setText("休息" if mode == "rest" else "工作")
        self._update_text()

    def _toggle(self):
        self.running = not self.running
        self.btn_start.setText("暂停" if self.running else "开始")
        self._update_text()

    def _switch_mode(self):
        self.running = False
        self.btn_start.setText("开始")
        self._set_mode("rest" if self.mode == "work" else "work")

    def _reset(self):
        self.running = False
        self.btn_start.setText("开始")
        self._set_mode(self.mode)

    def _update_text(self):
        mm, ss = divmod(max(self.remain, 0), 60)
        icon = "🍅" if self.mode == "work" else "☕"
        mark = "●" if self.running else "○"
        self.label.setText(f"{icon} {mm:02d}:{ss:02d} {mark}")

    def _prompt_duration(self):
        """点击时间标签:输入当前模式的倒计时分钟数。"""
        default = self.rest_min if self.mode == "rest" else self.work_min
        mode_name = "休息" if self.mode == "rest" else "工作"
        minutes, ok = QInputDialog.getInt(
            self, "番茄钟", f"{mode_name}模式 倒计时(分钟):",
            default, 1, 180)
        if not ok:
            return
        if self.mode == "work":
            self.work_min = minutes
        else:
            self.rest_min = minutes
        self.settings.setValue("pomodoro/work_min", self.work_min)
        self.settings.setValue("pomodoro/rest_min", self.rest_min)
        self.remain = minutes * 60
        self.running = False
        self.btn_start.setText("开始")
        self._update_text()
        sb = self.window().statusBar() if self.window() else None
        if sb:
            sb.showMessage(f"🍅 番茄钟已设为 {minutes} 分钟", 6000)


# --------------------------------------------------------------------------
# 写作背景预设
# --------------------------------------------------------------------------

BG_PRESETS = {
    "dark": ("深色", "#1b1d21", "#d6d8dc"),
    "paper": ("米纸", "#e8dfcb", "#4a4233"),
    "green": ("雾绿", "#d5dccd", "#41483a"),
    "blue": ("暮蓝", "#ccd4dd", "#3d4650"),
}

# 兼容旧版放在程序旁边的便携项目。
PORTABLE_PROJECTS_DIR = (
    os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
    else os.path.join(os.path.dirname(os.path.abspath(__file__)), "dist")
)

# 默认项目保存目录(首次另存为/打开项目默认定位)
DEFAULT_PROJECTS_DIR = os.path.join(
    os.path.expanduser("~"), "Documents", "VNStudioProjects")


def ensure_projects_dir() -> str:
    os.makedirs(DEFAULT_PROJECTS_DIR, exist_ok=True)
    return DEFAULT_PROJECTS_DIR


# --------------------------------------------------------------------------
# 章节树:支持拖拽排序/改层级,完成后同步回模型
# --------------------------------------------------------------------------

class ChapterTree(QTreeWidget):
    after_drop = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragDropMode(QTreeWidget.DragDropMode.InternalMove)
        self.setHeaderHidden(True)
        self.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        self.setIndentation(18)

    def dropEvent(self, event):
        dragged = self.currentItem()
        target = self.itemAt(event.position().toPoint())
        if dragged and target and self._is_descendant(target, dragged):
            event.ignore()
            return
        super().dropEvent(event)
        self.after_drop.emit()

    @staticmethod
    def _is_descendant(ancestor: QTreeWidgetItem, item: QTreeWidgetItem) -> bool:
        p = item.parent()
        while p:
            if p is ancestor:
                return True
            p = p.parent()
        return False


# --------------------------------------------------------------------------
# 通用卡片组件(网格卡片视图与画布共用)
# --------------------------------------------------------------------------

# 编辑器空页时的快捷键提示(可开关)
PLACEHOLDER_HELP = (
    "在这里书写正文…\n\n"
    "  Ctrl+K  角色面板         Ctrl+B 插入背景\n"
    "  Ctrl+M  插入音乐         Ctrl+1~9 快速插入前 9 位角色\n"
    "  Ctrl+S  保存             Ctrl+F 查找/替换  Ctrl+E 导出\n"
    "  右侧按钮:章节 可 并入 / 小窗 / 最小化"
)

# 可选的书写字体(默认取 EDITOR_FONT 第一个)
FONT_FAMILIES = [
    "Cascadia Mono", "微软雅黑", "宋体", "楷体", "黑体", "仿宋", "等线",
]

def make_card_widget(ch, parent=None) -> QFrame:
    """构建一张章节卡片:标题 / 摘要 / 字数。含选择肢的章节加 ⑂ 徽标。"""
    card = QFrame(parent)
    card.setObjectName("card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(10, 8, 10, 8)
    lay.setSpacing(4)
    has_choice = any(beat.kind == "choice" for beat in parse_script(ch.content))
    t = QLabel(("⑂ " if has_choice else "") + ch.title, card)
    t.setObjectName("cardTitle")
    if has_choice:
        card.setToolTip("含分支选择肢")
        t.setToolTip("含分支选择肢")
    s = QLabel(ch.summary or "(无摘要)", card)
    s.setObjectName("cardSummary")
    s.setWordWrap(True)
    c = QLabel(f"字数 {len(ch.content)}", card)
    c.setObjectName("cardCount")
    lay.addWidget(t)
    lay.addWidget(s, 1)
    lay.addWidget(c)
    return card


# --------------------------------------------------------------------------
# 思维导图画布:自由拖动卡片 + 父子章节连线
# --------------------------------------------------------------------------

class MoveableCard(QGraphicsProxyWidget):
    """画布上的章节卡片:可自由拖动,点击打开,移动后通知重绘连线。

    注意:QGraphicsProxyWidget 会把鼠标事件转发给内嵌 widget,
    而 QFrame/QLabel 会忽略事件,导致 ItemIsMovable 拖动失效。
    因此这里自行接管 press/move/release,手动实现拖动。
    """

    def __init__(self, mindmap, cid: str, widget: QWidget):
        super().__init__()
        self.mindmap = mindmap
        self.cid = cid
        self.setWidget(widget)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self._press_pos: QPointF | None = None
        self._dragging = False

    def mousePressEvent(self, event):
        self._press_pos = event.scenePos()
        self._dragging = True
        QGraphicsItem.mousePressEvent(self, event)
        event.accept()                      # 确保成为 mouse grabber

    def mouseMoveEvent(self, event):
        if self._dragging:
            delta = event.scenePos() - event.lastScenePos()
            self.setPos(self.pos() + delta)  # 手动移动,触发 itemChange 重绘连线
            event.accept()
        else:
            QGraphicsItem.mouseMoveEvent(self, event)

    def mouseReleaseEvent(self, event):
        clicked = self._press_pos is not None and (
            event.scenePos() - self._press_pos).manhattanLength() < 8
        self._dragging = False
        self._press_pos = None
        if clicked:
            self.mindmap.on_node_clicked(self.cid)   # 位移小 = 点击打开
        else:
            self.mindmap.save_positions()            # 拖动结束:保存布局
        event.accept()

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.mindmap.on_node_moved()             # 实时重绘连线
        return super().itemChange(change, value)


def _port_scene_pos(node) -> QPointF:
    """节点右侧端口在场景坐标系中的位置。"""
    return node.pos() + QPointF(node.boundingRect().width(),
                                node.boundingRect().height() / 2)


def _link_path(p1: QPointF, p2: QPointF) -> QPainterPath:
    """ComfyUI 式连线:两端水平切线三次贝塞尔,目标在左侧时自动反向。"""
    path = QPainterPath(p1)
    dx = abs(p2.x() - p1.x())
    d = max(dx * 0.5, 60.0)
    sign = 1.0 if p2.x() >= p1.x() else -1.0
    path.cubicTo(p1.x() + sign * d, p1.y(),
                 p2.x() - sign * d, p2.y(),
                 p2.x(), p2.y())
    return path


class LinkItem(QGraphicsPathItem):
    """自由连线:贝塞尔曲线;加宽命中区域便于点击;悬停加粗;
    右键菜单删除;Delete 键删除选中连线。"""

    def __init__(self, lid=None):
        super().__init__()
        self.setPen(QPen(QColor("#d98e2b"), 2, Qt.PenStyle.DashLine))
        self.setZValue(-2)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setAcceptHoverEvents(True)
        if lid is not None:
            self.setData(0, lid)

    def shape(self):
        """命中区域加宽到 16px(视觉仍是细线),方便点击选中/删除。"""
        stroker = QPainterPathStroker()
        stroker.setWidth(16)
        return stroker.createStroke(self.path())

    def hoverEnterEvent(self, event):
        self.setPen(QPen(QColor("#f0a850"), 3, Qt.PenStyle.DashLine))
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self.setPen(QPen(QColor("#d98e2b"), 2, Qt.PenStyle.DashLine))
        super().hoverLeaveEvent(event)


class PortItem(QGraphicsEllipseItem):
    """节点右侧的连接端口:左键按住拖动,拉出自由连线(Blender/ComfyUI 式)。"""

    def __init__(self, mindmap, node: "MoveableCard"):
        super().__init__(-7, -7, 14, 14)
        self.mindmap = mindmap
        self.node = node
        self.setBrush(QBrush(QColor("#d98e2b")))
        self.setPen(QPen(QColor("#1b1d21"), 1.5))
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setZValue(5)
        # 固定在节点右侧中点,随节点移动
        self.setPos(node.boundingRect().width(),
                    node.boundingRect().height() / 2)
        self.setParentItem(node)

    def mousePressEvent(self, event):
        self.mindmap.begin_link_drag(self.node, event.scenePos(),
                                     self.scenePos())
        event.accept()

    def mouseMoveEvent(self, event):
        self.mindmap.update_link_drag(event.scenePos())
        event.accept()

    def mouseReleaseEvent(self, event):
        self.mindmap.end_link_drag(event.scenePos())
        event.accept()


class MindMapView(QGraphicsView):
    """画布视图:滚轮缩放,右键弹出卡片菜单,
    鼠标中键拖动画布平移;连线通过节点右侧端口拖出。"""

    def __init__(self, mindmap, parent=None):
        super().__init__(parent)
        self.mindmap = mindmap
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setTransformationAnchor(
            QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self._panning = False
        self._pan_start = QPoint(0, 0)
        self._pan_hbar = 0
        self._pan_vbar = 0

    def wheelEvent(self, event):
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)
        event.accept()

    def contextMenuEvent(self, event):
        item = self.itemAt(event.pos())
        # 优先处理连线:右键 → 删除此连线 / 删除全部
        link = None
        proxy = None
        while item is not None:
            if isinstance(item, LinkItem) and item.data(0):
                link = item
                break
            if isinstance(item, QGraphicsProxyWidget):
                proxy = item
                break
            item = item.parentItem()
        if link is not None:
            self.mindmap.on_link_context_menu(link.data(0))
        else:
            self.mindmap.on_context_menu(proxy.cid if proxy else None)
        event.accept()

    # -- 中键拖动画布平移 --------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            self._panning = True
            self._pan_start = event.position().toPoint()
            self._pan_hbar = self.horizontalScrollBar().value()
            self._pan_vbar = self.verticalScrollBar().value()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._panning:
            d = event.position().toPoint() - self._pan_start
            self.horizontalScrollBar().setValue(self._pan_hbar - d.x())
            self.verticalScrollBar().setValue(self._pan_vbar - d.y())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton and self._panning:
            self._panning = False
            self.unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Delete:
            self.mindmap.delete_selected_links()
            return
        super().keyPressEvent(event)


class MindMapWidget(QWidget):
    """思维导图画布:章节卡片自由排布,父子章节自动连线。

    位置保存在 QSettings,拖动后重建仍保持布局。
    """

    NODE_W = 200
    NODE_H = 120

    def __init__(self, main, parent=None):
        super().__init__(parent)
        self.main = main
        self.settings = app_settings()
        self.scene = QGraphicsScene(self)
        self.nodes: dict[str, MoveableCard] = {}
        self.edges: list[tuple[str, str, QGraphicsPathItem]] = []
        self.link_items: dict[str, QGraphicsPathItem] = {}
        self._link_drag_from: MoveableCard | None = None
        self._link_temp: QGraphicsPathItem | None = None
        self._link_drag_start = QPointF(0, 0)
        self.view = MindMapView(self, self)
        self.view.setScene(self.scene)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.view)

    # -- 构建 ----------------------------------------------------------
    def rebuild(self):
        self.scene.clear()
        self.nodes = {}
        self.edges = []
        self.link_items = {}
        chapters = self.main.project.chapters
        saved = self._load_positions()
        auto = self._auto_layout(chapters)
        for ch in chapters:
            proxy = MoveableCard(self, ch.id, make_card_widget(ch))
            proxy.setZValue(0)
            self.scene.addItem(proxy)
            self.nodes[ch.id] = proxy
        for cid, proxy in self.nodes.items():
            if cid in saved:
                proxy.setPos(QPointF(saved[cid][0], saved[cid][1]))
            elif cid in auto:
                proxy.setPos(QPointF(auto[cid][0], auto[cid][1]))
        self._draw_edges(chapters)
        self._draw_links()
        # 每个节点右侧加连接端口(Blender/ComfyUI 式连线入口)
        for proxy in self.nodes.values():
            PortItem(self, proxy)
        self.scene.setSceneRect(
            self.scene.itemsBoundingRect().adjusted(-60, -60, 60, 60))

    def _auto_layout(self, chapters) -> dict[str, tuple[float, float]]:
        """按层级自动排布:父在上、子在下,同层横向铺开。"""
        depths: dict[str, int] = {}

        def depth_of(c) -> int:
            if c.id in depths:
                return depths[c.id]
            if not c.parent:
                d = 0
            else:
                parent = next(x for x in chapters if x.id == c.parent)
                d = depth_of(parent) + 1
            depths[c.id] = d
            return d

        for c in chapters:
            depth_of(c)
        cursor_x = [40]
        positions: dict[str, tuple[float, float]] = {}

        def place(cid: str) -> float:      # 返回子树中心 x
            kids = [c for c in chapters if c.parent == cid]
            if not kids:
                x = cursor_x[0]
                positions[cid] = (x, 40 + depths[cid] * 190)
                cursor_x[0] += self.NODE_W + 60
                return x + self.NODE_W / 2
            xs = [place(k.id) for k in kids]
            x = (min(xs) + max(xs)) / 2 - self.NODE_W / 2
            positions[cid] = (x, 40 + depths[cid] * 190)
            return x + self.NODE_W / 2

        for c in chapters:
            if not c.parent:
                place(c.id)
        return positions

    # -- 连线 ----------------------------------------------------------
    def _draw_edges(self, chapters):
        for ch in chapters:
            if ch.parent and ch.parent in self.nodes:
                item = QGraphicsPathItem()
                item.setPen(QPen(QColor("#4a6ab8"), 2))
                item.setZValue(-1)
                self.scene.addItem(item)
                self.edges.append((ch.parent, ch.id, item))
        self._update_edges()

    def _update_edges(self):
        for pid, cid, item in self.edges:
            pn = self.nodes[pid]
            cn = self.nodes[cid]
            x1 = pn.pos().x() + pn.boundingRect().width() / 2
            y1 = pn.pos().y() + pn.boundingRect().height()
            x2 = cn.pos().x() + cn.boundingRect().width() / 2
            y2 = cn.pos().y()
            path = QPainterPath(QPointF(x1, y1))
            path.lineTo(QPointF(x2, y2))
            item.setPath(path)

    def on_node_moved(self):
        self._update_edges()
        self._update_links()
        self.save_positions()

    # -- 自由连线(多对多) -------------------------------------------
    def _draw_links(self):
        self.link_items = {}
        for lk in self.main.project.links:
            if lk["from"] in self.nodes and lk["to"] in self.nodes:
                item = LinkItem(lk["id"])
                self.scene.addItem(item)
                self.link_items[lk["id"]] = item
        self._update_links()

    def _update_links(self):
        for lid, item in self.link_items.items():
            lk = next((x for x in self.main.project.links
                       if x["id"] == lid), None)
            if not lk:
                continue
            pn = self.nodes.get(lk["from"])
            cn = self.nodes.get(lk["to"])
            if not pn or not cn:
                continue
            # 起点/终点固定在两端节点的端口(右侧中点),贝塞尔曲线
            item.setPath(_link_path(_port_scene_pos(pn),
                                    _port_scene_pos(cn)))

    def _node_of(self, item):
        while item is not None:
            if isinstance(item, QGraphicsProxyWidget) \
                    and hasattr(item, "cid"):
                return item
            item = item.parentItem()
        return None

    def begin_link_drag(self, node, scene_pos, start_pos=None):
        self._link_drag_from = node
        self._link_drag_start = (start_pos if start_pos is not None
                                 else _port_scene_pos(node))
        self._link_temp = QGraphicsPathItem()
        self._link_temp.setPen(QPen(QColor("#e0a040"), 2,
                                    Qt.PenStyle.DashLine))
        self._link_temp.setZValue(-2)
        self.scene.addItem(self._link_temp)
        self.update_link_drag(scene_pos)

    def update_link_drag(self, scene_pos):
        if self._link_temp is None:
            return
        self._link_temp.setPath(_link_path(self._link_drag_start, scene_pos))

    def end_link_drag(self, scene_pos):
        target = self._node_of(
            self.scene.itemAt(scene_pos, self.view.transform()))
        from_node = self._link_drag_from
        if self._link_temp is not None:
            self.scene.removeItem(self._link_temp)
            self._link_temp = None
        self._link_drag_from = None
        if (target is not None and from_node is not None
                and target is not from_node):
            if self.main.project.add_link(from_node.cid, target.cid):
                self.main.dirty = True
                self.rebuild()

    def delete_selected_links(self):
        removed = False
        for item in list(self.scene.selectedItems()):
            lid = item.data(0)
            if lid and self.main.project.remove_link(lid):
                removed = True
        if removed:
            self.main.dirty = True
            self.rebuild()

    # -- 交互 ----------------------------------------------------------
    def on_node_clicked(self, cid):
        self.main.open_chapter(cid)

    def on_context_menu(self, cid):
        self.main._open_card_menu(cid)

    def on_link_context_menu(self, lid):
        menu = QMenu(self.view)
        a = menu.addAction("删除此连线")
        a.triggered.connect(lambda: self._delete_link(lid))
        a = menu.addAction("删除全部自由连线…")
        a.triggered.connect(lambda: self._delete_all_links())
        menu.exec(QCursor.pos())

    def _delete_link(self, lid):
        if self.main.project.remove_link(lid):
            self.main.dirty = True
            self.rebuild()

    def _delete_all_links(self):
        if not self.main.project.links:
            return
        ret = QMessageBox.question(
            self.main, "删除全部连线",
            f"确定删除全部 {len(self.main.project.links)} 条自由连线吗?")
        if ret == QMessageBox.StandardButton.Yes:
            self.main.project.links.clear()
            self.main.dirty = True
            self.rebuild()

    def select_node(self, cid):
        self.scene.clearSelection()
        node = self.nodes.get(cid)
        if node:
            node.setSelected(True)
            self.view.ensureVisible(node, 40, 40)

    # -- 位置持久化 ----------------------------------------------------
    def save_positions(self):
        import json as _json
        data = {cid: [n.pos().x(), n.pos().y()]
                for cid, n in self.nodes.items()}
        self.settings.setValue("canvas/positions", _json.dumps(data))

    def _load_positions(self) -> dict:
        import json as _json
        raw = str(self.settings.value("canvas/positions", ""))
        if not raw:
            return {}
        try:
            return _json.loads(raw)
        except Exception:
            return {}


def resource_path(name: str) -> str:
    """打包后资源位于 _MEIPASS,源码运行时位于脚本目录。"""
    base = getattr(sys, "_MEIPASS",
                   os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


# --------------------------------------------------------------------------
# 主窗口
# --------------------------------------------------------------------------

class MainWindow(QMainWindow):
    # 多项目标签页:标题变化 / 已关闭 通知容器
    titleChanged = Signal(str)
    closed = Signal()
    # 多项目模式:新建/打开 转发给容器(开新标签)
    newProjectRequested = Signal()
    openProjectRequested = Signal()

    def __init__(self, project: Project, filepath: str | None = None):
        super().__init__()
        self.project = project
        self.filepath = filepath
        self.current_id: str | None = None
        self.dirty = False
        self.path_in_use = None
        self.multi_mode = False          # 由 MultiProjectWindow 置为 True
        self._tree_items: dict[str, QTreeWidgetItem] = {}
        self._suppress_tree_signal = False

        # 用户偏好(字号 / 对话格式 / 写作背景),跨会话持久化
        self.settings = app_settings()
        self.font_size = int(self.settings.value("editor/font_size", 14))
        self.font_family = str(self.settings.value(
            "editor/font_family", theme.EDITOR_FONT.split(",")[0].strip()))
        self.dialogue_style = str(
            self.settings.value("dialogue/style", DIALOGUE_DEFAULT_STYLE))

        self.setWindowTitle(self._window_title())
        self.resize(1280, 820)
        self.setWindowIcon(QIcon(resource_path("vnstudio.ico")))  # 任务栏图标

        self._build_editor()
        self._build_find_bar()
        self._build_dock_tree()
        self._build_dock_materials()
        self._build_dock_outline()
        self._build_dock_mcp()
        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        self._build_statusbar()
        self._concise_state = None
        self._build_concise_toolbar()

        # 自动保存:每 60 秒
        self._autosave = QTimer(self)
        self._autosave.setInterval(60_000)
        self._autosave.timeout.connect(self._on_autosave)
        self._autosave.start()
        self._external_updates = QTimer(self)
        self._external_updates.setInterval(2500)
        self._external_updates.timeout.connect(self._poll_project)
        self._external_updates.start()

        self.rebuild_tree()
        self._select_first_chapter()
        self._update_window()

    # ------------------------------------------------------------------
    # 界面构建
    # ------------------------------------------------------------------
    def _build_editor(self):
        central = QWidget(self)
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.editor = QPlainTextEdit(central)
        self.editor.setTabChangesFocus(False)
        self.editor.textChanged.connect(self._on_text_changed)
        self._apply_placeholder()
        self._apply_editor_style()
        lay.addWidget(self.editor, 1)
        self.setCentralWidget(central)

    def _build_find_bar(self):
        # 查找栏覆盖在编辑器上方(布局中插入)
        central = self.centralWidget()
        self.find_bar = FindBar(self.editor, central)
        lay = central.layout()
        lay.insertWidget(0, self.find_bar)
        self.find_bar.hide()

    def _build_dock_tree(self):
        self.tree = ChapterTree(self)
        self.tree.currentItemChanged.connect(self._on_tree_current_changed)
        self.tree.after_drop.connect(self._sync_tree_to_model)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._show_tree_menu)

        box = QWidget(self)
        bl = QVBoxLayout(box)
        bl.setContentsMargins(6, 6, 6, 6)
        bl.setSpacing(6)
        bl.addWidget(self.tree, 1)
        row = QWidget(box)
        rl = QVBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)

        # 章节操作行
        btn_row = QWidget(row)
        bl2 = QVBoxLayout(btn_row)
        bl2.setContentsMargins(0, 0, 0, 0)
        bl2.setSpacing(4)
        self.btn_new_chapter = QToolButton(btn_row)
        self.btn_new_chapter.setText("＋ 新章节")
        self.btn_new_chapter.clicked.connect(self.new_chapter)
        self.btn_new_child = QToolButton(btn_row)
        self.btn_new_child.setText("＋ 子章节")
        self.btn_new_child.clicked.connect(self.new_child_chapter)
        bl2.addWidget(self.btn_new_chapter)
        bl2.addWidget(self.btn_new_child)
        row.setLayout(bl2)

        # 面板模式行:并入 / 小窗 / 最小化
        mode_row = QWidget(box)
        ml = QHBoxLayout(mode_row)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(4)
        for text, tip, slot in (
            ("并入正文", "将章节面板停靠在正文左侧", lambda: self._set_tree_mode(0)),
            ("小窗", "将章节面板变为浮动小窗", lambda: self._set_tree_mode(1)),
            ("最小化", "隐藏章节面板", lambda: self._set_tree_mode(2)),
        ):
            b = QToolButton(mode_row)
            b.setText(text)
            b.setObjectName("dockModeBtn")
            b.setToolTip(tip)
            b.clicked.connect(slot)
            ml.addWidget(b)
        bl.addWidget(row)
        bl.addWidget(mode_row)

        self.dock_tree = QDockWidget("章节", self)
        self.dock_tree.setObjectName("dockTree")
        # 双视图:章节树 / 场景卡片
        self.dock_tabs = QTabWidget(self)
        self.dock_tabs.addTab(box, "章节")
        self.card_list = QListWidget(self)
        self.card_list.setViewMode(QListWidget.ViewMode.IconMode)
        self.card_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.card_list.setGridSize(QSize(210, 150))
        self.card_list.setSpacing(12)
        # 禁用内置拖拽(IconMode 默认 DragDrop 会自由拖动+蓝色拖放指示+卡顿);
        # 排序交给 章节树拖拽 / 右键上移下移 / 画布拖动
        self.card_list.setDragDropMode(QListWidget.DragDropMode.NoDragDrop)
        self.card_list.setDragEnabled(False)
        self.card_list.itemClicked.connect(self._on_card_clicked)
        self.card_list.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu)
        self.card_list.customContextMenuRequested.connect(self._show_card_menu)
        self.dock_tabs.addTab(self.card_list, "卡片")
        # 思维导图画布(自由拖动 + 父子连线)
        self.mindmap = MindMapWidget(self)
        self.dock_tabs.addTab(self.mindmap, "画布")
        self.dock_tabs.currentChanged.connect(self._on_dock_tab_changed)
        self.dock_tree.setWidget(self.dock_tabs)
        self.dock_tree.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
            | QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.dock_tree)
        self.dock_tree.setMinimumWidth(230)

    def _build_dock_materials(self):
        self.mat_tabs = QTabWidget(self)
        self.mat_lists: dict[str, QListWidget] = {}

        # 角色 tab:列表 + 「+」新增 + 右键菜单(替代旧弹窗交互)
        role_page = QWidget(self.mat_tabs)
        rl = QVBoxLayout(role_page)
        rl.setContentsMargins(6, 6, 6, 6)
        rl.setSpacing(6)
        self.role_list = QListWidget(role_page)
        self.role_list.setToolTip("双击角色插入对话;右键管理角色")
        self.role_list.itemDoubleClicked.connect(
            lambda it: self._insert_dialogue(it.text()))
        self.role_list.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu)
        self.role_list.customContextMenuRequested.connect(self._show_role_menu)
        rl.addWidget(self.role_list, 1)
        btn_add_role = QToolButton(role_page)
        btn_add_role.setText("＋ 新增角色")
        btn_add_role.setToolTip("新增角色到列表")
        btn_add_role.clicked.connect(self._add_character_dialog)
        rl.addWidget(btn_add_role)
        self.mat_tabs.addTab(role_page, "角色")
        self._refresh_roles()

        for kind in MATERIAL_KINDS:
            page = QWidget(self.mat_tabs)
            pl = QVBoxLayout(page)
            pl.setContentsMargins(6, 6, 6, 6)
            pl.setSpacing(6)
            lst = QListWidget(page)
            lst.itemDoubleClicked.connect(
                lambda it, k=kind: self._insert_material(
                    k, it.data(Qt.ItemDataRole.UserRole)))
            lst.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            lst.customContextMenuRequested.connect(
                lambda pos, k=kind: self._show_material_menu(k, pos))
            pl.addWidget(lst, 1)
            # 与角色页一致的「+」新增按钮
            btn_add = QToolButton(page)
            btn_add.setText(f"＋ 新增{MATERIAL_LABELS[kind]}素材")
            btn_add.setToolTip(f"新增{MATERIAL_LABELS[kind]}素材到列表")
            btn_add.clicked.connect(
                lambda _, k=kind: self._add_material_dialog(k))
            pl.addWidget(btn_add)
            self.mat_tabs.addTab(page, MATERIAL_LABELS[kind])
            self.mat_lists[kind] = lst
        self._refresh_material_lists()

        box = QWidget(self)
        bl = QVBoxLayout(box)
        bl.setContentsMargins(6, 6, 6, 6)
        bl.setSpacing(6)
        bl.addWidget(self.mat_tabs, 1)
        btn = QToolButton(box)
        btn.setText("素材库管理…")
        btn.clicked.connect(self.open_material_manager)
        bl.addWidget(btn)

        self.dock_materials = QDockWidget("素材库", self)
        self.dock_materials.setObjectName("dockMaterials")
        self.dock_materials.setWidget(box)
        self.dock_materials.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
            | QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea,
                           self.dock_materials)
        self.dock_materials.setMinimumWidth(200)

    def _build_concise_toolbar(self):
        self.concise_toolbar = QToolBar("简洁写作控制", self)
        self.concise_toolbar.setMovable(False)
        self.concise_toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.concise_toolbar.addWidget(QLabel("简洁写作", self.concise_toolbar))
        self.concise_toolbar.addSeparator()
        self.concise_reference_button = QPushButton("隐藏参照", self.concise_toolbar)
        self.concise_reference_button.clicked.connect(self._toggle_concise_reference)
        self.concise_toolbar.addWidget(self.concise_reference_button)
        self.concise_toolbar.addSeparator()
        self.concise_exit_button = QPushButton("退出简洁模式  ·  Ctrl+Shift+F11", self.concise_toolbar)
        self.concise_exit_button.clicked.connect(self.exit_concise_mode)
        self.concise_toolbar.addWidget(self.concise_exit_button)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.concise_toolbar)
        self.concise_toolbar.hide()

    def _build_dock_outline(self):
        self.dock_outline = QDockWidget("写作大纲", self)
        self.dock_outline.setObjectName("dockOutline")
        self.outline_panel = OutlinePanel(self)
        self.dock_outline.setWidget(self.outline_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock_outline)
        self.dock_outline.hide()

    def toggle_outline(self):
        if self.dock_outline.isVisible():
            self.dock_outline.hide()
        else:
            self.dock_outline.setFloating(False)
            self.dock_outline.show()
            self.resizeDocks([self.dock_outline], [350], Qt.Orientation.Horizontal)

    def _concise_reference_width(self):
        # 保留约 32% 给写作参照，并避免窄窗口时挤占正文。
        available = max(1, self.width())
        return min(460, max(280, round(available * 0.32)))

    def _apply_concise_split(self):
        if self._concise_state is None or not self.dock_outline.isVisible():
            return
        self.resizeDocks(
            [self.dock_outline], [self._concise_reference_width()],
            Qt.Orientation.Horizontal)

    def toggle_concise_mode(self):
        if self._concise_state is not None:
            self.exit_concise_mode()
            return
        self._concise_state = {
            "tree": self.dock_tree.isVisible(),
            "materials": self.dock_materials.isVisible(),
            "mcp": self.dock_mcp.isVisible(),
            "outline": self.dock_outline.isVisible(),
            "outline_floating": self.dock_outline.isFloating(),
            "outline_area": self.dockWidgetArea(self.dock_outline),
            "outline_geometry": self.dock_outline.saveGeometry(),
            "toolbar": self.main_toolbar.isVisible(),
            "menu": self.menuBar().isVisible(),
            "status": self.statusBar().isVisible(),
        }
        self.dock_tree.hide()
        self.dock_materials.hide()
        self.dock_mcp.hide()
        # 先把参照窗并入主窗口，再等布局完成后设置比例，避免浮窗切换时布局撕裂。
        self.dock_outline.setFloating(False)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock_outline)
        self.dock_outline.show()
        self.outline_panel.set_compact(True)
        self.main_toolbar.hide()
        self.menuBar().hide()
        self.statusBar().hide()
        self.concise_reference_button.setText("隐藏参照")
        self.concise_toolbar.show()
        QTimer.singleShot(0, self._apply_concise_split)
        self.editor.setFocus()

    def _toggle_concise_reference(self):
        if self.dock_outline.isVisible():
            self.dock_outline.hide()
            self.concise_reference_button.setText("显示参照")
        else:
            self.dock_outline.show()
            self.concise_reference_button.setText("隐藏参照")
            QTimer.singleShot(0, self._apply_concise_split)
            self.editor.setFocus()

    def _toggle_concise_controls(self):
        if self._concise_state is None:
            return
        self.concise_toolbar.setVisible(not self.concise_toolbar.isVisible())
        self.editor.setFocus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._concise_state is not None and self.dock_outline.isVisible():
            QTimer.singleShot(0, self._apply_concise_split)

    def exit_concise_mode(self, show_outline=False):
        if self._concise_state is None:
            if show_outline and not self.dock_outline.isVisible():
                self.dock_outline.setFloating(False)
                self.dock_outline.show()
                QTimer.singleShot(0, lambda: self.resizeDocks(
                    [self.dock_outline], [350], Qt.Orientation.Horizontal))
            return
        state, self._concise_state = self._concise_state, None
        self.concise_toolbar.hide()
        self.outline_panel.set_compact(False)
        self.main_toolbar.setVisible(state["toolbar"])
        self.menuBar().setVisible(state["menu"])
        self.statusBar().setVisible(state["status"])
        self.dock_tree.setVisible(state["tree"])
        self.dock_materials.setVisible(state["materials"])
        self.dock_mcp.setVisible(state["mcp"])
        # 原为浮窗时恢复浮动和用户几何；原为停靠时恢复到进入前区域。
        if state["outline_floating"]:
            self.dock_outline.setFloating(True)
            self.dock_outline.restoreGeometry(state["outline_geometry"])
        else:
            self.dock_outline.setFloating(False)
            self.addDockWidget(state["outline_area"], self.dock_outline)
        self.dock_outline.setVisible(state["outline"] or show_outline)

    def toggle_outline_float(self):
        floating = not self.dock_outline.isFloating()
        self.dock_outline.setFloating(floating)
        self.dock_outline.show()
        if floating:
            self.dock_outline.resize(380, 640)

    def _build_dock_mcp(self):
        self.dock_mcp = QDockWidget("MCP 面板", self)
        self.dock_mcp.setObjectName("dockMcp")
        self.mcp_panel = McpPanel(self.dock_mcp)
        self.mcp_panel.chapter_requested.connect(self.open_chapter)
        self.dock_mcp.setWidget(self.mcp_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock_mcp)
        self.dock_mcp.hide()
        self.dock_mcp.visibilityChanged.connect(self._on_mcp_visibility)
        self.act_mcp = self.dock_mcp.toggleViewAction()
        self.act_mcp.setText("MCP")
        self.act_mcp.setToolTip("查看 MCP 工具与当前项目的 Agent 写入")

    def _on_mcp_visibility(self, visible: bool):
        if visible:
            self._poll_project()

    def _build_actions(self):
        self.act_new = self._act("新建项目", "Ctrl+N", self.new_project)
        self.act_open = self._act("打开项目…", "Ctrl+O", self.open_project)
        self.act_save = self._act("保存", "Ctrl+S", self.save_project)
        self.act_saveas = self._act("另存为…", "Ctrl+Shift+S", self.save_project_as)
        self.act_quit = self._act("关闭项目", "Ctrl+W", self.close)

        self.act_undo = self._act("撤销", "Ctrl+Z",
                                  lambda: self._editor_history("undo"))
        self.act_redo = self._act("重做", "Ctrl+Y",
                                  lambda: self._editor_history("redo"))
        self.act_find = self._act("查找", "Ctrl+F", self.toggle_find)
        self.act_replace = self._act("替换", "Ctrl+H", self.toggle_find)
        self.act_search_all = self._act("跨章节搜索…", "Ctrl+Shift+F",
                                        self.search_all)

        self.act_dialogue = self._act("角色面板", "Ctrl+K",
                                      self.pick_character)
        self.act_choice = self._act("分支选择肢", "Ctrl+Alt+C",
                                    self.insert_choice_template)
        self.act_bg = self._act("插入背景…", "Ctrl+B",
                                lambda: self.pick_material("bg"))
        self.act_bgm = self._act("插入音乐…", "Ctrl+M",
                                 lambda: self.pick_material("bgm"))
        self.act_sfx = self._act("插入音效…", "Ctrl+Shift+M",
                                 lambda: self.pick_material("sfx"))

        # 章节操作:挂到树上,避免抢编辑器的 Del 等按键
        self.act_new_ch = self._act("新建章节", "Ctrl+Shift+N",
                                    self.new_chapter)
        self.act_new_child = self._act("新建子章节", "Ctrl+Alt+N",
                                       self.new_child_chapter)
        self.act_rename = self._act("重命名", "F2", self.rename_chapter)
        self.act_delete = self._act("删除章节", "Delete", self.delete_chapter)
        self.act_up = self._act("上移章节", "Ctrl+Alt+Up",
                                lambda: self.move_chapter(-1))
        self.act_down = self._act("下移章节", "Ctrl+Alt+Down",
                                  lambda: self.move_chapter(1))
        for a in (self.act_new_ch, self.act_new_child, self.act_rename,
                  self.act_delete, self.act_up, self.act_down):
            a.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self.tree.addAction(a)

        self.act_prev_ch = self._act("上一章节", "Ctrl+Alt+Left",
                                     lambda: self.switch_chapter(-1))
        self.act_next_ch = self._act("下一章节", "Ctrl+Alt+Right",
                                     lambda: self.switch_chapter(1))

        self.act_outline = self._act("写作大纲", "Ctrl+Alt+O", self.toggle_outline)
        self.act_concise = self._act("简洁写作模式", "Ctrl+Shift+F11", self.toggle_concise_mode)
        self.act_concise_controls = self._act("隐藏/显示简洁控制条", "Ctrl+Shift+F10", self._toggle_concise_controls)
        self.act_toggle_tree = self._act("章节", "Ctrl+D",
                                         self.toggle_tree_dock)
        self.act_toggle_mat = self._act("素材库", "Ctrl+Shift+D",
                                        self.toggle_material_dock)

        self.act_help = self._act("快捷键一览", "F1", self.show_help)

        # 导出
        self.act_export = self._act("导出文档…", "Ctrl+E", self.export_doc)
        self.act_preview = self._act("试玩…", "Ctrl+R", self.preview_story)
        self.act_check_story = self._act("剧本检查…", "Ctrl+Shift+R", self.check_story)
        self.act_canvas_flow = QAction("画布自由连线参与剧情", self)
        self.act_canvas_flow.setCheckable(True)
        self.act_canvas_flow.setChecked(self.project.use_canvas_flow)
        self.act_canvas_flow.toggled.connect(self._set_canvas_flow)

        # 文字大小:三档预设
        self.font_group = QActionGroup(self)
        self.font_actions: dict[int, QAction] = {}
        for label, size in (("小 (12)", 12), ("中 (14)", 14), ("大 (18)", 18)):
            a = QAction(label, self)
            a.setCheckable(True)
            a.setChecked(size == self.font_size)
            a.triggered.connect(lambda _=False, s=size: self._set_font_size(s))
            self.font_group.addAction(a)
            self.font_actions[size] = a
        self._font_combo = QComboBox(self)
        self._font_combo.addItems(["小 (12)", "中 (14)", "大 (18)"])
        self._font_combo.setCurrentIndex(
            [12, 14, 18].index(self.font_size) if self.font_size in (12, 14, 18) else 1)
        self._font_combo.currentIndexChanged.connect(
            lambda i: self._set_font_size([12, 14, 18][i]))
        self._font_combo.setToolTip("文字大小")

        # 书写字体:单选组
        self.font_family_group = QActionGroup(self)
        self.font_family_actions: dict[str, QAction] = {}
        for name in FONT_FAMILIES:
            a = QAction(name, self)
            a.setCheckable(True)
            a.setChecked(name == self.font_family)
            a.triggered.connect(
                lambda _=False, n=name: self._set_font_family(n))
            self.font_family_group.addAction(a)
            self.font_family_actions[name] = a

        # 对话格式:「」内置 / 外置 / 无引号
        self.style_group = QActionGroup(self)
        self.style_actions: dict[str, QAction] = {}
        for key, (label, _tmpl) in DIALOGUE_STYLES.items():
            a = QAction(label, self)
            a.setCheckable(True)
            a.setChecked(key == self.dialogue_style)
            a.triggered.connect(
                lambda _=False, k=key: self._set_dialogue_style(k))
            self.style_group.addAction(a)
            self.style_actions[key] = a

        # 写作背景
        self.bg_group = QActionGroup(self)
        self.bg_actions: dict[str, QAction] = {}
        for key, (label, _bg, _fg) in BG_PRESETS.items():
            a = QAction(label, self)
            a.setCheckable(True)
            a.setChecked(key == str(
                self.settings.value("editor/bg_preset", "dark"))
                and not self.settings.value("editor/bg_image", ""))
            a.triggered.connect(lambda _=False, k=key: self._set_bg_preset(k))
            self.bg_group.addAction(a)
            self.bg_actions[key] = a
        self.act_bg_image = QAction("自定义图片…", self)
        self.act_bg_image.triggered.connect(self._pick_bg_image)
        self.act_bg_clear = QAction("清除图片", self)
        self.act_bg_clear.triggered.connect(self._clear_bg_image)

        # 场景卡片视图
        self.act_card_view = QAction("场景卡片视图", self)
        self.act_card_view.setCheckable(True)
        self.act_card_view.triggered.connect(self._toggle_card_view)
        self._card_view_on = False

        # 编辑器空页快捷键提示(开关)
        self.act_placeholder = QAction("编辑器空页提示", self)
        self.act_placeholder.setCheckable(True)
        self.act_placeholder.setChecked(
            str(self.settings.value("editor/placeholder_hint",
                                    "true")).lower() == "true")
        self.act_placeholder.toggled.connect(self._toggle_placeholder)

        # 思维导图画布(自由拖动 + 父子连线)
        self.act_map_view = QAction("思维导图画布", self)
        self.act_map_view.setCheckable(True)
        self.act_map_view.triggered.connect(self._toggle_map_view)

        # Ctrl+1..9 快速插入角色对话
        self._quick_keys: list[QAction] = []
        for i in range(1, 10):
            a = self._act(f"快速插入角色{i}", f"Ctrl+{i}",
                          lambda _=False, n=i: self._quick_dialogue(n))
            self._quick_keys.append(a)

    def _act(self, text, shortcut, slot) -> QAction:
        a = QAction(text, self)
        a.setShortcut(QKeySequence(shortcut))
        a.triggered.connect(lambda _checked=False: slot())
        self.addAction(a)
        return a

    def _editor_history(self, action):
        focused = QApplication.focusWidget()
        editor = focused if isinstance(focused, (QPlainTextEdit, QLineEdit)) else self.editor
        getattr(editor, action)()

    def _build_menus(self):
        m_file = self.menuBar().addMenu("文件")
        m_file.addActions([self.act_new, self.act_open, self.act_save,
                           self.act_saveas])
        m_file.addSeparator()
        m_file.addAction("从磁盘重新加载", self.reload_from_disk)
        m_file.addAction(self.act_export)
        m_file.addSeparator()
        m_file.addAction(self.act_quit)

        m_edit = self.menuBar().addMenu("编辑")
        m_edit.addActions([self.act_undo, self.act_redo])
        m_edit.addSeparator()
        m_edit.addActions([self.act_find, self.act_replace,
                           self.act_search_all])

        m_ins = self.menuBar().addMenu("插入")
        m_ins.addActions([self.act_dialogue, self.act_bg, self.act_bgm,
                          self.act_sfx])
        m_ins.addSeparator()
        m_ins.addAction(self.act_choice)
        m_ins.addSeparator()
        m_style = m_ins.addMenu("对话格式")
        m_style.addActions(list(self.style_actions.values()))

        m_ch = self.menuBar().addMenu("章节")
        m_ch.addActions([self.act_new_ch, self.act_new_child])
        m_ch.addSeparator()
        m_ch.addActions([self.act_rename, self.act_delete, self.act_up,
                         self.act_down])
        m_ch.addSeparator()
        m_ch.addActions([self.act_prev_ch, self.act_next_ch])

        m_story = self.menuBar().addMenu("剧本")
        m_story.addActions([self.act_preview, self.act_check_story])
        m_story.addSeparator()
        m_story.addAction(self.act_canvas_flow)

        m_view = self.menuBar().addMenu("视图")
        m_view.addActions([self.act_toggle_tree, self.act_toggle_mat, self.act_outline])
        m_view.addAction("写作大纲小窗 / 停靠", self.toggle_outline_float)
        m_view.addAction(self.act_concise)
        m_view.addAction(self.act_mcp)
        m_view.addSeparator()
        m_view.addActions([self.act_card_view, self.act_map_view])
        m_view.addSeparator()
        m_view.addAction(self.act_placeholder)
        m_font = m_view.addMenu("书写字体")
        m_font.addActions(list(self.font_family_actions.values()))
        m_size = m_view.addMenu("文字大小")
        m_size.addActions(list(self.font_actions.values()))
        m_bg = m_view.addMenu("写作背景")
        m_bg.addActions(list(self.bg_actions.values()))
        m_bg.addSeparator()
        m_bg.addActions([self.act_bg_image, self.act_bg_clear])

        m_help = self.menuBar().addMenu("帮助")
        m_help.addAction(self.act_help)

    def _build_toolbar(self):
        tb = QToolBar("主工具栏", self)
        self.main_toolbar = tb
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.addToolBar(tb)
        # 现代化精简:只保留核心文件操作与常用设置,
        # 其余(插入角色/素材、章节操作)由菜单、快捷键、侧边面板承担
        tb.addActions([self.act_new, self.act_open, self.act_save])
        tb.addSeparator()
        tb.addActions([self.act_export, self.act_preview, self.act_check_story, self.act_outline, self.act_mcp])
        tb.addSeparator()
        tb.addWidget(self._font_combo)

    def _build_statusbar(self):
        sb = self.statusBar()
        self.lbl_chapter = QLabel("", sb)
        self.lbl_count = QLabel("字数: 0", sb)
        self.lbl_state = QLabel("● 已保存", sb)
        self.lbl_path = QLabel("", sb)
        sb.addWidget(self.lbl_chapter, 1)
        sb.addPermanentWidget(self.lbl_count)
        sb.addPermanentWidget(self.lbl_state)
        sb.addPermanentWidget(self.lbl_path)
        self.clock = ClockLabel(sb)
        self.pomodoro = PomodoroWidget(sb)
        sb.addPermanentWidget(self.clock)
        sb.addPermanentWidget(self.pomodoro)

    # ------------------------------------------------------------------
    # 用户偏好:字号 / 对话格式 / 写作背景
    # ------------------------------------------------------------------
    def _apply_editor_style(self):
        """字号 + 写作背景 + 文字颜色。

        QPlainTextEdit 的文字与背景实际绘制在 viewport 上:
        - 背景色/文字色/背景图片 → viewport 样式表(可靠);
        - 字号 → editor 实例样式表(压过全局 QSS 的 font-size);
        - palette 方案不可行:Qt 样式表会接管并覆盖显式 setPalette。
        """
        family = self.font_family
        # 背景部分(viewport 样式表)
        img = str(self.settings.value("editor/bg_image", ""))
        if img and os.path.exists(img):
            # 图片为整窗背景:编辑器半透明透出,文字保持亮色
            bg, fg = "#141519", "#e8ecf4"
            self.editor.viewport().setStyleSheet(
                "QWidget { background-color: rgba(16, 18, 22, 120);"
                " color: #e8ecf4; }")
        else:
            key = str(self.settings.value("editor/bg_preset", "dark"))
            _label, bg, fg = BG_PRESETS.get(key, BG_PRESETS["dark"])
            self.editor.viewport().setStyleSheet(
                f"QWidget {{ background-color: {bg}; color: {fg}; }}")
        # 字号与选中样式:实例样式表(压过全局 QSS 的 font-size)
        self.editor.setStyleSheet(
            f"QPlainTextEdit {{ background-color: transparent;"
            f" font-family: \"{family}\";"
            f" font-size: {self.font_size}pt;"
            f" selection-background-color: #37415e;"
            f" selection-color: #ffffff; }}")
        # 双保险:直接设置字体属性(无 QSS 覆盖时同样生效)
        self.editor.setFont(QFont(family, self.font_size))
        fm = self.editor.fontMetrics()
        self.editor.setTabStopDistance(4 * fm.horizontalAdvance(" "))
        self._apply_app_theme()
        # 文字色必须用 editor 自身 palette:QPlainTextEdit 用自身 palette
        # 绘制文字,viewport 样式表的 color 不影响文字。放在主题切换后,
        # 避免 app 级 repolish 覆盖。
        pal = self.editor.palette()
        pal.setColor(QPalette.ColorRole.Text, QColor(fg))
        pal.setColor(QPalette.ColorRole.PlaceholderText,
                     QColor(fg).darker(160))
        if img and os.path.exists(img):
            pal.setColor(QPalette.ColorRole.Base, Qt.GlobalColor.transparent)
        self.editor.setPalette(pal)

    def _apply_app_theme(self):
        """写作背景联动整窗主题:
        - 深色 → 深色 QSS;
        - 柔和预设 → 对应浅色主题;
        - 自定义图片 → 整窗铺背景图(面板半透明透出)。"""
        app = QApplication.instance()
        if app is None:
            return
        img = str(self.settings.value("editor/bg_image", ""))
        if img and os.path.exists(img):
            url = img.replace(os.sep, "/")
            app.setStyleSheet(theme.build_image_theme(url))
            return
        key = str(self.settings.value("editor/bg_preset", "dark"))
        if key == "dark":
            app.setStyleSheet(theme.QSS)
        else:
            palette = theme.LIGHT_PALETTES.get(key)
            if palette:
                app.setStyleSheet(theme.build_light_qss(palette))
            else:
                app.setStyleSheet(theme.QSS)

    def _set_font_size(self, size: int):
        if size == self.font_size:
            return
        self.font_size = size
        self.settings.setValue("editor/font_size", size)
        for s, a in self.font_actions.items():
            a.setChecked(s == size)
        self._font_combo.setCurrentIndex([12, 14, 18].index(size))
        self._apply_editor_style()

    def _set_font_family(self, name: str):
        if name == self.font_family:
            return
        self.font_family = name
        self.settings.setValue("editor/font_family", name)
        for n, a in self.font_family_actions.items():
            a.setChecked(n == name)
        self._apply_editor_style()

    def _set_dialogue_style(self, key: str):
        self.dialogue_style = key
        self.settings.setValue("dialogue/style", key)

    def _apply_placeholder(self):
        """空页快捷键提示:按设置显示或清空。"""
        on = str(self.settings.value("editor/placeholder_hint",
                                     "true")).lower() == "true"
        self.editor.setPlaceholderText(PLACEHOLDER_HELP if on else "")

    def _toggle_placeholder(self, on: bool):
        self.settings.setValue("editor/placeholder_hint", on)
        self._apply_placeholder()
        # 同步菜单勾选(setChecked 相同值不触发 toggled,无递归)
        self.act_placeholder.setChecked(on)

    def _set_bg_preset(self, key: str):
        self.settings.setValue("editor/bg_preset", key)
        self.settings.remove("editor/bg_image")
        for k, a in self.bg_actions.items():
            a.setChecked(k == key)
        self._apply_editor_style()

    def _pick_bg_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择写作背景图片", "",
            "图片 (*.png *.jpg *.jpeg *.bmp *.webp *.gif)")
        if not path:
            return
        self.settings.setValue("editor/bg_image", path)
        for a in self.bg_actions.values():
            a.setChecked(False)
        self._apply_editor_style()

    def _clear_bg_image(self):
        self.settings.remove("editor/bg_image")
        key = str(self.settings.value("editor/bg_preset", "dark"))
        for k, a in self.bg_actions.items():
            a.setChecked(k == key)
        self._apply_editor_style()

    # ------------------------------------------------------------------
    # 场景卡片视图
    # ------------------------------------------------------------------
    def rebuild_cards(self):
        self.card_list.clear()
        for ch in self.project.chapters:
            item = QListWidgetItem(self.card_list)
            item.setData(Qt.ItemDataRole.UserRole, ch.id)
            item.setSizeHint(QSize(198, 138))
            card = make_card_widget(ch, self.card_list)
            # 卡片自身挂右键菜单(避免 itemWidget 拦截事件导致菜单不弹)
            card.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            card.customContextMenuRequested.connect(
                lambda _pos, c=ch.id: self._open_card_menu(c))
            self.card_list.setItemWidget(item, card)

    def _refresh_cards(self):
        idx = self.dock_tabs.currentIndex()
        if idx == 1:
            self.rebuild_cards()
        elif idx == 2:
            self.mindmap.rebuild()

    def _on_dock_tab_changed(self, index: int):
        self._card_view_on = (index == 1)
        self.act_card_view.setChecked(self._card_view_on)
        self.act_map_view.setChecked(index == 2)
        if index == 1:
            self.rebuild_cards()
            if self.current_id:
                self._select_card(self.current_id)
        elif index == 2:
            self.mindmap.rebuild()
            if self.current_id:
                self.mindmap.select_node(self.current_id)

    def _select_card(self, cid):
        """在卡片列表中高亮并滚动到指定章节的卡片。"""
        for i in range(self.card_list.count()):
            it = self.card_list.item(i)
            if it.data(Qt.ItemDataRole.UserRole) == cid:
                self.card_list.setCurrentItem(it)
                self.card_list.scrollToItem(
                    it, QAbstractItemView.ScrollHint.PositionAtCenter)
                break

    def _toggle_card_view(self):
        self._card_view_on = not self._card_view_on
        self.act_card_view.setChecked(self._card_view_on)
        self.dock_tabs.setCurrentIndex(1 if self._card_view_on else 0)
        if self._card_view_on:
            self.rebuild_cards()
            self.dock_tree.show()

    def _toggle_map_view(self):
        if self.dock_tabs.currentIndex() == 2:
            self.dock_tabs.setCurrentIndex(0)
        else:
            self.dock_tabs.setCurrentIndex(2)
            self.dock_tree.show()

    def _on_card_clicked(self, item):
        cid = item.data(Qt.ItemDataRole.UserRole)
        if cid:
            self.open_chapter(cid)
            ti = self._tree_items.get(cid)
            if ti:
                self.tree.setCurrentItem(ti)

    # ------------------------------------------------------------------
    # 导出
    # ------------------------------------------------------------------
    def export_doc(self, cid: str | None = None):
        self._save_current_to_model()
        dlg = ExportDialog(self.project, cid or self.current_id, self)
        if cid:
            dlg.scope_combo.setCurrentIndex(1)
        dlg.exec()

    def _set_canvas_flow(self, enabled: bool):
        self.project.use_canvas_flow = enabled
        self.dirty = True
        self._update_window()

    def _story_snapshot(self):
        self._save_current_to_model()
        if not self.project.chapters:
            QMessageBox.information(self, "剧本", "请先创建一个章节。")
            return None
        return Story(self.project)

    def preview_story(self):
        if story := self._story_snapshot():
            PlayDialog(story, self.current_id or next(iter(story.scenes)), self).exec()

    def check_story(self):
        if story := self._story_snapshot():
            dlg = StoryCheckDialog(story, self.current_id or next(iter(story.scenes)), self)
            if dlg.exec() and dlg.target:
                cid, line = dlg.target
                self.open_chapter(cid)
                block = self.editor.document().findBlockByNumber(line - 1)
                if block.isValid():
                    self.editor.setTextCursor(QTextCursor(block))
                    self.editor.centerCursor()
                    self.editor.setFocus()

    # ------------------------------------------------------------------
    # 右键二级菜单:章节树 / 场景卡片 / 素材库
    # ------------------------------------------------------------------
    def _show_tree_menu(self, pos):
        item = self.tree.itemAt(pos)
        cid = None
        if item:
            self.tree.setCurrentItem(item)
            cid = item.data(0, Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        if cid:
            a = menu.addAction("打开章节")
            a.triggered.connect(lambda: self.open_chapter(cid))
            menu.addSeparator()
        a = menu.addAction("新增章节")
        a.triggered.connect(lambda: self.new_chapter())
        if cid:
            a = menu.addAction("新增子章节")
            a.triggered.connect(lambda: self.new_child_chapter())
            menu.addSeparator()
            a = menu.addAction("重命名…")
            a.triggered.connect(lambda: self.rename_chapter(cid))
            a = menu.addAction("删除…")
            a.triggered.connect(lambda: self.delete_chapter(cid))
            menu.addSeparator()
            a = menu.addAction("上移")
            a.triggered.connect(lambda: self.move_chapter(-1, cid))
            a = menu.addAction("下移")
            a.triggered.connect(lambda: self.move_chapter(1, cid))
            menu.addSeparator()
            a = menu.addAction("导出本章节及子章节…")
            a.triggered.connect(lambda: self.export_doc(cid))
            a = menu.addAction("在卡片视图中定位")
            a.triggered.connect(lambda: self.locate_in_cards(cid))
            a = menu.addAction("复制标题")
            a.triggered.connect(lambda: self.copy_title(cid))
            menu.addSeparator()
        a = menu.addAction("全部展开")
        a.triggered.connect(self.tree.expandAll)
        a = menu.addAction("全部折叠")
        a.triggered.connect(self.tree.collapseAll)
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _show_card_menu(self, pos):
        # viewport 空白/边缘区域右键:仅提供新增
        item = self.card_list.itemAt(pos)
        cid = item.data(Qt.ItemDataRole.UserRole) if item else None
        self._open_card_menu(cid)

    def _open_card_menu(self, cid):
        menu = QMenu(self)
        ch = self.project.chapter_by_id(cid) if cid else None
        if ch:
            a = menu.addAction("打开章节")
            a.triggered.connect(lambda: self.open_chapter(cid))
            a = menu.addAction("编辑摘要…")
            a.triggered.connect(lambda: self.edit_summary(cid))
            menu.addSeparator()
        if ch:
            # 与右键章节同级新建
            a = menu.addAction("新增章节")
            a.triggered.connect(lambda: self.new_chapter(ch.parent))
            a = menu.addAction("新增子章节")
            a.triggered.connect(lambda: self.new_child_chapter(cid))
        else:
            a = menu.addAction("新增章节")
            a.triggered.connect(lambda: self.new_chapter())
        if ch:
            a = menu.addAction("重命名…")
            a.triggered.connect(lambda: self.rename_chapter(cid))
            a = menu.addAction("删除…")
            a.triggered.connect(lambda: self.delete_chapter(cid))
            menu.addSeparator()
            a = menu.addAction("上移")
            a.triggered.connect(lambda: self.move_chapter(-1, cid))
            a = menu.addAction("下移")
            a.triggered.connect(lambda: self.move_chapter(1, cid))
            menu.addSeparator()
            a = menu.addAction("导出本章节及子章节…")
            a.triggered.connect(lambda: self.export_doc(cid))
            a = menu.addAction("自由连线到此章节…")
            a.triggered.connect(lambda: self._add_free_link(cid))
            a = menu.addAction("复制标题")
            a.triggered.connect(lambda: self.copy_title(cid))
        menu.exec(QCursor.pos())

    def _show_material_menu(self, kind, pos):
        lst = self.mat_lists[kind]
        item = lst.itemAt(pos)
        name = (item.data(Qt.ItemDataRole.UserRole) if item else None)
        menu = QMenu(self)
        if name:
            a = menu.addAction("插入到正文")
            a.triggered.connect(lambda: self._insert_material(kind, name))
            menu.addSeparator()
        a = menu.addAction(f"新增{MATERIAL_LABELS[kind]}素材…")
        a.triggered.connect(lambda: self._add_material_dialog(kind))
        if name:
            a = menu.addAction("重命名…")
            a.triggered.connect(lambda: self._rename_material(kind, name))
            a = menu.addAction("删除")
            a.triggered.connect(lambda: self._delete_material(kind, name))
            menu.addSeparator()
            a = menu.addAction("关联文件…")
            a.triggered.connect(
                lambda: self._link_material_file(kind, name))
            if self.project.material_file(kind, name):
                a = menu.addAction("打开关联文件")
                a.triggered.connect(
                    lambda: self._open_material_file(kind, name))
                a = menu.addAction("移除关联")
                a.triggered.connect(
                    lambda: self._unlink_material_file(kind, name))
            menu.addSeparator()
            a = menu.addAction("复制名称")
            a.triggered.connect(
                lambda: QApplication.clipboard().setText(name))
        menu.exec(lst.viewport().mapToGlobal(pos))

    def _link_material_file(self, kind, name):
        path, _ = QFileDialog.getOpenFileName(
            self, f"关联{MATERIAL_LABELS[kind]}文件", "",
            "媒体文件 (*.png *.jpg *.jpeg *.bmp *.webp *.gif "
            "*.ogg *.mp3 *.wav *.wmv *.mp4);;所有文件 (*)")
        if path:
            self.project.set_material_file(kind, name, path)
            self._refresh_material_lists()
            self.dirty = True

    def _open_material_file(self, kind, name):
        path = self.project.material_file(kind, name)
        if path and os.path.exists(path):
            ext = os.path.splitext(path)[1].lstrip(".").lower()
            if ext not in _SAFE_OPEN_EXTS:
                QMessageBox.information(
                    self, "提示",
                    f"文件类型 .{ext} 不在安全白名单内,已阻止打开")
                return
            try:
                os.startfile(path)      # Windows 默认程序打开
            except OSError:
                QMessageBox.information(self, "提示", "无法打开文件")
        else:
            QMessageBox.information(self, "提示", "未关联文件或文件不存在")

    def _unlink_material_file(self, kind, name):
        self.project.set_material_file(kind, name, "")
        self._refresh_material_lists()
        self.dirty = True

    def _add_material_dialog(self, kind):
        name, ok = QInputDialog.getText(
            self, f"新增{MATERIAL_LABELS[kind]}素材", "名称:")
        if ok and name.strip():
            if self.project.add_material(kind, name.strip()):
                self._refresh_material_lists()
                self.dirty = True
            else:
                QMessageBox.information(self, "提示", "该名称已存在或为空")

    def _delete_material(self, kind, name):
        ret = QMessageBox.question(
            self, "删除素材",
            f"删除素材「{name}」?\n(不影响正文中已插入的标记)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if ret == QMessageBox.StandardButton.Yes:
            self.project.remove_material(kind, name)
            self._refresh_material_lists()
            self.dirty = True

    def _rename_material(self, kind, old):
        new, ok = QInputDialog.getText(
            self, "重命名素材", f"「{old}」的新名称:", text=old)
        if not ok or not new.strip() or new.strip() == old:
            return
        new = new.strip()
        box = QMessageBox(self)
        box.setWindowTitle("重命名素材")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(f"将素材「{old}」重命名为「{new}」?")
        cb = QCheckBox("同步替换正文中所有旧标记", box)
        box.setCheckBox(cb)
        box.setStandardButtons(QMessageBox.StandardButton.Ok
                               | QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Ok)
        if box.exec() != QMessageBox.StandardButton.Ok:
            return
        if cb.isChecked():
            self._replace_material_refs(kind, old, new)
        self.project.remove_material(kind, old)
        self.project.add_material(kind, new)
        self._refresh_material_lists()
        self.dirty = True

    def _replace_material_refs(self, kind, old, new):
        old_tag = MATERIAL_TEMPLATE.format(kind=kind, name=old)
        new_tag = MATERIAL_TEMPLATE.format(kind=kind, name=new)
        changed_current = False
        for ch in self.project.chapters:
            if old_tag in ch.content:
                ch.content = ch.content.replace(old_tag, new_tag)
                if ch.id == self.current_id:
                    changed_current = True
        if changed_current:
            ch = self.project.chapter_by_id(self.current_id)
            if ch:
                self.editor.setPlainText(ch.content)

    def edit_summary(self, cid=None):
        ch = self.project.chapter_by_id(cid or self._selected_cid())
        if ch is None:
            return
        text, ok = QInputDialog.getMultiLineText(
            self, "编辑摘要", f"「{ch.title}」的摘要:", ch.summary)
        if ok:
            ch.summary = text
            self.dirty = True
            self._refresh_cards()

    def copy_title(self, cid=None):
        ch = self.project.chapter_by_id(cid or self._selected_cid())
        if ch is None:
            return
        QApplication.clipboard().setText(ch.title)

    def _add_free_link(self, cid):
        """菜单辅助:选择目标章节建立自由连线(也可在画布 Ctrl+拖拽)。"""
        others = [c.title for c in self.project.chapters if c.id != cid]
        if not others:
            QMessageBox.information(self, "自由连线", "没有可连接的其他章节")
            return
        dlg = QuickPickDialog(self, "自由连线目标章节", others,
                              allow_new=False)
        if dlg.exec() and dlg.selected():
            target = next((c for c in self.project.chapters
                           if c.title == dlg.selected()), None)
            if target and self.project.add_link(cid, target.id):
                self.dirty = True
                self.mindmap.rebuild()

    def locate_in_cards(self, cid):
        if not self._card_view_on:
            self._card_view_on = True
            self.act_card_view.setChecked(True)
        self.dock_tabs.setCurrentIndex(1)
        self.dock_tree.show()
        self.rebuild_cards()
        self._select_card(cid)

    # ------------------------------------------------------------------
    # 章节树 ↔ 模型
    # ------------------------------------------------------------------
    def rebuild_tree(self):
        self._suppress_tree_signal = True
        self.tree.clear()
        self._tree_items = {}
        for c in self.project.chapters:
            if not c.parent:
                self._add_tree_item(None, c)
        self._suppress_tree_signal = False
        self.outline_panel.refresh()
        self._refresh_cards()

    def _add_tree_item(self, parent_item, chapter):
        item = QTreeWidgetItem([chapter.title])
        item.setData(0, Qt.ItemDataRole.UserRole, chapter.id)
        if parent_item is None:
            self.tree.addTopLevelItem(item)
        else:
            parent_item.addChild(item)
        self._tree_items[chapter.id] = item
        for c in self.project.chapters:
            if c.parent == chapter.id:
                self._add_tree_item(item, c)

    def _sync_tree_to_model(self):
        """拖拽后:重排章节为先序遍历,并修正 parent 关系。"""
        order: list = []
        seen: set[str] = set()

        def walk(item, parent_id: str):
            cid = item.data(0, Qt.ItemDataRole.UserRole)
            if cid in seen:
                return
            seen.add(cid)
            ch = self.project.chapter_by_id(cid)
            if ch:
                ch.parent = parent_id
                order.append(ch)
            for i in range(item.childCount()):
                walk(item.child(i), cid)

        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i), "")
        self.project.chapters = order
        self.outline_panel.refresh()
        self.dirty = True
        self._update_window()
        self._refresh_cards()

    def _on_tree_current_changed(self, current, _prev):
        if self._suppress_tree_signal or current is None:
            return
        self.open_chapter(current.data(0, Qt.ItemDataRole.UserRole))

    def _select_first_chapter(self):
        top = self.tree.topLevelItem(0)
        if top:
            self.open_chapter(top.data(0, Qt.ItemDataRole.UserRole))
        else:
            self.current_id = None
            self.outline_panel.set_current_chapter(None)
            with QSignalBlocker(self.editor):
                self.editor.clear()
            self.editor.setReadOnly(True)
            self._update_window()

    def open_chapter(self, cid: str):
        ch = self.project.chapter_by_id(cid)
        if ch is None:
            return
        if item := self._tree_items.get(cid):
            with QSignalBlocker(self.tree):
                self.tree.setCurrentItem(item)
        if cid == self.current_id:
            return
        self._save_current_to_model()
        self.current_id = cid
        self.outline_panel.set_current_chapter(cid)
        self.editor.setReadOnly(False)
        with QSignalBlocker(self.editor):
            self.editor.setPlainText(ch.content)
        self._update_window()
        self._refresh_cards()
        idx = self.dock_tabs.currentIndex()
        if idx == 1:
            self._select_card(cid)
        elif idx == 2:
            self.mindmap.select_node(cid)

    def _save_current_to_model(self):
        if self.current_id:
            ch = self.project.chapter_by_id(self.current_id)
            if ch:
                ch.content = self.editor.toPlainText()

    # ------------------------------------------------------------------
    # 章节操作
    # ------------------------------------------------------------------
    def _current_chapter(self):
        item = self.tree.currentItem()
        if item is None:
            return None
        return self.project.chapter_by_id(
            item.data(0, Qt.ItemDataRole.UserRole))

    def new_chapter(self, parent_id: str | None = None):
        """新建章节:默认与当前选中章节同级,可显式指定父级。"""
        title, ok = QInputDialog.getText(self, "新建章节", "章节标题:",
                                         text="新章节")
        if not ok or not title.strip():
            return
        if parent_id is None:
            cur = self._current_chapter()
            parent_id = cur.parent if cur else ""
        ch = self.project.new_chapter(title.strip(), parent_id)
        self.dirty = True
        self.rebuild_tree()
        self.tree.setCurrentItem(self._tree_items.get(ch.id))
        self.open_chapter(ch.id)

    def new_child_chapter(self, parent_cid: str | None = None):
        # 作为指定章节(或树中当前章节)的"场景"层级子章节
        parent = (self.project.chapter_by_id(parent_cid)
                  if parent_cid else self._current_chapter())
        if parent is None:
            self.new_chapter("")
            return
        title, ok = QInputDialog.getText(self, "新建子章节",
                                         f"「{parent.title}」下的子章节标题:",
                                         text="新场景")
        if not ok or not title.strip():
            return
        ch = self.project.new_chapter(title.strip(), parent.id)
        self.dirty = True
        self.rebuild_tree()
        self.tree.setCurrentItem(self._tree_items.get(ch.id))
        self.open_chapter(ch.id)

    def rename_chapter(self, cid: str | None = None):
        ch = self.project.chapter_by_id(cid or self._selected_cid())
        if ch is None:
            return
        title, ok = QInputDialog.getText(self, "重命名", "标题:",
                                         text=ch.title)
        if not ok or not title.strip():
            return
        ch.title = title.strip()
        item = self._tree_items.get(ch.id)
        if item:
            item.setText(0, ch.title)
        self.outline_panel.refresh()
        self.dirty = True
        self._update_window()
        self._refresh_cards()

    def delete_chapter(self, cid: str | None = None):
        ch = self.project.chapter_by_id(cid or self._selected_cid())
        if ch is None:
            return
        ret = QMessageBox.question(
            self, "删除章节",
            f"确定删除「{ch.title}」及其全部子章节?此操作不可撤销。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if ret != QMessageBox.StandardButton.Yes:
            return
        self._save_current_to_model()
        self.project.remove_chapter(ch.id)
        self.current_id = None
        self.dirty = True
        self.rebuild_tree()
        self._select_first_chapter()

    def move_chapter(self, delta: int, cid: str | None = None):
        ch = self.project.chapter_by_id(cid or self._selected_cid())
        if ch is None:
            return
        chs = self.project.chapters
        idx = next(i for i, c in enumerate(chs) if c.id == ch.id)
        start, end = self._subtree_range(idx)
        # 找同级前/后一个块
        target = None
        if delta < 0:
            for i in range(start - 1, -1, -1):
                if chs[i].parent == ch.parent:
                    target = i
                    break
        else:
            for i in range(end + 1, len(chs)):
                if chs[i].parent == ch.parent:
                    target = i
                    break
        if target is None:
            return
        ts, te = self._subtree_range(target)
        block_a, block_b = chs[start:end + 1], chs[ts:te + 1]
        if delta < 0:
            chs[ts:te + 1], chs[start:end + 1] = block_a, block_b
        else:
            chs[start:end + 1], chs[ts:te + 1] = block_b, block_a
        self.dirty = True
        self.rebuild_tree()
        item = self._tree_items.get(ch.id)
        if item:
            self.tree.setCurrentItem(item)
        if self.dock_tabs.currentIndex() == 1:
            self._select_card(ch.id)

    def _selected_cid(self):
        item = self.tree.currentItem()
        if item is None:
            return None
        return item.data(0, Qt.ItemDataRole.UserRole)

    def _subtree_range(self, idx: int):
        chs = self.project.chapters
        depths: dict[str, int] = {}

        def depth(c) -> int:
            if c.id in depths:
                return depths[c.id]
            d = 0 if not c.parent else depth(
                chs[next(i for i, x in enumerate(chs) if x.id == c.parent)]) + 1
            depths[c.id] = d
            return d

        d0 = depth(chs[idx])
        end = idx
        for i in range(idx + 1, len(chs)):
            if depth(chs[i]) <= d0:
                break
            end = i
        return idx, end

    def switch_chapter(self, delta: int):
        if not self.project.chapters:
            return
        items = [self.tree.topLevelItem(i) for i in range(
            self.tree.topLevelItemCount())]
        cur = self.tree.currentItem()
        if cur is None:
            self._select_first_chapter()
            return
        # 先序遍历收集所有节点
        flat = []

        def collect(it):
            flat.append(it)
            for i in range(it.childCount()):
                collect(it.child(i))

        for t in items:
            collect(t)
        if not flat:
            return
        idx = flat.index(cur)
        nxt = flat[(idx + delta) % len(flat)]
        self.tree.setCurrentItem(nxt)

    # ------------------------------------------------------------------
    # 插入:角色对话 / 素材
    # ------------------------------------------------------------------
    def _insert_dialogue(self, name: str):
        if self.editor.isReadOnly():
            return
        if not name:
            return
        cursor = self.editor.textCursor()
        # 新对话总是从行尾另起:先跳到当前块末尾,保证上一句完整
        # (写完一句后光标常停在「」内,直接换行会截断上一句)
        cursor.movePosition(cursor.MoveOperation.EndOfBlock)
        block_text = cursor.block().text()
        prefix = "" if not block_text.strip() else "\n"
        cursor.insertText(
            prefix + dialogue_template(self.dialogue_style).format(name=name))
        # 光标移入引号内(无引号样式则留在冒号后)
        if self.dialogue_style != "plain":
            cursor.movePosition(
                cursor.MoveOperation.Left, cursor.MoveMode.MoveAnchor, 1)
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()

    def insert_choice_template(self):
        """插入分支选择肢标记 [choice:提示语],选中提示语方便直接修改。

        插在章节最后，子章节与画布出线的目标标题就是选项。
        """
        cursor = self.editor.textCursor()
        cursor.movePosition(cursor.MoveOperation.EndOfBlock)
        block_text = cursor.block().text()
        prefix = "" if not block_text.strip() else "\n"
        template = "[choice:提示语]"
        cursor.insertText(prefix + template)
        # 选中「提示语」三个字,直接打字替换(想无提示则删掉即可)
        cursor.movePosition(
            cursor.MoveOperation.Left, cursor.MoveMode.MoveAnchor, 1)
        cursor.movePosition(
            cursor.MoveOperation.Left, cursor.MoveMode.KeepAnchor, 3)
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()

    def pick_character(self):
        """Ctrl+K:打开右侧面板并聚焦角色列表(不再弹窗)。"""
        self.dock_materials.show()
        self.mat_tabs.setCurrentIndex(0)     # 0 = 角色 tab
        self.role_list.setFocus()
        if not self.project.characters:
            QMessageBox.information(
                self, "角色面板",
                "角色列表为空。\n点击「＋ 新增角色」添加,然后双击角色名插入对话。")

    # -- 角色面板:新增 / 重命名 / 删除 / 复制(右键二级菜单) ----------
    def _refresh_roles(self):
        cur = (self.role_list.currentItem().text()
               if self.role_list.currentItem() else "")
        self.role_list.clear()
        self.role_list.addItems(self.project.characters)
        if cur:
            items = self.role_list.findItems(cur, Qt.MatchFlag.MatchExactly)
            if items:
                self.role_list.setCurrentItem(items[0])

    def _show_role_menu(self, pos):
        lst = self.role_list
        item = lst.itemAt(pos)
        name = item.text() if item else None
        menu = QMenu(self)
        if name:
            a = menu.addAction("插入对话")
            a.triggered.connect(lambda: self._insert_dialogue(name))
            menu.addSeparator()
        a = menu.addAction("＋ 新增角色…")
        a.triggered.connect(self._add_character_dialog)
        if name:
            a = menu.addAction("重命名…")
            a.triggered.connect(lambda: self._rename_character(name))
            a = menu.addAction("删除")
            a.triggered.connect(lambda: self._delete_character(name))
            menu.addSeparator()
            a = menu.addAction("复制名称")
            a.triggered.connect(
                lambda: QApplication.clipboard().setText(name))
        menu.exec(lst.viewport().mapToGlobal(pos))

    def _add_character_dialog(self):
        name, ok = QInputDialog.getText(self, "新增角色", "角色名:")
        if ok and name.strip():
            if self.project.add_character(name.strip()):
                self._refresh_roles()
                self.dirty = True
            else:
                QMessageBox.information(self, "提示", "该角色已存在或为空")

    def _rename_character(self, old):
        new, ok = QInputDialog.getText(
            self, "重命名角色", f"「{old}」的新名称:", text=old)
        if not ok or not new.strip() or new.strip() == old:
            return
        new = new.strip()
        if new in self.project.characters:
            QMessageBox.information(self, "提示", "该角色名已存在")
            return
        self.project.characters[self.project.characters.index(old)] = new
        QMessageBox.information(
            self, "重命名角色",
            f"已重命名为「{new}」。\n正文中已插入的「{old}」对话不会自动更新。")
        self._refresh_roles()
        self.dirty = True

    def _delete_character(self, name):
        ret = QMessageBox.question(
            self, "删除角色",
            f"删除角色「{name}」?\n(不影响正文中已插入的对话)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if ret == QMessageBox.StandardButton.Yes:
            self.project.remove_character(name)
            self._refresh_roles()
            self.dirty = True

    def _quick_dialogue(self, n: int):
        if 1 <= n <= len(self.project.characters):
            self._insert_dialogue(self.project.characters[n - 1])

    def _insert_material(self, kind: str, name: str):
        if self.editor.isReadOnly():
            return
        if not name:
            return
        cursor = self.editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        prefix = "\n" if cursor.block().text().strip() else ""
        cursor.insertText(prefix + MATERIAL_TEMPLATE.format(kind=kind, name=name))
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()

    def pick_material(self, kind: str):
        items = self.project.materials.get(kind, [])
        dlg = QuickPickDialog(
            self, f"插入{MATERIAL_LABELS[kind]}素材", items,
            allow_new=True,
            hint=f"回车插入 {MATERIAL_TEMPLATE.format(kind=kind, name='名称')};"
                 "输入新名字回车可加入素材库")
        if dlg.exec() and dlg.selected():
            name = dlg.selected()
            if name not in items:
                self.project.add_material(kind, name)
                self._refresh_material_lists()
                self.dirty = True
            self._insert_material(kind, name)
        else:
            self.editor.setFocus()

    def _refresh_material_lists(self):
        for kind, lst in self.mat_lists.items():
            cur = (lst.currentItem().data(Qt.ItemDataRole.UserRole)
                   if lst.currentItem() else "")
            lst.clear()
            for name in self.project.materials.get(kind, []):
                item = QListWidgetItem(name)
                item.setData(Qt.ItemDataRole.UserRole, name)
                path = self.project.material_file(kind, name)
                if path:
                    item.setText(f"{name} 📎")
                    item.setToolTip(path)
                lst.addItem(item)
            if cur:
                items = lst.findItems(cur, Qt.MatchFlag.MatchExactly)
                if items:
                    lst.setCurrentItem(items[0])

    def open_material_manager(self):
        dlg = MaterialManager(self.project, self)
        if dlg.exec() == dlg.DialogCode.Accepted:
            self._refresh_material_lists()
            self._refresh_roles()
            self.dirty = True

    # ------------------------------------------------------------------
    # 查找 / 面板切换
    # ------------------------------------------------------------------
    def search_all(self):
        """跨章节搜索:结果双击后跳转章节并定位到行。"""
        self._save_current_to_model()
        dlg = SearchDialog(self.project, self)
        if dlg.exec() and dlg.selected():
            cid, line_no = dlg.selected()
            self.open_chapter(cid)
            block = self.editor.document().findBlockByNumber(max(line_no - 1, 0))
            cursor = self.editor.textCursor()
            cursor.setPosition(block.position())
            self.editor.setTextCursor(cursor)
            self.editor.centerCursor()
            self.editor.setFocus()

    def toggle_find(self):
        if self.find_bar.isVisible():
            self.find_bar.hide()
        else:
            self.find_bar.show()
            self.find_bar.find_edit.setFocus()

    def toggle_tree_dock(self):
        self.dock_tree.setVisible(not self.dock_tree.isVisible())

    def toggle_material_dock(self):
        self.dock_materials.setVisible(not self.dock_materials.isVisible())

    def _set_tree_mode(self, mode: int):
        """0=并入正文(停靠) 1=小窗(浮动) 2=最小化(隐藏)"""
        if mode == 0:
            self.dock_tree.setFloating(False)
            self.dock_tree.show()
        elif mode == 1:
            self.dock_tree.setFloating(True)
            self.dock_tree.show()
            self.dock_tree.resize(300, 500)
        else:
            self.dock_tree.hide()
        self.editor.setFocus()

    # ------------------------------------------------------------------
    # 文件操作
    # ------------------------------------------------------------------
    def _window_title(self) -> str:
        star = "*" if self.dirty else ""
        name = os.path.basename(self.filepath) if self.filepath else "未保存"
        return f"{star}{self.project.title} - {name} - VN Studio"

    def tab_label(self) -> str:
        """多项目标签页显示的标题(项目名 + 未保存标记)。"""
        return f"{'*' if self.dirty else ''}{self.project.title}"

    def _update_window(self):
        self.setWindowTitle(self._window_title())
        self.titleChanged.emit(self.tab_label())
        ch = self._current_chapter()
        self.lbl_chapter.setText(f"当前: {ch.title if ch else '—'}")
        self.lbl_count.setText(f"字数: {len(self.editor.toPlainText())}")
        if self.project.backup_recovery_path:
            state = "● 已从备份恢复"
        elif not self.filepath:
            state = "● 尚未保存"
        else:
            state = "● 有未保存修改" if self.dirty else "● 已保存"
        self.lbl_state.setText(state)
        self.lbl_path.setText(self.filepath or "")
        if self.dock_mcp.isVisible() and self.filepath != self.mcp_panel.filepath:
            self.mcp_panel.refresh(self.filepath, self.project)
        editing = self.current_id is not None
        for action in (self.act_choice, self.act_dialogue, self.act_bg, self.act_bgm, self.act_sfx):
            action.setEnabled(editing)

    def _on_text_changed(self):
        self.dirty = True
        self._update_window()

    def _poll_project(self):
        if not self.isVisible() or QApplication.activeModalWidget():
            return
        pending = self._sync_external_project()
        if self.dock_mcp.isVisible():
            self.mcp_panel.refresh(self.filepath, self.project, pending=pending)

    def _sync_external_project(self) -> bool:
        if not self.filepath or self.project.backup_recovery_path:
            return False
        try:
            revision = file_revision(self.filepath)
        except OSError:
            return False
        if revision is None or revision == self.project.disk_revision:
            return False
        if self.dirty:
            self.lbl_state.setText("● 有外部更新 · 本地未保存")
            return True
        self.reload_from_disk(automatic=True)
        return False

    def reload_from_disk(self, checked=False, *, automatic=False):
        if not self.filepath or (self.dirty and (automatic or not self._confirm_discard())):
            return False
        try:
            updated = load(self.filepath, recover=not automatic)
        except LoadError as error:
            if not automatic:
                QMessageBox.warning(self, "重新加载失败", str(error))
            return False
        selected = self.current_id
        cursor_position = self.editor.textCursor().position()
        self.current_id = None
        self.project = updated
        self.dirty = False
        self.outline_panel.chapter_id = None
        with QSignalBlocker(self.act_canvas_flow):
            self.act_canvas_flow.setChecked(updated.use_canvas_flow)
        self.rebuild_tree()
        self._refresh_material_lists()
        self._refresh_roles()
        if selected and updated.chapter_by_id(selected):
            self.open_chapter(selected)
            cursor = self.editor.textCursor()
            cursor.setPosition(min(cursor_position, self.editor.document().characterCount() - 1))
            self.editor.setTextCursor(cursor)
        else:
            self._select_first_chapter()
        self._update_window()
        self.statusBar().showMessage("已加载磁盘中的项目更新。", 6000)
        return True

    def _on_autosave(self):
        if self.dirty and self.filepath:
            self._save_to(self.filepath, automatic=True)

    def _save_to(self, path: str, *, automatic: bool = False) -> bool:
        self._save_current_to_model()
        try:
            if self.filepath and path_key(path) == path_key(self.filepath):
                save(self.project, path, expected_revision=self.project.disk_revision)
            else:
                save(self.project, path)
        except SaveConflict as error:
            self.lbl_state.setText("● 保存冲突 · 修改仍保留")
            if automatic:
                self.statusBar().showMessage(str(error), 8000)
            else:
                QMessageBox.warning(self, "保存冲突", str(error))
            return False
        except (OSError, ValueError) as error:
            log.warning("保存项目失败 %s: %s", path, error)
            self.lbl_state.setText("● 保存失败")
            if automatic:
                self.statusBar().showMessage("自动保存失败，修改仍保留在编辑器中。", 6000)
            else:
                QMessageBox.critical(self, "保存失败", f"无法保存项目。可尝试另存为。\n\n{error}")
            return False
        self.filepath = path
        self.dirty = False
        self._update_window()
        if not automatic:
            self._record_recent()
        return True

    def save_project(self) -> bool:
        return self._save_to(self.filepath) if self.filepath else self.save_project_as()

    def _record_recent(self):
        if self.filepath:
            record_project(self.settings, self.filepath)

    def save_project_as(self) -> bool:
        ensure_projects_dir()
        path, _ = QFileDialog.getSaveFileName(
            self, "另存为",
            os.path.join(DEFAULT_PROJECTS_DIR, f"{self.project.title}.json"),
            "VN Studio 项目 (*.json)")
        if not path:
            return False
        if not path.lower().endswith(".json"):
            path += ".json"
            if os.path.exists(path) and (not self.filepath or path_key(path) != path_key(self.filepath)):
                answer = QMessageBox.question(self, "覆盖项目", f"{path} 已经存在。确定覆盖？")
                if answer != QMessageBox.StandardButton.Yes:
                    return False
        if self.path_in_use and self.path_in_use(path, self):
            QMessageBox.warning(self, "路径已打开", "这个项目已在另一标签页中打开，请选择其他路径。")
            return False
        return self._save_to(path)

    def new_project(self):
        if self.multi_mode:
            self.newProjectRequested.emit()      # 容器:新建标签
            return
        if not self._confirm_discard():
            return
        self.project = Project()
        with QSignalBlocker(self.act_canvas_flow):
            self.act_canvas_flow.setChecked(self.project.use_canvas_flow)
        self.filepath = None
        self.current_id = None
        self.outline_panel.chapter_id = None
        self.dirty = False
        self.rebuild_tree()
        self._select_first_chapter()
        self._update_window()

    def open_project(self):
        if self.multi_mode:
            self.openProjectRequested.emit()     # 容器:打开到新标签
            return
        if not self._confirm_discard():
            return
        ensure_projects_dir()
        path, _ = QFileDialog.getOpenFileName(
            self, "打开项目", DEFAULT_PROJECTS_DIR,
            "VN Studio 项目 (*.json)")
        if not path:
            return
        try:
            self.project = load(path)
        except Exception as e:
            QMessageBox.critical(self, "打开失败", f"无法读取项目文件:\n{e}")
            return
        with QSignalBlocker(self.act_canvas_flow):
            self.act_canvas_flow.setChecked(self.project.use_canvas_flow)
        self.filepath = path
        self.current_id = None
        self.outline_panel.chapter_id = None
        self.dirty = False
        self.rebuild_tree()
        self._select_first_chapter()
        self._update_window()
        self._record_recent()

    def _confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        ret = QMessageBox.question(
            self, "未保存的修改",
            "当前项目有未保存的修改,确定丢弃?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        return ret == QMessageBox.StandardButton.Yes

    # ------------------------------------------------------------------
    # 关闭 / 帮助
    # ------------------------------------------------------------------
    def closeEvent(self, event):
        if self.dirty:
            if self.filepath:
                if not self.save_project():
                    event.ignore()
                    return
            else:
                ret = QMessageBox.question(
                    self, "保存项目", "项目尚未保存，是否保存？",
                    QMessageBox.StandardButton.Save
                    | QMessageBox.StandardButton.Discard
                    | QMessageBox.StandardButton.Cancel)
                if ((ret == QMessageBox.StandardButton.Save and not self.save_project_as())
                        or ret == QMessageBox.StandardButton.Cancel):
                    event.ignore()
                    return
        event.accept()
        self.closed.emit()

    def show_help(self):
        HelpDialog(self).exec()

# --------------------------------------------------------------------------
# 模块化使用指南(F1)
# --------------------------------------------------------------------------

class HelpDialog(QDialog):
    """模块化快捷键帮助:HTML 卡片式分组展示。"""

    HTML = """
<body style="font-family:'微软雅黑',sans-serif;background:#1b1d21;color:#d6d8dc;margin:0;padding:12px;">
<h2 style="color:#e8ecf4;margin:0 0 4px;">VN Studio · 使用指南</h2>
<p style="color:#8b9199;font-size:12px;margin:0 0 14px;">视觉小说剧本创作器 —— 快捷键与模块速查</p>

<div style="background:#232529;border:1px solid #31343a;border-radius:10px;padding:10px 14px;margin-bottom:10px;">
<h3 style="color:#7aa2f7;font-size:14px;margin:0 0 6px;">📁 文件</h3>
<table style="border-collapse:collapse;width:100%;font-size:13px;">
<tr><td style="padding:3px 8px;color:#8b9199;width:230px;">Ctrl+N / Ctrl+O</td><td style="padding:3px 8px;">新建项目 / 打开项目(多项目=新标签)</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">Ctrl+S / Ctrl+Shift+S</td><td style="padding:3px 8px;">保存 / 另存为(首次保存选一次路径,之后自动覆盖)</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">Ctrl+E</td><td style="padding:3px 8px;">导出文档(txt / md / docx / Ren'Py 脚本)</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">Ctrl+W / Ctrl+Q</td><td style="padding:3px 8px;">关闭当前项目 / 退出全部</td></tr>
</table>
</div>

<div style="background:#232529;border:1px solid #31343a;border-radius:10px;padding:10px 14px;margin-bottom:10px;">
<h3 style="color:#7aa2f7;font-size:14px;margin:0 0 6px;">✏️ 编辑</h3>
<table style="border-collapse:collapse;width:100%;font-size:13px;">
<tr><td style="padding:3px 8px;color:#8b9199;width:230px;">Ctrl+Z / Ctrl+Y</td><td style="padding:3px 8px;">撤销 / 重做</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">Ctrl+F / Ctrl+H</td><td style="padding:3px 8px;">查找(Enter 下一个) / 查找替换</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">Ctrl+Shift+F</td><td style="padding:3px 8px;">跨章节全文搜索(双击结果跳转定位)</td></tr>
</table>
</div>

<div style="background:#232529;border:1px solid #31343a;border-radius:10px;padding:10px 14px;margin-bottom:10px;">
<h3 style="color:#7aa2f7;font-size:14px;margin:0 0 6px;">🎭 写作插入</h3>
<table style="border-collapse:collapse;width:100%;font-size:13px;">
<tr><td style="padding:3px 8px;color:#8b9199;width:230px;">Ctrl+K</td><td style="padding:3px 8px;">打开角色面板(双击角色名插入对话)</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">Ctrl+1 ~ Ctrl+9</td><td style="padding:3px 8px;">快速插入前 9 位角色对话</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">Ctrl+B / Ctrl+M / Ctrl+Shift+M</td><td style="padding:3px 8px;">插入背景 / 音乐 / 音效素材名</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">Ctrl+R / Ctrl+Shift+R</td><td style="padding:3px 8px;">试玩 / 剧本检查</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">Ctrl+Alt+C</td><td style="padding:3px 8px;">插入分支选择肢 [choice:提示语]</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">插入 → 对话格式</td><td style="padding:3px 8px;">「」内置 / 外置 / 无引号</td></tr>
</table>
</div>

<div style="background:#232529;border:1px solid #31343a;border-radius:10px;padding:10px 14px;margin-bottom:10px;">
<h3 style="color:#7aa2f7;font-size:14px;margin:0 0 6px;">📚 章节</h3>
<table style="border-collapse:collapse;width:100%;font-size:13px;">
<tr><td style="padding:3px 8px;color:#8b9199;width:230px;">Ctrl+Shift+N / Ctrl+Alt+N</td><td style="padding:3px 8px;">新建章节 / 新建子章节</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">F2 / Delete</td><td style="padding:3px 8px;">重命名 / 删除(含子章节)</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">Ctrl+Alt+↑/↓</td><td style="padding:3px 8px;">章节上移 / 下移</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">Ctrl+Alt+←/→</td><td style="padding:3px 8px;">上一章节 / 下一章节</td></tr>
</table>
</div>

<div style="background:#232529;border:1px solid #31343a;border-radius:10px;padding:10px 14px;margin-bottom:10px;">
<h3 style="color:#7aa2f7;font-size:14px;margin:0 0 6px;">🖼️ 视图</h3>
<table style="border-collapse:collapse;width:100%;font-size:13px;">
<tr><td style="padding:3px 8px;color:#8b9199;width:230px;">Ctrl+D / Ctrl+Shift+D</td><td style="padding:3px 8px;">显示/隐藏 章节面板 / 素材库面板</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">章节面板</td><td style="padding:3px 8px;">章节树 / 场景卡片 / 思维导图画布 三视图</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">Ctrl+Alt+O</td><td style="padding:3px 8px;">写作大纲：并排编辑提示，可切换小窗并关联章节</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">视图菜单</td><td style="padding:3px 8px;">书写字体 / 文字大小 / 写作背景(整窗主题联动) / 空页提示</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">画布操作</td><td style="padding:3px 8px;">拖节点=移动;拖右侧橙色端口=连线;中键拖动=平移;滚轮=缩放;Delete=删选中连线</td></tr>
</table>
</div>

<div style="background:#232529;border:1px solid #31343a;border-radius:10px;padding:10px 14px;margin-bottom:10px;">
<h3 style="color:#7aa2f7;font-size:14px;margin:0 0 6px;">🏷️ 正文标记速查</h3>
<table style="border-collapse:collapse;width:100%;font-size:13px;">
<tr><td style="padding:3px 8px;color:#8b9199;width:230px;">[bg:名称] / [bgm:名称] / [sfx:名称]</td><td style="padding:3px 8px;">背景 / 音乐 / 音效(素材名可从右侧面板选)</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">[choice:提示语]</td><td style="padding:3px 8px;">放在章节最后，子章节与画布出线的目标标题就是选项</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">角色名:「台词」</td><td style="padding:3px 8px;">对话;支持 「」外置 / 无引号 两种格式</td></tr>
</table>
</div>

<div style="background:#232529;border:1px solid #31343a;border-radius:10px;padding:10px 14px;">
<h3 style="color:#7aa2f7;font-size:14px;margin:0 0 6px;">⚙️ 其他</h3>
<table style="border-collapse:collapse;width:100%;font-size:13px;">
<tr><td style="padding:3px 8px;color:#8b9199;width:230px;">自动保存</td><td style="padding:3px 8px;">每 60 秒(已有保存路径时);启动自动恢复上次项目</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">素材库面板</td><td style="padding:3px 8px;">双击插入;右键 关联文件/重命名/删除;+ 按钮新增</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">状态栏</td><td style="padding:3px 8px;">番茄钟(点击时间可输入分钟)+ 本地时钟</td></tr>
<tr><td style="padding:3px 8px;color:#8b9199;">项目文件</td><td style="padding:3px 8px;">默认保存到 我的文档/VNStudioProjects/,单 JSON 文件</td></tr>
</table>
</div>
</body>
"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("VN Studio · 使用指南")
        self.resize(680, 700)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        browser = QTextBrowser(self)
        browser.setHtml(self.HTML)
        lay.addWidget(browser, 1)
        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Close, self)
        btns.rejected.connect(self.accept)
        lay.addWidget(btns)


# --------------------------------------------------------------------------
# 多项目标签页容器
# --------------------------------------------------------------------------

class MultiProjectWindow(QMainWindow):
    """多项目并行:每个标签页是一个独立项目工作区(MainWindow)。"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("VN Studio")
        self.resize(1280, 820)
        self.setWindowIcon(QIcon(resource_path("vnstudio.ico")))  # 任务栏图标

        self._closing = False
        self.settings = app_settings()
        self.pages = QStackedWidget(self)
        self.setCentralWidget(self.pages)
        self.home = ProjectDashboard(DEFAULT_PROJECTS_DIR, PORTABLE_PROJECTS_DIR)
        self.home.new_requested.connect(self.new_project_tab)
        self.home.browse_requested.connect(self.open_project_tab)
        self.home.project_requested.connect(self._open_from_ui)
        self.home.folder_requested.connect(self._open_project_folder)
        self.home.trash_requested.connect(self._trash_project)
        self.home.sample_requested.connect(self.open_sample_project)
        self.home.refresh_requested.connect(self.refresh_projects)
        self.home.resume_requested.connect(self.show_editor)
        self.pages.addWidget(self.home)
        self.tabs = QTabWidget(self.pages)
        self.tabs.setTabsClosable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.setMovable(True)
        self.tabs.setTabBarAutoHide(True)   # 单项目时不显示标签栏
        self.tabs.tabCloseRequested.connect(self._close_tab)
        self.pages.addWidget(self.tabs)

        m_file = self.menuBar().addMenu("项目")
        home_action = QAction("项目首页", self)
        home_action.setShortcut(QKeySequence("Ctrl+Shift+H"))
        home_action.triggered.connect(self.show_home)
        m_file.addAction(home_action)
        m_file.addSeparator()
        m_tags = m_file.addMenu("标签")
        self.act_new_tab = QAction("新建项目标签", self)
        self.act_new_tab.triggered.connect(self.new_project_tab)
        self.act_open_tab = QAction("打开项目到新标签…", self)
        self.act_open_tab.triggered.connect(self.open_project_tab)
        self.act_close_tab = QAction("关闭当前标签", self)
        self.act_close_tab.triggered.connect(self.close_current_tab)
        m_tags.addActions([self.act_new_tab, self.act_open_tab,
                           self.act_close_tab])
        m_file.addAction("打开分支示例", self.open_sample_project)
        m_file.addSeparator()
        self.act_quit = QAction("退出 VN Studio", self)
        self.act_quit.setShortcut(QKeySequence("Ctrl+Q"))
        self.act_quit.triggered.connect(self.close)
        m_file.addAction(self.act_quit)
        self.show_home()

    def show_home(self):
        self.refresh_projects()
        self.home.resume.setVisible(self.tabs.count() > 0)
        self.pages.setCurrentWidget(self.home)
        self.act_close_tab.setEnabled(False)
        self.act_new_tab.setShortcut(QKeySequence("Ctrl+N"))
        self.act_open_tab.setShortcut(QKeySequence("Ctrl+O"))
        self.home.search.setFocus()

    def show_editor(self):
        if self.tabs.count():
            self.pages.setCurrentWidget(self.tabs)
            self.act_close_tab.setEnabled(True)
            self.act_new_tab.setShortcut(QKeySequence())
            self.act_open_tab.setShortcut(QKeySequence())
            self.tabs.currentWidget().editor.setFocus()

    def refresh_projects(self):
        projects = list_projects(DEFAULT_PROJECTS_DIR, recent_paths(self.settings), PORTABLE_PROJECTS_DIR)
        self.home.set_projects(projects)

    def open_sample_project(self):
        self.add_project(route_demo_project())

    # -- 标签管理 --------------------------------------------------------
    def add_project(self, project: Project,
                    filepath: str | None = None) -> MainWindow:
        win = MainWindow(project, filepath)
        win.multi_mode = True
        win.path_in_use = self._find_project
        win.titleChanged.connect(self._on_title_changed)
        win.closed.connect(self._on_win_closed)
        win.newProjectRequested.connect(self.new_project_tab)
        win.openProjectRequested.connect(self.open_project_tab)
        idx = self.tabs.addTab(win, win.tab_label())
        self.tabs.setCurrentIndex(idx)
        self.show_editor()
        return win

    def _find_project(self, path: str, exclude=None):
        key = path_key(path)
        for index in range(self.tabs.count()):
            win = self.tabs.widget(index)
            if win is not exclude and win.filepath and path_key(win.filepath) == key:
                return win
        return None

    def open_path(self, path: str) -> MainWindow:
        path = os.path.abspath(path)
        if win := self._find_project(path):
            self.tabs.setCurrentWidget(win)
            self.show_editor()
        else:
            win = self.add_project(load(path), path)
        win._record_recent()
        return win

    def new_project_tab(self):
        project = Project()
        project.new_chapter("序章")
        self.add_project(project)

    def open_project_tab(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "打开项目", DEFAULT_PROJECTS_DIR if os.path.isdir(DEFAULT_PROJECTS_DIR) else os.path.expanduser("~"),
            "VN Studio 项目 (*.json)")
        if path:
            self._open_from_ui(path)

    def _open_from_ui(self, path: str):
        try:
            self.open_path(path)
        except LoadError as error:
            QMessageBox.critical(self, "打开失败", f"无法读取项目文件：\n{error}")

    def _open_project_folder(self, path: str):
        folder = os.path.dirname(path)
        if not os.path.isdir(folder) or not QDesktopServices.openUrl(QUrl.fromLocalFile(folder)):
            QMessageBox.warning(self, "无法打开文件夹", folder)

    def _trash_project(self, path: str):
        if self._find_project(path):
            QMessageBox.warning(self, "项目正在编辑", "请先关闭该项目的编辑标签，再将其移至回收站。")
            return
        files = [candidate for candidate in (path, path + ".bak") if os.path.isfile(candidate)]
        if not files:
            self.refresh_projects()
            return
        details = "\n".join(files)
        answer = QMessageBox.question(
            self, "移至回收站",
            f"要将以下项目文件移至回收站吗？\n\n{details}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        moved = []
        for candidate in files:
            # QFile 也能移走目录，因此在实际移动前再次确认是文件。
            file = QFile(candidate.replace(os.sep, "/"))
            if not os.path.isfile(candidate) or not file.moveToTrash():
                message = f"无法将以下文件移至回收站。\n\n{candidate}"
                if moved:
                    message += "\n\n已移至回收站的文件：\n" + "\n".join(moved)
                QMessageBox.warning(self, "移至回收站失败", message)
                self.refresh_projects()
                return
            moved.append(candidate)
        forget_project(self.settings, path)
        self.refresh_projects()

    def close_current_tab(self):
        idx = self.tabs.currentIndex()
        if idx >= 0:
            self._close_tab(idx)

    def _close_tab(self, idx: int):
        win = self.tabs.widget(idx)
        if win is not None:
            win.close()        # closeEvent 处理保存，closed 信号移除标签

    def _on_title_changed(self, title: str):
        win = self.sender()
        idx = self.tabs.indexOf(win)
        if idx >= 0:
            self.tabs.setTabText(idx, title)

    def _on_win_closed(self):
        win = self.sender()
        idx = self.tabs.indexOf(win)
        if idx >= 0:
            self.tabs.removeTab(idx)
            win.deleteLater()
            if self.tabs.count() == 0 and not self._closing:
                self.show_home()

    def closeEvent(self, event):
        self._closing = True
        try:
            while self.tabs.count() > 0:
                win = self.tabs.widget(0)
                if not win.close():
                    event.ignore()
                    return
            event.accept()
        finally:
            self._closing = False
