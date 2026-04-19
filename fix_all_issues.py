"""
修复 main_window.py 所有审计问题
"""
import ast, re, hashlib

PATH = 'gui/main_window.py'
src = open(PATH, encoding='utf-8').read()
lines = src.split('\n')

changes = []

# ═══════════════════════════════════════════════════════════════
# A. 添加缺失 import
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if 'from PySide6.QtCore import (' in l and 'QPoint' not in l:
        # 在 QSize, 后面加 QPoint
        lines[i] = l.replace('    QSize,', '    QSize,\n    QPoint,')
        changes.append(f'[A] QPoint import at line {i+1}')
        break

# hashlib 已有（直接 import hashlib）
if 'import hashlib' not in src:
    # 插到 import os 之后
    for i, l in enumerate(lines):
        if l.strip() == 'import os':
            lines[i+1] = 'import hashlib\n' + lines[i+1]
            changes.append(f'[A] hashlib import at line {i+2}')
            break

# ═══════════════════════════════════════════════════════════════
# B. _download_title / _download_duration 在 __init__ 初始化
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if '_current_video_path: Optional[str] = None' in l:
        lines.insert(i+1, '        self._download_title: Optional[str] = None')
        lines.insert(i+2, '        self._download_duration: Optional[float] = None')
        changes.append(f'[B] _download_title/_download_duration init at line {i+2}')
        break

# ═══════════════════════════════════════════════════════════════
# C. _subtitle_panel_visible 初始化
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if '_auto_play_pending: bool = False' in l:
        lines.insert(i+1, '        self._subtitle_panel_visible = True  # 字幕区默认可见')
        changes.append(f'[C] _subtitle_panel_visible init at line {i+2}')
        break

# ═══════════════════════════════════════════════════════════════
# D. subtitle_panel 裸引用修复（局部变量 → self.）
# ═══════════════════════════════════════════════════════════════
# 找到 subtitle_panel 的定义并改 self.
for i, l in enumerate(lines):
    if 'subtitle_layout = QVBoxLayout(subtitle_panel)' in l:
        lines[i] = 'subtitle_layout = QVBoxLayout(self.subtitle_panel)'
        changes.append(f'[D1] subtitle_panel → self.subtitle_panel at line {i+1}')
    if 'right_layout.addWidget(subtitle_panel)' in l:
        lines[i] = 'right_layout.addWidget(self.subtitle_panel)'
        changes.append(f'[D2] right_layout.addWidget at line {i+1}')

# ═══════════════════════════════════════════════════════════════
# E. closeEvent 结构修复（_save_window_state 在 """ 之前）
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if '    def closeEvent(self, event) -> None:' in l:
        # 找下一行
        j = i + 1
        # 删除 _save_window_state() 那行（它在方法体内的第一行，但应该在最后）
        while j < len(lines):
            stripped = lines[j].strip()
            if stripped == 'self._save_window_state()':
                lines[j] = None  # 标记删除
                changes.append(f'[E1] remove misplaced _save_window_state at line {j+1}')
                break
            if stripped.startswith('"""') or stripped.startswith('def ') or stripped.startswith('class '):
                break
            j += 1
        break

# 删除 None 行
lines = [l for l in lines if l is not None]

# ═══════════════════════════════════════════════════════════════
# F. _save_window_state 加到 closeEvent 末尾
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if '    def closeEvent(self, event) -> None:' in l:
        # 找方法结束（下一个 def/class）
        j = i + 1
        while j < len(lines):
            stripped = lines[j].strip()
            if stripped.startswith('def ') and 'closeEvent' not in lines[j]:
                break
            j += 1
        # 在 event.accept() 之后插入 _save_window_state
        for k in range(i, j):
            if lines[k].strip() == 'event.accept()':
                indent = '        '
                lines.insert(k, indent + 'self._save_window_state()')
                changes.append(f'[F] _save_window_state added at line {k+2}')
                break
        break

# ═══════════════════════════════════════════════════════════════
# G. _position_subtitle_label 调用（在 resizeEvent 中）
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if 'QTimer.singleShot(10, self._position_subtitle_label)' in l:
        lines[i] = lines[i].replace(
            'QTimer.singleShot(10, self._position_subtitle_label)',
            'QTimer.singleShot(10, self._position_subtitle_label)\n'
        )
        changes.append(f'[G] _position_subtitle_label call at line {i+1}')
        break

# ═══════════════════════════════════════════════════════════════
# H. 进度条点击事件绑定（在 position_slider 创建后）
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if 'control_layout.addWidget(self.position_slider, stretch=1)' in l:
        # 下一行插入 setPageStep 和 mousePressEvent 覆盖
        lines.insert(i+1, '        self.position_slider.setPageStep(0)')
        lines.insert(i+2, '        self.position_slider.mousePressEvent = lambda e: self._on_slider_click(e, self.position_slider)')
        changes.append(f'[H] slider click handler at line {i+2}')
        break

# ═══════════════════════════════════════════════════════════════
# I. 音量和字幕按钮（control_layout 末尾添加）
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if 'control_layout.addWidget(self.time_label)' in l:
        vol_code = '''        # 音量控制
        volume_layout = QHBoxLayout()
        volume_layout.setSpacing(4)
        self.volume_down_btn = QPushButton("-")
        self.volume_down_btn.setFixedSize(26, 26)
        self.volume_down_btn.setStyleSheet(
            "QPushButton { background-color: #90CAF9; border: none; border-radius: 4px; "
            "color: white; font-size: 14px; font-weight: bold; } "
            "QPushButton:hover { background-color: #42A5F5; } "
            "QPushButton:disabled { background-color: #E3F2FD; color: #90CAF9; }"
        )
        self.volume_down_btn.clicked.connect(self._adjust_volume_down)
        self.volume_down_btn.setEnabled(False)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(80)
        self.volume_slider.setFixedWidth(80)
        self.volume_slider.setEnabled(False)
        self.volume_slider.setStyleSheet(
            "QSlider::groove:horizontal { height: 4px; background: #BBDEFB; border-radius: 2px; } "
            "QSlider::handle:horizontal { width: 10px; background: #42A5F5; border-radius: 5px; margin: -3px 0; } "
            "QSlider::sub-page:horizontal { background: #42A5F5; border-radius: 2px; }"
        )
        self.volume_slider.valueChanged.connect(self._on_volume_slider_changed)
        self.volume_up_btn = QPushButton("+")
        self.volume_up_btn.setFixedSize(26, 26)
        self.volume_up_btn.setStyleSheet(
            "QPushButton { background-color: #90CAF9; border: none; border-radius: 4px; "
            "color: white; font-size: 14px; font-weight: bold; } "
            "QPushButton:hover { background-color: #42A5F5; } "
            "QPushButton:disabled { background-color: #E3F2FD; color: #90CAF9; }"
        )
        self.volume_up_btn.clicked.connect(self._adjust_volume_up)
        self.volume_up_btn.setEnabled(False)
        volume_layout.addWidget(self.volume_down_btn)
        volume_layout.addWidget(self.volume_slider)
        volume_layout.addWidget(self.volume_up_btn)
        control_layout.addLayout(volume_layout)
        self.subtitle_toggle_btn = QPushButton("关字幕")
        self.subtitle_toggle_btn.setFixedHeight(32)
        self.subtitle_toggle_btn.setStyleSheet(
            "QPushButton { background-color: #EF5350; border: none; border-radius: 6px; "
            "color: white; font-size: 12px; font-weight: bold; } "
            "QPushButton:hover { background-color: #E53935; } "
            "QPushButton:disabled { background-color: #E8F5E9; color: #A5D6A7; }"
        )
        self.subtitle_toggle_btn.clicked.connect(self._toggle_subtitle_display)
        self.subtitle_toggle_btn.setEnabled(False)
        self.subtitle_toggle_btn.setVisible(False)
        self.subtitle_panel.setVisible(True)
        control_layout.addWidget(self.subtitle_toggle_btn)
'''
        lines = lines[:i+1] + vol_code.split('\n') + lines[i+1:]
        changes.append(f'[I] volume + subtitle buttons at line {i+2}')
        break

# ═══════════════════════════════════════════════════════════════
# J. 视频加载后启用音量/字幕按钮
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if 'self.position_slider.setEnabled(True)' in l and l.strip() == 'self.position_slider.setEnabled(True)':
        if i+1 < len(lines) and 'title = os.path.splitext' in lines[i+1]:
            lines.insert(i+1, '        if hasattr(self, "volume_slider"): self.volume_slider.setEnabled(True)')
            lines.insert(i+2, '        if hasattr(self, "volume_up_btn"): self.volume_up_btn.setEnabled(True)')
            lines.insert(i+3, '        if hasattr(self, "volume_down_btn"): self.volume_down_btn.setEnabled(True)')
            lines.insert(i+4, '        if hasattr(self, "subtitle_toggle_btn"): self.subtitle_toggle_btn.setEnabled(True)')
            changes.append(f'[J] enable buttons at line {i+2}')
        break

# ═══════════════════════════════════════════════════════════════
# K. 移除 current_subtitle_label 叠加显示（改用列表高亮）
#  - 保留列表高亮，但去掉叠加 label 的显示逻辑
# ═══════════════════════════════════════════════════════════════
# 找到 current_subtitle_label 定义区，注释掉 visible 相关逻辑
# 在 _on_position_changed 中：不再更新 current_subtitle_label.setText
# 但为了避免 AttributeError，保留 label（只是不显示在视频上）
# 实际上，current_subtitle_label.label 叠加在视频上 = 蓝色悬浮字幕块
# 历史要求是移除它，改用纯列表高亮

# 策略：在 _setup_ui 中，注释掉叠加 label 的创建
for i, l in enumerate(lines):
    if 'self.current_subtitle_label = QLabel("")' in l:
        # 注释掉整个 label 创建块
        lines[i] = '        # [已禁用] 叠加字幕标签（改用列表高亮）\n' + \
                   '        self.current_subtitle_label = QLabel("")'
        changes.append(f'[K1] comment overlay label at line {i+1}')
    if 'self.current_subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)' in l:
        lines[i] = '        # ' + l
        changes.append(f'[K2] comment label alignment at line {i+1}')
    if 'background-color: rgba(0, 0, 0, 180)' in l:
        lines[i] = '        # ' + l
        changes.append(f'[K3] comment label stylesheet at line {i+1}')
    if 'self.current_subtitle_label.setWordWrap(True)' in l:
        lines[i] = '        # ' + l
    if 'self.current_subtitle_label.setVisible(False)' in l and 'self.current_subtitle_label.setVisible(False)' in l:
        lines[i] = '        # ' + l
    if 'self.current_subtitle_label.setParent(self._video_stack)' in l:
        lines[i] = '        # ' + l
    if 'self.current_subtitle_label.setFont(QFont("Microsoft YaHei", 15, QFont.Weight.Bold))' in l:
        lines[i] = '        # ' + l

# 在 _on_position_changed 中：移除 label.setText 和 label.setVisible 调用
# 替换逻辑：只高亮列表，不更新叠加 label
for i, l in enumerate(lines):
    if 'self.current_subtitle_label.setText(entry.text)' in l:
        lines[i] = '                # 叠加字幕已禁用（改用列表高亮）'
        changes.append(f'[K4] remove label.setText at line {i+1}')
    if 'self.current_subtitle_label.setVisible(True)' in l and '_highlight_subtitle_row' not in lines[i-1] if i > 0 else True:
        # 找上下文：这是叠加 label 的显示
        lines[i] = '                    # [已禁用] 叠加字幕'
        changes.append(f'[K5] remove label.setVisible at line {i+1}')
    if 'self.current_subtitle_label.adjustSize()' in l:
        lines[i] = '                    # [已禁用] adjustSize'
    if 'self.current_subtitle_label.setVisible(False)' in l:
        lines[i] = '                # [已禁用] 叠加字幕隐藏'

# ═══════════════════════════════════════════════════════════════
# L. _on_position_changed 添加 80ms 节流
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if 'def _on_position_changed(self, position_ms: int) -> None:' in l:
        # 在方法体第一行添加节流
        indent = '        '
        lines.insert(i+1, indent + 'self._sync_last_pos_ms = getattr(self, "_sync_last_pos_ms", None) or 0')
        lines.insert(i+2, indent + 'if position_ms == self._sync_last_pos_ms: return')
        lines.insert(i+3, indent + 'self._sync_last_pos_ms = position_ms')
        lines.insert(i+4, indent + 'now = int(time.time() * 1000)')
        lines.insert(i+5, indent + 'if not hasattr(self, "_sync_throttle_ts"): self._sync_throttle_ts = 0')
        lines.insert(i+6, indent + 'if now - self._sync_throttle_ts < 80: return')
        lines.insert(i+7, indent + 'self._sync_throttle_ts = now')
        changes.append(f'[L] 80ms throttle at line {i+2}')
        break

# ═══════════════════════════════════════════════════════════════
# M. 插入缺失方法（在 closeEvent 之前）
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if '    def closeEvent(self, event) -> None:' in l:
        new_methods = '''
    # ── 字幕时间轴均匀分配（.txt 无时间轴场景）─────────────────
    def _distribute_time_axis(self, total_sec: float) -> None:
        """为无时间轴的字幕条目均匀分配时间轴"""
        if not self._subtitle_entries:
            return
        n = len(self._subtitle_entries)
        for idx, entry in enumerate(self._subtitle_entries):
            entry.start_sec = total_sec * idx / n
            entry.end_sec = total_sec * (idx + 1) / n

    # ── 字幕标点拆句（确保高亮索引与条目一一对应）─────────────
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
                seg_len = len(segs)
                for k, seg in enumerate(segs):
                    start = entry.start_sec + total * k / seg_len
                    end_s = entry.start_sec + total * (k + 1) / seg_len
                    expanded.append(SubtitleEntry(text=seg, start_sec=start, end_sec=end_s))
        self._subtitle_entries = expanded

    # ── 字幕缓存（流媒体场景）─────────────────────────────────
    def _cache_path(self, title: str, ext: str) -> str:
        """字幕缓存文件路径"""
        safe = hashlib.md5(title.encode("utf-8")).hexdigest()[:8]
        return os.path.join("subtitle_cache", f"{safe}_{title[:20]}{ext}")

    def _try_load_cached(self, title: str) -> bool:
        """从字幕缓存加载，命中则跳过转写"""
        for ext in (".srt", ".txt"):
            path = self._cache_path(title, ext)
            if os.path.exists(path):
                self.status_label.setText(f"字幕: 命中缓存 {os.path.basename(path)}")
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
            return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
        try:
            with open(path, "w", encoding="utf-8") as f:
                for idx, e in enumerate(self._subtitle_entries):
                    f.write(f"{idx+1}\\n{fmt(e.start_sec)} --> {fmt(e.end_sec)}\\n{e.text}\\n\\n")
            logger.info("字幕缓存写入: %s", path)
        except Exception as exc:
            logger.error("字幕缓存写入失败: %s", exc)

    def _on_stream_done(self, file_path: str, title: str) -> None:
        """流媒体下载完成回调"""
        if self._try_load_cached(title):
            self._load_video(file_path, skip_subtitle=True)
            return
        self._load_video(file_path)

'''
        lines = lines[:i] + new_methods.split('\n') + lines[i:]
        changes.append(f'[M] missing methods at line {i+1}')
        break

# ═══════════════════════════════════════════════════════════════
# N. _on_transcribe_done 中保存缓存
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if 'if saved:' in l and i > 800:
        # 在自动保存 SRT/TXT 块之后插入缓存保存
        lines.insert(i+1, '            # 保存字幕缓存（流媒体场景）')
        lines.insert(i+2, '            if hasattr(self, "_current_video_path") and self._current_video_path:')
        lines.insert(i+3, '                cache_title = getattr(self, "_download_title", None) or os.path.basename(self._current_video_path)')
        lines.insert(i+4, '                self._save_cached(cache_title)')
        changes.append(f'[N] save cached at line {i+2}')
        break

# ═══════════════════════════════════════════════════════════════
# O. _on_duration_changed 中调用 _distribute_time_axis
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if '    def _on_duration_changed(self, duration: int) -> None:' in l:
        # 在方法体内添加时间轴检测
        lines.insert(i+1, '        # 检测全零时间轴（.txt 字幕场景），自动分配')
        lines.insert(i+2, '        dur_sec = duration / 1000.0')
        lines.insert(i+3, '        if self._subtitle_entries and all(e.start_sec == 0 and e.end_sec == 0 for e in self._subtitle_entries):')
        lines.insert(i+4, '            self._distribute_time_axis(dur_sec)')
        lines.insert(i+5, '            self._populate_subtitle_list()')
        changes.append(f'[O] distribute_time_axis at line {i+2}')
        break

# ═══════════════════════════════════════════════════════════════
# P. _toggle_playback / _stop_playback 去掉 pause/resume
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if 'self._transcribe_worker.pause()' in l:
        lines[i] = '            # [已禁用] 播放不暂停转写（字幕全程同步）'
        changes.append(f'[P1] remove pause at line {i+1}')
    if 'self._transcribe_worker.resume()' in l:
        lines[i] = '            # [已禁用] 停止不恢复转写'
        changes.append(f'[P2] remove resume at line {i+1}')

# ═══════════════════════════════════════════════════════════════
# Q. 移除 @Slot 装饰器
# ═══════════════════════════════════════════════════════════════
new_lines = []
skip_next = False
for l in lines:
    if skip_next:
        skip_next = False
        continue
    stripped = l.strip()
    if stripped.startswith('@Slot'):
        skip_next = True
        changes.append(f'[Q] removed @Slot at line {lines.index(l)+1}')
        continue
    new_lines.append(l)
lines = new_lines

# ═══════════════════════════════════════════════════════════════
# 验证 & 保存
# ═══════════════════════════════════════════════════════════════
c = '\n'.join(lines)
for ch in changes:
    print(ch)
print()
try:
    ast.parse(c)
    print(f'[OK] Syntax valid ({len(c.splitlines())} lines)')
    open(PATH, 'w', encoding='utf-8').write(c)
    print('[OK] Saved')
except SyntaxError as e:
    print(f'[ERROR] line {e.lineno}: {e.msg}')
    ls = c.split('\n')
    for k in range(max(0, e.lineno-4), min(len(ls), e.lineno+3)):
        mark = '>>>' if k == e.lineno-1 else '   '
        print(mark + ' ' + str(k+1) + ': ' + repr(ls[k][:100]))
