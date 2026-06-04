```markdown
# AI Speaking Analytics — Claude Code Context
> Last updated: 2026-04-27 — audit thực tế + full design

---

## 1. Dự án là gì

Tên đề tài: "Hệ thống đánh giá và phân tích kỹ năng nói tiếng Nhật dựa trên AI"
Loại: Đồ án nghiên cứu học thuật — KHÔNG phải product thương mại.
> Last updated: 2026-06-03 — redesign scenario-based conversation

---

### Mục tiêu cuối cùng

```
1. Người dùng chọn một kịch bản hội thoại.
2. Người dùng nói chuyện với AI theo vai trò trong kịch bản.
3. Mỗi lượt nói được đánh giá trên 2 trục:
     A. Conversation / Semantic — đúng ý, đúng ngữ cảnh, hoàn thành nhiệm vụ
     B. Prosody / Intonation    — ngữ điệu tự nhiên, pitch contour đúng
4. Sau khi kết thúc kịch bản, hệ thống trả kết quả tổng hợp
   cho toàn session và từng turn.
```

Đây là **một hệ thống duy nhất**, không phải 3 module độc lập.

---

### KHÔNG PHẢI — MÀ LÀ

```
❌ KHÔNG PHẢI:                    ✅ MÀ LÀ:
  Chọn từng câu riêng lẻ           Chọn scenario
  Màn hình sentence practice        Hội thoại nhiều turn
  Màn hình word practice            Mỗi turn = 1 đơn vị đánh giá
  Prosody pipeline tách rời         Prosody chạy inline mỗi turn
  Chấm điểm câu đơn                 Kết quả theo session + turn
```

---

### Tổng quan hệ thống

```
┌─────────────────────────────────────────────────────────────┐
│                  AI Speaking Analytics                      │
│                                                             │
│   Mục tiêu: Đánh giá kỹ năng nói tiếng Nhật trên 2 trục   │
│                                                             │
│   ┌──────────────────────┐  ┌──────────────────────────┐   │
│   │ Conversation         │  │ Prosody                  │   │
│   │ Assessment           │  │ Assessment               │   │
│   │                      │  │                          │   │
│   │ "Giao tiếp được      │  │ "Ngữ điệu có tự          │   │
│   │  không?"             │  │  nhiên không?"           │   │
│   └──────────────────────┘  └──────────────────────────┘   │
│                   └──────────────┘                         │
│                  Speaking Score 0–100                       │
└─────────────────────────────────────────────────────────────┘
```

---

### Pipeline mỗi turn

```
  Người học nói
       │
       ▼
┌─────────────────┐
│  Audio Quality  │──── FAIL ──→ HTTP 422 + feedback_vi
│  Check          │
└────────┬────────┘
         │ PASS
         ▼
┌─────────────────┐
│  Whisper ASR    │──→ transcript (text)
└────────┬────────┘
         │
         ├────────────────────────────────────┐
         ▼                                    ▼
┌─────────────────┐                 ┌──────────────────┐
│  Conversation   │                 │  Prosody         │
│  Engine         │                 │  Evaluator       │
│                 │                 │                  │
│  Qwen 3B        │                 │  librosa pyin    │
│  → LLM reply    │                 │  → F0 contour    │
│  → rubric score │                 │  Wav2Vec2 embed  │
└────────┬────────┘                 │  → MLP score 0-1 │
         │                          └────────┬─────────┘
         │                                   │
         └──────────────┬────────────────────┘
                        ▼
                ┌───────────────┐
                │  Redis Store  │
                │  turn result  │
                └───────────────┘
```

---

### Sau khi nhấn XONG (/done)

```
Redis session
     │
     ▼
┌────────────────────────────────────┐
│  Examiner LLM (Qwen 3B)            │
│  Rubric scoring toàn hội thoại     │
└─────────────────┬──────────────────┘
                  │
                  ▼
       conversation_score  (0–100)
       prosody_score        (0–1 → scale 0–100)
       per_turn[]           (mỗi lượt)
       overall_feedback_vi  (tiếng Việt)
```

---

### Các kịch bản (Speaking Sessions)

```
┌─────┬────────────────┬──────────────────┬────────────────────┐
│ ID  │ Tên            │ Người học        │ LLM đóng vai       │
├─────┼────────────────┼──────────────────┼────────────────────┤
│ KC1 │ Hỏi đường      │ khách du lịch    │ người địa phương   │
│ KC2 │ Chỉ đường      │ người địa phương │ khách du lịch      │
│ KC3 │ Phục vụ quán   │ nhân viên quán   │ khách gọi món      │
│ KC4 │ Gọi món        │ khách gọi món    │ nhân viên quán     │
└─────┴────────────────┴──────────────────┴────────────────────┘
```

---

### 4 khái niệm trung tâm

```
┌──────────────────────────────────────────────────────────────┐
│  SCENARIO   Tình huống hội thoại có mục tiêu rõ ràng        │
│             KC1 Hỏi đường / KC2 Chỉ đường                   │
│             KC3 Phục vụ quán / KC4 Gọi món                  │
├──────────────────────────────────────────────────────────────┤
│  SESSION    Một lần user làm một scenario                    │
│             scenario_id, user_id, status, list turns         │
├──────────────────────────────────────────────────────────────┤
│  TURN       Một lượt trao đổi trong session                  │
│             audio, transcript, semantic result, prosody result│
├──────────────────────────────────────────────────────────────┤
│  EVALUATION Đánh giá mỗi turn user trên 2 chiều             │
│             semantic score + prosody score → turn score      │
└──────────────────────────────────────────────────────────────┘
```

---

### Turn data — input và output

```
INPUT mỗi turn:                OUTPUT mỗi turn:
  scenario_id                    semantic_score
  session_id                     prosody_score
  turn_index                     overall_turn_score
  user_audio                     prosody_features
  transcript (từ ASR)            reference_source
  scenario_context               feedback_vi
  previous_turns                 flags/warnings nếu confidence thấp
```

---

### Sentence type — luật suy luận đúng

```
✅ Context là tín hiệu chính:
  LLM vừa hỏi  → user reply = statement/reply
  User hỏi lại → question
  Role nhân viên → greeting/confirmation/request
  Role khách → order/question/clarification

✅ Fallback mới dùng rule:
  Đuôi か? → question (fallback)
  Slope F0  → flat/rising (fallback)

❌ KHÔNG dùng rule-based cứng làm nguồn quyết định duy nhất
```

---

### Reference contour — thứ tự ưu tiên

```
Priority 1: Native dataset recordings → extract F0 → mean contour
Priority 2: VoiceVox synthesis → extract F0 → fallback contour
Priority 3: Accent dictionary / theoretical template

Reference phải gắn theo scenario line / dialogue turn / context.
Không gắn theo câu đơn lẻ do user chọn.
```

---

### Ghi chú thiết kế quan trọng

```
❌ KHÔNG còn expose:
  Word Practice      — giữ code, không link từ UI
  Sentence Practice  — giữ code, không link từ UI

✅ Prosody KHÔNG phải module riêng:
  Chạy inline sau ASR mỗi turn
  Không có màn hình riêng, không endpoint riêng

✅ Sentence type detection dùng context:
  LLM vừa hỏi  → user reply = statement
  User dùng か? → question
  Context > F0 slope rule
```

---

### Core contribution học thuật

```
┌────┬──────────────────────────────────┬───────────────┐
│ #  │ Contribution                     │ Status        │
├────┼──────────────────────────────────┼───────────────┤
│ 1  │ Conversation Assessment Engine   │ ✅ DONE       │
│    │ rubric × LLM examiner, KC1-KC4   │               │
├────┼──────────────────────────────────┼───────────────┤
│ 2  │ Hybrid Scoring 4 components      │ ✅ DONE       │
│    │ pitch × dolphin × fluency × asr  │               │
├────┼──────────────────────────────────┼───────────────┤
│ 3  │ Prosody Deviation Estimation     │ 🔄 ĐANG LÀM  │
│    │ Frozen Wav2Vec2 + MLP Regression │               │
├────┼──────────────────────────────────┼───────────────┤
│ 4  │ Integrated Evaluation Framework  │ 🔴 PENDING    │
│    │ Conversation + Prosody → Score   │               │
└────┴──────────────────────────────────┴───────────────┘
```

---

### Result page — tiêu chuẩn đúng

```
Result page = kết quả của một SESSION, không phải một câu.

Phải có:
  overall_score         — tổng điểm session
  conversation_score    — điểm giao tiếp
  prosody_score         — điểm ngữ điệu
  per_turn breakdown    — chi tiết từng turn
  pitch contour chart   — user vs reference (đồ thị)
  waveform compare      — user vs native/voicevox
  top errors            — lỗi phổ biến nhất
  prosody feedback      — nhận xét ngôn ngữ tự nhiên tiếng Việt

Không được:
  chỉ hiện số điểm khô
  chỉ text nhận xét chung chung
  không có biểu đồ so sánh
  không có reference contour
```

---

### Model nào là chính

```
✅ GIỮ VÀ DÙNG:
  faster-whisper      ASR
  Qwen 2.5 3B         Conversation + Semantic evaluation
  Frozen Wav2Vec2     Prosody embedding (768-dim)
  MLP Regression      Prosody score 0–1
  Audio Quality       check_and_preprocess_audio()

⚠️ BASELINE / EXPERIMENTAL / DEPRECATED:
  XGBoost accent_xgb_v2.json    99.9% = data leakage
  CNN accent_cnn_v1.pt          26.4% real held-out
  BiLSTM sentence_bilstm        50% label noise
  → Còn trong model_registry để ghi chú lịch sử
  → KHÔNG phải core model cuối
  → Không mô tả như core trong báo cáo
```

---

### Chức năng hỗ trợ

```
┌─────────────────────────────────────────┐
│ Auth      Đăng ký / Đăng nhập / Đổi PW  │
│ Profile   Thông tin người dùng           │
│ Admin     Dashboard + ML Registry        │  → /admin
│           ML Visualization               │  → /admin/ml
│ Quality   Audio Quality Pipeline         │  (inline, không UI)
└─────────────────────────────────────────┘
```

---

## 2. Stack thực tế

```
Backend:         FastAPI + PostgreSQL + Redis + MinIO
ASR:             faster-whisper (pre-trained, KHÔNG train lại)
Audio DSP:       librosa
LLM:             Ollama local, qwen2.5:3b (KHÔNG dùng cloud API)
TTS reference:   VOICEVOX (560 WAV files đã generate)
ML deployed:     XGBoost v2 accent_xgb_v2.json (pilot, sẽ thay)
ML building:     Frozen Wav2Vec2 + MLP Regression (prosody)
Segmentation:    fugashi + unidic-lite
Frontend:        React + Vite + Zustand
```

### Vai trò của từng thành phần trong pipeline

```
Whisper    → transcript mỗi turn
Qwen 3B    → conversation reply + semantic evaluation
librosa    → F0 extraction + feature engineering
Wav2Vec2   → frozen encoder → 768-dim prosody embedding
MLP        → regression → prosody score 0–1
VOICEVOX   → reference F0 contour cho DTW comparison
```

---

## 3. Trạng thái Git

```
v0-baseline → v1-complete → v2-complete → v3-complete → v4-complete
WS5/WS6 chưa commit
```

---

## 4. Trạng thái Services hiện tại

| File | Trạng thái | Ghi chú |
|------|-----------|---------|
| asr_service.py | ✅ KHÔNG SỬA | faster-whisper |
| feature_service.py | ✅ KHÔNG SỬA | librosa features |
| mora_service.py | ✅ Hoàn chỉnh | 10/10 tests pass |
| pitch_rule_service.py | ✅ Hoàn chỉnh | 5 rules |
| pitch_analysis_service.py | ✅ Hoàn chỉnh | ML hybrid wired dòng 226-237 |
| hybrid_scoring_service.py | ✅ Hoàn chỉnh | 4-component scoring |
| feedback_service.py | ✅ Hoàn chỉnh | Ollama + fallback |
| visualization_service.py | ✅ Hoàn chỉnh | load từ MinIO |
| ml_accent_service.py | ✅ Hoàn chỉnh | XGB+CNN ensemble |
| evaluation_service.py | ✅ Hoàn chỉnh | C0-C3 thật, C4=placeholder |
| chat_service.py | ❌ XÓA | thay bằng conversation_service.py |
| scoring_service.py | ❌ XÓA | đã có hybrid_scoring_service.py |
| level_service.py | ❌ XÓA | không dùng |

---

## 5. Trạng thái DB (15 bảng)

| Bảng | Rows | Ghi chú |
|------|------|---------|
| pitch_patterns | 677 | N5/N4, source: Kanjium |
| training_data_pool | 8,124 | 100% synthetic, 0 user label |
| model_registry | 2 | XGB(99.9%*) + CNN(80.9%) |
| pitch_analysis_records | có data | từ pipeline thật |
| scoring_breakdowns | có data | từ pipeline thật |
| llm_feedback_records | có data | từ Ollama |
| users, audio_records... | stable | KHÔNG SỬA |

*99.9% là data leakage — XGBoost học lại rule-based logic từ
synthetic data. Trên audio người thật sẽ thấp hơn nhiều.
Ghi rõ trong báo cáo.

---

## 6. ML Hybrid Logic (đang hoạt động)

Trong pitch_analysis_service.py dòng 226-237:

```python
# Rule engine ưu tiên.
# ML chỉ override khi đồng thời thỏa 2 điều kiện:
#   1. match_percent < 80% (rule không chắc)
#   2. ml_confidence > 70% (ML tự tin)
if (match_percent / 100.0) < 0.8 and _ml_conf > 0.7:
    detected_type = _ml_accent
```

⚠️ BUG: Exception đang bị silent (pass) — cần fix thêm logger.warning

---

## 7. Data thực tế

```
training_data_pool: 8,124 rows
  Nguồn:        100% synthetic
  User label:   0
  Distribution: heiban=46%, nakadaka=23%, atamadaka=21%, odaka=10%

4 Speaker Personas:
  P1 N5 mới:      base_f0=220Hz, noise_std=15, bias=heiban
  P2 N4 trung:    base_f0=130Hz, noise_std=8,  drop_error=±1 mora
  P3 Native:      base_f0=240Hz, noise_std=3,  error_rate=0.05
  P4 N3 nâng cao: base_f0=125Hz, noise_std=5,  confusion=odaka/heiban

Test audio (23 files):
  data_native_01-10.wav     (×11)
  data_non_native_01-10.wav (×11)
  1 JSUT sample
```

---

## 8. Cấu trúc thư mục mục tiêu sau refactor

```
AI-Speaking-Analytics/
│
├── backend/
│   ├── app/
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── db.py
│   │   │   ├── security.py
│   │   │   ├── queue.py
│   │   │   ├── redis_client.py
│   │   │   ├── minio_client.py
│   │   │   └── llm_client.py
│   │   │
│   │   ├── models/
│   │   │   ├── db_models.py
│   │   │   └── domain.py
│   │   │
│   │   ├── repositories/
│   │   │   ├── user_repository.py
│   │   │   └── pitch_pattern_repository.py
│   │   │
│   │   ├── services/
│   │   │   ├── # Auth
│   │   │   ├── auth_service.py
│   │   │   │
│   │   │   ├── # Chức năng 1 — Từ đơn
│   │   │   ├── asr_service.py           ← KHÔNG SỬA
│   │   │   ├── feature_service.py       ← KHÔNG SỬA
│   │   │   ├── mora_service.py
│   │   │   ├── pitch_rule_service.py
│   │   │   ├── pitch_analysis_service.py
│   │   │   ├── ml_accent_service.py
│   │   │   ├── hybrid_scoring_service.py
│   │   │   ├── feedback_service.py
│   │   │   ├── visualization_service.py
│   │   │   │
│   │   │   ├── # Chức năng 2 — Câu đơn
│   │   │   ├── segmentation_service.py  ← TẠO MỚI
│   │   │   ├── sentence_analysis_service.py ← TẠO MỚI
│   │   │   │
│   │   │   └── # Chức năng 3 — Kịch bản
│   │   │       └── conversation_service.py ← TẠO MỚI
│   │   │
│   │   ├── routers/
│   │   │   ├── auth.py                  ← GIỮ
│   │   │   ├── users.py                 ← GIỮ + merge user_progress
│   │   │   ├── word_practice.py         ← TẠO MỚI
│   │   │   ├── sentence_practice.py     ← TẠO MỚI
│   │   │   ├── scenario_practice.py     ← TẠO MỚI
│   │   │   └── admin.py                 ← TẠO MỚI
│   │   │
│   │   ├── workers/
│   │   │   ├── asr_worker.py            ← GIỮ
│   │   │   ├── feature_worker.py        ← GIỮ
│   │   │   ├── pitch_worker.py          ← GIỮ
│   │   │   ├── scoring_worker.py        ← GIỮ
│   │   │   ├── feedback_worker.py       ← GIỮ
│   │   │   └── retraining_worker.py     ← TẠO MỚI
│   │   │
│   │   ├── ml/
│   │   │   ├── train_word_model.py
│   │   │   ├── train_sentence_model.py
│   │   │   └── evaluate_model.py
│   │   │
│   │   ├── logging/
│   │   │   └── logger.py
│   │   │
│   │   └── main.py
│   │
│   ├── data/
│   │   ├── kanjium/
│   │   ├── models/
│   │   │   ├── accent_xgb_v1.pkl
│   │   │   └── accent_cnn_v1.pt
│   │   ├── scenarios/
│   │   │   ├── SC01_ask_direction.json
│   │   │   ├── SC02_give_direction.json
│   │   │   ├── SC03_take_order.json
│   │   │   └── SC04_make_order.json
│   │   ├── reference_audio/             ← TẠO MỚI (VOICEVOX)
│   │   │   └── {surface_form}.wav
│   │   ├── raw_audio/
│   │   │   ├── native/
│   │   │   └── learner/
│   │   │       ├── N5/
│   │   │       ├── N4/
│   │   │       └── N3/
│   │   └── annotations/
│   │
│   ├── scripts/
│   │   ├── init_db.py
│   │   ├── ingest_kanjium.py
│   │   ├── generate_reference_audio.py  ← TẠO MỚI
│   │   └── prepare_training_data.py
│   │
│   ├── Dockerfile
│   └── requirements.txt
│
├── tests/
│   ├── unit/
│   │   ├── test_mora_service.py
│   │   └── test_feedback_service.py
│   └── integration/
│       └── test_pipeline.py
│
├── docs/
│   ├── API_CONTRACTS.md
│   ├── SYSTEM_DESIGN.md
│   ├── SETUP_FOR_NEW_DEV.md
│   └── scenarios/
│       └── scenario_design.md
│
├── CLAUDE.md
├── docker-compose.yml
└── .env.example
```

---

## 9. File cần xóa / thay thế

```
XÓA (services):
  backend/app/services/chat_service.py
  backend/app/services/scoring_service.py
  backend/app/services/level_service.py

XÓA (routers):
  backend/app/routers/ai.py
  backend/app/routers/analysis.py
  backend/app/routers/audio.py
  backend/app/routers/events.py
  backend/app/routers/learning.py
  backend/app/routers/scenarios.py
  backend/app/routers/user_progress.py

MOVE ra thư mục riêng:
  tests/*.py          → tests/unit/
  docs/*.md           → docs/
  Update_History/     → docs/history/ (hoặc xóa nếu không cần)

KHÔNG ĐỤNG VÀO:
  asr_service.py, feature_service.py
  mora_service.py, pitch_rule_service.py
  hybrid_scoring_service.py, feedback_service.py
  visualization_service.py, ml_accent_service.py
  evaluation_service.py
  tất cả 5 workers hiện có
  tất cả bảng DB hiện có
```

---

## 10. API Contracts mới

### Chức năng 1 — Word Practice (Từ đơn)

```
POST /api/v1/word-practice/upload
  Request:  multipart/form-data (audio_file, word, reading)
  Response: { audio_id, status: "queued" }

GET /api/v1/word-practice/{audio_id}/status
  Response: { status: PENDING|PROCESSING|COMPLETED|FAILED }

GET /api/v1/word-practice/{audio_id}/result
  Response: {
    word, reading, score,
    audio: {
      user_url: string,
      reference_url: string    ← từ MinIO/reference/
    },
    waveform: {
      user: [float],           ← ≤500 points
      reference: [float]
    },
    pitch_contour: {
      user: [{time_ms, f0_hz, hl_label}],
      reference: [{time_ms, f0_hz, hl_label}]
    },
    mora_breakdown: [
      {
        mora, index,
        expected_hl, detected_hl,
        is_correct, is_uncertain
      }
    ],
    feedback: {
      main_error,
      correction_tip,
      example,
      encouragement
    },
    skip_reason: null | "audio_too_short" | "word_not_in_lexicon"
  }
```

### Chức năng 2 — Sentence Practice (Câu đơn)

```
POST /api/v1/sentence-practice/upload
  Request:  multipart/form-data (audio_file, transcript)
  Response: { audio_id, status: "queued" }

GET /api/v1/sentence-practice/{audio_id}/status
  Response: { status }

GET /api/v1/sentence-practice/{audio_id}/result
  Response: {
    sentence, sentence_score,
    intonation_type: "statement"|"question"|"exclamation",
    audio: { user_url, reference_url },
    pitch_contour: { user[], reference[] },
    tokens: [
      {
        surface, reading,
        is_particle, pitch_score,
        detected_accent_type, expected_accent_type,
        is_error, context_effect,
        feedback_vi
      }
    ],
    overall_feedback_vi
  }

NOTE: Endpoint này trả 503 cho đến khi
      sentence model được train và deploy.
```

### Chức năng 3 — Scenario Practice (Kịch bản)

```
GET /api/v1/scenarios
  Response: [
    {
      id, title_vi, level,
      group: "A"|"B",
      visual_type: "map"|"menu",
      llm_speaks_first: bool,
      timer_seconds: null|int
    }
  ]

GET /api/v1/scenarios/{id}
  Response: full scenario JSON
    (scene_intro, scoring_rubric, goal, llm_system_prompt...)

POST /api/v1/scenarios/{id}/sessions
  Response: { session_id }

POST /api/v1/scenarios/sessions/{session_id}/chat
  Request: {
    message: string,        ← transcript từ Whisper
    audio_id: uuid|null     ← optional, cho pitch analysis sau
  }
  Response: {
    reply: string,          ← LLM response tiếng Nhật
    opening_score: null|{   ← chỉ có ở câu đầu tiên
      score: int,
      feedback_vi: string
    },
    session_status: "active"|"completed",
    timer_expired: bool     ← KC3: true nếu hết 3s
  }

POST /api/v1/scenarios/sessions/{session_id}/done
  Request: {
    user_input: string|null   ← Nhóm A ghi ra, Nhóm B null
  }
  Response: {
    total_score: int,
    criteria_scores: [
      {criteria, score, max_score, feedback_vi}
    ],
    overall_feedback_vi: string
  }
```

### Auth & User

```
POST /auth/register
POST /auth/login
GET  /auth/me
POST /auth/change-password

GET  /api/v1/users/profile
PUT  /api/v1/users/profile
GET  /api/v1/users/history
GET  /api/v1/users/progress
```

### Admin

```
GET  /api/v1/admin/users
GET  /api/v1/admin/stats
GET  /api/v1/admin/model-registry
POST /api/v1/admin/retrain
```

### System

```
GET /health
GET /health/deep
```

---

## 11. Scenario System

### Tổng quan

Kịch bản có 2 giáo viên song song:
  Giáo viên 1: LLM hội thoại theo kịch bản (có ngay)
  Giáo viên 2: Pitch analysis phát âm (kết nối sau khi sentence model xong)
  Hai hệ thống độc lập, không can thiệp nhau.

### Phân loại

```
Nhóm A — Người dùng NHẬN thông tin từ LLM:
  Sau XONG → hiện ô text để ghi ra quyết định
  KC1: Hỏi đường → ghi lại đường sẽ đi
  KC3: Nhân viên → ghi lại món sẽ làm

Nhóm B — Người dùng CUNG CẤP thông tin cho LLM:
  Sau XONG → chấm điểm thẳng từ hội thoại
  KC2: Chỉ đường
  KC4: Khách order
```

### Nút bấm

```
Nút XONG:
  Luôn visible trong suốt hội thoại
  Nhóm A → hiện ô text ghi
  Nhóm B → chấm điểm thẳng

Nút XÁC NHẬN:
  Chỉ xuất hiện sau khi có ô text (Nhóm A)
  Người dùng có thể sửa trước khi bấm
  Bấm → trigger chấm điểm
```

### KC1 — Hỏi đường (Nhóm A)

```
Người dùng: Người hỏi đường
LLM:        Người biết đường
Ai nói trước: Người dùng
Visual:     Bản đồ
Timer:      Không có

Scene intro:
  [0s]  "Bạn đang đi dạo trên đường phố Nhật Bản..."
  [2s]  "Bạn cần tìm tiệm AB nhưng không biết đường..."
  [4s]  "Bạn nhìn thấy một người đang đứng gần đó..."
  [6s]  "Bạn có thể lại gần và hỏi đường." → enable_mic

Scoring:
  Tiêu chí 1 — Câu mở đầu:          25đ
    すみません + lịch sự đầy đủ:      25đ
    すみません nhưng thiếu lịch sự:  15đ
    Không すみません nhưng lịch sự:  10đ
    Hỏi thẳng không lịch sự:          0đ
  Tiêu chí 2 — Nội dung hỏi rõ:     25đ
  Tiêu chí 3 — Hiểu chỉ đường:      25đ
    (-5đ nếu không cảm ơn trước XONG)
  Tiêu chí 4 — Ghi lại đường đi:    25đ
  Tổng: 100đ

Sau XONG:
  Câu hỏi: "Bạn sẽ đi như thế nào đến tiệm AB?"
  → Người dùng ghi → XÁC NHẬN
  → LLM chấm so với answer_key
```

### KC2 — Chỉ đường (Nhóm B)

```
Người dùng: Người chỉ đường
LLM:        Người hỏi đường
Ai nói trước: LLM "すみません！AB店はどこですか？"
Visual:     Bản đồ để tham khảo
Timer:      Không có

LLM behavior:
  Người dùng chỉ sai → hỏi lại tự nhiên
  Người dùng im → "それから？"
  Tự sửa → phản ứng tự nhiên
  Hiểu đủ → cảm ơn kết thúc

Scoring:
  Tiêu chí 1 — Phản ứng ban đầu:    20đ
  Tiêu chí 2 — Nội dung chỉ đường:  40đ
    4/4 bước đúng: 40đ
    3/4:           30đ
    2/4:           20đ
    1/4:           10đ
  Tiêu chí 3 — Tự sửa khi sai:      20đ
  Tiêu chí 4 — Kết thúc lịch sự:    20đ
  Tổng: 100đ

Sau XONG: Chấm thẳng, không có ô ghi
```

### KC3 — Nhân viên nhận order (Nhóm A)

```
Người dùng: Nhân viên quán
LLM:        Khách hàng
Ai nói trước: Người dùng (bắt buộc — tác phong)
Visual:     Menu đồ uống bên phải
Timer:      3 giây

Timer logic:
  Chào trong 3s → bình thường
  Không chào → LLM tự vào "あのう..."
             → trừ điểm tiêu chí 1

LLM behavior:
  Không được chào → vẫn order, không nhắc
  Được hỏi → order món mục tiêu
  Không được hỏi sau 2 lượt → tự chỉ menu

Scoring:
  Tiêu chí 1 — Chào khách:           20đ
    Trong 3s:    20đ
    Muộn hơn:    10đ
    Không chào:   0đ
  Tiêu chí 2 — Hỏi order lịch sự:   20đ
  Tiêu chí 3 — Xác nhận order:       20đ
  Tiêu chí 4 — Kết thúc lịch sự:    20đ
  Tiêu chí 5 — Ghi lại món làm:      20đ
  Tổng: 100đ

Sau XONG:
  Câu hỏi: "Bạn sẽ làm món gì cho khách?"
  → Người dùng ghi → XÁC NHẬN
  → LLM chấm so với món đã order
```

### KC4 — Khách order đồ uống (Nhóm B)

```
Người dùng: Khách hàng
LLM:        Nhân viên quán
Ai nói trước: LLM "いらっしゃいませ！ご注文はお決まりですか？"
Visual:     Menu để tham khảo
Timer:      Không có
Mục tiêu ẩn: Người dùng không biết trước cần order gì

Scene intro:
  [0s]  "Bạn vừa đến Nhật và muốn thử cà phê..."
  [2s]  "Bạn bước vào một quán nhỏ ấm cúng..."
  [4s]  "Nhân viên nhìn thấy bạn và..."
  → LLM nói trước

LLM behavior:
  Hỏi order tự nhiên
  Order sai → phản ứng tự nhiên, không sửa thẳng
  Hỏi thêm chi tiết (nóng/lạnh, size...)

Scoring:
  Tiêu chí 1 — Phản ứng chào hỏi:      15đ
  Tiêu chí 2 — Order đúng mục tiêu:     35đ
    Đúng hoàn toàn:    35đ
    Gần đúng:          20đ
    Sai hoàn toàn:      5đ
  Tiêu chí 3 — Cách order lịch sự:      25đ
  Tiêu chí 4 — Xử lý LLM hỏi thêm:     25đ
  Tổng: 100đ

Sau XONG: Chấm thẳng, không có ô ghi
```

### JSON structure scenario (template)

```json
{
  "id": "SC01",
  "group": "A",
  "title_vi": "Hỏi đường",
  "level": "N5",
  "user_role": "người hỏi đường",
  "llm_role": "người biết đường",
  "llm_speaks_first": false,
  "timer_seconds": null,
  "visual": {
    "type": "map",
    "image": "maps/SC01.png"
  },
  "scene_intro": [
    {"delay_ms": 0,    "text_vi": "Bạn đang đi dạo trên đường phố Nhật Bản..."},
    {"delay_ms": 2000, "text_vi": "Bạn cần tìm tiệm AB nhưng không biết đường..."},
    {"delay_ms": 4000, "text_vi": "Bạn nhìn thấy một người đang đứng gần đó..."},
    {"delay_ms": 6000, "text_vi": "Bạn có thể lại gần và hỏi đường.",
     "action": "enable_mic"}
  ],
  "opening_evaluation": {
    "enabled": true,
    "criteria": [
      {"name": "Có すみません không", "score": 10},
      {"name": "Câu hỏi có lịch sự không", "score": 10},
      {"name": "Nêu rõ địa điểm không", "score": 5}
    ]
  },
  "goal": {
    "answer_key": [
      "đi thẳng đến đèn đỏ",
      "quẹo trái",
      "đi thẳng đến đèn đỏ tiếp theo",
      "quẹo phải",
      "AB bên tay trái"
    ]
  },
  "after_done": {
    "has_input": true,
    "question_vi": "Bạn sẽ đi như thế nào đến tiệm AB?",
    "score_weight": 25
  },
  "scoring_rubric": [
    {"criteria": "Câu mở đầu",       "weight": 25},
    {"criteria": "Nội dung hỏi",     "weight": 25},
    {"criteria": "Hiểu chỉ đường",   "weight": 25},
    {"criteria": "Ghi lại đường đi", "weight": 25}
  ],
  "llm_system_prompt": "Bạn là người đang đứng trên đường phố. Người dùng sẽ hỏi đường đến AB店. Đáp án đúng: {answer_key}. Chỉ đường tự nhiên theo vai. Nếu người dùng không hiểu: giải thích lại. Chỉ nói tiếng Nhật."
}
```

---

## 12. Giao diện (thông tin cho FE team)

### Màn hình chọn kịch bản

```
┌─────────────────────────────────────────────────────────┐
│  LUYỆN GIAO TIẾP                                        │
├─────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐                    │
│  │  🗺️  KC1     │  │  🗺️  KC2     │                    │
│  │  Hỏi đường  │  │  Chỉ đường  │                    │
│  │  N5 ★☆☆     │  │  N5 ★☆☆     │                    │
│  └──────────────┘  └──────────────┘                    │
│  ┌──────────────┐  ┌──────────────┐                    │
│  │  ☕  KC3     │  │  ☕  KC4     │                    │
│  │  Nhận order │  │  Gọi đồ     │                    │
│  │  N5 ★☆☆     │  │  N5 ★☆☆     │                    │
│  └──────────────┘  └──────────────┘                    │
└─────────────────────────────────────────────────────────┘
```

### Màn hình hội thoại — KC1

```
┌─────────────────────────────────────────────────────────┐
│  Hỏi đường     N5                          [XONG]       │
├───────────────────────────┬─────────────────────────────┤
│  BẢN ĐỒ                  │  HỘI THOẠI                  │
│  ┌─────────────────────┐  │  ┌─────────────────────┐   │
│  │  A ●               │  │  │ 🧑 すみません、      │   │
│  │    ↓               │  │  │    AB店はどこ...     │   │
│  │  🚦←               │  │  └─────────────────────┘   │
│  │    ↓               │  │  ┌─────────────────────┐   │
│  │  🚦↓               │  │  │ 🤖 まっすぐ行って、  │   │
│  │  B ●               │  │  │    左に曲がって...   │   │
│  └─────────────────────┘  │  └─────────────────────┘   │
├───────────────────────────┴─────────────────────────────┤
│  🎤  [========================]  ● Đang nghe...         │
└─────────────────────────────────────────────────────────┘
```

### Màn hình hội thoại — KC3 (có timer)

```
┌─────────────────────────────────────────────────────────┐
│  Nhận order    N5                          [XONG]       │
├───────────────────────────┬─────────────────────────────┤
│  MENU                     │  HỘI THOẠI                  │
│  ┌─────────────────────┐  │  ┌─────────────────────┐   │
│  │ ☕ アイスコーヒー   │  │  │ ⏱️ 3...2...1...     │   │
│  │    450円            │  │  │ Hãy chào khách!     │   │
│  │ ☕ ホットコーヒー   │  │  └─────────────────────┘   │
│  │    400円            │  │  ┌─────────────────────┐   │
│  │ 🍊 オレンジ         │  │  │ 🧑 いらっしゃいませ │   │
│  │    380円            │  │  └─────────────────────┘   │
│  │ 🍵 緑茶             │  │  ┌─────────────────────┐   │
│  │    350円            │  │  │ 🤖 アイスコーヒーを │   │
│  └─────────────────────┘  │  │    ください。        │   │
│                           │  └─────────────────────┘   │
├───────────────────────────┴─────────────────────────────┤
│  🎤  [========================]  ● Đang nghe...         │
└─────────────────────────────────────────────────────────┘
```

### Màn hình sau XONG — Nhóm A

```
┌─────────────────────────────────────────────────────────┐
│  Tốt lắm! Bạn đã hoàn thành hội thoại.                │
├─────────────────────────────────────────────────────────┤
│  Bạn sẽ đi như thế nào đến tiệm AB?                   │
│  ┌───────────────────────────────────────────────────┐  │
│  │  Đi thẳng đến đèn đỏ, quẹo trái...              │  │
│  │                                                   │  │
│  └───────────────────────────────────────────────────┘  │
│  💡 Ghi bằng tiếng Việt hoặc tiếng Nhật đều được      │
│                    ┌─────────────────┐                  │
│                    │   ✓ XÁC NHẬN   │                  │
│                    └─────────────────┘                  │
└─────────────────────────────────────────────────────────┘
```

### Màn hình kết quả kịch bản

```
┌─────────────────────────────────────────────────────────┐
│  KẾT QUẢ — Hỏi đường                                   │
├─────────────────────────────────────────────────────────┤
│              ╔═══════════════════╗                      │
│              ║    72 / 100       ║                      │
│              ║    ★★★☆☆          ║                      │
│              ╚═══════════════════╝                      │
├─────────────────────────────────────────────────────────┤
│  CHI TIẾT TỪNG TIÊU CHÍ                                 │
│  Câu mở đầu       ████████████████░░░░  20/25          │
│  Nội dung hỏi     ████████████████████  25/25          │
│  Hiểu chỉ đường   ████████████░░░░░░░░  15/25          │
│  Ghi lại đường    ████████████░░░░░░░░  12/25          │
├─────────────────────────────────────────────────────────┤
│  ✅ Dùng すみません trước khi hỏi — rất tốt!           │
│  ⚠️  Quên cảm ơn sau khi được chỉ đường               │
│  ⚠️  Ghi thiếu bước cuối — AB bên tay trái            │
├─────────────────────────────────────────────────────────┤
│  ┌─────────────────┐    ┌─────────────────────────┐    │
│  │  🔄 Thử lại     │    │  → Kịch bản tiếp theo   │    │
│  └─────────────────┘    └─────────────────────────┘    │
└─────────────────────────────────────────────────────────┘
```

### Màn hình kết quả từ đơn / câu đơn

```
┌─────────────────────────────────────────────────────────┐
│  KẾT QUẢ                               Điểm: 72/100    │
├──────────────────────┬──────────────────────────────────┤
│  AUDIO MẪU           │  AUDIO CỦA BẠN                  │
│  ▶ [Nghe chuẩn]      │  ▶ [Nghe lại]                   │
├──────────────────────┴──────────────────────────────────┤
│  ĐƯỜNG SÓNG ÂM                                          │
│  Mẫu:  ▁▂▄▇▄▂▁                                        │
│  Bạn:  ▁▁▂▃▂▁▁                                        │
├─────────────────────────────────────────────────────────┤
│  PITCH CONTOUR                                          │
│  Cao │    ╭──╮  ← Mẫu chuẩn                           │
│      │   ╱    ╲___                                     │
│  Thấp│  ╱          ← Của bạn (flat)                    │
│      └────────────                                     │
│        mora1  mora2                                    │
├─────────────────────────────────────────────────────────┤
│  MORA BREAKDOWN                                         │
│  mora 1: み  L → ✅ Đúng                              │
│  mora 2: ず  H → ❌ Sai (cần cao hơn)                 │
├─────────────────────────────────────────────────────────┤
│  NHẬN XÉT                                               │
│  Từ 水 thuộc loại Odaka.                               │
│  Lỗi: Mora 2 chưa đủ cao.                             │
│  💡 Nhấn mạnh mora thứ 2 hơn khi nói.                 │
└─────────────────────────────────────────────────────────┘
```

### Animation notes cho FE

```
Scene intro:   fade in từng dòng theo delay_ms
Hội thoại:     bubble slide in trái (user) / phải (AI)
Timer KC3:     countdown đỏ, biến mất khi user chào
Score:         count up animation
Progress bar:  fill animation trái sang phải
```

---

## 13. Thứ tự làm việc

```
Bước 1 — Cleanup (không code feature mới):           ✅ DONE (tag: v-cleanup)
  - Xóa file theo mục 9
  - Move tests → /tests/unit/ và /tests/integration/
  - Move docs → /docs/
  - Tạo cấu trúc thư mục theo mục 8

Bước 2 — Routers mới:                                ✅ DONE
  - word_practice.py, sentence_practice.py (stub 503)
  - scenario_practice.py, admin.py
  - Cập nhật main.py

Bước 3 — Conversation service:                       ✅ DONE
  - conversation_service.py (Ollama, KC1–KC4)
  - Scene intro + timer + opening evaluation
  - Scoring tổng hợp sau XONG

Bước 4 — Reference audio:                            ✅ DONE (script sẵn sàng)
  - generate_reference_audio.py đã tạo
  - VOICEVOX script có sẵn
  ⚠️  CẦN CHẠY: PYTHONPATH=backend python3 backend/scripts/generate_reference_audio.py
      (VOICEVOX phải đang chạy ở localhost:50021)

Bước 5 — Bug fixes:                                  ✅ DONE
  - ML silent exception → đã thêm logger.warning
  - model_path → relative path đã fix
  ⚠️  CẦN CHẠY: PYTHONPATH=backend python3 backend/scripts/fix_model_paths.py (1 lần)

Bước 6 — Segmentation + Sentence pipeline:           ✅ DONE (72.7% accuracy)
  - fugashi + unidic-lite
  - segmentation_service.py, sentence_analysis_service.py
  - Bi-LSTM + CRF training script
  - sentence_practice.py chuyển từ 503 sang thật

Bước 7 — Continual learning:                         ✅ DONE
  - retraining_worker.py (check mỗi 10 phút, trigger khi ≥50 samples)
  - training_data_pool tích lũy từ user thật
  - model_registry versioning
  - Admin retrain endpoint

Bước 8 — Cập nhật API_CONTRACTS.md:                  ✅ DONE (758 dòng)
  - 22 endpoints đầy đủ
  - FE Integration Guide
  - Error codes table

Frontend:                                             ✅ DONE (57 files, 6,947 dòng)
  - Vite + React + TypeScript + Tailwind v4
  - 8 pages, 15+ components, 5 services, 2 hooks
  - Build 0 errors, dev server localhost:5173

Fix profile/ASR/503:                                  ✅ DONE
  - GET/PUT /api/v1/users/profile
  - GET /api/v1/users/progress, /history
  - POST /api/v1/asr/upload (inline Whisper cho scenario mic)
  - SentencePractice: banner vàng khi 503
```

### Việc còn lại (chưa thực thi)

```
□ Chạy generate_reference_audio.py
    Yêu cầu: VOICEVOX đang chạy ở localhost:50021
    Lệnh: PYTHONPATH=backend python3 backend/scripts/generate_reference_audio.py
    Kết quả: 677 file WAV upload lên MinIO/reference/

□ Chạy fix_model_paths.py
    Lệnh: PYTHONPATH=backend python3 backend/scripts/fix_model_paths.py
    Chạy 1 lần sau khi deploy lần đầu

□ Test KC2 scenario đầy đủ
    - Kiểm tra LLM scoring theo rubric 4 tiêu chí
    - Kiểm tra session cleanup sau khi XONG

□ Thu thêm audio learner → retrain sentence model
    (người dùng tự làm — xem mục 15)

□ Viết báo cáo đồ án
    (người dùng tự làm — xem mục 15)
```

---

## 14. Quy tắc bất biến — KHÔNG VI PHẠM

### Quy tắc kiến trúc (QUAN TRỌNG NHẤT)

```
A1. Đơn vị trung tâm là SCENARIO SESSION, không phải câu đơn lẻ.
    Mọi evaluation phải gắn với session_id + turn_index.

A2. Prosody chạy INLINE sau ASR mỗi turn.
    KHÔNG tạo màn hình riêng, KHÔNG tạo endpoint riêng cho prosody.

A3. Sentence type PHẢI suy luận từ conversation context.
    Rule-based (か-ending, F0 slope) chỉ là fallback.
    KHÔNG để rule cứng là nguồn quyết định duy nhất.

A4. Turn khác analysis thì phải vì context/role/reference khác.
    KHÔNG để turn 1 và turn 2 khác nhau vì code path khác nhau.

A5. Word Practice và Sentence Practice:
    Giữ code (tái sử dụng nội bộ nếu cần).
    KHÔNG expose như feature chính trong UI.
    KHÔNG link từ Navbar / Home.
```

### Quy tắc không được làm

```
B1. KHÔNG tạo flow chọn câu riêng lẻ làm sản phẩm chính.
B2. KHÔNG làm prosody module đứng độc lập ngoài scenario.
B3. KHÔNG thiết kế UI khiến user phải đi qua sentence/word practice.
B4. KHÔNG để sentence type phụ thuộc hoàn toàn rule-based cứng.
B5. KHÔNG mô tả XGBoost/CNN/BiLSTM là core model trong báo cáo.
    Chúng là baseline/experimental/deprecated.
B6. KHÔNG làm WebSocket, voice cloning, real-time streaming.
B7. KHÔNG dùng cloud API — LLM = Ollama local.
B8. KHÔNG silent ML exception — phải log warning.
B9. KHÔNG phá dữ liệu DB cũ khi refactor.
    Ưu tiên migration an toàn.
```

### Quy tắc kỹ thuật

```
C1.  Sau mỗi thay đổi: báo cáo đã đổi gì / ảnh hưởng gì / rủi ro gì
C2.  KHÔNG sửa asr_service.py và feature_service.py
C3.  DolphinSOE giữ placeholder 3.0, có comment TODO
C4.  Tất cả feedback text = tiếng Việt
C5.  UUID: model_dump(mode="json")
C6.  DB query: .first() không .one()
C7.  feature_vector JSONB: (record.feature_vector or {}).get("key", default)
C8.  KHÔNG re-compute F0 trong visualization — đọc từ DB
C9.  Model deploy: evaluate trên held-out test set trước khi is_active=true
C10. Audio Quality Pipeline chạy TRƯỚC khi audio vào bất kỳ model nào
C11. Prosody model: KHÔNG fine-tune Wav2Vec2, chỉ frozen embeddings
C12. Prosody score: 0-1 continuous, KHÔNG discrete class
```

### Thứ tự ưu tiên khi có xung đột

```
1. Đúng với mục tiêu: scenario-based conversation evaluation
2. Đúng với flow: turn-level semantic + prosody
3. Giữ thay đổi tối thiểu nhưng hệ thống thống nhất
4. Code cũ có thể tái dùng nội bộ, không expose sai chỗ
```

---

## 15. Phân chia việc

### Claude Code làm

```
- Tất cả implementation theo bước 1-8
- conversation_service.py
- segmentation_service.py
- sentence_analysis_service.py
- retraining_worker.py
- Tất cả routers mới
- generate_reference_audio.py
- Bi-LSTM + CRF training script
- Bug fixes
- Cập nhật API_CONTRACTS.md
```

### Người dùng tự làm (KHÔNG giao Claude Code)

```
- Đọc confusion matrix → giải thích pattern lỗi
- Quyết định threshold + justify bằng data
- Chọn và LOCK held-out test set 1,000 samples
- Viết 4 persona profiles cho báo cáo
- Viết error analysis 10-15 failure cases
- Viết Limitations & Future Work
- Verify OJAD annotations trên 50 câu mẫu
- Giải thích tại sao Bi-LSTM+CRF không phải Transformer
- Thu thập audio thật từ người học
  (20 câu × 15 người = 300 audio)
```

---

## 16. Cách bắt đầu mỗi session

```bash
# Bước 1: Xem trạng thái
git log --oneline -5
git status

# Bước 2: Đọc thứ tự làm việc (mục 13)
# Đang ở bước nào?

# Bước 3: Đọc file liên quan trước khi code
# Báo cáo những gì thấy TRƯỚC khi viết code
```

---

## 17. Changelog

| Ngày | Thay đổi |
|------|---------|
| 2026-04-27 | Tạo CLAUDE.md từ audit thực tế |
| 2026-04-27 | Thêm full scenario design + UI mockup |
| 2026-04-27 | Thêm cấu trúc thư mục + API contracts + thứ tự refactor |
```

## 18. Git Convention

Tất cả commit message: tiếng Việt
Tác giả: Thái An

Format:
  git commit --author="Thái An <Thaianpct@gmail.com>" -m "nội dung tiếng Việt"

Ví dụ:
  git commit -m "sửa: kết nối ASR vào kịch bản chat"
  git commit -m "thêm: endpoint profile người dùng"
  git commit -m "hoàn thành: giai đoạn 2 phân tích từ + particle"

Prefix:
  thêm:      feature mới
  sửa:       bug fix
  hoàn thành: workstream/milestone xong
  cập nhật:  update existing feature
  dọn dẹp:   refactor/cleanup
  tài liệu:  docs only
---
Nhiệm vụ: Setup và build toàn bộ Frontend từ đầu.

BƯỚC 0 — Init project:
  cd vào thư mục frontend/
  npm create vite@latest . -- --template react-ts
  npm install
  npm install axios react-router-dom recharts zustand
  npm install -D tailwindcss postcss autoprefixer
  npx tailwindcss init -p

  Cấu hình tailwind.config.js:
    content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"]

  Tạo .env:
    VITE_API_BASE_URL=http://localhost:8000

BƯỚC 1 — Cấu trúc thư mục:
  frontend/src/
    pages/
      auth/
        LoginPage.tsx
        RegisterPage.tsx
        ChangePasswordPage.tsx
      practice/
        WordPracticePage.tsx
        SentencePracticePage.tsx
      scenario/
        ScenarioSelectPage.tsx
        ScenarioPlayPage.tsx
        ScenarioResultPage.tsx
      admin/
        AdminDashboardPage.tsx
      HomePage.tsx
      ProfilePage.tsx
    components/
      layout/
        Navbar.tsx
        ProtectedRoute.tsx
      practice/
        AudioRecorder.tsx
        WaveformChart.tsx
        PitchContourChart.tsx
        MoraBreakdownTable.tsx
        ScoreDisplay.tsx
        FeedbackBox.tsx
      scenario/
        SceneIntro.tsx
        ChatBubble.tsx
        ScenarioVisual.tsx
        TimerCountdown.tsx
      ui/
        Button.tsx
        Input.tsx
        Card.tsx
        LoadingSpinner.tsx
        Toast.tsx
    services/
      authService.ts
      wordPracticeService.ts
      sentencePracticeService.ts
      scenarioService.ts
      adminService.ts
      apiClient.ts
    store/
      authStore.ts
      practiceStore.ts
    hooks/
      useRecorder.ts
      usePoll.ts
    types/
      auth.ts
      practice.ts
      scenario.ts
    App.tsx
    main.tsx

BƯỚC 2 — apiClient.ts:
  Axios instance với baseURL = import.meta.env.VITE_API_BASE_URL
  Request interceptor: thêm Authorization: Bearer {token}
    token lấy từ localStorage key "access_token"
  Response interceptor: 401 → redirect /login

BƯỚC 3 — Auth:
  authStore.ts (zustand):
    user, token, isAuthenticated
    login(), logout(), register()

  LoginPage.tsx:
    Form: email + password
    Submit → POST /auth/login
    Lưu token vào localStorage + store
    Redirect → /

  RegisterPage.tsx:
    Form: email + password + displayName
    Select jlptLevel: N5/N4/N3
    Submit → POST /auth/register → auto login

  ProtectedRoute.tsx:
    Wrap route, check isAuthenticated
    Chưa login → redirect /login

BƯỚC 4 — App.tsx routing:
  / → HomePage (protected)
  /login → LoginPage
  /register → RegisterPage
  /practice/word → WordPracticePage (protected)
  /practice/sentence → SentencePracticePage (protected)
  /scenarios → ScenarioSelectPage (protected)
  /scenarios/:id/play → ScenarioPlayPage (protected)
  /profile → ProfilePage (protected)
  /admin → AdminDashboardPage (protected)

BƯỚC 5 — HomePage:
  Navbar: Logo "日本語 AI" + links + user avatar + logout
  3 feature cards:
    🎤 Luyện từ đơn → /practice/word
    📝 Luyện câu đơn → /practice/sentence
    💬 Luyện kịch bản → /scenarios
  Chào user: "Xin chào, {displayName}!"

BƯỚC 6 — WordPracticePage (Screen A):

  useRecorder hook:
    startRecording(): dùng MediaRecorder API
    stopRecording(): trả về Blob WAV
    isRecording: boolean

  usePoll hook:
    usePoll(fn, interval, stopCondition)
    Gọi fn mỗi interval ms cho đến khi stopCondition true

  Upload section:
    Input: word (漢字), reading (かな)
    Nút 🎤 Nhấn để nói / ■ Dừng
    Hiện waveform realtime khi đang record (Canvas)
    Sau stop: auto upload multipart/form-data
    Loading spinner khi đang xử lý
    Poll GET /status mỗi 2s → đến COMPLETED

  Result section (hiện sau khi có result):
    Row 1: 2 audio players (mẫu vs của bạn)
    Row 2: Waveform comparison (2 lines SVG/Canvas)
    Row 3: Pitch contour (Recharts LineChart)
      data: pitch_contour.user + pitch_contour.reference
      XAxis: time_ms, YAxis: f0_hz
      2 Line: màu #3B82F6 (mẫu) + #F97316 (bạn)
    Row 4: Mora breakdown table
      columns: Mora | Chuẩn | Bạn | Kết quả
      ✅ / ❌ icon
    Row 5: Score lớn (number + màu)
      ≥80: text-green-500
      60-79: text-yellow-500
      <60: text-red-500
    Row 6: Feedback box
      main_error, correction_tip, example, encouragement
    Row 7: Feedback buttons 👍 👎
      POST /api/v1/word-practice/{audio_id}/feedback

BƯỚC 7 — ScenarioSelectPage:
  GET /api/v1/scenarios/
  Grid 2x2: 4 cards KC1-KC4
  Card: icon + title_vi + level badge + mô tả ngắn
  KC1/KC2: icon 🗺️, KC3/KC4: icon ☕
  Click → /scenarios/{id}/play

BƯỚC 8 — ScenarioPlayPage (Screen B):

  State machine: "intro" | "chat" | "input" | "result"

  State "intro":
    SceneIntro component:
      Nhận scene_intro[] array
      Fade in từng dòng theo delay_ms
      Dòng cuối action=enable_mic → hiện nút Bắt đầu
    KC3: TimerCountdown component (3 giây đỏ)

  State "chat":
    Layout 2 cột:
      Trái (40%): ScenarioVisual
        type=map: hiện <img> bản đồ
        type=menu: hiện danh sách items với giá
      Phải (60%): Chat area
        ChatBubble[] list (scroll to bottom auto)
        Nếu llm_opening_line có → hiện bubble AI đầu tiên
    Bottom: AudioRecorder + nút XONG
    Flow mỗi lượt:
      Nhấn mic → record → stop
      → ASR: POST /upload-audio-async với file
      → Poll status → COMPLETED
      → Lấy transcript từ GET /analysis/{id}
      → POST /scenarios/sessions/{id}/chat
        body: {message: transcript, audio_id: audio_id}
      → Hiện reply bubble
    Nút XONG → check after_done.has_input

  State "input" (Nhóm A):
    Hiện câu hỏi from after_done.question_vi
    Textarea để ghi
    Nút XÁC NHẬN → POST /done với user_input
    → State "result"

  State "result":
    ScoreDisplay: số lớn + sao ★
    Progress bars từng tiêu chí (animate)
    Nhận xét ✅ ⚠️
    overall_feedback_vi
    2 nút: Thử lại | Chọn kịch bản khác

BƯỚC 9 — ProfilePage:
  GET /api/v1/users/profile → hiện thông tin
  Form edit: displayName, jlptLevel
  PUT /api/v1/users/profile → save
  Link đổi mật khẩu → ChangePasswordPage
  GET /api/v1/users/progress → BarChart 7 ngày

BƯỚC 10 — AdminDashboardPage:
  GET /api/v1/admin/stats → cards tổng quan
  GET /api/v1/admin/model-registry → table
  Nút Retrain → confirm dialog → POST /api/v1/admin/retrain
  GET /api/v1/admin/users → table users

BƯỚC 11 — SentencePracticePage:
  Giống WordPracticePage nhưng:
    Input: textarea cho câu dài
    Result: hiện từng token màu xanh/đỏ
    Click token → tooltip chi tiết mora
    Dùng endpoint: /api/v1/sentence-practice/

YÊU CẦU CHUNG:
  Màu chủ đạo: #3B82F6 (blue-500 Tailwind)
  Tất cả text tiếng Việt
  Loading spinner mọi chỗ chờ API
  Error toast khi API fail
  Responsive: mobile + desktop
  TypeScript strict — không dùng any

THỰC HIỆN:
  Làm tuần tự Bước 0 → 11
  Sau mỗi Bước: báo cáo ngắn gọn
  Nếu gặp lỗi: fix ngay, không bỏ qua
  Sau Bước 5 (HomePage xong): chạy npm run dev
  verify app load được rồi mới tiếp tục
  Dừng lại sau Bước 11, báo cáo tổng thể

# ═══════════════════════════════════════════════
# NÂNG CẤP HỆ THỐNG (đang thực hiện — 2026-05)
# ═══════════════════════════════════════════════
# > Last updated: 2026-05-20

## 19. Trạng thái thực tế hiện tại

```
✅ DONE:
  - Backend FastAPI đầy đủ
  - Frontend React 57 files
  - Audio Quality Pipeline (hoàn thành)
  - Kịch bản KC1-KC4 (hoàn thành)
  - Admin Dashboard (xem mục 28)
  - ML Visualization (xem mục 28)

❌ ĐÃ BỎ:
  - Word Practice (luyện từ đơn)
    → Xóa khỏi navbar và Home
    → Giữ code nhưng không expose
  - Sentence Practice standalone
    → Thay bằng Prosody Analysis
       tích hợp trong kịch bản

🔄 ĐANG LÀM:
  - Prosody Deviation Estimation
    (tích hợp vào kịch bản)
  - Data pipeline JSUT + CV
    (filter + pseudo-label)

🔴 CHƯA LÀM:
  - Train MLP Regression
  - Integration vào kịch bản
  - Frontend ProsodyReport
  - Viết báo cáo
```

---

## 20. Dataset mới đã download

```
JSUT (Japanese speech corpus):
  Đường dẫn: /path/to/jsut_ver1.1/
  basic5000/ — 5000 câu, WAV 48kHz mono
  transcript_utf8.txt — transcript tiếng Nhật
  Mục đích: Train Model 2 (sentence intonation)
  License: Creative Commons BY 4.0

Common Voice Japanese v25.0:
  Đường dẫn: /path/to/cv-corpus-25.0.../ja/
  clips/ — 584,432 file MP3
  validated.tsv — metadata + sentence text
  Mục đích: Train Model 2 (filter voiced-ending sentences)
  License: CC0 (public domain)
```

---

## 21. Prosody Analysis — Design chốt

### Bài toán

```
Tên chính xác:
  "AI-assisted prosody deviation estimation"

KHÔNG phải: "chấm phát âm toàn năng"
LÀ: Đo độ lệch prosody của người học
    so với native reference
Output: Score 0-1 continuous (regression)
        KHÔNG phải discrete class
```

### Tại sao bỏ Sentence Practice standalone

```
Thiếu ngữ cảnh → label ambiguous
"flat câu thường" = đúng hay sai?
→ Không biết nếu không có context

Kịch bản có context rõ ràng:
→ Biết sentence type từ transcript
→ F0 analysis meaningful hơn
```

### Pipeline mỗi turn trong kịch bản

```
Audio
  → Audio Quality Check (đã có)
  → Whisper ASR → transcript
  → Sentence type detection
    (question/statement từ transcript)
  → F0 extraction:
      librosa.pyin
      Z-score normalize per utterance
      Median filter (kernel=5)
      Resample 100 frames
  → DTW vs JSUT reference contour
    (sentence-type representative)
  → Frozen Wav2Vec2 embeddings (768-dim)
  → MLP Regression → score 0-1
  → Confidence estimation
  → Lưu vào Redis session
```

### Model architecture

```
Base: rinna/japanese-wav2vec2-base
      (đã verify tồn tại trên HF)

Frozen Wav2Vec2 encoder:
  Không fine-tune
  Chỉ extract 768-dim embeddings
  Lý do: ~6,500 samples không đủ
         cho full fine-tune

MLP Regression:
  Input: embeddings(768)
         + F0 contour(100)
         + pause_ratio, energy,
           duration_ratio, voiced_ratio
         = 872 dim
  Hidden: Linear(872→256) ReLU Dropout(0.3)
          Linear(256→64) ReLU Dropout(0.2)
  Output: Linear(64→1) Sigmoid → 0-1
  Loss: HuberLoss (robust với outliers)
  Device: M3 Pro MPS
```

### Label strategy (Pseudo-label)

```
Label features (KHÔNG dùng làm model input):
  DTW_similarity × 0.40
  slope_score × 0.30
  contour_correlation × 0.20
  rhythm_norm × 0.10

Model input features (KHÁC với label):
  Wav2Vec2 embeddings (768)
  Raw F0 contour (100 frames)
  pause_ratio, energy, duration, voiced_ratio

Lý do tách: Giảm pseudo-label leakage
Acknowledge trong báo cáo
```

### Reference bank (JSUT + CV)

```
File: backend/data/prosody_data/jsut_references.json
question_reference: mean F0 contour 100 frames (từ CV, 374 câu)
statement_reference: mean F0 contour 100 frames (từ JSUT, 400 câu)

Note: JSUT gần như không có câu hỏi (2/5000)
→ question_reference lấy từ CV (374 câu hỏi)
```

### Confidence estimation

```
confidence = f(
  SNR, voiced_ratio, RMS,
  ASR avg_logprob, no_speech_prob
)
Nếu confidence < 0.5:
→ Flag: "Kết quả có thể không chính xác"
```

### Output sau /done trong kịch bản

```json
{
  "overall_prosody_score": 0.0,
  "per_turn": [
    {
      "turn": 1,
      "transcript": "string",
      "sentence_type": "question|statement",
      "score": 0.0,
      "confidence": 0.0,
      "f0_user": [],
      "f0_reference": [],
      "feedback_vi": "string"
    }
  ],
  "feedback_summary": "string"
}
```

### Wording trong báo cáo

```
✅ ĐÚNG:
  "AI-assisted prosody deviation
   estimation system"
❌ SAI:
  "model đánh giá intonation
   chính xác như người Nhật"
```

### Limitations (ghi rõ)

```
- Pseudo ground truth
  (không có human MOS annotation)
- Reference là sentence-type level
  không phải per-sentence
- Leakage mềm giữa label và F0 input
- JSUT câu hỏi rất ít (2/5000)
  → CV là nguồn chính cho question
```

---

## 22. Data đã xử lý

### Datasets

```
JSUT ver1.1:
  Path: backend/data/jsut_ver1.1/
  Filtered: 402 samples
    (2 Q + 400 S, voiced-ending, ≤25 ký tự)
  F0 extracted + Z-score normalized + 100 frames
  File: backend/data/prosody_data/jsut_metadata.json

Common Voice Japanese 25.0:
  Path: backend/data/cv-corpus-25.0-2026-03-09/ja/
  Filtered: 1,605 samples
    (374 Q + 1,231 S)
  F0 extracted + normalized
  File: backend/data/prosody_data/cv_metadata.json

Learner audio:
  Path: backend/data/raw_audio/learner/
  Metadata: backend/data/collected_audio_metadata.json
  148 audio, người Việt học tiếng Nhật N5/N4/N3
```

### Reference contours

```
File: backend/data/prosody_data/jsut_references.json
question_reference:  100 frames (nguồn: CV 374 câu hỏi)
statement_reference: 100 frames (nguồn: JSUT 400 câu thường)
```

### Dataset tổng hợp (sau pseudo-label)

```
File: backend/data/prosody_data/dataset.json
Status: CHƯA TẠO (Bước 3)
Target: ~2,500 samples
  Native (JSUT+CV): label 0.65-0.90
  Learner (augmented): label 0.10-0.40
```

---

## 23. Audio Quality Pipeline (đã hoàn thành)

```
File: backend/app/services/audio_quality_service.py
Tests: tests/unit/test_audio_quality.py — 6/6 pass
Commit: 11658ff

Detect 8 loại lỗi:
  TOO_SHORT (< 0.3s) → SEVERE, reject
  TOO_LONG (> 30s) → SEVERE, reject
  HIGH_NOISE (SNR < 5dB) → SEVERE, reject
  MODERATE_NOISE (SNR < 15dB) → MODERATE, fix
  TOO_QUIET (RMS < 0.005) → MODERATE, fix
  CLIPPING (max > 0.99) → SEVERE, reject
  ECHO (RT60 > 0.5s) → MODERATE, fix
  SAMPLE_RATE_MISMATCH → MINOR, auto-fix
  COMPRESSION_ARTIFACT → MINOR

Auto-fix: noisereduce + normalize + trim + resample 16kHz

Tích hợp vào:
  POST /api/v1/asr/upload (context="scenario")
  POST /api/v1/word-practice/upload (context="word")
  POST /api/v1/sentence-practice/upload (context="sentence")

HTTP 422 với feedback_vi khi audio bị từ chối.
Frontend hiện toast error từ feedback_vi.

LIMITATION: SNR estimation dùng first-100ms làm noise floor.
Nếu user bắt đầu nói ngay lập tức → underestimate SNR.
```

---

## 24. Quy tắc mới (bổ sung vào mục 14)

```
17. Audio Quality Pipeline phải chạy TRƯỚC khi audio
    vào bất kỳ model nào.
    check_and_preprocess_audio() trong mọi endpoint nhận audio.

18. KHÔNG train model với synthetic data nữa.
    Phải dùng real audio (VOICEVOX/JSUT/Common Voice).
    Ghi rõ data source trong model_registry.

19. Model mới phải evaluate trên held-out set thật
    TRƯỚC KHI set is_active=true trong model_registry.
    Không deploy model chỉ dựa vào training accuracy.

20. Wav2Vec2 model lưu dạng HuggingFace format:
    backend/data/models/wav2vec2_accent_v1/
    Không dùng .pkl hay .pt cho Wav2Vec2.

21. XGBoost v1 (.pkl) có bug version mismatch với XGBoost ≥3.0.
    Chỉ dùng accent_xgb_v2.json (native XGBoost JSON format).
    KHÔNG load accent_xgb_v1.pkl trong code mới.

22. Prosody model: KHÔNG fine-tune Wav2Vec2.
    Chỉ extract frozen embeddings.
    Tránh overfit với ~6,500 samples.

23. Label features ≠ Model input features.
    DTW/slope/corr/rhythm: chỉ cho label.
    KHÔNG đưa vào model input.

24. Prosody score: 0-1 continuous.
    KHÔNG phải discrete class.
    KHÔNG claim "đúng/sai tuyệt đối".

25. Confidence < 0.5 → flag kết quả.
    Hiện warning cho người dùng.
    KHÔNG trả score không tin cậy
    mà không có cảnh báo.
```

---

## 27. Kiến trúc đúng — để AI coding agent không hiểu sai

### Vấn đề lịch sử

CLAUDE.md cũ mô tả "3 chức năng: Word / Sentence / Scenario" → AI agent
tự suy luận thành 3 pipeline độc lập → tách service, tách DB, tách API.
Kết quả: Prosody không biết đặt vào đâu, được tạo thành module thứ 4.

### Cách đọc đúng

```
KHÔNG phải:                    MÀ LÀ:
  Word Practice                  Speaking Session
  Sentence Practice        →     ├── Conversation Engine
  Scenario Practice              ├── Semantic Evaluator
  Prosody Module                 ├── Prosody Evaluator
                                 └── Feedback Generator
```

### Nguyên tắc khi implement

```
1. Mỗi turn người dùng nói = 1 đơn vị phân tích:
   transcript + semantic_score + prosody_score + confidence

2. Prosody chạy INLINE sau ASR, KHÔNG tạo endpoint riêng.
   Kết quả lưu vào Redis session, trả về khi /done.

3. Sentence type detection dùng conversation context:
   - LLM vừa hỏi → user reply = statement
   - User dùng か/? cuối câu = question
   Context ưu tiên hơn F0 slope rule.

4. Word Practice và Sentence Practice:
   - Giữ code (không xóa)
   - Không expose trong UI / không link từ Navbar
   - Không implement feature mới cho 2 module này

5. "Prosody Evaluator" = prosody_service.py
   Chạy sau mỗi ASR turn, không phải sau /done.
   Output: {score: 0-1, confidence: 0-1, f0_user, f0_reference, feedback_vi}
```

### Turn data schema (Redis session)

```python
prosody_turns = [
    {
        "turn":          int,
        "transcript":    str,
        "sentence_type": "question" | "statement",
        "score":         float,   # 0-1
        "confidence":    float,   # 0-1
        "f0_user":       list,    # 100 frames
        "f0_reference":  list,    # 100 frames
        "feedback_vi":   str,
    }
]
```

### /done response schema (mục tiêu)

```json
{
  "conversation_score": 82,
  "prosody_score": 71,
  "overall_score": 77,
  "per_turn": [
    {
      "turn": 1,
      "transcript": "すみません、Libraryはどこですか？",
      "sentence_type": "question",
      "semantic_ok": true,
      "prosody_score": 0.68,
      "confidence": 0.82,
      "feedback_vi": "Ngữ điệu câu hỏi tốt, giọng lên cuối câu."
    }
  ],
  "overall_feedback_vi": "..."
}
```

---

## 28. Admin Interface (đã hoàn thành)

### Trang và route

```
/admin     → AdminDashboardPage   (AdminRoute — chỉ isAdmin=true)
/admin/ml  → MLVisualizationPage  (AdminRoute — chỉ isAdmin=true)
```

Admin được xác định qua `ADMIN_EMAILS` trong config:
```
ADMIN_EMAILS = "admin@example.com,thaianpct@gmail.com"
```
JWT trả `isAdmin: true` → Navbar hiện link ⚙️ Admin.

---

### AdminDashboardPage — 3 sections

**Section 1: Stats tổng quan** (`GET /api/v1/admin/stats`)
```
total_users, total_audio_records,
avg_score, active_sessions
```

**Section 2: Model Registry** (`GET /api/v1/admin/model-registry`)
```
Bảng liệt kê tất cả model đã train:
  model_type, version, accuracy,
  training_samples, is_active,
  confusion_matrix (nếu có)

Model descriptions cứng trong UI:
  prosody_mlp    → Wav2Vec2 + MLP regression (đang build)
  accent_xgb     → ĐÃ BỎ, 99.9% data leakage
  accent_cnn     → ĐÃ BỎ, 26.4% real held-out
  sentence_bilstm → ĐÃ BỎ, 50% label noise
```

Nút **Retrain** → `POST /api/v1/admin/retrain` (confirm dialog trước).

**Section 3: User list** (`GET /api/v1/admin/users?limit=20`)
```
email, display_name, jlpt_level, created_at
```

---

### MLVisualizationPage — ML insights

`GET /api/v1/admin/prosody-stats` trả:
```json
{
  "total_sessions": int,
  "avg_prosody_score": float,
  "score_distribution": [...],
  "top_errors": [...]
}
```

Hiển thị: biểu đồ phân phối score, error patterns.

---

### Lưu ý khi sửa Admin

```
1. AdminRoute wrap → chỉ cần check user?.isAdmin trong component
2. adminService.ts là client duy nhất gọi /api/v1/admin/*
3. Không thêm admin endpoint mới nếu không cần thiết
4. Model descriptions trong AdminDashboardPage.tsx
   phải update khi thêm/bỏ model
```

---

## 26. Việc còn lại

```
✅ DONE — Tất cả code hoàn chỉnh:
  - Audio Quality Pipeline
  - Prosody MLP (statement, r=0.286, gap=0.123)
  - Question Contour Evaluator (rule-based)
  - Kịch bản KC1-KC4
  - Prosody per-turn integration (fire-and-forget)
  - Frontend ProsodyReport (F0 chart + per-turn)
  - Admin ML Visualization

□ Test end-to-end (xem docs/TESTING_GUIDE.md)
□ Viết báo cáo đồ án
□ Nộp
```

---

## 25. Git tags thực tế

```
v0-baseline
v1-complete
v2-complete
v3-complete
v4-complete
v5-fixes
v6-complete
v7-complete
v8-complete
v-frontend-complete
v-retrain-v2          ← XGBoost v2 + CNN eval
v-scenarios-complete
v-hybrid-intonation   ← F0 slope + ka-ending
[tag tiếp theo]       ← sau khi Wav2Vec2 train xong
v-final-cleanup       ← cleanup scripts + testing guide
```

---

## 27. Cấu trúc scripts

```
backend/scripts/
  active (còn dùng):
    generate_reference_audio.py  ← cần VOICEVOX
    fix_model_paths.py           ← chạy 1 lần sau deploy
    ingest_kanjium.py            ← giữ làm reference
    prepare_sentence_training_data.py
    train_sentence_model_v2.py

  archive/ (đã dùng xong):
    filter_jsut.py
    filter_cv.py
    acoustic_relabel.py
    analyze_features.py
    deep_analyze_features.py
    generate_pseudo_labels.py
    extract_embeddings.py
    test_wav2vec2_m3.py
    compute_model_metrics.py
    train_xgb_v2.py
    process_collected_audio.py
    README.md  ← danh sách output của từng script

backend/ml/ (training):
  train_prosody_mlp.py  ← prosody MLP (done, kết quả lưu trong models/)
```
