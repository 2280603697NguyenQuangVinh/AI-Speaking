# API Contracts — AI Speaking Analytics Backend

> Cập nhật: 2026-05-16 | Dựa trên code thực tế (WS0–WS7 hoàn chỉnh)
> Base URL: `http://localhost:8000`
> Auth: `Authorization: Bearer <access_token>` (trừ `/auth/*`)

**Trạng thái ký hiệu:**
- ✅ Hoạt động đầy đủ
- ⚠️ Partial / stub response
- 🔄 Cần thêm data thật để cải thiện (model hiện tại 72.7%)

---

## 1. Authentication

### `POST /auth/register` ✅

Đăng ký tài khoản mới.

**Request** (`application/json`):
```json
{
  "email": "user@example.com",
  "password": "secret123",
  "displayName": "Thái An",
  "jlptLevel": "N5"
}
```

**Response** `201`:
```json
{
  "user": {
    "id": "uuid",
    "email": "user@example.com",
    "displayName": "Thái An",
    "avatarUrl": null,
    "jlptLevel": "N5"
  }
}
```

**Errors**: `400 USER_ALREADY_EXISTS`

---

### `POST /auth/login` ✅

Đăng nhập, nhận access token.

**Request**:
```json
{ "email": "user@example.com", "password": "secret123" }
```

**Response** `200`:
```json
{
  "user": {
    "id": "uuid",
    "email": "user@example.com",
    "displayName": "Thái An",
    "avatarUrl": null,
    "jlptLevel": "N5"
  },
  "accessToken": "eyJhbGci..."
}
```

**Errors**: `401 INVALID_CREDENTIALS`

---

### `GET /auth/me` ✅

Lấy thông tin user hiện tại.

**Response** `200`:
```json
{
  "id": "uuid",
  "email": "user@example.com",
  "displayName": "Thái An",
  "avatarUrl": null,
  "jlptLevel": "N5",
  "createdAt": "2026-05-16T10:00:00+00:00"
}
```

---

### `POST /auth/logout` ✅

**Response** `204` (no body). Token invalidation phía client.

---

## 2. Word Practice — Luyện nói từ đơn

Base prefix: `/api/v1/word-practice`

### Luồng đầy đủ

```
POST /upload → poll GET /{audio_id}/status đến FEEDBACK_COMPLETE
→ GET /{audio_id}/result → (optional) POST /{audio_id}/feedback
```

---

### `POST /api/v1/word-practice/upload` ✅

Upload audio từ đơn để phân tích pitch.

**Request** (`multipart/form-data`):
| Field | Type | Bắt buộc | Mô tả |
|-------|------|----------|-------|
| `audio_file` | file | ✅ | WAV/MP3/M4A |
| `word` | string | ✅ | Từ tiếng Nhật (VD: `水`) |
| `reading` | string | ✅ | Cách đọc (VD: `みず`) |

**Response** `202`:
```json
{ "audio_id": "uuid", "status": "queued" }
```

**Lưu ý**: Pipeline xử lý bất đồng bộ qua Redis queue. Poll `/status` để biết khi nào xong.

---

### `GET /api/v1/word-practice/{audio_id}/status` ✅

**Response** `200`:
```json
{ "status": "PENDING" }
```

Các giá trị `status`:
- `PENDING` — chờ ASR
- `PROCESSING` — đang chạy pipeline
- `PITCH_COMPLETE` — phân tích pitch xong
- `SCORING_COMPLETE` — chấm điểm xong
- `FEEDBACK_COMPLETE` — hoàn chỉnh, ready to fetch result
- `FAILED` — lỗi

---

### `GET /api/v1/word-practice/{audio_id}/result` ✅

Lấy kết quả phân tích đầy đủ. Chỉ gọi khi `status = FEEDBACK_COMPLETE`.

**Response** `200`:
```json
{
  "word": "水",
  "reading": "みず",
  "score": 65.25,
  "audio": {
    "user_url": "http://localhost:9000/audio-recordings/...?X-Amz-Expires=3600",
    "reference_url": "http://localhost:9000/audio-recordings/reference/水.wav?..."
  },
  "waveform": {
    "user": [0.01, 0.03, 0.08, "...up to 500 points"],
    "reference": []
  },
  "pitch_contour": {
    "user": [
      { "time_ms": 0.0, "f0_hz": null, "hl_label": "L" },
      { "time_ms": 23.2, "f0_hz": 142.5, "hl_label": "L" },
      { "time_ms": 46.4, "f0_hz": 198.3, "hl_label": "H" }
    ],
    "reference": []
  },
  "mora_breakdown": [
    {
      "mora": "み",
      "index": 0,
      "expected_hl": "L",
      "detected_hl": "L",
      "is_correct": true,
      "is_uncertain": false
    },
    {
      "mora": "ず",
      "index": 1,
      "expected_hl": "H",
      "detected_hl": "H",
      "is_correct": true,
      "is_uncertain": false
    }
  ],
  "feedback": {
    "main_error": "Không có lỗi rõ ràng.",
    "correction_tip": "Giữ nguyên phong cách phát âm hiện tại.",
    "example": "水 (みず): L-H",
    "encouragement": "Tiếp tục luyện tập!"
  },
  "skip_reason": null
}
```

**`skip_reason` values**: `null` | `"audio_too_short"` | `"word_not_in_lexicon"` | `"too_noisy"`

**Errors**: `404 AUDIO_NOT_FOUND`, `409 NOT_READY`

---

### `POST /api/v1/word-practice/{audio_id}/feedback` ✅

User xác nhận kết quả phân tích (dùng để cải thiện training data).

**Request**:
```json
{ "is_correct": true, "note": null }
```

**Response** `200`:
```json
{ "status": "updated", "audio_id": "uuid" }
```

`status` có thể là `"updated"` hoặc `"no_pool_record"` (nếu audio không đạt quality filter).

---

## 3. Sentence Practice — Luyện nói câu đơn

Base prefix: `/api/v1/sentence-practice`

> 🔄 Model accuracy: 72.7% (141 training samples). Sẽ cải thiện tự động khi có thêm data qua continual learning.

### Luồng đầy đủ

```
POST /upload → GET /{audio_id}/status → GET /{audio_id}/result
```

Khác Word Practice: phân tích chạy **inline** (không qua worker queue). Status sẽ là `COMPLETED` hoặc `FAILED` ngay sau khi upload xong.

---

### `POST /api/v1/sentence-practice/upload` 🔄

**Request** (`multipart/form-data`):
| Field | Type | Bắt buộc | Mô tả |
|-------|------|----------|-------|
| `audio_file` | file | ✅ | WAV |
| `transcript` | string | ✅ | Câu tiếng Nhật người dùng đọc |

**Response** `202`:
```json
{ "audio_id": "uuid", "status": "queued" }
```

> **503** nếu `sentence_bilstm_v1.pt` không tồn tại.

---

### `GET /api/v1/sentence-practice/{audio_id}/status` 🔄

**Response** `200`: `{ "status": "COMPLETED" }` hoặc `{ "status": "FAILED" }`

---

### `GET /api/v1/sentence-practice/{audio_id}/result` 🔄

**Response** `200`:
```json
{
  "sentence": "水が飲みたいです",
  "sentence_score": 60.0,
  "intonation_type": "statement",
  "audio": {
    "user_url": "http://localhost:9000/audio-recordings/...?X-Amz-Expires=3600",
    "reference_url": null
  },
  "pitch_contour": [
    { "time_ms": 0.0, "f0_hz": null, "hl_label": "L" },
    { "time_ms": 23.2, "f0_hz": 142.5, "hl_label": "L" }
  ],
  "tokens": [
    {
      "surface": "水",
      "reading": "ミズ",
      "is_particle": false,
      "pitch_score": 70.0,
      "detected_accent_type": "heiban",
      "expected_accent_type": "heiban",
      "is_error": false,
      "context_effect": "mid",
      "feedback_vi": "'水' OK."
    },
    {
      "surface": "が",
      "reading": "ガ",
      "is_particle": true,
      "pitch_score": 40.0,
      "detected_accent_type": "atamadaka",
      "expected_accent_type": "heiban",
      "is_error": true,
      "context_effect": "low",
      "feedback_vi": "Âm 'が' cần phát âm thấp hơn."
    }
  ],
  "overall_feedback_vi": "Cần chú ý phát âm: が. Các phần còn lại tốt. Ngữ điệu: câu khẳng định.",
  "skip_reason": null
}
```

`intonation_type`: `"statement"` | `"question"`

**Errors**: `404 AUDIO_NOT_FOUND`, `409 NOT_READY`, `503 SERVICE_UNAVAILABLE`

---

## 4. Scenario Practice — Luyện giao tiếp kịch bản

Base prefix: `/api/v1/scenarios`

### Luồng đầy đủ

```
GET / (chọn kịch bản)
→ POST /{scenario_id}/sessions (tạo session, nhận scene_intro)
→ POST /sessions/{session_id}/chat (lặp lại cho đến hết)
→ POST /sessions/{session_id}/done (lấy điểm)
```

---

### `GET /api/v1/scenarios/` ✅

Danh sách 4 kịch bản hiện có.

**Response** `200`:
```json
[
  {
    "id": "SC01",
    "title_vi": "Hỏi đường",
    "level": "N5",
    "group": "A",
    "visual_type": "map",
    "llm_speaks_first": false,
    "timer_seconds": null
  },
  {
    "id": "SC02",
    "title_vi": "Chỉ đường",
    "level": "N5",
    "group": "B",
    "visual_type": "map",
    "llm_speaks_first": true,
    "timer_seconds": null
  },
  {
    "id": "SC03",
    "title_vi": "Nhân viên nhận order",
    "level": "N5",
    "group": "A",
    "visual_type": "menu",
    "llm_speaks_first": false,
    "timer_seconds": 3
  },
  {
    "id": "SC04",
    "title_vi": "Khách order đồ uống",
    "level": "N5",
    "group": "B",
    "visual_type": "menu",
    "llm_speaks_first": true,
    "timer_seconds": null
  }
]
```

---

### `GET /api/v1/scenarios/{scenario_id}` ✅

Full JSON của một kịch bản (dùng để render visual, scene_intro, rubric...).

**Response** `200`: Full scenario JSON (xem `backend/data/scenarios/SC01_ask_direction.json`).

**Errors**: `404 SCENARIO_NOT_FOUND`

---

### `POST /api/v1/scenarios/{scenario_id}/sessions` ✅

Tạo session mới. Server sinh session_id và khởi tạo state trong Redis (TTL 1 giờ).

**Response** `201`:
```json
{
  "session_id": "uuid",
  "scene_intro": [
    { "delay_ms": 0, "text_vi": "Bạn đang đi dạo trên đường phố Nhật Bản..." },
    { "delay_ms": 2000, "text_vi": "Bạn cần tìm tiệm AB nhưng không biết đường..." },
    { "delay_ms": 4000, "text_vi": "Bạn nhìn thấy một người đang đứng gần đó..." },
    { "delay_ms": 6000, "text_vi": "Bạn có thể lại gần và hỏi đường.", "action": "enable_mic" }
  ],
  "llm_opening_line": null
}
```

Với kịch bản `llm_speaks_first: true` (SC02, SC04), `llm_opening_line` sẽ có nội dung tiếng Nhật:
```json
{ "llm_opening_line": "すみません！AB店はどこですか？" }
```

**Errors**: `404 SCENARIO_NOT_FOUND`

---

### `POST /api/v1/scenarios/sessions/{session_id}/chat` ✅

Gửi câu trả lời, nhận phản hồi LLM.

**Request**:
```json
{
  "message": "すみません、AB店はどこですか？",
  "audio_id": null
}
```

**Response** `200`:
```json
{
  "reply": "ああ、AB店ですね。まっすぐ行って、信号を左に曲がってください。",
  "opening_score": {
    "score": 25,
    "feedback_vi": "Câu mở đầu rất tốt! Có dùng すみません và hỏi lịch sự."
  },
  "session_status": "active",
  "timer_expired": false
}
```

- `opening_score`: Chỉ có ở **tin nhắn đầu tiên** của session. `null` ở các lượt sau.
- `session_status`: `"active"` | `"completed"` | `"error"`
- `timer_expired`: `true` nếu KC3 và user không chào trong 3 giây đầu

**Errors**: `404 SESSION_NOT_FOUND` (session hết hạn hoặc không tồn tại)

---

### `POST /api/v1/scenarios/sessions/{session_id}/done` ✅

Kết thúc session và nhận điểm tổng hợp. LLM chấm điểm dựa trên lịch sử hội thoại.

**Request**:
```json
{ "user_input": "Đi thẳng đến đèn đỏ, quẹo trái, tiếp tục đi thẳng..." }
```

`user_input` là ghi chú của user (Nhóm A: hỏi đường/nhận order). Nhóm B: `null`.

**Response** `200`:
```json
{
  "total_score": 72,
  "criteria_scores": [
    { "criteria": "Câu mở đầu", "score": 20, "max_score": 25, "feedback_vi": "Có すみません, câu hỏi lịch sự." },
    { "criteria": "Nội dung hỏi", "score": 25, "max_score": 25, "feedback_vi": "Hỏi rõ địa điểm." },
    { "criteria": "Hiểu chỉ đường", "score": 15, "max_score": 25, "feedback_vi": "Quên cảm ơn trước khi kết thúc." },
    { "criteria": "Ghi lại đường đi", "score": 12, "max_score": 25, "feedback_vi": "Thiếu bước cuối." }
  ],
  "overall_feedback_vi": "Điểm: 72/100. Cần chú ý cảm ơn và ghi đủ các bước đường."
}
```

---

## 5. Admin

Base prefix: `/api/v1/admin`

> Tất cả endpoints yêu cầu auth. TODO: thêm role check khi có trường `User.role`.

### `GET /api/v1/admin/users` ✅

**Query params**: `limit` (default 50, max 200), `offset` (default 0)

**Response** `200`:
```json
[
  {
    "id": "uuid",
    "email": "user@example.com",
    "name": "Thái An",
    "jlpt_level": "N5",
    "created_at": "2026-05-16T10:00:00+00:00"
  }
]
```

---

### `GET /api/v1/admin/stats` ✅

**Response** `200`:
```json
{
  "total_users": 3,
  "total_audio_records": 42,
  "total_completed_audio": 38,
  "total_scoring_records": 35,
  "total_training_samples": 8124,
  "avg_overall_score": 61.4
}
```

---

### `GET /api/v1/admin/model-registry` ✅

**Response** `200`:
```json
[
  {
    "id": "uuid",
    "model_type": "accent_xgb",
    "version": "v1",
    "accuracy": 0.999,
    "training_samples": 6499,
    "model_path": "data/models/accent_xgb_v1.pkl",
    "is_active": true,
    "deployed_at": "2026-04-27T00:00:00+00:00",
    "created_at": "2026-04-27T00:00:00+00:00"
  },
  {
    "id": "uuid",
    "model_type": "accent_cnn",
    "version": "v1",
    "accuracy": 0.809,
    "training_samples": 6499,
    "model_path": "data/models/accent_cnn_v1.pt",
    "is_active": true,
    "deployed_at": "2026-04-27T00:00:00+00:00",
    "created_at": "2026-04-27T00:00:00+00:00"
  }
]
```

> **Ghi chú**: XGBoost accuracy 99.9% là data leakage (học lại rule-based logic từ synthetic data). Trên audio người thật sẽ thấp hơn nhiều. Ghi rõ trong báo cáo học thuật.

---

### `POST /api/v1/admin/retrain` ✅

Trigger retraining XGBoost ngay lập tức (background thread).

**Response** `202`:
```json
{
  "status": "started",
  "message": "Retraining triggered in background. Check model_registry for results.",
  "samples_available": 12
}
```

`samples_available`: số real samples chưa được dùng để train.

> Retraining tự động trigger khi `samples_available >= 50`. Endpoint này cho phép trigger thủ công bất cứ lúc nào.

---

## 6. System

### `GET /health` ✅

```json
{ "status": "ok" }
```

### `GET /health/deep` ✅

```json
{
  "database": "ok",
  "redis": "ok",
  "minio": "ok",
  "overall": "ok"
}
```

Nếu một service lỗi: `"database": "error: ..."`, `"overall": "degraded"`.

---

## 7. Evaluation (Internal)

### `GET /api/v1/evaluation/report` ✅

Ablation study C0–C3 cho báo cáo học thuật.

**Response** `200`: JSON với các config C0 (ASR only) → C3 (ML hybrid), mỗi config có `auc`, `separation_d`, `accuracy_at_threshold`.

---

## 8. FE Integration Guide

### Word Practice — Luồng đầy đủ

```
1. User record audio + nhập từ/cách đọc
2. POST /api/v1/word-practice/upload
   → nhận { audio_id, status: "queued" }

3. Poll GET /api/v1/word-practice/{audio_id}/status
   mỗi 2 giây đến khi status = "FEEDBACK_COMPLETE"
   (thường 5–15 giây tùy tốc độ server)

4. GET /api/v1/word-practice/{audio_id}/result
   → render pitch contour, mora breakdown, feedback

5. (Optional) User bấm "Đúng/Sai" →
   POST /api/v1/word-practice/{audio_id}/feedback
   { "is_correct": true/false }
```

**Xử lý `skip_reason`**:
- `null` → hiển thị kết quả bình thường
- `"word_not_in_lexicon"` → hiển thị "Từ này chưa có trong từ điển"
- `"audio_too_short"` → hiển thị "Audio quá ngắn, vui lòng thử lại"
- `"too_noisy"` → hiển thị "Không nhận được giọng nói rõ ràng"

---

### Sentence Practice — Luồng đầy đủ

```
1. Kiểm tra model ready:
   GET /api/v1/sentence-practice/{any_id}/status
   → nếu 503: hiển thị "Tính năng đang được cập nhật"

2. User record + nhập transcript
3. POST /api/v1/sentence-practice/upload
   → nhận { audio_id, status: "queued" }

4. GET /api/v1/sentence-practice/{audio_id}/status
   → status sẽ là COMPLETED hoặc FAILED (không cần poll lâu)

5. GET /api/v1/sentence-practice/{audio_id}/result
   → render token breakdown, pitch contour, overall_feedback_vi
```

**Lưu ý về model accuracy**:
- Hiện tại 72.7% (141 training samples, thiên về "statement")
- Model cải thiện tự động qua continual learning khi có thêm audio user
- FE nên hiển thị "Beta" badge cho tính năng này

---

### Scenario Practice — Luồng đầy đủ

```
1. GET /api/v1/scenarios/
   → render danh sách 4 kịch bản

2. POST /api/v1/scenarios/{scenario_id}/sessions
   → nhận { session_id, scene_intro, llm_opening_line }
   → chạy scene_intro animation (delay_ms)
   → nếu llm_speaks_first: hiển thị llm_opening_line trước

3. POST /api/v1/scenarios/sessions/{session_id}/chat
   Request: { message: "<ASR transcript>", audio_id: null }
   → nhận { reply, opening_score, session_status, timer_expired }
   → hiển thị reply của LLM
   → lượt 1: nếu opening_score != null → hiển thị score popup

4. Lặp lại bước 3 đến khi user bấm XONG

5. POST /api/v1/scenarios/sessions/{session_id}/done
   Request (Nhóm A): { user_input: "ghi chú của user" }
   Request (Nhóm B): { user_input: null }
   → nhận { total_score, criteria_scores, overall_feedback_vi }
   → render kết quả
```

**Xử lý KC3 timer**:
- Khi `timer_seconds = 3` trong scenario metadata: bắt đầu đếm ngược sau khi session tạo
- Gửi chat sau 3 giây mà không có `すみません/いらっしゃいませ`: `timer_expired: true` trong response
- FE nên hiển thị visual countdown

**Session TTL**: 1 giờ trong Redis. Nếu session hết hạn: `404 SESSION_NOT_FOUND`.

---

## 9. Error Codes

Tất cả lỗi trả về cùng format:
```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable message"
  }
}
```

| HTTP | Code | Khi nào |
|------|------|---------|
| 400 | `USER_ALREADY_EXISTS` | Email đã đăng ký |
| 401 | `INVALID_CREDENTIALS` | Sai email/password |
| 401 | `TOKEN_EXPIRED` | JWT hết hạn hoặc invalid |
| 401 | `USER_NOT_FOUND` | User bị xóa khỏi DB |
| 404 | `AUDIO_NOT_FOUND` | audio_id không tồn tại hoặc không thuộc user |
| 404 | `SCENARIO_NOT_FOUND` | scenario_id không hợp lệ |
| 404 | `SESSION_NOT_FOUND` | session hết hạn hoặc không tồn tại |
| 409 | `NOT_READY` | Fetch result khi pipeline chưa xong |
| 422 | `VALIDATION_ERROR` | Request params không hợp lệ |
| 503 | `SERVICE_UNAVAILABLE` | Model chưa được train/deploy |
| 500 | `HTTP_ERROR` | Internal server error |

---

## 10. Auth Header

Tất cả endpoints (trừ `/auth/register`, `/auth/login`) yêu cầu:

```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

Token hết hạn → `401 TOKEN_EXPIRED` → FE redirect về login.

---

## 11. Endpoints Summary

| Method | Path | Auth | Status |
|--------|------|------|--------|
| POST | `/auth/register` | ❌ | ✅ |
| POST | `/auth/login` | ❌ | ✅ |
| GET | `/auth/me` | ✅ | ✅ |
| POST | `/auth/logout` | ✅ | ✅ |
| POST | `/api/v1/word-practice/upload` | ✅ | ✅ |
| GET | `/api/v1/word-practice/{id}/status` | ✅ | ✅ |
| GET | `/api/v1/word-practice/{id}/result` | ✅ | ✅ |
| POST | `/api/v1/word-practice/{id}/feedback` | ✅ | ✅ |
| POST | `/api/v1/sentence-practice/upload` | ✅ | 🔄 |
| GET | `/api/v1/sentence-practice/{id}/status` | ✅ | 🔄 |
| GET | `/api/v1/sentence-practice/{id}/result` | ✅ | 🔄 |
| GET | `/api/v1/scenarios/` | ✅ | ✅ |
| GET | `/api/v1/scenarios/{id}` | ✅ | ✅ |
| POST | `/api/v1/scenarios/{id}/sessions` | ✅ | ✅ |
| POST | `/api/v1/scenarios/sessions/{id}/chat` | ✅ | ✅ |
| POST | `/api/v1/scenarios/sessions/{id}/done` | ✅ | ✅ |
| GET | `/api/v1/admin/users` | ✅ | ✅ |
| GET | `/api/v1/admin/stats` | ✅ | ✅ |
| GET | `/api/v1/admin/model-registry` | ✅ | ✅ |
| POST | `/api/v1/admin/retrain` | ✅ | ✅ |
| GET | `/api/v1/evaluation/report` | ✅ | ✅ |
| GET | `/health` | ❌ | ✅ |
| GET | `/health/deep` | ❌ | ✅ |
