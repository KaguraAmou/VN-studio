from PySide6.QtCore import QSettings


def app_settings() -> QSettings:
    """使用应用的设置格式，允许自动化测试将设置隔离到临时目录。"""
    return QSettings(QSettings.defaultFormat(), QSettings.Scope.UserScope, "VNStudio", "VNStudio")
