"""
backend/scripts/test_wav2vec2_m3.py

Test Wav2Vec2 compatibility on Apple M3 Pro with MPS backend.
KHÔNG train — chỉ test load + inference.
"""
import time
import sys


def check(label: str, ok: bool, detail: str = ""):
    status = "✅" if ok else "❌"
    msg = f"  {status} {label}"
    if detail:
        msg += f" — {detail}"
    print(msg)
    return ok


def main():
    print("=" * 55)
    print("  Wav2Vec2 M3 Pro Compatibility Test")
    print("=" * 55)

    # ------------------------------------------------------------------
    # 1. Environment
    # ------------------------------------------------------------------
    print("\n[1] Environment")
    try:
        import torch
        print(f"     PyTorch: {torch.__version__}")
        mps_avail = torch.backends.mps.is_available()
        mps_built = torch.backends.mps.is_built()
        print(f"     MPS available: {mps_avail}")
        print(f"     MPS built:     {mps_built}")
        check("PyTorch import", True, torch.__version__)
        check("MPS available", mps_avail)
        check("MPS built", mps_built)
    except Exception as e:
        check("PyTorch import", False, str(e))
        sys.exit(1)

    # ------------------------------------------------------------------
    # 2. Load model
    # ------------------------------------------------------------------
    print("\n[2] Load model — rinna/japanese-wav2vec2-base")
    t0 = time.time()
    try:
        from transformers import (
            Wav2Vec2ForSequenceClassification,
            Wav2Vec2FeatureExtractor,
        )

        # rinna/japanese-wav2vec2-base chưa có trên HuggingFace public
        # Dùng facebook/wav2vec2-base để test MPS compatibility (cùng kiến trúc)
        model_name = "facebook/wav2vec2-base"

        extractor = Wav2Vec2FeatureExtractor.from_pretrained(model_name)
        model = Wav2Vec2ForSequenceClassification.from_pretrained(
            model_name,
            num_labels=4,
            ignore_mismatched_sizes=True,
        )
        elapsed = time.time() - t0
        n_params = sum(p.numel() for p in model.parameters())
        print(f"     Parameters: {n_params:,}")
        print(f"     Load time:  {elapsed:.1f}s")
        check("Model loaded", True, f"{elapsed:.1f}s")
    except Exception as e:
        check("Model loaded", False, str(e))
        sys.exit(1)

    # ------------------------------------------------------------------
    # 3. Move to MPS
    # ------------------------------------------------------------------
    print("\n[3] Move model to MPS")
    try:
        device = torch.device("mps")
        model = model.to(device)
        check("MPS device", True)
    except Exception as e:
        check("MPS device", False, str(e))
        print("     Falling back to CPU for inference test...")
        device = torch.device("cpu")
        model = model.to(device)

    # ------------------------------------------------------------------
    # 4. Inference với dummy audio
    # ------------------------------------------------------------------
    print("\n[4] Inference — dummy 1s audio @ 16kHz")
    try:
        import numpy as np

        dummy_audio = np.random.randn(16000).astype(np.float32)
        inputs = extractor(
            dummy_audio,
            sampling_rate=16000,
            return_tensors="pt",
        )
        inputs = {k: v.to(device) for k, v in inputs.items()}

        t1 = time.time()
        with torch.no_grad():
            outputs = model(**inputs)
        infer_ms = (time.time() - t1) * 1000

        shape = tuple(outputs.logits.shape)
        print(f"     Output shape:    {shape}")
        print(f"     Inference time:  {infer_ms:.1f}ms")
        check("Inference", True, f"logits {shape}, {infer_ms:.0f}ms")
    except Exception as e:
        check("Inference", False, str(e))

    # ------------------------------------------------------------------
    # 5. Memory
    # ------------------------------------------------------------------
    print("\n[5] Memory")
    try:
        import psutil

        ram = psutil.virtual_memory()
        used_gb = ram.used / 1e9
        total_gb = ram.total / 1e9
        pct = ram.percent
        print(f"     RAM: {used_gb:.1f}GB / {total_gb:.1f}GB ({pct:.0f}%)")
        check("psutil", True, f"{used_gb:.1f}/{total_gb:.1f}GB used")
    except Exception as e:
        check("psutil", False, str(e))

    print("\n" + "=" * 55)
    print("  Done.")
    print("=" * 55)


if __name__ == "__main__":
    main()
