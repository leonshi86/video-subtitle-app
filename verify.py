import ast
c = open('gui/main_window.py', encoding='utf-8').read()
tree = ast.parse(c)
lines = c.split('\n')

for node in ast.walk(tree):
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
]
for m in checks:
    status = 'OK' if m in methods else 'MISSING'
    line = methods.get(m, '?')
    print(m + ': ' + status + ' (line ' + str(line) + ')')

bare = [(i+1, l.strip()[:60]) for i, l in enumerate(lines) 
        if 'subtitle_panel' in l and 'self.subtitle_panel' not in l and 'subtitle_panel_' not in l]
print()
print('Bare subtitle_panel refs (should be empty):')
for x in bare[:5]:
    print('  line ' + str(x[0]) + ': ' + x[1])

slot_lines = [i+1 for i, l in enumerate(lines) if l.strip().startswith('@Slot')]
print()
print('@Slot remaining:', len(slot_lines))
print('current_subtitle_label refs:', len([l for l in lines if 'current_subtitle_label' in l]))
print('Total lines:', len(lines))
print('Parse OK: True')
