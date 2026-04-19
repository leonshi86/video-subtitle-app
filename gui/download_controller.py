"""
gui/download_controller.py
────────────────────────────────────────────────────────────────────────────
下载控制类 - 启动下载线程、进度回调、完成回调
────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import logging
from typing import Optional
from PySide6.QtCore import QObject, QThread, Signal, QTimer

# 导入核心模块
from core import DownloaderWorker, DownloadResult

logger = logging.getLogger("DownloadController")


class DownloadController(QObject):
    """
    下载控制器。

    Signals:
        progress_updated     → float     下载进度 0.0-1.0
        download_finished    → dict      下载完成（包含 success, file_path, title, duration, error, skipped）
        download_started     → None      下载开始
        download_cancelled   → None      下载取消
    """

    progress_updated = Signal(float)
    download_finished = Signal(dict)
    download_started = Signal()
    download_cancelled = Signal()

    def __init__(self, download_dir: str, ffmpeg_path: Optional[str] = None, parent=None):
        super().__init__(parent)
        self._download_dir = download_dir
        self._ffmpeg_path = ffmpeg_path

        self._worker: Optional[DownloaderWorker] = None
        self._thread: Optional[QThread] = None
        self._is_running = False

    # ── 启动下载 ────────────────────────────────────────────────────────────
    def start(self, url: str, audio_only: bool = False) -> bool:
        """
        启动下载任务。

        :param url: 视频链接
        :param audio_only: 是否仅下载音频
        :return: 是否成功启动
        """
        if self._is_running:
            logger.warning("下载任务正在进行中，拒绝重复启动")
            return False

        self._is_running = True
        self.download_started.emit()

        # 创建后台线程
        self._thread = QThread()
        self._worker = DownloaderWorker(
            output_dir=self._download_dir,
            ffmpeg_path=self._ffmpeg_path,
        )
        self._worker.moveToThread(self._thread)

        # 连接信号
        self._worker.progress_updated.connect(self._on_progress)
        self._worker.download_finished.connect(self._on_finished)

        # 启动下载
        self._thread.started.connect(
            lambda: self._worker.download(url, audio_only=audio_only)
        )
        self._thread.start()

        logger.info("下载任务启动: %s (audio_only=%s)", url[:80], audio_only)
        return True

    def cancel(self) -> None:
        """取消当前下载"""
        if self._worker:
            self._worker.cancel()
        self._cleanup()

    # ── 内部回调 ────────────────────────────────────────────────────────────
    def _on_progress(self, progress: float) -> None:
        """进度更新"""
        self.progress_updated.emit(progress)

    def _on_finished(self, result: DownloadResult) -> None:
        """下载完成"""
        # 推送到主线程处理
        data = {
            "success": result.success,
            "file_path": result.file_path,
            "title": result.title,
            "duration": result.duration_sec,
            "error": result.error,
            "skipped": result.skipped,
        }

        # 延迟清理线程，确保 UI 更新完成
        QTimer.singleShot(100, lambda: self._cleanup_and_emit(data))

    def _cleanup_and_emit(self, data: dict) -> None:
        """清理线程并发射完成信号"""
        self._cleanup()
        self.download_finished.emit(data)

    def _cleanup(self) -> None:
        """清理线程和 worker"""
        if self._thread:
            self._thread.quit()
            self._thread.wait(3000)
            self._thread = None
        self._worker = None
        self._is_running = False

    # ── 状态查询 ────────────────────────────────────────────────────────────
    def is_running(self) -> bool:
        """是否正在下载"""
        return self._is_running

    # ── 清理 ────────────────────────────────────────────────────────────────────
    def cleanup(self) -> None:
        """清理资源"""
        if self._thread and self._thread.isRunning():
            if self._worker:
                self._worker.cancel()
            self._thread.quit()
            self._thread.wait(3000)
        self._cleanup()