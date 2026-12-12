# Báo cáo nộp bài

## Người nộp

- Họ tên và MSSV (hoặc tên nhóm): Phan Sỹ Hùng — 2A202603420
- Lớp (L3A / L3B): L3A
- Domain đã chọn: Phòng chống lừa đảo qua điện thoại và mạng (Trợ lý An Toàn)

## Video demo

Dài 1–2 phút, có đủ: một câu trả lời đúng, một câu ngoài phạm vi bị từ chối, một lần ngắt lời bot.
Đặt quyền *Bất kỳ ai có đường liên kết đều xem được*.

Link video: <https://drive.google.com/file/d/10BdwYll0__pel3dwQNp9SZtzdo-3Cavb/view?usp=sharing>

## Bài nâng cao đã làm

**C. Đo latency tự động.** `LatencyObserver` (`src/voice_agent/observers.py`) ghi mỗi lượt vào
transcript; `voice-agent latency` in mean / p50 / p90. Logic tính toán thuần Python ở
`src/voice_agent/latency.py`, test ở `tests/test_latency.py`.

## Khai báo sử dụng AI

| Công cụ | Dùng cho phần nào |
| --- | --- |
| Claude Code (Claude Opus 5.5) | Soạn `knowledge/faq.md` và `eval/questions.json`; viết code và test bài nâng cao C (`latency.py`, `observers.py`, lệnh `voice-agent latency`); thêm quy tắc chặn kết quả không liên quan vào system prompt; soạn phần mô tả trong `ARCHITECTURE.md` và `docs/EVALUATION.md` |

Số liệu latency, transcript và kết quả đánh giá bằng giọng nói do người nộp tự đo, không do AI tạo.
