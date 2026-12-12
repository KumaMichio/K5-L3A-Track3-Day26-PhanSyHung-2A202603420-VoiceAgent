"""Observer Pipecat đo latency từng lượt và ghi vào transcript (bài nâng cao C).

Chỉ là lớp mỏng: chuyển frame thành mốc thời gian cho ``TurnLatencyTracker`` (thuần Python,
test được offline) rồi ghi kết quả bằng ``TranscriptLogger.write_event``.
"""

from __future__ import annotations

from loguru import logger
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.observers.base_observer import BaseObserver, FramePushed

from .latency import LATENCY_EVENT, TurnLatencyTracker
from .transcript import TranscriptLogger


class LatencyObserver(BaseObserver):
    def __init__(self, transcript: TranscriptLogger, vad_stop_secs: float):
        # Một frame được đẩy lại qua từng processor; chỉ cần lần đẩy đầu tiên.
        super().__init__(observe_every_push=False)
        self._transcript = transcript
        self._tracker = TurnLatencyTracker(vad_stop_secs)

    async def on_push_frame(self, data: FramePushed) -> None:
        frame = data.frame
        if not data.first_push:
            return
        t = data.timestamp / 1e9  # đồng hồ pipeline (ns, đơn điệu)
        if isinstance(frame, VADUserStartedSpeakingFrame):
            self._tracker.user_started()
        elif isinstance(frame, VADUserStoppedSpeakingFrame):
            self._tracker.vad_stopped(t)
        elif isinstance(frame, UserStoppedSpeakingFrame):
            self._tracker.user_stopped(t)
        elif isinstance(frame, BotStartedSpeakingFrame):
            result = self._tracker.bot_started(t)
            if result:
                logger.info("Turn latency: {}", result)
                self._transcript.write_event(LATENCY_EVENT, **result)
