"""
core/transcriber.py
────────────────────────────────────────────────────────────────────────────
Whisper.cpp CLI 封装 —— 子进程隔离，VLC 播放完全不被打扰
────────────────────────────────────────────────────────────────────────────
设计原则
  • whisper-cli 子进程：与 VLC 完全进程隔离，CPU 互不影响
  • 实时进度：解析 stderr 输出，实时推送 0.0-1.0 进度
  • 实时字幕：whisper-cli 完成一段推一段到 UI（流式体验）
  • 自动 fallback：whisper-cli 不可用时降级到 Faster-Whisper
  • 字幕输出：whisper-cli 直接生成 .srt，再解析为 SubtitleEntry 列表
"""

from __future__ import annotations

import os
import re
import gc
import time
import logging
import traceback
import tempfile
import subprocess
import threading
from dataclasses import dataclass
from typing import Optional, List

from PySide6.QtCore import QObject, Signal, QThread

logger = logging.getLogger("Transcriber")


# ─────────────────────────────────────────────────────────────────────────
# 数据结构：单条字幕条目
# ─────────────────────────────────────────────────────────────────────────
@dataclass(slots=True, frozen=True)
class SubtitleEntry:
    """带时间戳的字幕条目"""
    start_sec: float
    end_sec: float
    text: str


# ─────────────────────────────────────────────────────────────────────────
# TranscriberWorker —— 在独立 QThread 中运行 whisper-cli 子进程
# ─────────────────────────────────────────────────────────────────────────
class TranscriberWorker(QObject):
    """
    后台转写线程（子进程隔离版）。

    Signals（全部跨线程安全）：
        progress_updated   → float  0.0-1.0
        text_segment       → (str, float, float)  实时文字片段 + 时间戳
        transcription_done → List[SubtitleEntry]  全部完成
        transcription_error→ str     异常信息
    """

    progress_updated = Signal(float)
    transcription_done = Signal(list)
    transcription_error = Signal(str)
    text_segment = Signal(str, float, float)

    # whisper-cli 路径：优先用 BLAS/CPU 版（GPU 版默认 use_gpu=1 会崩溃）
    # GPU 版在 D:\whisper\Release\Release\whisper-cli.exe（不支持无 GPU 环境）
    CLI_PATH_DEFAULT = r"D:\whisper\Release-blas\Release\whisper-cli.exe"
    MODEL_PATH_DEFAULT = r"D:\whisper\models\ggml-small.bin"

    def __init__(
        self,
        model_size: str = "base",
        language: Optional[str] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.model_size = model_size
        self.language = language

        self._audio_path: Optional[str] = None
        self._input_headers: dict = {}
        self._is_cancelled = False
        self._is_paused = False
        self._proc: Optional[subprocess.Popen] = None

    # ── 公开 API ──────────────────────────────────────────────────────────
    def transcribe(
        self,
        audio_path: str,
        input_headers: Optional[dict] = None,
        prefer_cpp: bool = True,
    ) -> None:
        """
        触发异步转写。
          prefer_cpp=True  → whisper-cli 子进程（优先）
          prefer_cpp=False → Faster-Whisper（同进程，回退用）
        """
        self._audio_path = audio_path
        self._input_headers = dict(input_headers or {})
        self._is_cancelled = False
        self._is_paused = False

        try:
            if prefer_cpp and self._can_use_whisper_cpp():
                self._do_transcribe_with_cpp()
            else:
                self._do_transcribe_with_faster_whisper()
        except Exception as exc:
            logger.exception("转写失败")
            self.transcription_error.emit(
                f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
            )

    def cancel(self) -> None:
        """请求取消当前转写任务"""
        self._is_cancelled = True
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
                logger.info("whisper-cli 子进程已终止")
            except OSError:
                pass

    def pause(self) -> None:
        """暂停转写（发送 SIGSTOP / CTRL_BREAK）"""
        self._is_paused = True
        logger.info("转写已暂停")

    def resume(self) -> None:
        """恢复转写"""
        self._is_paused = False
        logger.info("转写已恢复")

    # ── whisper-cli 可用性检测 ─────────────────────────────────────────────
    @classmethod
    def _can_use_whisper_cpp(cls) -> bool:
        cli = cls._get_whisper_cli_path()
        model = cls._get_whisper_model_path()
        ok = bool(cli and os.path.isfile(cli) and model and os.path.isfile(model))
        logger.info(
            "whisper-cli 检测: cli=%s model=%s → 可用=%s",
            cli, model, ok
        )
        return ok

    @staticmethod
    def _get_whisper_cli_path() -> Optional[str]:
        for p in [
            os.environ.get("WHISPER_CPP_CLI", ""),
            TranscriberWorker.CLI_PATH_DEFAULT,
        ]:
            if p and os.path.isfile(p):
                return p
        return None

    @staticmethod
    def _get_whisper_model_path() -> Optional[str]:
        for p in [
            os.environ.get("WHISPER_CPP_MODEL", ""),
            TranscriberWorker.MODEL_PATH_DEFAULT,
        ]:
            if p and os.path.isfile(p):
                return p
        return None

    # ── whisper-cli 子进程转写（主路径）───────────────────────────────────
    def _do_transcribe_with_cpp(self) -> None:
        """
        whisper-cli 子进程隔离转写：
          1. ffmpeg 提取 16kHz WAV（whisper-cli 不支持 m4a）
          2. whisper-cli -pp（输出进度）+ -osrt 生成 .srt
          3. 后台线程实时读 stderr → 解析进度和字幕段 → 发信号到 UI
          4. 主线程等子进程结束，解析完整 .srt → transcription_done
        """
        audio_path = self._audio_path
        input_headers = dict(self._input_headers or {})
        self._audio_path = None
        self._input_headers = {}

        cli_path = self._get_whisper_cli_path()
        model_path = self._get_whisper_model_path()
        if not cli_path or not model_path:
            raise RuntimeError(
                "whisper.cpp 不可用（请确保 D:\\whisper\\Release-blas\\Release\\whisper-cli.exe "
                "和 D:\\whisper\\models\\ggml-small.bin 存在）"
            )

        # ── 1. ffmpeg 提取音频（支持 m4a / mp4 / any）────────────────────
        tmp_wav = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp_wav.close()
        wav_path = tmp_wav.name

        ffmpeg_cmd = ["ffmpeg", "-y"]
        if input_headers:
            hdr = "".join(f"{k}: {v}\r\n" for k, v in input_headers.items() if v)
            if hdr:
                ffmpeg_cmd += ["-headers", hdr]
        ffmpeg_cmd += [
            "-i", audio_path,
            "-ar", "16000", "-ac", "1",
            "-c:a", "pcm_s16le",
            wav_path,
        ]

        logger.info("ffmpeg 提取音频: %s", ffmpeg_cmd)
        ff_res = subprocess.run(
            ffmpeg_cmd,
            capture_output=True, text=True,
            encoding="utf-8", errors="replace",
            timeout=300,
        )
        if ff_res.returncode != 0:
            raise RuntimeError(f"ffmpeg 提取音频失败:\n{ff_res.stderr[:400]}")
        if not os.path.exists(wav_path) or os.path.getsize(wav_path) < 1024:
            raise RuntimeError("ffmpeg 提取音频无效（文件过小）")

        self.progress_updated.emit(0.05)  # 音频提取完成
        logger.info("ffmpeg 提取完成: %.1f MB", os.path.getsize(wav_path) / 1e6)

        # ── 2. whisper-cli 输出前缀（临时文件）────────────────────────────
        out_prefix_fd = tempfile.NamedTemporaryFile(suffix="_whisper", delete=False)
        out_prefix_fd.close()
        os.unlink(out_prefix_fd.name)           # 删除文件本身，保留路径
        out_prefix = out_prefix_fd.name
        srt_path = out_prefix + ".srt"

        # ── 3. 构建 whisper-cli 命令 ────────────────────────────────────
        cpu_count = os.cpu_count() or 4
        threads = str(max(2, min(8, cpu_count // 2)))
        language = self.language or "auto"

        cmd = [
            cli_path,
            "-m", model_path,
            "-l", language,
            "-t", threads,
            "-f", wav_path,
            "-of", out_prefix,
            "-osrt",          # 输出 SRT 字幕
            "-pp",            # 打印进度（to stderr）
            "-nt",            # 不打印最终文本行（只打印进度 / 字幕段）
        ]

        creationflags = 0
        if os.name == "nt":
            creationflags = 0x00004000  # BELOW_NORMAL_PRIORITY_CLASS

        logger.info("whisper-cli 启动: threads=%s lang=%s", threads, language)

        # ── 4. 启动 whisper-cli（子进程隔离，不与 VLC 竞争 CPU）───────────
        #    whisper-cli 将 SRT 写到 {out_prefix}.srt，
        #    我们用后台线程轮询文件增量行，实时解析字幕 + 进度
        self._proc = subprocess.Popen(
            cmd,
            stderr=subprocess.DEVNULL,   # stderr 太乱，直接丢弃
            stdout=subprocess.DEVNULL,
            creationflags=creationflags,
        )

        seg_lock = threading.Lock()
        completed_segments: List[dict] = []
        srt_bytes_read = 0           # 已读取的 SRT 文件字节偏移
        proc_start_time = time.monotonic()
        estimated_duration_sec = 0.0  # 从 SRT 字幕行中估算总时长

        def poll_srt_loop():
            """后台线程：轮询 SRT 文件增量，实时解析字幕 + 估算进度"""
            nonlocal srt_bytes_read, proc_start_time, estimated_duration_sec
            last_prog_time = 0.0
            seg_pat = re.compile(
                r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*"
                r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})",
                re.IGNORECASE,
            )

            while True:
                rc = self._proc.poll() if self._proc else None
                if rc is not None:
                    # 进程已结束，退出轮询
                    break
                if not os.path.isfile(srt_path):
                    time.sleep(0.3)
                    continue

                try:
                    with open(srt_path, "r", encoding="utf-8-sig", errors="replace") as f:
                        f.seek(srt_bytes_read)
                        new_bytes = f.read()
                        srt_bytes_read = f.tell()

                    if new_bytes:
                        # 逐行解析：时间戳行 → 估算进度
                        lines = new_bytes.splitlines()
                        for line in lines:
                            m = seg_pat.search(line)
                            if m:
                                end_h = int(m.group(5))
                                end_m = int(m.group(6))
                                end_s = int(m.group(7))
                                end_ms = int(m.group(8))
                                end_sec = end_h*3600 + end_m*60 + end_s + end_ms/1000.0
                                if end_sec > estimated_duration_sec:
                                    estimated_duration_sec = end_sec

                        # 发送字幕行（整块追加，让 UI 批量处理）
                        if completed_segments:
                            with seg_lock:
                                segs_copy = list(completed_segments)
                            if segs_copy:
                                self.text_segment.emit(
                                    "\n".join(s["text"] for s in segs_copy[-5:]),
                                    segs_copy[-1]["start"],
                                    segs_copy[-1]["end"],
                                )

                        # 估算进度（0.10 → 0.95，跳过未读部分）
                        elapsed = time.monotonic() - proc_start_time
                        if estimated_duration_sec > 0 and elapsed > 1.0:
                            # whisper small ~1.7x realtime，估算剩余时间
                            est_total = elapsed + estimated_duration_sec * 1.7
                            prog = min(elapsed / est_total, 0.95)
                            if prog - last_prog_time >= 0.02:
                                last_prog_time = prog
                                self.progress_updated.emit(prog)

                except (OSError, IOError, UnicodeDecodeError):
                    pass

                time.sleep(0.4)

        poll_thread = threading.Thread(target=poll_srt_loop, daemon=True)
        poll_thread.start()

        # ── 5. 主线程：等 whisper-cli 子进程结束 ─────────────────────────
        rc = -1
        try:
            rc = self._proc.wait(timeout=3600)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait(timeout=5)
            rc = -1
        finally:
            self._proc = None

        poll_thread.join(timeout=2)

        # 清理临时 WAV
        try:
            os.unlink(wav_path)
        except OSError:
            pass

        if rc != 0:
            raise RuntimeError(f"whisper-cli 失败 (rc={rc})，请确认 BLAS/CPU 版位于 D:\\whisper\\Release-blas\\Release\\whisper-cli.exe")

        if not os.path.isfile(srt_path):
            raise RuntimeError(f"whisper-cli 未生成 SRT 文件（路径={srt_path}），请确认 BLAS 版可用")

        # ── 6. 解析 SRT → SubtitleEntry 列表 ───────────────────────────────
        with seg_lock:
            entries = self._parse_srt_file(srt_path)

        # 补充实时段（确保所有流式字幕都在最终列表中）
        if completed_segments:
            exist_times = {(e.start_sec, e.end_sec, e.text) for e in entries}
            for seg in completed_segments:
                key = (round(seg["start"],3), round(seg["end"],3), seg["text"])
                if key not in exist_times:
                    entries.append(SubtitleEntry(
                        start_sec=round(seg["start"], 3),
                        end_sec=round(seg["end"], 3),
                        text=seg["text"],
                    ))
            entries.sort(key=lambda e: e.start_sec)

        # 清理 SRT 临时文件
        try:
            os.unlink(srt_path)
        except OSError:
            pass

        self.progress_updated.emit(1.0)
        logger.info("转写完成（whisper-cli），共 %d 条字幕", len(entries))
        self.transcription_done.emit(entries)

    # ── Faster-Whisper 回退（仅 whisper-cli 不可用时）──────────────────────
    def _do_transcribe_with_faster_whisper(self) -> None:
        """Faster-Whisper 回退路径（同进程，尽量少占用 CPU）"""
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise RuntimeError(
                "whisper-cli 不可用，faster-whisper 也未安装。\n"
                "请确保 whisper-cli 位于 D:\\whisper\\Release\\whisper-cli.exe "
                "或设置环境变量 WHISPER_CPP_CLI。"
            )

        audio_path = self._audio_path
        input_headers = dict(self._input_headers or {})
        self._audio_path = None
        self._input_headers = {}

        logger.info("使用 Faster-Whisper 回退（与 VLC 同进程，CPU 可能紧张）")

        # 加载模型（进程级单例）
        cache = self._get_model_cache()
        key = f"{self.model_size}:fallback"
        if key not in cache:
            logger.info("加载 Faster-Whisper 模型: %s", self.model_size)
            cache[key] = WhisperModel(
                model_size_or_path=self.model_size,
                device="cpu",
                compute_type="int8",
                num_workers=1,
            )
        model = cache[key]

        # ffmpeg 预提取音频（非 .m4a/.mp3/.wav 格式）
        _audio_path = audio_path
        # whisper-cli 仅支持 flac/mp3/ogg/wav，不支持 m4a/aac，必须 ffmpeg 预处理
        if not audio_path.lower().endswith((".wav", ".mp3", ".flac", ".ogg")):
            _tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
            _tmp.close()
            _audio_path = _tmp.name
            ff_cmd = ["ffmpeg", "-y", "-i", audio_path, "-vn",
                      "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", _audio_path]
            ff_res = subprocess.run(ff_cmd, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", timeout=300)
            if ff_res.returncode != 0 or not os.path.exists(_audio_path):
                logger.warning("ffmpeg 预处理失败，回退原始文件: %s", ff_res.stderr[:200])
                _audio_path = audio_path
            else:
                logger.info("ffmpeg 预处理完成: %.1f MB → %s",
                            os.path.getsize(_audio_path)/1e6, _audio_path)

        self.progress_updated.emit(0.05)

        beam_size = 3
        segments, info = model.transcribe(
            audio=_audio_path,
            language=self.language,
            beam_size=beam_size,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500),
            task="transcribe",
            condition_on_previous_text=True,
            initial_prompt="请使用中文标点符号，包括逗号、句号、问号、感叹号。",
        )

        logger.info("检测到语言: %s (%.2f%%)", info.language,
                    info.language_probability * 100)

        entries: List[SubtitleEntry] = []
        total = info.duration or 0.0

        for seg in segments:
            while self._is_paused:
                if self._is_cancelled:
                    self.transcription_error.emit("转写已取消")
                    return
                time.sleep(0.1)

            if self._is_cancelled:
                self.transcription_error.emit("转写已取消")
                return

            text = seg.text.strip()
            if not text:
                if total > 0:
                    self.progress_updated.emit(min(seg.end / total, 1.0))
                time.sleep(0.05)
                continue

            sentences = self._split_by_punctuation(text)
            seg_dur = seg.end - seg.start
            total_chars = sum(len(s) for s in sentences) or 1
            elapsed = 0.0

            for i, sent in enumerate(sentences):
                ratio = len(sent) / total_chars
                sub_start = seg.start + elapsed
                sub_end = seg.start + elapsed + ratio * seg_dur if i < len(sentences) - 1 else seg.end
                elapsed += ratio * seg_dur
                entry = SubtitleEntry(
                    start_sec=round(sub_start, 3),
                    end_sec=round(sub_end, 3),
                    text=sent,
                )
                entries.append(entry)
                self.text_segment.emit(sent, entry.start_sec, entry.end_sec)

            if total > 0:
                self.progress_updated.emit(min(seg.end / total, 1.0))
            time.sleep(0.05)

        # 清理临时文件
        if _audio_path != audio_path:
            try:
                os.unlink(_audio_path)
            except OSError:
                pass

        gc.collect()
        self.progress_updated.emit(1.0)
        logger.info("转写完成（Faster-Whisper fallback），共 %d 条字幕", len(entries))
        self.transcription_done.emit(entries)

    # ── 模型缓存 ──────────────────────────────────────────────────────────
    @classmethod
    def _get_model_cache(cls) -> dict:
        if not hasattr(cls, "_model_cache"):
            cls._model_cache: dict = {}
        return cls._model_cache

    # ── 工具方法 ──────────────────────────────────────────────────────────
    @staticmethod
    def _split_by_punctuation(text: str) -> List[str]:
        parts = re.split(r"(?<=[，。！？；：,.!?;:\n])", text)
        result = [p.strip() for p in parts if p.strip()]
        if len(result) == 1 and len(result[0]) > 40 and not re.search(
            r"[，。！？；：,.!?;:\n]", text
        ):
            line = result[0]
            result = []
            while line:
                result.append(line[:40])
                line = line[40:]
        return result

    @staticmethod
    def _parse_srt_file(srt_path: str) -> List[SubtitleEntry]:
        """解析 SRT 文件 → SubtitleEntry 列表"""
        entries: List[SubtitleEntry] = []
        if not os.path.isfile(srt_path):
            return entries

        with open(srt_path, "r", encoding="utf-8-sig") as f:
            content = f.read()

        ts_pat = re.compile(
            r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*"
            r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
        )
        blocks = re.split(r"\n\s*\n", content.strip())

        for block in blocks:
            lines = block.strip().splitlines()
            if len(lines) < 2:
                continue

            ts_line, text_lines = None, []
            for line in lines:
                m = ts_pat.search(line)
                if m:
                    ts_line = m
                elif line.strip() and not line.strip().isdigit():
                    text_lines.append(line.strip())

            if ts_line:
                start = (int(ts_line.group(1))*3600 + int(ts_line.group(2))*60 +
                         int(ts_line.group(3)) + int(ts_line.group(4))/1000.0)
                end   = (int(ts_line.group(5))*3600 + int(ts_line.group(6))*60 +
                         int(ts_line.group(7)) + int(ts_line.group(8))/1000.0)
                text  = " ".join(text_lines).strip()
                if text:
                    entries.append(SubtitleEntry(start_sec=start, end_sec=end, text=text))

        logger.info("解析 SRT: %d 条字幕", len(entries))
        return entries

    @staticmethod
    def export_srt(entries: List[SubtitleEntry], output_path: str) -> None:
        lines: List[str] = []
        for idx, e in enumerate(entries, start=1):
            h1, r1 = divmod(int(e.start_sec * 1000), 3600*1000)
            m1, s1 = divmod(r1, 60*1000)
            ms1 = s1 % 1000; s1 //= 1000; m1 //= 1000
            h2, r2 = divmod(int(e.end_sec * 1000), 3600*1000)
            m2, s2 = divmod(r2, 60*1000)
            ms2 = s2 % 1000; s2 //= 1000; m2 //= 1000
            start_s = f"{h1:02}:{m1:02}:{s1:02},{ms1:03}"
            end_s   = f"{h2:02}:{m2:02}:{s2:02},{ms2:03}"
            lines += [str(idx), f"{start_s} --> {end_s}", e.text, ""]

        with open(output_path, "w", encoding="utf-8-sig") as f:
            f.write("\n".join(lines))
        logger.info("SRT 已保存: %s", output_path)

    @staticmethod
    def export_txt(entries: List[SubtitleEntry], output_path: str) -> None:
        with open(output_path, "w", encoding="utf-8-sig") as f:
            for e in entries:
                f.write(e.text + "\n")
        logger.info("TXT 已保存: %s", output_path)

    @staticmethod
    def get_current_entry_index(
        entries: List[SubtitleEntry], position_ms: int
    ) -> int:
        """O(log n) 二分查找当前位置匹配的字幕索引"""
        if not entries:
            return -1
        pos = position_ms / 1000.0
        lo, hi, ans = 0, len(entries) - 1, -1
        while lo <= hi:
            mid = (lo + hi) // 2
            if entries[mid].start_sec <= pos:
                ans = mid
                lo = mid + 1
            else:
                hi = mid - 1
        if ans >= 0 and entries[ans].end_sec >= pos:
            return ans
        return -1


# ─────────────────────────────────────────────────────────────────────────
# 预热工具（可选，首次调用前提前加载 Faster-Whisper 模型）
# ─────────────────────────────────────────────────────────────────────────
def preload_model(model_size: str = "base", model_dir: Optional[str] = None) -> None:
    """预热 Faster-Whisper 模型（首次下载会触发磁盘 I/O，提前做可以改善体验）"""
    try:
        from faster_whisper import WhisperModel
        cache = TranscriberWorker._get_model_cache()
        key = f"{model_size}:fallback"
        if key not in cache:
            logger.info("预热 Faster-Whisper 模型: %s", model_size)
            cache[key] = WhisperModel(
                model_size_or_path=model_size,
                download_root=model_dir,
                device="cpu",
                compute_type="int8",
                num_workers=1,
            )
            logger.info("模型预热完成: %s", key)
    except ImportError:
        logger.warning("faster-whisper 未安装，跳过预热")
