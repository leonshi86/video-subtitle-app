"""
离线英汉词典数据加载与查询
ECDICT 格式（stardict）子集，纯 Python 实现，无需额外依赖。
"""

from __future__ import annotations
import json
import os
import re
from dataclasses import dataclass
from typing import Optional


@dataclass
class WordEntry:
    """单词条目"""
    word: str                # 单词本身
    phonetic: str             # 国际音标（英式）
    part_of_speech: str       # 词性（n./v./adj. 等）
    definition: str           # 英文释义
    translation: str         # 中文翻译
    exchange: str            # 变形（复数/过去式等）
    Collins: str              # 柯林斯星级（★）
    Oxford_Guide: str          # Oxford 词频
    BNC: str                 # BNC 词频
    examples: list[str]       # 典型例句（最多 3 条）
    audio_british: str        # 英式发音文件路径（相对路径）


class DictDatabase:
    """
    离线词典库。启动时一次性加载 dict.json 到内存。
    查询时间复杂度 O(1)（字典键索引）。
    """

    def __init__(self, dict_path: Optional[str] = None):
        self._db: dict[str, WordEntry] = {}
        self._dict_path = dict_path
        self._loaded = False

    def load(self, dict_path: Optional[str] = None) -> int:
        """
        加载词典文件。返回加载词条数量。
        如果文件不存在，返回 0。
        """
        if dict_path:
            self._dict_path = dict_path

        if not self._dict_path or not os.path.isfile(self._dict_path):
            return 0

        try:
            with open(self._dict_path, "r", encoding="utf-8") as f:
                raw: dict = json.load(f)

            count = 0
            for word_lower, item in raw.items():
                entry = WordEntry(
                    word=item.get("word", word_lower),
                    phonetic=item.get("phonetic", ""),
                    part_of_speech=item.get("pos", ""),
                    definition=item.get("definition", ""),
                    translation=item.get("cn", ""),
                    exchange=item.get("exchange", ""),
                    Collins=item.get("collins", ""),
                    Oxford_Guide=item.get("oxford", ""),
                    BNC=item.get("bnc", ""),
                    examples=[
                        ex.strip()
                        for ex in item.get("examples", [])
                        if ex.strip()
                    ][:3],
                    audio_british=item.get("audio_british", ""),
                )
                self._db[word_lower] = entry
                count += 1

            self._loaded = True
            return count

        except (json.JSONDecodeError, IOError):
            return 0

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    def lookup(self, word: str) -> Optional[WordEntry]:
        """查询单词，不区分大小写。"""
        key = word.strip().lower()
        return self._db.get(key)

    def __contains__(self, word: str) -> bool:
        key = word.strip().lower()
        return key in self._db

    def __len__(self) -> int:
        return len(self._db)


# ── 全局单例（程序启动时初始化）────────────────────────────────────────────
_dict_db: Optional[DictDatabase] = None


def get_dict_db() -> DictDatabase:
    global _dict_db
    if _dict_db is None:
        _dict_db = DictDatabase()
    return _dict_db


def load_dict(dict_path: Optional[str] = None) -> int:
    """快捷函数：加载词典，返回词条数量。"""
    return get_dict_db().load(dict_path)
