# Voice Agent Architecture Record

Team cập nhật tài liệu này cùng source. Ghi quyết định kiểm chứng được (số liệu, file, lệnh),
không ghi API key. `voice-agent submission-check` fail nếu còn chữ `TODO`.

> 👀 Xem bài mẫu đã điền đầy đủ, có sơ đồ và biểu đồ: [`ARCHITECTURE.example.md`](docs/examples/ARCHITECTURE.example.md)

## 1. System overview

Âm thanh từ micro trình duyệt đi qua WebRTC (`SmallWebRTCTransport` của Pipecat runner) vào
pipeline. Silero VAD xác định khi nào người dùng ngừng nói; đoạn âm thanh của lượt đó được STT
chuyển thành chữ; user aggregator gom thành tin nhắn và gửi LLM. LLM gọi tool
`search_knowledge` (tìm từ khoá có IDF trên `knowledge/faq.md`), trả lời ngắn, TTS đọc thành
giọng nói và phát lại qua WebRTC. Assistant aggregator lưu lịch sử hội thoại.

Hai luồng ghi log:

- `on_user_turn_stopped` / `on_assistant_turn_stopped` ghi lời người dùng và lời bot vào
  `logs/transcript-<session>.jsonl` (có cờ `interrupted` khi bot bị ngắt lời).
- `LatencyObserver` (bài nâng cao C, `src/voice_agent/observers.py`) ghi mỗi lượt một dòng
  `role=metrics, event=latency` vào cùng file. `voice-agent latency` in mean / p50 / p90.

```text
Mic ─► WebRTC ─► VAD ─► STT ─► user agg ─► LLM ◄──► search_knowledge (knowledge/faq.md)
                                            │
Loa ◄── WebRTC ◄─────────────────── TTS ◄───┘
                   │
                   └─► assistant agg ─► transcript JSONL ◄── LatencyObserver (latency/lượt)
```

**Domain:** phòng chống lừa đảo qua điện thoại và mạng (cuộc gọi giả danh công an, ngân hàng,
nhà mạng, điện lực; lừa đảo việc làm, đầu tư, deepfake; cách xử lý khi đã bị lừa).

**Người dùng mục tiêu:** người dân, sinh viên, người lớn tuổi vừa nhận cuộc gọi hoặc tin nhắn
đáng ngờ, cần câu trả lời nhanh bằng giọng nói: "đây có phải lừa đảo không, giờ làm gì?".

**Phạm vi trả lời:** 20 mục trong `knowledge/faq.md` (nhận biết thủ đoạn, xử lý khi lỡ chuyển
tiền / lộ OTP, nơi báo cáo, bảo vệ tài khoản). Ngoài phạm vi: tư vấn tài chính, thủ tục ngân hàng
thông thường, tin tức, mọi câu hỏi không có trong tài liệu → từ chối.

## 2. Thành phần và cấu hình chốt

| Thành phần | Provider / model | Tham số chính | Lý do chọn |
| --- | --- | --- | --- |
| STT | Deepgram `nova-3` (streaming) | `STT_PROVIDER=deepgram`, `AGENT_LANGUAGE=vi` | Chỉ có key OpenRouter (không có key OpenAI) nên không dùng được STT OpenAI. Đo thật: TTFB ~0.5 s; thử 3 câu eval đọc bằng TTS thì nhận đúng 100% cả nova-3 lẫn nova-2, nhưng với micro thật hay nhầm âm tiết gần nhau (hỏi/khỏi, lừa đảo/nợ đào) |
| LLM | `openai/gpt-4.1-mini` qua OpenRouter | `LLM_BASE_URL=https://openrouter.ai/api/v1`, `LLM_TEMPERATURE=0.3`, `LLM_MAX_TOKENS=300` | OpenRouter liệt kê model này có hỗ trợ `tools` (cần cho `search_knowledge`); temperature thấp để bám tài liệu. Đo thật: TTFB 1.0–1.8 s mỗi lần gọi |
| TTS | Cartesia `sonic-3.6` (mặc định của Pipecat, `TTS_MODEL` để trống) | `TTS_PROVIDER=cartesia`, `TTS_VOICE=311de63c-…` (giọng "Hai", ngôn ngữ `vi`) | Có giọng tiếng Việt; `sonic-2` không hỗ trợ `vi` (API trả 400). Đo thật: TTFB ~0.18 s |
| VAD / turn-taking | Silero VAD + smart-turn của Pipecat | `VAD_STOP_SECS=0.2`, `VAD_CONFIDENCE=0.85`, `ALLOW_INTERRUPTIONS=true` | 0.2 là mặc định Pipecat khuyến nghị (0.6 chậm hơn, mục 4); confidence 0.85 loại tạp âm ngắt nhầm bot (5 → 0 lần, mục 4); bật barge-in vì người dùng hoảng hốt hay nói chen |
| Knowledge base | 20 mục, tổng hợp từ khuyến cáo công khai của Bộ Công an, Cục An toàn thông tin, Ngân hàng Nhà nước | `KB_TOP_K=3`, `KB_MIN_SCORE=0.2` | Top 3 để LLM tự chọn mục đúng khi có mục gần nghĩa; ngưỡng 0.2 xem mục 3 |

Cấu hình chốt sau tuning ghi ở mục 4. Đổi cấu hình thì cập nhật cả bảng này.

## 3. Grounding và an toàn

- **System prompt** (`src/voice_agent/prompts.py`): mọi câu hỏi kiến thức PHẢI gọi
  `search_knowledge` trước và chỉ dùng kết quả tool; tối đa 3 câu ngắn, không markdown/emoji vì
  câu trả lời được đọc thành tiếng; câu chào/cảm ơn thì không cần gọi tool; câu mơ hồ thì hỏi lại.
- **`found=false`**: tool trả `results=[]`, LLM không có dữ liệu để bịa và phải nói đúng câu
  "Xin lỗi, mình chưa có thông tin này trong tài liệu." rồi gợi ý chủ đề khác.
- **Kết quả sai mục (false positive):** tìm từ khoá có thể trả `found=true` cho câu gần domain, ví
  dụ "cách mở tài khoản ngân hàng online" khớp mục "cho thuê tài khoản ngân hàng" (điểm 0.30).
  Không tăng được `KB_MIN_SCORE` lên 0.3 vì sẽ làm mất câu đúng có điểm 0.25–0.26 (xem
  `docs/EVALUATION.md`). Vì vậy prompt có thêm quy tắc: found=true nhưng không mục nào thực sự
  trả lời câu hỏi thì cũng coi như không tìm thấy (có test `test_system_prompt_rejects_irrelevant_hits`).
- **Persona** chỉ chứa giọng điệu (bình tĩnh, nêu việc cần làm trước), không chứa kiến thức.
- **Log:** transcript chỉ ghi text và số đo latency, không ghi audio, không ghi API key
  (`.env` nằm trong `.gitignore`, `tests/test_release_safety.py` quét secret). Người dùng có thể
  đọc số điện thoại, số tài khoản khi kể lại vụ lừa đảo: trước khi trích transcript vào
  `docs/EVALUATION.md` phải xoá các thông tin này. `logs/*` không được commit.

## 4. Thí nghiệm tuning

Đo latency = từ lúc ngừng nói đến lúc nghe tiếng đầu tiên của bot. Số đo lấy tự động bằng
`LatencyObserver`: sau mỗi cấu hình chạy `voice-agent latency logs/transcript-<session>.jsonl`
và lấy dòng "Ngừng nói → bot cất tiếng". Mỗi cấu hình hỏi bằng giọng cùng bộ câu: 4 câu trong
phạm vi (công an gọi bắt chuyển tiền, ngân hàng có hỏi OTP không, lỡ chuyển khoản cho kẻ lừa
đảo, chuyển trên 10 triệu có quét mặt không) và 1 câu ngoài phạm vi (giá vàng hôm nay). Đo bằng
tai nghe có mic, phòng yên tĩnh. "Bị cắt lời" = câu của người dùng bị chốt lượt giữa chừng
(transcript tách một câu thành hai lượt user).

Phiên đầu (2 phiên, 11:4x) bị bỏ vì micro thu tạp âm và người nói chuyện bên cạnh: VAD kích hoạt
liên tục, nhiều lượt rỗng phải chờ timeout 5 s của Pipecat (`user_turn_stop_timeout`), latency
đo được 6–7 s không phản ánh pipeline.

| # | Thay đổi so với baseline | Latency TB (s) | Số lần bị cắt lời | Đúng / tổng | Nhận xét |
| --- | --- | ---: | ---: | ---: | --- |
| 0 | Baseline: tham số như `.env.example` (VAD 0.2 / 0.7, `gpt-4.1-mini`, max 300 token), provider như mục 2. Phiên `130af37b` + `15be34c1` | 3.72 (p50 3.65, p90 6.61); bỏ lượt lỗi: 3.14 | 1 | 4 / 5 | Hỏi 4/5 câu (chưa hỏi câu 10 triệu); câu OTP hỏi 2 lần. Lượt gọi tool mất 3.7–4.0 s (2 lần gọi LLM), lượt không gọi tool ~2.1 s. Câu OTP bị STT nghe thành "khỏi mã OTP" → bot thêm ý không có trong tài liệu (sai). "Lỡ chuyển khoản…" bị tách thành 2 lượt. 1 lần tạp âm ngắt bot sau chữ "Xin" → lượt rỗng chờ timeout 5 s (6.61 s) |
| 1 | `VAD_STOP_SECS=0.6` (bớt tách câu khi ngập ngừng). Phiên `f26f5928` | 5.42 (p50 5.19, p90 7.27); bỏ 5 lượt rỗng: 4.34 | 0 | 5 / 5 (sau khi hỏi lại) | Không còn câu bị tách. Nhưng chậm hơn baseline: khoảng từ VAD dừng đến chốt lượt tăng từ 0.34–0.51 s lên ~0.7 s, và 3 lượt chờ ~3.6 s (smart-turn đoán câu chưa xong nên chờ đến ngưỡng im lặng 3 s của nó). 5 lần bot vừa nói vài chữ đã bị ngắt bởi lượt rỗng (không có chữ) → chờ timeout 5 s rồi hỏi lại "bạn nói lại được không"; Q1, Q2, Q3 phải hỏi 2–3 lần. STT vẫn nghe sai ("xương câu hỏi", "chìa khóa", "pháo TP"). Pipeline (chốt lượt → bot nói) 2.14 s, gần baseline (2.50 s). Không chọn |
| 2 | `VAD_CONFIDENCE=0.85` (bớt tạp âm ngắt lời bot). Phiên `5cad93bc` | 3.34 (p50 3.36, p90 4.61) | 1 | 5 / 5 | Cả 5 câu đúng ngay lần hỏi đầu, 0 lượt rỗng, 0 lần bot bị ngắt nhầm (cấu hình 1: 5 lần). STT nghe đúng 4/5 câu ("mang OTP" vẫn tìm đúng mục, điểm 0.77). "Em … chuyển khoản…" bị tách sau chữ "Em" nhưng bot chờ đủ rồi mới trả lời (lượt đó chờ 3.19 s). Câu 3 và câu giá vàng không gọi tool: LLM dùng kết quả tool cũ trong hội thoại / tự từ chối — kết quả đúng nhưng trái quy tắc 3 của prompt. Tốt nhất đến lúc này |
| 3 | Cấu hình 2 + `LLM_MODEL=openai/gpt-4.1-nano` (LLM chiếm phần lớn latency). Phiên `50e3f051` | 2.36 (p50 2.01, p90 4.50) | 8 | 4 / 5 | Nhanh nhất: pipeline 1.79 s (cấu hình 2: 2.40 s), nhiều lần gọi LLM chỉ 0.1–0.5 s. Nhưng chỉ gọi `search_knowledge` 2 lần cho 5 câu (vi phạm quy tắc 3). Câu "trên mười triệu có phải quét khuôn mặt" trả lời SAI ("liên hệ ngân hàng và công an", không gọi tool), hỏi lại thì bot bị ngắt. Câu OTP trả lời đúng ý nhưng không tra tài liệu. 8 lần câu bị tách thành nhiều lượt (cùng tham số VAD với cấu hình 2, nên khả năng do cách nói lần này ngắt quãng hơn, không phải do model) |

Kết luận cấu hình chốt và trade-off: chọn **cấu hình 2** (`VAD_STOP_SECS=0.2`,
`VAD_CONFIDENCE=0.85`, `openai/gpt-4.1-mini`).

- `VAD_CONFIDENCE=0.85` là thay đổi đáng giá nhất: lỗi bot bị ngắt nhầm bởi tạp âm (kèm timeout
  5 s) giảm từ 5 lần (cấu hình 1) xuống 0, và đây là nguyên nhân chính của latency cao.
- `VAD_STOP_SECS=0.6` không đáng: hết tách câu ở phiên đó nhưng mỗi lượt chậm thêm ~0.3 s và
  smart-turn hay chờ thêm 3 s. Câu bị tách ở cấu hình 2 vẫn được bot chờ đủ trước khi trả lời.
- `gpt-4.1-nano` nhanh hơn ~1 s mỗi lượt nhưng bỏ qua tool và trả lời sai một câu. Với trợ lý
  chống lừa đảo, một câu sai (vd sai quy định chuyển tiền) nguy hiểm hơn chờ thêm 1 s, nên giữ
  `gpt-4.1-mini`.
- Phần còn lại của latency (~2.4 s từ lúc chốt lượt) chủ yếu là LLM gọi hai lần mỗi lượt có tool
  (chọn tool rồi trả lời, mỗi lần ~1–1.8 s qua OpenRouter). STT ~0.5 s, TTS ~0.18 s.
- Giới hạn của số đo: mỗi cấu hình chỉ đo một phiên, 5 câu, một người nói, nên chênh lệch nhỏ
  (dưới ~0.5 s) có thể chỉ là dao động.

## 5. Failure policy

| Tình huống | Hành vi mong muốn | Đã kiểm tra? |
| --- | --- | --- |
| Câu hỏi ngoài tài liệu | Từ chối lịch sự, gợi ý chủ đề khác | Retrieval offline: 5/5 câu ngoài phạm vi rõ ràng ra `found=false`; 2 câu gần domain bị khớp nhầm, prompt chặn (mục 3). Bằng giọng: có, "giá vàng hôm nay" bị từ chối đúng ở cả 4 phiên tuning |
| STT nghe sai / câu mơ hồ | Hỏi lại một câu ngắn | Có, kết quả lẫn lộn: "Gói sơ công án…" → bot hỏi lại đúng (phiên `fc8c7d85`); nhưng "có khỏi mã OTP" → bot đoán ý và thêm thông tin không có trong tài liệu (phiên `130af37b`, xem `docs/EVALUATION.md`) |
| Người dùng ngắt lời | `ALLOW_INTERRUPTIONS=true`: bot dừng phát ngay, nghe câu mới; transcript ghi `interrupted=true` cho lượt bị cắt | Có: các lượt bot bị cắt đều có `interrupted=true` và bot dừng ngay. Rủi ro đã thấy: tạp âm cũng làm bot dừng (đã giảm bằng `VAD_CONFIDENCE=0.85`) |
| Provider lỗi 401/429/timeout | Trước khi chạy: `voice-agent check --online` báo key sai (401/403) hoặc hết quota (429). Trong phiên: Pipecat ghi lỗi ra log, lượt đó không có tiếng trả lời; người dùng hỏi lại hoặc khởi động lại sau khi sửa `.env` | Có với 401: key OpenRouter đặt cho OpenAI bị `check --online` báo "key bị từ chối (HTTP 401)". Chưa thử 429/timeout giữa phiên |
| Người dùng im lặng lâu | Hiện tại bot chờ, không tự nói (chưa làm bài nâng cao D) | Chưa kiểm tra riêng |

## 6. Reproducibility

- Python 3.12.10 (CI dùng 3.12), `pipecat-ai` 1.18.0, cài bằng `python -m pip install -e ".[dev]"`.
- Model: STT Deepgram `nova-3`, LLM `openai/gpt-4.1-mini` qua OpenRouter, TTS Cartesia `sonic-3.6`
  (giọng "Hai", `vi`). Cần 3 key: OpenRouter (đặt vào `OPENAI_API_KEY`), Deepgram, Cartesia.
- Lệnh: `voice-agent check --online` → `voice-agent run` → mở <http://localhost:7860/client>;
  offline: `voice-agent eval`, `voice-agent latency`.
- Máy đo: Windows 11, trình duyệt Chrome/Edge, tai nghe có mic. Mạng khi đo latency: Wi-Fi.
  OpenRouter, Deepgram và Cartesia đều là dịch vụ ở nước ngoài, nên thời gian mạng nằm trong số đo.
  (loại kết nối, vị trí).
- Lưu ý Windows: Smart App Control chặn DLL chưa ký `pipecat_resampler\_resampler.pyd` (Code
  Integrity log), nên `voice-agent run` lỗi ngay khi import Pipecat. Máy đo đã tắt Smart App
  Control. Nếu chỉ bị chặn file `.exe` trong `.venv`, chạy `python -m voice_agent.cli <lệnh>`.
