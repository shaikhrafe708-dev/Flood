"""Tiled inference on any-size (2,H,W) dB array. Uses ONNX Runtime if the model is exported, else PyTorch."""
import os
import numpy as np
from .model import normalize

ONNX_PATH = os.path.join("models", "flood_unet.onnx")
_sess = None


def _predict_tile_onnx(t):
    global _sess
    import onnxruntime as ort
    if _sess is None:
        _sess = ort.InferenceSession(ONNX_PATH, providers=["CPUExecutionProvider"])
    return _sess.run(None, {"sar": t[None].astype("float32")})[0][0, 0]


def _predict_tile_torch(t):
    import torch
    from .model import UNet
    global _sess
    if _sess is None:
        ck = torch.load(os.path.join("models", "best.pt"))
        _sess = UNet(2, ck["base"]); _sess.load_state_dict(ck["model"]); _sess.eval()
    with torch.no_grad():
        return _sess(torch.from_numpy(t)[None])[0, 0].numpy()


def water_probability(sar_db, tile=256, overlap=32):
    """sar_db: (2,H,W) float32 in dB (VV, VH). Returns (H,W) water probability in [0,1]."""
    predict = _predict_tile_onnx if os.path.exists(ONNX_PATH) else _predict_tile_torch
    x = normalize(np.nan_to_num(sar_db.astype("float32"), nan=-30.0))
    _, H, W = x.shape
    step = tile - overlap
    prob = np.zeros((H, W), "float32"); cnt = np.zeros((H, W), "float32")
    for t in range(0, max(H - overlap, 1), step):
        for l in range(0, max(W - overlap, 1), step):
            t0, l0 = min(t, max(H - tile, 0)), min(l, max(W - tile, 0))
            patch = x[:, t0:t0 + tile, l0:l0 + tile]
            ph, pw = patch.shape[1:]
            pad = np.pad(patch, ((0, 0), (0, (-ph) % 16), (0, (-pw) % 16)), mode="edge")
            logit = predict(pad)[:ph, :pw]
            prob[t0:t0 + ph, l0:l0 + pw] += 1 / (1 + np.exp(-logit)); cnt[t0:t0 + ph, l0:l0 + pw] += 1
    return prob / np.maximum(cnt, 1)
