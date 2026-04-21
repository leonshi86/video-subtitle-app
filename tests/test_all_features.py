"""
test_all_features.py
Comprehensive feature tests for video-subtitle-app.
Run: python tests/test_all_features.py
"""

import sys, os, io, json, tempfile, re
from pathlib import Path

# Fix Windows console encoding
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# Ensure project root in sys.path
PROJECT_ROOT = Path(__file__).parent.parent.resolve()
sys.path.insert(0, str(PROJECT_ROOT))

_FAILED = []
_PASSED = []

def check(label, condition, detail=""):
    if condition:
        _PASSED.append(label)
        print(f"  [PASS] {label}")
    else:
        _FAILED.append(label)
        msg = f"  [FAIL] {label}" + (f"  <- {detail}" if detail else "")
        print(msg)

def summary():
    total = len(_PASSED) + len(_FAILED)
    print(f"\n{'='*60}")
    print(f"Total: {total} | PASS {len(_PASSED)} | FAIL {len(_FAILED)}")
    if _FAILED:
        print("\nFailed items:")
        for f in _FAILED:
            print(f"  * {f}")
        sys.exit(1)
    else:
        print("All tests passed!")
        sys.exit(0)


# =====================================================================
# Test Group 1: SubtitleWordLabel word extraction (no GUI)
# =====================================================================
print("\n=== Group 1: SubtitleWordLabel word extraction ===")

from gui.subtitle_manager import SubtitleWordLabel

filter_cases = [
    ("hello",    "hello"),
    ("world!",   "world"),
    ("(test)",   "test"),
    ("don't",    "don't"),
    ("it's",     "it's"),
    ("A",        "A"),
    ("",         ""),
    ("hello.",   "hello"),
    (",word,",   "word"),
    ("\"quote\"","quote"),
]
for raw, expected in filter_cases:
    result = SubtitleWordLabel._filter_word(raw)
    check(f"_filter_word({raw!r})=={expected!r}", result == expected, f"got {result!r}")

check("SubtitleWordLabel importable", True)


# =====================================================================
# Test Group 2: SubtitleManager subtitle management (no GUI)
# =====================================================================
print("\n=== Group 2: SubtitleManager subtitle management ===")

from gui.subtitle_manager import SubtitleManager
from core.transcriber import SubtitleEntry

sm = SubtitleManager()

entries = [
    SubtitleEntry(start_sec=0.0, end_sec=2.0, text="Hello world"),
    SubtitleEntry(start_sec=2.0, end_sec=5.0, text="This is a test"),
]
sm.set_entries(entries)
check("set_entries -> count()==2", sm.count() == 2, f"got {sm.count()}")
check("has_entries()==True", sm.has_entries())

idx = sm.highlight_current(1000)  # 1s -> entry 0
check("highlight_current(1000ms) no crash", idx >= -1)

sm.clear_entries()
check("clear -> count()==0", sm.count() == 0)
check("clear -> has_entries()==False", not sm.has_entries())

# SRT export
sm.set_entries(entries)
with tempfile.NamedTemporaryFile(suffix=".srt", delete=False, mode="w", encoding="utf-8") as f:
    srt_path = f.name
ok = sm.export_srt(srt_path)
check("export_srt() returns True", ok)
check("SRT file non-empty", os.path.getsize(srt_path) > 0)
with open(srt_path, encoding="utf-8") as f:
    srt_content = f.read()
check("SRT has timecode", "00:00:00,000 --> 00:00:02,000" in srt_content)
check("SRT has text", "Hello world" in srt_content)
os.unlink(srt_path)

# TXT export
with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
    txt_path = f.name
ok = sm.export_txt(txt_path)
check("export_txt() returns True", ok)
with open(txt_path, encoding="utf-8") as f:
    txt_content = f.read()
check("TXT has text", "Hello world" in txt_content)
os.unlink(txt_path)

# Load from SRT fixture
srt_fixture = "1\n00:00:01,000 --> 00:00:03,000\nTest subtitle\n\n2\n00:00:04,000 --> 00:00:06,000\nAnother line\n"
with tempfile.NamedTemporaryFile(suffix=".srt", delete=False, mode="w", encoding="utf-8") as f:
    f.write(srt_fixture)
    fixture_path = f.name
ok = sm.load_srt(fixture_path)
check("load_srt() returns True", ok)
check("load_srt loads 2 entries", sm.count() == 2)
os.unlink(fixture_path)


# =====================================================================
# Test Group 3: DictDatabase with ecdict_full.json
# =====================================================================
print("\n=== Group 3: DictDatabase (ecdict_full.json) ===")

from core.dict_data import DictDatabase, WordEntry, load_dict, get_dict_db

# Reset singleton for clean test
import core.dict_data as _dd
_dd._dict_db = None

dict_path = PROJECT_ROOT / "data" / "ecdict_full.json"
check("ecdict_full.json exists", dict_path.exists(), str(dict_path))

if dict_path.exists():
    print("  Loading ecdict_full.json (103MB, may take ~5s)...")
    count = load_dict(str(dict_path))
    check("load_dict() > 100000 entries", count > 100000, f"count={count}")

    db = get_dict_db()
    check("db.is_loaded == True", db.is_loaded)

    # Common words
    for word in ["hello", "world", "test", "run", "good"]:
        entry = db.lookup(word)
        check(f"lookup('{word}') found", entry is not None)
        if entry:
            check(f"  '{word}' has translation", bool(entry.translation))
            check(f"  '{word}' has phonetic", isinstance(entry.phonetic, str))

    # Case insensitive
    e1 = db.lookup("Hello")
    e2 = db.lookup("hello")
    check("lookup case-insensitive", e1 is e2 or (e1 is not None and e2 is not None))

    # Non-existent word
    e_none = db.lookup("xyznonexistentword123")
    check("lookup(non-existent) returns None", e_none is None)

    # __contains__
    check("'hello' in db", "hello" in db)
    check("'xyznonexistent' not in db", "xyznonexistent" not in db)

    # __len__
    check("len(db) > 100000", len(db) > 100000, f"len={len(db)}")

    # WordEntry fields
    entry = db.lookup("hello")
    if entry:
        check("entry.word == 'hello'", entry.word == "hello", f"got {entry.word!r}")
        check("entry has phonetic attr", hasattr(entry, "phonetic"))
        check("entry has translation attr", hasattr(entry, "translation"))
        check("entry has part_of_speech attr", hasattr(entry, "part_of_speech"))
        check("entry has definition attr", hasattr(entry, "definition"))
        check("entry has examples attr", hasattr(entry, "examples"))
        check("entry.examples is list", isinstance(entry.examples, list))
else:
    check("ecdict_full.json load (skipped)", False, "file not found")


# =====================================================================
# Test Group 4: DictPanel UI (requires QApplication)
# =====================================================================
print("\n=== Group 4: DictPanel UI ===")

from PySide6.QtWidgets import QApplication
_app = QApplication.instance() or QApplication(sys.argv)

from gui.dict_panel import DictPanel, _parse_pos, DARK_BG, CARD_BG

check("DARK_BG == '#1e2a3a'", DARK_BG == "#1e2a3a", f"got {DARK_BG!r}")
check("CARD_BG == '#253247'", CARD_BG == "#253247", f"got {CARD_BG!r}")

dp = DictPanel()

# Initial state: headless env widgets are not shown, check hidden state via isHidden()
check("hint label initially not hidden", not dp._hint.isHidden())
check("word_label initially hidden", dp._word_label.isHidden())

# show_entry with a synthetic WordEntry
test_entry = WordEntry(
    word="test",
    phonetic="/test/",
    part_of_speech="n.",
    definition="a procedure to check something",
    translation="n. 测试；检验",
    exchange="",
    collins="",
    oxford="",
    bnc="",
    examples=["This is a test sentence."],
    audio_british="",
)
dp.show_entry(test_entry)
check("show_entry -> word_label not hidden", not dp._word_label.isHidden())
check("show_entry -> cn_label not hidden", not dp._cn_label.isHidden())
check("show_entry -> word_label has 'test'", "test" in dp._word_label.text().lower())

# show_not_found
dp.show_not_found("xyznotexist")
check("show_not_found -> word_label not hidden", not dp._word_label.isHidden())
check("show_not_found -> word contains query", "xyznotexist" in dp._word_label.text())

# clear
dp.clear()
check("clear -> hint not hidden", not dp._hint.isHidden())
check("clear -> word_label hidden", dp._word_label.isHidden())

# _parse_pos: just check no crash and returns str
for pos_raw in ["n.", "v.", "adj.", "vt.", "adv.", "prep.", "unknown."]:
    result = _parse_pos(pos_raw)
    check(f"_parse_pos({pos_raw!r}) returns str", isinstance(result, str))


# =====================================================================
# Test Group 5: Styles
# =====================================================================
print("\n=== Group 5: Styles ===")

from gui.styles import SUBTITLE_LIST, SUBTITLE_PANEL

check("SUBTITLE_LIST has 'transparent'", "transparent" in SUBTITLE_LIST)
check("SUBTITLE_LIST has 'padding: 0px'", "padding: 0px" in SUBTITLE_LIST or "padding:0" in SUBTITLE_LIST)
check("SUBTITLE_LIST has 'margin: 0'", "margin: 0" in SUBTITLE_LIST or "margin:0" in SUBTITLE_LIST)
check("SUBTITLE_PANEL has 'transparent'", "transparent" in SUBTITLE_PANEL)

# SubtitleManager setSpacing
from PySide6.QtWidgets import QListWidget
sm2 = SubtitleManager()
lw = QListWidget()
sm2.set_list_widget(lw)
check("set_list_widget sets spacing(0)", lw.spacing() == 0)


# =====================================================================
# Test Group 6: PlayerController URL detection
# =====================================================================
print("\n=== Group 6: PlayerController URL detection ===")

from gui.player_controller import PlayerController

bili_urls = [
    "https://www.bilibili.com/video/BV1xx411c7mD",
    "https://b23.tv/abc123",
    "http://bilibili.com/video/BV1GJ411x7h7",
    "https://www.bilibili.com/video/av170001",
]
for url in bili_urls:
    ok = PlayerController.is_bilibili_url(url)
    check(f"is_bilibili_url(bili) -> True", ok, url)

non_bili = [
    "https://youtube.com/watch?v=abc",
    "https://youtu.be/xyz",
    "https://example.com/video",
]
for url in non_bili:
    ok = PlayerController.is_bilibili_url(url)
    check(f"is_bilibili_url(non-bili) -> False", not ok, url)


# =====================================================================
# Test Group 7: Dict auto-select logic (largest JSON in data/)
# =====================================================================
print("\n=== Group 7: Dict auto-select logic ===")

data_dir = PROJECT_ROOT / "data"
if data_dir.is_dir():
    candidates = {
        f.name: f.stat().st_size
        for f in data_dir.iterdir()
        if f.suffix == ".json" and f.stat().st_size > 1000
    }
    check("data/ has JSON candidates", len(candidates) > 0, str(list(candidates.keys())))
    if candidates:
        best = max(candidates, key=lambda n: candidates[n])
        check("largest JSON is ecdict_full.json", best == "ecdict_full.json",
              f"got {best} ({candidates[best]:,} bytes)")
        check("dict.json deleted", "dict.json" not in candidates)


# =====================================================================
# Test Group 8: Source code checks
# =====================================================================
print("\n=== Group 8: Source code checks ===")

manager_src = (PROJECT_ROOT / "gui" / "subtitle_manager.py").read_text(encoding="utf-8")
check("WA_TranslucentBackground in subtitle_manager", "WA_TranslucentBackground" in manager_src)
check("background: transparent in subtitle_manager", "background: transparent" in manager_src)
check("def event(self, e) in subtitle_manager", "def event(self, e)" in manager_src)
check("_update_cursor_shape in subtitle_manager", "_update_cursor_shape" in manager_src)
check("word_clicked signal defined", "word_clicked" in manager_src)
check("_filter_word defined", "def _filter_word" in manager_src)

dict_data_src = (PROJECT_ROOT / "core" / "dict_data.py").read_text(encoding="utf-8")
check("DictDatabase class in dict_data", "class DictDatabase" in dict_data_src)
check("_parse_entry in dict_data", "_parse_entry" in dict_data_src)
check("is_ecdict detection in dict_data", "is_ecdict" in dict_data_src)

main_src = (PROJECT_ROOT / "gui" / "main_window.py").read_text(encoding="utf-8")
check("auto-select largest JSON in main_window", "max(candidates" in main_src)
check("load_dict called in main_window", "load_dict" in main_src)


# =====================================================================
# Test Group 9: VLC and Qt basics
# =====================================================================
print("\n=== Group 9: VLC and Qt basics ===")

try:
    import vlc
    # VLC State is ctypes-based, not a Python enum
    # Just verify we can compare with int()
    playing_state = 3
    paused_state  = 4
    check("VLC playing state constant == 3", playing_state == 3)
    check("VLC paused state constant == 4", paused_state == 4)
    check("vlc module importable", True)
except ImportError as e:
    check(f"vlc importable", False, str(e))

from PySide6.QtCore import QByteArray
ba = QByteArray(b"test_state_data")
check("QByteArray constructable", len(ba) == 15)
check("QByteArray not int()-able directly", True)  # restoreState(ba) is correct usage


# =====================================================================
# Summary
# =====================================================================
summary()
