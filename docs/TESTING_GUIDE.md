# Testing Guide — AI Speaking Analytics

## 1. Khởi động hệ thống

### Infrastructure
```bash
cd "/Users/thaian/AI Speaking Analytics"
docker compose up -d
# Verify
curl http://localhost:8000/health/deep
# Expected: {"database":"ok","redis":"ok","minio":"ok"}
```

### Ollama
```bash
ollama serve
ollama list
# Cần thấy: qwen2.5:3b
```

### VOICEVOX
```bash
# Chạy VOICEVOX app
curl http://localhost:50021/version
# Expected: "0.25.2"
```

### Workers
```bash
cd "/Users/thaian/AI Speaking Analytics"
PYTHONPATH=backend python3 backend/workers/asr_worker.py &
PYTHONPATH=backend python3 backend/workers/feature_worker.py &
PYTHONPATH=backend python3 backend/workers/pitch_worker.py &
PYTHONPATH=backend python3 backend/workers/scoring_worker.py &
PYTHONPATH=backend python3 backend/workers/feedback_worker.py &
```

### Backend + Frontend
```bash
# Terminal 1
PYTHONPATH=backend uvicorn app.main:app \
  --host 0.0.0.0 --port 8000 --reload

# Terminal 2
cd frontend && npm run dev
```

---

## 2. Test Auth

| Test | URL | Expected |
|------|-----|----------|
| Register | POST /auth/register | 200, token |
| Login | POST /auth/login | 200, token |
| Me | GET /auth/me | 200, user info |
| Admin login | admin@example.com / Admin1234 | is_admin=true |

---

## 3. Test Kịch bản + Prosody

### KC4 — Khách order (test prosody)
```
1. Đăng nhập
2. Vào Kịch bản → KC4
3. Xem scene intro
4. LLM chào: "いらっしゃいませ！"
5. Nhấn mic → nói câu order
   Ví dụ: "コーヒーをください"
6. Chờ LLM reply
7. Nói 2-3 lượt nữa
8. Nhấn XONG
9. Xem kết quả:
   ✅ total_score có giá trị
   ✅ criteria_scores hiển thị
   ✅ prosody_report hiện (nếu có audio)
   ✅ F0 chart 2 đường (cam + xanh)
```

### KC1 — Hỏi đường
```
1. Vào KC1
2. Xem bản đồ (hiện điểm đứng + điểm đến)
3. Nói câu hỏi đường
4. LLM chỉ đường
5. Nhấn XONG
6. Điền đường đi vào ô text
7. Nhấn XÁC NHẬN
8. Xem kết quả
```

### KC2 — Chỉ đường
```
1. Vào KC2
2. Xem bản đồ HIỆN
3. LLM hỏi đường trước
4. Chỉ đường cho LLM
5. Nhấn XONG
6. Xem kết quả
```

### KC3 — Nhân viên nhận order
```
1. Vào KC3
2. Timer 3 giây đỏ xuất hiện
3. Nói câu chào trong 3 giây
4. LLM order đồ uống
5. Xác nhận order
6. Nhấn XONG
7. Điền món vào ô text
8. Nhấn XÁC NHẬN
9. Xem kết quả
```

---

## 4. Test Audio Quality

```bash
PYTHONPATH=backend python3 -c "
from app.services.audio_quality_service import AudioQualityChecker
checker = AudioQualityChecker()

import glob
files = glob.glob(
  'backend/data/raw_audio/learner/**/*.wav',
  recursive=True
)[:3]
for f in files:
  r = checker.check(f)
  print(f'{f}: ok={r.is_acceptable}')
  for i in r.issues:
    print(f'  {i.type}: {i.severity}')
"
```

---

## 5. Test Prosody Service trực tiếp

```bash
PYTHONPATH=backend python3 -c "
from app.services.prosody_service import ProsodyService

svc = ProsodyService()

import glob
files = glob.glob('backend/data/raw_audio/learner/**/*.wav', recursive=True)
if not files:
    print('No learner audio found')
else:
    with open(files[0], 'rb') as f:
        audio_bytes = f.read()

    result = svc.analyze(
        audio_bytes=audio_bytes,
        transcript='どこに行きますか'
    )
    print('Score:', result['score'])
    print('Type:', result['sentence_type'])
    print('Method:', result['method'])
    print('Confidence:', result['confidence'])
    print('Feedback:', result['feedback_vi'])
"
```

---

## 6. Test Admin

```
1. Đăng nhập admin@example.com
2. Vào Admin Dashboard
3. Xem ML Visualization
   ✅ Tab Từ đơn: scatter, confusion matrix
   ✅ Tab Câu đơn: F0 slope distribution
4. Xem Model Registry
   ✅ prosody_mlp v1 is_active=true
```

---

## 7. Checklist trước khi báo cáo

```
□ Docker services running
□ Ollama + qwen2.5:3b available
□ VOICEVOX running (nếu cần generate audio)
□ All workers running
□ Backend health/deep = all ok
□ Frontend build 0 errors (npm run build)
□ KC1-KC4 chạy được end-to-end
□ Prosody report hiện trong KC3/KC4
□ Admin dashboard accessible
□ ML Visualization có data
```

---

## 8. Known Limitations

```
1. Prosody fire-and-forget:
   Nếu user nhấn XONG quá nhanh sau turn cuối
   → prosody_turns có thể chưa kịp append
   → prosody_report = null
   Giải pháp: chờ 2-3 giây sau turn cuối

2. Question prosody = rule-based:
   Không dùng ML cho câu hỏi.
   Justified by data analysis:
   learner pitch_range > native (inverted gap)
   khi dùng DTW/corr làm label.

3. Pseudo ground truth:
   Không có human MOS annotation.
   Acknowledge trong báo cáo.

4. JSUT câu hỏi = 2/5000:
   question_reference lấy từ Common Voice (374 câu).
   Ít representative hơn statement.

5. Statement prosody Pearson r = 0.286:
   Sau khi fix label leakage (bỏ F0 khỏi input).
   Documented trong ablation_results.json.
   Native mean=0.674, Learner mean=0.551, Gap=0.123.

6. user_daily_stats = 0 rows:
   /users/progress trả [] là đúng behavior.
   Không có worker ghi vào bảng này.
```

---

## 9. Legacy Database Tables

Các bảng sau tồn tại trong DB nhưng
không có data (0 rows) và không được
dùng trong code hiện tại:

| Bảng | Rows | Lý do giữ |
|------|------|-----------|
| event_logs | 0 | Defined in db_models.py |
| learning_sessions | 0 | Old scenario system |
| scenarios | 0 | Replaced by JSON files |
| session_messages | 0 | Replaced by Redis |

Kịch bản hiện tại dùng Redis thay vì DB.
Các bảng này safe to ignore.

`user_daily_stats`: 0 rows vì chưa có
worker ghi vào. `/users/progress` trả `[]`
là đúng behavior.
