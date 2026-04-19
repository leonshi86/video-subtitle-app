# 任务摘要 - UI 修复 2026-04-18

## 1. 文字显示异常修复
**原因**：QSS 中 `padding` 用 `px` 值在 PySide6/Qt 渲染时与中文字符的 font-metrics 计算有偏差，导致文字被裁切。

**修复方案**：
- 主按钮 `QPushButton[固有="primary"]`：移除 `padding: 8px 20px`，改为 `padding: 0 20px` + `min-width: 90px`，由 `setFixedHeight` 控制高度，按钮文字不再被裁切
- 次按钮 `QPushButton`：移除 `padding: 7px 16px`，改为 `padding: 0 14px` + `min-width: 70px`
- 主按钮 pressed 态：移除 `padding: 9px 19px 7px 21px` 的不对称补白（这是导致中文裁切的主要原因）
- 输入框 `QLineEdit`：移除 focus 态的 `padding: 8px 13px`，改为 `padding: 0 14px`，并改用 `min-height: 38px` 控制高度

## 2. 新增导入按钮
- 在下载按钮右侧添加 `self.import_btn = QPushButton("导入")`
- 样式完全复用 `QPushButton[固有="primary"]`（蓝渐变主按钮）
- `setFixedHeight(38)` 与下载按钮一致
- **暂不绑定任何点击事件**，后端逻辑待后续实现

## 验证
- Python 语法检查通过
- 所有业务逻辑未改动
