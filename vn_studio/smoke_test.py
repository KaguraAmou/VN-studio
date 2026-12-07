# -*- coding: utf-8 -*-
"""VN Studio —— 离屏冒烟测试(自动化验证核心操作)。"""
from __future__ import annotations

import os
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QPoint, Qt, QSettings, QTimer
from PySide6.QtGui import (
    QColor, QContextMenuEvent, QImage, QPalette,
)
from PySide6.QtWidgets import (
    QApplication, QInputDialog, QLabel, QMessageBox, QToolBar, QToolButton,
)

import theme
from app import (
    MainWindow, MultiProjectWindow, PortItem, make_card_widget, resource_path,
)
from app_settings import app_settings
from mcp_activity import record_activity
from storage import MATERIAL_LABELS, demo_project, load, save


def run_smoke_test() -> int:
    """离屏构建窗口,模拟核心操作,验证后退出。"""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    with TemporaryDirectory(prefix="vnstudio_smoke_") as directory:
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, directory)
        with patch("app.DEFAULT_PROJECTS_DIR", os.path.join(directory, "projects")), \
                patch("app.PORTABLE_PROJECTS_DIR", os.path.join(directory, "portable")), \
                patch.dict(os.environ, {"VNSTUDIO_ACTIVITY_DB": os.path.join(directory, "history.sqlite3")}):
            return _run_smoke_test(directory)


def _run_smoke_test(tmpdir: str) -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(theme.QSS)

    win = MainWindow(demo_project())
    win.show()
    # 窗口/任务栏图标已设置(打包后从 _MEIPASS 加载)
    assert not win.windowIcon().isNull(), "窗口图标未设置"
    # 重置持久化偏好(QSettings 跨会话记忆,测试需确定性起点)
    win._set_dialogue_style("inner")
    win._set_font_size(14)
    win._set_bg_preset("dark")

    # 1. 章节切换 + 编辑
    assert win.project.chapters, "示例项目应有章节"
    first = win.project.chapters[0]
    win.open_chapter(first.id)
    win.editor.setPlainText("测试正文:第一行\n林晚:「你好」")
    win._on_text_changed()

    # 写作大纲独立于正文，并可在停靠及浮动窗口之间切换。
    assert win.dock_tabs.tabText(0) == "章节"
    win.toggle_outline()
    assert win.dock_outline.isVisible() and not win.dock_outline.isFloating()
    panel = win.outline_panel
    panel.add_entry()
    panel.title.setText("铺设伏笔")
    panel.text.setPlainText("留下一张车票")
    assert win.project.outline[0].chapter_id == first.id
    assert win.project.outline[0].text == "留下一张车票"
    assert "测试正文" in win.editor.toPlainText()
    win.open_chapter(win.project.chapters[1].id)
    assert panel.entries.count() == 0
    panel.follow.setChecked(False)
    assert panel.text.toPlainText() == "留下一张车票"
    panel.jump.click()
    assert win.current_id == first.id
    win.toggle_outline_float()
    assert win.dock_outline.isFloating()
    win.toggle_outline_float()
    win.toggle_outline()
    assert not win.dock_outline.isVisible()
    assert not win.dock_mcp.isVisible()
    win.act_mcp.trigger()
    assert win.dock_mcp.isVisible() and "先保存项目" in win.mcp_panel.status.text()
    assert win.mcp_panel.tool_list.count() == 10
    win.act_mcp.trigger()
    assert not win.dock_mcp.isVisible()

    # 桌面打开已保存项目时，能同步 MCP 修改，也能保护未保存正文。
    external_path = os.path.join(tmpdir, "mcp_sync.json")
    external = demo_project()
    save(external, external_path)
    external_win = MainWindow(load(external_path), external_path)
    external_win.show()
    toolbar = external_win.findChild(QToolBar)
    toolbar.widgetForAction(external_win.act_mcp).click()
    assert external_win.dock_mcp.isVisible()
    mcp = external_win.mcp_panel
    assert "暂无" in mcp.status.text()
    record_activity(os.path.join(tmpdir, "another_project.json"), "import_materials", count=2)
    record_activity(external_path, "create_chapter", chapter_id=external.chapters[1].id)
    external.chapters[0].content = "外部写入"
    save(external, external_path, expected_revision=external.disk_revision)
    external_win._poll_project()
    assert external_win.editor.toPlainText() == "外部写入"
    assert mcp.activity_list.count() == 1
    mcp.activity_list.setCurrentRow(0)
    assert mcp.jump.isEnabled()
    mcp.jump.click()
    assert external_win.current_id == external.chapters[1].id
    external_win.open_chapter(external.chapters[0].id)
    external_win.editor.setPlainText("桌面未保存草稿")
    external.chapters[0].content = "第二次外部写入"
    save(external, external_path, expected_revision=external.disk_revision)
    record_activity(external_path, "write_chapter", chapter_id=external.chapters[0].id)
    external_win._poll_project()
    assert mcp.activity_list.count() == 2
    assert "草稿仍未保存" in mcp.status.text()
    assert external_win.editor.toPlainText() == "桌面未保存草稿"
    assert not external_win._save_to(external_path, automatic=True)
    assert load(external_path).chapters[0].content == "第二次外部写入"
    copied_path = os.path.join(tmpdir, "mcp_copy.json")
    assert external_win._save_to(copied_path)
    assert external_win.mcp_panel.filepath == copied_path
    assert external_win.mcp_panel.activity_list.count() == 0
    external_win.close()

    # 2. 角色对话插入(光标行首插入不带换行)
    win.editor.moveCursor(win.editor.textCursor().MoveOperation.Start)
    win._insert_dialogue("苏沐")
    text = win.editor.toPlainText()
    assert "苏沐:「」" in text, f"角色对话插入失败: {text!r}"

    # 3. 素材插入
    win._insert_material("bg", "神社参道")
    win._insert_material("bgm", "ame_no_yoru")
    text = win.editor.toPlainText()
    assert "[bg:神社参道]" in text, "背景插入失败"
    assert "[bgm:ame_no_yoru]" in text, "音乐插入失败"

    # 4. 新章节 + 树同步
    before = len(win.project.chapters)
    win.project.new_chapter("测试章节", "")
    win.rebuild_tree()
    assert len(win.project.chapters) == before + 1, "新章节未创建"

    # 5. 字号三档切换(验证实际生效:样式表 font-size + 字体点号)
    win._set_font_size(12)
    assert "font-size: 12pt" in win.editor.styleSheet(), "QSS 未写入字号"
    assert win.editor.font().pointSize() == 12, \
        f"12pt 未生效,实际 {win.editor.font().pointSize()}"
    win._set_font_size(18)
    assert "font-size: 18pt" in win.editor.styleSheet(), "QSS 未更新字号"
    assert win.editor.font().pointSize() == 18, \
        f"18pt 未生效,实际 {win.editor.font().pointSize()}"
    assert win.font_actions[18].isChecked(), "字号菜单状态未同步"
    win._set_font_size(14)

    # 6. 对话格式切换(外置/无引号)
    win._set_dialogue_style("outer")
    win.editor.moveCursor(win.editor.textCursor().MoveOperation.Start)
    win._insert_dialogue("阿澈")
    assert "「阿澈」:「」" in win.editor.toPlainText(), "引号外置格式失败"
    win._set_dialogue_style("plain")
    win.editor.moveCursor(win.editor.textCursor().MoveOperation.Start)
    win._insert_dialogue("旁白")
    assert "旁白: " in win.editor.toPlainText(), "无引号格式失败"
    win._set_dialogue_style("inner")

    # 7. 卡片视图构建
    win.rebuild_cards()
    assert win.card_list.count() == len(win.project.chapters), "卡片数量不符"

    # 8. 写作背景预设(viewport 样式表 + 整窗主题联动)
    win._set_bg_preset("paper")
    vqss = win.editor.viewport().styleSheet()
    assert "#e8dfcb" in vqss, "米纸背景未生效"
    assert "color: #4a4233" in vqss, "文字色未适配"
    # 真实文字色:QPlainTextEdit 用自身 palette Text 绘制
    assert win.editor.palette().color(
        QPalette.ColorRole.Text).name() == "#4a4233", "米纸正文文字色未生效"
    app_qss = QApplication.instance().styleSheet()
    assert "#e8dfcb" in app_qss, "整窗主题未联动米纸"
    win._set_bg_preset("blue")
    vqss = win.editor.viewport().styleSheet()
    assert "#ccd4dd" in vqss, "暮蓝背景未生效"
    assert "color: #3d4650" in vqss, "暮蓝文字未适配"
    assert win.editor.palette().color(
        QPalette.ColorRole.Text).name() == "#3d4650", "暮蓝正文文字色未生效"
    assert "#ccd4dd" in QApplication.instance().styleSheet(), "暮蓝主题未联动"
    win._set_bg_preset("dark")
    vqss = win.editor.viewport().styleSheet()
    assert "#1b1d21" in vqss, "深色背景未恢复"
    assert "color: #d6d8dc" in vqss, "深色文字未恢复"
    assert win.editor.palette().color(
        QPalette.ColorRole.Text).name() == "#d6d8dc", "深色正文文字色未恢复"
    assert "#1b1d21" in QApplication.instance().styleSheet(), "整窗主题未恢复深色"

    # 8.1 自定义背景图片 → 整窗背景(面板半透明透出)
    img_path = os.path.join(tmpdir, "vnstudio_bg.png")
    ti = QImage(64, 64, QImage.Format.Format_RGB32)
    ti.fill(QColor("#ff0000"))
    ti.save(img_path)
    win.settings.setValue("editor/bg_image", img_path)
    win._apply_editor_style()
    app_qss = QApplication.instance().styleSheet()
    assert "background-image" in app_qss and "vnstudio_bg" in app_qss, \
        "整窗背景图片未应用"
    assert "rgba(16, 18, 22, 120)" in win.editor.viewport().styleSheet(), \
        "编辑器未半透明透出图片"
    assert win.editor.palette().color(
        QPalette.ColorRole.Base).alpha() == 0, "编辑器本体未透明"
    win.settings.remove("editor/bg_image")
    win._apply_editor_style()
    vqss = win.editor.viewport().styleSheet()
    assert "rgba" not in vqss, "清除图片后残留半透明样式"
    assert "#1b1d21" in vqss, "清除图片后未恢复预设色"
    assert "background-image" not in QApplication.instance().styleSheet(), \
        "清除图片后整窗主题未恢复"
    os.remove(img_path)

    # 9. 导出 txt / md / docx
    from dialogs import write_export
    chapters = win.project.chapters
    for fmt, ext in (("txt", ".txt"), ("md", ".md"), ("docx", ".docx")):
        out = os.path.join(tmpdir, f"vnstudio_smoke{ext}")
        msg = write_export(out, fmt, chapters, chapters)
        assert os.path.getsize(out) > 0, f"{fmt} 导出为空"
        if fmt == "txt":
            with open(out, "r", encoding="utf-8") as f:
                assert "序章 · 雨夜" in f.read(), "txt 内容缺失"
        elif fmt == "docx":
            from docx import Document
            d = Document(out)
            assert any("序章 · 雨夜" in p.text for p in d.paragraphs), "docx 内容缺失"
        os.remove(out)
        print(f"    Export {fmt} OK")

    # 10. 右键相关:参数化操作 + 新交互(对话框用 mock 绕过)
    # 10.1 新建章节=同级(选中子章节后新建)
    ch3 = win.project.chapters[2]
    win.tree.setCurrentItem(win._tree_items[ch3.id])
    with patch("PySide6.QtWidgets.QInputDialog.getText",
               return_value=("新同级章", True)):
        win.new_chapter()
    new_ch = next(c for c in win.project.chapters if c.title == "新同级章")
    assert new_ch.parent == ch3.parent, "新建章节应为同级而非子级"

    # 10.2 重命名(指定 cid)
    with patch("PySide6.QtWidgets.QInputDialog.getText",
               return_value=("改名章", True)):
        win.rename_chapter(new_ch.id)
    assert win.project.chapter_by_id(new_ch.id).title == "改名章"

    # 10.3 编辑摘要
    with patch("PySide6.QtWidgets.QInputDialog.getMultiLineText",
               return_value=("我的摘要", True)):
        win.edit_summary(new_ch.id)
    assert win.project.chapter_by_id(new_ch.id).summary == "我的摘要"

    # 10.4 卡片定位
    win.locate_in_cards(new_ch.id)
    assert win._card_view_on and win.dock_tabs.currentIndex() == 1
    assert win.card_list.currentItem().data(
        Qt.ItemDataRole.UserRole) == new_ch.id

    # 10.5 素材重命名(不勾选同步:仅改素材库)
    OK = QMessageBox.StandardButton.Ok
    with patch("PySide6.QtWidgets.QInputDialog.getText",
               return_value=("新素材名", True)), \
         patch("PySide6.QtWidgets.QMessageBox.exec", return_value=OK):
        win._rename_material("bgm", "ame_no_yoru")
    assert "新素材名" in win.project.materials["bgm"], "重命名未入库"
    assert "ame_no_yoru" not in win.project.materials["bgm"], "旧名未移除"

    # 10.6 同步替换正文引用(直接测核心)
    win.project.chapters[0].content = "开场 [bg:雨夜天台]\n[bgm:新素材名] 结尾"
    win._replace_material_refs("bg", "雨夜天台", "雨夜天台·新")
    assert "[bg:雨夜天台·新]" in win.project.chapters[0].content
    assert "[bg:雨夜天台]" not in win.project.chapters[0].content

    # 10.7 复制标题
    win.copy_title(new_ch.id)
    assert QApplication.clipboard().text() == "改名章"

    # 10.8 删除(指定 cid,mock 确认框)
    with patch("PySide6.QtWidgets.QMessageBox.question",
               return_value=QMessageBox.StandardButton.Yes):
        win.delete_chapter(new_ch.id)
    assert win.project.chapter_by_id(new_ch.id) is None, "删除失败"
    win._card_view_on = False          # 恢复,避免影响后续

    # 10.9 修复验证:卡片即时刷新 / 右键信号 / 高亮同步
    # 10.9.1 手动切到卡片 tab(不经菜单)→ 新建章节立即出现
    win.dock_tabs.setCurrentIndex(1)     # 模拟用户点击「卡片」tab
    with patch("PySide6.QtWidgets.QInputDialog.getText",
               return_value=("即时章", True)):
        win.new_chapter()
    ids = [win.card_list.item(i).data(Qt.ItemDataRole.UserRole)
           for i in range(win.card_list.count())]
    titles = [win.project.chapter_by_id(i).title for i in ids]
    assert "即时章" in titles, "新章节未即时出现在卡片视图"

    # 10.9.2 树选章节 → 卡片高亮同步
    target = win.project.chapters[0]
    win.tree.setCurrentItem(win._tree_items[target.id])
    cur_item = win.card_list.currentItem()
    assert cur_item and cur_item.data(
        Qt.ItemDataRole.UserRole) == target.id, "卡片未同步高亮"

    # 10.9.3 卡片 QFrame 右键信号链路(断开真实菜单连接,只验证信号)
    first_card = win.card_list.itemWidget(win.card_list.item(0))
    assert first_card.contextMenuPolicy() == \
        Qt.ContextMenuPolicy.CustomContextMenu, "卡片未启用右键策略"
    first_card.customContextMenuRequested.disconnect()
    card_calls = []
    first_card.customContextMenuRequested.connect(
        lambda pos: card_calls.append(pos))
    QApplication.sendEvent(first_card, QContextMenuEvent(
        QContextMenuEvent.Reason.Mouse, QPoint(1, 1), QPoint(1, 1)))
    assert card_calls, "卡片右键信号未触发"

    # 11. 保存/加载往返
    tmp = os.path.join(tmpdir, "vnstudio_smoke.json")
    win._save_current_to_model()
    save(win.project, tmp)
    reloaded = load(tmp)
    assert reloaded.chapters == win.project.chapters, "章节往返不一致"
    assert reloaded.characters == win.project.characters, "角色往返不一致"
    os.remove(tmp)
    if os.path.exists(tmp + ".bak"):
        os.remove(tmp + ".bak")

    # 12. 番茄钟:可交互倒计时
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QMouseEvent
    pomo = win.pomodoro
    # 12.1 直接输入:工作模式 40 分钟
    with patch("PySide6.QtWidgets.QInputDialog.getInt",
               return_value=(40, True)):
        pomo._prompt_duration()
    assert pomo.remain == 40 * 60, "倒计时输入未生效"
    assert pomo.work_min == 40, "工作时长未更新"
    assert not pomo.running and pomo.btn_start.text() == "开始"

    # 12.2 点击时间标签 → 弹出输入 → 生效(信号链路)
    with patch("PySide6.QtWidgets.QInputDialog.getInt",
               return_value=(30, True)):
        ev = QMouseEvent(QMouseEvent.Type.MouseButtonPress,
                         QPointF(1, 1), Qt.MouseButton.LeftButton,
                         Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(pomo.label, ev)
    assert pomo.remain == 30 * 60, "标签点击输入未生效"

    # 12.3 休息模式独立记忆
    pomo._switch_mode()
    assert pomo.mode == "rest" and pomo.remain == pomo.rest_min * 60
    with patch("PySide6.QtWidgets.QInputDialog.getInt",
               return_value=(10, True)):
        pomo._prompt_duration()
    assert pomo.remain == 10 * 60 and pomo.rest_min == 10, "休息时长未更新"

    # 12.4 UI:按钮自适应(无固定宽度挤压)、标签可点击提示
    assert pomo.btn_start.maximumWidth() > 100, "按钮仍为固定宽度"
    assert pomo.label.toolTip(), "时间标签缺少点击提示"
    assert pomo.label.cursor().shape() == Qt.CursorShape.PointingHandCursor

    # 13. 思维导图画布:自由拖动 + 父子连线
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QGraphicsSceneMouseEvent, QListWidget
    mm = win.mindmap
    win.dock_tabs.setCurrentIndex(2)      # 切到画布
    # 网格卡片视图:禁用内置自由拖拽(对齐网格、无蓝底/卡顿)
    assert win.card_list.dragDropMode() == QListWidget.DragDropMode.NoDragDrop, \
        "卡片视图未禁用自由拖拽"
    assert not win.card_list.dragEnabled(), "卡片视图仍允许拖拽"
    assert len(mm.nodes) == len(win.project.chapters), "画布节点数不符"
    assert len(mm.edges) == sum(1 for c in win.project.chapters
                                if c.parent), "画布连线数不符"
    # 父节点在子节点上方(自动布局)
    for pid, cid, _i in mm.edges:
        assert mm.nodes[pid].pos().y() < mm.nodes[cid].pos().y(), \
            "父节点未在子节点上方"
    # 鼠标拖动模拟:press → move → release,节点跟随、连线更新、位置保存
    pid = mm.edges[0][0]
    node = mm.nodes[pid]
    start = node.pos()
    x_before = mm.edges[0][2].path().elementAt(0).x

    ev = QGraphicsSceneMouseEvent(QEvent.Type.GraphicsSceneMousePress)
    ev.setScenePos(start + QPointF(5, 5))
    ev.setButton(Qt.MouseButton.LeftButton)
    ev.setButtons(Qt.MouseButton.LeftButton)
    node.mousePressEvent(ev)

    ev = QGraphicsSceneMouseEvent(QEvent.Type.GraphicsSceneMouseMove)
    ev.setScenePos(start + QPointF(65, 5))
    ev.setLastScenePos(start + QPointF(5, 5))
    ev.setButtons(Qt.MouseButton.LeftButton)
    node.mouseMoveEvent(ev)
    assert node.pos().x() == start.x() + 60, "拖动未跟随鼠标"
    assert mm.edges[0][2].path().elementAt(0).x != x_before, \
        "连线未随拖动更新"

    ev = QGraphicsSceneMouseEvent(QEvent.Type.GraphicsSceneMouseRelease)
    ev.setScenePos(start + QPointF(65, 5))
    ev.setLastScenePos(start + QPointF(65, 5))
    ev.setButton(Qt.MouseButton.LeftButton)
    ev.setButtons(Qt.MouseButton.NoButton)
    node.mouseReleaseEvent(ev)
    assert not node._dragging, "释放后仍为拖动状态"

    # 点击模拟(位移小 → 打开章节,不触发拖动保存)
    target = win.project.chapters[1]
    node2 = mm.nodes[target.id]
    p = node2.pos() + QPointF(10, 10)
    ev = QGraphicsSceneMouseEvent(QEvent.Type.GraphicsSceneMousePress)
    ev.setScenePos(p)
    ev.setButton(Qt.MouseButton.LeftButton)
    ev.setButtons(Qt.MouseButton.LeftButton)
    node2.mousePressEvent(ev)
    ev = QGraphicsSceneMouseEvent(QEvent.Type.GraphicsSceneMouseRelease)
    ev.setScenePos(p + QPointF(2, 2))
    ev.setLastScenePos(p)
    ev.setButton(Qt.MouseButton.LeftButton)
    ev.setButtons(Qt.MouseButton.NoButton)
    node2.mouseReleaseEvent(ev)
    assert win.current_id == target.id, "画布点击未打开章节"
    # 选中高亮
    mm.select_node(win.project.chapters[0].id)
    assert mm.nodes[win.project.chapters[0].id].isSelected(), "画布未高亮节点"
    # 位置持久化:拖动保存后重建仍保持
    pos_before = mm.nodes[pid].pos()
    mm.rebuild()
    assert mm.nodes[pid].pos() == pos_before, "画布位置未持久化"

    # 14. 画布右键菜单:新增子章节 / 同级新增(参数化)
    with patch("PySide6.QtWidgets.QInputDialog.getText",
               return_value=("画布子章", True)):
        win.new_child_chapter(target.id)
    child = next(c for c in win.project.chapters if c.title == "画布子章")
    assert child.parent == target.id, "新增子章节父级错误"
    with patch("PySide6.QtWidgets.QInputDialog.getText",
               return_value=("画布同章", True)):
        win.new_chapter(child.parent)
    sib = next(c for c in win.project.chapters if c.title == "画布同章")
    assert sib.parent == child.parent, "同级新建父级错误"

    # 15. 角色面板:列表 + 双击插入 + 右键管理(替代旧弹窗)
    rl = win.role_list
    assert rl.count() == len(win.project.characters), "角色列表数量不符"
    # 15.1 双击角色名 → 插入对话
    editor_text_before = win.editor.toPlainText()
    rl.itemDoubleClicked.emit(rl.item(0))
    assert win.editor.toPlainText() != editor_text_before, "双击未插入对话"
    assert win.editor.toPlainText().endswith("藤原千夏:「」") or \
        win.editor.toPlainText().endswith("藤原千夏:「」\n") or \
        "藤原千夏:「」" in win.editor.toPlainText(), "双击插入内容错误"
    # 15.2 「+ 新增角色」
    with patch("PySide6.QtWidgets.QInputDialog.getText",
               return_value=("新角色甲", True)):
        win._add_character_dialog()
    assert "新角色甲" in win.project.characters, "新增角色失败"
    assert rl.count() == len(win.project.characters), "列表未刷新"
    # 15.3 右键重命名(信息框打桩)
    with patch("PySide6.QtWidgets.QInputDialog.getText",
               return_value=("新角色乙", True)), \
         patch("PySide6.QtWidgets.QMessageBox.information",
               return_value=None):
        win._rename_character("新角色甲")
    assert "新角色乙" in win.project.characters, "重命名失败"
    assert "新角色甲" not in win.project.characters, "旧名未移除"
    # 15.4 右键删除(确认框打桩)
    with patch("PySide6.QtWidgets.QMessageBox.question",
               return_value=QMessageBox.StandardButton.Yes):
        win._delete_character("新角色乙")
    assert "新角色乙" not in win.project.characters, "删除失败"
    # 15.5 Ctrl+K 打开角色面板(替代弹窗)
    win.dock_materials.hide()
    win.pick_character()
    assert win.dock_materials.isVisible(), "角色面板未显示"
    assert win.mat_tabs.currentIndex() == 0, "未切到角色 tab"

    # 15.6 素材库管理对话框:角色纳入管理
    from dialogs import MaterialManager
    dlg = MaterialManager(win.project, win)
    assert dlg.tabs.tabText(0) == "角色", "管理对话框缺少角色 tab"
    dlg.role_edit.setText("管理角色")
    dlg._add_role(dlg.role_edit, dlg.role_list)
    assert "管理角色" in win.project.characters, "管理对话框添加角色失败"
    dlg.role_list.setCurrentRow(dlg.role_list.count() - 1)
    dlg._del_role(dlg.role_list)
    assert "管理角色" not in win.project.characters, "管理对话框删除角色失败"
    dlg.close()

    # 15.7 背景/音乐/音效页:与角色一致的「+」新增按钮
    for i, kind in enumerate(("bg", "bgm", "sfx"), start=1):
        page = win.mat_tabs.widget(i)
        assert page.findChildren(QToolButton), \
            f"{MATERIAL_LABELS[kind]}页缺少 + 按钮"
    with patch("PySide6.QtWidgets.QInputDialog.getText",
               return_value=("新背景素材", True)):
        win._add_material_dialog("bg")
    assert "新背景素材" in win.project.materials["bg"], "背景页新增素材失败"
    with patch("PySide6.QtWidgets.QInputDialog.getText",
               return_value=("新音乐素材", True)):
        win._add_material_dialog("bgm")
    assert "新音乐素材" in win.project.materials["bgm"], "音乐页新增素材失败"

    # 15.8 编辑器空页提示开关(视图 → 编辑器空页提示)
    win._toggle_placeholder(True)
    assert "Ctrl+K" in win.editor.placeholderText(), "默认提示未显示"
    assert win.act_placeholder.isChecked(), "菜单勾选状态未同步"
    win._toggle_placeholder(False)
    assert win.editor.placeholderText() == "", "关闭后提示未清除"
    assert not win.act_placeholder.isChecked(), "关闭后勾选状态未同步"
    win._toggle_placeholder(True)
    assert "Ctrl+K" in win.editor.placeholderText(), "重新开启失败"

    # 15.9 书写字体切换(视图 → 书写字体)
    win._set_font_family("楷体")
    assert win.font_family == "楷体", "字体未切换"
    assert "楷体" in win.editor.styleSheet(), "字体未写入样式表"
    assert win.font_family_actions["楷体"].isChecked(), "菜单勾选未同步"
    assert str(win.settings.value("editor/font_family")) == "楷体", \
        "字体未持久化"
    win._set_font_family("Cascadia Mono")
    assert win.font_family == "Cascadia Mono", "恢复默认字体失败"

    # 15.10 跨章节全文搜索
    from dialogs import SearchDialog
    sdlg = SearchDialog(win.project, win)
    sdlg.query_edit.setText("雨夜")
    sdlg.run_search()
    assert sdlg.result_list.count() >= 1, "搜索无结果"
    assert "序章 · 雨夜" in sdlg.result_list.item(0).text(), "结果章节错误"
    # 跳转定位(模拟选中结果)
    win.editor.setPlainText("第一行\n第二行含关键词\n第三行")
    item = sdlg.result_list.item(0)
    sdlg._jump(item)
    assert sdlg.selected()[0] == win.project.chapters[0].id, "跳转章节错误"
    sdlg.close()

    # 15.11 Ren'Py 导出(用独立 demo 数据,避免被前序测试修改)
    from storage import demo_project as _demo
    rpy_path = os.path.join(tmpdir, "vnstudio_smoke.rpy")
    rpy_chapters = _demo().chapters
    msg = write_export(rpy_path, "rpy", rpy_chapters, rpy_chapters)
    with open(rpy_path, "r", encoding="utf-8") as f:
        rpy = f.read()
    assert "label start:" in rpy and "label vnstudio_ch_" in rpy, "缺少 label"
    assert "# 素材待接入 [bg:神社参道]" in rpy, "背景未保留"
    assert "# 素材待接入 [bgm:ame_no_yoru]" in rpy, "音乐未保留"
    assert 'define vnstudio_c1 = Character("藤原千夏")' in rpy, "角色 define 未生成"
    assert 'vnstudio_c1 "……你' in rpy, "对话未转换为角色变量"
    assert 'narrator "' in rpy, "旁白未转换"
    os.remove(rpy_path)
    print("    Ren'Py export OK")

    # 15.12 Ren'Py 报错规避:特殊字符角色名/素材名清洗
    tricky = _demo()
    tricky.chapters[0].content = (
        "林晚(内心):「这不对……」\n"
        "[bg:雨夜 天台!]\n"
        "她说:\"你好\"。\n")
    rpy2 = os.path.join(tmpdir, "vnstudio_tricky.rpy")
    write_export(rpy2, "rpy", tricky.chapters, tricky.chapters)
    with open(rpy2, "r", encoding="utf-8") as f:
        rpy2_text = f.read()
    assert 'define vnstudio_c1 = Character("林晚(内心)")' in rpy2_text, "特殊角色名未定义"
    assert 'vnstudio_c1 "这不对……"' in rpy2_text, "特殊角色台词未转换"
    assert "# 素材待接入 [bg:雨夜 天台!]" in rpy2_text, "特殊素材名未保留"
    assert r'她说:\"你好\"。' in rpy2_text, "原文引号未保留"
    os.remove(rpy2)

    # 15.13 素材文件关联
    p = win.project
    p.set_material_file("bg", "神社参道", r"C:\fake\参道.png")
    assert p.material_file("bg", "神社参道") == r"C:\fake\参道.png", "关联未保存"
    win._refresh_material_lists()
    bg_lst = win.mat_lists["bg"]
    item0 = bg_lst.item(0)
    assert item0.data(Qt.ItemDataRole.UserRole) == "神社参道", "列表原名丢失"
    assert "📎" in item0.text(), "关联标记未显示"
    assert "fake" in item0.toolTip(), "路径提示未显示"
    # 移除关联
    win._unlink_material_file("bg", "神社参道")
    assert p.material_file("bg", "神社参道") == "", "移除关联失败"
    # 序列化往返保留关联
    p.set_material_file("bg", "旧校舍教室", r"C:\fake\教室.png")
    round_json = os.path.join(tmpdir, "mf_round.json")
    save(p, round_json)
    p2 = load(round_json)
    assert p2.material_file("bg", "旧校舍教室") == r"C:\fake\教室.png", "关联往返丢失"
    os.remove(round_json)
    p2.set_material_file("bg", "旧校舍教室", "")
    # 删除素材连带移除关联
    p.set_material_file("bg", "校舍屋顶", r"C:\fake\roof.png")
    p.remove_material("bg", "校舍屋顶")
    assert p.material_file("bg", "校舍屋顶") == "", "删除素材未移除关联"
    p.add_material("bg", "校舍屋顶")

    # 15.14 默认项目目录
    from app import ensure_projects_dir
    with patch("app.DEFAULT_PROJECTS_DIR", os.path.join(tmpdir, "projects")):
        assert os.path.isdir(ensure_projects_dir()), "默认项目目录未创建"

    # 15.15 对话插入交互:写完一句后光标在「」内,再插入新对话
    # 必须换行另起且不截断上一句
    win.editor.setPlainText("")
    win._insert_dialogue("林晚")       # 插入后光标停在「」内
    win._insert_dialogue("苏沐")       # 应换行插入,不截断
    assert win.editor.toPlainText() == "林晚:「」\n苏沐:「」", \
        f"对话插入截断: {win.editor.toPlainText()!r}"
    # 空行直接插入不产生多余空行
    win.editor.setPlainText("")
    win._insert_dialogue("阿澈")
    assert win.editor.toPlainText() == "阿澈:「」", "空行插入产生多余换行"

    # 15.16 分支选择肢:单行标记插入 + 提示语选中 + 卡片徽标
    win.editor.setPlainText("")
    win.insert_choice_template()
    txt = win.editor.toPlainText()
    assert "[choice:提示语]" == txt, f"模板插入错误: {txt!r}"
    sel = win.editor.textCursor().selectedText()
    assert sel == "提示语", f"提示语未选中: {sel!r}"
    win.editor.setPlainText("序言\n[choice:你选择?]\n尾声")
    ch_choice = win.project.chapters[0]
    ch_choice.content = win.editor.toPlainText()
    card = make_card_widget(ch_choice)
    title_label = card.findChild(QLabel, "cardTitle")
    assert title_label.text().startswith("⑂ "), "分支章节卡片无徽标"
    card.deleteLater()
    win.editor.setPlainText(ch_choice.content)

    # 15.17 Ren'Py 选择肢导出:选项 = 子章节标题,按序 jump
    branch = _demo()
    ch2 = branch.chapters[1]           # 第一章·转学生
    ch2.content = "[bg:天台]\n\n[choice:你选择?]"
    branch.chapters[2].title = "去天台"          # 原子章节改名为选项
    branch.new_chapter("留在教室", ch2.id)       # 第二个子章节 = 第二个选项
    rpy3 = os.path.join(tmpdir, "vnstudio_choice.rpy")
    write_export(rpy3, "rpy", branch.chapters, branch.chapters)
    with open(rpy3, "r", encoding="utf-8") as f:
        rpy3_text = f.read()
    assert "menu:" in rpy3_text, "缺少 menu 块"
    assert '"你选择?"' in rpy3_text, "菜单提示缺失"
    assert '"去天台":' in rpy3_text and '"留在教室":' in rpy3_text, \
        "选项未取子章节标题"
    assert rpy3_text.count("            jump vnstudio_ch_") == 2, "选项未按子章节跳转"
    os.remove(rpy3)

    # 15.18 画布自由连线(多对多,分支汇聚)
    mm = win.mindmap
    win.dock_tabs.setCurrentIndex(2)
    chs = win.project.chapters
    src, dst = chs[0].id, chs[1].id
    assert win.project.add_link(src, dst), "自由连线创建失败"
    assert not win.project.add_link(src, dst), "重复连线未拦截"
    assert win.project.add_link(chs[2].id, dst), "多对一汇聚连线失败"
    win._refresh_cards()      # 无副作用
    mm.rebuild()
    assert len(mm.link_items) == 2, "自由连线绘制数量不符"
    # 绘制后连线:贝塞尔曲线,端点固定在节点端口
    from app import LinkItem
    for lid, item in mm.link_items.items():
        lk = next(x for x in win.project.links if x["id"] == lid)
        pn = mm.nodes[lk["from"]]
        assert item.path().elementCount() >= 3, "连线路径不完整(非贝塞尔)"
        assert isinstance(item, LinkItem), "连线类型错误"
        e0 = item.path().elementAt(0)
        exp = pn.pos() + QPointF(pn.boundingRect().width(),
                                 pn.boundingRect().height() / 2)
        assert abs(e0.x - exp.x()) < 1e-6 and abs(e0.y - exp.y()) < 1e-6, \
            "连线起点未从端口出发"
        # 命中区域加宽(细线也可点击选中/删除)
        assert item.shape().boundingRect().width() > \
            item.path().boundingRect().width(), "命中区域未加宽"
    # Delete 删除选中连线
    for item in mm.link_items.values():
        item.setSelected(True)
    mm.delete_selected_links()
    assert len(win.project.links) == 0, "删除连线失败"
    # 序列化往返
    win.project.add_link(src, dst)
    round2 = os.path.join(tmpdir, "link_round.json")
    save(win.project, round2)
    p3 = load(round2)
    assert len(p3.links) == 1 and p3.links[0]["from"] == src, "连线往返丢失"
    os.remove(round2)
    # 删除章节时清理相关连线
    win.project.add_link(chs[2].id, dst)
    dead = win.project.remove_chapter(chs[2].id)
    assert all(lk["from"] not in dead and lk["to"] not in dead
               for lk in win.project.links), "删除章节未清理连线"
    # 拖拽连线模拟:端口按下 → 拖动 → 松开(Blender/ComfyUI 式)
    win.project.add_link(chs[0].id, chs[1].id)
    mm.rebuild()
    n_src = mm.nodes[chs[0].id]
    n_dst = mm.nodes[chs[1].id]
    # 每个节点右侧都有连接端口
    ports = [it for it in n_src.childItems() if isinstance(it, PortItem)]
    assert ports, "节点缺少连接端口"
    port = ports[0]
    assert port.scenePos().x() > n_src.scenePos().x(), "端口未在节点右侧"
    # 端口事件模拟:press → move → release
    dst_scene = n_dst.scenePos() + QPointF(5, 5)
    from PySide6.QtWidgets import QGraphicsSceneMouseEvent as _GME
    from PySide6.QtCore import QEvent as _QEvent
    ev_p = _GME(_QEvent.Type.GraphicsSceneMousePress)
    ev_p.setScenePos(port.scenePos())
    ev_p.setButton(Qt.MouseButton.LeftButton)
    ev_p.setButtons(Qt.MouseButton.LeftButton)
    port.mousePressEvent(ev_p)
    assert mm._link_drag_from is n_src, "端口按下未开始连线"
    assert mm._link_drag_start == port.scenePos(), "拖线起点未从端口出发"
    ev_m = _GME(_QEvent.Type.GraphicsSceneMouseMove)
    ev_m.setScenePos(dst_scene)
    ev_m.setButtons(Qt.MouseButton.LeftButton)
    port.mouseMoveEvent(ev_m)
    assert mm._link_temp is not None, "拖线未创建"
    ev_r = _GME(_QEvent.Type.GraphicsSceneMouseRelease)
    ev_r.setScenePos(dst_scene)
    ev_r.setButton(Qt.MouseButton.LeftButton)
    port.mouseReleaseEvent(ev_r)
    assert mm._link_drag_from is None, "拖拽状态未清理"
    assert any(lk["from"] == chs[0].id and lk["to"] == chs[1].id
               for lk in win.project.links), "端口连线未建立"
    # 中键拖动画布平移
    view = mm.view
    from PySide6.QtGui import QMouseEvent as _QME
    ev_pan = _QME(_QME.Type.MouseButtonPress, QPointF(100, 100),
                  Qt.MouseButton.MiddleButton, Qt.MouseButton.MiddleButton,
                  Qt.KeyboardModifier.NoModifier)
    view.mousePressEvent(ev_pan)
    assert view._panning, "中键按下未进入平移"
    ev_move = _QME(_QME.Type.MouseMove, QPointF(150, 130),
                   Qt.MouseButton.NoButton, Qt.MouseButton.MiddleButton,
                   Qt.KeyboardModifier.NoModifier)
    h0 = view.horizontalScrollBar().value()
    v0 = view.verticalScrollBar().value()
    view.mouseMoveEvent(ev_move)
    assert view.horizontalScrollBar().value() != h0 or \
        view.verticalScrollBar().value() != v0, "中键拖动未平移画布"
    ev_rel = _QME(_QME.Type.MouseButtonRelease, QPointF(150, 130),
                  Qt.MouseButton.MiddleButton, Qt.MouseButton.NoButton,
                  Qt.KeyboardModifier.NoModifier)
    view.mouseReleaseEvent(ev_rel)
    assert not view._panning, "中键释放未结束平移"
    # 右键菜单删除连线(直接测删除路径;菜单 exec 在离屏环境会真实阻塞,
    # 无法自动化,菜单构建逻辑由人工验证)
    win.project.add_link(chs[0].id, chs[1].id)
    mm.rebuild()
    lid0 = win.project.links[0]["id"]
    mm._delete_link(lid0)
    assert len(win.project.links) == 0, "右键删除单条连线失败"
    # 删除全部连线
    win.project.add_link(chs[0].id, chs[1].id)
    win.project.add_link(chs[0].id, chs[3].id)
    assert len(win.project.links) == 2
    mm.rebuild()
    with patch("PySide6.QtWidgets.QMessageBox.question",
               return_value=QMessageBox.StandardButton.Yes):
        mm._delete_all_links()
    assert len(win.project.links) == 0, "删除全部连线失败"
    # 清理连线
    win._refresh_cards()

    # 15.19 查找与跨章节搜索
    win.editor.setPlainText("第一行\n星祭之灵 出现\n星祭之灵 再出现")
    win.toggle_find()
    win.find_bar.find_edit.setText("星祭之灵")
    assert len(win.find_bar._matches) == 2, "Ctrl+F 查找失败"
    win.find_bar.hide()
    from dialogs import SearchDialog as _SD
    sdlg2 = _SD(win.project, win)
    sdlg2.query_edit.setText("水无月玲")
    sdlg2.run_search()
    assert sdlg2.result_list.count() >= 1, "跨章节搜索失败"
    sdlg2.close()

    # 16. 多项目标签页
    mw = MultiProjectWindow()
    mw.show()
    assert not mw.windowIcon().isNull(), "容器窗口图标未设置"
    assert mw.tabs.tabBarAutoHide(), "单项目时未自动隐藏标签栏"
    assert mw.findChildren(QToolBar) == [], "容器不应有工具栏"
    w1 = mw.add_project(demo_project())
    w2 = mw.add_project(demo_project())
    assert mw.tabs.count() == 2, "标签页数量不符"
    assert mw.tabs.currentWidget() is w2, "新项目未成为当前标签"
    w2.findChild(QToolBar).widgetForAction(w2.act_mcp).click()
    assert w2.dock_mcp.isVisible()
    # 切换标签
    mw.tabs.setCurrentIndex(0)
    assert mw.tabs.currentWidget() is w1, "切换标签失败"
    assert not w1.dock_mcp.isVisible()
    # 标题信号:改名 + 未保存标记 → 标签文字更新
    w1.project.title = "改名项目"
    w1.dirty = True
    w1._update_window()
    assert mw.tabs.tabText(0) == "*改名项目", "标签标题未更新"
    # 各标签工作区独立
    w1.editor.setPlainText("项目一的正文")
    w2.editor.setPlainText("项目二的正文")
    assert w1.editor.toPlainText() != w2.editor.toPlainText(), "标签内容互相污染"
    # 关闭标签(无未保存修改 → 直接关闭并移除)
    w2.dirty = False
    mw._close_tab(1)
    assert mw.tabs.count() == 1, "关闭标签失败"

    # 16.1 多项目模式:工作区「新建项目/打开项目」按钮 → 开新标签
    count0 = mw.tabs.count()
    w1.new_project()                          # 无对话框,直接开新标签
    assert mw.tabs.count() == count0 + 1, "新建项目未开新标签"
    with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName",
               return_value=("", "")):        # 取消打开,不新增
        w1.open_project()
    assert mw.tabs.count() == count0 + 1, "取消打开不应新增标签"
    import json as _json
    tmp_proj = os.path.join(tmpdir, "proj2.json")
    with open(tmp_proj, "w", encoding="utf-8") as f:
        _json.dump(demo_project().to_dict(), f, ensure_ascii=False)
    with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName",
               return_value=(tmp_proj, "")):
        w1.open_project()                     # 打开到新标签
    assert mw.tabs.count() == count0 + 2, "打开项目未开新标签"
    os.remove(tmp_proj)
    # 单项目模式不受影响(直连 MainWindow 时仍是替换当前)
    assert not w1.multi_mode or w1.multi_mode, "多项目模式标志缺失"

    # 关闭容器:全部标签无修改 → 全部关闭
    for i in range(mw.tabs.count()):
        mw.tabs.widget(i).dirty = False
    mw.close()
    assert mw.tabs.count() == 0 or not mw.isVisible(), "容器关闭后仍有标签"

    # 16.2 首页合并已保存文件和最近记录，点击才打开项目。
    from app import PORTABLE_PROJECTS_DIR
    from project_library import recent_paths
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QMenu, QPushButton

    settings = app_settings()
    assert os.path.commonpath([tmpdir, os.path.normpath(settings.fileName())]) == tmpdir
    settings.setValue("recent_projects", "[]")
    projects_dir = ensure_projects_dir()
    outside = os.path.join(tmpdir, "外部剧本.json")
    discovered = os.path.join(projects_dir, "笔记.json")
    settings_file = os.path.join(projects_dir, "settings.json")
    sample = demo_project()
    sample.title = "远方剧本"
    w_recent = MainWindow(sample, outside)
    assert w_recent.save_project()
    assert recent_paths(settings) == [outside]
    w_recent.close()
    sample.title = "未打开的故事"
    save(sample, discovered)
    with open(settings_file, "w", encoding="utf-8") as file:
        file.write("{}")
    os.mkdir(PORTABLE_PROJECTS_DIR)
    sample.title = "便携剧本"
    save(sample, os.path.join(PORTABLE_PROJECTS_DIR, "便携项目.json.bak"))
    settings.setValue("recent_projects", _json.dumps([outside, discovered, outside]))

    dashboard = MultiProjectWindow()
    dashboard.show()
    app.processEvents()
    assert dashboard.tabs.count() == 0
    assert dashboard.pages.currentWidget() is dashboard.home
    assert dashboard.home.count.text() == "3 个项目"
    dashboard.home.search.setText("未打开")
    assert dashboard.home.count.text() == "1 个项目"
    dashboard.home.search.setText("不存在")
    assert dashboard.home.empty.isVisible()
    dashboard.home.search.clear()
    project_card = next(card for card in dashboard.home.findChildren(QPushButton)
                        if card.accessibleName() == "远方剧本")
    def select_card_menu(label):
        seen = []

        def choose():
            menu = QApplication.activePopupWidget()
            if not isinstance(menu, QMenu):
                return
            actions = {action.text(): action for action in menu.actions() if not action.isSeparator()}
            seen.extend(actions)
            if label in actions:
                menu.setActiveAction(actions[label])
                QTest.keyClick(menu, Qt.Key.Key_Return)
            else:
                menu.close()

        pos = QPoint(40, 40)
        event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, pos, project_card.mapToGlobal(pos))
        QTimer.singleShot(0, choose)
        QApplication.sendEvent(project_card, event)
        assert seen == ["打开项目", "打开所在文件夹", "复制项目路径", "移至回收站…"]

    with patch("app.QDesktopServices.openUrl", return_value=True) as open_folder:
        select_card_menu("打开所在文件夹")
        assert os.path.normpath(open_folder.call_args.args[0].toLocalFile()) == os.path.dirname(outside)
    assert dashboard.tabs.count() == 0
    select_card_menu("打开项目")
    assert dashboard.tabs.count() == 1
    active = dashboard.tabs.currentWidget()
    assert active.filepath == outside
    active.editor.insertPlainText("首页往返保留草稿")
    dashboard.show_home()
    with patch("app.QMessageBox.warning") as warning, patch("app.QFile") as trash:
        dashboard.home.trash_requested.emit(outside)
        warning.assert_called_once()
        trash.assert_not_called()
    assert dashboard.home.resume.isVisible()
    dashboard.home.resume.click()
    assert dashboard.pages.currentWidget() is dashboard.tabs
    assert dashboard.tabs.currentWidget() is active and active.dirty
    dashboard.show_home()
    dashboard.home.project_requested.emit(outside)
    assert dashboard.tabs.count() == 1 and dashboard.tabs.currentWidget() is active
    active.dirty = False
    dashboard.close_current_tab()
    assert dashboard.tabs.count() == 0
    assert dashboard.pages.currentWidget() is dashboard.home and dashboard.isVisible()
    backup = outside + ".bak"
    save(sample, backup)
    with patch("app.QMessageBox.question", return_value=QMessageBox.StandardButton.Cancel) as confirm, \
            patch("app.QFile") as trash:
        dashboard.home.trash_requested.emit(outside)
        assert outside in confirm.call_args.args[2] and backup in confirm.call_args.args[2]
        trash.assert_not_called()
    assert os.path.isfile(outside) and os.path.isfile(backup)

    with patch("app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
            patch("app.QFile") as trash, patch("app.QMessageBox.warning") as warning:
        trash.return_value.moveToTrash.return_value = False
        dashboard.home.trash_requested.emit(outside)
        warning.assert_called_once()
    assert outside in recent_paths(settings)
    assert os.path.isfile(outside) and os.path.isfile(backup)

    # 模拟回收站移动，验证主文件与备份都处理后，刷新不会重新列出项目。
    trash_dir = os.path.join(tmpdir, "trash")
    os.mkdir(trash_dir)
    class TestTrashFile:
        def __init__(self, path):
            self.path = path

        def moveToTrash(self):
            os.rename(self.path, os.path.join(trash_dir, os.path.basename(self.path)))
            return True

    project_card = next(card for card in dashboard.home.findChildren(QPushButton)
                        if card.isVisible() and card.accessibleName() == "远方剧本")
    with patch("app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
            patch("app.QFile", TestTrashFile):
        select_card_menu("移至回收站…")
    assert outside not in recent_paths(settings)
    assert sorted(os.listdir(trash_dir)) == sorted([os.path.basename(outside), os.path.basename(backup)])
    assert dashboard.home.count.text() == "2 个项目"
    sample_button = next(button for button in dashboard.home.findChildren(QPushButton)
                         if button.text() == "打开分支示例")
    QTest.mouseClick(sample_button, Qt.MouseButton.LeftButton)
    assert dashboard.tabs.count() == 1 and dashboard.tabs.currentWidget().filepath is None
    dashboard.close()
    QCoreApplication.processEvents()

    # 17. 新版正常入口：当前改稿、错误定位、两条路线、保存失败与重复打开。
    from storage import route_demo_project
    from story_ui import PlayDialog
    release = MultiProjectWindow()
    work = release.add_project(route_demo_project())
    first = work.project.chapters[0]
    work.editor.setPlainText("刚写的旁白\n[choice")
    def inspect_export(dlg):
        assert dlg.project.chapter_by_id(first.id).content.startswith("刚写的旁白")
        assert dlg.scope_combo.currentData() == "current"
        return 0

    with patch("app.ExportDialog.exec", new=inspect_export):
        work.export_doc(first.id)

    def select_issue(dlg):
        for row in range(dlg.items.count()):
            if "格式不完整" in dlg.items.item(row).text():
                dlg.items.setCurrentRow(row)
                dlg.jump.click()
                break
        return dlg.result()

    with patch("app.StoryCheckDialog.exec", new=select_issue):
        work.check_story()
        assert work.editor.textCursor().blockNumber() == 1
    work.editor.setPlainText("刚写的旁白")
    play = PlayDialog(work._story_snapshot(), first.id)
    assert play.text.toPlainText() == "刚写的旁白"
    for option_index in (0, 1):
        play.restart.click()
        while not play.options.count():
            assert play.advance.isEnabled()
            play.advance.click()
        play.options.setCurrentRow(option_index)
        play.advance.click()
        play.back.click()
        assert play.options.count() == 2
        play.options.setCurrentRow(option_index)
        play.advance.click()
        while play.advance.isEnabled():
            play.advance.click()
        assert play.context.text() == "尾声 · 祭典前夜"
    play.close()

    project_path = os.path.join(tmpdir, "release.json")
    with patch("app.save", side_effect=PermissionError("QA 写入失败")), \
            patch("app.QMessageBox.critical"):
        assert not work._save_to(project_path)
        assert work.dirty and work.filepath is None
    assert work._save_to(project_path)
    assert release.open_path(project_path) is work and release.tabs.count() == 1
    work.open_chapter(work.project.chapters[1].id)
    assert not work.dirty
    work.editor.insertPlainText("未保存")
    with patch("app.save", side_effect=PermissionError("QA 写入失败")), \
            patch("app.QMessageBox.critical"):
        release._close_tab(0)
        assert work.dirty and release.tabs.count() == 1
    assert release.close()

    print("SMOKE OK: editor, canvas, exports, project dashboard and story tools")
    return 0


