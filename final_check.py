import ast
c = open('gui/main_window.py', encoding='utf-8').read()
ast.parse(c)
lines = c.splitlines()
print('OK lines=' + str(len(lines)))

# methods
for node in ast.walk(ast.parse(c)):
    if isinstance(node, ast.ClassDef) and node.name == 'MainWindow':
        methods = {item.name: item.lineno for item in node.body if isinstance(item, ast.FunctionDef)}
        break

for m in ['_distribute_time_axis','_expand_subtitle_entries','_try_load_cached','_save_cached','_on_stream_done','_cache_path','_on_slider_click','_adjust_volume_up','_adjust_volume_down','_on_volume_slider_changed','_toggle_subtitle_display','_poll_vlc_state','_get_display_title','_restore_window_state','_save_window_state','_highlight_subtitle_row','_populate_subtitle_list','_position_subtitle_label','_on_position_changed','_on_duration_changed','_on_text_segment','_on_transcribe_done','_stop_playback','_toggle_playback']:
    ok = m in methods
    print(('OK' if ok else 'MISS') + ' ' + m)

print()
bare = [i+1 for i,l in enumerate(lines) if 'subtitle_panel' in l and 'self.subtitle_panel' not in l and 'subtitle_panel_' not in l]
print('Bare subtitle_panel: ' + str(bare))
slots = len([l for l in lines if l.strip().startswith('@Slot')])
print('@Slot remaining: ' + str(slots))
pauses = len([l for l in lines if 'transcribe_worker.pause' in l or 'transcribe_worker.resume' in l])
print('pause/resume: ' + str(pauses))
hm = 'import hashlib' in c
hp = 'QPoint,' in c
print('hashlib import: ' + str(hm))
print('QPoint import: ' + str(hp))
dt = '_download_title: Optional[str] = None' in c
dd = '_download_duration: Optional[float] = None' in c
print('_download_title init: ' + str(dt))
print('_download_duration init: ' + str(dd))
spv = '_subtitle_panel_visible' in c
print('_subtitle_panel_visible: ' + str(spv))
throttle = 'self._pos_throttle_ts' in c
print('80ms throttle: ' + str(throttle))
vb = 'self.volume_slider' in c
print('volume_slider: ' + str(vb))
sb = 'self.subtitle_toggle_btn' in c
print('subtitle_toggle_btn: ' + str(sb))
sd = 'self._save_cached(' in c
print('_save_cached called: ' + str(sd))
ex = '_expand_subtitle_entries()' in c
print('_expand_subtitle_entries called: ' + str(ex))
slider = 'mousePressEvent = lambda' in c
print('slider click: ' + str(slider))
