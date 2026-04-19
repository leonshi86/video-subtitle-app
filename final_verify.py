import ast
c = open('gui/main_window.py', encoding='utf-8').read()
ast.parse(c)
checks = [
  ('hashlib import', 'import hashlib'),
  ('QSettings import', 'QSettings,'),
  ('self.subtitle_panel', 'self.subtitle_panel = QWidget()'),
  ('no bare subtitle_panel', 'subtitle_panel = QWidget()' not in c),
  ('_download_title init', '_download_title: Optional[str]'),
  ('_download_duration init', '_download_duration: Optional[float]'),
  ('_subtitle_panel_visible', '_subtitle_panel_visible'),
  ('no @Slot', '@Slot(' not in c),
  ('no pause', 'transcribe_worker.pause()' not in c),
  ('no resume', 'transcribe_worker.resume()' not in c),
  ('80ms throttle', '_pos_throttle_ts'),
  ('_distribute_time_axis def', 'def _distribute_time_axis'),
  ('_expand_subtitle_entries def', 'def _expand_subtitle_entries'),
  ('_try_load_cached def', 'def _try_load_cached'),
  ('_save_cached def', 'def _save_cached'),
  ('_on_stream_done def', 'def _on_stream_done'),
  ('_cache_path def', 'def _cache_path'),
  ('volume_slider', 'self.volume_slider'),
  ('subtitle_toggle_btn', 'self.subtitle_toggle_btn'),
  ('_expand call', '_expand_subtitle_entries()' in c),
  ('_save_cached call', '_save_cached(' in c),
  ('distribute in on_duration', '_distribute_time_axis(' in c),
  ('vlc import', 'import vlc'),
  ('_on_text_segment sig', 'start_sec: float = 0' in c),
  ('closeEvent docstring first', 'def closeEvent(self, event) -> None:\n        """' in c),
]
ok = sum(1 for _,v in checks if v)
total = len(checks)
print(str(ok) + '/' + str(total))
for n,v in checks:
    print(('OK' if v else 'ERR'), n)
# import test
import sys; sys.path.insert(0, '.')
from gui.main_window import MainWindow
print('Import OK')
