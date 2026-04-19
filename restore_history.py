import ast

PATH = 'gui/main_window.py'
src = open(PATH, encoding='utf-8').read()
lines = src.split('\n')

def get_indent(l):
    return len(l) - len(l.lstrip())

# ═══════════════════════════════════════════════════════════════
# 1. _on_text_segment 修复：接收时间轴并累积到 _subtitle_entries
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if 'def _on_text_segment(self, text: str)' in l:
        # 找方法结束
        end = i + 1
        while end < len(lines):
            stripped = lines[end].strip()
            if stripped.startswith('def ') and '_on_text_segment' not in lines[end]:
                break
            end += 1
        new_method = '''    def _on_text_segment(self, text: str, start_sec: float = 0, end_sec: float = 0) -> None:
        """实时追加文字到字幕显示区，并累积到 _subtitle_entries 供同步高亮"""
        if not text or not text.strip():
            return
        entry = SubtitleEntry(text=text.strip(), start_sec=start_sec, end_sec=end_sec)
        self._subtitle_entries.append(entry)
        item = QListWidgetItem(text.strip())
        self.subtitle_display.addItem(item)
        self.subtitle_display.scrollToItem(
            item, QAbstractItemView.ScrollHint.PositionAtBottom
        )

'''
        lines = lines[:i] + new_method.split('\n') + lines[end:]
        print(f'[1] _on_text_segment fixed at line {i+1}')
        break

# ═══════════════════════════════════════════════════════════════
# 2. _on_vlc_state_changed 去掉 pause/resume（字幕全程同步）
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if 'def _on_vlc_state_changed(self, new_state' in l:
        end = i + 1
        while end < len(lines):
            if lines[end].startswith('    def ') and '_on_vlc_state_changed' not in lines[end]:
                break
            end += 1
        # 找方法内容
        method_lines = lines[i:end]
        # 去掉 pause/resume 调用（转写全程不中断）
        new_method_lines = []
        for ml in method_lines:
            if 'self._transcribe_worker.pause()' in ml or \
               'self._transcribe_worker.resume()' in ml:
                continue  # 跳过
            new_method_lines.append(ml)
        lines = lines[:i] + new_method_lines + lines[end:]
        print(f'[2] _on_vlc_state_changed pause/resume removed at line {i+1}')
        break

# ═══════════════════════════════════════════════════════════════
# 3. _expand_subtitle_entries：SRT 加载后按标点拆句+时间插值
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if 'def _on_transcribe_done' in l:
        # 在它之前插入 _expand_subtitle_entries 和 _distribute_time_axis
        new_methods = '''
    def _expand_subtitle_entries(self) -> None:
        """将长句按标点拆分为独立字幕条，确保行号与 _subtitle_entries 一一对应"""
        if not self._subtitle_entries:
            return
        expanded = []
        for entry in self._subtitle_entries:
            segs = self._split_by_punctuation(entry.text)
            if len(segs) <= 1:
                expanded.append(entry)
            else:
                total = entry.end_sec - entry.start_sec
                seg_len = len(segs)
                for k, seg in enumerate(segs):
                    start = entry.start_sec + total * k / seg_len
                    end = entry.start_sec + total * (k + 1) / seg_len
                    expanded.append(SubtitleEntry(text=seg, start_sec=start, end_sec=end if k < seg_len - 1 else entry.end_sec))
        self._subtitle_entries = expanded

    def _split_by_punctuation(self, text: str) -> list:
        """按标点拆分为句子列表"""
        import re
        splits = re.split(r'(?<=[。！？!?；;，,、：:""''\n])\s*', text)
        return [s for s in splits if s.strip()]

    def _distribute_time_axis(self, total_sec: float) -> None:
        """为无时间轴的字幕条目均匀分配时间轴（在 total_sec 已知后调用）"""
        if not self._subtitle_entries:
            return
        n = len(self._subtitle_entries)
        for i2, entry in enumerate(self._subtitle_entries):
            entry.start_sec = total_sec * i2 / n
            entry.end_sec = total_sec * (i2 + 1) / n

    def _try_load_existing_subtitle(self, file_path: str, status_prefix: str = "字幕") -> bool:
        """尝试加载同名字幕文件（SRT > TXT），存在则直接加载，跳过转写"""
        import os
        base = os.path.splitext(file_path)[0]
        for ext in ('.srt', '.txt'):
            sub_path = base + ext
            if os.path.exists(sub_path):
                status_prefix_str = f"{status_prefix}: 加载 {os.path.basename(sub_path)}"
                self.status_label.setText(status_prefix_str)
                if ext == '.srt':
                    entries = self._parse_srt(sub_path)
                else:
                    entries = self._parse_txt_subtitle(sub_path)
                if entries:
                    self._subtitle_entries = entries
                    self._current_subtitle_index = -1
                    self._populate_subtitle_list()
                    self.export_srt_btn.setEnabled(True)
                    self.export_txt_btn.setEnabled(True)
                    logger.info("%s: 命中缓存字幕", status_prefix_str)
                    return True
                else:
                    logger.warning("%s: 解析失败", sub_path)
        return False

    def _parse_srt(self, path: str) -> list:
        """解析 SRT 文件"""
        try:
            with open(path, encoding='utf-8-sig') as f:
                content = f.read()
            return TranscriberWorker.parse_srt(content)
        except Exception as e:
            logger.error("SRT 解析失败 %s: %s", path, e)
            return []

    def _parse_txt_subtitle(self, path: str) -> list:
        """解析纯文本字幕（每行一个字幕条，无时间轴）"""
        try:
            with open(path, encoding='utf-8') as f:
                lines2 = [l.strip() for l in f if l.strip()]
            return [SubtitleEntry(text=t, start_sec=0, end_sec=0) for t in lines2]
        except Exception as e:
            logger.error("TXT 解析失败 %s: %s", path, e)
            return []

    def _subtitle_cache_path(self, title: str, ext: str) -> str:
        """字幕缓存文件路径（按标题 hash，规避路径编码问题）"""
        import hashlib, os
        safe = hashlib.md5(title.encode('utf-8')).hexdigest()[:8]
        return os.path.join('subtitle_cache', f'{safe}_{title[:20]}{ext}')

    def _try_load_cached_subtitle(self, title: str) -> bool:
        """尝试从字幕缓存加载（SRT > TXT）"""
        for ext in ('.srt', '.txt'):
            path = self._subtitle_cache_path(title, ext)
            if os.path.exists(path):
                self.status_label.setText(f"字幕: 命中缓存 {os.path.basename(path)}")
                if ext == '.srt':
                    entries = self._parse_srt(path)
                else:
                    entries = self._parse_txt_subtitle(path)
                if entries:
                    self._subtitle_entries = entries
                    self._current_subtitle_index = -1
                    self._populate_subtitle_list()
                    self.export_srt_btn.setEnabled(True)
                    self.export_txt_btn.setEnabled(True)
                    logger.info("字幕缓存命中: %s", path)
                    return True
        return False

    def _save_subtitle_cache(self, title: str, entries: list) -> None:
        """转写完成后保存字幕到缓存"""
        import os
        cache_dir = 'subtitle_cache'
        os.makedirs(cache_dir, exist_ok=True)
        path = self._subtitle_cache_path(title, '.srt')
        try:
            with open(path, 'w', encoding='utf-8') as f:
                for i2, e in enumerate(entries):
                    f.write(f"{i2+1}\n")
                    f.write(f"{_fmt(e.start_sec)} --> {_fmt(e.end_sec)}\n")
                    f.write(f"{e.text}\n\n")
            logger.info("字幕缓存已写入: %s", path)
        except Exception as ex:
            logger.error("字幕缓存写入失败: %s", ex)

    def _on_stream_downloaded(self, file_path: str, title: str) -> None:
        """流媒体下载完成回调"""
        # 先查字幕缓存
        if self._try_load_cached_subtitle(title):
            self._load_video(file_path, skip_subtitle=True)
            return
        # 无缓存则正常加载+转写
        self._load_video(file_path)

'''
        lines = lines[:i] + new_methods.split('\n') + lines[i:]
        print(f'[3] new methods inserted before _on_transcribe_done at line {i+1}')
        break

# ═══════════════════════════════════════════════════════════════
# 4. _on_duration_changed 中调用 _distribute_time_axis（.txt 无时间轴时）
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if 'def _on_duration_changed(self' in l and '_distribute' not in lines[i]:
        end = i + 1
        while end < len(lines):
            if lines[end].startswith('    def ') and '_on_duration_changed' not in lines[end]:
                break
            end += 1
        # 在方法开头插入时间轴检测
        new_header = '    def _on_duration_changed(self, ms: int) -> None:\n        duration_sec = ms / 1000.0\n        self._on_duration(duration_sec)\n        # 检测 _subtitle_entries 是否全无时间轴（.txt 加载场景）\n        if self._subtitle_entries and all(e.start_sec == 0 and e.end_sec == 0 for e in self._subtitle_entries):\n            self._distribute_time_axis(duration_sec)\n            self._populate_subtitle_list()\n\n'
        # 找原来的方法体（去掉旧的 def 行）
        body = lines[i+1:end]
        lines = lines[:i] + [new_header] + body + lines[end:]
        print(f'[4] _on_duration_changed patched with _distribute_time_axis at line {i+1}')
        break

# ═══════════════════════════════════════════════════════════════
# 5. _on_transcribe_done 中：保存字幕缓存
# ═══════════════════════════════════════════════════════════════
for i, l in enumerate(lines):
    if 'def _on_transcribe_done' in l:
        end = i + 1
        while end < len(lines):
            if lines[end].startswith('    def ') and '_on_transcribe_done' not in lines[end]:
                break
            end += 1
        # 在方法末尾（返回前）插入缓存保存
        # 找 status_label.setText 那行后插入
        insert_at = None
        for j in range(i, end):
            if 'self.status_label.setText(f"转写完成' in lines[j]:
                insert_at = j + 1
                break
        if insert_at:
            indent = '        '
            lines.insert(insert_at, indent + 'if hasattr(self, "_current_video_path") and self._current_video_path:')
            lines.insert(insert_at+1, indent + '    title = os.path.splitext(os.path.basename(self._current_video_path))[0]')
            lines.insert(insert_at+2, indent + '    self._save_subtitle_cache(title, self._subtitle_entries)')
            print(f'[5] _save_subtitle_cache added at line {insert_at+1}')
        break

# ═══════════════════════════════════════════════════════════════
# 6. 移除 @Slot(list) 装饰器（PySide6 不需要）
# ═══════════════════════════════════════════════════════════════
slots = ['@Slot(list)', '@Slot(int)', '@Slot(float)', '@Slot(str)']
new_lines = []
skip_next = False
for l in lines:
    stripped = l.strip()
    if skip_next:
        skip_next = False
        continue
    skip = False
    for slot in slots:
        if stripped == slot:
            skip = True
            skip_next = True
            break
    if skip:
        continue
    new_lines.append(l)
lines = new_lines
print('[6] @Slot decorators removed')

# ═══════════════════════════════════════════════════════════════
# 7. 验证
# ═══════════════════════════════════════════════════════════════
c = '\n'.join(lines)
try:
    ast.parse(c)
    print('[OK] Syntax valid')
    open(PATH, 'w', encoding='utf-8').write(c)
    print('[OK] Saved')
except SyntaxError as e:
    print(f'[ERROR] line {e.lineno}: {e.msg}')
    lines2 = c.split('\n')
    for k in range(max(0, e.lineno-3), min(len(lines2), e.lineno+3)):
        mark = '>>>' if k == e.lineno-1 else '   '
        print(mark + ' ' + str(k+1) + ': ' + repr(lines2[k][:100]))
