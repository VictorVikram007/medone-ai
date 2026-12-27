"""Chest X-ray screening with a published pretrained model + Grad-CAM.

Model: TorchXRayVision DenseNet-121 "densenet121-res224-all" (trained on NIH
ChestX-ray14, CheXpert, MIMIC-CXR, PadChest and others). Its outputs are
already calibrated so 0.5 is the model's operating threshold per finding.
Weights download once to ~/.torchxrayvision on first use.

`analyze(data, filename)` returns the same shape as the old mock
(ml_mocks.analyze_xray) plus `heatmap` (PNG data URL) and `scores`, or None
when torch/torchxrayvision are not installed so callers fall back cleanly.

Screening aid only: not a diagnostic device, not validated on local data.
"""
from __future__ import annotations

import base64
import io
import logging
import threading
from typing import Any

logger = logging.getLogger(__name__)

WEIGHTS = "densenet121-res224-all"
THRESHOLD = 0.5               # calibrated operating point of this model
_MODEL = None
_LOCK = threading.Lock()

# Plain-language names for the model's labels.
LABELS = {
    "Atelectasis": "partial lung collapse (atelectasis)",
    "Consolidation": "consolidation (e.g. pneumonia-like change)",
    "Infiltration": "infiltration",
    "Pneumothorax": "pneumothorax (air around the lung)",
    "Edema": "pulmonary oedema (fluid in the lungs)",
    "Emphysema": "emphysema",
    "Fibrosis": "fibrosis (scarring)",
    "Effusion": "pleural effusion (fluid around the lung)",
    "Pneumonia": "pneumonia",
    "Pleural_Thickening": "pleural thickening",
    "Cardiomegaly": "enlarged heart (cardiomegaly)",
    "Nodule": "nodule",
    "Mass": "mass",
    "Hernia": "hernia",
    "Lung Lesion": "lung lesion",
    "Fracture": "fracture",
    "Lung Opacity": "lung opacity",
    "Enlarged Cardiomediastinum": "enlarged cardiomediastinum",
}


def available() -> bool:
    try:
        import torch  # noqa: F401
        import torchxrayvision  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def _model():
    global _MODEL
    with _LOCK:
        if _MODEL is None:
            import torchxrayvision as xrv

            m = xrv.models.DenseNet(weights=WEIGHTS)
            m.eval()
            _MODEL = m
    return _MODEL


def _preprocess(data: bytes):
    """Image bytes -> (tensor [1,1,224,224], 224x224 uint8 preview)."""
    import numpy as np
    import torch
    import torchxrayvision as xrv
    from PIL import Image

    img = Image.open(io.BytesIO(data)).convert("L")          # any format -> 8-bit grey
    arr = np.asarray(img, dtype=np.float32)
    arr = xrv.datasets.normalize(arr, 255)[None, ...]       # [-1024, 1024], [1,H,W]
    arr = xrv.datasets.XRayCenterCrop()(arr)
    arr = xrv.datasets.XRayResizer(224, engine="cv2" if _has_cv2() else "skimage")(arr)
    preview = ((arr[0] + 1024) / 2048 * 255).clip(0, 255).astype("uint8")
    return torch.from_numpy(arr).unsqueeze(0), preview


def _has_cv2() -> bool:
    try:
        import cv2  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def _gradcam(model, x, index: int):
    """Grad-CAM over the last DenseNet feature map for one output."""
    import torch
    import torch.nn.functional as F

    feats = model.features(x)                 # [1,1024,7,7]
    feats.retain_grad()
    pooled = F.adaptive_avg_pool2d(F.relu(feats), 1).flatten(1)
    logits = model.classifier(pooled)
    logits[0, index].backward()
    weights = feats.grad.mean(dim=(2, 3), keepdim=True)
    cam = F.relu((weights * feats).sum(dim=1, keepdim=True))
    cam = F.interpolate(cam, size=x.shape[-2:], mode="bilinear", align_corners=False)[0, 0]
    cam = cam - cam.min()
    return (cam / cam.max()).detach().numpy() if float(cam.max()) > 0 else cam.detach().numpy()


def _overlay_png(preview, cam) -> str:
    """Grey X-ray with a red-yellow heat overlay, as a PNG data URL."""
    import numpy as np
    from PIL import Image

    grey = np.stack([preview] * 3, axis=-1).astype(np.float32)
    heat = np.zeros_like(grey)
    heat[..., 0] = 255 * np.clip(cam * 1.5, 0, 1)            # red
    heat[..., 1] = 255 * np.clip(cam * 1.5 - 0.5, 0, 1)      # -> yellow at the hottest
    alpha = (0.55 * cam)[..., None]
    out = (grey * (1 - alpha) + heat * alpha).clip(0, 255).astype("uint8")
    buf = io.BytesIO()
    Image.fromarray(out).resize((336, 336)).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def analyze(data: bytes, filename: str = "upload") -> dict[str, Any] | None:
    """Run the model on one image. None if the ML stack is unavailable or the image is unreadable."""
    if not available() or not data:
        return None
    try:
        import torch

        model = _model()
        x, preview = _preprocess(data)
        with torch.no_grad():
            probs = model(x)[0].numpy()
        scores = {p: float(s) for p, s in zip(model.pathologies, probs) if p}   # skip unused '' slots
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        positive = [(p, s) for p, s in ranked if s >= THRESHOLD]

        top_name = (positive or ranked)[0][0]
        cam = _gradcam(model, x.clone().requires_grad_(False), list(model.pathologies).index(top_name))
        heatmap = _overlay_png(preview, cam)
    except Exception as exc:  # noqa: BLE001 — unreadable image, OOM, missing weights...
        logger.warning("xray analysis failed: %s", exc)
        return None

    if positive:
        findings = [f"{LABELS.get(p, p)}: {s:.0%} likelihood" for p, s in positive[:4]]
        impression = ("The model flagged possible " + ", ".join(LABELS.get(p, p) for p, _ in positive[:3])
                      + ". A doctor should review this X-ray.")
        confidence = round(positive[0][1] * 100)
    else:
        findings = [f"No finding above the model's threshold (highest: {LABELS.get(ranked[0][0], ranked[0][0])}, "
                    f"{ranked[0][1]:.0%})"]
        impression = "No abnormality flagged by the screening model."
        confidence = round((1 - ranked[0][1]) * 100)
    return {
        "model": f"torchxrayvision-{WEIGHTS}",
        "kind": "xray",
        "filename": filename,
        "findings": findings,
        "impression": impression,
        "confidence": confidence,
        "scores": {p: round(s, 3) for p, s in ranked},
        "heatmapFor": LABELS.get(top_name, top_name),
        "heatmap": heatmap,
        "note": "Screening aid from a public pretrained model (TorchXRayVision); not a diagnosis. "
                "Only chest X-rays are meaningful input.",
    }
