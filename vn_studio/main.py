"""VN Studio —— 视觉小说创作工作台(入口)。

用法:
    python main.py                     # 打开示例项目(首次演示)
    python main.py 我的小说.json       # 打开指定项目
    python main.py --smoke             # 无界面冒烟测试(自动化验证用)
"""
from __future__ import annotations

import logging
import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QPoint, Qt, QTimer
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
from storage import MATERIAL_LABELS, demo_project, load, save

log = logging.getLogger("vnstudio")

from smoke_test import run_smoke_test


def main() -> int:
    _setup_logging()
    try:
        return _main()
    except Exception:
        # windowed 模式无控制台:崩溃信息写入 exe 同目录日志,便于排查
        log.exception("未捕获异常导致退出")
        raise


def _setup_logging() -> None:
    """初始化结构化日志:控制台(DEBUG) + 文件(INFO, exe 同目录)。"""
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    fmt = logging.Formatter(
        "%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    console = logging.StreamHandler()
    console.setLevel(logging.DEBUG)
    console.setFormatter(fmt)
    root.addHandler(console)
    try:
        log_path = os.path.join(
            os.path.dirname(os.path.abspath(sys.executable)),
            "vnstudio.log")
        fh = logging.FileHandler(log_path, encoding="utf-8")
        fh.setLevel(logging.INFO)
        fh.setFormatter(fmt)
        root.addHandler(fh)
    except OSError:
        pass  # 日志目录不可写时不阻塞启动


def _main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if "--smoke" in sys.argv:
        return run_smoke_test()

    app = QApplication(sys.argv)
    app.setApplicationName("VN Studio")
    app.setStyleSheet(theme.QSS)

    mw = MultiProjectWindow()
    opened = 0
    for a in args:
        if os.path.exists(a):
            try:
                mw.add_project(load(a), os.path.abspath(a))
                opened += 1
            except Exception as e:
                log.warning("无法打开 %s: %s", a, e)
    if opened == 0:
        opened = mw.restore_recent()      # 恢复上次保存/打开过的项目
    if opened == 0:
        mw.add_project(demo_project())    # 仅首次运行(无任何历史)才显示示例
    mw.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
