"""
gui/player_controller.py
────────────────────────────────────────────────────────────────────────────
VLC 播放器控制类 - 初始化、播放/暂停/停止、进度轮询、流媒体解析
约束: 视频画面始终内嵌在主界面指定区域内，禁止任何形式的独立窗口/画中画/悬浮窗。
────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import re
import logging
from typing import Optional, Callable
from PySide6.QtCore import QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtWidgets import QWidget
import vlc

# 导入核心模块
from core import (
    fetch_stream_info,
    fetch_bilibili_stream_info,
)

logger = logging.getLogger("PlayerController")


class PlayerController(QObject):
    """
    VLC 播放器控制器。

    Signals:
        state_changed        → vlc.State  播放器状态变化
        position_changed     → int (ms)   播放位置变化
        duration_changed     → int (ms)   视频时长变化
        stream_resolved      → dict       流媒体解析成功
        stream_failed        → str        流媒体解析失败
        media_loaded         → str        媒体文件加载完成
    """

    state_changed = Signal(object)     # vlc.State
    position_changed = Signal(int)     # ms
    duration_changed = Signal(int)     # ms
    stream_resolved = Signal(dict)
    stream_failed = Signal(str)
    media_loaded = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        # VLC 实例
        self._vlc_instance: Optional[vlc.Instance] = None
        self._vlc_player: Optional[vlc.MediaPlayer] = None
        self._vlc_prev_state: Optional[vlc.State] = None
        self._vlc_prev_media: Optional[vlc.Media] = None

        # 视频输出 widget（用于绑定 hwnd）
        self._video_widget: Optional[QObject] = None

        # 状态变量
        self._current_media_path: Optional[str] = None
        self._stream_source_url: Optional[str] = None
        self._stream_fallback_used: bool = False
        self._auto_play_pending: bool = False

        # 轮询定时器
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll_vlc_state)

        # 上次 position 推送时间戳（用于限速）
        self._last_position_ms: int = -1
        self._last_position_emit_ms: int = 0

    # ── 初始化 ────────────────────────────────────────────────────────────
    def initialize(self) -> None:
        """初始化 VLC 播放器"""
        # 核心约束: 禁止任何形式的独立窗口/悬浮窗/画中画
        # --no-video-title-show   不显示视频标题覆盖层
        # --no-xlib               禁用 X11（Linux fallback）
        # --no-sub-autodetect-file 禁止字幕文件自动检测弹层
        # --avcodec-hw=dxva2      启用 DirectX 视频加速（Windows）
        # --avcodec-skiploopfilter all  跳过耗时的环路滤波
        self._vlc_instance = vlc.Instance(
            "--no-video-title-show",
            "--no-xlib",
            "--no-sub-autodetect-file",
            "--avcodec-hw=dxva2",
            "--avcodec-skiploopfilter=all",
        )
        self._vlc_player = self._vlc_instance.media_player_new()
        self._vlc_player.video_set_spu(-1)  # 禁用内嵌字幕

        # 绑定事件
        ev = self._vlc_player.event_manager()
        ev.event_attach(vlc.EventType.MediaPlayerPositionChanged, self._on_vlc_position_changed)
        ev.event_attach(vlc.EventType.MediaPlayerLengthChanged, self._on_vlc_length_changed)

        # 启动轮询
        self._poll_timer.start(100)

    def set_video_widget(self, widget: QObject) -> None:
        """设置视频输出 widget"""
        self._video_widget = widget

    def bind_to_widget(self) -> None:
        """将 VLC 视频输出绑定到 widget（内嵌播放，防止弹出独立窗口）"""
        if not self._vlc_player or not self._video_widget:
            return
        try:
            wid = int(self._video_widget.winId())
            if wid == 0:
                return
            self._vlc_player.set_hwnd(wid)
            logger.info("VLC 视频已绑定到 widget (hwnd=%s)", wid)
        except Exception as exc:
            logger.warning("VLC set_hwnd 失败: %s", exc)

    # ── 播放控制 ────────────────────────────────────────────────────────────
    def load_media(self, file_path: str) -> None:
        """加载媒体文件"""
        if not self._vlc_instance or not self._vlc_player:
            self.initialize()

        media = self._vlc_instance.media_new(file_path)
        self._vlc_player.set_media(media)
        self._vlc_player.video_set_spu(-1)
        self._current_media_path = file_path
        logger.info("加载媒体: %s", file_path)

    def load_stream(self, stream_url: str, http_headers: Optional[dict] = None) -> None:
        """加载流媒体地址"""
        if not self._vlc_instance or not self._vlc_player:
            self.initialize()

        media = self._vlc_instance.media_new(stream_url)
        self._apply_http_headers(media, http_headers or {})
        self._vlc_player.set_media(media)
        self._vlc_player.video_set_spu(-1)
        logger.info("加载流媒体: %s", stream_url[:80])

    def play(self) -> None:
        """播放"""
        if self._vlc_player:
            self._vlc_player.play()

    def pause(self) -> None:
        """暂停"""
        if self._vlc_player:
            self._vlc_player.pause()

    def stop(self) -> None:
        """停止"""
        if self._vlc_player:
            self._vlc_player.stop()

    def toggle_playback(self) -> None:
        """切换播放/暂停"""
        if not self._vlc_player:
            return
        state = self._vlc_player.get_state()
        if state == vlc.State.Playing:
            self.pause()
        else:
            self.play()

    def seek(self, position_ms: int) -> None:
        """跳转到指定位置（毫秒）"""
        if self._vlc_player:
            self._vlc_player.set_time(position_ms)

    # ── 状态获取 ────────────────────────────────────────────────────────────
    def get_state(self) -> vlc.State:
        """获取当前播放状态"""
        if self._vlc_player:
            return self._vlc_player.get_state()
        return vlc.State.NothingSpecial

    def get_position(self) -> int:
        """获取当前播放位置（毫秒）"""
        if self._vlc_player:
            return self._vlc_player.get_time()
        return 0

    def get_duration(self) -> int:
        """获取视频时长（毫秒）"""
        if self._vlc_player:
            return self._vlc_player.get_length()
        return 0

    def is_playing(self) -> bool:
        """是否正在播放"""
        if self._vlc_player:
            return self._vlc_player.get_state() == vlc.State.Playing
        return False

    def get_current_media(self) -> Optional[str]:
        """获取当前媒体路径"""
        return self._current_media_path

    # ── 流媒体解析 ────────────────────────────────────────────────────────────
    @staticmethod
    def is_bilibili_url(url: str) -> bool:
        """判断是否为 B 站链接"""
        u = (url or "").lower()
        if "bilibili.com" in u or "b23.tv" in u:
            return True
        return bool(re.search(r"(BV[0-9A-Za-z]{10})", url or ""))

    def resolve_stream(self, url: str) -> None:
        """解析流媒体地址（异步，通过 Signal 返回结果）"""
        from PySide6.QtCore import QThread

        class StreamResolver(QThread):
            result = Signal(dict)
            error = Signal(str)

            def __init__(self, url: str, is_bilibili: bool):
                super().__init__()
                self.url = url
                self.is_bilibili = is_bilibili

            def run(self):
                try:
                    if self.is_bilibili:
                        info = fetch_bilibili_stream_info(self.url)
                    else:
                        info = fetch_stream_info(self.url)
                    self.result.emit(info)
                except Exception as exc:
                    self.error.emit(str(exc))

        resolver = StreamResolver(url, self.is_bilibili_url(url))
        resolver.result.connect(self._on_stream_resolved)
        resolver.error.connect(self._on_stream_failed)
        resolver.start()
        # 保存引用防止被回收
        self._resolver = resolver

    def _on_stream_resolved(self, info: dict) -> None:
        """流媒体解析成功"""
        self.stream_resolved.emit(info)

    def _on_stream_failed(self, error: str) -> None:
        """流媒体解析失败"""
        self.stream_failed.emit(error)

    # ── HTTP 头注入 ────────────────────────────────────────────────────────────
    def _apply_http_headers(self, media: vlc.Media, headers: dict) -> None:
        """为 VLC 媒体设置 HTTP 头"""
        if not media or not headers:
            return
        try:
            user_agent = headers.get("User-Agent") or headers.get("user-agent")
            referer = headers.get("Referer") or headers.get("referer")
            if user_agent:
                media.add_option(f":http-user-agent={user_agent}")
            if referer:
                media.add_option(f":http-referrer={referer}")
            for key, value in headers.items():
                if not value:
                    continue
                key_l = str(key).lower()
                if key_l in ("user-agent", "referer"):
                    continue
                media.add_option(f":http-header={key}: {value}")
        except Exception as exc:
            logger.warning("设置 VLC HTTP 头失败: %s", exc)

    # ── 内嵌安全约束 ────────────────────────────────────────────────────────
    # 核心原则: 任何时候播放前都必须 re-bind 到 widget, 防止 VLC 脱离宿主窗口
    def _ensure_embedded(self) -> bool:
        """确保 VLC 视频输出绑定在宿主 widget 上。
        QWidget.winId() 可能在 resize / show 时变化, 每次 play 前必须调用此方法。
        返回 True 表示绑定成功。
        """
        if not self._vlc_player or not self._video_widget:
            return False
        wid = int(self._video_widget.winId())
        if wid == 0:
            return False
        try:
            self._vlc_player.set_hwnd(wid)
            return True
        except Exception as exc:
            logger.warning("VLC set_hwnd 失败 (已强制内嵌): %s", exc)
            return False

    # ── VLC 事件回调 ────────────────────────────────────────────────────────────
    def _on_vlc_position_changed(self, event) -> None:
        """VLC position changed 事件（由 VLC 原生事件触发，精确且无信号风暴）"""
        if self._vlc_player:
            self.position_changed.emit(self._vlc_player.get_time())

    def _on_vlc_length_changed(self, event) -> None:
        """VLC length changed 事件"""
        if self._vlc_player:
            self.duration_changed.emit(self._vlc_player.get_length())

    def _poll_vlc_state(self) -> None:
        """轮询 VLC 播放器状态"""
        if not self._vlc_player:
            return

        cur_state = self._vlc_player.get_state()
        if cur_state != self._vlc_prev_state:
            self.state_changed.emit(cur_state)
            self._vlc_prev_state = cur_state

        cur_media = self._vlc_player.get_media()
        if cur_media is not self._vlc_prev_media:
            if cur_media is not None:
                self.duration_changed.emit(self._vlc_player.get_length())
                if self._current_media_path:
                    self.media_loaded.emit(self._current_media_path)
            self._vlc_prev_media = cur_media

    # ── 清理 ────────────────────────────────────────────────────────────────────
    def cleanup(self) -> None:
        """清理资源"""
        self._poll_timer.stop()
        if self._vlc_player:
            self._vlc_player.stop()
        if hasattr(self, "_resolver") and self._resolver:
            self._resolver.quit()
            self._resolver.wait(3000)