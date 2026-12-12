# Đánh giá end-to-end

Hỏi bằng **giọng nói** toàn bộ câu trong `eval/questions.json` (cấu hình chốt trong
`ARCHITECTURE.md`). Lấy câu STT nghe được và câu bot trả lời từ `logs/transcript-*.jsonl`.

> 👀 Xem bài mẫu đã điền đầy đủ, có sơ đồ và biểu đồ: [`EVALUATION.example.md`](examples/EVALUATION.example.md)

## 1. Retrieval offline

Dán kết quả dòng cuối của `voice-agent eval`:

```text
Retrieval accuracy: 93% (25/27)
```

Bộ eval có 27 câu: 20 câu trong phạm vi (mỗi mục KB một câu, diễn đạt kiểu văn nói, không dấu,
từ đồng nghĩa) và 7 câu ngoài phạm vi (5 câu khác hẳn domain, 2 câu gần domain).

Quá trình cải thiện (đều đo bằng `voice-agent eval`, `KB_MIN_SCORE=0.2`):

| Lần | Thay đổi | Kết quả | Câu sai |
| --- | --- | --- | --- |
| 1 | KB 20 mục, eval 25 câu ban đầu | 92% (23/25) | "kiem tra trang web gia mao" → lấy nhầm mục "tin nhắn có đường link lạ"; "facebook không bị hack" → lấy nhầm mục "người thân mượn tiền qua Facebook" |
| 2 | Thêm từ khoá người dùng hay nói vào heading: "trang web … giả mạo", "Facebook, Zalo … hack" | 100% (25/25) | — |
| 3 | Thêm 2 câu ngoài phạm vi gần domain để thử độ chặt của ngưỡng | 93% (25/27) | "cách mở tài khoản ngân hàng online" (0.30) và "mất điện thoại thì khoá sim thế nào" (0.26) bị khớp nhầm |

Lần 3 cố ý giữ 2 câu sai trong eval để ghi lại giới hạn của tìm kiếm từ khoá. Không sửa bằng
cách tăng `KB_MIN_SCORE` lên 0.3, vì các câu đúng yếu nhất có điểm 0.25 ("chuyển khoản trên 10
triệu có phải quét khuôn mặt không") và 0.26 ("em lỡ chuyển khoản cho bọn lừa"), cũng sẽ bị
loại. Thay vào đó, system prompt yêu cầu LLM coi kết quả không liên quan là "không tìm thấy"
(xem `ARCHITECTURE.md` mục 3). Bảng mục 2 cho biết quy tắc này có hiệu quả khi hỏi bằng giọng không.

## 2. Kết quả bằng giọng nói

| # | Câu hỏi (nói) | STT nghe được | Bot trả lời (tóm tắt) | Đúng tài liệu? | Ghi chú |
| --- | --- | --- | --- | --- | --- |
| 1 | TODO | TODO | TODO | TODO | TODO |

Thêm dòng cho đủ bộ câu hỏi.

## 3. Tổng hợp

| Chỉ số | Giá trị |
| --- | --- |
| Trả lời đúng tài liệu (trong phạm vi) | TODO / 20 |
| Từ chối đúng (ngoài phạm vi) | TODO / 7 |
| Câu bịa thông tin | TODO |
| Lỗi STT (nghe sai làm hỏng câu trả lời) | TODO |
| Latency trung bình (s) | TODO |

## 4. Phân tích lỗi

Lỗi retrieval đã thấy offline (mục 1):

1. **Heading thiếu từ người dùng hay nói (retrieval).** Người dùng nói "trang web", "hack",
   "Facebook" nhưng heading dùng "website", "chiếm đoạt", "mạng xã hội". Đã sửa bằng cách thêm
   các từ đó vào heading.
2. **Câu gần domain bị khớp nhầm (retrieval → cần prompt chặn).** Tìm từ khoá chỉ đếm từ trùng
   ("tài khoản ngân hàng", "điện thoại"), không hiểu ý định. Chưa sửa được ở tầng retrieval;
   giảm thiểu bằng quy tắc trong prompt. Hướng sửa triệt để: bài nâng cao A (embedding).

Lỗi khi hỏi bằng giọng nói: TODO
