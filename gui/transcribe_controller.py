"""
gui/transcribe_controller.py
────────────────────────────────────────────────────────────────────────────
转写控制类 - 启动转写线程、实时文字片段、完成/错误回调
────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import logging
from typing import Optional, List
from PySide6.QtCore import QObject, QThread, Signal, QTimer

# 导入核心模块
from core import TranscriberWorker, SubtitleEntry

logger = logging.getLogger("TranscribeController")


class TranscribeController(QObject):
    """
    转写控制器。

    Signals:
        progress_updated     → float     转写进度 0.0-1.0
        text_segment         → (str, float, float)  实时文字片段 + 时间戳
        transcribe_done      → list      转写完成（SubtitleEntry 列表）
        transcribe_error     → str       转写失败
        transcribe_started   → None      转写开始
        transcribe_cancelled → None      转写取消
    """

    progress_updated = Signal(float)
    text_segment = Signal(str, float, float)
    transcribe_done = Signal(list)
    transcribe_error = Signal(str)
    transcribe_started = Signal()
    transcribe_cancelled = Signal()

    def __init__(
        self,
        model_size: str = "base",
        language: Optional[str] = None,
        parent=None,
    ):
        super().__init__(parent)
        self._model_size = model_size
        self._language = language

        self._worker: Optional[TranscriberWorker] = None
        self._thread: Optional[QThread] = None
        self._is_running = False

    # ── 启动转写 ────────────────────────────────────────────────────────────
    def start(
        self,
        audio_path: str,
        input_headers: Optional[dict] = None,
        prefer_cpp: bool = False,
    ) -> bool:
        """
        启动转写任务。

        :param audio_path: 音频/视频文件路径
        :param input_headers: HTTP 头（流媒体场景）
        :param prefer_cpp: 是否优先使用 whisper.cpp
        :return: 是否成功启动
        """
        if self._is_running:
            logger.warning("转写任务正在进行中，拒绝重复启动")
            return False

        self._is_running = True
        self.transcribe_started.emit()

        # 创建后台线程
        self._thread = QThread()
        self._worker = TranscriberWorker(
            model_size=self._model_size,
            language=self._language,
        )
        self._worker.moveToThread(self._thread)

        # 连接信号
        self._worker.progress_updated.connect(self._on_progress)
        self._worker.text_segment.connect(self._on_text_segment)
        self._worker.transcription_done.connect(self._on_done)
        self._worker.transcription_error.connect(self._on_error)

        # 降低线程优先级
        thread = self._thread
        self._thread.started.connect(
            lambda: thread.setPriority(QThread.Priority.LowPriority)
        )

        # 启动转写
        self._thread.started.connect(
            lambda: self._worker.transcribe(
                audio_path,
                input_headers=input_headers,
                prefer_cpp=prefer_cpp,
            )
        )
        self._thread.start()

        logger.info("转写任务启动: %s (model=%s)", audio_path[:80], self._model_size)
        return True

    def cancel(self) -> None:
        """取消当前转写"""
        if self._worker:
            self._worker.cancel()
        self._cleanup()

    def pause(self) -> None:
        """暂停转写"""
        if self._worker:
            self._worker.pause()

    def resume(self) -> None:
        """恢复转写"""
        if self._worker:
            self._worker.resume()

    # ── 内部回调 ────────────────────────────────────────────────────────────
    def _on_progress(self, progress: float) -> None:
        """进度更新"""
        self.progress_updated.emit(progress)

    def _on_text_segment(self, text: str, start_sec: float, end_sec: float) -> None:
        """实时文字片段"""
        if text and text.strip():
            self.text_segment.emit(text.strip(), start_sec, end_sec)

    def _on_done(self, entries: List[SubtitleEntry]) -> None:
        """转写完成"""
        # 延迟清理线程
        QTimer.singleShot(100, lambda: self._cleanup_and_emit_done(entries))

    def _cleanup_and_emit_done(self, entries: List[SubtitleEntry]) -> None:
        """清理线程并发射完成信号"""
        self._cleanup()
        self.transcribe_done.emit(entries)

    def _on_error(self, error: str) -> None:
        """转写失败"""
        QTimer.singleShot(100, lambda: self._cleanup_and_emit_error(error))

    def _cleanup_and_emit_error(self, error: str) -> None:
        """清理线程并发射错误信号"""
        self._cleanup()
        self.transcribe_error.emit(error)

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
        """是否正在转写"""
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