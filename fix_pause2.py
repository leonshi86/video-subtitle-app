"""
移除 _toggle_playback 中的 pause/resume 代码块（精确版本）
"""
import ast

PATH = 'gui/main_window.py'
lines = open(PATH, encoding='utf-8').read().split('\n')

# 找 _toggle_playback 中含有 pause 的 if 块
new_lines = []
i = 0
while i < len(lines):
    l = lines[i]
    # 检测 '# 播放前暂停转写' 注释行
    if '# 播放前暂停转写' in l or 'transcribe_worker.pause()' in l:
        # 这是需要删除的块开头
        # 往前找 start of block (应该从上一个 '# 播放前' 开始)
        # 或者从 '# 播放前暂停转写，避免' 开始
        start = i
        # 找这个块的结束：下一个 'try:' 之后的 'self._vlc_player.play()' 
        j = i
        # 找 'try:' 后面跟着 '_vlc_player.play()'
        while j < len(lines):
            stripped = lines[j].strip()
            if stripped == 'try:':
                # 下一行应该是 self._vlc_player.play()
                if j+1 < len(lines) and 'self._vlc_player.play()' in lines[j+1]:
                    # 块结束是 play() 那一行的末尾
                    # 保留 try: 和 self._vlc_player.play() 这两行，替换中间的内容
                    break
            j += 1
        
        # 把 start 到 j+1 之间的内容替换成新的简洁版
        # 找到 '# 播放前...' 在 start 行之前的缩进
        # 或者直接找 start 前面的缩进
        indent = '            '  # 4空格缩进
        new_lines.append(indent + '# 转写全程不暂停（字幕全程同步）')
        new_lines.append(indent + 'try:')
        new_lines.append(indent + '    self._vlc_player.play()')
        i = j + 2  # 跳过 try: 和 play() 之后的行
        print("Fixed pause block: replaced lines", start+1, "-", j+2)
        continue
    new_lines.append(l)
    i += 1

# 验证
try:
    c2 = '\n'.join(new_lines)
    ast.parse(c2)
    open(PATH, 'w', encoding='utf-8').write(c2)
    print("SAVED - lines:", len(new_lines))
except SyntaxError as e:
    print("SYNTAX ERROR at line", e.lineno)
    ls = c2.split('\n')
    for k in range(max(0, e.lineno-3), min(len(ls), e.lineno+3)):
        mark = '>>>' if k == e.lineno-1 else '   '
        print(mark, k+1, ls[k][:100])
