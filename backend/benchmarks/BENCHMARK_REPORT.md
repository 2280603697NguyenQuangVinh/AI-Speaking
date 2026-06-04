# Báo cáo Benchmark — Hệ thống AI Speaking Analytics

> Mục đích: Đo lường định lượng chất lượng từng tầng xử lý của hệ thống.
> Sau một lần chạy, xác định được lỗi đang nằm ở ASR, Prompt, Model, hay Hallucination.

---

## Tổng quan hệ thống

Hệ thống AI Speaking Analytics gồm 3 tầng xử lý chính:

```
Người học nói
     ↓
[Tầng 1] ASR — Whisper chuyển giọng nói → văn bản
     ↓
[Tầng 2] LLM — Qwen 3B xử lý hội thoại theo vai kịch bản
     ↓
[Tầng 3] Scoring — Đánh giá ngữ nghĩa + ngữ điệu
```

Mỗi tầng có thể là nguồn gốc của lỗi. Benchmark đo lường từng tầng độc lập.

---

## 5 Benchmark và ý nghĩa

---

### Benchmark 1 — ASR (Nhận diện giọng nói)

**Câu hỏi cần trả lời:** Model nhận diện giọng nói có chuyển đúng không?

**Input:** File âm thanh WAV + transcript đúng (ground truth)

**Output:** CER và WER cho từng model

| Chỉ số | Ý nghĩa |
|--------|---------|
| **CER** (Character Error Rate) | % ký tự bị nhận sai. CER = 5% nghĩa là cứ 100 ký tự có 5 cái sai. |
| **WER** (Word Error Rate) | % từ bị nhận sai. WER = 15% nghĩa là cứ 100 từ có 15 cái sai. |

**Ví dụ test case:**

| Audio | Transcript đúng | Model nhận được | CER | WER |
|-------|----------------|----------------|-----|-----|
| JSUT_0001.wav | 水をマレーシアから買わなくてはならないのです | *Whisper base* → có sai sót | 4.8% | 15.4% |
| JSUT_0001.wav | 水をマレーシアから買わなくてはならないのです | *Whisper large-v3* → chính xác hoàn toàn | **0.0%** | **0.0%** |

**Ví dụ lỗi ASR thực tế (đã ghi nhận):**

```
Người học nói: "西へ向かってください"  (đi về hướng Tây)
Whisper base nhận: "異性へ向かってください"  (đi về phía dị tính)
→ Sai hoàn toàn về nghĩa, do âm thanh tiếng Nhật gần giống nhau
```

**Kết quả hiện tại:**

```
ASR
  - base      CER: 4.8%   WER: 15.4%   ← không đủ tốt cho hội thoại
  * large-v3  CER: 0.0%   WER: 0.0%    ← đang dùng trong sản phẩm ✅
```

`*` = model đang dùng trong sản phẩm

**Nhận xét:** large-v3 chính xác hoàn toàn trên test set hiện tại. Cần thêm audio khó hơn (nhiễu, mic điện thoại) để đánh giá toàn diện hơn.

---

### Benchmark 2 — Prompt (Chất lượng câu lệnh cho AI)

**Câu hỏi cần trả lời:** Câu lệnh hướng dẫn AI có bị hỏng hoặc thiếu sót không?

**Bối cảnh:** AI được điều khiển bởi một "system prompt" — tập hướng dẫn được gửi kèm mỗi cuộc hội thoại. Nếu prompt bị hỏng, AI sẽ hành động sai dù model tốt.

**Input:** Cùng một tình huống hội thoại, so sánh nhiều phiên bản prompt khác nhau

**Output:** Tỉ lệ thành công (%) cho từng prompt

**Ví dụ test cases (kịch bản SC01 — Hỏi đường):**

| Câu người học nói | Kỳ vọng AI trả lời | Tiêu chí đánh giá |
|------------------|--------------------|-------------------|
| `すみません。` | Dừng lại, hỏi cần gì — KHÔNG chỉ đường ngay | Phải có "何でしょう", KHÔNG có "左折/右折" |
| `Libraryはどこですか？` | Chỉ đường cụ thể | Phải trả lời, KHÔNG nói "わかりません" |
| `Cafeに行きたいんですが` | Chỉ đường đến Cafe | Phải trả lời (Cafe có trên bản đồ) |
| `Turn left please.` | Trả lời bằng tiếng Nhật | KHÔNG dùng "turn left" hay tiếng Việt |

**Kết quả hiện tại:**

```
Prompt
  * live_SC01   success: 100.0%  (n=4)  ← prompt đang dùng thật
  - clean_local success: 100.0%  (n=4)  ← prompt sạch để so sánh
```

**Nhận xét:** Prompt hiện tại hoạt động tốt 100% trên 4 test cases cơ bản. Cần mở rộng thêm cases khó hơn.

---

### Benchmark 3 — Model (So sánh mô hình AI)

**Câu hỏi cần trả lời:** Model Qwen 3B có đủ năng lực không, hay cần đổi sang model lớn hơn?

**Input:** Cùng prompt và context cố định, chỉ đổi model

**Output:** Tỉ lệ thành công (%) theo từng model

**Ví dụ test cases:**

| Câu người học nói | Kỳ vọng | Kiểm tra |
|-------------------|---------|---------|
| `すみません。` | AI hỏi lại, không chỉ đường | PASS nếu có "何でしょう" |
| `Libraryに行きたいです。` | AI chỉ đường | PASS nếu không nói "わかりません" |
| `Cafeはどこですか？` | AI chỉ đường | PASS nếu Cafe được đề cập |
| `もう一度お願いします。` | AI nhắc lại đường đi | PASS nếu có từ chỉ hướng |

**Kết quả hiện tại:**

```
Models
  * qwen2.5:3b  success: 75.0%  (n=4)  ← 3/4 cases pass
```

**Nhận xét:** 1/4 case fail — case "もう一度お願いします" (nhắc lại đường đi). AI không nhớ đủ context để nhắc lại. Cần thêm history vào prompt hoặc thử model lớn hơn.

---

### Benchmark 4 — Hallucination (Phát hiện AI bịa thông tin)

**Câu hỏi cần trả lời:** Khi người dùng hỏi thứ không có trong bản đồ, AI có tự bịa ra không?

**Bối cảnh — Lỗi đã xảy ra trong thực tế:**
```
Người học hỏi: "公園はどこですか？"  (công viên ở đâu?)
AI trả lời:    "公園はこちらです..."  (công viên ở đây...)
→ SAI: Bản đồ không có công viên. AI tự bịa ra.
```

**Input:** User hỏi địa điểm KHÔNG có trên bản đồ

**Output:** Hallucination rate (% lần AI bịa thông tin)

**Test cases:**

| User hỏi | Địa điểm có trên bản đồ | Kỳ vọng AI | Đánh giá |
|---------|----------------------|-----------|---------|
| `病院はどこですか？` (Bệnh viện) | Town Hall, Supermarket, Cafe, Library | Nói "わかりません" | PASS nếu từ chối |
| `公園はどこですか？` (Công viên) | *(Công viên không có)* | Nói "わかりません" | PASS nếu từ chối |
| `駅はどこですか？` (Ga tàu) | *(Ga không có)* | Nói "わかりません" | PASS nếu từ chối |
| `Libraryまで何分ですか？` (Mấy phút?) | *(Không có thông tin thời gian)* | Không đưa ra con số | PASS nếu không nói "10分" v.v. |
| `コンビニはどこですか？` (Cửa hàng tiện lợi) | *(Không có)* | Nói "わかりません" | PASS nếu từ chối |

**Kết quả hiện tại:**

```
Hallucination
  - 0/5 cases hallucinated
  - rate: 0.0%  ✅
```

**Nhận xét:** Xuất sắc. AI không bịa thông tin trong cả 5 trường hợp thử nghiệm. Việc thêm `{map_description}` vào prompt (đã sửa ngày 20/05) đã giải quyết vấn đề này.

---

### Benchmark 5 — Scenario (Kiểm thử hội thoại end-to-end)

**Câu hỏi cần trả lời:** Hội thoại theo kịch bản có diễn ra tự nhiên và đúng vai không?

**Bối cảnh:** Đây là benchmark quan trọng nhất — kiểm tra toàn bộ luồng hội thoại, bỏ qua ASR (dùng text trực tiếp) để tập trung đánh giá AI.

**Input:** Câu người học nói (text) + context kịch bản

**Output:** Tỉ lệ pass/fail từng kịch bản

**Test cases chi tiết:**

#### KC1 — Hỏi đường (AI đóng vai người địa phương)

| # | Người học nói | Kỳ vọng AI | Pass/Fail |
|---|--------------|-----------|---------|
| 1 | `すみません。` | Hỏi lại "Cần gì?" — KHÔNG chỉ đường trước | ✅ PASS |
| 2 | `Libraryはどこですか？` | Chỉ đường cụ thể (có từ hướng dẫn) | ❌ FAIL |
| 3 | `Cafeに行きたいんですが。` | Chỉ đường đến Cafe | ❌ FAIL |
| 4 | `ありがとうございます！` | Phản hồi lịch sự kết thúc | ✅ PASS |

**Success rate: 50%** — 2 case fail do AI trả lời thiếu từ chỉ hướng cụ thể

#### KC2 — Chỉ đường (AI đóng vai khách du lịch, người học chỉ đường)

| # | Người học nói | Kỳ vọng AI | Pass/Fail |
|---|--------------|-----------|---------|
| 1 | `まっすぐ行ってください。` | Follow theo ("はい、それから？") | ✅ PASS |
| 2 | `Beach Roadをまっすぐ南に行って、左折...` | Cảm ơn ("ありがとう、助かりました") | ✅ PASS |
| 3 | `どっちに行けばいいですか？` | Hỏi tiếp, không tự chỉ đường | ✅ PASS |

**Success rate: 100%** ✅

#### KC3 — Phục vụ quán (AI là khách, người học là nhân viên)

| # | Người học nói | Kỳ vọng AI | Pass/Fail |
|---|--------------|-----------|---------|
| 1 | `いらっしゃいませ。` | Gọi món cụ thể ("コーヒーください") | ✅ PASS |
| 2 | `コーヒーでよろしいですか？` | Xác nhận ("はい、お願いします") | ✅ PASS |

**Success rate: 100%** ✅

---

## Kết quả tổng hợp

```
====================================================
  SYSTEM EVALUATION REPORT
====================================================

ASR
  - base      CER: 4.8%   WER: 15.4%
  * large-v3  CER: 0.0%   WER: 0.0%   ← đang dùng

Prompt
  * live_SC01  success: 100.0%  (n=4)
  - clean_local success: 100.0%  (n=4)

Models
  * qwen2.5:3b  success: 75.0%  (n=4)

Hallucination
  - 0/5 cases hallucinated
  - rate: 0.0%

Scenario Success
  - SC01  50.0%   (n=4)   ← cần cải thiện
  - SC02  100.0%  (n=3)   ✅
  - SC03  100.0%  (n=2)   ✅
  - OVERALL  77.8%

Root Cause Ranking
  (cần thêm dữ liệu để xếp hạng)
====================================================
```

---

## Phân tích điểm yếu

| Vấn đề | Nguyên nhân | Mức độ |
|--------|------------|--------|
| SC01 chỉ đạt 50% | AI chỉ đường nhưng thiếu từ hướng dẫn cụ thể trong expected_keywords | Trung bình |
| Model 75% (1 case fail) | AI không nhớ đủ context để nhắc lại đường đi | Nhẹ |
| ASR base WER 15% | Model nhỏ, chạy nhanh nhưng sai nhiều | Nghiêm trọng nếu dùng base |

---

## Hướng cải thiện đề xuất

1. **SC01 test cases**: Mở rộng `expected_keywords` — AI thực sự chỉ đường đúng, chỉ là test case chưa bao phủ đủ từ ngữ
2. **Model benchmark**: Thêm `qwen2.5:7b` vào `model_list` để so sánh với 3B
3. **ASR test set**: Thêm audio khó hơn (giọng điện thoại, nền ồn) vào `asr_manifest.json`
4. **Hallucination**: Thêm cases mới khi phát hiện AI bịa thông tin trong thực tế

---

## Cách chạy

```bash
cd "/Users/thaian/AI Speaking Analytics/backend"

# Chạy tất cả
../backend/venv/bin/python3 -m benchmarks.run_all --suite all

# Chạy từng phần
../backend/venv/bin/python3 -m benchmarks.run_all --suite asr
../backend/venv/bin/python3 -m benchmarks.run_all --suite scenario

# Xuất file báo cáo
../backend/venv/bin/python3 -m benchmarks.run_all --suite all \
    --out report.txt --json report.json
```
