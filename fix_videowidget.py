import ast

PATH = 'gui/main_window.py'
src = open(PATH, encoding='utf-8').read()
lines = src.split('\n')

# 1. 删 QVideoWidget import
for i, l in enumerate(lines):
    if 'from PySide6.QtMultimediaWidgets import QVideoWidget' in l:
        lines[i] = ''
        print(f'[import] removed QVideoWidget at line {i+1}')

# 2. 替换 QVideoWidget() → QWidget() 并添加 set_xwindow
for i, l in enumerate(lines):
    if 'self.video_widget = QVideoWidget()' in l:
        lines[i] = '        self.video_widget = QWidget()'
        print(f'[video_widget] at line {i+1}')
    elif 'self.video_widget.setStyleSheet("background-color: #000000;")' in l:
        lines[i] = '        self.video_widget.setStyleSheet("background-color: #000000;")'
        # 下一行插入 set_xwindow
        if i+1 < len(lines) and 'self._video_stack_layout.addWidget(self.video_widget)' in lines[i+1]:
            lines.insert(i+1, '        self.video_widget.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)')
            print(f'[vlc_embed] added at line {i+2}')

# 3. 在 _setup_media_player 末尾（# 定期轮询 那一行）后插入 set_xwindow
for i, l in enumerate(lines):
    if 'self._vlc_timer.start(100)' in l:
        lines.insert(i+1, '        self._vlc_player.set_xwindow(int(self.video_widget.winId()))')
        print(f'[set_xwindow] at line {i+2}')
        break

# 4. 删除 video_widget 的注释行
for i, l in enumerate(lines):
    if '• 视频播放器（QMediaPlayer + QVideoWidget）' in l:
        lines[i] = '• 视频播放器（VLC embedded）'
        print(f'[comment] at line {i+1}')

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
