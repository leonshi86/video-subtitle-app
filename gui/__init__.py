"""
gui/__init__.py
────────────────────────────────────────────────────────────────────────────
GUI 模块包 - 导出所有子模块
────────────────────────────────────────────────────────────────────────────
拆分后结构:
  • styles              → Qt StyleSheet 定义（浅色科技主题）
  • base_window         → BaseWindow 基础窗口类（标题栏、无边框、拖拽）
  • player_controller   → PlayerController VLC 播放器控制
  • download_controller → DownloadController 下载任务管理
  • transcribe_controller→ TranscribeController 转写任务管理
  • history_manager     → HistoryManager 历史记录管理
  • subtitle_manager    → SubtitleManager 字幕显示与同步
  • main_window         → MainWindow 主窗口（整合各模块）
"""

from .styles import (
    MAIN_WINDOW_STYLE,
    TITLE_BAR_MIN_BUTTON, TITLE_BAR_MAX_BUTTON, TITLE_BAR_CLOSE_BUTTON,
    PRIMARY_BUTTON, PLAY_BUTTON, EXPORT_BUTTON,
    HISTORY_LIST, CLEAR_HISTORY_BUTTON, SUBTITLE_LIST, SUBTITLE_PANEL,
    VIDEO_CONTAINER, CONTROL_BAR, LOADING_LABEL,
)

from .base_window import BaseWindow
from .player_controller import PlayerController
from .download_controller import DownloadController
from .transcribe_controller import TranscribeController
from .history_manager import HistoryManager
from .subtitle_manager import SubtitleManager
from .main_window import MainWindow

__all__ = [
    "BaseWindow",
    "PlayerController",
    "DownloadController",
    "TranscribeController",
    "HistoryManager",
    "SubtitleManager",
    "MainWindow",
    # Styles
    "MAIN_WINDOW_STYLE",
    "PRIMARY_BUTTON",
    "PLAY_BUTTON",
    "EXPORT_BUTTON",
]
