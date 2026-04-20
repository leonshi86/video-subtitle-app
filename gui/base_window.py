"""
gui/base_window.py
────────────────────────────────────────────────────────────────────────────
基础窗口类 - 标题栏 UI、无边框窗口、拖拽移动、最大化切换、窗口状态保存/恢复
────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import logging
from PySide6.QtCore import Qt, QSize, QSettings, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
)

logger = logging.getLogger("BaseWindow")


class BaseWindow(QMainWindow):
    """
    基础窗口类，提供：
    - 自定义标题栏
    - 无边框窗口 + 可拖拽
    - 最小化/最大化/关闭按钮
    - 窗口状态持久化
    """

    # ── 初始化 ────────────────────────────────────────────────────────────
    def __init__(self, title: str = "视频字幕工具", version: str = "1.0.0", parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{title} v{version}")
        self._settings = QSettings("VideoSubtitleApp", "MainWindow")
        self._restore_window_state()

        # 拖拽相关
        self._drag_pos = None
        # 是否最大化中（用于判断是否需要恢复大小）
        self._was_maximized_before_close = False

    # ── 设置 ────────────────────────────────────────────────────────────
    def setup_base(
        self,
        min_size: tuple[int, int] = (1100, 750),
        default_size: tuple[int, int] = (1280, 820),
        font_name: str = "Microsoft YaHei",
        font_size: int = 13,
    ) -> None:
        """设置基础属性"""
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setMinimumSize(*min_size)
        self.resize(*default_size)

        # 设置字体
        font = QFont(font_name, font_size)
        self.setFont(font)

    # ── 标题栏 ────────────────────────────────────────────────────────────
    def create_title_bar(self, title: str, height: int = 40) -> QWidget:
        """创建自定义标题栏 Widget"""
        title_bar = QWidget()
        title_bar.setFixedHeight(height)
        title_bar.setStyleSheet("background-color: #FFFFFF; border-bottom: 1px solid #E8F0FE;")
        
        layout = QHBoxLayout(title_bar)
        layout.setContentsMargins(12, 0, 8, 0)

        # 标题文字
        title_label = QLabel(title)
        title_label.setFont(QFont("Microsoft YaHei", 11, QFont.Weight.Bold))
        title_label.setStyleSheet("color: #1E3A5F; background: transparent;")
        layout.addWidget(title_label)
        layout.addStretch()

        # 最小化按钮
        btn_min = QPushButton("─")
        btn_min.setFixedSize(46, height)
        btn_min.setStyleSheet("""
            QPushButton { background: transparent; border: none; color: #5D7A9C; font-size: 14px; font-weight: bold; }
            QPushButton:hover { background: #E8F0FE; color: #1E3A5F; }
        """)
        btn_min.clicked.connect(self.showMinimized)
        layout.addWidget(btn_min)

        # 最大化/还原按钮
        self._btn_max = QPushButton("□")
        self._btn_max.setFixedSize(46, height)
        self._btn_max.setStyleSheet("""
            QPushButton { background: transparent; border: none; color: #5D7A9C; font-size: 14px; }
            QPushButton:hover { background: #E8F0FE; color: #1E3A5F; }
        """)
        self._btn_max.clicked.connect(self._toggle_maximize)
        layout.addWidget(self._btn_max)

        # 关闭按钮
        btn_close = QPushButton("✕")
        btn_close.setFixedSize(46, height)
        btn_close.setStyleSheet("""
            QPushButton { background: transparent; border: none; color: #5D7A9C; font-size: 14px; }
            QPushButton:hover { background: #DA3633; color: #FFFFFF; }
        """)
        btn_close.clicked.connect(self.close)
        layout.addWidget(btn_close)

        return title_bar

    # ── 鼠标事件（拖拽窗口） ────────────────────────────────────────────────────
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if hasattr(self, '_drag_pos') and self._drag_pos:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    # ── 最大化切换 ────────────────────────────────────────────────────────────
    def _toggle_maximize(self) -> None:
        """切换窗口最大化/还原"""
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    # ── 窗口状态持久化 ────────────────────────────────────────────────────────────
    def _restore_window_state(self) -> None:
        """从 QSettings 还原窗口状态（延迟到事件循环空闲时执行，确保窗口已显示）"""
        def _do_restore():
            geo = self._settings.value("geometry")
            if geo:
                self.restoreGeometry(geo)
            state = self._settings.value("windowState")
            if state:
                # restoreState() 直接接受 QByteArray（saveState() 的返回值类型）
                # 内部已编码了 Maximized/FullScreen 等 WindowState，无需手动判断
                self.restoreState(state)  # type: ignore
        # 必须等窗口显示后才能 restoreGeometry，否则几何信息不生效
        QTimer.singleShot(0, _do_restore)

    def save_window_state(self) -> None:
        """保存窗口状态到 QSettings"""
        self._settings.setValue("geometry", self.saveGeometry())
        self._settings.setValue("windowState", self.saveState())

    def closeEvent(self, event) -> None:
        """窗口关闭时保存状态"""
        self.save_window_state()
        super().closeEvent(event)

    # ── 加载提示动画 ────────────────────────────────────────────────────────────
    def show_loading(self, label: QLabel) -> None:
        """显示加载提示（带动态点动画）"""
        label.setVisible(True)
        self._loading_dots = 0
        if not hasattr(self, '_loading_timer'):
            from PySide6.QtCore import QTimer
            self._loading_timer = QTimer(self)
            self._loading_timer.timeout.connect(lambda: self._update_loading(label))
        self._loading_timer.start(400)

    def hide_loading(self, label: QLabel) -> None:
        """隐藏加载提示"""
        if hasattr(self, '_loading_timer'):
            self._loading_timer.stop()
        label.setVisible(False)

    def _update_loading(self, label: QLabel) -> None:
        """更新加载提示的动态点点"""
        self._loading_dots = (self._loading_dots + 1) % 4
        dots = "." * self._loading_dots
        current_text = label.text()
        prefix = current_text.replace(dots, "")
        label.setText(f"{prefix}{dots}")
