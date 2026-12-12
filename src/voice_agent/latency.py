"""Thống kê latency từng lượt từ transcript JSONL (bài nâng cao C).

Observer trong ``observers.py`` ghi mỗi lượt một dòng ``{"role": "metrics", "event": "latency",
"latency_s": ..., "latency_from_speech_end_s": ...}`` vào ``logs/transcript-*.jsonl``. Module này
thuần Python (không import Pipecat) để test offline và để lệnh ``voice-agent latency`` chạy được
không cần mic.

- ``latency_s``: từ ``UserStoppedSpeakingFrame`` (pipeline đã chốt hết lượt) đến
  ``BotStartedSpeakingFrame``. Gồm STT + LLM + tool + TTS + mạng, KHÔNG gồm thời gian chờ VAD.
- ``latency_from_speech_end_s``: từ lúc người dùng thực sự ngừng nói (thời điểm
  ``VADUserStoppedSpeakingFrame`` trừ ``VAD_STOP_SECS``) đến lúc bot cất tiếng. Đây là con số
  người dùng cảm nhận, dùng cho bảng tuning.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

LATENCY_EVENT = "latency"
METRIC_KEYS = ("latency_s", "latency_from_speech_end_s")


@dataclass(frozen=True)
class LatencyStats:
    count: int
    mean: float
    p50: float
    p90: float
    max: float


def percentile(values: list[float], q: float) -> float:
    """Percentile kiểu nearest-rank (q trong [0, 100]). Danh sách rỗng → ValueError."""
    if not values:
        raise ValueError("Không có giá trị nào để tính percentile")
    if not 0 <= q <= 100:
        raise ValueError(f"q={q} phải nằm trong [0, 100]")
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]


def summarize(values: list[float]) -> LatencyStats:
    if not values:
        raise ValueError("Không có lượt nào có số đo latency")
    return LatencyStats(
        count=len(values),
        mean=sum(values) / len(values),
        p50=percentile(values, 50),
        p90=percentile(values, 90),
        max=max(values),
    )


def load_latencies(paths: list[Path], key: str = "latency_from_speech_end_s") -> list[float]:
    """Đọc mọi dòng latency từ các file JSONL. Dòng hỏng hoặc thiếu ``key`` bị bỏ qua."""
    if key not in METRIC_KEYS:
        raise ValueError(f"key={key!r} không hỗ trợ; chọn một trong {', '.join(METRIC_KEYS)}")
    values: list[float] = []
    for path in paths:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("event") != LATENCY_EVENT:
                continue
            value = record.get(key)
            if isinstance(value, int | float) and value >= 0:
                values.append(float(value))
    return values


class TurnLatencyTracker:
    """Máy trạng thái thuần Python: nhận mốc thời gian, trả về số đo khi bot bắt đầu nói.

    Tách khỏi observer Pipecat để test không cần pipeline. Mỗi lượt chỉ đo một lần: sau khi
    bot đã cất tiếng, các ``bot_started`` tiếp theo (vd: câu thứ hai) bị bỏ qua cho tới khi
    người dùng nói lượt mới.
    """

    def __init__(self, vad_stop_secs: float):
        self.vad_stop_secs = vad_stop_secs
        self._vad_stopped_at: float | None = None
        self._user_stopped_at: float | None = None

    def vad_stopped(self, t: float) -> None:
        self._vad_stopped_at = t

    def user_started(self) -> None:
        # Người dùng nói tiếp (ngập ngừng): mốc VAD cũ không còn là điểm kết thúc lượt.
        self._vad_stopped_at = None
        self._user_stopped_at = None

    def user_stopped(self, t: float) -> None:
        self._user_stopped_at = t

    def bot_started(self, t: float) -> dict[str, float] | None:
        if self._user_stopped_at is None:
            return None  # câu chào, hoặc lượt đã đo rồi
        result = {"latency_s": round(t - self._user_stopped_at, 3)}
        if self._vad_stopped_at is not None:
            speech_end = self._vad_stopped_at - self.vad_stop_secs
            result["latency_from_speech_end_s"] = round(t - speech_end, 3)
        self._user_stopped_at = None
        self._vad_stopped_at = None
        return result
