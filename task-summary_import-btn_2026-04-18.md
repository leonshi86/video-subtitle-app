# 导入按钮功能添加

## 目标
在下载按钮右侧添加「导入」按钮，样式尺寸与下载按钮完全统一；点击可打开本地文件选择窗口，导入本地音视频文件。

## 改动

### UI（gui/main_window.py）
- 在 `download_layout` 中，`download_btn` 之后插入 `import_btn`
- 尺寸 `90×32`，样式直接复用 `download_btn.styleSheet()`

### 事件绑定
- `self.import_btn.clicked.connect(self._start_import)`

### 核心逻辑 `_start_import()`
1. 用 `QFileDialog.getOpenFileName` 打开文件选择，支持所有常见音视频格式（`*.mp4 *.mkv *.avi *.mov *.flv *.wmv *.webm *.mp3 *.wav *.aac *.m4a *.flac *.ogg *.wma`）
2. 以文件名（去扩展名）作为 `title`
3. **缓存命中** → `_try_load_cached(title)` → `_load_video(path, skip_subtitle=True)` → 直接加载视频 + 显示字幕，跳过转写
4. **无缓存** → `_load_video(path)` → 正常走转写流程

### 关键设计
- 复用已有的 `_try_load_cached()` 和 `_load_video()`，无需新增缓存路径逻辑
- 导入本地文件走 `_load_video` 完整路径，确保字幕自动叠加显示
- 用户无需关心缓存存在性，系统自动判断

## 验证
语法检查通过
