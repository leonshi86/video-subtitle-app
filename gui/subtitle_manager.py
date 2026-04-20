"""
gui/subtitle_manager.py
────────────────────────────────────────────────────────────────────────────
字幕管理类 - 填充列表、高亮同步、导出 SRT/TXT、时间轴分配
────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import re
import logging
from typing import List, Optional
from PySide6.QtCore import QObject, Signal, Qt, QTimer
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QAbstractItemView
from PySide6.QtGui import QColor, QFont

# 导入核心模块
from core import SubtitleEntry, TranscriberWorker

logger = logging.getLogger("SubtitleManager")


class SubtitleManager(QObject):
    """
    字幕管理器。

    Signals:
        entries_updated      → int       字幕条目更新（条数）
        entry_highlighted    → int       当前高亮的字幕索引
        srt_exported         → str       SRT 导出完成（路径）
        txt_exported         → str       TXT 导出完成（路径）
    """

    entries_updated = Signal(int)
    entry_highlighted = Signal(int)
    srt_exported = Signal(str)
    txt_exported = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._subtitle_entries: List[SubtitleEntry] = []
        self._current_subtitle_index: int = -1
        self._list_widget: Optional[QListWidget] = None
        # 批量追加优化：累积待添加条目，延迟刷新 UI
        self._pending_entries: List[QListWidgetItem] = []
        self._batch_timer: Optional[QTimer] = None
        self._batch_pending = False
        # 字体缓存：避免每次高亮都 new QFont 触发布局抖动
        self._font_normal = QFont("Microsoft YaHei", 13)
        self._font_bold = QFont("Microsoft YaHei", 13, QFont.Weight.Bold)

    # ── 初始化 ────────────────────────────────────────────────────────────
    def set_list_widget(self, widget: QListWidget) -> None:
        """绑定 QListWidget 用于显示字幕"""
        self._list_widget = widget
        widget.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        widget.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    # ── 字幕条目管理 ────────────────────────────────────────────────────────────
    def set_entries(self, entries: List[SubtitleEntry]) -> None:
        """设置字幕条目列表"""
        self._subtitle_entries = entries
        self._current_subtitle_index = -1
        self._populate_list()
        self.entries_updated.emit(len(entries))

    def get_entries(self) -> List[SubtitleEntry]:
        """获取字幕条目列表"""
        return self._subtitle_entries

    def clear_entries(self) -> None:
        """清空字幕条目"""
        self._subtitle_entries = []
        self._current_subtitle_index = -1
        if self._list_widget:
            self._list_widget.clear()
        # 重置批量追加状态，防止旧批次在切视频后错误 flush
        self._pending_entries.clear()
        if self._batch_timer and self._batch_pending:
            self._batch_timer.stop()
            self._batch_pending = False
        self.entries_updated.emit(0)

    def add_entry(self, entry: SubtitleEntry) -> None:
        """添加单条字幕（实时转写场景，批量刷新 UI 避免卡顿）"""
        self._subtitle_entries.append(entry)
        if not self._list_widget:
            return

        item = QListWidgetItem(entry.text)
        self._pending_entries.append(item)

        # 首次触发延迟刷新（200ms 内合并所有 add_entry 调用）
        if not self._batch_pending:
            self._batch_pending = True
            if self._batch_timer is None:
                self._batch_timer = QTimer()
                self._batch_timer.setSingleShot(True)
                self._batch_timer.timeout.connect(self._flush_pending_items)
            self._batch_timer.start(200)

    def _flush_pending_items(self) -> None:
        """批量追加待添加的字幕项到列表（主线程安全，禁用中间重绘防止视频黑屏）"""
        if not self._list_widget or not self._pending_entries:
            self._batch_pending = False
            return

        self._list_widget.setUpdatesEnabled(False)
        try:
            for item in self._pending_entries:
                qi = QListWidgetItem(item.text())
                qi.setFont(self._font_normal)
                self._list_widget.addItem(qi)
            self._pending_entries.clear()
            self._batch_pending = False
        finally:
            self._list_widget.setUpdatesEnabled(True)

        # 滚动到底部
        self._list_widget.scrollToBottom()

    def expand_entries(self) -> None:
        """按标点拆句，扩展字幕条目"""
        if not self._subtitle_entries:
            return
        expanded = []
        for entry in self._subtitle_entries:
            segs = TranscriberWorker._split_by_punctuation(entry.text)
            if len(segs) <= 1:
                expanded.append(entry)
            else:
                total = max(0.01, entry.end_sec - entry.start_sec)
                for k, seg in enumerate(segs):
                    start = entry.start_sec + total * k / len(segs)
                    end = entry.start_sec + total * (k + 1) / len(segs)
                    expanded.append(
                        SubtitleEntry(text=seg, start_sec=start, end_sec=end)
                    )
        self._subtitle_entries = expanded

    def distribute_time_axis(self, total_sec: float) -> None:
        """均匀分配时间轴（用于纯文本字幕）"""
        if not self._subtitle_entries:
            return
        from dataclasses import replace
        n = len(self._subtitle_entries)
        self._subtitle_entries = [
            replace(
                entry,
                start_sec=total_sec * idx / n,
                end_sec=total_sec * (idx + 1) / n,
            )
            for idx, entry in enumerate(self._subtitle_entries)
        ]

    # ── UI 列表填充 ────────────────────────────────────────────────────────────
    def _populate_list(self) -> None:
        """将字幕条目填充到 QListWidget（批量更新，避免中间状态触发窗口 layout 重算导致视频黑屏）"""
        if not self._list_widget:
            return
        self._list_widget.setUpdatesEnabled(False)
        try:
            self._list_widget.clear()
            self._current_subtitle_index = -1
            for entry in self._subtitle_entries:
                item = QListWidgetItem(entry.text)
                item.setFont(self._font_normal)
                self._list_widget.addItem(item)
        finally:
            self._list_widget.setUpdatesEnabled(True)

    # ── 高亮同步 ────────────────────────────────────────────────────────────
    def highlight_current(self, position_ms: int) -> int:
        """
        根据播放位置高亮当前字幕条目。
        返回当前字幕索引（-1 表示无匹配）。
        """
        if not self._subtitle_entries:
            self._highlight_row(-1)
            return -1

        idx = TranscriberWorker.get_current_entry_index(self._subtitle_entries, position_ms)
        self._highlight_row(idx)
        return idx

    def _highlight_row(self, index: int) -> None:
        """
        高亮指定行，取消之前的高亮。
        仅当条目不在可视区域时才自动滚动（避免播放时列表持续抖动）。
        index == -1 时取消所有高亮。
        """
        if index == self._current_subtitle_index:
            return

        # 取消旧高亮
        if self._list_widget and 0 <= self._current_subtitle_index < self._list_widget.count():
            old_item = self._list_widget.item(self._current_subtitle_index)
            old_item.setForeground(QColor("#6E7681"))
            old_item.setBackground(QColor("transparent"))
            old_item.setFont(self._font_normal)

        # 设置新高亮
        self._current_subtitle_index = index
        if self._list_widget and 0 <= index < self._list_widget.count():
            new_item = self._list_widget.item(index)
            new_item.setForeground(QColor("#FFFFFF"))
            new_item.setBackground(QColor("#0078D4"))
            new_item.setFont(self._font_bold)

            # 仅当条目完全不在可视区域时才滚动（避免边界抖动）
            item_rect = self._list_widget.visualItemRect(new_item)
            viewport_rect = self._list_widget.viewport().rect()
            # 条目完全在可视区域上方或完全在下方时才滚动
            fully_above = item_rect.bottom() < viewport_rect.top()
            fully_below = item_rect.top() > viewport_rect.bottom()
            if viewport_rect.isEmpty() or fully_above or fully_below:
                self._list_widget.scrollToItem(
                    new_item, QAbstractItemView.ScrollHint.PositionAtCenter
                )

        self.entry_highlighted.emit(index)

    # ── 导出功能 ────────────────────────────────────────────────────────────
    def export_srt(self, output_path: str) -> bool:
        """导出 SRT 字幕文件"""
        if not self._subtitle_entries:
            return False
        try:
            TranscriberWorker.export_srt(self._subtitle_entries, output_path)
            self.srt_exported.emit(output_path)
            logger.info("SRT 字幕已保存: %s", output_path)
            return True
        except Exception as exc:
            logger.warning("导出 SRT 失败: %s", exc)
            return False

    def export_txt(self, output_path: str) -> bool:
        """导出纯文本文件"""
        if not self._subtitle_entries:
            return False
        try:
            TranscriberWorker.export_txt(self._subtitle_entries, output_path)
            self.txt_exported.emit(output_path)
            logger.info("TXT 字幕已保存: %s", output_path)
            return True
        except Exception as exc:
            logger.warning("导出 TXT 失败: %s", exc)
            return False

    # ── 加载已有字幕 ────────────────────────────────────────────────────────────
    def load_srt(self, srt_path: str) -> bool:
        """从 SRT 文件加载字幕"""
        if not srt_path or not srt_path.endswith(".srt"):
            return False
        try:
            self._subtitle_entries = TranscriberWorker._parse_srt_file(srt_path)
            self._populate_list()
            self.entries_updated.emit(len(self._subtitle_entries))
            logger.info("从 SRT 文件加载 %d 条字幕: %s", len(self._subtitle_entries), srt_path)
            return True
        except Exception as exc:
            logger.warning("加载 SRT 失败: %s", exc)
            return False

    def auto_save(self, video_path: str) -> List[str]:
        """
        自动保存 SRT + TXT 到视频同目录。
        返回成功保存的格式列表。
        """
        if not self._subtitle_entries or not video_path:
            return []

        base_path = re.sub(r"\.[^.]+$", "", video_path)
        saved = []

        try:
            srt_path = base_path + ".srt"
            if self.export_srt(srt_path):
                saved.append("SRT")
        except Exception as exc:
            logger.warning("自动保存 SRT 失败: %s", exc)

        try:
            txt_path = base_path + ".txt"
            if self.export_txt(txt_path):
                saved.append("TXT")
        except Exception as exc:
            logger.warning("自动保存 TXT 失败: %s", exc)

        return saved

    def has_entries(self) -> bool:
        """是否有字幕条目"""
        return len(self._subtitle_entries) > 0

    def count(self) -> int:
        """字幕条目数量"""
        return len(self._subtitle_entries)