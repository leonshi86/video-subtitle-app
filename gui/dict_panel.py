"""
词典信息面板 — 右侧固定区域，深色主题。
点击字幕中的英文单词后，在面板中展示：单词 / 音标 / 词性 / 中文 / 英文释义 / 例句。
"""

from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QSizePolicy, QPushButton, QScrollArea,
)
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtCore import QUrl

from core.dict_data import DictDatabase, WordEntry, get_dict_db


# ── 样式常量 ───────────────────────────────────────────────────────────────

DARK_BG      = "#1e2a3a"
CARD_BG      = "#253247"
LABEL_TITLE  = "#FFFFFF"
LABEL_SECOND = "#8899AA"
LABEL_POS    = "#165DFF"
LABEL_DEF    = "#D0DDE8"
LABEL_EX     = "#A0B8CC"

def _css(color=LABEL_TITLE, size=14, bold=False, padding="0 0 0 0",
         line_height="", bg="") -> str:
    """生成标签内联样式"""
    parts = [f"color: {color}; font-size: {size}px;"]
    if bold:
        parts.append("font-weight: bold;")
    if padding and padding != "0 0 0 0":
        parts.append(f"padding: {padding};")
    if line_height:
        parts.append(f"line-height: {line_height};")
    if bg:
        parts.append(f"background: {bg};")
    return "".join(f"{p} " for p in parts).strip()


# ── 词性映射 ───────────────────────────────────────────────────────────────

POS_MAP = {
    "n.": "名词", "v.": "动词", "adj.": "形容词", "adv.": "副词",
    "pron.": "代词", "num.": "数词", "art.": "冠词", "prep.": "介词",
    "conj.": "连词", "interj.": "感叹词",
    "vt.": "及物动词", "vi.": "不及物动词", "vlink.": "系动词",
}


def _parse_pos(raw: str) -> str:
    raw = raw.strip()
    return POS_MAP.get(raw, raw)


# ── 工具函数 ───────────────────────────────────────────────────────────────

def _wrap(label: QLabel, title: str, value: str,
          title_color=LABEL_SECOND, value_color=LABEL_DEF,
          title_size=12, value_size=13, padding="4px 0"):
    """向 label 写入带前缀标题的文本"""
    label.setText(f'<span style="color:{title_color}; font-size:{title_size}px;">'
                  f'{title}</span>'
                  f'<span style="color:{value_color}; font-size:{value_size}px; '
                  f'padding-left:6px;">{value}</span>')


# ── DictPanel ───────────────────────────────────────────────────────────────

class DictPanel(QWidget):
    """
    右侧固定面板（深色主题 #1e2a3a）。

    Signals
    -------
    word_changed : str
        当前面板显示的单词（用于调试/历史记录）
    """

    word_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._db: DictDatabase = get_dict_db()
        self._app_root: Optional[str] = None
        self._player: Optional[QMediaPlayer] = None
        self._current_audio: Optional[str] = None

        self.setMinimumWidth(260)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)

        self._setup_ui()

    def set_app_root(self, path: str):
        self._app_root = path

    # ── UI 初始化 ──────────────────────────────────────────────────────────

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(8)

        # 整块深色卡片
        card = QWidget()
        card.setStyleSheet(f"background:{CARD_BG}; border-radius:10px;")
        cardLay = QVBoxLayout(card)
        cardLay.setContentsMargins(16, 16, 16, 16)
        cardLay.setSpacing(6)

        # 滚动区域（内容多时滚动）
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setStyleSheet(
            f"background:{CARD_BG}; border:none;"
            "QScrollBar:vertical{background:transparent;width:4px;}"
            "QScrollBar::handle:vertical{background:#3A4A5A;border-radius:2px;}"
        )
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget()
        contentLay = QVBoxLayout(content)
        contentLay.setContentsMargins(0, 0, 0, 0)
        contentLay.setSpacing(6)

        # ── 顶部提示（初始状态）───────────────────────────────────────────
        self._hint = QLabel("👆 点击字幕中的英文单词\n   即可查看释义")
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hint.setStyleSheet(
            f"color:{LABEL_SECOND};font-size:13px;padding:20px 0;"
            f"background:{CARD_BG};border-radius:8px;"
        )
        self._hint.setWordWrap(True)
        contentLay.addWidget(self._hint)

        # ── 单词标题（大字）───────────────────────────────────────────────
        self._word_label = QLabel()
        self._word_label.setStyleSheet(
            f"color:{LABEL_TITLE};font-size:26px;font-weight:bold;"
            f"font-family:'Segoe UI','Microsoft YaHei';padding:0;"
        )
        self._word_label.setVisible(False)
        contentLay.addWidget(self._word_label)

        # ── 音标行 ──────────────────────────────────────────────────────
        self._phon_row = QWidget()
        phonLay = QHBoxLayout(self._phon_row)
        phonLay.setContentsMargins(0, 0, 0, 0)
        phonLay.setSpacing(8)

        self._phonetic_label = QLabel()
        self._phonetic_label.setStyleSheet(f"color:{LABEL_SECOND};font-size:14px;font-style:italic;")
        self._phonetic_label.setVisible(False)
        phonLay.addWidget(self._phonetic_label)

        self._voice_btn = QPushButton("🔊 发音")
        self._voice_btn.setStyleSheet(
            f"background:#165DFF;color:#fff;border:none;border-radius:6px;"
            "font-size:13px;font-weight:600;padding:4px 14px;"
        )
        self._voice_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._voice_btn.clicked.connect(self._play_pronunciation)
        self._voice_btn.setVisible(False)
        phonLay.addWidget(self._voice_btn)
        phonLay.addStretch()

        self._phon_row.setVisible(False)
        contentLay.addWidget(self._phon_row)

        # ── 词性标签 ────────────────────────────────────────────────────
        self._pos_label = QLabel()
        self._pos_label.setStyleSheet(
            f"color:#fff;font-size:12px;font-weight:600;"
            f"background:#165DFF;border-radius:4px;padding:2px 10px;"
        )
        self._pos_label.setVisible(False)
        contentLay.addWidget(self._pos_label)

        # ── 分隔线 ──────────────────────────────────────────────────────
        def divider():
            d = QWidget()
            d.setFixedHeight(1)
            d.setStyleSheet(f"background:#3A4A5A;margin:4px 0;")
            return d

        contentLay.addWidget(divider())

        # ── 中文翻译 ────────────────────────────────────────────────────
        self._cn_title = QLabel("🇨🇳 中文释义")
        self._cn_title.setStyleSheet(f"color:{LABEL_SECOND};font-size:11px;font-weight:600;")
        self._cn_title.setVisible(False)
        contentLay.addWidget(self._cn_title)

        self._cn_label = QLabel()
        self._cn_label.setStyleSheet(
            f"color:{LABEL_DEF};font-size:14px;line-height:160%;padding:0;"
        )
        self._cn_label.setWordWrap(True)
        self._cn_label.setVisible(False)
        contentLay.addWidget(self._cn_label)

        # ── 英文释义 ────────────────────────────────────────────────────
        self._en_title = QLabel("📖 英文释义")
        self._en_title.setStyleSheet(f"color:{LABEL_SECOND};font-size:11px;font-weight:600;")
        self._en_title.setVisible(False)
        contentLay.addWidget(self._en_title)

        self._en_label = QLabel()
        self._en_label.setStyleSheet(
            f"color:{LABEL_DEF};font-size:14px;line-height:160%;padding:0;"
        )
        self._en_label.setWordWrap(True)
        self._en_label.setVisible(False)
        contentLay.addWidget(self._en_label)

        # ── 例句 ────────────────────────────────────────────────────────
        self._ex_title = QLabel("💬 典型例句")
        self._ex_title.setStyleSheet(f"color:{LABEL_SECOND};font-size:11px;font-weight:600;")
        self._ex_title.setVisible(False)
        contentLay.addWidget(self._ex_title)

        self._ex_label = QLabel()
        self._ex_label.setStyleSheet(
            f"color:{LABEL_EX};font-size:13px;line-height:160%;padding:0;"
        )
        self._ex_label.setWordWrap(True)
        self._ex_label.setVisible(False)
        contentLay.addWidget(self._ex_label)

        contentLay.addStretch(0)

        scroll.setWidget(content)
        cardLay.addWidget(scroll)

        outer.addWidget(card)

        # 面板整体背景
        self.setStyleSheet(f"background:{DARK_BG};border-radius:10px;")

    # ── 核心：查询并展示 ───────────────────────────────────────────────────

    def lookup_word(self, text: str, cursor_pos: int):
        """从字幕文本提取单词并查询"""
        word = self._extract_word(text, cursor_pos)
        if word:
            self.lookup_raw(word)

    def _extract_word(self, text: str, cursor_pos: int) -> Optional[str]:
        text_lower = text.lower()
        start = cursor_pos
        while start > 0 and text_lower[start - 1].isalpha():
            start -= 1
        end = cursor_pos
        while end < len(text) and text_lower[end].isalpha():
            end += 1
        word = text_lower[start:end].strip()
        return word if len(word) >= 2 else None

    def lookup_raw(self, word: str):
        """直接查询单词（已提取好的）"""
        if not word:
            return
        word = word.strip().lower()
        entry = self._db.lookup(word)
        if entry:
            self.show_entry(entry)
        else:
            self.show_not_found(word)

    def show_entry(self, entry: WordEntry):
        """展示单词条目"""
        self._hint.setVisible(False)

        # 单词
        self._word_label.setText(f"🔤 {entry.word}")
        self._word_label.setVisible(True)

        # 音标
        if entry.phonetic:
            self._phonetic_label.setText(f"🎵 {entry.phonetic}")
            self._phonetic_label.setVisible(True)
            self._phon_row.setVisible(True)
        else:
            self._phon_row.setVisible(False)

        # 发音按钮
        self._current_audio = entry.audio_british
        self._voice_btn.setVisible(bool(self._current_audio))

        # 词性
        if entry.part_of_speech:
            self._pos_label.setText(_parse_pos(entry.part_of_speech))
            self._pos_label.setVisible(True)
        else:
            self._pos_label.setVisible(False)

        # 中文翻译
        if entry.translation:
            self._cn_label.setText(entry.translation)
            self._cn_label.setVisible(True)
            self._cn_title.setVisible(True)
        else:
            self._cn_label.setVisible(False)
            self._cn_title.setVisible(False)

        # 英文释义
        if entry.definition:
            self._en_label.setText(entry.definition)
            self._en_label.setVisible(True)
            self._en_title.setVisible(True)
        else:
            self._en_label.setVisible(False)
            self._en_title.setVisible(False)

        # 例句
        if entry.examples:
            self._ex_label.setText(" · ".join(entry.examples))
            self._ex_label.setVisible(True)
            self._ex_title.setVisible(True)
        else:
            self._ex_label.setVisible(False)
            self._ex_title.setVisible(False)

        self.word_changed.emit(entry.word)

    def show_not_found(self, word: str):
        """未找到"""
        self._hint.setVisible(False)
        self._word_label.setText(f"🔤 {word}")
        self._word_label.setVisible(True)
        self._phon_row.setVisible(False)
        self._pos_label.setVisible(False)
        self._cn_label.setText(f"未在词典中找到「{word}」，请尝试其他单词")
        self._cn_label.setVisible(True)
        self._cn_title.setVisible(True)
        self._en_label.setVisible(False)
        self._en_title.setVisible(False)
        self._ex_label.setVisible(False)
        self._ex_title.setVisible(False)
        self.word_changed.emit(word)

    def clear(self):
        """清空面板（切换视频时调用）"""
        self._hint.setVisible(True)
        self._word_label.setVisible(False)
        self._phon_row.setVisible(False)
        self._pos_label.setVisible(False)
        self._cn_title.setVisible(False)
        self._cn_label.setVisible(False)
        self._en_title.setVisible(False)
        self._en_label.setVisible(False)
        self._ex_title.setVisible(False)
        self._ex_label.setVisible(False)
        self._current_audio = None

    # ── 发音 ────────────────────────────────────────────────────────────────

    def _play_pronunciation(self):
        if not self._current_audio or not self._app_root:
            return
        mp3_path = os.path.join(self._app_root, self._current_audio)
        if not os.path.isfile(mp3_path):
            return
        try:
            if self._player is None:
                self._player = QMediaPlayer()
            url = QUrl.fromLocalFile(os.path.abspath(mp3_path))
            self._player.setSource(url)
            self._player.play()
        except Exception:
            pass
