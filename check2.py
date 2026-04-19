import ast
c = open('gui/main_window.py', encoding='utf-8').read()
ast.parse(c)
lines = c.splitlines()
print('Syntax OK, lines:', len(lines))

# Check all methods
for node in ast.walk(ast.parse(c)):
    if isinstance(node, ast.ClassDef) and node.name == 'MainWindow':
        methods = {item.name: item.lineno for item in node.body if isinstance(item, ast.FunctionDef)}
        break

checks = [
    '_distribute_time_axis', '_expand_subtitle_entries', '_try_load_cached',
    '_save_cached', '_on_stream_done', '_cache_path',
    '_on_slider_click', '_adjust_volume_up', '_adjust_volume_down',
    '_on_volume_slider_changed', '_toggle_subtitle_display',
    '_poll_vlc_state', '_on_vlc_position_changed', '_on_vlc_length_changed',
    '_get_display_title', '_restore_window_state', '_save_window_state',
    '_highlight_subtitle_row', '_populate_subtitle_list',
    '_position_subtitle_label', '_on_position_changed',
]
for m in checks:
    status = 'OK' if m in methods else 'MISSING'
    line = methods.get(m, '?')
    print(status + ' ' + m + ' (line ' + str(line) + ')')

print()
bare = [i+1 for i, l in enumerate(lines) if 'subtitle_panel' in l and 'self.subtitle_panel' not in l and 'subtitle_panel_' not in l]
print('Bare subtitle_panel refs:', bare)
slots = len([l for l in lines if l.strip().startswith('@Slot')])
print('@Slot decorators:', slots)
pause = len([l for l in lines if 'transcribe_worker.pause' in l or 'transcribe_worker.resume' in l])
print('pause/resume calls:', pause)
