import ast

PATH = 'gui/main_window.py'
src = open(PATH, encoding='utf-8').read()
lines = src.split('\n')

# 1. 添加 QPoint 到 import
for i, l in enumerate(lines):
    if l.strip().startswith('QSize,') and 'from PySide6.QtCore' in lines[i-1]:
        lines[i] = '    QSize,\n    QPoint,'
        print(f'[import] QPoint added at line {i+1}')
        break

# 2. __init__ 末尾添加 _restore_window_state 调用
# 找 __init__ 的结束位置（下一个同级 def）
for i, l in enumerate(lines):
    if '    def __init__(self' in l:
        start = i
        end = i + 1
        while end < len(lines):
            stripped = lines[end].strip()
            if stripped.startswith('def ') or stripped.startswith('class ') or stripped.startswith('# ──'):
                break
            end += 1
        # 在末尾添加调用
        indent = '        '
        lines.insert(end, indent + '# 还原窗口状态')
        lines.insert(end+1, indent + 'self._restore_window_state()')
        print(f'[__init__] _restore_window_state() added at line {end+1}')
        break

# 3. closeEvent 中添加 _save_window_state 调用
for i, l in enumerate(lines):
    if 'def closeEvent(self, event)' in l:
        # 在方法体第一行插入
        end = i + 1
        while end < len(lines) and lines[end].strip() == '':
            end += 1
        indent = '        '
        lines.insert(end, indent + 'self._save_window_state()')
        print(f'[closeEvent] _save_window_state() added at line {end+1}')
        break

# 4. 添加两个新方法（在 closeEvent 之前插入）
# 找 closeEvent 的行号
close_line = -1
for i, l in enumerate(lines):
    if 'def closeEvent(self, event)' in l:
        close_line = i
        break

new_methods = '''    def _restore_window_state(self) -> None:
        """还原窗口位置、尺寸、最大化、分栏宽度"""
        geo = self._settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        state = self._settings.value("windowState")
        if state:
            self.restoreState(state)

    def _save_window_state(self) -> None:
        """保存窗口位置、尺寸、最大化、分栏宽度"""
        self._settings.setValue("geometry", self.saveGeometry())
        self._settings.setValue("windowState", self.saveState())

'''

if close_line >= 0:
    lines = lines[:close_line] + [new_methods] + lines[close_line:]
    print(f'[methods] inserted before closeEvent at line {close_line+1}')

# 5. __init__ 中添加 self._settings 初始化（在 super().__init__ 之后）
for i, l in enumerate(lines):
    if 'super().__init__()' in l:
        indent = '        '
        lines.insert(i+1, indent + 'self._settings = QSettings("VideoSubtitleApp", "MainWindow")')
        print(f'[settings] init added at line {i+2}')
        break

c = '\n'.join(lines)
ast.parse(c)
open(PATH, 'w', encoding='utf-8').write(c)
print('Done, saved.')
