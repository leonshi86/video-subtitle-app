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
from PySide6.QtCore import QObject, Signal, Qt, QTimer, QTimerEvent, QEvent
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QAbstractItemView, QTextBrowser
from PySide6.QtGui import QFont, QTextCursor, QTextCharFormat, QColor, QTextDocument

# 导入核心模块
from core import SubtitleEntry, TranscriberWorker

logger = logging.getLogger("SubtitleManager")


# ── 可点击单词文本浏览器 ─────────────────────────────────────────────────

class SubtitleWordLabel(QTextBrowser):
    """
    显示单条字幕文字的 QTextBrowser（透明背景、紧凑行高）。

    交互逻辑：
      - 鼠标悬停在英文单词上 → 蓝字+下划线+手型光标（非破坏性）
      - 点击英文单词 → 持久蓝色高亮（背景黄，字白），仅当前词
      - 悬停或点击新词 → 旧效果自动清除
      - 无整行高亮，无背景色，文字深蓝 #1E3A5F
    """

    # 颜色常量
    COLOR_DEFAULT  = "#1E3A5F"   # 常规文字
    COLOR_HOVER    = "#165DFF"   # hover 蓝字
    COLOR_CLICK_BG = "#FFE066"   # 点击背景（淡黄）
    COLOR_CLICK_FG = "#003399"   # 点击文字（深蓝）

    def __init__(self, text: str, index: int, parent=None):
        super().__init__(parent)
        self._index = index
        self._clicked_pos = -1     # 被点击（选中高亮）的单词起始位置，-1 表示无
        self._hover_pos   = -1     # 当前悬停单词的起始位置
        self._clear_timer_id: int = -1

        # 基础样式：透明背景、无边框、无滚动条、最小 padding
        self.setReadOnly(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.setOpenExternalLinks(False)
        self.setFrameShape(QTextBrowser.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(
            "QTextBrowser { background: transparent; border: none; padding: 1px 2px; }"
        )
        self.setFont(QFont("Microsoft YaHei", 13))
        # viewport 也要透明
        self.viewport().setStyleSheet("background: transparent;")

        # 设置文档默认样式（全文字深蓝）
        doc = self.document()
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(self.COLOR_DEFAULT))
        doc.setDefaultStyleSheet(f"p {{ color: {self.COLOR_DEFAULT}; }}")

        self.setText(text)

        # 透明背景：QTextBrowser 自身 + viewport 都要透明
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setStyleSheet(
            "QTextBrowser { background: transparent; border: none; padding: 0px; }"
        )
        vp = self.viewport()
        vp.setStyleSheet("background: transparent;")
        vp.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        vp.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        vp.setMouseTracking(True)
        vp.installEventFilter(self)

    # ── 鼠标移动（光标控制） ────────────────────────────────────────────────

    def event(self, e) -> bool:
        """override event() 处理 HoverMove：super() 之后重新设置光标，防止被 Qt 内部覆盖"""
        result = super().event(e)
        etype = e.type()
        if etype == QEvent.Type.HoverMove or etype == QEvent.Type.MouseMove:
            self._update_cursor_shape(e.pos())
        elif etype == QEvent.Type.HoverLeave:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        return result

    def mouseMoveEvent(self, e) -> None:
        """鼠标移动时：光标在单词上→小手，不在→箭头"""
        self._update_cursor_shape(e.pos())
        super().mouseMoveEvent(e)

    def _update_cursor_shape(self, pos) -> None:
        text = self.toPlainText()
        if not text:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return
        char_pos = self.cursorForPosition(pos).position()
        if 0 <= char_pos < len(text) and text[char_pos].isalpha():
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    # ── 事件过滤器 ─────────────────────────────────────────────────────────

    def eventFilter(self, obj, e) -> bool:
        etype = e.type()
        if etype == QEvent.Type.HoverMove or etype == QEvent.Type.MouseMove:
            self._apply_hover(e.pos())
            return True  # 拦截，viewport 内部不处理（避免 IBeam 光标干扰）
        if etype == QEvent.Type.HoverLeave or etype == QEvent.Type.Leave:
            self._clear_hover()
            return True
        if etype == QEvent.Type.Enter:
            self._apply_hover(e.pos())
            return True
        return super().eventFilter(obj, e)

    # ── 鼠标点击 ──────────────────────────────────────────────────────────

    def mouseReleaseEvent(self, e) -> None:
        if e.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(e)
            return

        cursor = self.cursorForPosition(e.pos())
        cursor.select(QTextCursor.SelectionType.WordUnderCursor)
        raw_word = cursor.selectedText()
        clean = self._filter_word(raw_word)

        # 清除残留选中（下一事件循环）
        self._clear_timer_id = self.startTimer(0)

        if clean:
            # 先清除旧的点击效果
            self._clear_click_effect()
            # 应用新词的点击效果
            self._apply_click(cursor, clean)
            self.word_clicked.emit(clean)

        super().mouseReleaseEvent(e)

    def timerEvent(self, e) -> None:
        if e.timerId() == self._clear_timer_id:
            self.killTimer(self._clear_timer_id)
            self._clear_timer_id = -1
            tc = self.textCursor()
            tc.clearSelection()
            self.setTextCursor(tc)
        super().timerEvent(e)

    # ── 单词边界查找 ──────────────────────────────────────────────────────

    def _word_at(self, pos) -> tuple:
        """返回 (start, end, clean_word) 或 (None, None, '')"""
        text = self.toPlainText()
        if not text:
            return None, None, ""
        cursor = self.cursorForPosition(pos)
        char_pos = cursor.position()
        if char_pos < 0 or char_pos >= len(text):
            return None, None, ""
        if not text[char_pos].isalpha():
            return None, None, ""
        start = char_pos
        while start > 0 and text[start - 1].isalpha():
            start -= 1
        end = char_pos
        while end < len(text) and text[end].isalpha():
            end += 1
        raw = text[start:end]
        clean = self._filter_word(raw)
        return start, end, clean

    # ── Hover（非破坏性） ──────────────────────────────────────────────────

    def _apply_hover(self, pos) -> None:
        start, end, clean = self._word_at(pos)
        if clean is None:
            self._clear_hover()
            return
        if start == self._hover_pos:
            return

        # 清除旧 hover（不碰点击效果）
        self._clear_hover(reset=False)

        self._hover_pos = start
        tc = self.textCursor()
        tc.setPosition(start)
        tc.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(self.COLOR_HOVER))
        fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SingleUnderline)
        fmt.setFontWeight(QFont.Weight.Bold)
        tc.mergeCharFormat(fmt)
        # setCursor 由 _CursorFilter 统一处理，这里不重复设置

    def _clear_hover(self, reset: bool = True) -> None:
        if reset:
            self._hover_pos = -1
        if self._hover_pos < 0:
            return
        self._restore_range(self._hover_pos, color=self.COLOR_DEFAULT,
                           underline=QTextCharFormat.UnderlineStyle.NoUnderline,
                           bold=False)
        self._hover_pos = -1
        # setCursor 由 _CursorFilter 统一处理

    # ── 点击效果（持久高亮） ──────────────────────────────────────────────

    def _apply_click(self, cursor, clean_word: str) -> None:
        """应用点击高亮：单词背景淡黄，文字深蓝，保持高亮直到点击新词"""
        # 用 clean_word 重新在文本中定位（处理大小写不一致）
        text = self.toPlainText()
        lower = text.lower()
        idx = lower.find(clean_word.lower())
        if idx < 0:
            return
        start = idx
        end = idx + len(clean_word)
        self._clicked_pos = start
        tc = self.textCursor()
        tc.setPosition(start)
        tc.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        fmt = QTextCharFormat()
        fmt.setBackground(QColor(self.COLOR_CLICK_BG))
        fmt.setForeground(QColor(self.COLOR_CLICK_FG))
        fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.NoUnderline)
        fmt.setFontWeight(QFont.Weight.Bold)
        tc.mergeCharFormat(fmt)
        # setCursor 由 _CursorFilter 统一处理

    def _clear_click_effect(self) -> None:
        if self._clicked_pos < 0:
            return
        self._restore_range(self._clicked_pos,
                           color=self.COLOR_DEFAULT,
                           underline=QTextCharFormat.UnderlineStyle.NoUnderline,
                           bold=False)
        self._clicked_pos = -1
        # setCursor 由 _CursorFilter 统一处理

    def _restore_range(self, start: int, color: str,
                       underline=QTextCharFormat.UnderlineStyle.NoUnderline,
                       bold: bool = False) -> None:
        """恢复 [start, start+word_len) 范围的默认样式"""
        text = self.toPlainText()
        # 找该位置单词的长度
        end = start
        while end < len(text) and text[end].isalpha():
            end += 1
        while start > 0 and text[start - 1].isalpha():
            start -= 1
        if start >= end:
            return
        tc = self.textCursor()
        tc.setPosition(start)
        tc.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        fmt.setUnderlineStyle(underline)
        fmt.setFontWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
        fmt.setBackground(QColor("transparent"))
        tc.mergeCharFormat(fmt)

    # ── 辅助 ──────────────────────────────────────────────────────────────

    @staticmethod
    def _filter_word(text: str) -> str:
        """提取纯英文单词，去除首尾标点"""
        if not text:
            return ""
        clean = text.strip().strip(".,!?;:\"'()[]{}-–—…·/\\|@#$%^&*+=<>~`")
        m = re.match(r"^([a-zA-Z](?:[a-zA-Z']*[a-zA-Z])?)$", clean)
        return m.group(1) if m else ""

    # Signal: 点击字幕中的英文单词时发出（已过滤标点）
    word_clicked = Signal(str)


class SubtitleManager(QObject):
    """
    字幕管理器。

    Signals:
        entries_updated      → int       字幕条目更新（条数）
        entry_highlighted    → int       当前高亮的字幕索引
        srt_exported         → str       SRT 导出完成（路径）
        txt_exported         → str       TXT 导出完成（路径）
        word_clicked         → str       用户点击了某个英文单词
    """

    entries_updated = Signal(int)
    entry_highlighted = Signal(int)
    srt_exported = Signal(str)
    txt_exported = Signal(str)
    word_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._subtitle_entries: List[SubtitleEntry] = []
        self._current_subtitle_index: int = -1
        self._list_widget: Optional[QListWidget] = None
        # 批量追加优化：累积待添加条目，延迟刷新 UI
        self._pending_entries: List[SubtitleEntry] = []
        self._batch_timer: Optional[QTimer] = None
        self._batch_pending = False
        # 字体缓存：避免每次高亮都 new QFont 触发布局抖动
        self._font_normal = QFont("Microsoft YaHei", 13)
        self._font_bold = QFont("Microsoft YaHei", 13, QFont.Weight.Bold)
        # 记录每个索引对应的 SubtitleWordLabel，用于高亮
        self._word_labels: List[SubtitleWordLabel] = []

    # ── 初始化 ────────────────────────────────────────────────────────────
    def set_list_widget(self, widget: QListWidget) -> None:
        """绑定 QListWidget 用于显示字幕"""
        self._list_widget = widget
        widget.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        widget.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        widget.setSpacing(0)  # 去除行间距
        # 代理事件：转发 word_clicked 到外部
        widget.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)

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
        self._word_labels.clear()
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

        self._pending_entries.append(entry)

        # 首次触发延迟刷新（200ms 内合并所有 add_entry 调用）
        if not self._batch_pending:
            self._batch_pending = True
            if self._batch_timer is None:
                self._batch_timer = QTimer()
                self._batch_timer.setSingleShot(True)
                self._batch_timer.timeout.connect(self._flush_pending_items)
            self._batch_timer.start(200)

    def _flush_pending_items(self) -> None:
        """批量追加字幕项（使用 SubtitleWordLabel 实现单词可点击）"""
        if not self._list_widget or not self._pending_entries:
            self._batch_pending = False
            return

        self._list_widget.setUpdatesEnabled(False)
        try:
            base = len(self._word_labels)
            for i, entry in enumerate(self._pending_entries):
                label = SubtitleWordLabel(entry.text, base + i)
                label.word_clicked.connect(self.word_clicked)
                item = QListWidgetItem()
                item.setSizeHint(label.sizeHint())
                self._word_labels.append(label)
                self._list_widget.addItem(item)
                self._list_widget.setItemWidget(item, label)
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
        """将字幕条目填充到 QListWidget（每个字幕行使用 SubtitleWordLabel）"""
        if not self._list_widget:
            return
        self._list_widget.setUpdatesEnabled(False)
        self._word_labels.clear()
        try:
            self._list_widget.clear()
            self._current_subtitle_index = -1
            for i, entry in enumerate(self._subtitle_entries):
                label = SubtitleWordLabel(entry.text, i)
                label.word_clicked.connect(self.word_clicked)
                item = QListWidgetItem()
                item.setSizeHint(label.sizeHint())
                self._word_labels.append(label)
                self._list_widget.addItem(item)
                self._list_widget.setItemWidget(item, label)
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

        # 取消旧高亮（已移除行级背景高亮，仅保留点击效果）
        if 0 <= self._current_subtitle_index < len(self._word_labels):
            label = self._word_labels[self._current_subtitle_index]
            label._clear_click_effect()
            label._clear_hover()

        # 设置新高亮
        self._current_subtitle_index = index
        if 0 <= index < len(self._word_labels):
            label = self._word_labels[index]
            label._clear_click_effect()
            label._clear_hover()

            # 仅当条目完全不在可视区域时才滚动
            if self._list_widget:
                label = self._word_labels[index]
                item = self._list_widget.item(index)
                if item:
                    item_rect = self._list_widget.visualItemRect(item)
                    viewport_rect = self._list_widget.viewport().rect()
                    fully_above = item_rect.bottom() < viewport_rect.top()
                    fully_below = item_rect.top() > viewport_rect.bottom()
                    if viewport_rect.isEmpty() or fully_above or fully_below:
                        self._list_widget.scrollToItem(
                            item, QAbstractItemView.ScrollHint.PositionAtCenter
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