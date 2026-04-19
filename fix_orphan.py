"""
直接修复语法错误 + 插入缺失代码
"""
import re

PATH = 'gui/main_window.py'
c = open(PATH, encoding='utf-8').read()
lines = c.split('\n')

# ── 1. 修复语法错误：_save_cached 被截断（无右括号）────────────────
# 找 'self._save_cached(cache_title)' 后面没有 ')' 的那一行
fixed = []
i = 0
while i < len(lines):
    l = lines[i]
    if 'self._save_cached(cache_title)' in l and l.strip().endswith('cache_title)'):
        # 这一行以 'cache_title)' 结尾，缺少后面的 ')' - 应该继续追加到下一行
        # 实际上：可能这一行是 'self._save_cached(cache_title)' 后面直接换行了，这是OK的
        # 但如果这一行是 'self._save_cached(cache_title' (没有右括号)
        if not l.rstrip().endswith(')'):
            # 缺少右括号
            l = l.rstrip() + ')'
            print("FIX: added ) to _save_cached call")
    fixed.append(l)
    i += 1
c = '\n'.join(fixed)

# ── 2. 确保 _save_cached 调用在 event.accept() 之前 ───────────────
# 找 closeEvent 里的 'if self._current_video_path:' 和对应的 _save_cached 调用
# 如果它是孤立的（在 event.accept 之后），需要移到合适的位置

# 找 closeEvent 范围
close_start = -1
close_end = -1
for i, l in enumerate(lines):
    if 'def closeEvent' in l:
        close_start = i
    if close_start >= 0 and close_end < 0:
        if l.strip().startswith('def ') and 'closeEvent' not in l:
            close_end = i
            break
if close_end < 0:
    close_end = len(lines)

# 找 event.accept() 在 closeEvent 中的位置
accept_line = -1
for i in range(close_start, close_end):
    if lines[i].strip() == 'event.accept()':
        accept_line = i
        break

# 找 _current_video_path if 块在 closeEvent 中的位置
if_start = -1
if_end = -1
for i in range(close_start, close_end):
    if 'if self._current_video_path:' in lines[i]:
        if_start = i
        j = i + 1
        while j < close_end:
            # 找对应深度的闭合
            stripped = lines[j].strip()
            if stripped.startswith('if ') or stripped.startswith('elif '):
                # 需要找更深缩进的闭合... 简化：找 event.accept() 之前的 if 块
                if j >= accept_line:
                    break
            if stripped.startswith('def ') and 'closeEvent' not in lines[j]:
                break
            if stripped == 'event.accept()':
                if_end = j
                break
            j += 1
        break

print(f"closeEvent: {close_start+1}-{close_end}, accept: {accept_line+1}, if: {if_start+1}-{if_end+1}")

# 如果 if 块在 event.accept() 之后（错误），把它移到 event.accept() 之前
if if_start >= 0 and if_end >= 0 and if_start > accept_line:
    print("FIX: moving _save_cached block before event.accept()")
    block = lines[if_start:if_end+1]
    lines = lines[:if_start] + lines[if_end+1:]
    # 重新找 accept 位置
    for i, l in enumerate(lines):
        if l.strip() == 'event.accept()':
            accept_line = i
            break
    lines = lines[:accept_line] + block + lines[accept_line:]
    c = '\n'.join(lines)
    print("OK: moved")
else:
    print("OK: block position is correct or not found")

# ── 3. 验证语法 ────────────────────────────────────────────────────
import ast
try:
    ast.parse(c)
    open(PATH, 'w', encoding='utf-8').write(c)
    print("OK - saved, lines:", len(c.splitlines()))
except SyntaxError as e:
    ls = c.split('\n')
    print("SYNTAX ERROR at line", e.lineno)
    for k in range(max(0, e.lineno-3), min(len(ls), e.lineno+3)):
        mark = '>>>' if k == e.lineno-1 else '   '
        print(mark, k+1, ls[k][:100])
