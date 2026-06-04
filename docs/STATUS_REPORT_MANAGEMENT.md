# Báo Cáo Tình Trạng Dự Án — AI Speaking Analytics

> Ngày cập nhật: 08/05/2026 | Dựa trên kết quả test thực tế (34/34 passed)
> Kính gửi: Ban Giám Đốc

---

## Tóm tắt (Executive Summary)

**AI Speaking Analytics** là ứng dụng giúp người học tiếng Nhật cải thiện phát âm bằng trí tuệ nhân tạo.

Người dùng thu âm giọng nói → ứng dụng **phân tích phát âm đến cấp độ từng âm tiết (mora)**, **chấm điểm tổng hợp** và **đưa ra phản hồi cụ thể bằng tiếng Việt**.

**Tình trạng hiện tại:**
- Back-end: **hoàn chỉnh** (WS0–WS6, 34 unit tests pass)
- Front-end: **có sẵn** nhiều trang UI, nhưng cần tích hợp hoàn chỉnh với pitch analysis pipeline
- Module chat AI: **vẫn là mock** (keyword matching, chưa LLM thật)

---

## Dự án làm được gì?

```
Người học nói: "いちど" (ichido - một lần)
                    ↓
         Hệ thống phân tích
                    ↓
    Kết quả:  Điểm phát âm: 47.9/100
              Lỗi: Phát âm theo kiểu "bằng phẳng" (heiban)
                   nhưng từ này cần "xuống ở mora 3" (odaka)
              Gợi ý: "Hãy bắt đầu thấp, lên cao ở âm thứ 2,
                      rồi xuống từ âm thứ 3"
```

---

## Tiến độ thực tế (08/05/2026)

```
Back-end Core (WS0)       ████████████████████  100%
Feature Extraction (WS1)  ████████████████████  100%
Pitch Accent Engine (WS2) ████████████████████  100%
Hybrid Scoring (WS3)      ████████████░░░░░░░░   60%  (dolphin + fluency còn placeholder)
LLM Feedback (WS4)        ████████████████████  100%
Visualization (WS5)       ████████████████████  100%
ML Hybrid Layer (WS6)     ████████████████████  100%  (XGBoost + CNN, synthetic data)
Front-end UI              ████████████░░░░░░░░   60%  (pages có nhưng pitch flow chưa đầy đủ)
Chat AI (LLM thật)        ░░░░░░░░░░░░░░░░░░░░    0%  ← mock keyword matching
```

---

## Những tính năng đã hoàn thiện

| Tính năng | Trạng thái | Ghi chú |
|-----------|------------|---------|
| Nhận dạng giọng nói (ASR) | ✅ | faster-whisper base, ~145MB model |
| Phân tích trọng âm pitch | ✅ | PYIN + 5 rules + ML fusion (WS6) |
| Từ điển thanh điệu | ✅ | 677 từ N5/N4 từ kanjium |
| Chấm điểm tổng hợp | ⚠️ | Pitch + ASR chính xác; Dolphin = 50.0 cứng; Fluency = proxy |
| Phản hồi AI | ✅ | Ollama qwen2.5:3b + template fallback |
| Trực quan hóa | ✅ | Waveform, F0 contour, mora timeline, error highlights |
| ML Hybrid Layer | ✅ | XGBoost (acc 99.9%) + CNN (acc 80.9%) — trained on synthetic data |
| Kịch bản học tập | ✅ | Scenarios N5/N4, session management |
| Chat AI hội thoại | ⚠️ | MOCK: keyword matching, điểm random |
| Theo dõi tiến độ | ✅ | 7 ngày, cache Redis 60s |
| Đăng nhập / Đăng ký | ✅ | JWT 30 phút (bcrypt) |
| Frontend UI | ⚠️ | Nhiều trang có sẵn, pitch flow cần hoàn thiện |
| Docker Compose | ✅ | Backend + 5 workers + DB + MinIO + Redis |
| Unit tests | ✅ | 34/34 pass (không cần DB/services) |

---

## Cách hệ thống hoạt động

```
NGƯỜI DÙNG                    HỆ THỐNG                         AI/MODEL
    │                             │                                │
    │──── Tải lên file âm thanh ──►│                               │
    │                             │──── Chuyển âm thành chữ ──────►│ Whisper (local)
    │                             │◄─── Transcript tiếng Nhật ─────│
    │                             │                                │
    │                             │──── Trích đặc trưng âm thanh ──►│ Librosa
    │                             │──── Tra từ điển 677 từ ─────────►│ pitch_patterns
    │                             │──── Phân tích H/L từng mora ────►│ Rule Engine
    │                             │──── ML fusion (nếu rule yếu) ───►│ XGBoost + CNN
    │                             │──── Tính điểm tổng hợp ─────────►│ Công thức
    │                             │                                │
    │                             │──── Tạo nhận xét tiếng Việt ──►│ Qwen (local Ollama)
    │                             │                                │
    │◄─── Điểm + Phản hồi + Chart─│                                │
```

---

## Hệ thống chấm điểm

| Yếu tố | Trọng số | Thực trạng |
|--------|----------|------------|
| **Trọng âm (Pitch)** | 40% | ✅ Chính xác |
| **Chất lượng giọng (Dolphin)** | 30% | ⚠️ Placeholder 50.0 — chưa có model |
| **Lưu loát (Fluency)** | 20% | ⚠️ Proxy speech_rate — chưa composite |
| **Độ rõ (ASR Confidence)** | 10% | ✅ Từ avg_logprob Whisper |

---

## Rủi ro và lưu ý

| Rủi ro | Mức độ | Hiện trạng |
|--------|--------|------------|
| Chat AI là mock | **Cao** | Cần tích hợp LLM thật (Claude/Ollama) |
| Dolphin + Fluency là placeholder | **Cao** | Điểm thành phần chưa chính xác |
| ML models train 100% synthetic data | **Trung bình** | Chưa test với audio người thật |
| Từ điển chỉ N5/N4 (677 từ) | **Thấp** | Đủ cho MVP; cần N3/N2 sau |
| Không có retry khi worker fail | **Thấp** | Job mất nếu worker crash |

---

## Bước tiếp theo đề xuất

1. **Ngay lập tức**: Thay chat_service.py từ mock → gọi LLM thật (Ollama/Claude)
2. **Tiếp theo**: Hoàn thiện FE pitch flow (upload → poll → trigger pitch → hiển thị kết quả)
3. **Sau đó**: Tích hợp model Dolphin thực cho chất lượng giọng
4. **Dài hạn**: Thu âm thật cho training data; mở rộng từ điển N3/N2/N1

---

*Tài liệu kỹ thuật chi tiết: `docs/SYSTEM_DESIGN.md`*
*Hướng dẫn chạy: `RUN_AND_TEST.md`*
*Hướng dẫn dev mới: `SETUP_FOR_NEW_DEV.md`*
