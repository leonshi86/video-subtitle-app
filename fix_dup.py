"""
修复 apply_fixes2.py 造成的语法错误：
_save_cached 调用被追加到 closeEvent 里的 content 末尾导致内容重复
"""
import ast

PATH = 'gui/main_window.py'
c = open(PATH, encoding='utf-8').read()
lines = c.split('\n')

# 找 closeEvent 范围
close_start = -1
close_end = -1
for i, l in enumerate(lines):
    if 'def closeEvent' in l and '    def ' in l:
        close_start = i
    if close_start >= 0 and close_end < 0:
        if l.strip().startswith('    def ') and 'closeEvent' not in l:
            close_end = i
            break
if close_end < 0:
    close_end = len(lines)

print("closeEvent: lines", close_start+1, "-", close_end)

# 找 event.accept() 在 closeEvent 内的位置
accept_idx = -1
for i in range(close_start, close_end):
    if lines[i].strip() == 'event.accept()':
        accept_idx = i
        break

# 找第一个 'if self._current_video_path:' 在 closeEvent 内的位置
if_idx = -1
for i in range(close_start, close_end):
    if lines[i].strip() == 'if self._current_video_path:':
        if_idx = i
        break

print("accept at:", accept_idx+1, "if at:", if_idx+1)

# 如果 if_idx > accept_idx，说明 if 块被追加到了 event.accept() 之后（错误）
# 正确：if 块应该在 accept_idx 之前
if if_idx >= 0 and if_idx > accept_idx:
    print("DUPLICATE FOUND - fixing...")

    # 找这个 if 块的结束（找下一个同缩进的 def/class 或到达 close_end）
    if_indent = len(lines[if_idx]) - len(lines[if_idx].lstrip())
    if_end = if_idx + 1
    depth = 1
    for i in range(if_idx + 1, len(lines)):
        stripped = lines[i].strip()
        if stripped.startswith('def ') or stripped.startswith('class '):
            break
        # 简化：假设 if 块不超过 10 行
        if i - if_idx > 15:
            if_end = i
            break
        if stripped and not stripped.startswith('#'):
            indent = len(lines[i]) - len(lines[i].lstrip())
            if indent <= if_indent and stripped not in ('pass', 'return', 'event.accept()'):
                if depth == 1:
                    if_end = i
                    break
        if i >= close_end:
            if_end = close_end
            break

    # 更好的方式：找下一个 event.accept() 之后的那个 if
    # 其实就是 accept_idx 之后紧跟的这段代码
    print("Block to remove:", if_idx+1, "-", if_end)

    # 直接找 "event.accept()\n\n    # 保存字幕缓存" 这种模式
    # 这是重复追加的末尾
    dup_start = accept_idx + 1  # event.accept() 之后开始就是重复
    dup_end = len(lines)  # 一直到最后（全部是重复的）
    print("Duplicate from:", dup_start+1, "to end:", len(lines))

    # 修复：只保留 closeEvent 结束到原始文件末尾的部分
    # 但实际上，重复的内容是从 accept_idx+1 到文件末尾
    # 所以正确的内容是 lines[:accept_idx+1] + lines[close_end:]
    new_lines = lines[:accept_idx+1] + ['    ', '        event.accept()' if '        event.accept()' not in ''.join(lines[:accept_idx+1]) else ''] + lines[close_end:]
    # 去掉空字符串
    new_lines = [l for l in new_lines if l is not None]

    # 重新构建：lines[:close_end] 加上 close_end 之后的部分（如果有的话）
    # close_end 之后才是正常结束
    print("Original file end starts at line:", close_end)
    print("Total lines:", len(lines))

    # 实际情况：重复是从 accept_idx+1 到 close_end-1（closeEvent 被重复了一次）
    # 所以最终应该是 lines[:accept_idx+1] + lines[close_end:]
    new_lines = lines[:accept_idx+1] + lines[close_end:]
    c2 = '\n'.join(new_lines)

    try:
        ast.parse(c2)
        open(PATH, 'w', encoding='utf-8').write(c2)
        print("FIXED - saved, lines:", len(new_lines))
    except SyntaxError as e2:
        print("Still syntax error at line", e2.lineno)
        ls = c2.split('\n')
        for k in range(max(0, e2.lineno-3), min(len(ls), e2.lineno+3)):
            mark = '>>>' if k == e2.lineno-1 else '   '
            print(mark, k+1, ls[k][:80])
else:
    print("No duplicate found")
