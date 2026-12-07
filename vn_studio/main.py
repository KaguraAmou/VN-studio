"""VN Studio —— 视觉小说创作工作台(入口)。

用法:
    python main.py                     # 打开项目首页
    python main.py 我的小说.json       # 打开指定项目
    python main.py --smoke             # 无界面冒烟测试(自动化验证用)
"""
from __future__ import annotations

import logging
import os
import sys
from PySide6.QtWidgets import QApplication, QMessageBox

import theme
from app import MultiProjectWindow
from storage import LoadError

log = logging.getLogger("vnstudio")


def main() -> int:
    if "--smoke" in sys.argv:
        from smoke_test import run_smoke_test
        return run_smoke_test()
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
            os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)),
            "vnstudio.log")
        fh = logging.FileHandler(log_path, encoding="utf-8")
        fh.setLevel(logging.INFO)
        fh.setFormatter(fmt)
        root.addHandler(fh)
    except OSError:
        pass  # 日志目录不可写时不阻塞启动


def _main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    app = QApplication(sys.argv)
    app.setApplicationName("VN Studio")
    app.setStyleSheet(theme.QSS)

    mw = MultiProjectWindow()
    failures = []
    for path in args:
        try:
            mw.open_path(path)
        except LoadError as error:
            failures.append(str(error))
            log.warning("无法打开 %s: %s", path, error)
    mw.show()
    if failures:
        QMessageBox.warning(mw, "打开项目失败", "\n\n".join(failures))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
