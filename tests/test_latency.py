"""Bài nâng cao C: đo latency tự động (tracker thuần Python, observer Pipecat, lệnh CLI)."""

from __future__ import annotations

import json

import pytest

from voice_agent.cli import main
from voice_agent.latency import (
    TurnLatencyTracker,
    load_latencies,
    percentile,
    summarize,
)
from voice_agent.transcript import TranscriptLogger, read_transcript


def test_percentile_nearest_rank():
    values = [0.5, 0.1, 0.4, 0.3, 0.2, 0.9, 0.8, 0.7, 0.6, 1.0]
    assert percentile(values, 50) == 0.5
    assert percentile(values, 90) == 0.9
    assert percentile(values, 100) == 1.0
    assert percentile([2.0], 90) == 2.0


@pytest.mark.parametrize(("values", "q"), [([], 50), ([1.0], 101)])
def test_percentile_rejects_bad_input(values, q):
    with pytest.raises(ValueError):
        percentile(values, q)


def test_summarize():
    s = summarize([1.0, 2.0, 3.0])
    assert (s.count, s.mean, s.p50, s.p90, s.max) == (3, 2.0, 2.0, 3.0, 3.0)
    with pytest.raises(ValueError):
        summarize([])


def test_tracker_measures_one_turn():
    tracker = TurnLatencyTracker(vad_stop_secs=0.2)
    tracker.vad_stopped(10.0)  # người dùng thực sự ngừng nói ở 9.8
    tracker.user_stopped(10.3)  # smart-turn chốt lượt
    assert tracker.bot_started(11.5) == {"latency_s": 1.2, "latency_from_speech_end_s": 1.7}
    # Câu thứ hai trong cùng lượt trả lời không bị đo lại.
    assert tracker.bot_started(13.0) is None


def test_tracker_ignores_greeting_and_resets_on_hesitation():
    tracker = TurnLatencyTracker(vad_stop_secs=0.2)
    assert tracker.bot_started(1.0) is None  # câu chào: chưa có lượt người dùng
    tracker.vad_stopped(5.0)
    tracker.user_started()  # ngập ngừng rồi nói tiếp
    tracker.vad_stopped(7.0)
    tracker.user_stopped(7.1)
    assert tracker.bot_started(8.0)["latency_from_speech_end_s"] == pytest.approx(1.2)


def test_tracker_without_vad_frame_only_reports_pipeline_latency():
    tracker = TurnLatencyTracker(vad_stop_secs=0.2)
    tracker.user_stopped(2.0)
    assert tracker.bot_started(2.5) == {"latency_s": 0.5}


def test_write_event_and_load_latencies(tmp_path):
    log = TranscriptLogger("s1", log_dir=tmp_path)
    log.write("user", "câu hỏi")
    log.write_event("latency", latency_s=0.8, latency_from_speech_end_s=1.0)
    log.write_event("latency", latency_s=1.2, latency_from_speech_end_s=1.4)
    log.write_event("other", latency_s=99)
    records = read_transcript(log.path)
    assert records[1]["role"] == "metrics" and "text" not in records[1]
    with log.path.open("a", encoding="utf-8") as fh:
        fh.write("không phải json\n")
    assert load_latencies([log.path]) == [1.0, 1.4]
    assert load_latencies([log.path], "latency_s") == [0.8, 1.2]
    with pytest.raises(ValueError):
        load_latencies([log.path], "unknown")


def test_cli_latency_prints_mean_and_p90(tmp_path, capsys):
    path = tmp_path / "transcript-a.jsonl"
    lines = [
        {"event": "latency", "latency_s": v, "latency_from_speech_end_s": v + 0.2}
        for v in (1.0, 2.0, 3.0)
    ]
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    assert main(["latency", str(tmp_path / "transcript-*.jsonl")]) == 0
    out = capsys.readouterr().out
    assert "n=3" in out and "mean=2.00s" in out and "p90=3.00s" in out
    assert "mean=2.20s" in out


def test_cli_latency_fails_without_files(tmp_path, capsys):
    assert main(["latency", str(tmp_path / "none-*.jsonl")]) == 1


async def test_observer_writes_latency_to_transcript(tmp_path):
    from pipecat.frames.frames import (
        BotStartedSpeakingFrame,
        UserStoppedSpeakingFrame,
        VADUserStoppedSpeakingFrame,
    )
    from pipecat.observers.base_observer import FramePushed
    from pipecat.processors.frame_processor import FrameDirection

    from voice_agent.observers import LatencyObserver

    log = TranscriptLogger("obs", log_dir=tmp_path)
    observer = LatencyObserver(log, vad_stop_secs=0.2)
    assert observer.observe_every_push is False

    def pushed(frame, t, first=True):
        return FramePushed(
            source=None,
            destination=None,
            frame=frame,
            direction=FrameDirection.DOWNSTREAM,
            timestamp=int(t * 1e9),
            first_push=first,
        )

    await observer.on_push_frame(pushed(VADUserStoppedSpeakingFrame(), 10.0))
    await observer.on_push_frame(pushed(UserStoppedSpeakingFrame(), 10.3))
    await observer.on_push_frame(pushed(BotStartedSpeakingFrame(), 11.5, first=False))  # bỏ qua
    await observer.on_push_frame(pushed(BotStartedSpeakingFrame(), 11.5))
    records = read_transcript(log.path)
    assert len(records) == 1
    assert records[0]["event"] == "latency"
    assert records[0]["latency_s"] == pytest.approx(1.2)
    assert records[0]["latency_from_speech_end_s"] == pytest.approx(1.7)
