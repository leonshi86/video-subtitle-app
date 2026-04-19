# 修复：_set_media_source 中 media 变量未定义

**时间**：2026-04-17 19:31 GMT+8
**分支**：`fix/vlc-media-undefined`
**提交**：`5a013b6`

## 问题
`gui/main_window.py` line 1203，`self._vlc_player.set_media(media)` 中 `media` 未定义。
所有视频加载操作均触发 `NameError: name 'media' is not defined`。

## 根因
VLC 迁移时，原 QMediaPlayer 的 `setSource(media_source)` 被替换为 `set_media(media)`，
但 `media` 对象从未创建。VLC 需要先通过 `vlc.Media(path)` 构造媒体对象。

## 修复
```python
# Before (broken)
self._vlc_player.set_media(media)

# After (fixed)
media = vlc.Media(file_path)
self._vlc_player.set_media(media)
```

## 验证
- 语法检查通过
- import 验证通过

## 备注
- git push 失败（网络连接被重置），等网络恢复后手动推送
- 项目管理规范已记录：不直接提交 master，每次改动建新分支
