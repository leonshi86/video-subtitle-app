"""
gui/styles.py
────────────────────────────────────────────────────────────────────────────
Qt StyleSheet 定义 - 浅蓝科技风格主题
────────────────────────────────────────────────────────────────────────────
"""

# ── 全局主窗口样式 ──────────────────────────────────────────────────────
MAIN_WINDOW_STYLE = """
    QMainWindow, QWidget {
        background-color: #FFFFFF;
        color: #1E3A5F;
        font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    }
    QLabel {
        color: #1E3A5F;
        background: transparent;
    }
    QLineEdit {
        background-color: #FFFFFF;
        border: 1px solid #BBDEFB;
        border-radius: 6px;
        padding: 0 12px;
        color: #1E3A5F;
        font-size: 13px;
    }
    QLineEdit:focus {
        border-color: #0078D4;
    }
    QLineEdit::placeholder {
        color: #5D7A9C;
    }
    QComboBox {
        background-color: #FFFFFF;
        border: 1px solid #BBDEFB;
        border-radius: 6px;
        padding: 0 10px 0 10px;
        color: #1E3A5F;
        font-size: 13px;
        min-width: 80px;
    }
    QComboBox:hover {
        border-color: #484F58;
    }
    QComboBox::drop-down {
        border: none;
        width: 20px;
    }
    QComboBox::down-arrow {
        image: none;
        border-left: 5px solid transparent;
        border-right: 5px solid transparent;
        border-top: 6px solid #8B949E;
        margin-right: 8px;
    }
    QComboBox QAbstractItemView {
        background-color: #FFFFFF;
        border: 1px solid #BBDEFB;
        selection-background-color: #0078D4;
        color: #1E3A5F;
    }
    QPushButton {
        background-color: #FFFFFF;
        border: 1px solid #BBDEFB;
        border-radius: 6px;
        padding: 6px 16px;
        color: #1E3A5F;
        font-size: 13px;
        font-weight: 500;
    }
    QPushButton:hover {
        background-color: #BBDEFB;
        border-color: #484F58;
    }
    QPushButton:pressed {
        background-color: #FFFFFF;
    }
    QPushButton:disabled {
        background-color: #FFFFFF;
        color: #484F58;
        border-color: #FFFFFF;
    }
    QProgressBar {
        background-color: #FFFFFF;
        border: 1px solid #BBDEFB;
        border-radius: 4px;
        height: 8px;
        text-align: center;
    }
    QProgressBar::chunk {
        background-color: #0078D4;
        border-radius: 3px;
    }
    QSlider::groove:horizontal {
        height: 4px;
        background: #FFFFFF;
        border-radius: 2px;
    }
    QSlider::handle:horizontal {
        background: #0078D4;
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
    }
    QSlider::sub-page:horizontal {
        background: #0078D4;
        border-radius: 2px;
    }
    QScrollBar:vertical {
        background: #FFFFFF;
        width: 8px;
        border-radius: 4px;
    }
    QScrollBar::handle:vertical {
        background: #BBDEFB;
        min-height: 30px;
        border-radius: 4px;
    }
    QScrollBar::handle:vertical:hover {
        background: #484F58;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        height: 0;
    }
    QSplitter::handle {
        background: #FFFFFF;
    }
"""

# ── 标题栏按钮样式 ──────────────────────────────────────────────────────
TITLE_BAR_MIN_BUTTON = """
    QPushButton { background: transparent; border: none; color: #5D7A9C; font-size: 14px; font-weight: bold; }
    QPushButton:hover { background: #FFFFFF; color: #1E3A5F; }
"""

TITLE_BAR_MAX_BUTTON = """
    QPushButton { background: transparent; border: none; color: #5D7A9C; font-size: 14px; }
    QPushButton:hover { background: #FFFFFF; color: #1E3A5F; }
"""

TITLE_BAR_CLOSE_BUTTON = """
    QPushButton { background: transparent; border: none; color: #5D7A9C; font-size: 14px; }
    QPushButton:hover { background: #DA3633; color: #FFFFFF; }
"""

# ── 主操作按钮（蓝色渐变 + 立体感）─────────────────────────────────────
PRIMARY_BUTTON = """
    QPushButton {
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #3B8FFF, stop:1 #0057D9);
        border: none;
        border-radius: 8px;
        color: #FFFFFF;
        font-size: 14px;
        font-weight: 600;
        padding: 0 20px;
    }
    QPushButton:hover {
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #4A9FFF, stop:1 #106EBE);
    }
    QPushButton:pressed {
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #0047B3, stop:1 #003D99);
        padding-top: 2px;
        padding-bottom: 0px;
    }
    QPushButton:disabled {
        background-color: #D0D7E0;
        color: #8B949E;
    }
"""

# ── 播放/暂停按钮（蓝色渐变 + 立体感，与下载按钮风格统一）─────────────
PLAY_BUTTON = """
    QPushButton {
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #3B8FFF, stop:1 #0057D9);
        border: none;
        border-radius: 8px;
        color: #FFFFFF;
        font-size: 14px;
        font-weight: 600;
        padding: 0 16px;
    }
    QPushButton:hover {
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #4A9FFF, stop:1 #106EBE);
    }
    QPushButton:pressed {
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #0047B3, stop:1 #003D99);
        padding-top: 2px;
        padding-bottom: 0px;
    }
    QPushButton:disabled {
        background-color: #D0D7E0;
        color: #8B949E;
    }
"""

# ── 停止按钮（灰色立体感，与播放按钮风格统一）──────────────────────────
STOP_BUTTON = """
    QPushButton {
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #8B949E, stop:1 #5C6370);
        border: none;
        border-radius: 8px;
        color: #FFFFFF;
        font-size: 14px;
        font-weight: 600;
        padding: 0 16px;
    }
    QPushButton:hover {
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #9BA3AF, stop:1 #6C7280);
    }
    QPushButton:pressed {
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #5C6370, stop:1 #484F58);
        padding-top: 2px;
        padding-bottom: 0px;
    }
    QPushButton:disabled {
        background-color: #D0D7E0;
        color: #8B949E;
    }
"""

# ── 导出按钮（绿色）─────────────────────────────────────────────────────
EXPORT_BUTTON = """
    QPushButton {
        background-color: #4CAF50;
        border: none;
        border-radius: 6px;
        color: #FFFFFF;
        font-size: 12px;
        font-weight: 600;
        padding: 0 16px;
    }
    QPushButton:hover { background-color: #2EA043; }
    QPushButton:disabled {
        background-color: #FFFFFF;
        color: #484F58;
    }
"""

# ── 历史列表样式 ────────────────────────────────────────────────────────
HISTORY_LIST = """
    QListWidget {
        background-color: #FFFFFF;
        border: 1px solid #FFFFFF;
        border-radius: 6px;
        font-size: 12px;
        outline: none;
    }
    QListWidget::item {
        color: #5D7A9C;
        padding: 10px 10px;
        border-bottom: 1px solid #FFFFFF;
    }
    QListWidget::item:selected {
        background-color: #FFFFFF;
        color: #1E3A5F;
    }
    QListWidget::item:hover {
        background-color: #FFFFFF;
    }
"""

# ── 历史记录导航按钮（上一个 / 下一个）────────────────────────────────
HISTORY_NAV_BUTTON = """
    QPushButton {
        background-color: transparent;
        border: 1px solid #BBDEFB;
        border-radius: 6px;
        color: #5D7A9C;
        font-size: 12px;
        padding: 0 12px;
    }
    QPushButton:hover {
        background-color: #EEF3FF;
        border-color: #165DFF;
        color: #165DFF;
    }
    QPushButton:disabled {
        background-color: #FFFFFF;
        color: #C0D0E0;
        border-color: #FFFFFF;
    }
"""

# ── 清空历史按钮 ────────────────────────────────────────────────────────
CLEAR_HISTORY_BUTTON = """
    QPushButton {
        background-color: transparent;
        border: 1px solid #BBDEFB;
        border-radius: 6px;
        color: #5D7A9C;
        font-size: 12px;
    }
    QPushButton:hover {
        background-color: #DA3633;
        border-color: #DA3633;
        color: #FFFFFF;
    }
"""

# ═══════════════════════════════════════════════════════════════════════
# 现代宽型滚动条（统一风格，适用于字幕列表、历史列表、所有 QListWidget）
# ═══════════════════════════════════════════════════════════════════════
MODERN_SCROLLBAR = """
    QScrollBar:vertical {
        background: transparent;
        width: 10px;
        margin: 4px 2px 4px 2px;
        border-radius: 5px;
    }
    QScrollBar::handle:vertical {
        background: #C5D5EC;
        border-radius: 5px;
        min-height: 50px;
    }
    QScrollBar::handle:vertical:hover {
        background: #4A90E2;
    }
    QScrollBar::handle:vertical:pressed {
        background: #165DFF;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        height: 0px;
    }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
        background: transparent;
    }
    QScrollBar:horizontal {
        background: transparent;
        height: 10px;
        margin: 2px 4px 2px 4px;
        border-radius: 5px;
    }
    QScrollBar::handle:horizontal {
        background: #C5D5EC;
        border-radius: 5px;
        min-width: 50px;
    }
    QScrollBar::handle:horizontal:hover {
        background: #4A90E2;
    }
    QScrollBar::handle:horizontal:pressed {
        background: #165DFF;
    }
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
        background: transparent;
    }
"""

# ── 字幕列表样式 ────────────────────────────────────────────────────────
SUBTITLE_LIST = """
    QListWidget {
        background: transparent;
        border: none;
        border-radius: 8px;
        padding: 0px;
        outline: none;
    }
    QListWidget::item {
        color: #1E3A5F;
        padding: 0px 4px;
        margin: 0px;
        border-radius: 0px;
    }
    QListWidget::item:selected {
        background: transparent;
        color: #1E3A5F;
        border-left: none;
    }
    QListWidget::item:hover:!selected {
        background: transparent;
        color: #1E3A5F;
    }
    QListWidget::item:active { background: transparent; }
"""

# ── 字幕面板样式 ────────────────────────────────────────────────────────
SUBTITLE_PANEL = """
    background-color: transparent;
    border: 1px solid #D8E4F5;
    border-top-left-radius: 0px;
    border-top-right-radius: 10px;
    border-bottom-left-radius: 0px;
    border-bottom-right-radius: 10px;
"""

# ── 视频容器样式 ────────────────────────────────────────────────────────
VIDEO_CONTAINER = """
    background-color: #000000;
    border-top-left-radius: 8px;
    border-top-right-radius: 0px;
    border-bottom-left-radius: 0px;
    border-bottom-right-radius: 0px;
"""

# ── 播放控制栏样式 ──────────────────────────────────────────────────────
CONTROL_BAR = """
    background-color: #FFFFFF;
    border-top: 1px solid #FFFFFF;
"""

# ── 加载提示样式 ────────────────────────────────────────────────────────
LOADING_LABEL = """
    QLabel {
        background-color: transparent;
        color: #0078D4;
        font-size: 14px;
        font-weight: bold;
    }
"""