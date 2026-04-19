"""
一次性应用所有修复（基于 e9376e4 基准）
"""
import re

PATH = 'gui/main_window.py'
c = open(PATH, encoding='utf-8').read()
lines = c.split('\n')

def r(old, new):
    global c, lines
    if old not in c:
        print('SKIP (not found):', repr(old[:60]))
        return
    c = c.replace(old, new, 1)
    lines = c.split('\n')
    print('OK:', repr(old[:50]))

# ── 1. subtitle_panel → self.subtitle_panel ────────────────────────
r('        subtitle_panel = QWidget()\n        subtitle_panel.setStyleSheet("""\n            background-color: #FFFFFF;\n            border: 1px solid #FFFFFF;\n            border-radius: 8px;\n        """)\n        subtitle_layout = QVBoxLayout(subtitle_panel)',
  '        self.subtitle_panel = QWidget()\n        self.subtitle_panel.setStyleSheet("""\n            background-color: #FFFFFF;\n            border: 1px solid #FFFFFF;\n            border-radius: 8px;\n        """)\n        subtitle_layout = QVBoxLayout(self.subtitle_panel)')

r('        right_layout.addWidget(subtitle_panel)',
  '        right_layout.addWidget(self.subtitle_panel)')

# ── 2. imports ────────────────────────────────────────────────────
r('import os\nimport sys',
  'import os\nimport sys\nimport hashlib')

r('    QSize,\n)\nfrom PySide6.QtWidgets',
  '    QSize,\n    QSettings,\n)\nfrom PySide6.QtWidgets')

# ── 3. __init__ 初始化 ────────────────────────────────────────────
r('        self._current_video_path: Optional[str] = None\n        self._pending_video_path: Optional[str] = None',
  '        self._current_video_path: Optional[str] = None\n        self._download_title: Optional[str] = None\n        self._download_duration: Optional[float] = None\n        self._pending_video_path: Optional[str] = None')

r('        self._auto_play_pending: bool = False',
  '        self._auto_play_pending: bool = False\n        self._subtitle_panel_visible: bool = True')

# ── 4. 音量+字幕按钮 ──────────────────────────────────────────────
r('        control_layout.addWidget(self.position_slider, stretch=1)\n\n        # 时间标签',
  '        control_layout.addWidget(self.position_slider, stretch=1)\n        self.position_slider.setPageStep(0)\n        self.position_slider.mousePressEvent = lambda e: self._on_slider_click(e, self.position_slider)\n\n        # 时间标签')

r('        control_layout.addWidget(self.time_label)\n\n        video_container_layout.addWidget(control_bar)',
  '        control_layout.addWidget(self.time_label)\n\n        # 音量控制按钮\n        self.volume_down_btn = QPushButton("-" + "")\n        self.volume_down_btn.setFixedSize(26, 26)\n        self.volume_down_btn.setStyleSheet(\n            "QPushButton { background-color: #90CAF9; border: none; border-radius: 4px; color: white; font-size: 14px; font-weight: bold; } QPushButton:hover { background-color: #42A5F5; }"\n        )\n        self.volume_down_btn.clicked.connect(self._adjust_volume_down)\n        self.volume_down_btn.setEnabled(False)\n        control_layout.addWidget(self.volume_down_btn)\n\n        self.volume_slider = QSlider(Qt.Orientation.Horizontal)\n        self.volume_slider.setRange(0, 100)\n        self.volume_slider.setValue(80)\n        self.volume_slider.setFixedWidth(80)\n        self.volume_slider.setEnabled(False)\n        self.volume_slider.setStyleSheet(\n            "QSlider::groove:horizontal { height: 4px; background: #BBDEFB; border-radius: 2px; } QSlider::handle:horizontal { width: 10px; background: #42A5F5; border-radius: 5px; margin: -3px 0; } QSlider::sub-page:horizontal { background: #42A5F5; border-radius: 2px; }"\n        )\n        self.volume_slider.valueChanged.connect(self._on_volume_slider_changed)\n        control_layout.addWidget(self.volume_slider)\n\n        self.volume_up_btn = QPushButton("+" + "")\n        self.volume_up_btn.setFixedSize(26, 26)\n        self.volume_up_btn.setStyleSheet(\n            "QPushButton { background-color: #90CAF9; border: none; border-radius: 4px; color: white; font-size: 14px; font-weight: bold; } QPushButton:hover { background-color: #42A5F5; }"\n        )\n        self.volume_up_btn.clicked.connect(self._adjust_volume_up)\n        self.volume_up_btn.setEnabled(False)\n        control_layout.addWidget(self.volume_up_btn)\n\n        # 字幕开关按钮\n        self.subtitle_toggle_btn = QPushButton("关字幕")\n        self.subtitle_toggle_btn.setFixedHeight(32)\n        self.subtitle_toggle_btn.setStyleSheet(\n            "QPushButton { background-color: #EF5350; border: none; border-radius: 6px; color: white; font-size: 12px; font-weight: bold; } QPushButton:hover { background-color: #E53935; } QPushButton:disabled { background-color: #E8F5E9; color: #A5D6A7; }"\n        )\n        self.subtitle_toggle_btn.clicked.connect(self._toggle_subtitle_display)\n        self.subtitle_toggle_btn.setEnabled(False)\n        control_layout.addWidget(self.subtitle_toggle_btn)\n\n        video_container_layout.addWidget(control_bar)')

# ── 5. 视频加载后启用音量按钮 ──────────────────────────────────
r('        self.position_slider.setEnabled(True)\n\n        title = os.path.splitext(os.path.basename(file_path))[0]',
  '        self.position_slider.setEnabled(True)\n        self.volume_slider.setEnabled(True)\n        self.volume_up_btn.setEnabled(True)\n        self.volume_down_btn.setEnabled(True)\n        self.subtitle_toggle_btn.setEnabled(True)\n\n        title = os.path.splitext(os.path.basename(file_path))[0]')

# ── 6. _on_position_changed 添加80ms节流 ────────────────────────
r('    def _on_position_changed(self, position_ms: int) -> None:\n        """播放位置变化 → 更新字幕"""\n\n        # 更新滑块\n        if not self.position_slider.isSliderDown():',
  '    def _on_position_changed(self, position_ms: int) -> None:\n        """播放位置变化 → 更新字幕（80ms 节流）"""\n        now_ms = int(time.time() * 1000)\n        if not hasattr(self, "_pos_throttle_ts"):\n            self._pos_throttle_ts = 0\n        if now_ms - self._pos_throttle_ts < 80:\n            return\n        self._pos_throttle_ts = now_ms\n\n        # 更新滑块\n        if not self.position_slider.isSliderDown():')

# ── 7. _on_duration_changed 添加 _distribute_time_axis ──────────
r('    def _on_duration_changed(self, duration: int) -> None:\n        """视频时长变化"""\n        self.position_slider.setRange(0, duration)\n\n    def _on_vlc_state_changed',
  '    def _on_duration_changed(self, duration: int) -> None:\n        """视频时长变化"""\n        self.position_slider.setRange(0, duration)\n        dur_sec = duration / 1000.0\n        if self._subtitle_entries and all(e.start_sec == 0 and e.end_sec == 0 for e in self._subtitle_entries):\n            self._distribute_time_axis(dur_sec)\n            self._populate_subtitle_list()\n\n    def _on_vlc_state_changed')

# ── 8. 移除 pause/resume ──────────────────────────────────────────
r('            # 播放前暂停转写，避免 CPU 争抢导致 UI 卡顿\n            if self._transcribe_thread and self._transcribe_thread.isRunning():\n                logger.info("播放前暂停转写线程")\n                self._transcribe_worker.pause()\n            try:\n                self._vlc_player.play()',
  '            # 转写全程不暂停（字幕全程同步）\n            try:\n                self._vlc_player.play()')

r('        # 停止后恢复转写\n        if self._transcribe_thread and self._transcribe_thread.isRunning():\n            logger.info("停止后恢复转写线程")\n            self._transcribe_worker.resume()\n\n    def _seek_position',
  '    def _seek_position')

# ── 9. @Slot 装饰器 ───────────────────────────────────────────────
c = re.sub(r'\n    @Slot\([^)]*\)\n', '\n', c)
lines = c.split('\n')
print('OK: @Slot removed')

# ── 10. 插入缺失方法 ──────────────────────────────────────────────
NEW_METHODS = '''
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
        """从字幕缓存加载，命中则跳过转写"""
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
        """转写完成后保存字幕到缓存"""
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
        """流媒体下载完成回调"""
        if self._try_load_cached(title):
            self._load_video(file_path, skip_subtitle=True)
            return
        self._load_video(file_path)

    # ── 转写回调 ──────────────────────────────────────────────
'''

anchor = '    @Slot(list)\n    def _on_transcribe_done(self, entries: List[SubtitleEntry]) -> None:\n        """转写完成"""'
if anchor in c:
    c = c.replace(anchor, NEW_METHODS + '    def _on_transcribe_done(self, entries: List[SubtitleEntry]) -> None:\n        """转写完成"""', 1)
    print('OK: missing methods inserted')
else:
    # 没有 @Slot，试试不用 @Slot 的版本
    anchor2 = '    def _on_transcribe_done(self, entries: List[SubtitleEntry]) -> None:\n        """转写完成"""'
    if anchor2 in c:
        c = c.replace(anchor2, NEW_METHODS + '    def _on_transcribe_done(self, entries: List[SubtitleEntry]) -> None:\n        """转写完成"""', 1)
        print('OK: missing methods inserted (no @Slot)')
    else:
        print('ERROR: anchor not found for missing methods')

# ── 11. _on_transcribe_done 中添加 expand + save_cached ─────────
r('        # 转写完成后用最终条目替换实时片段\n        self._populate_subtitle_list()',
  '        # 转写完成后用最终条目替换实时片段\n        self._expand_subtitle_entries()\n        self._populate_subtitle_list()')

r('        # 字幕只在播放中显示，下载/转写完成后暂不显示（等用户点播放）\n        self.current_subtitle_label.setVisible(False)\n\n    def _on_transcribe_error',
  '        # 字幕只在播放中显示，下载/转写完成后暂不显示（等用户点播放）\n        self.current_subtitle_label.setVisible(False)\n\n        # 保存字幕缓存（流媒体场景）\n        if self._current_video_path:\n            cache_title = getattr(self, "_download_title", None) or os.path.basename(self._current_video_path)\n            self._save_cached(cache_title)\n\n    def _on_transcribe_error')

# ── 12. closeEvent 结构（_save_window_state 在 event.accept 前）──
# 确认 _save_window_state 调用在 event.accept() 之前（已有则跳过）
r('    def closeEvent(self, event) -> None:\n        self._save_window_state()\n        """窗口关闭时清理资源"""\n\n        # 停止播放器',
  '    def closeEvent(self, event) -> None:\n        """窗口关闭时清理资源"""\n        self._save_window_state()\n\n        # 停止播放器')

# ── 13. _on_text_segment 签名修复 ────────────────────────────────
r('    def _on_text_segment(self, text: str) -> None:\n        """实时追加文字到字幕显示区"""\n        item = QListWidgetItem(text)\n        self.subtitle_display.addItem(item)',
  '    def _on_text_segment(self, text: str, start_sec: float = 0, end_sec: float = 0) -> None:\n        """实时追加文字到字幕显示区，并累积到 _subtitle_entries 供同步高亮"""\n        if not text or not text.strip():\n            return\n        entry = SubtitleEntry(text=text.strip(), start_sec=start_sec, end_sec=end_sec)\n        self._subtitle_entries.append(entry)\n        item = QListWidgetItem(text.strip())\n        self.subtitle_display.addItem(item)')

# ── 验证 ────────────────────────────────────────────────────────
import ast
try:
    ast.parse(c)
    open(PATH, 'w', encoding='utf-8').write(c)
    print('DONE - syntax OK, lines:', len(c.splitlines()))
except SyntaxError as e:
    ls = c.split('\n')
    print('SYNTAX ERROR at line', e.lineno)
    for k in range(max(0, e.lineno-3), min(len(ls), e.lineno+3)):
        mark = '>>>' if k == e.lineno-1 else '   '
        print(mark, k+1, repr(ls[k][:100]))
