"""Histopathology engine (PRD module 1): BreakHis benign vs malignant with ResNet18 and Grad-CAM.

CPU-friendly design (no GPU on this laptop):
  1. A pretrained ResNet18 (ImageNet) turns every image into 512 numbers (frozen backbone).
     Training images get one extra colour-jittered copy (stain robustness).
  2. A linear PyTorch head is trained on those numbers (train/validation curves recorded),
     the best epoch is chosen on the validation patients.
  3. Feature scaling is folded into the final layer, giving one ordinary ResNet18 for
     inference and Grad-CAM.
Splits are by PATIENT (no patient appears in two splits), as required by PRD FR-4.
"""
from __future__ import annotations

import base64
import io
import os
import re
import threading
import time
from typing import Callable

import numpy as np
import pandas as pd

from ...config import DATA_DIR, MODELS_DIR, PROCESSED_DIR, RANDOM_SEED

os.environ.setdefault("TORCH_HOME", str(MODELS_DIR / "pretrained"))   # keep weights inside the project

import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402
from PIL import Image  # noqa: E402
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score, precision_score, recall_score,  # noqa: E402
                             roc_auc_score)
from torchvision import models, transforms  # noqa: E402

BREAKHIS_ROOT = DATA_DIR / "histopathology" / "BreaKHis_v1" / "histology_slides" / "breast"
NAME_RE = re.compile(r"SOB_(?P<cls>[BM])_(?P<sub>[A-Z]+)-(?P<year>\d+)-(?P<pid>[^-]+)-(?P<mag>\d+)-(?P<seq>\d+)\.png$")
SUBTYPES = {"A": "adenosis", "F": "fibroadenoma", "PT": "phyllodes tumour", "TA": "tubular adenoma",
            "DC": "ductal carcinoma", "LC": "lobular carcinoma", "MC": "mucinous carcinoma", "PC": "papillary carcinoma"}
UNCERTAIN_BAND = (0.35, 0.65)
IMAGE_HEIGHT = 160          # 224 was measured at ~3 img/s on this laptop's CPU; 160 is ~1.8x faster
JITTER_SHARE = 0.3          # share of training images that also get a colour-jittered copy
NORMALISE = transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
torch.set_num_threads(os.cpu_count() or 4)   # benchmark: all logical cores was fastest


# ---------------------------------------------------------------- data index + patient split
def index_breakhis() -> pd.DataFrame:
    rows = []
    for p in BREAKHIS_ROOT.rglob("*.png"):
        m = NAME_RE.search(p.name)
        if m:
            rows.append({"path": str(p), "label": int(m["cls"] == "M"), "subtype": SUBTYPES.get(m["sub"], m["sub"]),
                         "patient": f"{m['sub']}-{m['year']}-{m['pid']}", "magnification": f"{m['mag']}X"})
    if not rows:
        raise FileNotFoundError("BreakHis images not found. Run scripts/download_data.ps1.")
    return pd.DataFrame(rows).sort_values("path").reset_index(drop=True)


def patient_split(df: pd.DataFrame, seed: int = RANDOM_SEED, frac=(0.6, 0.2, 0.2)) -> pd.DataFrame:
    """Each patient goes to exactly one of train/val/test, stratified by benign/malignant."""
    rng = np.random.default_rng(seed)
    split = {}
    for label in (0, 1):
        pats = sorted(df.loc[df["label"] == label, "patient"].unique())
        rng.shuffle(pats)
        n_tr = int(round(frac[0] * len(pats)))
        n_va = int(round(frac[1] * len(pats)))
        for i, p in enumerate(pats):
            split[p] = "train" if i < n_tr else "val" if i < n_tr + n_va else "test"
    df = df.copy()
    df["split"] = df["patient"].map(split)
    return df


# ---------------------------------------------------------------- model pieces
def backbone() -> torch.nn.Module:
    net = models.resnet18(weights=models.ResNet18_Weights.IMAGENET1K_V1)
    net.fc = torch.nn.Identity()
    return net.eval()


def load_rgb(path_or_bytes) -> Image.Image:
    img = Image.open(io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, (bytes, bytearray)) else path_or_bytes)
    return img.convert("RGB")


FIXED_SIZE = (243, IMAGE_HEIGHT)   # BreakHis fields are ~700 x 460 px; a few differ by a few pixels


def to_tensor(img: Image.Image, fixed: bool = False) -> torch.Tensor:
    """Keep the whole field of view. Training batches need one exact size (fixed=True);
    a single uploaded image keeps its own aspect ratio at IMAGE_HEIGHT px height."""
    if fixed:
        size = FIXED_SIZE
    else:
        w, h = img.size
        size = (max(32, round(w * IMAGE_HEIGHT / h)), IMAGE_HEIGHT)
    return NORMALISE(transforms.functional.to_tensor(img.resize(size, Image.BILINEAR)))


JITTER = transforms.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.2, hue=0.04)


_JITTER_LOCK = threading.Lock()


def _load_for_model(args: tuple[str, int | None]) -> torch.Tensor:
    path, jitter_seed = args
    img = load_rgb(path)
    if jitter_seed is not None:
        with _JITTER_LOCK:   # torch's random generator is shared by all threads
            torch.manual_seed(jitter_seed)
            img = JITTER(img)
    return to_tensor(img, fixed=True)


@torch.no_grad()
def extract(net, paths: list[str], jitter: bool, progress, start: float, span: float, label: str) -> np.ndarray:
    """Images are opened by 4 threads while the model works on the previous batch (opening was a bottleneck).
    Results are cached on disk, keyed by the exact image list and settings, so re-runs are fast."""
    import hashlib
    from concurrent.futures import ThreadPoolExecutor
    key = hashlib.sha1("|".join([*paths, str(jitter), str(FIXED_SIZE), str(RANDOM_SEED)]).encode()).hexdigest()[:16]
    cache = PROCESSED_DIR / "histo_feature_cache" / f"{key}.npy"
    if cache.exists():
        progress(start + span, f"{label}: loaded from cache")
        return np.load(cache)
    feats, batch = [], []
    jobs_in = [(p, RANDOM_SEED + i if jitter else None) for i, p in enumerate(paths)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, tensor in enumerate(pool.map(_load_for_model, jobs_in)):
            batch.append(tensor)
            if len(batch) == 32 or i == len(paths) - 1:
                feats.append(net(torch.stack(batch)).numpy())
                batch = []
                progress(start + span * (i + 1) / len(paths), f"{label}: {i + 1}/{len(paths)} images")
    out = np.vstack(feats).astype(np.float32)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.save(cache, out)
    return out


def _metrics(y: np.ndarray, p: np.ndarray) -> dict:
    pred = (p >= 0.5).astype(int)
    return {"accuracy": float(accuracy_score(y, pred)), "precision": float(precision_score(y, pred, zero_division=0)),
            "recall": float(recall_score(y, pred, zero_division=0)), "f1": float(f1_score(y, pred, zero_division=0)),
            "roc_auc": float(roc_auc_score(y, p)) if len(np.unique(y)) == 2 else None,
            "confusion_matrix": confusion_matrix(y, pred, labels=[0, 1]).tolist(), "n": int(len(y))}


# ---------------------------------------------------------------- training
def train(progress: Callable[[float, str], None], job_id: str, epochs: int = 60) -> dict:
    t0 = time.time()
    progress(1, "Indexing BreakHis images")
    df = patient_split(index_breakhis())
    net = backbone()
    tr, va, te = (df[df["split"] == s].reset_index(drop=True) for s in ("train", "val", "test"))

    jit = tr.sample(frac=JITTER_SHARE, random_state=RANDOM_SEED)
    x_tr = extract(net, tr["path"].tolist(), False, progress, 3, 45, "Features, training images")
    x_tr_j = extract(net, jit["path"].tolist(), True, progress, 48, 14, "Features, colour-jittered copies")
    x_va = extract(net, va["path"].tolist(), False, progress, 62, 13, "Features, validation images")
    x_te = extract(net, te["path"].tolist(), False, progress, 75, 13, "Features, test images")

    progress(88, "Training the classification layer")
    xtrain = np.vstack([x_tr, x_tr_j])
    ytrain = np.concatenate([tr["label"].to_numpy(), jit["label"].to_numpy()])
    mu, sd = xtrain.mean(0), xtrain.std(0) + 1e-6
    z = lambda x: torch.from_numpy((x - mu) / sd)  # noqa: E731
    torch.manual_seed(RANDOM_SEED)
    head = torch.nn.Linear(512, 2)
    opt = torch.optim.AdamW(head.parameters(), lr=1e-3, weight_decay=1e-2)
    counts = np.bincount(ytrain, minlength=2)
    loss_fn = torch.nn.CrossEntropyLoss(weight=torch.tensor(len(ytrain) / (2 * counts), dtype=torch.float32))
    xt, yt = z(xtrain), torch.from_numpy(ytrain).long()
    xv, yv = z(x_va), va["label"].to_numpy()
    history, best = [], (-1.0, None, 0)
    for epoch in range(1, epochs + 1):
        head.train()
        perm = torch.randperm(len(yt))
        for i in range(0, len(yt), 256):
            idx = perm[i:i + 256]
            opt.zero_grad()
            loss = loss_fn(head(xt[idx]), yt[idx])
            loss.backward()
            opt.step()
        head.eval()
        with torch.no_grad():
            tr_logits, va_logits = head(xt), head(xv)
            tr_loss = float(loss_fn(tr_logits, yt))
            va_loss = float(loss_fn(va_logits, torch.from_numpy(yv).long()))
            p_tr = F.softmax(tr_logits, 1)[:, 1].numpy()
            p_va = F.softmax(va_logits, 1)[:, 1].numpy()
        va_auc = float(roc_auc_score(yv, p_va))
        history.append({"epoch": epoch, "train_loss": tr_loss, "val_loss": va_loss,
                        "train_accuracy": float(((p_tr >= 0.5) == ytrain).mean()),
                        "val_accuracy": float(((p_va >= 0.5) == yv).mean()), "val_auroc": va_auc})
        if va_auc > best[0]:
            best = (va_auc, {k: v.clone() for k, v in head.state_dict().items()}, epoch)
    head.load_state_dict(best[1])

    # Fold the feature scaling into the layer: one plain ResNet18 for inference + Grad-CAM.
    w = head.weight.detach() / torch.from_numpy(sd)
    b = head.bias.detach() - (w * torch.from_numpy(mu)).sum(1)
    full = models.resnet18()
    full.fc = torch.nn.Linear(512, 2)
    full.load_state_dict({**net.state_dict(), "fc.weight": w.float(), "fc.bias": b.float()})
    full.eval()

    progress(93, "Evaluating on unseen test patients")
    with torch.no_grad():
        p_te = F.softmax(full.fc(torch.from_numpy(x_te)), 1)[:, 1].numpy()
    te = te.assign(p_malignant=p_te)
    y_te = te["label"].to_numpy()
    overall = _metrics(y_te, p_te)
    by_mag = {m: _metrics(g["label"].to_numpy(), g["p_malignant"].to_numpy()) for m, g in te.groupby("magnification")}
    pat = te.groupby("patient").agg(label=("label", "first"), p=("p_malignant", "mean"), images=("path", "size"))
    patient_level = _metrics(pat["label"].to_numpy(), pat["p"].to_numpy())
    lo, hi = UNCERTAIN_BAND
    confident = (p_te <= lo) | (p_te >= hi)
    uncertain = {"band": list(UNCERTAIN_BAND), "share_flagged_uncertain": float(1 - confident.mean()),
                 "accuracy_on_confident": float(((p_te[confident] >= 0.5) == y_te[confident]).mean()) if confident.any() else None,
                 "accuracy_all": overall["accuracy"]}

    out_dir = PROCESSED_DIR / job_id
    out_dir.mkdir(parents=True, exist_ok=True)
    te.to_csv(out_dir / "test_predictions.csv", index=False)
    ckpt = MODELS_DIR / "checkpoints" / f"breakhis_resnet18_{job_id}.pt"
    torch.save({"state_dict": full.state_dict(), "arch": "resnet18", "classes": ["benign", "malignant"],
                "image_height": IMAGE_HEIGHT, "uncertain_band": UNCERTAIN_BAND}, ckpt)
    split_summary = {s: {"patients": int(g["patient"].nunique()), "images": int(len(g)),
                         "benign_patients": int(g.loc[g["label"] == 0, "patient"].nunique()),
                         "malignant_patients": int(g.loc[g["label"] == 1, "patient"].nunique())}
                     for s, g in df.groupby("split")}
    return {
        "metrics": {k: overall[k] for k in ("accuracy", "precision", "recall", "f1", "roc_auc")},
        "visualization_paths": [str(out_dir / "test_predictions.csv"), str(ckpt)],
        "result_metadata": {
            "task": "benign vs malignant (BreakHis, all magnifications)",
            "test_image_level": overall, "test_patient_level": patient_level, "test_by_magnification": by_mag,
            "uncertainty": uncertain, "history": history, "best_epoch": best[2], "best_val_auroc": best[0],
            "splits": split_summary,
            "overlap_check": {"train_val": len(set(tr["patient"]) & set(va["patient"])),
                              "train_test": len(set(tr["patient"]) & set(te["patient"])),
                              "val_test": len(set(va["patient"]) & set(te["patient"]))},
            "architecture": "ResNet18 (ImageNet weights, frozen) + linear layer trained on 512 features; "
                            f"{int(JITTER_SHARE * 100)}% of training images also used as a colour-jittered copy",
            "image_preprocessing": f"RGB, resized to {FIXED_SIZE[0]} x {FIXED_SIZE[1]} px (the BreakHis field shape; uploads keep "
                                   f"their aspect ratio at {IMAGE_HEIGHT} px height), ImageNet normalisation",
            "checkpoint": str(ckpt), "test_predictions": str(out_dir / "test_predictions.csv"),
            "seed": RANDOM_SEED, "runtime_s": time.time() - t0,
            "limitations": ["Single source (one lab in Brazil, 82 patients); other labs and scanners may differ.",
                            "Image-level labels come from the patient's diagnosis; individual fields of view may not all show tumour.",
                            "Backbone is frozen ImageNet ResNet18, not a pathology-specific model.",
                            f"Images are analysed at {IMAGE_HEIGHT} px height to fit CPU-only hardware; fine detail is lost.",
                            "Stain normalisation is not applied; colour augmentation is used instead."],
        },
    }


# ---------------------------------------------------------------- inference + Grad-CAM
_MODEL_CACHE: dict[str, torch.nn.Module] = {}


def load_model(ckpt: str) -> torch.nn.Module:
    if ckpt not in _MODEL_CACHE:
        state = torch.load(ckpt, map_location="cpu", weights_only=False)
        net = models.resnet18()
        net.fc = torch.nn.Linear(512, 2)
        net.load_state_dict(state["state_dict"])
        _MODEL_CACHE[ckpt] = net.eval()
    return _MODEL_CACHE[ckpt]


def tissue_fraction(img: Image.Image) -> float:
    """Share of pixels that are not near-white background (simple tissue/background separation)."""
    a = np.asarray(img.convert("RGB").resize((256, 256)), dtype=np.float32)
    return float(((a.min(axis=2) < 215) & (a.std(axis=2) > 6)).mean())


def predict_with_gradcam(ckpt: str, image_bytes: bytes) -> dict:
    net = load_model(ckpt)
    img = load_rgb(image_bytes)
    x = to_tensor(img).unsqueeze(0)
    acts, grads = {}, {}
    h1 = net.layer4.register_forward_hook(lambda m, i, o: acts.__setitem__("a", o))
    h2 = net.layer4.register_full_backward_hook(lambda m, gi, go: grads.__setitem__("g", go[0]))
    try:
        logits = net(x)
        prob = float(F.softmax(logits, 1)[0, 1])
        target = 1 if prob >= 0.5 else 0
        net.zero_grad()
        logits[0, target].backward()
    finally:
        h1.remove()
        h2.remove()
    weights = grads["g"].mean(dim=(2, 3), keepdim=True)
    cam = F.relu((weights * acts["a"]).sum(1, keepdim=True))
    cam = F.interpolate(cam, size=img.size[::-1], mode="bilinear", align_corners=False)[0, 0].detach().numpy()
    cam = (cam - cam.min()) / (cam.max() - cam.min() + 1e-8)

    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import colormaps
    heat = (colormaps["jet"](cam)[:, :, :3] * 255).astype(np.uint8)

    def png(arr_or_img) -> str:
        buf = io.BytesIO()
        (arr_or_img if isinstance(arr_or_img, Image.Image) else Image.fromarray(arr_or_img)).save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode()

    lo, hi = UNCERTAIN_BAND
    label = "uncertain" if lo < prob < hi else ("malignant" if prob >= 0.5 else "benign")
    return {"p_malignant": prob, "label": label, "explained_class": ["benign", "malignant"][target],
            "image_size": list(img.size), "tissue_fraction": tissue_fraction(img),
            "original_png": png(img), "heatmap_png": png(heat)}
