"""
extract_embeddings.py

Extract frozen Wav2Vec2 embeddings cho statement samples trong dataset_v2.json.
Output: backend/data/prosody_data/embeddings.json  {id: [768 floats]}

Chỉ statement samples (question dùng rule evaluator, không cần embedding).
Resume-safe: bỏ qua id đã có trong output file.
"""

import json
import sys
import numpy as np
import librosa
import torch
from pathlib import Path
from transformers import Wav2Vec2Model, Wav2Vec2FeatureExtractor

BASE   = Path(__file__).resolve().parent.parent
DATA   = BASE / "data"
OUT    = DATA / "prosody_data" / "embeddings.json"
MODEL  = "jonatasgrosman/wav2vec2-large-xlsr-53-japanese"


def resolve_path(wav_path: str) -> Path:
    p = Path(wav_path)
    return p if p.is_absolute() else DATA / wav_path


def main():
    # ── Device ──────────────────────────────────────────────────────────────
    if torch.backends.mps.is_available():
        device = torch.device("mps")
    elif torch.cuda.is_available():
        device = torch.device("cuda")
    else:
        device = torch.device("cpu")
    print(f"Device: {device}")

    # ── Load model (frozen) ──────────────────────────────────────────────────
    print(f"Loading {MODEL} ...")
    feature_extractor = Wav2Vec2FeatureExtractor.from_pretrained(MODEL)
    model = Wav2Vec2Model.from_pretrained(MODEL)
    model.eval()
    model = model.to(device)
    print("Model loaded. Parameters frozen (eval mode, no_grad).")

    # ── Load dataset ─────────────────────────────────────────────────────────
    dataset = json.loads((DATA / "prosody_data/dataset_v2.json").read_text())
    statements = [d for d in dataset if d["sentence_type"] == "statement"]
    print(f"Statement samples: {len(statements)}")

    # ── Resume: load existing embeddings ────────────────────────────────────
    if OUT.exists():
        embeddings = json.loads(OUT.read_text())
        print(f"Resuming — {len(embeddings)} already extracted.")
    else:
        embeddings = {}

    # ── Extract ──────────────────────────────────────────────────────────────
    skipped = 0
    errors  = 0

    for i, sample in enumerate(statements):
        sid = sample["id"]

        if sid in embeddings:
            continue  # already done

        wav_path = resolve_path(sample["wav_path"])
        if not wav_path.exists():
            errors += 1
            continue

        try:
            y, sr = librosa.load(str(wav_path), sr=16000, duration=5.0)
            inputs = feature_extractor(
                y, sampling_rate=16000,
                return_tensors="pt", padding=True
            )
            inputs = {k: v.to(device) for k, v in inputs.items()}

            with torch.no_grad():
                outputs = model(**inputs)

            # Mean pooling over time dimension → 768-dim vector
            emb = outputs.last_hidden_state.mean(dim=1).squeeze().cpu().numpy()
            embeddings[sid] = emb.tolist()

        except Exception as e:
            errors += 1
            print(f"  ERROR {sid}: {e}", file=sys.stderr)
            continue

        # Progress every 100 samples + checkpoint save
        done = len(embeddings)
        if done % 100 == 0:
            OUT.write_text(json.dumps(embeddings, ensure_ascii=False))
            pct = done / len(statements) * 100
            print(f"  [{done}/{len(statements)}] {pct:.1f}%  errors={errors}")

    # ── Final save ───────────────────────────────────────────────────────────
    OUT.write_text(json.dumps(embeddings, ensure_ascii=False))

    size_mb = OUT.stat().st_size / 1024 / 1024
    sample_dim = len(next(iter(embeddings.values()))) if embeddings else 0

    print(f"""
┌──────────────────────────────────────────────┐
│  Embeddings extracted                        │
│  Total: {len(embeddings):5d}  errors={errors:3d}  skipped={skipped:3d}  │
│  File:  {size_mb:5.1f} MB                           │
│  Dim:   {sample_dim}                              │
│  Saved → data/prosody_data/embeddings.json   │
└──────────────────────────────────────────────┘
""")


if __name__ == "__main__":
    main()
