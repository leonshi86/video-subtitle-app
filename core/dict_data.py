"""
离线英汉词典数据加载与查询
支持 ECDICT 完整词库格式（phonetic/pos/cn/en/example）和自定义扩展格式。
纯 Python 实现，无需额外依赖。
"""

from __future__ import annotations
import json
import os
import re
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("DictDatabase")


@dataclass
class WordEntry:
    """单词条目"""
    word: str                # 单词本身
    phonetic: str             # 国际音标（英式）
    part_of_speech: str       # 词性（n./v./adj. 等）
    definition: str           # 英文释义
    translation: str         # 中文翻译
    exchange: str            # 变形（复数/过去式等）
    collins: str              # 柯林斯星级（★）
    oxford: str               # Oxford 词频
    bnc: str                 # BNC 词频
    examples: list[str]       # 典型例句（最多 3 条）
    audio_british: str        # 英式发音文件路径（相对路径）


# 兼容旧版字段名
WordEntry.Collins = property(lambda self: self.collins)
WordEntry.Oxford_Guide = property(lambda self: self.oxford)


class DictDatabase:
    """
    离线词典库。启动时一次性加载 JSON 词典到内存。
    查询时间复杂度 O(1)（字典键索引）。
    自动识别 ECDICT 格式和自定义扩展格式。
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
            logger.warning("词典文件不存在: %s", self._dict_path)
            return 0

        try:
            with open(self._dict_path, "r", encoding="utf-8") as f:
                raw: dict = json.load(f)
        except (json.JSONDecodeError, IOError) as exc:
            logger.warning("词典 JSON 解析失败: %s", exc)
            # 尝试容错加载：修复常见问题（缺少闭合引号等）
            return self._load_with_fixes()

        if not isinstance(raw, dict):
            logger.warning("词典根节点不是 dict，而是 %s", type(raw).__name__)
            return 0

        # 自动检测格式
        sample_key = next(iter(raw), "")
        sample_val = raw.get(sample_key, {})
        is_ecdict = isinstance(sample_val, dict) and "cn" in sample_val and "en" in sample_val

        self._db.clear()
        count = 0
        for word_lower, item in raw.items():
            if not isinstance(item, dict):
                continue
            entry = self._parse_entry(word_lower, item, is_ecdict)
            self._db[word_lower] = entry
            count += 1

        self._loaded = count > 0
        logger.info("词典加载完成: %d 条 (格式=%s)", count, "ecdict" if is_ecdict else "custom")
        return count

    def _load_with_fixes(self) -> int:
        """容错加载：修复常见 JSON 问题后重试"""
        try:
            with open(self._dict_path, "r", encoding="utf-8") as f:
                content = f.read()

            # 修复缺少闭合引号的 audio_british 行
            content = re.sub(
                r'("audio_british":\s*"[^"]+\.mp3)(\s*\n)',
                r'\1"\2',
                content
            )

            raw: dict = json.loads(content)
            if not isinstance(raw, dict):
                return 0

            sample_val = raw.get(next(iter(raw), ""), {})
            is_ecdict = isinstance(sample_val, dict) and "cn" in sample_val

            self._db.clear()
            count = 0
            for word_lower, item in raw.items():
                if not isinstance(item, dict):
                    continue
                entry = self._parse_entry(word_lower, item, is_ecdict)
                self._db[word_lower] = entry
                count += 1

            self._loaded = count > 0
            logger.info("词典容错加载完成: %d 条", count)
            return count

        except Exception as exc:
            logger.error("词典容错加载也失败了: %s", exc)
            return 0

    @staticmethod
    def _parse_entry(word_lower: str, item: dict, is_ecdict: bool) -> WordEntry:
        """解析单词条目，自动适配 ECDICT 和自定义格式"""
        if is_ecdict:
            # ECDICT 格式: phonetic/pos/cn/en/example
            example_raw = item.get("example", "")
            examples = []
            if isinstance(example_raw, str) and example_raw.strip():
                # ECDICT example 可能包含换行分隔的多条例句
                examples = [
                    ex.strip().strip('"').strip("'")
                    for ex in re.split(r'\\n|[,;]\s*\n?', example_raw)
                    if ex.strip() and len(ex.strip()) > 3
                ][:3]
            elif isinstance(example_raw, list):
                examples = [str(ex).strip() for ex in example_raw if str(ex).strip()][:3]

            return WordEntry(
                word=word_lower,
                phonetic=item.get("phonetic", ""),
                part_of_speech=item.get("pos", ""),
                definition=item.get("en", ""),
                translation=item.get("cn", ""),
                exchange=item.get("exchange", ""),
                collins=item.get("collins", ""),
                oxford=item.get("oxford", ""),
                bnc=item.get("bnc", ""),
                examples=examples,
                audio_british=item.get("audio_british", ""),
            )
        else:
            # 自定义格式: word/phonetic/pos/definition/cn/examples/audio_british 等
            ex_raw = item.get("examples", [])
            examples = []
            if isinstance(ex_raw, list):
                examples = [str(ex).strip() for ex in ex_raw if str(ex).strip()][:3]
            elif isinstance(ex_raw, str) and ex_raw.strip():
                examples = [ex_raw.strip()][:3]

            return WordEntry(
                word=item.get("word", word_lower),
                phonetic=item.get("phonetic", ""),
                part_of_speech=item.get("pos", ""),
                definition=item.get("definition", item.get("en", "")),
                translation=item.get("cn", item.get("translation", "")),
                exchange=item.get("exchange", ""),
                collins=item.get("collins", ""),
                oxford=item.get("oxford", ""),
                bnc=item.get("bnc", ""),
                examples=examples,
                audio_british=item.get("audio_british", ""),
            )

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
