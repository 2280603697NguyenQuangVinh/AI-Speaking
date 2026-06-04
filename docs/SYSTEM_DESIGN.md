# System Design — AI Speaking Analytics

> Cập nhật: 08/05/2026 | Dựa trên code thực tế + kết quả `pytest` 34/34 passed

---

## 1. Tổng quan hệ thống

**AI Speaking Analytics** là nền tảng luyện phát âm tiếng Nhật dựa trên AI.
Người dùng tải lên file âm thanh, hệ thống tự động:

1. Nhận dạng văn bản (ASR — faster-whisper)
2. Trích xuất đặc trưng âm thanh (librosa)
3. Phân tích pitch accent (trọng âm) đến mức mora
4. ML hybrid fusion (XGBoost + 1D-CNN) — WS6
5. Cho điểm tổng hợp 4 thành phần
6. Tạo phản hồi bằng LLM (Ollama)

Ngoài phân tích phát âm, hệ thống còn có module **luyện hội thoại** theo kịch bản N5/N4 với AI response.

---

## 2. Kiến trúc tổng thể

```
┌─────────────────────────────────────────────────────────────┐
│               CLIENT (Frontend React/Vite :5173)            │
│  Auth | Scenarios | Chat | Diagnostic | Dashboard | Profile  │
└────────────────────────────┬────────────────────────────────┘
                             │ HTTP/REST
┌────────────────────────────▼────────────────────────────────┐
│                   FastAPI Backend  :8000                      │
│  Routers: audio, analysis, auth, scenarios, learning,        │
│           ai, pitch (v1), evaluation (v1), user_progress,    │
│           events                                             │
└────┬───────────────────────────────────────────┬────────────┘
     │ enqueue job                               │ read/write
     ▼                                           ▼
┌─────────────┐   ┌──────────────────────────────────────────┐
│    Redis    │   │              PostgreSQL :5432             │
│  Job Queue  │   │  15 bảng — xem mục 4                     │
└──┬──────────┘   └──────────────────────────────────────────┘
   │ dequeue
   ▼
┌──────────────────────────────────────────────────────────────┐
│                       Worker Pipeline                        │
│                                                              │
│  asr_worker ──► feature_worker ──► [trigger thủ công]       │
│                                         │                    │
│                                   pitch_worker               │
│                                    (PYIN + mora align        │
│                                     + ML fusion WS6)        │
│                                         │                    │
│                               scoring_worker                 │
│                                         │                    │
│                               feedback_worker ◄── Ollama    │
└──────────────────────────────────────────────────────────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │     MinIO :9000  │
                    │  Audio files    │
                    └─────────────────┘
```

---

## 3. Công nghệ sử dụng

| Layer | Công nghệ | Phiên bản | Mục đích |
|-------|-----------|-----------|---------|
| API | FastAPI | 0.110.0 | REST API, async routing |
| ORM | SQLAlchemy | 2.0.29 | Database access |
| DB | PostgreSQL | 15 | Lưu trữ chính |
| Cache / Queue | Redis | 7 | Job queue |
| Object Storage | MinIO | latest | Lưu file âm thanh |
| ASR | faster-whisper | 1.0.3 | Speech-to-text (model: base, ~145MB) |
| Audio DSP | librosa | 0.10.1 | PYIN F0 extraction, feature extraction |
| Audio I/O | soundfile | 0.12.1 | Đọc WAV từ MinIO stream |
| LLM | Ollama + qwen2.5:3b | local | Phản hồi tiếng Việt |
| ML (WS6) | XGBoost + PyTorch CNN | 2.0 / 2.2 | Hybrid pitch accent classifier |
| Auth | python-jose + bcrypt | — | JWT (30 phút, env: `ACCESS_TOKEN_EXPIRE_MINUTES`) |
| Frontend | React + Vite + TypeScript | — | UI :5173 |

---

## 4. Database Schema (15 bảng)

### Luồng dữ liệu

```
users ──< audio_records ──< pitch_analysis_records
                       ──< feature_records
                       ──< scoring_breakdowns
                       ──< llm_feedback_records
                       ──< processing_metrics

users ──< learning_sessions ──< session_messages
      ──< user_daily_stats
      ──< event_logs

pitch_patterns            (seed data: 677 từ N5/N4)
model_registry            (WS6: XGBoost v1 + CNN v1)
training_data_pool        (WS6: 8,124 synthetic samples)
scenarios                 (seed data: kịch bản hội thoại)
```

### Các bảng quan trọng

#### `users`
| Column | Type | Ghi chú |
|--------|------|---------|
| id | UUID PK | gen_random_uuid() |
| email | String | |
| name | String | Tên hiển thị (API field: `displayName`) |
| avatar_url | String | nullable |
| jlpt_level | String | N5/N4/N3/N2/N1 |
| password_hash | String | bcrypt |
| external_id | String | OAuth (chưa dùng) |
| created_at | DateTime(tz) | |

#### `audio_records`
| Column | Type | Ghi chú |
|--------|------|---------|
| id | UUID PK | |
| user_id | UUID FK | → users |
| file_url | Text | `s3://audio-recordings/<user_id>/<uuid>.wav` |
| status | String | `PENDING → COMPLETED → PITCH_COMPLETE → SCORING_COMPLETE → FEEDBACK_COMPLETE` hoặc `FAILED` |
| duration | Numeric(10,3) | giây |
| transcript | Text | Kết quả ASR |
| sample_rate | Integer | nullable |
| language | String | mã ISO |
| size_bytes | BigInteger | |
| created_at | DateTime(tz) | |

#### `pitch_patterns`
| Column | Type | Ghi chú |
|--------|------|---------|
| surface_form | String | Kanji/kana (ví dụ: `一度`) |
| reading_kana | String | Hiragana (`いちど`) |
| accent_type | String | `heiban/atamadaka/odaka/nakadaka` |
| hl_pattern | String | `LHL`, `LHH`... |
| jlpt_level | String | N5 / N4 |
| mora_count | Int | |
| drop_position | Int | WS6: dùng cho ML features |

**677 entries** từ kanjium database (N5 + N4). Unique: `(surface_form, reading_kana)`.

#### `model_registry` (WS6)
| Column | Type | Ghi chú |
|--------|------|---------|
| model_type | String | `accent_xgb` / `accent_cnn` |
| version | String | `v1` |
| accuracy | Float | Trên held-out test set |
| model_path | String | Đường dẫn `.pkl` / `.pt` |
| is_active | Boolean | Đang dùng để predict |

Hiện có: `accent_xgb_v1` (acc=99.9% synthetic) + `accent_cnn_v1` (acc=80.98% synthetic).

#### `training_data_pool` (WS6)
8,124 synthetic samples: 677 pitch_patterns × 4 personas × 3 takes. Dùng để train XGBoost + CNN.

---

## 5. Worker Pipeline — Luồng xử lý audio

```
POST /upload-audio-async
         │
         ▼
  [audio_upload_jobs] ──► asr_worker
                               │ faster-whisper (base)
                         transcript + avg_logprobs
                               │
                         [asr_done_jobs] ──► feature_worker
                                                  │ librosa
                                       F0, voiced_ratio, pause_ratio,
                                       energy_variance, speech_rate
                                                  │
                                       audio_records.status = COMPLETED
                                                  │
                               ← TRIGGER THỦ CÔNG: POST /api/v1/pitch/analyze →
                                                  │
                                         [pitch_jobs] ──► pitch_worker
                                                                │
                                               PYIN F0 + mora align
                                               H/L labeling + 5 rules
                                               ML fusion (XGBoost+CNN) [WS6]
                                                                │
                                                   pitch_analysis_records
                                                                │
                                                      [scoring_jobs] ──► scoring_worker
                                                                               │
                                                            pitch×0.40 + dolphin×0.30
                                                            + fluency×0.20 + asr×0.10
                                                                               │
                                                                   scoring_breakdowns
                                                                               │
                                                                 [feedback_jobs] ──► feedback_worker
                                                                                           │
                                                                                 Ollama qwen2.5:3b
                                                                                           │
                                                                               llm_feedback_records
                                                                           status = FEEDBACK_COMPLETE
```

**Lưu ý:** Pitch worker phải được trigger thủ công qua `POST /api/v1/pitch/analyze` sau khi audio ở trạng thái `COMPLETED`.

### Audio status flow

```
PENDING → COMPLETED (ASR + Feature xong)
        → PITCH_COMPLETE (pitch_worker)
        → SCORING_COMPLETE (scoring_worker)
        → FEEDBACK_COMPLETE (feedback_worker)
```

---

## 6. Thuật toán cốt lõi

### 6.1 Phân tích Pitch Accent (pitch_analysis_service.py)

```
Input: audio file + transcript + word timestamps

1. Duration check: < 200ms → skip (audio_too_short)
2. Lexicon lookup: pitch_patterns (surface_form hoặc reading_kana)
   → Không tìm thấy: skip (word_not_in_lexicon)
3. F0 extraction: librosa.pyin(fmin=C2, fmax=C7)
4. Voicing check: voiced_flag.mean() < 0.3 → skip (too_noisy)
5. Z-score normalization: F0 > mean → H, F0 ≤ mean → L
6. Mora alignment: gán H/L cho từng mora
7. 5 Rule checks → penalties
8. ML fusion (WS6): nếu match_percent < 80% và ML confidence > 70%
   → dùng ML prediction thay rule result
9. Score: match_percent - sum(penalties)
```

### 6.2 ML Hybrid Layer (WS6 — ml_accent_service.py)

```
XGBoost (8 tabular features):
  f0_mean, f0_std, f0_slope, f0_peak_position,
  mora_count, drop_position, f0_range, initial_direction
→ 4-class probability

1D-CNN (100-frame F0 sequence):
  Conv1d(1→32, k=5) → Conv1d(32→64, k=3) → AdaptiveAvgPool(16)
  → Linear(1024→128) → Linear(128→4)
→ 4-class probability

Ensemble: 0.5×XGBoost + 0.5×CNN → argmax → (accent_type, confidence)

Fusion rule: if rule_confidence < 0.80 AND ml_confidence > 0.70
             → sử dụng ML prediction
             else → giữ rule result
```

Models: `backend/data/models/accent_xgb_v1.pkl`, `accent_cnn_v1.pt`

### 6.3 Hybrid Scoring Formula (hybrid_scoring_service.py)

```python
# Normalization min-max → [0, 100]
pitch_norm   = norm(pitch_score)        # từ pitch_analysis_service
dolphin_norm = 50.0                     # ⚠ PLACEHOLDER — model chưa tích hợp
fluency_norm = norm(speech_rate proxy)  # ⚠ proxy tạm thời
asr_norm     = sigmoid(avg_logprob)     # từ faster-whisper

score = pitch_norm×0.40 + dolphin_norm×0.30 + fluency_norm×0.20 + asr_norm×0.10
if pitch_norm < 40: score *= 0.85      # pitch penalty
score = clamp(0, 100, score)
```

### 6.4 Pitch Rules (5 rules — pitch_rule_service.py)

| Rule | Mô tả | Penalty |
|------|-------|---------|
| Initial Lowering | Mora 1 phải là L (trừ atamadaka) | −15 |
| Mora 2 Rise | Mora 2 phải là H sau L | −10 |
| One Drop | Chỉ 1 chuyển H→L | −20 |
| Keep Low After Drop | Sau drop phải L | −15 |
| Drop Position | Drop lệch ≤ 1 mora | −offset×10 |

### 6.5 Chat AI (chat_service.py)

⚠ **Hiện là MOCK**: keyword matching từ `step.expectedKeywords[]`. Điểm user = `random.uniform(60, 100)`. AI response = `"Yes, I heard you say: <user_message>"`. Chưa tích hợp LLM thật.

---

## 7. API Endpoints (đầy đủ)

### System
```
GET  /health                                → {"status":"ok"}
GET  /health/deep                           → {database, redis, minio, overall}
```

### Auth
```
POST /auth/register                         → {user}            (201)
POST /auth/login                            → {user, accessToken}
GET  /auth/me                               → user object (raw)  Bearer
POST /auth/logout                           → 204                Bearer
```

### Audio & Analysis
```
POST /upload-audio                          → AnalysisResult (sync, form: user_id + file)
POST /upload-audio-async                    → {audio_id, status:"PENDING"} (form: user_id + file)
GET  /analysis/{audio_id}                   → AnalysisResult
```

### Pitch Accent (prefix: /api/v1/pitch)
```
POST /api/v1/pitch/analyze                  → {status, audio_id}  Bearer
GET  /api/v1/pitch/{audio_id}/scoring       → ScoringBreakdown    Bearer
GET  /api/v1/pitch/{audio_id}/analysis      → PitchAnalysisDetail Bearer
GET  /api/v1/pitch/{audio_id}/feedback      → FeedbackResponse    Bearer
GET  /api/v1/pitch/{analysis_id}/visualization → VisualizationResponse Bearer
```

### Evaluation Offline (prefix: /api/v1/evaluation)
```
GET  /api/v1/evaluation/report              → EvaluationReport (từ eval_report.json)
```

### Scenarios & Learning
```
GET  /scenarios                             → list[ScenarioDetail]  (query: level, limit, offset)
GET  /scenarios/{scenario_id}               → ScenarioDetail
POST /learning/sessions                     → LearningSessionDto    Bearer  (201)
GET  /learning/session/active/{scenario_id} → LearningSessionDto    Bearer
GET  /learning/sessions                     → list[LearningSessionDto] Bearer
PATCH /learning/sessions/{id}/end           → LearningSessionDto    Bearer
GET  /evaluation/{session_id}               → EvaluationResultDto   Bearer
GET  /evaluation                            → list[EvaluationResultDto] Bearer
```

### AI Chat
```
POST /ai/chat                               → ChatMessageWithMetaResponse Bearer ⚠ MOCK
GET  /ai/chat/{session_id}/history          → list[ChatMessageResponse]   Bearer
```

### Utility
```
GET  /user-progress/{user_id}               → UserProgressResponse (cache 60s)
POST /event-log                             → 204
```

---

## 8. Frontend Integration — Pitch Analysis Flow

```
1. Upload audio
   POST /upload-audio-async  (form: user_id + file)
   → nhận { audio_id }

2. Poll trạng thái (mỗi 2–3s)
   GET /analysis/{audio_id}
   → chờ status = "COMPLETED"

3. Trigger pitch analysis
   POST /api/v1/pitch/analyze   Bearer
   body: { "audio_id": "<uuid>" }

4. Poll kết quả (mỗi 3–5s, tối đa 30s)
   GET /api/v1/pitch/{audio_id}/scoring
   GET /api/v1/pitch/{audio_id}/analysis
   GET /api/v1/pitch/{audio_id}/feedback
   → 404 cho đến khi workers xong

5. Visualization (dùng analysis_id từ pitch_analysis_records, khác audio_id)
   GET /api/v1/pitch/{analysis_id}/visualization
```

### ScoringBreakdownResponse
```json
{
  "audio_id": "uuid",
  "overall_score": 72.5,
  "breakdown": {
    "pitch":   { "score": 56.7, "norm": 56.7, "weight": 0.40, "contrib": 22.7 },
    "dolphin": { "score": 3.0,  "norm": 50.0, "weight": 0.30, "contrib": 15.0 },
    "fluency": { "score": 80.0, "norm": 80.0, "weight": 0.20, "contrib": 16.0 },
    "asr":     { "score": 0.85, "norm": 85.0, "weight": 0.10, "contrib": 8.5  }
  },
  "penalty_applied": false,
  "pitch_was_skipped": false
}
```

### VisualizationResponse
```json
{
  "audio_id": "uuid",
  "analysis_id": "uuid",
  "waveform_data": [0.01, -0.02, ...],
  "f0_contour": [
    { "time_ms": 0.0, "f0_hz": 110.5, "hl_label": "L" }
  ],
  "mora_timeline": [
    { "mora": "い", "index": 0, "start_ms": 0.0, "end_ms": 120.0,
      "hl_expected": "L", "hl_detected": "L", "is_error": false }
  ],
  "error_highlights": [
    { "mora_index": 2, "type": "hl_mismatch", "severity": "high" }
  ],
  "pitch_skipped": false,
  "skip_reason": null
}
```

`skip_reason` có thể là: `"audio_too_short"` | `"word_not_in_lexicon"` | `"too_noisy"`

---

## 9. Tình trạng thực tế (08/05/2026)

### ✅ Hoàn thiện

- Upload audio + ASR (faster-whisper base)
- Feature extraction (F0, voiced_ratio, pause_ratio, energy_variance)
- Pitch accent analysis: PYIN → mora H/L → 5 rules → score
- Pitch lexicon: 677 từ N5/N4
- ML hybrid layer: XGBoost + 1D-CNN (WS6, trained on synthetic data)
- Hybrid scoring (4 components)
- LLM feedback (Ollama qwen2.5:3b + template fallback)
- Visualization payload: waveform, F0 contour, mora timeline, error highlights
- Auth (JWT 30 phút, bcrypt)
- Learning scenarios + session management
- User progress (7 ngày)
- Full async worker pipeline (5 workers)
- Eval offline pipeline (AUC, Cohen's d, ablation C0–C4)
- Frontend: React/Vite với pages Auth, Chat, Dashboard, Diagnostic, Home, Scenarios, Profile
- Docker Compose: backend + 5 workers + DB + MinIO + Redis

### ⚠️ Placeholder / Cần hoàn thiện

| Vấn đề | File | Mức độ |
|--------|------|--------|
| DolphinSOE = 50.0 cứng (chưa có model thật) | `hybrid_scoring_service.py` | High |
| Fluency = speech_rate proxy (chưa composite) | `scoring_worker.py` | High |
| Chat AI = mock keyword matching + random score | `chat_service.py` | High |
| ML models train trên synthetic data (chưa có audio thật) | `backend/data/models/` | Medium |

### ❌ Chưa có

- Dead-letter queue / auto-retry khi worker fail
- WebSocket real-time status update (FE phải poll)
- Batch analysis
- Test coverage cho routers, workers, ASR service
- Real LLM cho Chat AI

---

## 10. Cách chạy local

### Option A — Docker (khuyến nghị cho dev mới, FE dev)

```bash
cd infra
docker compose up -d --build
# Bao gồm: backend, 5 workers, db, minio, redis
```

### Option B — Host (khuyến nghị cho BE dev đang debug)

```bash
# 1. Infra
cd infra && docker compose up -d db minio redis

# 2. Init DB (lần đầu)
export DATABASE_URL="postgresql+psycopg2://postgres:postgres@localhost:5432/speaking_analytics"
PYTHONPATH=backend python3 scripts/init_db.py
PYTHONPATH=backend python3 scripts/seed_scenarios.py

# 3. API (terminal 1)
PYTHONPATH=backend uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 4–8. Mỗi worker 1 terminal (xem RUN_AND_TEST.md)
```

---

## 11. Environment Variables

```env
# DB / Storage / Queue
DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/speaking_analytics
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minio
MINIO_SECRET_KEY=minio123
MINIO_BUCKET=audio-recordings
REDIS_URL=redis://localhost:6379/0

# Models
WHISPER_MODEL=base
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=qwen2.5:3b

# Auth
ACCESS_TOKEN_EXPIRE_MINUTES=30   # default 30, có thể override
```

**Lưu ý Docker**: endpoint DB/MinIO/Redis dùng hostname container (`db`, `minio`, `redis`), không phải `localhost`.
