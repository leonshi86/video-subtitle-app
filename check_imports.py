import re
c = open('gui/main_window.py', encoding='utf-8').read()
qt_calls = re.findall(r'\b(Q[A-Z][a-zA-Z]+)\(', c)
known = {'QApplication', 'QThread', 'QTimer', 'QUrl', 'QMainWindow', 'QWidget',
         'QVBoxLayout', 'QHBoxLayout', 'QLabel', 'QLineEdit', 'QPushButton',
         'QProgressBar', 'QComboBox', 'QFileDialog', 'QMessageBox', 'QSplitter',
         'QFrame', 'QListWidget', 'QListWidgetItem', 'QSlider', 'QFont',
         'QColor', 'QAction', 'QIcon', 'QDesktopServices', 'QSettings', 'QSize',
         'QPoint', 'QAbstractItemView', 'QPalette', 'QEnterEvent', 'QMouseEvent',
         'QInputDialog'}
missing = sorted(set(q for q in qt_calls if q not in known))
print('Missing imports:', missing)
