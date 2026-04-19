"""
精确删除 pause/resume 代码块
"""
import ast

PATH = 'gui/main_window.py'
c = open(PATH, encoding='utf-8').read()

# 找 pause/resume 代码块
idx_pause = c.find('transcribe_worker.pause()')
if idx_pause >= 0:
    print("Found pause at index", idx_pause)
    # 找这段代码的完整上下文：往前找 '# 播放前' 注释，往后找 'try:'
    start = c.rfind('# 播放前', 0, idx_pause)
    end = c.find('try:', idx_pause)
    if end < 0:
        print("ERROR: try: not found after pause")
    else:
        # 往后找 self._vlc_player.play() 和后面的内容
        play_start = c.find('self._vlc_player.play()', end)
        if play_start < 0:
            print("ERROR: _vlc_player.play() not found")
        else:
            # 保留 'try:' 和 'self._vlc_player.play()' 之间的内容，但去掉注释和pause/if块
            block_start = c.rfind('\n', 0, start)
            block_end = c.find('\n', play_start)
            old_block = c[block_start+1:block_end+1]
            print("OLD BLOCK:", repr(old_block[:100]))
            # 新块：只有 try 和 play
            new_block = '            # 转写全程不暂停\n            try:\n                self._vlc_player.play()\n'
            c = c[:block_start+1] + new_block + c[block_end+1:]
            print("FIXED: pause removed")
else:
    print("Already fixed: no pause call")

# 找 resume
idx_resume = c.find('transcribe_worker.resume()')
if idx_resume >= 0:
    print("Found resume at index", idx_resume)
    # 找完整的 # 停止后恢复转写 if 块
    start = c.rfind('# 停止后', 0, idx_resume)
    end = c.find('\n    def _seek_position', idx_resume)
    if end < 0:
        print("ERROR: _seek_position not found")
    else:
        block_start = c.rfind('\n', 0, start)
        block_end = c.find('\n', end)
        old_block = c[block_start+1:block_end+1]
        print("RESUME BLOCK:", repr(old_block[:100]))
        # 保留 def _seek_position，新块只有注释
        new_block = '        # 转写全程不中断（已禁用停止后恢复）\n\n'
        c = c[:block_start+1] + new_block + c[block_end+1:]
        print("FIXED: resume removed")
else:
    print("Already fixed: no resume call")

# 验证
try:
    ast.parse(c)
    open(PATH, 'w', encoding='utf-8').write(c)
    print("SAVED - lines:", len(c.splitlines()))
except SyntaxError as e:
    ls = c.split('\n')
    print("SYNTAX ERROR at line", e.lineno)
    for k in range(max(0, e.lineno-3), min(len(ls), e.lineno+3)):
        mark = '>>>' if k == e.lineno-1 else '   '
        print(mark, k+1, ls[k][:100])
