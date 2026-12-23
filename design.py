from functools import lru_cache
from PySide6.QtCore import Qt, QByteArray, QSize
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QPushButton, QLabel, QFrame, QHBoxLayout, QVBoxLayout

BLUE = "#4c59db"
INK = "#202944"
GRAY = "#64718a"

LOGO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
<defs><linearGradient id="bg" x2="1" y2="1">
<stop stop-color="#6878ff"/><stop offset="1" stop-color="#4145ca"/>
</linearGradient></defs>
<rect width="48" height="48" rx="13" fill="url(#bg)"/>
<g transform="rotate(-12 24 24)" fill="white">
<rect x="10.5" y="10.5" width="27" height="27" rx="7" stroke="white" stroke-width="2.5" fill="none"/>
<circle cx="17.6" cy="17.6" r="2.35"/><circle cx="30.4" cy="17.6" r="2.35"/>
<circle cx="24" cy="24" r="2.35"/><circle cx="17.6" cy="30.4" r="2.35"/>
<circle cx="30.4" cy="30.4" r="2.35"/></g></svg>"""

PATHS = {
    "copy": '<rect x="8" y="8" width="13" height="13" rx="2.5"/><path d="M15 5V4a1 1 0 0 0-1-1H5a2 2 0 0 0-2 2v9a1 1 0 0 0 1 1h1"/>',
    "excel": '<path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M13 2v7h7M9 12l6 7m0-7-6 7"/>',
    "sliders": '<path d="M3 7h4m5 0h9M3 17h9m5 0h4"/><circle cx="9.5" cy="7" r="2.5"/><circle cx="14.5" cy="17" r="2.5"/>',
    "table": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 14.5h18M9 9v11m6-11v11"/>',
    "reset": '<path d="M3 5v5h5M3.5 10a8.5 8.5 0 1 1 2 8"/>',
    "shuffle": '<path d="M3 6h2c6 0 7 12 13 12h3l-3-3m3 3-3 3M3 18h2q2.5 0 4.5-3M14 9q2-3 4-3h3l-3-3m3 3-3 3"/>',
    "minus": '<path d="M5 12h14"/>', "plus": '<path d="M5 12h14m-7-7v14"/>',
    "prev": '<path d="M15 6l-6 6 6 6"/>', "next": '<path d="M9 6l6 6-6 6"/>',
    "down": '<path d="M6 9l6 6 6-6"/>',
    "folder": '<path d="M3 19V5a2 2 0 0 1 2-2h5l3 4h6a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.3"/>',
}


def draw_svg(svg, size):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    return pm


@lru_cache(None)
def icon(name, color=GRAY):
    svg = LOGO if name == "logo" else (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" stroke="{color}" '
        f'fill="none" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
        + PATHS[name] + '</svg>')
    return QIcon(draw_svg(svg, 192 if name == "logo" else 64))


def label(text="", kind=""):
    widget = QLabel(text)
    widget.setObjectName(kind)
    widget.setTextFormat(Qt.PlainText)
    return widget


def glyph(name, color=BLUE, size=20):
    w = label()
    w.setPixmap(icon(name, color).pixmap(QSize(size, size)))
    w.setFixedSize(size, size)
    return w


def button(text, symbol=None, kind="outline", color=INK, height=38):
    btn = QPushButton(text)
    btn.setObjectName(kind)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setFixedHeight(height)
    if symbol:
        btn.setIcon(icon(symbol, color))
        btn.setIconSize(QSize(18, 18))
    return btn


def layout(parent=None, vertical=False, margins=(0, 0, 0, 0), space=8):
    box = (QVBoxLayout if vertical else QHBoxLayout)(parent)
    box.setContentsMargins(*margins)
    box.setSpacing(space)
    return box


def frame(name):
    box = QFrame()
    box.setObjectName(name)
    return box


STYLE = """
* {font-family: 'Microsoft YaHei UI', 'Microsoft YaHei', 'Segoe UI', sans-serif;
   font-size:14px; color:#202944;}
QMainWindow, #body {background:#f4f6fb;}
#header {background:white; border-bottom:1px solid #e2e6ef;}
#panel {background:white; border:1px solid #e0e5ee; border-radius:14px;}
#rule {background:#ebedf4; border:0;}
#title {font-weight:700;font-size:21px;letter-spacing:1px;}
#heading {font-weight:700;font-size:16px;}
#field {font-weight:500; color:#43506a; font-size:13px;}
#hint {color:#75819b;font-size:12px;}
#badge {background:#eef1ff;color:#4b56c9;font-size:12px;border-radius:6px;padding:4px 9px;font-weight:500;}
#count {color:#4854d4;font-weight:700;font-size:17px;}
#status {font-size:13px;color:#56637b;}
QPushButton {border:1px solid #d9dfeb;border-radius:8px;background:white;
    font-weight:500;color:#364158;padding:0 15px;}
QPushButton:hover {background:#f5f7ff; border-color:#adb6ef;}
QPushButton:pressed {background:#e7ebff;}
QPushButton:focus {border-color:#747fe0;}
QPushButton#primary, QPushButton#export {border:none;color:white;font-weight:600;}
QPushButton#primary {background:#4b58d9; font-size:15px; border-radius:9px;}
QPushButton#primary:hover {background:#414cc6;}
QPushButton#primary:pressed {background:#343eb3;}
QPushButton#export {background:#12805d;padding:0 19px;}
QPushButton#export:hover {background:#0b704f;}
QPushButton#export:pressed {background:#086245;}
QPushButton#flat, QPushButton#link {background:transparent;border:0;padding:0 4px;color:#636f89;font-size:13px;}
QPushButton#link {color:#4854d4;}
QPushButton#link:hover, QPushButton#flat:hover {color:#4854d4;background:#f0f3ff;}
QPushButton#step, QPushButton#nav {padding:0 4px;border-radius:7px;}
QPushButton:disabled, QPushButton#export:disabled, QPushButton#primary:disabled {
    background:#f1f3f9;color:#9da7ba;border-color:#e6eaf4;}
QLineEdit, QComboBox {background:white;border:1px solid #d8deea;
    border-radius:8px;padding:0 11px;selection-background-color:#5460dc;}
QLineEdit {font-family:'Segoe UI';font-size:16px;font-weight:500;}
QLineEdit:hover, QComboBox:hover {border-color:#aab4cf;}
QLineEdit:focus, QComboBox:focus {border-color:#5262dd;background:#fafbff;}
QLineEdit:disabled, QComboBox:disabled {background:#f7f8fc;color:#8790a4;}
QComboBox {padding-right:28px;font-size:13px;}
QComboBox::drop-down {border:none;width:26px;}
QComboBox::down-arrow {image:none;}
QComboBox QAbstractItemView {background:white;border:1px solid #dce1ed;padding:4px;
    selection-background-color:#e8ecff;selection-color:#3441ba;outline:0;}
QComboBox QAbstractItemView::item {min-height:30px;padding:0 8px;}
QTableView {background:white; alternate-background-color:#fafbfe; border:0;
    gridline-color:#ebedf5;selection-background-color:#e0e6ff;selection-color:#3946bd;
    font-family:'Segoe UI'; font-size:15px;outline:0;}
QHeaderView {background:#f3f5fa;border:0;}
QHeaderView::section, QTableCornerButton::section {background:#f2f5fb;color:#65718e;
    border:0;border-right:1px solid #e5e9f2;border-bottom:1px solid #e5e9f2;
    font-family:'Segoe UI';font-size:13px;font-weight:600;}
QScrollBar:vertical {width:11px;background:#f8f9fc;}
QScrollBar:horizontal {height:11px;background:#f8f9fc;}
QScrollBar::handle {background:#cbd2e2;border-radius:4px;min-height:28px;min-width:28px;margin:2px;}
QScrollBar::handle:hover {background:#abb5cc;}
QScrollBar::add-line, QScrollBar::sub-line {height:0;width:0;}
QScrollBar::add-page, QScrollBar::sub-page {background:none;}
QProgressBar {background:#eef1f8;border:none;border-radius:3px;}
QProgressBar::chunk {background:#5361de;border-radius:3px;}
QToolTip {background:#202944;color:white;border:0;padding:6px;}
"""
