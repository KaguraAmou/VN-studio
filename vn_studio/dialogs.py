"""VN Studio —— 对话框与小组件:快速选择器、查找替换栏、素材管理器。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QTabWidget, QTextEdit, QVBoxLayout, QWidget,
)

from storage import (
    MATERIAL_LABELS, MATERIAL_KINDS, Project, collect_subtree,
)


# --------------------------------------------------------------------------
# 通用快速选择器:输入过滤 + 列表 + 回车/双击确认;允许输入新名字
# --------------------------------------------------------------------------

class QuickPickDialog(QDialog):
    """弹出一个可过滤列表。返回选中(或新建)的字符串,取消返回 None。"""

    def __init__(self, parent: QWidget, title: str, items: list[str],
                 allow_new: bool = False, hint: str = ""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(380)
        self.setMinimumHeight(380)
        self._result: str | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)

        self.filter_edit = QLineEdit(self)
        self.filter_edit.setPlaceholderText(
            "输入过滤…" + ("(直接输入新名字并回车可新建)" if allow_new else ""))
        layout.addWidget(self.filter_edit)

        self.list = QListWidget(self)
        self.list.setAlternatingRowColors(False)
        for it in items:
            self.list.addItem(it)
        layout.addWidget(self.list, 1)

        if hint:
            h = QLabel(hint, self)
            h.setObjectName("hint")
            layout.addWidget(h)

        self.filter_edit.textChanged.connect(self._apply_filter)
        self.filter_edit.returnPressed.connect(self._confirm)
        self.list.itemActivated.connect(lambda it: self._choose(it.text()))
        self.list.itemDoubleClicked.connect(lambda it: self._choose(it.text()))

        self.filter_edit.setFocus()
        self._apply_filter("")

    # -- 交互 ----------------------------------------------------------
    def _apply_filter(self, text: str):
        t = text.strip().lower()
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(bool(t) and t not in item.text().lower())
        if self.list.count():
            self.list.setCurrentRow(0)

    def _confirm(self):
        t = self.filter_edit.text().strip()
        cur = self.list.currentItem()
        if cur and not cur.isHidden():
            self._choose(cur.text())
        elif t:
            self._choose(t)          # 允许新建
        else:
            self._choose("")

    def _choose(self, value: str):
        if value:
            self._result = value
            self.accept()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            # 上下键在列表内移动,而非编辑框
            row = self.list.currentRow()
            nxt = row + (1 if event.key() == Qt.Key.Key_Down else -1)
            self.list.setCurrentRow(max(0, min(self.list.count() - 1, nxt)))
            return
        super().keyPressEvent(event)

    def selected(self) -> str | None:
        return self._result


# --------------------------------------------------------------------------
# 查找 / 替换栏(嵌入编辑器上方)
# --------------------------------------------------------------------------

class FindBar(QWidget):
    """查找替换条:高亮全部匹配,Enter=下一个,Shift+Enter=上一个。"""

    def __init__(self, editor, parent: QWidget | None = None):
        super().__init__(parent)
        self.editor = editor
        self._matches: list[QTextCursor] = []
        self._current = -1
        self._case_sensitive = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)

        # 行 1:查找
        r1 = QHBoxLayout()
        self.find_edit = QLineEdit(self)
        self.find_edit.setPlaceholderText("查找…(Enter 下一个 / Shift+Enter 上一个)")
        self.case_btn = QPushButton("Aa", self)
        self.case_btn.setCheckable(True)
        self.case_btn.setToolTip("区分大小写(开启后仅匹配完全相同的大小写)")
        self.case_btn.setFixedWidth(38)
        prev_btn = QPushButton("▲ 上一个", self)
        prev_btn.setToolTip("上一个匹配 (Shift+Enter)")
        next_btn = QPushButton("▼ 下一个", self)
        next_btn.setToolTip("下一个匹配 (Enter)")
        close_btn = QPushButton("✕", self)
        close_btn.setToolTip("关闭查找栏 (Esc)")
        close_btn.setFixedWidth(36)
        # 紧凑按钮:全局按钮 padding 已加大(5px 16px),固定宽度按钮会被
        # 挤到文字糊在一起,这里单独用小 padding
        for b in (self.case_btn, prev_btn, next_btn, close_btn):
            b.setStyleSheet(
                "QPushButton { padding: 3px 6px; border-radius: 6px; }")
        r1.addWidget(self.find_edit, 1)
        r1.addWidget(self.case_btn)
        r1.addWidget(prev_btn)
        r1.addWidget(next_btn)
        r1.addWidget(close_btn)
        lay.addLayout(r1)

        # 行 2:替换
        r2 = QHBoxLayout()
        self.replace_edit = QLineEdit(self)
        self.replace_edit.setPlaceholderText("替换为…")
        rep_btn = QPushButton("替换", self)
        rep_all_btn = QPushButton("全部替换", self)
        r2.addWidget(self.replace_edit, 1)
        r2.addWidget(rep_btn)
        r2.addWidget(rep_all_btn)
        lay.addLayout(r2)

        self.find_edit.textChanged.connect(self._search)
        self.find_edit.returnPressed.connect(self.find_next)
        self.case_btn.toggled.connect(self._on_case_toggled)
        prev_btn.clicked.connect(self.find_prev)
        next_btn.clicked.connect(self.find_next)
        close_btn.clicked.connect(self.hide)
        rep_btn.clicked.connect(self.replace_once)
        rep_all_btn.clicked.connect(self.replace_all)

    # -- 查找核心 --------------------------------------------------------
    def _flags(self):
        # 必须返回 FindFlags 枚举:int 会让 QTextDocument.find 抛 TypeError
        f = QTextDocument.FindFlag(0)
        if self._case_sensitive:
            f |= QTextDocument.FindFlag.FindCaseSensitively
        return f

    def _search(self):
        text = self.find_edit.text()
        self._matches = []
        self._current = -1
        if not text:
            self._highlight()
            return
        doc = self.editor.document()
        cur = QTextCursor(doc)
        flags = self._flags()
        while True:
            cur = doc.find(text, cur, flags)
            if cur.isNull():
                break
            self._matches.append(QTextCursor(cur))
        self._highlight()

    def _highlight(self):
        extra = []
        doc = self.editor.document()
        for i, m in enumerate(self._matches):
            sel = QTextEdit.ExtraSelection()
            sel.cursor = m
            if i == self._current:
                sel.format.setBackground(QColor("#8a5a00"))
                sel.format.setForeground(QColor("#ffffff"))
            else:
                sel.format.setBackground(QColor("#37415e"))
            extra.append(sel)
        self.editor.setExtraSelections(extra)

    def _jump(self, idx: int):
        if not self._matches:
            return
        self._current = idx % len(self._matches)
        c = self._matches[self._current]
        self.editor.setTextCursor(c)
        self._highlight()

    def find_next(self):
        self._search()
        self._jump(self._current + 1)

    def find_prev(self):
        self._search()
        self._jump(self._current - 1)

    def _on_case_toggled(self, on: bool):
        self._case_sensitive = on
        self._search()

    # -- 替换 ------------------------------------------------------------
    def replace_once(self):
        if not self._matches:
            self.find_next()
            return
        if self._current < 0:
            self._jump(0)
        c = self._matches[self._current]
        c.insertText(self.replace_edit.text())
        self._search()
        self.find_next()

    def replace_all(self):
        if not self._matches:
            self._search()
        if not self._matches:
            return
        c = QTextCursor(self.editor.document())
        c.beginEditBlock()
        for m in reversed(self._matches):   # 从后往前替换,游标不失效
            m.insertText(self.replace_edit.text())
        c.endEditBlock()
        self._search()

    # -- 显隐 ------------------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        self.find_edit.setFocus()
        self.find_edit.selectAll()

    def hideEvent(self, event):
        self.editor.setExtraSelections([])
        super().hideEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            self.editor.setFocus()
            return
        super().keyPressEvent(event)


# --------------------------------------------------------------------------
# 跨章节全文搜索
# --------------------------------------------------------------------------

class SearchDialog(QDialog):
    """跨章节搜索:遍历所有章节正文,列出命中行,双击跳转。"""

    def __init__(self, project: Project, parent: QWidget | None = None):
        super().__init__(parent)
        self.project = project
        self._selected: tuple[str, int] | None = None   # (chapter_id, line_no)
        self.setWindowTitle("跨章节搜索")
        self.setModal(True)
        self.resize(560, 420)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(8)

        row = QHBoxLayout()
        self.query_edit = QLineEdit(self)
        self.query_edit.setPlaceholderText("输入关键词,搜索全部章节…")
        btn = QPushButton("搜索", self)
        row.addWidget(self.query_edit, 1)
        row.addWidget(btn)
        lay.addLayout(row)

        self.result_list = QListWidget(self)
        self.result_list.setWordWrap(True)
        lay.addWidget(self.result_list, 1)

        self.lbl_count = QLabel("", self)
        self.lbl_count.setObjectName("hint")
        lay.addWidget(self.lbl_count)

        self.query_edit.returnPressed.connect(self.run_search)
        btn.clicked.connect(self.run_search)
        self.result_list.itemDoubleClicked.connect(self._jump)
        self.query_edit.setFocus()

    def run_search(self):
        q = self.query_edit.text().strip()
        self.result_list.clear()
        if not q:
            self.lbl_count.setText("")
            return
        ql = q.lower()
        hits = 0
        for ch in self.project.chapters:
            if ql in ch.title.lower():
                self._add(ch.id, 0, f"[标题] {ch.title}")
                hits += 1
            for i, line in enumerate(ch.content.split("\n")):
                if ql in line.lower():
                    self._add(ch.id, i + 1, line.strip())
                    hits += 1
        self.lbl_count.setText(f"共 {hits} 处命中")

    def _add(self, cid: str, line_no: int, text: str):
        ch = self.project.chapter_by_id(cid)
        item = QListWidgetItem(
            f"{ch.title if ch else '?'} · 第{line_no}行\n    {text[:80]}")
        item.setData(Qt.ItemDataRole.UserRole, (cid, line_no))
        self.result_list.addItem(item)

    def _jump(self, item):
        self._selected = item.data(Qt.ItemDataRole.UserRole)
        self.accept()

    def selected(self) -> tuple[str, int] | None:
        return self._selected


# --------------------------------------------------------------------------
# 导出:txt / markdown / docx / rpy
# --------------------------------------------------------------------------

EXPORT_FORMATS = [("txt", "纯文本 (.txt)"), ("md", "Markdown (.md)"),
                  ("docx", "Word 文档 (.docx)"),
                  ("rpy", "Ren'Py 脚本 (.rpy)")]
EXPORT_EXT = {"txt": ".txt", "md": ".md", "docx": ".docx", "rpy": ".rpy"}


def _chapter_depth(chapters, ch) -> int:
    d = 0
    while ch.parent:
        parent = next((c for c in chapters if c.id == ch.parent), None)
        # 父节点缺失(数据损坏)时按顶层处理,避免 StopIteration 崩溃
        if parent is None:
            break
        ch = parent
        d += 1
    return d


def write_export(path: str, fmt: str, chapters, chapters_all) -> str:
    """写导出文件,返回用于提示的描述。"""
    if fmt == "txt":
        with open(path, "w", encoding="utf-8") as f:
            for ch in chapters:
                f.write(ch.title + "\n")
                f.write("=" * 24 + "\n\n")
                f.write(ch.content + "\n\n")
        return f"已导出纯文本,{len(chapters)} 个章节"
    if fmt == "md":
        with open(path, "w", encoding="utf-8") as f:
            for ch in chapters:
                level = min(_chapter_depth(chapters_all, ch) + 1, 6)
                f.write("#" * level + " " + ch.title + "\n\n")
                f.write(ch.content + "\n\n")
        return f"已导出 Markdown,{len(chapters)} 个章节"
    if fmt == "docx":
        try:
            from docx import Document
            from docx.shared import Pt
        except ImportError:
            raise RuntimeError("缺少 python-docx,请先执行: "
                               "pip install python-docx")
        doc = Document()
        style = doc.styles["Normal"]
        style.font.name = "微软雅黑"
        style.font.size = Pt(11)
        for ch in chapters:
            level = min(_chapter_depth(chapters_all, ch) + 1, 9)
            doc.add_heading(ch.title, level=level)
            for line in ch.content.split("\n"):
                doc.add_paragraph(line)
        doc.save(path)
        return f"已导出 Word 文档,{len(chapters)} 个章节"
    if fmt == "rpy":
        import re
        out = []
        char_ids: dict[str, str] = {}     # 角色名 -> cN
        char_defs: list[tuple[str, str]] = []   # (cN, 显示名)

        def safe_token(s: str) -> str:
            # 保留中英文/数字/下划线,其余替换为下划线(Ren'Py 语法安全)
            return re.sub(r"[^\w\u4e00-\u9fff]", "_", s)

        # 章节 id -> label 编号(导出范围内按序遍历)
        label_map = {ch.id: f"ch{i}" for i, ch in enumerate(chapters, 1)}

        for idx, ch in enumerate(chapters, 1):
            out.append(f"label ch{idx}:")
            out.append(f"    # {ch.title}")
            for raw in ch.content.split("\n"):
                line = raw.strip()
                if not line:
                    continue
                # 分支选择肢:[choice] 或 [choice:提示语] —— 选项 = 子章节标题
                if line.startswith("[choice"):
                    caption = ""
                    if line.startswith("[choice:"):
                        caption = line[len("[choice:"):].rstrip("]").strip()
                    children = [c for c in chapters if c.parent == ch.id]
                    out.append("    menu:")
                    if caption:
                        out.append(f'        "{caption}"')
                    for c in children:
                        out.append(f'        "{c.title}":')
                        out.append(
                            f"            jump {label_map[c.id]}")
                    if not children:
                        out.append('        "(无分支)":')
                        out.append("            pass")
                    continue
                m = re.match(r"^\[(bg|bgm|sfx):(.+?)\]$", line)
                if m:
                    kind, name = m.group(1), m.group(2).strip()
                    name = safe_token(name)
                    if kind == "bg":
                        out.append(f"    scene {name}")
                    elif kind == "bgm":
                        out.append(f'    play music "{name}"')
                    else:
                        out.append(f'    play sound "{name}"')
                    continue
                # 三种对话格式:「角色」:「」/ 角色:「」/ 角色: 内容
                m = (re.match(r"^「(.+?)」:「(.+?)」$", line)
                     or re.match(r"^(.+?):「(.+?)」$", line)
                     or re.match(r"^(.+?):\s*(.+)$", line))
                if m and not m.group(1).startswith("["):
                    role = m.group(1).strip()
                    text = m.group(2).strip()
                    cid = char_ids.get(role)
                    if cid is None:
                        cid = f"c{len(char_ids) + 1}"
                        char_ids[role] = cid
                        char_defs.append((cid, role))
                    out.append(f'    {cid} "{text}"')
                    continue
                out.append(
                    f'    narrator "{line.replace(chr(34), chr(39))}"')
            out.append("    return\n")
        header = [f'define {cid} = Character("{name.replace(chr(34), chr(39))}")'
                  for cid, name in char_defs]
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(header + [""] + [out and "\n".join(out) or ""]))
        return (f"已导出 Ren'Py 脚本,{len(chapters)} 个章节,"
                f"{len(char_defs)} 个角色")
    raise ValueError(f"未知导出格式: {fmt}")


class ExportDialog(QDialog):
    def __init__(self, project: Project, current_id: str | None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.project = project
        self.current_id = current_id
        self.setWindowTitle("导出文档")
        self.setModal(True)
        self.setMinimumWidth(380)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        lay.addWidget(QLabel("格式:", self))
        self.fmt_combo = QComboBox(self)
        for key, label in EXPORT_FORMATS:
            self.fmt_combo.addItem(label, key)
        lay.addWidget(self.fmt_combo)

        lay.addWidget(QLabel("范围:", self))
        self.scope_combo = QComboBox(self)
        self.scope_combo.addItem("全部章节", "all")
        self.scope_combo.addItem("当前章节及其子章节", "current")
        if not current_id:
            self.scope_combo.setEnabled(False)
        lay.addWidget(self.scope_combo)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel, self)
        btns.button(QDialogButtonBox.StandardButton.Ok).setText("导出…")
        btns.accepted.connect(self._do_export)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

    def _do_export(self):
        fmt = self.fmt_combo.currentData()
        scope = self.scope_combo.currentData()
        if scope == "current" and self.current_id:
            chapters = collect_subtree(self.project.chapters, self.current_id)
        else:
            chapters = list(self.project.chapters)
        if not chapters:
            QMessageBox.warning(self, "导出", "没有可导出的章节。")
            return
        default = f"{self.project.title}{EXPORT_EXT[fmt]}"
        path, _ = QFileDialog.getSaveFileName(self, "导出文档", default,
                                              self.fmt_combo.currentText())
        if not path:
            return
        if not path.lower().endswith(EXPORT_EXT[fmt]):
            path += EXPORT_EXT[fmt]
        try:
            msg = write_export(path, fmt, chapters, self.project.chapters)
        except Exception as e:
            QMessageBox.critical(self, "导出失败", str(e))
            return
        QMessageBox.information(self, "导出完成", f"{msg}:\n{path}")
        self.accept()


# --------------------------------------------------------------------------
# 素材管理器:批量维护 背景/音乐/音效 名称
# --------------------------------------------------------------------------

class MaterialManager(QDialog):
    def __init__(self, project: Project, parent: QWidget | None = None):
        super().__init__(parent)
        self.project = project
        self.setWindowTitle("素材库管理")
        self.setModal(True)
        self.resize(480, 460)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        self.tabs = QTabWidget(self)
        self._pages: dict[str, tuple[QListWidget, QLineEdit]] = {}

        # 角色 tab:与素材一致的 列表 + 添加 + 删除选中
        role_page = QWidget(self)
        rl = QVBoxLayout(role_page)
        rl.setContentsMargins(8, 8, 8, 8)
        self.role_list = QListWidget(role_page)
        self.role_list.addItems(self.project.characters)
        rl.addWidget(self.role_list, 1)
        row = QHBoxLayout()
        self.role_edit = QLineEdit(role_page)
        self.role_edit.setPlaceholderText("添加角色名…")
        add_btn = QPushButton("添加", role_page)
        del_btn = QPushButton("删除选中", role_page)
        row.addWidget(self.role_edit, 1)
        row.addWidget(add_btn)
        row.addWidget(del_btn)
        rl.addLayout(row)
        self.role_edit.returnPressed.connect(
            lambda: self._add_role(self.role_edit, self.role_list))
        add_btn.clicked.connect(
            lambda: self._add_role(self.role_edit, self.role_list))
        del_btn.clicked.connect(
            lambda: self._del_role(self.role_list))
        self.tabs.addTab(role_page, "角色")

        for kind in MATERIAL_KINDS:
            page = QWidget(self)
            pl = QVBoxLayout(page)
            pl.setContentsMargins(8, 8, 8, 8)
            lst = QListWidget(page)
            lst.addItems(self.project.materials[kind])
            pl.addWidget(lst, 1)
            row = QHBoxLayout()
            edit = QLineEdit(page)
            edit.setPlaceholderText(f"添加{MATERIAL_LABELS[kind]}名称…")
            add_btn = QPushButton("添加", page)
            del_btn = QPushButton("删除选中", page)
            row.addWidget(edit, 1)
            row.addWidget(add_btn)
            row.addWidget(del_btn)
            pl.addLayout(row)

            edit.returnPressed.connect(
                lambda k=kind, e=edit, l=lst: self._add(k, e, l))
            add_btn.clicked.connect(
                lambda _, k=kind, e=edit, l=lst: self._add(k, e, l))
            del_btn.clicked.connect(
                lambda _, k=kind, l=lst: self._del(k, l))
            self.tabs.addTab(page, MATERIAL_LABELS[kind])
            self._pages[kind] = (lst, edit)
        lay.addWidget(self.tabs, 1)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        btns.rejected.connect(self.accept)
        lay.addWidget(btns)

    def _add_role(self, edit: QLineEdit, lst: QListWidget):
        name = edit.text().strip()
        if self.project.add_character(name):
            lst.addItem(name)
        edit.clear()

    def _del_role(self, lst: QListWidget):
        for item in lst.selectedItems():
            self.project.remove_character(item.text())
            lst.takeItem(lst.row(item))
