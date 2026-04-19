import ast

PATH = 'gui/main_window.py'
src = open(PATH, encoding='utf-8').read()
lines = src.split('\n')

# 找 _setup_media_player 的开始和结束
start = None
for i, l in enumerate(lines):
    if '    def _setup_media_player(self' in l:
        start = i
        break

if start is None:
    print('Not found: _setup_media_player')
    exit(1)

# 找结束（下一个同级 def 或 # ── 分隔符）
end = start + 1
while end < len(lines):
    stripped = lines[end].strip()
    if stripped.startswith('def ') or stripped.startswith('# \u2500\u2500'):
        break
    end += 1

print(f'Found _setup_media_player at lines {start+1}-{end}')

new_body = '''    def _setup_media_player(self) -> None:
        """初始化 VLC 播放器"""
        self._vlc_player = vlc.Instance().media_player_new()
        self._vlc_prev_state = None
        self._vlc_prev_media = None

        # VLC 事件
        ev = self._vlc_player.event_manager()
        ev.event_attach(vlc.EventType.MediaPlayerPositionChanged, self._on_vlc_position_changed)
        ev.event_attach(vlc.EventType.MediaPlayerLengthChanged, self._on_vlc_length_changed)

        # 定期轮询（处理 Qt 事件循环外的状态）
        self._vlc_timer = QTimer()
        self._vlc_timer.timeout.connect(self._poll_vlc_state)
        self._vlc_timer.start(100)

    def _on_vlc_position_changed(self, event) -> None:
        """VLC position changed 事件"""
        QTimer.singleShot(0, lambda: self._on_position_changed(self._vlc_player.get_time()))

    def _on_vlc_length_changed(self, event) -> None:
        """VLC length changed 事件"""
        QTimer.singleShot(0, lambda: self._on_duration_changed(self._vlc_player.get_length()))

'''

lines = lines[:start] + new_body.split('\n') + lines[end:]
c = '\n'.join(lines)

try:
    ast.parse(c)
    print('Syntax OK')
    open(PATH, 'w', encoding='utf-8').write(c)
    print('Saved')
except SyntaxError as e:
    print(f'SYNTAX ERROR line {e.lineno}: {e.msg}')
    lines2 = c.split('\n')
    for k in range(max(0, e.lineno-3), min(len(lines2), e.lineno+3)):
        mark = '>>>' if k == e.lineno-1 else '   '
        print(mark + ' ' + str(k+1) + ': ' + repr(lines2[k][:100]))
