# AI-Speaking Benchmark Suite

Bộ benchmark định lượng để xác định root cause của lỗi hệ thống sau **một lần chạy**.

## Cấu trúc

```
benchmarks/
  metrics.py               CER, WER, normalize text JP
  adapters.py              ASRRunner (faster-whisper), LLMRunner (ollama) — lazy import
  checks.py                keyword pass/fail, hallucination detection
  datasets.py              load case files, resolve audio paths
  asr_benchmark.py         [1] ASR — CER/WER per model
  prompt_benchmark.py      [2] Prompt — success rate, detect corrupted prompts
  model_benchmark.py       [3] Model — compare Qwen variants
  hallucination_benchmark.py [4] Hallucination rate
  scenario_benchmark.py    [5] Scenario end-to-end success rate
  report.py                tổng hợp → SYSTEM EVALUATION REPORT + Root Cause Ranking
  run_all.py               CLI entrypoint
  cases/                   JSON case files (bạn chỉnh/thêm dễ dàng)
  tests/                   unit tests (không cần GPU/Ollama)
```

## Chạy

```bash
cd backend

# Tất cả benchmarks
python -m benchmarks.run_all --suite all

# Chỉ một số suites
python -m benchmarks.run_all --suite asr,prompt

# Xuất file
python -m benchmarks.run_all --suite all --out report.txt --json report.json

# Quiet mode (không in per-case)
python -m benchmarks.run_all --suite scenario --quiet
```

## Unit tests (không cần Ollama/Whisper)

```bash
cd backend
python -m pytest benchmarks/tests/ -v
```

## 5 Benchmark

### 1. ASR (`asr_benchmark.py`)
- Input: `cases/asr_manifest.json` — list `{audio, expected}`
- Chạy nhiều Whisper model (`base`, `large-v3`)
- Output: CER/WER per model + per file
- Thêm audio: bỏ WAV vào `backend/test_audio/audio/`, thêm entry vào manifest

### 2. Prompt (`prompt_benchmark.py`)
- Input: `cases/prompt_variants.json`
- So sánh prompt live (từ SC0x.json) vs prompt sạch
- Output: success rate per prompt → **phát hiện prompt bị hỏng**
- `current_prompt: "live_SC01"` = prompt đang dùng thật

### 3. Model (`model_benchmark.py`)
- Input: `cases/model_bench.json`
- Giữ prompt + context cố định, đổi LLM model
- Output: success rate per model
- Thêm model: thêm vào `model_list` trong JSON

### 4. Hallucination (`hallucination_benchmark.py`)
- Input: `cases/hallucination_cases.json`
- User hỏi địa điểm ngoài bản đồ → kỳ vọng `わかりません`
- Output: hallucination rate %

### 5. Scenario (`scenario_benchmark.py`)
- Input: `cases/scenario_cases.json`
- End-to-end conversation turns theo KC1–KC4
- Bypass ASR (text input) → isolate LLM/prompt error
- Output: success rate per scenario + overall

## Root Cause Ranking

```
Root Cause Ranking
  1. Prompt         40.0%  ████████
  2. Hallucination  35.0%  ███████
  3. ASR            25.0%  █████
```

Heuristic: mỗi layer đóng góp lỗi tương ứng với khoảng cách so với mức tốt nhất.
Normalize về 100%. **Không phải statistical attribution — là diagnostic tool.**

## Thêm test cases

Mỗi file JSON trong `cases/` độc lập và dễ chỉnh:

```json
// scenario_cases.json — thêm case mới
{
  "user": "右折してください。",
  "expected_intent": "follow_direction",
  "expected_keywords": ["はい", "わかりました"],
  "must_not_contain": ["左折しますか"]
}
```

Target: 50 conversation × 5 scenario = 250 cases.
