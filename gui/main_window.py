"""
gui/main_window.py
────────────────────────────────────────────────────────────────────────────
主窗口 - 整合各功能模块：下载、转写、播放、字幕同步、历史记录、导出
────────────────────────────────────────────────────────────────────────────
架构说明:
  • BaseWindow          → 基础窗口（标题栏、无边框、拖拽）
  • PlayerController    → VLC 播放器控制
  • DownloadController  → 后台下载任务
  • TranscribeController→ 后台转写任务
  • HistoryManager      → 历史记录管理
  • SubtitleManager     → 字幕显示与高亮同步
  • Styles              → StyleSheet 定义
────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import os
import sys
import re
import logging
from pathlib import Path
from typing import Optional, List

# ── 确保项目根目录在 sys.path 中 ────────────────────────────────────────
PROJECT_ROOT = Path(__file__).parent.parent.resolve()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtCore import (
    Qt, QThread, QTimer, QUrl, Signal, Slot, QSize,
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QProgressBar, QComboBox,
    QFileDialog, QMessageBox, QSplitter, QFrame, QListWidget,
    QListWidgetItem, QAbstractItemView, QSlider, QSizePolicy,
)
from PySide6.QtGui import QColor, QFont

# ── 导入拆分后的模块 ──────────────────────────────────────────────────
from .styles import (
    MAIN_WINDOW_STYLE,
    TITLE_BAR_MIN_BUTTON, TITLE_BAR_MAX_BUTTON, TITLE_BAR_CLOSE_BUTTON,
    PRIMARY_BUTTON, PLAY_BUTTON, STOP_BUTTON, EXPORT_BUTTON,
    HISTORY_LIST, HISTORY_NAV_BUTTON, CLEAR_HISTORY_BUTTON, SUBTITLE_LIST, SUBTITLE_PANEL,
    VIDEO_CONTAINER, CONTROL_BAR, LOADING_LABEL, MODERN_SCROLLBAR,
)
from .base_window import BaseWindow
from .player_controller import PlayerController
from .download_controller import DownloadController
from .transcribe_controller import TranscribeController
from .history_manager import HistoryManager
from .subtitle_manager import SubtitleManager
from .dict_panel import DictPanel

# ── 导入核心模块 ──────────────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent.parent))
from core import DownloaderWorker, DownloadResult, preload_model
from core.transcriber import SubtitleEntry

logger = logging.getLogger("MainWindow")


class MainWindow(BaseWindow):
    """
    主窗口，整合以下模块：
    • 自定义标题栏
    • URL 输入与下载控制
    • VLC 视频播放器（内嵌）
    • 字幕列表显示 + 实时输出
    • 历史录列表
    • 导出 SRT / TXT
    """

    # ── 初始化 ────────────────────────────────────────────────────────────
    def __init__(self):
        super().__init__("视频字幕工具", "1.0.0")

        # ── 还原窗口状态 ──────────────────────────────────────────────
        self._restore_window_state()

        # ── 功能模块实例化 ──────────────────────────────────────────────
        self._player = PlayerController(self)
        self._downloader = DownloadController(
            download_dir=self._get_download_dir(),
            ffmpeg_path=self._get_ffmpeg_path(),
            parent=self,
        )
        self._transcriber = TranscribeController(model_size="base", language=None, parent=self)
        self._history = HistoryManager(
            history_file=str(Path(__file__).parent.parent / "history.json"),
            download_dir=self._get_download_dir(),
            parent=self,
        )
        self._subtitles = SubtitleManager(self)
        self._dict_panel = DictPanel(self)
        self._dict_panel.set_app_root(str(PROJECT_ROOT))

        # ── 其他状态变量 ──────────────────────────────────────────────
        self._drag_pos = None
        self._current_video_path: Optional[str] = None
        self._current_history_index: int = -1  # 历史记录导航索引
        self._download_title: Optional[str] = None
        self._download_duration: Optional[float] = None
        self._pending_video_path: Optional[str] = None
        self._stream_fallback_used: bool = False
        self._pending_transcribe_audio: bool = False  # 标记是否正在为流媒体转写下载音频
        self._stream_source_url: Optional[str] = None
        self._auto_play_pending: bool = False
        self._auto_play_after_download: bool = False

        # ── 基础设置 ────────────────────────────────────────────────────
        self.setup_base(min_size=(1100, 750), default_size=(1280, 820))
        self.setStyleSheet(MAIN_WINDOW_STYLE)

        # ── 构建 UI ──────────────────────────────────────────────────────
        self._setup_ui()

        # ── 绑定信号 ──────────────────────────────────────────────────────
        self._connect_signals()

        # ── 绑定模块 UI ────────────────────────────────────────────────
        self._player.set_video_widget(self.video_widget)
        self._history.set_list_widget(self.history_list)
        self._subtitles.set_list_widget(self.subtitle_display)

        # 字幕单词点击 → 词典查询
        self._subtitles.word_clicked.connect(self._dict_panel.lookup_raw)

        # ── 加载词典（自动找 data/ 下最大的 JSON 文件）──────────────
        dict_path = None
        data_dir = PROJECT_ROOT / "data"
        if data_dir.is_dir():
            candidates = {}
            for f in data_dir.iterdir():
                if f.suffix == ".json" and f.stat().st_size > 1000:
                    candidates[f.name] = f.stat().st_size
            if candidates:
                best = max(candidates, key=lambda n: candidates[n])
                dict_path = str(data_dir / best)
                logger.info(f"自动选择词典: {best} ({candidates[best]:,} 字节)")

        from core.dict_data import load_dict
        count = load_dict(dict_path) if dict_path else 0
        if count > 0:
            logger.info(f"词典加载完成：{count} 词条")
        else:
            logger.warning(f"词典加载失败或文件不存在：{dict_path}")

        # ── 加载历史 ────────────────────────────────────────────────────
        self._history.load()
        self._history.item_selected.connect(self._on_history_item_selected)
        self._history.play_requested.connect(self._on_history_play_requested)
        self._history.stop_requested.connect(self._on_history_stop_requested)
        self._history.delete_requested.connect(self._on_history_delete_requested)

        # 历史列表选中变化 → 更新导航按钮状态
        self.history_list.itemSelectionChanged.connect(self._on_history_selection_changed)

        logger.info("主窗口初始化完成")

    # ── UI 布局 ────────────────────────────────────────────────────────────
    def _setup_ui(self) -> None:
        """构建主界面布局"""

        # ── 中央 Widget ───────────────────────────────────────────────
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(0)
        main_layout.setContentsMargins(0, 0, 0, 0)

        # 背景色
        p = self.palette()
        p.setBrush(self.backgroundRole(), QColor(245, 249, 255))
        self.setPalette(p)

        # ═══════════════════════════════════════════════════════════
        # 标题栏
        # ═══════════════════════════════════════════════════════════
        title_bar = self.create_title_bar("视频字幕工具 v1.0")
        main_layout.addWidget(title_bar)

        # ═══════════════════════════════════════════════════════════
        # 下载控制栏
        # ═══════════════════════════════════════════════════════════
        download_bar = self._create_download_bar()
        main_layout.addWidget(download_bar)

        # ═══════════════════════════════════════════════════════════
        # 内容区：左侧历史 + 右侧播放/字幕
        # ═══════════════════════════════════════════════════════════
        content_splitter = QSplitter(Qt.Orientation.Horizontal)
        content_splitter.setStyleSheet(
            "QSplitter::handle { width: 1px; background: #FFFFFF; }"
        )

        # ── 左侧：历史记录 ───────────────────────────────────────────
        history_panel = self._create_history_panel()
        content_splitter.addWidget(history_panel)

        # ── 右侧：视频播放区 + 字幕显示 ─────────────────────────────
        right_panel = self._create_right_panel()
        content_splitter.addWidget(right_panel)

        # ── 右侧第三列：词典查询面板 ────────────────────────────────
        content_splitter.addWidget(self._dict_panel)

        content_splitter.setSizes([220, 780, 260])
        main_layout.addWidget(content_splitter, stretch=1)

        # ═══════════════════════════════════════════════════════════
        # 底部状态栏
        # ═══════════════════════════════════════════════════════════
        status_bar = self._create_status_bar()
        main_layout.addWidget(status_bar)

    def _create_download_bar(self) -> QWidget:
        """创建下载控制栏"""
        bar = QWidget()
        bar.setFixedHeight(68)
        bar.setStyleSheet("background-color: #FFFFFF; border-bottom: 1px solid #E8F0FE;")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(12)

        # URL 输入框
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("粘贴视频链接（Bilibili / YouTube 等）")
        self.url_input.setClearButtonEnabled(True)
        self.url_input.setFixedHeight(32)
        self.url_input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.url_input, stretch=4)

        # 下载类型选择
        self.format_combo = QComboBox()
        self.format_combo.addItems(["视频", "仅音频"])
        self.format_combo.setFixedHeight(32)
        layout.addWidget(self.format_combo)

        # 下载按钮
        self.download_btn = QPushButton("下载")
        self.download_btn.setFixedSize(100, 32)
        self.download_btn.setStyleSheet(PRIMARY_BUTTON)
        layout.addWidget(self.download_btn)

        # 进度条（与按钮同行，视觉上紧凑）
        self.download_progress = QProgressBar()
        self.download_progress.setFixedSize(180, 6)
        self.download_progress.setTextVisible(False)
        layout.addWidget(self.download_progress)

        return bar

    def _create_history_panel(self) -> QWidget:
        """创建历史记录面板"""
        panel = QWidget()
        panel.setStyleSheet("background-color: #FFFFFF;")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header = QLabel("📁 历史记录")
        header.setFont(QFont("Microsoft YaHei", 11, QFont.Weight.Bold))
        header.setStyleSheet("color: #1E3A5F; padding: 4px 0;")
        layout.addWidget(header)

        self.history_list = QListWidget()
        self.history_list.setMinimumWidth(200)
        self.history_list.setMaximumWidth(280)
        self.history_list.setStyleSheet(MODERN_SCROLLBAR + HISTORY_LIST)
        layout.addWidget(self.history_list, stretch=1)

        # 底部按钮行：导航 + 清空
        bottom_row = QWidget()
        bottom_layout = QHBoxLayout(bottom_row)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(6)

        self.history_prev_btn = QPushButton("◀ 上一个")
        self.history_prev_btn.setFixedHeight(32)
        self.history_prev_btn.setEnabled(False)
        self.history_prev_btn.setStyleSheet(HISTORY_NAV_BUTTON)
        self.history_prev_btn.clicked.connect(self._on_history_prev)
        bottom_layout.addWidget(self.history_prev_btn)

        self.history_next_btn = QPushButton("下一个 ▶")
        self.history_next_btn.setFixedHeight(32)
        self.history_next_btn.setEnabled(False)
        self.history_next_btn.setStyleSheet(HISTORY_NAV_BUTTON)
        self.history_next_btn.clicked.connect(self._on_history_next)
        bottom_layout.addWidget(self.history_next_btn)

        clear_btn = QPushButton("清空")
        clear_btn.setFixedHeight(32)
        clear_btn.setStyleSheet(CLEAR_HISTORY_BUTTON)
        clear_btn.clicked.connect(self._history.clear)
        bottom_layout.addWidget(clear_btn)

        layout.addWidget(bottom_row)

        return panel

    def _create_right_panel(self) -> QWidget:
        """创建右侧面板（视频 + 字幕，可拖动分隔线调节大小）"""
        panel = QWidget()
        panel.setStyleSheet("background-color: #FFFFFF;")

        # 垂直 Splitter：上方视频区，下方字幕区，用户可自由拖动分隔线
        self._right_splitter = QSplitter(Qt.Orientation.Vertical)
        self._right_splitter.setStyleSheet(
            "QSplitter::handle { height: 6px; background: qlineargradient("
            "x1:0,y1:0,x2:1,y2:0,stop:0#FFFFFF,stop:0.5:#C8DCF0,stop:1:#FFFFFF); "
            "border-radius: 3px; margin: 0px 4px; }"
            "QSplitter::handle:hover { background: qlineargradient("
            "x1:0,y1:0,x2:1,y2:0,stop:0#FFFFFF,stop:0.5:#165DFF,stop:1:#FFFFFF); }"
        )
        self._right_splitter.setHandleWidth(8)
        self._right_splitter.setChildrenCollapsible(False)

        # ── 上方：视频容器 ─────────────────────────────────────────
        video_container = QWidget()
        video_container.setStyleSheet(VIDEO_CONTAINER)
        video_container.setMinimumHeight(200)
        video_container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding)
        video_layout = QVBoxLayout(video_container)
        video_layout.setContentsMargins(0, 0, 0, 0)
        video_layout.setSpacing(0)

        self.loading_label = QLabel("⏳ 加载中...")
        self.loading_label.setFixedSize(160, 40)
        self.loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.loading_label.setStyleSheet(LOADING_LABEL)
        self.loading_label.setVisible(False)

        self.video_widget = QWidget()
        self.video_widget.setStyleSheet("background-color: #000000;")

        self._video_stack = QWidget()
        self._video_stack.setMinimumHeight(150)
        stack_layout = QVBoxLayout(self._video_stack)
        stack_layout.setContentsMargins(0, 0, 0, 0)
        stack_layout.addWidget(self.video_widget)
        self.loading_label.setParent(self._video_stack)
        self.loading_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.video_widget.raise_()
        video_layout.addWidget(self._video_stack, stretch=1)

        # ── 播放控制栏 ────────────────────────────────────────────────
        control_bar = QWidget()
        control_bar.setStyleSheet(CONTROL_BAR)
        control_layout = QHBoxLayout(control_bar)
        control_layout.setContentsMargins(12, 8, 12, 8)
        control_layout.setSpacing(12)

        self.play_btn = QPushButton("▶ 播放")
        self.play_btn.setFixedSize(90, 32)
        self.play_btn.setEnabled(False)
        self.play_btn.setStyleSheet(PLAY_BUTTON)
        control_layout.addWidget(self.play_btn)

        self.stop_btn = QPushButton("⏹ 停止")
        self.stop_btn.setFixedSize(90, 32)
        self.stop_btn.setEnabled(False)
        self.stop_btn.setStyleSheet(STOP_BUTTON)
        control_layout.addWidget(self.stop_btn)

        self.position_slider = QSlider(Qt.Orientation.Horizontal)
        self.position_slider.setRange(0, 0)
        self.position_slider.setEnabled(False)
        self.position_slider.setFixedHeight(20)
        control_layout.addWidget(self.position_slider, stretch=1)

        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setFixedWidth(110)
        self.time_label.setStyleSheet("color: #5D7A9C; font-size: 12px;")
        control_layout.addWidget(self.time_label)

        video_layout.addWidget(control_bar)

        # ── 下方：字幕显示区 ────────────────────────────────────────
        subtitle_panel = QWidget()
        subtitle_panel.setStyleSheet(SUBTITLE_PANEL)
        sub_layout = QVBoxLayout(subtitle_panel)
        sub_layout.setContentsMargins(12, 10, 12, 10)
        sub_layout.setSpacing(8)

        sub_header = QLabel("语音识别")
        sub_header.setFont(QFont("Microsoft YaHei", 10, QFont.Weight.Bold))
        sub_header.setStyleSheet("color: #1E3A5F;")
        sub_layout.addWidget(sub_header)

        self.subtitle_display = QListWidget()
        self.subtitle_display.setFont(QFont("Microsoft YaHei", 13))
        self.subtitle_display.setStyleSheet(MODERN_SCROLLBAR + SUBTITLE_LIST)
        self.subtitle_display.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        sub_layout.addWidget(self.subtitle_display)

        self.transcribe_progress = QProgressBar()
        self.transcribe_progress.setFormat("转写进度: %p%")
        self.transcribe_progress.setVisible(False)
        self.transcribe_progress.setFixedHeight(6)
        sub_layout.addWidget(self.transcribe_progress)

        # 把两个面板加入 splitter，字幕区默认给更大空间
        self._right_splitter.addWidget(video_container)
        self._right_splitter.addWidget(subtitle_panel)
        self._right_splitter.setSizes([420, 380])  # 字幕初始高度 380px，可拖动

        # 将 splitter 放入面板布局
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(12, 12, 12, 12)
        panel_layout.setSpacing(0)
        panel_layout.addWidget(self._right_splitter)

        return panel

    def _create_status_bar(self) -> QWidget:
        """创建底部状态栏"""
        bar = QWidget()
        bar.setStyleSheet("background-color: #FFFFFF; border-top: 1px solid #FFFFFF;")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(12)

        self.status_label = QLabel("就绪")
        self.status_label.setStyleSheet("color: #5D7A9C; font-size: 12px;")
        layout.addWidget(self.status_label, stretch=1)

        self.export_srt_btn = QPushButton("导出 SRT")
        self.export_srt_btn.setEnabled(False)
        self.export_srt_btn.setFixedHeight(32)
        self.export_srt_btn.setStyleSheet(EXPORT_BUTTON)
        self.export_srt_btn.clicked.connect(self._export_srt)
        layout.addWidget(self.export_srt_btn)

        self.export_txt_btn = QPushButton("导出 TXT")
        self.export_txt_btn.setEnabled(False)
        self.export_txt_btn.setFixedHeight(32)
        self.export_txt_btn.setStyleSheet(EXPORT_BUTTON)
        self.export_txt_btn.clicked.connect(self._export_txt)
        layout.addWidget(self.export_txt_btn)

        return bar

    # ── 信号连接 ────────────────────────────────────────────────────────────
    def _connect_signals(self) -> None:
        """连接所有信号到槽"""

        # UI 控件
        self.download_btn.clicked.connect(self._start_download)
        self.url_input.returnPressed.connect(self._handle_url_submit)
        self.play_btn.clicked.connect(self._toggle_playback)
        self.stop_btn.clicked.connect(self._stop_playback)
        self.position_slider.sliderMoved.connect(self._seek_position)

        # 播放器信号
        self._player.position_changed.connect(self._on_player_position)
        self._player.duration_changed.connect(self._on_player_duration)
        self._player.state_changed.connect(self._on_player_state)
        self._player.media_loaded.connect(self._on_media_loaded)
        self._player.stream_resolved.connect(self._on_stream_resolved)
        self._player.stream_failed.connect(self._on_stream_failed)

        # 下载控制器信号
        self._downloader.progress_updated.connect(self._on_download_progress)
        self._downloader.download_finished.connect(self._on_download_finished)
        self._downloader.download_started.connect(lambda: self.download_btn.setEnabled(False))

        # 转写控制器信号
        self._transcriber.progress_updated.connect(
            lambda p: self.transcribe_progress.setValue(int(p * 100))
        )
        self._transcriber.text_segment.connect(self._on_text_segment)
        self._transcriber.transcribe_done.connect(self._on_transcribe_done)
        self._transcriber.transcribe_error.connect(self._on_transcribe_error)

        # 字幕管理器信号
        self._subtitles.srt_exported.connect(lambda p: self._show_exported("SRT", p))
        self._subtitles.txt_exported.connect(lambda p: self._show_exported("TXT", p))

        # 历史管理器信号（item_selected 已在 __init__ 中连接，此处只需其他信号）
        self._history.history_cleared.connect(lambda: None)

    # ── VLC 播放器初始化 ────────────────────────────────────────────────────
    def showEvent(self, event) -> None:
        """首次显示后绑定 VLC 到 widget"""
        super().showEvent(event)
        self._player.set_video_widget(self.video_widget)
        self._player.bind_to_widget()

    # ── 下载逻辑 ────────────────────────────────────────────────────────────
    def _start_download(self) -> None:
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "提示", "请输入视频链接")
            return
        audio_only = self.format_combo.currentIndex() == 1
        self._start_download_with_url(url, auto_play=False, audio_only=audio_only)

    def _start_download_with_url(self, url: str, auto_play: bool = False, audio_only: bool = False) -> None:
        self._auto_play_after_download = auto_play
        self.download_btn.setEnabled(False)
        self.download_progress.setValue(0)
        self.status_label.setText("正在获取视频信息…")
        self._downloader.start(url, audio_only=audio_only)

    def _handle_url_submit(self) -> None:
        """回车提交：B 站链接走流媒体自动播放，其它平台保持下载逻辑。"""
        url = self.url_input.text().strip()
        if PlayerController.is_bilibili_url(url):
            self._start_stream_play(url)
            return
        self._start_download()

    def _start_stream_play(self, url: str) -> None:
        if not url:
            QMessageBox.warning(self, "提示", "请输入视频链接")
            return
        if self._downloader.is_running():
            self.status_label.setText("⏳ 正在解析流媒体，请稍候…")
            return

        self._stream_source_url = url
        self._stream_fallback_used = False
        self.status_label.setText("正在解析 B 站媒体流…")
        self.download_btn.setEnabled(False)
        self.show_loading(self.loading_label)
        self._player.resolve_stream(url)

    def _on_download_progress(self, progress: float) -> None:
        pct = int(progress * 100)
        self.download_progress.setValue(pct)
        self.status_label.setText(f"正在下载… {pct}%")

    def _on_download_finished(self, data: dict) -> None:
        success = data["success"]
        file_path = data["file_path"]
        
        # ── 修复：检查 file_path 是否为有效路径（不是 "NA" 等无效值）───
        if file_path and isinstance(file_path, str):
            file_path = file_path.strip()
            if file_path.upper() in ("NA", "N/A", "NONE", "NULL", ""):
                file_path = None
        if not file_path:
            file_path = None
        
        # ── 修复 NA 标题问题 ────────────────────────────────
        raw_title = data.get("title")
        if not raw_title or raw_title in ("NA", "", None):
            # 从文件名提取标题（去掉扩展名）
            title = os.path.splitext(os.path.basename(file_path))[0] if file_path else "视频"
        else:
            title = raw_title
        
        duration = data["duration"] or 0
        error = data["error"]
        skipped = data["skipped"]

        self.download_btn.setEnabled(True)

        if not success or not file_path:
            self._auto_play_after_download = False
            self.status_label.setText("下载失败")
            err_msg = error or "未知错误"
            if not file_path:
                err_msg = f"下载成功但未能获取文件路径\n{err_msg}"
            QMessageBox.critical(self, "下载失败", err_msg)
            return

        self._current_video_path = file_path
        self._download_title = title
        self._download_duration = duration

        if skipped:
            self.status_label.setText(f"文件已存在: {title}")
            QMessageBox.information(self, "文件已存在", f"本地已有该视频，已直接加载：\n{file_path}")
        else:
            self.status_label.setText(f"下载完成: {title}（点击播放按钮开始）")

        self.play_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.position_slider.setEnabled(False)

        self._history.add(title=title, file_path=file_path, duration=duration)
        
        # ── 修复：如果是流媒体转写场景，直接用下载的音频文件进行转写 ────
        if self._pending_transcribe_audio:
            self._pending_transcribe_audio = False
            self.status_label.setText(f"音频下载完成，开始转写：" + title)
            self._start_transcribe(file_path)
        else:
            self._add_subtitle_for_file(file_path)

        if self._auto_play_after_download:
            self._auto_play_after_download = False
            self.status_label.setText(f"下载完成，正在自动播放: {title}")
            QTimer.singleShot(100, self._load_and_play)

    def _add_subtitle_for_file(self, file_path: str) -> None:
        """为下载的文件添加字幕（已有 SRT/ASS/SSA 则加载，否则启动转写）
        优先使用同目录的 .m4a 音频文件（避免从 AV1/HEVC 视频重新提取）"""
        base_path = os.path.splitext(os.path.normpath(file_path))[0]
        # 优先检查 .srt（可解析到字幕列表）
        srt_path = base_path + ".srt"
        if os.path.isfile(srt_path):
            if self._subtitles.load_srt(srt_path):
                self.status_label.setText(f"下载完成，已加载已有字幕（{len(self._subtitles.get_entries())} 条）")
                self.export_srt_btn.setEnabled(True)
                self.export_txt_btn.setEnabled(True)
                return
        # 检查 .ass / .ssa（外挂字幕，由 VLC 渲染）
        for ext in (".ass", ".ssa"):
            sub_path = base_path + ext
            if os.path.isfile(sub_path):
                self._load_external_subtitle(sub_path)
                self.status_label.setText(f"下载完成，已加载外挂字幕: {os.path.basename(sub_path)}")
                return
        # 优先用 .m4a 转写（避免 AV1/HEVC 视频解码的 CPU 开销）
        audio_path = base_path + ".m4a"
        if os.path.isfile(audio_path):
            self._start_transcribe(audio_path)
            return
        self._start_transcribe(file_path)

    # ── 流媒体逻辑 ────────────────────────────────────────────────────────────
    def _on_stream_resolved(self, info: dict) -> None:
        self.download_btn.setEnabled(True)
        self.hide_loading(self.loading_label)

        stream_url = info.get("stream_url", "")
        title = info.get("title", "Bilibili 视频")
        duration = float(info.get("duration", 0) or 0)
        http_headers = info.get("http_headers") or {}

        if not stream_url:
            self._on_stream_failed("未获取到可播放流地址")
            return

        self._download_title = title
        self._download_duration = duration
        self._subtitles.clear_entries()
        self.subtitle_display.clear()

        # ── 加载流媒体到 VLC 播放器 ───────────────────────────────────────
        self._player.load_stream(stream_url, http_headers)
        self.play_btn.setEnabled(True)
        self.stop_btn.setEnabled(True)
        self.position_slider.setEnabled(True)
        self.status_label.setText(f"已加载流媒体: {title}，正在自动播放…")

        # ── 内嵌安全: 播放前延迟绑定 widget ───────────────────────────
        self._bind_and_play_now()

        # ── 修复: 流媒体转写必须先下载音频到本地文件 ──────────────────────
        # 转写器无法直接处理网络流地址，需要先下载音频
        # 关键: 不能用 stream_url（临时直链会 403），必须用原始页面 URL
        original_url = self._stream_source_url or self.url_input.text().strip()
        self.status_label.setText(f"正在下载音频用于转写: {title}")
        self._start_download_with_url(
            original_url, 
            auto_play=False, 
            audio_only=True
        )
        # 标记这是为转写而下载的音频
        self._pending_transcribe_audio = True

    def _on_stream_failed(self, error: str) -> None:
        self.download_btn.setEnabled(True)
        self.hide_loading(self.loading_label)
        self.status_label.setText("流媒体解析失败")
        QMessageBox.warning(self, "流媒体解析失败", error)

    # ── 转写逻辑 ────────────────────────────────────────────────────────────
    def _start_transcribe(
        self,
        audio_path: str,
        input_headers: Optional[dict] = None,
        prefer_cpp: bool = False,  # False = faster-whisper（支持 initial_prompt，标点更好）
    ) -> None:
        self.transcribe_progress.setVisible(True)
        self.transcribe_progress.setValue(0)
        self.status_label.setText("正在转写（CPU 模式）…")
        self._subtitles.clear_entries()
        self._transcriber.start(audio_path, input_headers=input_headers, prefer_cpp=prefer_cpp)

    def _on_text_segment(self, text: str, start_sec: float, end_sec: float) -> None:
        """实时追加字幕片段"""
        entry = SubtitleEntry(text=text.strip(), start_sec=start_sec, end_sec=end_sec)
        self._subtitles.add_entry(entry)

    def _on_transcribe_done(self, entries: List[SubtitleEntry]) -> None:
        self.transcribe_progress.setVisible(False)
        self._subtitles.set_entries(entries)
        self._subtitles.expand_entries()
        self.status_label.setText(f"转写完成，共 {len(entries)} 条字幕")

        self.export_srt_btn.setEnabled(True)
        self.export_txt_btn.setEnabled(True)

        if entries and self._current_video_path:
            base = os.path.splitext(os.path.normpath(self._current_video_path))[0]
            srt_path = base + ".srt"
            # 已有字幕文件（用户自己准备好的），不覆盖
            if not os.path.exists(srt_path):
                saved = self._subtitles.auto_save(self._current_video_path)
                if saved:
                    self.status_label.setText(
                        f"转写完成，共 {len(entries)} 条字幕 | 已自动保存 {'/'.join(saved)}"
                    )
            else:
                self.status_label.setText(
                    f"转写完成，共 {len(entries)} 条字幕（字幕文件已存在，未覆盖）"
                )

    def _on_transcribe_error(self, error: str) -> None:
        self.transcribe_progress.setVisible(False)
        self.status_label.setText("转写失败")
        QMessageBox.warning(self, "转写失败", error)

    # ── 播放控制 ────────────────────────────────────────────────────────────
    def _toggle_playback(self) -> None:
        print(f"[DEBUG] _toggle_playback | btn_enabled={self.play_btn.isEnabled()} | is_playing={self._player.is_playing()} | current_media={self._player.get_current_media()}")
        if self._player.is_playing():
            self._player.pause()
            self.play_btn.setText("▶ 播放")
        else:
            # 没有加载媒体时，加载并播放
            if self._current_video_path and not self._player.get_current_media():
                self.show_loading(self.loading_label)
                self.status_label.setText("正在加载视频…")
                QTimer.singleShot(100, self._load_and_play)
                return

            # 已有媒体，直接绑定并播放
            self._bind_and_play_now()

    def _safe_bind(self) -> None:
        """安全绑定视频输出（防重复/防嵌套重入导致黑屏）"""
        if getattr(self, '_pending_bind', False):
            return
        self._pending_bind = True
        QTimer.singleShot(0, self._bind_and_play_now)

    def _bind_and_play_now(self) -> None:
        """绑定视频输出 + 播放（内部方法，由 _safe_bind 或直接调用）
        禁止在此方法内调用 processEvents()，否则会嵌套触发 resizeEvent→_safe_bind→
        重复执行本方法，导致 VLC 视频输出被反复 set_hwnd 而黑屏。"""
        self._pending_bind = False
        self.hide_loading(self.loading_label)  # 确保 loading 覆盖层隐藏
        self._player.bind_to_widget()
        self._player._ensure_embedded()
        self._player.play()
        self.play_btn.setText("⏸ 暂停")
        print(f"[DEBUG] _bind_and_play_now: btn_enabled={self.play_btn.isEnabled()} after setEnabled(True)")
        # 播放时恢复按钮状态（_load_and_play / _load_video 可能在播放前禁用了按钮）
        self.play_btn.setEnabled(True)
        self.stop_btn.setEnabled(True)
        self.position_slider.setEnabled(True)
        print(f"[DEBUG] _bind_and_play_now done: play_btn={self.play_btn.isEnabled()}, stop_btn={self.stop_btn.isEnabled()}")

    def _load_and_play(self) -> None:
        """加载媒体 + 延迟绑定 + 播放 + 延迟转写"""
        if not self._current_video_path:
            return
        self.show_loading(self.loading_label)
        self.status_label.setText("正在加载视频…")
        self._player.load_media(self._current_video_path)
        # 按钮启用由 _bind_and_play_now() 处理（播放开始后恢复）
        self._safe_bind()
        QTimer.singleShot(3000, self._check_and_start_transcribe)

    def _stop_playback(self) -> None:
        self._player.stop()
        self.play_btn.setText("▶ 播放")

    def _load_video(self, file_path: str) -> None:
        """加载视频文件（双击历史项调用，不自动播放）"""
        file_path = os.path.abspath(file_path)
        if not os.path.exists(file_path):
            QMessageBox.warning(self, "文件不存在", file_path)
            return

        # 先停止旧播放，重置 VLC 状态
        self._player.stop()
        self.play_btn.setText("▶ 播放")

        self._current_video_path = file_path
        self._subtitles.clear_entries()
        self.subtitle_display.clear()

        self.show_loading(self.loading_label)
        self.status_label.setText("正在加载视频…")
        self.play_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        self.position_slider.setEnabled(False)

        # 加载媒体 + 立即绑定（hide_loading 由 _on_media_loaded 信号处理，5s 后兜底）
        self._player.load_media(file_path)
        self._player.bind_to_widget()
        QTimer.singleShot(5000, self.hide_loading, (self.loading_label,))  # 5s 兜底隐藏
        QTimer.singleShot(3000, self._check_and_start_transcribe)

    def _check_and_start_transcribe(self) -> None:
        """检查同目录下是否有字幕文件（.srt / .ass / .ssa / .txt），有则直接加载，无则启动转写
        优先使用已有 .m4a 音频文件（避免从 AV1/HEVC 视频提取音频的 CPU 开销）"""
        if not self._current_video_path:
            return

        # 标准化路径：移除尾部反斜杠/正斜杠，防止 splitext 误判
        base_path = os.path.splitext(os.path.normpath(self._current_video_path))[0]

        # ── 优先检查同名字幕文件 ─────────────────────────────────────────
        for ext in (".srt", ".ass", ".ssa", ".txt"):
            sub_path = base_path + ext
            if os.path.isfile(sub_path):
                if ext == ".srt":
                    if self._subtitles.load_srt(sub_path):
                        self.status_label.setText(
                            f"已加载字幕: {os.path.basename(sub_path)}（{self._subtitles.count()} 条）"
                        )
                        self.export_srt_btn.setEnabled(True)
                        self.export_txt_btn.setEnabled(True)
                        return
                elif ext in (".ass", ".ssa"):
                    self._load_external_subtitle(sub_path)
                    self.status_label.setText(
                        f"已加载外挂字幕: {os.path.basename(sub_path)}"
                    )
                    return
                elif ext == ".txt":
                    self._load_text_subtitle(sub_path)
                    return

        # ── AV1/HEVC 等高压缩率视频优先用已有 .m4a 音频文件转写 ───────
        # 从 AV1 视频提取音频需要大量 CPU 转码，直接用已下载的 .m4a 节省资源
        audio_path = base_path + ".m4a"
        if os.path.isfile(audio_path):
            self._start_transcribe(audio_path)
            return

        # 无字幕，无 .m4a，用原视频文件
        self._start_transcribe(self._current_video_path)

    def _load_external_subtitle(self, sub_path: str) -> None:
        """加载外挂字幕文件到 VLC 播放器（.ass/.ssa 等），跳过转写"""
        self._player.load_subtitle_file(sub_path)

    def _load_text_subtitle(self, txt_path: str) -> None:
        """加载纯文本字幕文件（.txt），将全文作为单条字幕显示"""
        try:
            with open(txt_path, "r", encoding="utf-8-sig", errors="replace") as f:
                text = f.read().strip()

            if not text:
                self.status_label.setText("字幕文件为空")
                return

            # 把全文作为一条字幕，全片显示
            entry = SubtitleEntry(
                text=text,
                start_sec=0.0,
                end_sec=float(self._player.get_duration() or 0),
            )
            self._subtitles.clear_entries()
            self._subtitles.add_entry(entry)
            self.status_label.setText(f"已加载字幕: {os.path.basename(txt_path)}（纯文本）")
            self.export_txt_btn.setEnabled(True)
            self.export_srt_btn.setEnabled(False)
            logger.info("已加载 .txt 字幕: %s", txt_path)
        except Exception as exc:
            self.status_label.setText(f"加载字幕失败: {exc}")
            logger.warning("加载 .txt 字幕失败: %s", exc)

    # ── 播放控制回调 ────────────────────────────────────────────────────────────
    def _on_player_position(self, position_ms: int) -> None:
        if not self.position_slider.isSliderDown():
            self.position_slider.setValue(position_ms)

        duration = self._player.get_duration()
        self.time_label.setText(f"{HistoryManager.format_time(position_ms)} / {HistoryManager.format_time(duration)}")

        # 同步字幕高亮
        if self._subtitles.has_entries():
            self._subtitles.highlight_current(position_ms)

    def _on_player_duration(self, duration_ms: int) -> None:
        self.position_slider.setRange(0, duration_ms)
        if self._subtitles.has_entries() and all(e.start_sec == 0 for e in self._subtitles.get_entries()):
            total_sec = duration_ms / 1000.0
            self._subtitles.distribute_time_axis(total_sec)
            self._subtitles._populate_list()

    def _on_player_state(self, new_state) -> None:
        # VLC State 对象需要转换为字符串或直接用 == 比较
        state_name = str(new_state).split(".")[-1] if "." in str(new_state) else str(new_state)
        
        if state_name == "Playing":
            self.play_btn.setText("⏸ 暂停")
            self._stream_source_url = None
            self._stream_fallback_used = False
        elif state_name == "Paused":
            self.play_btn.setText("▶ 播放")
        elif state_name == "Error":
            self.play_btn.setText("▶ 播放")
            self._fallback_stream_to_download()
        elif state_name in ("Stopped", "Ended"):
            self.play_btn.setText("▶ 播放")

    def _on_media_loaded(self, path: str) -> None:
        self.hide_loading(self.loading_label)
        if self._download_title:
            self.status_label.setText(f"已加载: {self._download_title}")
        elif self._current_video_path:
            name = os.path.splitext(os.path.basename(self._current_video_path))[0]
            self.status_label.setText(f"已加载: {name}")
        if self._auto_play_pending:
            self._auto_play_pending = False
            self._bind_and_play_now()

    def _fallback_stream_to_download(self) -> None:
        if self._stream_fallback_used:
            return
        url = (self._stream_source_url or "").strip()
        if not url:
            return
        self._stream_fallback_used = True
        self.hide_loading(self.loading_label)
        self.status_label.setText("流媒体受限，正在回退为本地下载…")
        self._start_download_with_url(url, auto_play=True)

    def _seek_position(self, position: int) -> None:
        self._player.seek(position)

    # ── 字幕标签定位 ────────────────────────────────────────────────────────────
    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        QTimer.singleShot(10, self._position_overlays)

    def _position_overlays(self) -> None:
        """仅定位 loading_label 到视频区域中央"""
        if not hasattr(self, '_video_stack'):
            return
        pw = self._video_stack.width()
        ph = self._video_stack.height()
        if self.loading_label.isVisible():
            lw = self.loading_label.width()
            lh = self.loading_label.height()
            self.loading_label.move(max(0, (pw - lw) // 2), max(0, (ph - lh) // 2))

    # ── 导出功能 ────────────────────────────────────────────────────────────
    def _export_srt(self) -> None:
        if not self._subtitles.has_entries():
            return
        path, _ = QFileDialog.getSaveFileName(self, "保存 SRT 文件", "", "SRT 字幕 (*.srt)")
        if path:
            self._subtitles.export_srt(path)

    def _export_txt(self) -> None:
        if not self._subtitles.has_entries():
            return
        path, _ = QFileDialog.getSaveFileName(self, "保存 TXT 文件", "", "文本文件 (*.txt)")
        if path:
            self._subtitles.export_txt(path)

    def _show_exported(self, fmt: str, path: str) -> None:
        self.status_label.setText(f"已导出: {fmt} ({os.path.basename(path)})")

    # ── 历史记录导航 ────────────────────────────────────────────────────────────
    def _on_history_selection_changed(self) -> None:
        """列表选中项变化 → 更新导航按钮 enabled 状态"""
        self._update_nav_buttons_for_current_row()

    def _update_nav_buttons_for_current_row(self) -> None:
        """根据当前列表选中行更新上/下一个按钮状态"""
        entries = self._history.get_entries()
        count = len(entries)
        if count == 0:
            self.history_prev_btn.setEnabled(False)
            self.history_next_btn.setEnabled(False)
            return

        sel = self.history_list.currentRow()
        # 选中行可能为 -1（无选中），取当前播放路径所在行
        if sel < 0 and self._current_video_path:
            abs_cur = os.path.abspath(self._current_video_path)
            for i, e in enumerate(entries):
                if os.path.abspath(e.get("path", "")) == abs_cur:
                    sel = i
                    break

        self.history_prev_btn.setEnabled(sel > 0)
        self.history_next_btn.setEnabled(0 <= sel < count - 1)

    def _on_history_prev(self) -> None:
        """上一个历史记录"""
        sel = self.history_list.currentRow()
        if sel > 0:
            self.history_list.setCurrentRow(sel - 1)
            item = self.history_list.item(sel - 1)
            if item:
                path = item.data(Qt.ItemDataRole.UserRole)
                if path and os.path.isfile(path):
                    self._on_history_item_selected(path)

    def _on_history_next(self) -> None:
        """下一个历史记录"""
        entries = self._history.get_entries()
        sel = self.history_list.currentRow()
        if sel < len(entries) - 1:
            self.history_list.setCurrentRow(sel + 1)
            item = self.history_list.item(sel + 1)
            if item:
                path = item.data(Qt.ItemDataRole.UserRole)
                if path and os.path.isfile(path):
                    self._on_history_item_selected(path)

    # ── 历史记录 ────────────────────────────────────────────────────────────
    def _on_history_item_selected(self, file_path: str) -> None:
        """双击历史项 → 加载视频并自动播放"""
        if not os.path.isfile(file_path):
            QMessageBox.warning(self, "文件不存在", f"文件已被删除或移动:\n{file_path}")
            return

        # 同步停止并取消，避免状态残留
        if self._player.is_playing():
            self._player.stop()
        if self._transcriber.is_running():
            self._transcriber.cancel()

        self._current_video_path = file_path
        self._history.set_current(file_path)

        # 同步导航按钮状态（_refresh_list 不会自动选中当前项）
        self._update_nav_buttons_for_current_row()

        # 切换视频时清空词典面板
        self._dict_panel.clear()

        # 立即加载并播放
        self._load_and_play()

    def _on_history_play_requested(self, file_path: str) -> None:
        """右键播放：加载视频并自动播放"""
        if not os.path.isfile(file_path):
            QMessageBox.warning(self, "文件不存在", f"文件已被删除或移动:\n{file_path}")
            return

        if self._transcriber.is_running():
            self._transcriber.cancel()

        if self._player.is_playing():
            self._player.stop()

        self._current_video_path = file_path
        self._history.set_current(file_path)
        self._update_nav_buttons_for_current_row()
        self.status_label.setText("正在加载视频…")
        self.show_loading(self.loading_label)
        QTimer.singleShot(100, self._load_and_play)

    def _on_history_stop_requested(self) -> None:
        """右键停止：停止当前播放"""
        self._dict_panel.clear()
        self._stop_playback()

    def _on_history_delete_requested(self, file_path: str) -> None:
        """右键删除：确认后从历史记录中移除"""
        title = next(
            (h.get("title", "") for h in self._history.get_entries()
             if os.path.abspath(h.get("path", "")) == os.path.abspath(file_path)),
            os.path.basename(file_path),
        )
        reply = QMessageBox.question(
            self, "删除确认",
            f"确定要从历史记录中删除「{title}」？\n\n此操作不会删除文件。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            # 如果删除的是当前播放的，停止播放
            if self._current_video_path and os.path.abspath(self._current_video_path) == os.path.abspath(file_path):
                self._stop_playback()
                self._current_video_path = None
                self._dict_panel.clear()
            self._history.remove(file_path)
            self._update_nav_buttons_for_current_row()

    # ── 辅助方法 ────────────────────────────────────────────────────────────
    def _get_download_dir(self) -> str:
        base_dir = PROJECT_ROOT / "downloads"
        base_dir.mkdir(exist_ok=True)
        return str(base_dir)

    def _get_ffmpeg_path(self) -> Optional[str]:
        return None

    # ── 清理 ────────────────────────────────────────────────────────────────────
    def closeEvent(self, event) -> None:
        self.save_window_state()
        self._player.cleanup()
        self._downloader.cleanup()
        self._transcriber.cleanup()
        event.accept()


# ── 程序入口 ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
