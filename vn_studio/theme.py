"""VN Studio —— 主题:深色主题 + 柔和浅色主题(参数化) + 图片背景主题。"""

EDITOR_FONT = "Cascadia Mono, Consolas, 微软雅黑"
EDITOR_SIZE = 14

# ==========================================================================
# 深色主题(默认)
# ==========================================================================

QSS = """
* {
    font-family: "Microsoft YaHei";
    font-size: 13px;
}
QMainWindow, QDialog {
    background: #1b1d21;
}
QDialog QLabel, QDialog QCheckBox {
    color: #d6d8dc;
}
QPlainTextEdit#storyReading {
    background: #24272d;
    color: #e8ecf4;
    padding: 16px;
    font-size: 16pt;
}
QMenuBar {
    background: #232529;
    color: #d6d8dc;
    border-bottom: 1px solid #31343a;
}
QMenuBar::item:selected {
    background: #2f3339;
}
QMenu {
    background: #26282d;
    color: #d6d8dc;
    border: 1px solid #3a3d42;
    border-radius: 8px;
    padding: 5px;
}
QMenu::item:selected {
    background: #37415e;
    border-radius: 6px;
}
QToolBar {
    background: #232529;
    border-bottom: 1px solid #31343a;
    spacing: 4px;
    padding: 4px;
}
QToolButton {
    background: transparent;
    color: #d6d8dc;
    border-radius: 7px;
    padding: 4px 10px;
}
QToolButton:hover {
    background: #2f3339;
    border-radius: 7px;
}
QToolButton:pressed {
    background: #37415e;
}
QToolBar QToolButton#dockModeBtn {
    background: #26282d;
    border: 1px solid #3a3d42;
    border-radius: 5px;
    padding: 4px 9px;
}
QToolBar QToolButton#dockModeBtn:hover {
    background: #2f3339;
    border-color: #7aa2f7;
}

QDockWidget {
    color: #d6d8dc;
}
QDockWidget::title {
    background: #232529;
    padding: 7px 10px;
    border-bottom: 1px solid #31343a;
    font-weight: bold;
}
QDockWidget > QWidget {
    background: #202226;
}

QTreeWidget, QListWidget {
    background: #202226;
    color: #d6d8dc;
    border: none;
    outline: none;
    padding: 4px;
}
QTreeWidget::item, QListWidget::item {
    padding: 5px 8px;
    border-radius: 6px;
}
QTreeWidget::item:hover, QListWidget::item:hover {
    background: #2a2d33;
}
QTreeWidget::item:selected, QListWidget::item:selected {
    background: #37415e;
    color: #e8ecf4;
}

QPlainTextEdit {
    border: none;
    selection-background-color: #37415e;
    selection-color: #ffffff;
}
QPlainTextEdit:focus {
    border: none;
}

QLineEdit, QComboBox, QSpinBox {
    background: #26282d;
    color: #d6d8dc;
    border: 1px solid #3a3d42;
    border-radius: 7px;
    padding: 5px 10px;
    selection-background-color: #37415e;
}
QLineEdit:focus, QComboBox:focus {
    border-color: #7aa2f7;
}

QPushButton {
    background: #2b2d31;
    color: #d6d8dc;
    border: 1px solid #3a3d42;
    border-radius: 7px;
    padding: 5px 16px;
}
QPushButton:hover {
    background: #33363c;
    border-color: #7aa2f7;
}
QPushButton:pressed {
    background: #37415e;
}
QPushButton:disabled {
    color: #5c6068;
}
QPushButton#pomoBtn {
    padding: 3px 9px;
    font-size: 12px;
    border-radius: 4px;
}
QPushButton#primary {
    background: #3d59a1;
    border-color: #3d59a1;
    color: #ffffff;
}
QPushButton#primary:hover {
    background: #4a69bd;
}

QStatusBar {
    background: #232529;
    color: #8b9199;
    border-top: 1px solid #31343a;
}
QStatusBar::item {
    border: none;
}
QStatusBar QLabel {
    color: #8b9199;
}

QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #3a3d42;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background: #4a4e55;
}
QScrollBar::add-line, QScrollBar::sub-line {
    height: 0;
}
QScrollBar:horizontal {
    background: transparent;
    height: 8px;
}
QScrollBar::handle:horizontal {
    background: #3a3d42;
    border-radius: 5px;
    min-width: 30px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}

QTabWidget::pane {
    border: 1px solid #31343a;
    background: #202226;
    border-radius: 8px;
}
QTabBar::tab {
    background: #26282d;
    color: #8b9199;
    padding: 7px 16px;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background: #37415e;
    color: #e8ecf4;
}
QTabBar::tab:hover:!selected {
    background: #2f3339;
}

QLabel#hint {
    color: #8b9199;
    font-size: 12px;
}
QLabel#title {
    font-size: 15px;
    font-weight: bold;
    color: #e8ecf4;
}
QFrame#card {
    background: #26282d;
    border: 1px solid #3a3d42;
    border-radius: 10px;
}
QFrame#card:hover {
    border-color: #7aa2f7;
    background: #2a2e35;
}
QLabel#cardTitle {
    font-weight: bold;
    color: #e8ecf4;
    font-size: 13px;
}
QLabel#cardSummary {
    color: #8b9199;
    font-size: 12px;
}
QLabel#cardCount {
    color: #5c6068;
    font-size: 11px;
}
QLabel#clock {
    color: #8b9199;
    font-size: 12px;
    padding-right: 8px;
}
QLabel#pomodoro {
    color: #d6d8dc;
    font-size: 13px;
    padding: 2px 6px;
    border: 1px solid #3a3d42;
    border-radius: 5px;
    background: #26282d;
}
QToolTip {
    background: #2f3339;
    color: #d6d8dc;
    border: 1px solid #3a3d42;
}
QMessageBox, QInputDialog {
    background: #1b1d21;
}
"""

# ==========================================================================
# 柔和浅色主题(莫兰迪低饱和色系,参数化生成)
# 占位符: $BG $FG $FG_DARK $PANEL $PANEL2 $BORDER $ACCENT $HOVER $SELECTION $INPUT $MUTED
# ==========================================================================

LIGHT_PALETTES = {
    "paper": {   # 米纸
        "BG": "#e8dfcb", "FG": "#4a4233", "FG_DARK": "#2f2a1f",
        "PANEL": "#f0e9d8", "PANEL2": "#eae2cf", "BORDER": "#c9bda0",
        "ACCENT": "#8a7355", "HOVER": "#e1d7bf", "SELECTION": "#d2c09a",
        "INPUT": "#f6f0e0", "MUTED": "#8a7f68",
    },
    "green": {   # 雾绿
        "BG": "#d5dccd", "FG": "#41483a", "FG_DARK": "#2a3025",
        "PANEL": "#e3e8da", "PANEL2": "#dde3d2", "BORDER": "#b7c1a8",
        "ACCENT": "#6f815f", "HOVER": "#d3dac6", "SELECTION": "#bfccac",
        "INPUT": "#eef2e4", "MUTED": "#7d8671",
    },
    "blue": {    # 暮蓝
        "BG": "#ccd4dd", "FG": "#3d4650", "FG_DARK": "#272e36",
        "PANEL": "#dde2e8", "PANEL2": "#d7dde4", "BORDER": "#b3bdc9",
        "ACCENT": "#5f7590", "HOVER": "#cdd5de", "SELECTION": "#b3c2d4",
        "INPUT": "#e9edf2", "MUTED": "#7a8591",
    },
}

_LIGHT_TEMPLATE = """
* {
    font-family: "Microsoft YaHei";
    font-size: 13px;
}
QMainWindow, QDialog {
    background: $BG;
}
QDialog QLabel, QDialog QCheckBox {
    color: $FG;
}
QPlainTextEdit#storyReading {
    background: $INPUT;
    color: $FG_DARK;
    padding: 16px;
    font-size: 16pt;
}
QMenuBar {
    background: $PANEL;
    color: $FG;
    border-bottom: 1px solid $BORDER;
}
QMenuBar::item:selected {
    background: $HOVER;
}
QMenu {
    background: $INPUT;
    color: $FG;
    border: 1px solid $BORDER;
}
QMenu::item:selected {
    background: $SELECTION;
}
QToolBar {
    background: $PANEL;
    border-bottom: 1px solid $BORDER;
    spacing: 4px;
    padding: 4px;
}
QToolButton {
    background: transparent;
    color: $FG;
    border-radius: 5px;
    padding: 5px 10px;
}
QToolButton:hover {
    background: $HOVER;
}
QToolButton:pressed {
    background: $SELECTION;
}
QToolBar QToolButton#dockModeBtn {
    background: $PANEL2;
    border: 1px solid $BORDER;
    border-radius: 5px;
    padding: 4px 9px;
}
QToolBar QToolButton#dockModeBtn:hover {
    background: $HOVER;
    border-color: $ACCENT;
}
QDockWidget {
    color: $FG;
}
QDockWidget::title {
    background: $PANEL;
    padding: 7px 10px;
    border-bottom: 1px solid $BORDER;
    font-weight: bold;
}
QDockWidget > QWidget {
    background: $PANEL2;
}
QTreeWidget, QListWidget {
    background: $PANEL2;
    color: $FG;
    border: none;
    outline: none;
    padding: 4px;
}
QTreeWidget::item, QListWidget::item {
    padding: 5px 6px;
    border-radius: 4px;
}
QTreeWidget::item:hover, QListWidget::item:hover {
    background: $HOVER;
}
QTreeWidget::item:selected, QListWidget::item:selected {
    background: $SELECTION;
    color: $FG_DARK;
}
QPlainTextEdit {
    border: none;
    selection-background-color: $SELECTION;
    selection-color: #ffffff;
}
QPlainTextEdit:focus {
    border: none;
}
QLineEdit, QComboBox, QSpinBox {
    background: $INPUT;
    color: $FG;
    border: 1px solid $BORDER;
    border-radius: 5px;
    padding: 5px 8px;
    selection-background-color: $SELECTION;
}
QLineEdit:focus, QComboBox:focus {
    border-color: $ACCENT;
}
QPushButton {
    background: $PANEL2;
    color: $FG;
    border: 1px solid $BORDER;
    border-radius: 5px;
    padding: 5px 14px;
}
QPushButton:hover {
    background: $HOVER;
    border-color: $ACCENT;
}
QPushButton:pressed {
    background: $SELECTION;
}
QPushButton:disabled {
    color: $MUTED;
}
QPushButton#pomoBtn {
    padding: 3px 9px;
    font-size: 12px;
    border-radius: 4px;
}
QPushButton#primary {
    background: $ACCENT;
    border-color: $ACCENT;
    color: #ffffff;
}
QPushButton#primary:hover {
    background: $SELECTION;
    color: $FG_DARK;
}
QStatusBar {
    background: $PANEL;
    color: $MUTED;
    border-top: 1px solid $BORDER;
}
QStatusBar QLabel {
    color: $MUTED;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: $BORDER;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background: $MUTED;
}
QScrollBar::add-line, QScrollBar::sub-line {
    height: 0;
}
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
}
QScrollBar::handle:horizontal {
    background: $BORDER;
    border-radius: 5px;
    min-width: 30px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}
QTabWidget::pane {
    border: 1px solid $BORDER;
    background: $PANEL2;
}
QTabBar::tab {
    background: $PANEL2;
    color: $MUTED;
    padding: 7px 16px;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background: $SELECTION;
    color: $FG_DARK;
}
QTabBar::tab:hover:!selected {
    background: $HOVER;
}
QLabel#hint {
    color: $MUTED;
    font-size: 12px;
}
QLabel#title {
    font-size: 15px;
    font-weight: bold;
    color: $FG_DARK;
}
QFrame#card {
    background: $INPUT;
    border: 1px solid $BORDER;
    border-radius: 8px;
}
QFrame#card:hover {
    border-color: $ACCENT;
    background: $PANEL;
}
QLabel#cardTitle {
    font-weight: bold;
    color: $FG_DARK;
    font-size: 13px;
}
QLabel#cardSummary {
    color: $MUTED;
    font-size: 12px;
}
QLabel#cardCount {
    color: $MUTED;
    font-size: 11px;
}
QLabel#clock {
    color: $MUTED;
    font-size: 12px;
    padding-right: 8px;
}
QLabel#pomodoro {
    color: $FG;
    font-size: 13px;
    padding: 2px 6px;
    border: 1px solid $BORDER;
    border-radius: 5px;
    background: $INPUT;
}
QToolTip {
    background: $INPUT;
    color: $FG;
    border: 1px solid $BORDER;
}
QMessageBox, QInputDialog {
    background: $BG;
}
"""


def build_light_qss(palette: dict) -> str:
    """用占位符替换生成浅色主题 QSS。"""
    css = _LIGHT_TEMPLATE
    for k, v in palette.items():
        css = css.replace("$" + k, v)
    return css


# ==========================================================================
# 图片背景主题:整窗铺背景图,面板半透明深色透出图片
# ==========================================================================

def build_image_theme(url: str) -> str:
    return f"""
* {{
    font-family: "Microsoft YaHei";
    font-size: 13px;
}}
QMainWindow, QDialog {{
    background-image: url("{url}");
    background-repeat: no-repeat;
    background-position: center;
}}
QDialog QLabel, QDialog QCheckBox {{
    color: #e8ecf4;
    background: rgba(27, 29, 33, 215);
}}
QPlainTextEdit#storyReading {{
    background: #24272d;
    color: #e8ecf4;
    padding: 16px;
    font-size: 16pt;
}}
QMenuBar {{
    background: rgba(23, 25, 29, 190);
    color: #d6d8dc;
    border-bottom: 1px solid rgba(60, 63, 68, 160);
}}
QMenuBar::item:selected {{
    background: rgba(55, 65, 94, 200);
}}
QMenu {{
    background: rgba(38, 40, 45, 230);
    color: #d6d8dc;
    border: 1px solid rgba(58, 61, 66, 200);
}}
QMenu::item:selected {{
    background: #37415e;
}}
QToolBar {{
    background: rgba(23, 25, 29, 190);
    border-bottom: 1px solid rgba(60, 63, 68, 160);
    spacing: 4px;
    padding: 4px;
}}
QToolButton {{
    background: transparent;
    color: #d6d8dc;
    border-radius: 5px;
    padding: 5px 10px;
}}
QToolButton:hover {{
    background: rgba(47, 51, 57, 190);
}}
QToolButton:pressed {{
    background: #37415e;
}}
QToolBar QToolButton#dockModeBtn {{
    background: rgba(38, 40, 45, 180);
    border: 1px solid rgba(58, 61, 66, 180);
    border-radius: 5px;
    padding: 4px 9px;
}}
QToolBar QToolButton#dockModeBtn:hover {{
    background: rgba(47, 51, 57, 200);
    border-color: #7aa2f7;
}}
QDockWidget {{
    color: #d6d8dc;
}}
QDockWidget::title {{
    background: rgba(23, 25, 29, 200);
    padding: 7px 10px;
    border-bottom: 1px solid rgba(60, 63, 68, 160);
    font-weight: bold;
}}
QDockWidget > QWidget {{
    background: rgba(20, 22, 26, 150);
}}
QTreeWidget, QListWidget {{
    background: transparent;
    color: #d6d8dc;
    border: none;
    outline: none;
    padding: 4px;
}}
QTreeWidget::item, QListWidget::item {{
    padding: 5px 6px;
    border-radius: 4px;
}}
QTreeWidget::item:hover, QListWidget::item:hover {{
    background: rgba(42, 45, 51, 170);
}}
QTreeWidget::item:selected, QListWidget::item:selected {{
    background: rgba(55, 65, 94, 200);
    color: #e8ecf4;
}}
QPlainTextEdit {{
    border: none;
    selection-background-color: #37415e;
    selection-color: #ffffff;
}}
QPlainTextEdit:focus {{
    border: none;
}}
QLineEdit, QComboBox, QSpinBox {{
    background: rgba(38, 40, 45, 190);
    color: #d6d8dc;
    border: 1px solid rgba(58, 61, 66, 180);
    border-radius: 5px;
    padding: 5px 8px;
    selection-background-color: #37415e;
}}
QLineEdit:focus, QComboBox:focus {{
    border-color: #7aa2f7;
}}
QPushButton {{
    background: rgba(43, 45, 49, 190);
    color: #d6d8dc;
    border: 1px solid rgba(58, 61, 66, 180);
    border-radius: 5px;
    padding: 5px 14px;
}}
QPushButton:hover {{
    background: rgba(51, 54, 60, 210);
    border-color: #7aa2f7;
}}
QPushButton:pressed {{
    background: #37415e;
}}
QPushButton:disabled {{
    color: #5c6068;
}}
QPushButton#pomoBtn {{
    padding: 3px 9px;
    font-size: 12px;
    border-radius: 4px;
}}
QPushButton#primary {{
    background: #3d59a1;
    border-color: #3d59a1;
    color: #ffffff;
}}
QPushButton#primary:hover {{
    background: #4a69bd;
}}
QStatusBar {{
    background: rgba(23, 25, 29, 200);
    color: #8b9199;
    border-top: 1px solid rgba(60, 63, 68, 160);
}}
QStatusBar QLabel {{
    color: #8b9199;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: rgba(58, 61, 66, 180);
    border-radius: 5px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba(74, 78, 85, 200);
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
}}
QScrollBar::handle:horizontal {{
    background: rgba(58, 61, 66, 180);
    border-radius: 5px;
    min-width: 30px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}
QTabWidget::pane {{
    border: 1px solid rgba(58, 61, 66, 160);
    background: rgba(20, 22, 26, 140);
}}
QTabBar::tab {{
    background: rgba(38, 40, 45, 170);
    color: #8b9199;
    padding: 7px 16px;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    margin-right: 2px;
}}
QTabBar::tab:selected {{
    background: rgba(55, 65, 94, 200);
    color: #e8ecf4;
}}
QTabBar::tab:hover:!selected {{
    background: rgba(47, 51, 57, 190);
}}
QLabel#hint {{
    color: #8b9199;
    font-size: 12px;
}}
QLabel#title {{
    font-size: 15px;
    font-weight: bold;
    color: #e8ecf4;
}}
QFrame#card {{
    background: rgba(38, 40, 45, 170);
    border: 1px solid rgba(58, 61, 66, 160);
    border-radius: 8px;
}}
QFrame#card:hover {{
    border-color: #7aa2f7;
    background: rgba(42, 46, 53, 190);
}}
QLabel#cardTitle {{
    font-weight: bold;
    color: #e8ecf4;
    font-size: 13px;
}}
QLabel#cardSummary {{
    color: #8b9199;
    font-size: 12px;
}}
QLabel#cardCount {{
    color: #5c6068;
    font-size: 11px;
}}
QLabel#clock {{
    color: #8b9199;
    font-size: 12px;
    padding-right: 8px;
}}
QLabel#pomodoro {{
    color: #d6d8dc;
    font-size: 13px;
    padding: 2px 6px;
    border: 1px solid rgba(58, 61, 66, 180);
    border-radius: 5px;
    background: rgba(38, 40, 45, 190);
}}
QToolTip {{
    background: rgba(47, 51, 57, 240);
    color: #d6d8dc;
    border: 1px solid rgba(58, 61, 66, 200);
}}
QMessageBox, QInputDialog {{
    background: rgba(23, 25, 29, 235);
}}
"""
