"""
gui/history_manager.py
────────────────────────────────────────────────────────────────────────────
历史记录管理类 - 加载/保存 JSON、扫描 downloads 目录、去重、UI 列表刷新
────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import os
import json
import time
import logging
from pathlib import Path
from turtle import title
from typing import List, Optional
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QMenu
from PySide6.QtGui import QColor, QFont, QAction, QContextMenuEvent
from PySide6.QtCore import Qt

logger = logging.getLogger("HistoryManager")


class HistoryManager(QObject):
    """
    历史记录管理器。

    Signals:
        history_loaded       → int       历史记录加载完成（条数）
        item_selected        → str       用户选中历史项（文件路径）
        history_cleared      → None      历史记录清空
        play_requested       → str       右键选择播放（文件路径）
        stop_requested       → None      右键选择停止播放
        delete_requested     → str       右键选择删除（文件路径）
    """

    history_loaded = Signal(int)
    item_selected = Signal(str)
    history_cleared = Signal()
    play_requested = Signal(str)
    stop_requested = Signal()
    delete_requested = Signal(str)

    def __init__(self, history_file: str, download_dir: str, parent=None):
        super().__init__(parent)
        self._history_file = history_file
        self._download_dir = download_dir
        self._video_history: List[dict] = []
        self._list_widget: Optional[QListWidget] = None
        self._current_video_path: Optional[str] = None

    # ── 初始化 ────────────────────────────────────────────────────────────
    def set_list_widget(self, widget: QListWidget) -> None:
        """绑定 QListWidget 用于显示历史列表"""
        self._list_widget = widget
        widget.itemDoubleClicked.connect(self._on_item_double_clicked)
        widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        widget.customContextMenuRequested.connect(self._on_context_menu)

    def load(self) -> None:
        """加载历史记录并扫描 downloads 目录"""
        self._load_from_file()
        self._scan_download_dir()
        self._refresh_list()
        self.history_loaded.emit(len(self._video_history))

    def _load_from_file(self) -> None:
        """从 JSON 文件加载历史记录"""
        if os.path.isfile(self._history_file):
            try:
                with open(self._history_file, "r", encoding="utf-8") as f:
                    self._video_history = json.load(f)
                # ── 清理无效路径（如 "NA" 或路径以 NA 结尾）───
                original_count = len(self._video_history)
                def _is_valid_path(path):
                    if not path:
                        return False
                    # 检查完整路径是否为无效值
                    if path.upper() in ("NA", "N/A", "NONE", "NULL", ""):
                        return False
                    # 检查文件名是否为 NA（yt-dlp 返回的无效值）
                    filename = os.path.basename(path).upper()
                    if filename in ("NA", "N/A", "NONE", "NULL", ""):
                        return False
                    return True
                
                self._video_history = [
                    h for h in self._video_history
                    if _is_valid_path(h.get("path"))
                ]
                cleaned_count = original_count - len(self._video_history)
                if cleaned_count > 0:
                    logger.info("清理 %d 条无效历史记录", cleaned_count)
                    self.save()  # 保存清理后的记录
                logger.info("加载历史记录: %d 条", len(self._video_history))
            except Exception as exc:
                logger.warning("历史记录加载失败: %s", exc)
                self._video_history = []

    def _scan_download_dir(self) -> None:
        """扫描下载目录，将已有视频/音频文件合并到历史记录"""
        if not os.path.isdir(self._download_dir):
            return

        # 已在历史记录中的路径集合
        existing_paths = {
            os.path.abspath(h.get("path", ""))
            for h in self._video_history
            if h.get("path")
        }

        # 已在历史记录中的文件名集合
        existing_stems = {
            os.path.splitext(os.path.basename(h.get("path", "")))[0]
            for h in self._video_history
            if h.get("path")
        }

        # 支持的媒体扩展名
        video_extensions = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv"}
        audio_extensions = {".m4a", ".mp3", ".opus", ".flac", ".wav", ".aac"}
        media_extensions = video_extensions | audio_extensions

        # 收集本地文件
        local_files: dict[str, dict] = {}

        try:
            for f in Path(self._download_dir).iterdir():
                if not f.is_file():
                    continue
                if f.suffix.lower() not in media_extensions:
                    continue

                abs_path = str(f.resolve())
                stem = f.stem

                # 路径已在历史记录中，跳过
                if abs_path in existing_paths:
                    continue

                # 同名文件去重：视频优先于音频
                if stem in local_files:
                    existing = local_files[stem]
                    existing_is_video = Path(existing["path"]).suffix.lower() in video_extensions
                    current_is_video = f.suffix.lower() in video_extensions
                    if existing_is_video and not current_is_video:
                        continue
                    elif not existing_is_video and current_is_video:
                        pass  # 会覆盖
                    elif f.stat().st_mtime <= os.path.getmtime(existing["path"]):
                        continue

                local_files[stem] = {
                    "title": stem,
                    "path": abs_path,
                    "duration": None,
                    "time": time.strftime("%Y-%m-%d %H:%M", time.localtime(f.stat().st_mtime)),
                    "source": "local",
                }
        except Exception as exc:
            logger.warning("扫描下载目录失败: %s", exc)
            return

        # 合并到历史记录
        new_entries = list(local_files.values())
        if new_entries:
            new_entries.sort(key=lambda e: os.path.getmtime(e["path"]), reverse=True)
            self._video_history = new_entries + self._video_history
            logger.info("扫描发现 %d 个本地文件", len(new_entries))
            self.save()

    # ── 保存 ────────────────────────────────────────────────────────────
    def save(self) -> None:
        """保存历史记录到文件"""
        try:
            with open(self._history_file, "w", encoding="utf-8") as f:
                json.dump(self._video_history, f, ensure_ascii=False, indent=2)
        except Exception as exc:
            logger.warning("保存历史记录失败: %s", exc)

    # ── 添加/更新 ────────────────────────────────────────────────────────────
    # ── 添加/更新 ────────────────────────────────────────────────────────────
    def add(self, title: str, file_path: str, duration: Optional[float] = None) -> None:
        """添加视频到历史记录（去重，最新的放最前面）"""
        file_path = os.path.abspath(file_path)
    
        # --- 修改点 1：在存储时就强制只存文件名（防止脏数据写入 JSON）---
        # 如果传入的 title 是路径，或者为空，则直接从 file_path 提取文件名
        if not title or "\\" in title or (len(title) > 2 and title[1:2] == ":"):
            clean_title = os.path.splitext(os.path.basename(file_path))[0]
        else:
            # 否则使用传入的 title，但移除可能的重复后缀（如 .mp4.mp4）
            name_parts = os.path.splitext(title)
            if len(name_parts) > 1 and name_parts[1].lower() in ['.mp4', '.mkv', '.webm', '.avi', '.mov', '.flv', '.m4a', '.mp3', '.opus', '.flac', '.wav', '.aac']:
                clean_title = name_parts[0]
            else:
                clean_title = title

        # 去重：移除已存在的条目
        remaining = [h for h in self._video_history if h.get("path") != file_path]
    
        entry = {
            "title": clean_title,  # 这里存的就是干净的文件名
            "path": file_path,
            "duration": duration,
            "time": time.strftime("%Y-%m-%d %H:%M"),
        }
        self._video_history = [entry] + remaining[:99] # 最多保留 100 条
        self._refresh_list()
        self.save()

    # ── UI 列表刷新 ────────────────────────────────────────────────────────────
    def _refresh_list(self) -> None:
        """刷新历史列表 UI"""
        if not self._list_widget:
            return
        current_path = self._current_video_path
        self._list_widget.clear()
    
        for item in self._video_history:
            path = item.get("path", "")
            raw_title = item.get("title", "")
        
            # --- 标题清洗：只处理真正的路径特征，不把标题中的 / 当路径分隔符 ---
            is_path = False
            if not raw_title:
                is_path = True
            elif "\\" in raw_title:
                # Windows 反斜杠是明确的路径特征
                is_path = True
            elif len(raw_title) > 2 and raw_title[1] == ":" and raw_title[0].isalpha():
                # 盘符开头（如 C:）是绝对路径
                is_path = True

            if is_path:
                title = os.path.splitext(os.path.basename(path))[0]
                if not title:
                    title = "未知视频"
            else:
                # 标题正常，去掉可能的扩展名后缀
                name_parts = os.path.splitext(raw_title)
                if name_parts[1].lower() in ['.mp4', '.mkv', '.webm', '.avi', '.mov', '.flv', '.m4a', '.mp3', '.opus', '.flac', '.wav', '.aac']:
                    title = name_parts[0]
                else:
                    title = raw_title

            dur = item.get("duration")
            add_time = item.get("time", "")
        
            # 格式化时长
            dur_str = ""
            if dur and dur > 0:
                minutes = int(dur) // 60
                seconds = int(dur) % 60
                dur_str = f" [{minutes:02d}:{seconds:02d}]"
            
            # 高亮当前播放
            is_current = os.path.abspath(path) == current_path
            prefix = "▶ " if is_current else " "
            display_text = f"{prefix}{title}{dur_str}"
            if add_time:
                display_text += f" ({add_time})"

            list_item = QListWidgetItem(display_text)
            list_item.setData(Qt.ItemDataRole.UserRole, path)
        
            if is_current:
                list_item.setForeground(QColor("#0078D4"))
                font = list_item.font()
                font.setBold(True)
                list_item.setFont(font)
            
            # 文件不存在时灰色显示
            if not os.path.isfile(path):
                list_item.setForeground(QColor("#484F58"))
            
            self._list_widget.addItem(list_item)
    # ── 清空历史记录（修复报错专用）────────────────────────────────────────────────────────────
    def clear(self) -> None:
        """清空所有历史记录"""
        self._video_history.clear()
        self._refresh_list()
        self.save()
        self.history_cleared.emit()

    def set_current(self, file_path: Optional[str]) -> None:
        """设置当前播放的视频（用于高亮）"""
        self._current_video_path = os.path.abspath(file_path) if file_path else None
        self._refresh_list()


    def remove(self, file_path: str) -> None:
        """删除指定路径的历史记录"""
        self._video_history = [
            h for h in self._video_history
            if os.path.abspath(h.get("path", "")) != os.path.abspath(file_path)
        ]
        self._refresh_list()
        self.save()

    def clear(self) -> None:
        """清空所有历史记录"""
        self._video_history.clear()
        self._refresh_list()
        self.save()
        self.history_cleared.emit()

    def get_entries(self) -> List[dict]:
        """返回所有历史记录（只读）"""
        return list(self._video_history)

    # ── 右键菜单 ────────────────────────────────────────────────────────────
    def _on_context_menu(self, pos) -> None:
        """右键菜单：播放 / 停止 / 删除"""
        item = self._list_widget.itemAt(pos)
        if not item:
            return
        file_path = item.data(Qt.ItemDataRole.UserRole)
        if not file_path:
            return

        menu = QMenu(self._list_widget)

        act_play = QAction("▶ 播放", menu)
        act_play.triggered.connect(lambda: self.play_requested.emit(file_path))
        menu.addAction(act_play)

        # 停止：只有当前正在播放的文件才启用
        is_playing = (
            self._current_video_path
            and os.path.abspath(self._current_video_path) == os.path.abspath(file_path)
        )
        act_stop = QAction("⏹ 停止", menu)
        act_stop.setEnabled(bool(is_playing))
        act_stop.triggered.connect(lambda: self.stop_requested.emit())
        menu.addAction(act_stop)

        menu.addSeparator()

        act_delete = QAction("🗑 删除记录", menu)
        act_delete.triggered.connect(lambda: self.delete_requested.emit(file_path))
        menu.addAction(act_delete)

        menu.exec(self._list_widget.viewport().mapToGlobal(pos))

    # ── UI 事件 ────────────────────────────────────────────────────────────
    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        """双击历史项"""
        file_path = item.data(Qt.ItemDataRole.UserRole)
        if file_path and os.path.isfile(file_path):
            self.item_selected.emit(file_path)
        elif file_path:
            logger.warning("文件不存在: %s", file_path)

    # ── 辅助 ────────────────────────────────────────────────────────────────────
    @staticmethod
    def format_time(ms: int) -> str:
        """毫秒 → MM:SS 格式"""
        seconds = ms // 1000
        minutes, seconds = divmod(seconds, 60)
        return f"{minutes:02d}:{seconds:02d}"