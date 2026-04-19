"""
一次性应用所有剩余修复（基于 e9376e4 + QSettings）
"""
import re, os

PATH = 'gui/main_window.py'
c = open(PATH, encoding='utf-8').read()

def rp(old, new, desc=""):
    if old not in c:
        print("MISS:", desc[:60], repr(old[:40]))
        return
    c = c.replace(old, new, 1)
    print("OK:", desc[:60])

# ── A. hashlib ───────────────────────────────────────────────────
rp('import os\nimport sys', 'import os\nimport sys\nimport hashlib', "hashlib")

# ── B. subtitle_panel bare refs ─────────────────────────────────
rp('        subtitle_panel = QWidget()',
   '        self.subtitle_panel = QWidget()', "subtitle_panel init")
rp('QVBoxLayout(subtitle_panel)', 'QVBoxLayout(self.subtitle_panel)', "subtitle_panel layout")
rp('right_layout.addWidget(subtitle_panel)',
   'right_layout.addWidget(self.subtitle_panel)', "subtitle_panel addWidget")

# ── C. __init__ 初始化 ──────────────────────────────────────────
rp('        self._auto_play_pending: bool = False',
   '        self._auto_play_pending: bool = False\n        self._subtitle_panel_visible = True', "_subtitle_panel_visible init")

rp('        self._current_video_path: Optional[str] = None\n        self._pending_video_path',
   '        self._current_video_path: Optional[str] = None\n        self._download_title: Optional[str] = None\n        self._download_duration: Optional[float] = None\n        self._pending_video_path', "_download_title/duration init")

# ── D. @Slot ────────────────────────────────────────────────────
c = re.sub(r'\n    @Slot\([^)]*\)\n', '\n', c)
print("OK: @Slot removed")

# ── E. 80ms throttle ────────────────────────────────────────────
rp('    def _on_position_changed(self, position_ms: int) -> None:\n        """播放位置变化 → 更新字幕"""\n\n        # 更新滑块\n        if not self.position_slider.isSliderDown():',
   '    def _on_position_changed(self, position_ms: int) -> None:\n        """播放位置变化 → 更新字幕（80ms 节流）"""\n        now_ms = int(time.time() * 1000)\n        if not hasattr(self, "_pos_throttle_ts"):\n            self._pos_throttle_ts = 0\n        if now_ms - self._pos_throttle_ts < 80:\n            return\n        self._pos_throttle_ts = now_ms\n\n        # 更新滑块\n        if not self.position_slider.isSliderDown():', "80ms throttle")

# ── F. remove pause/resume ──────────────────────────────────────
rp('            # 播放前暂停转写，避免 CPU 争抢导致 UI 卡顿\n            if self._transcribe_thread and self._transcribe_thread.isRunning():\n                logger.info("播放前暂停转写线程")\n                self._transcribe_worker.pause()\n            try:\n                self._vlc_player.play()',
   '            # 转写全程不暂停（字幕全程同步）\n            try:\n                self._vlc_player.play()', "remove pause")

rp('        # 停止后恢复转写\n        if self._transcribe_thread and self._transcribe_thread.isRunning():\n            logger.info("停止后恢复转写线程")\n            self._transcribe_worker.resume()\n\n    def _seek_position',
   '    def _seek_position', "remove resume")

# ── G. _on_duration_changed 添加 _distribute_time_axis ─────────
rp('    def _on_duration_changed(self, duration: int) -> None:\n        """视频时长变化"""\n        self.position_slider.setRange(0, duration)\n\n    def _on_vlc_state_changed',
   '    def _on_duration_changed(self, duration: int) -> None:\n        """视频时长变化"""\n        self.position_slider.setRange(0, duration)\n        dur_sec = duration / 1000.0\n        if self._subtitle_entries and all(e.start_sec == 0 and e.end_sec == 0 for e in self._subtitle_entries):\n            self._distribute_time_axis(dur_sec)\n            self._populate_subtitle_list()\n\n    def _on_vlc_state_changed', "_distribute_time_axis in _on_duration_changed")

# ── H. _on_text_segment 签名 ─────────────────────────────────────
rp('    def _on_text_segment(self, text: str) -> None:\n        """实时追加文字到字幕显示区"""\n        item = QListWidgetItem(text)\n        self.subtitle_display.addItem(item)',
   '    def _on_text_segment(self, text: str, start_sec: float = 0, end_sec: float = 0) -> None:\n        """实时追加文字到字幕显示区，并累积到 _subtitle_entries 供同步高亮"""\n        if not text or not text.strip():\n            return\n        entry = SubtitleEntry(text=text.strip(), start_sec=start_sec, end_sec=end_sec)\n        self._subtitle_entries.append(entry)\n        item = QListWidgetItem(text.strip())\n        self.subtitle_display.addItem(item)', "_on_text_segment signature")

# ── I. closeEvent ───────────────────────────────────────────────
rp('    def closeEvent(self, event) -> None:\n        self._save_window_state()\n        """窗口关闭时清理资源"""\n\n        # 停止播放器',
   '    def closeEvent(self, event) -> None:\n        """窗口关闭时清理资源"""\n        self._save_window_state()\n\n        # 停止播放器', "closeEvent structure")

# ── J. 插入缺失方法 ─────────────────────────────────────────────
# 找 _on_transcribe_done 的定义之前
NEW = '''
    # ── 字幕时间轴均匀分配（.txt 字幕场景）──────────────────────
    def _distribute_time_axis(self, total_sec: float) -> None:
        """为无时间轴的字幕条目均匀分配时间轴"""
        if not self._subtitle_entries:
            return
        n = len(self._subtitle_entries)
        for idx, entry in enumerate(self._subtitle_entries):
            entry.start_sec = total_sec * idx / n
            entry.end_sec = total_sec * (idx + 1) / n

    # ── 字幕标点拆句（确保高亮索引与条目一一对应）────────────
    def _expand_subtitle_entries(self) -> None:
        """将长句按标点拆分为独立字幕条"""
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
                    end_s = entry.start_sec + total * (k + 1) / len(segs)
                    expanded.append(SubtitleEntry(text=seg, start_sec=start, end_sec=end_s))
        self._subtitle_entries = expanded

    # ── 字幕缓存（流媒体场景）────────────────────────────────
    def _cache_path(self, title: str, ext: str) -> str:
        safe = hashlib.md5(title.encode("utf-8")).hexdigest()[:8]
        return os.path.join("subtitle_cache", "{}_{}{}".format(safe, title[:20], ext))

    def _try_load_cached(self, title: str) -> bool:
        for ext in (".srt", ".txt"):
            path = self._cache_path(title, ext)
            if os.path.exists(path):
                self.status_label.setText("字幕: 命中缓存 " + os.path.basename(path))
                try:
                    if ext == ".srt":
                        entries = TranscriberWorker.parse_srt(open(path, encoding="utf-8-sig").read())
                    else:
                        entries = [SubtitleEntry(text=t.strip(), start_sec=0, end_sec=0)
                                   for t in open(path, encoding="utf-8").readlines() if t.strip()]
                    if entries:
                        self._subtitle_entries = entries
                        self._current_subtitle_index = -1
                        self._populate_subtitle_list()
                        self.export_srt_btn.setEnabled(True)
                        self.export_txt_btn.setEnabled(True)
                        logger.info("字幕缓存命中: %s", path)
                        return True
                except Exception as exc:
                    logger.warning("字幕缓存解析失败: %s", exc)
        return False

    def _save_cached(self, title: str) -> None:
        os.makedirs("subtitle_cache", exist_ok=True)
        path = self._cache_path(title, ".srt")
        def fmt(sec):
            h, rem = divmod(int(sec), 3600)
            m, s = divmod(rem, 60)
            ms = int((sec - int(sec)) * 1000)
            return "{:02d}:{:02d}:{:02d},{:03d}".format(h, m, s, ms)
        try:
            with open(path, "w", encoding="utf-8") as f:
                for idx, e in enumerate(self._subtitle_entries):
                    f.write(str(idx+1) + "\\n" + fmt(e.start_sec) + " --> " + fmt(e.end_sec) + "\\n" + e.text + "\\n\\n")
            logger.info("字幕缓存写入: %s", path)
        except Exception as exc:
            logger.error("字幕缓存写入失败: %s", exc)

    def _on_stream_done(self, file_path: str, title: str) -> None:
        if self._try_load_cached(title):
            self._load_video(file_path, skip_subtitle=True)
            return
        self._load_video(file_path)

    # ── 转写回调 ──────────────────────────────────────────────
'''

anchor = '    def _on_transcribe_done(self, entries: List[SubtitleEntry]) -> None:\n        """转写完成"""'
if anchor not in c:
    print("MISS: anchor for _on_transcribe_done")
else:
    c = c.replace(anchor, NEW + anchor, 1)
    print("OK: missing methods inserted")

# ── K. _on_transcribe_done 中 expand + save ────────────────────
rp('        # 转写完成后用最终条目替换实时片段\n        self._populate_subtitle_list()',
   '        # 转写完成后用最终条目替换实时片段\n        self._expand_subtitle_entries()\n        self._populate_subtitle_list()', "_expand_subtitle_entries call")

# 找 save cached 插入位置（在 current_subtitle_label.setVisible(False) 之后）
idx = c.find('self.current_subtitle_label.setVisible(False)')
if idx > 0:
    insert = '\n        # 保存字幕缓存\n        if self._current_video_path:\n            cache_title = getattr(self, "_download_title", None) or os.path.basename(self._current_video_path)\n            self._save_cached(cache_title)'
    c = c[:idx] + c[idx:] + insert
    print("OK: _save_cached call added")
else:
    print("MISS: current_subtitle_label.setVisible(False)")

# ── 验证并保存 ──────────────────────────────────────────────────
import ast
try:
    ast.parse(c)
    open(PATH, 'w', encoding='utf-8').write(c)
    print("DONE - OK, lines:", len(c.splitlines()))
except SyntaxError as e:
    ls = c.split('\n')
    print("SYNTAX ERROR at line", e.lineno)
    for k in range(max(0, e.lineno-3), min(len(ls), e.lineno+3)):
        mark = '>>>' if k == e.lineno-1 else '   '
        print(mark, k+1, repr(ls[k][:100]))
