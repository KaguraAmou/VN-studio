"""生成 VNStudio 程序图标(256x256 .ico)。运行: python generate_icon.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication([])   # 需要 QGuiApplication 以使用字体

img = QImage(256, 256, QImage.Format.Format_ARGB32)
img.fill(Qt.GlobalColor.transparent)

p = QPainter(img)
p.setRenderHint(QPainter.RenderHint.Antialiasing)

# 深蓝圆角背景
p.setPen(Qt.PenStyle.NoPen)
p.setBrush(QColor("#3d59a1"))
p.drawRoundedRect(QRectF(10, 10, 236, 236), 52, 52)

# 顶部装饰条(对话气泡感)
p.setBrush(QColor("#7aa2f7"))
p.drawRoundedRect(QRectF(36, 36, 184, 26), 13, 13)

# "VN" 字样
p.setPen(QColor("#ffffff"))
f = QFont("微软雅黑", 96, QFont.Weight.Bold)
p.setFont(f)
p.drawText(QRectF(0, 76, 256, 130), Qt.AlignmentFlag.AlignCenter, "VN")

p.end()

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vnstudio.ico")
ok = img.save(out)                      # Qt 内置 ICO 写插件
print("ICON SAVED:", out, ok) if ok else print("ICON FAILED")
