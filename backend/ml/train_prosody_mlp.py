"""
train_prosody_mlp.py

Train MLP Regression cho prosody deviation estimation (statement sentences).
Question sentences dùng QuestionContourEvaluator riêng.

Yêu cầu trước khi chạy:
  1. dataset_v2.json đã tạo
  2. embeddings.json đã extract (extract_embeddings.py)

Chạy:
  cd "/Users/thaian/AI Speaking Analytics"
  PYTHONPATH=backend python3 backend/ml/train_prosody_mlp.py
"""

import json
import numpy as np
import torch
import torch.nn as nn
from pathlib import Path
from torch.utils.data import Dataset, DataLoader
from sklearn.model_selection import train_test_split
from scipy.stats import pearsonr

BASE = Path(__file__).resolve().parent.parent

EMBED_DIM    = 1024
ACOUSTIC_DIM = 4   # pause_ratio, energy_mean, duration_ratio, voiced_ratio
INPUT_DIM    = EMBED_DIM + ACOUSTIC_DIM  # 1028 — F0 bỏ: tạo label leakage (r=0.9964)


# ─── Dataset ──────────────────────────────────────────────────────────────────

class ProsodyDataset(Dataset):
    def __init__(self, samples: list, embeddings: dict):
        self.samples    = samples
        self.embeddings = embeddings

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, idx):
        s   = self.samples[idx]
        emb = self.embeddings[s["id"]]          # 1024-dim
        acoustic = [
            s.get("pause_ratio",    0.1),
            s.get("energy_mean",    0.5),
            s.get("duration_ratio", 1.0),
            s.get("voiced_ratio",   0.6),
        ]
        x = torch.tensor(emb + acoustic, dtype=torch.float32)
        y = torch.tensor(s["pseudo_label"], dtype=torch.float32)
        return x, y


# ─── Model ────────────────────────────────────────────────────────────────────

class ProsodyMLP(nn.Module):
    def __init__(self, input_dim: int = 1028):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, 256),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(256, 64),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(64, 1),
            nn.Sigmoid(),
        )

    def forward(self, x):
        return self.net(x).squeeze(-1)


# ─── Train ────────────────────────────────────────────────────────────────────

def get_scores(model, sample_list, embeddings, device):
    scores = []
    model.eval()
    for s in sample_list:
        if s["id"] not in embeddings:
            continue
        emb      = embeddings[s["id"]]
        acoustic = [
            s.get("pause_ratio",    0.1),
            s.get("energy_mean",    0.5),
            s.get("duration_ratio", 1.0),
            s.get("voiced_ratio",   0.6),
        ]
        x = torch.tensor([emb + acoustic], dtype=torch.float32).to(device)
        with torch.no_grad():
            scores.append(model(x).item())
    return scores


def train():
    # ── Load ──────────────────────────────────────────────────────────────────
    dataset    = json.loads((BASE / "data/prosody_data/dataset_v2.json").read_text())
    embeddings = json.loads((BASE / "data/prosody_data/embeddings.json").read_text())

    # Statement only, must have embedding + label
    samples = [
        s for s in dataset
        if s["sentence_type"] == "statement"
        and s["id"] in embeddings
        and s.get("pseudo_label") is not None
    ]
    print(f"Statement samples with embedding: {len(samples)}")

    # ── Split 70/15/15 ────────────────────────────────────────────────────────
    train_s, temp_s = train_test_split(samples, test_size=0.30, random_state=42)
    val_s,  test_s  = train_test_split(temp_s,  test_size=0.50, random_state=42)
    print(f"Train={len(train_s)}  Val={len(val_s)}  Test={len(test_s)}")

    train_loader = DataLoader(ProsodyDataset(train_s, embeddings), batch_size=32, shuffle=True)
    val_loader   = DataLoader(ProsodyDataset(val_s,   embeddings), batch_size=32)
    test_loader  = DataLoader(ProsodyDataset(test_s,  embeddings), batch_size=32)

    # ── Device ────────────────────────────────────────────────────────────────
    if torch.backends.mps.is_available():
        device = torch.device("mps")
    elif torch.cuda.is_available():
        device = torch.device("cuda")
    else:
        device = torch.device("cpu")
    print(f"Device: {device}")

    # ── Model + optimizer ─────────────────────────────────────────────────────
    model     = ProsodyMLP(1028).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=0.01)
    criterion = nn.HuberLoss(delta=0.1)

    model_path = BASE / "data/models/prosody_mlp_v1.pt"
    model_path.parent.mkdir(parents=True, exist_ok=True)

    best_val_loss   = float("inf")
    patience        = 10
    patience_count  = 0

    # ── Training loop ─────────────────────────────────────────────────────────
    for epoch in range(100):
        model.train()
        train_losses = []
        for x, y in train_loader:
            x, y = x.to(device), y.to(device)
            loss = criterion(model(x), y)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            train_losses.append(loss.item())

        model.eval()
        val_losses, val_preds, val_true = [], [], []
        with torch.no_grad():
            for x, y in val_loader:
                x, y = x.to(device), y.to(device)
                pred = model(x)
                val_losses.append(criterion(pred, y).item())
                val_preds.extend(pred.cpu().numpy())
                val_true.extend(y.cpu().numpy())

        val_loss = np.mean(val_losses)
        val_corr, _ = pearsonr(val_true, val_preds)

        if (epoch + 1) % 10 == 0:
            print(f"Epoch {epoch+1:3d} | Train: {np.mean(train_losses):.4f} "
                  f"| Val: {val_loss:.4f} | Corr: {val_corr:.4f}")

        if val_loss < best_val_loss:
            best_val_loss  = val_loss
            patience_count = 0
            torch.save(model.state_dict(), str(model_path))
        else:
            patience_count += 1
            if patience_count >= patience:
                print(f"Early stop at epoch {epoch + 1}")
                break

    # ── Test evaluation ───────────────────────────────────────────────────────
    model.load_state_dict(torch.load(str(model_path), map_location=device))
    model.eval()

    test_preds, test_true = [], []
    with torch.no_grad():
        for x, y in test_loader:
            x, y = x.to(device), y.to(device)
            pred = model(x)
            test_preds.extend(pred.cpu().numpy())
            test_true.extend(y.cpu().numpy())

    test_corr, _ = pearsonr(test_true, test_preds)
    test_loss = nn.HuberLoss(delta=0.1)(
        torch.tensor(test_preds), torch.tensor(test_true)
    ).item()

    native_scores  = get_scores(model, [s for s in test_s if s["source"] != "learner"], embeddings, device)
    learner_scores = get_scores(model, [s for s in test_s if s["source"] == "learner"], embeddings, device)

    n_mean = float(np.mean(native_scores))  if native_scores  else 0.0
    l_mean = float(np.mean(learner_scores)) if learner_scores else 0.0

    print(f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
TEST RESULTS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Test HuberLoss : {test_loss:.4f}
Test Pearson r : {test_corr:.4f}

Model score gap (test set):
  Native  : {n_mean:.3f} ± {np.std(native_scores) if native_scores else 0:.3f}  (N={len(native_scores)})
  Learner : {l_mean:.3f} ± {np.std(learner_scores) if learner_scores else 0:.3f}  (N={len(learner_scores)})
  Gap     : {n_mean - l_mean:.3f}

Pearson r > 0.4 → model học được signal
Gap > 0.10      → model phân biệt native vs learner
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
""")

    results = {
        "model":          "prosody_mlp_v1",
        "base_model":     "jonatasgrosman/wav2vec2-large-xlsr-53-japanese",
        "input_dim":      INPUT_DIM,
        "test_huber_loss": test_loss,
        "test_pearson_r": test_corr,
        "native_mean":    n_mean,
        "learner_mean":   l_mean,
        "gap":            n_mean - l_mean,
        "training_samples": len(train_s),
    }
    results_path = BASE / "data/models/prosody_mlp_results.json"
    results_path.write_text(json.dumps(results, indent=2))
    print(f"Results saved → {results_path}")


if __name__ == "__main__":
    train()
