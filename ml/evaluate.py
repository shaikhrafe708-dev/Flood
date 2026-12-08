"""Evaluate best.pt on test + Bolivia (unseen-region) splits and make report figures.
Usage: python -m ml.evaluate --root data\\raw\\sen1floods11"""
import argparse, json, os
import numpy as np, torch
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from torch.utils.data import DataLoader
from .dataset import FloodDataset, read_split
from .model import UNet
from .metrics import confusion, scores
from .train import evaluate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.join("data", "raw", "sen1floods11"))
    a = ap.parse_args()
    ck = torch.load("models/best.pt")
    model = UNet(2, ck["base"]); model.load_state_dict(ck["model"]); model.eval()

    out = {}
    for name, csv in [("test", "flood_test_data.csv"), ("bolivia_unseen", "flood_bolivia_data.csv")]:
        pairs = read_split(a.root, csv)
        m, c = evaluate(model, DataLoader(FloodDataset(pairs, 512, train=False), 4))
        out[name] = {**m, "confusion": dict(zip(["tp", "fp", "fn", "tn"], c))}
        print(name, {k: round(v, 3) for k, v in m.items()})
    json.dump(out, open("reports/eval_metrics.json", "w"), indent=2)

    # training curves
    h = json.load(open("reports/train_history.json"))
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.5))
    ax[0].plot([r["loss"] for r in h]); ax[0].set_title("Training loss"); ax[0].set_xlabel("epoch")
    ax[1].plot([r["iou"] for r in h], label="IoU"); ax[1].plot([r["f1"] for r in h], label="F1")
    ax[1].set_title("Validation"); ax[1].legend(); ax[1].set_xlabel("epoch")
    plt.tight_layout(); plt.savefig("reports/training_curves.png", dpi=150); plt.close()

    # confusion matrix (test)
    c = out["test"]["confusion"]
    cm = np.array([[c["tn"], c["fp"]], [c["fn"], c["tp"]]], dtype=float)
    cm = cm / cm.sum(axis=1, keepdims=True)
    plt.figure(figsize=(3.8, 3.4)); plt.imshow(cm, cmap="Blues", vmin=0, vmax=1)
    for i in range(2):
        for j in range(2):
            plt.text(j, i, f"{cm[i, j]:.2f}", ha="center", va="center")
    plt.xticks([0, 1], ["land", "water"]); plt.yticks([0, 1], ["land", "water"])
    plt.xlabel("predicted"); plt.ylabel("actual"); plt.title("Confusion (test)")
    plt.tight_layout(); plt.savefig("reports/confusion_matrix.png", dpi=150); plt.close()

    # prediction gallery: SAR | ground truth | prediction
    ds = FloodDataset(read_split(a.root, "flood_test_data.csv")[:6], 512, train=False)
    fig, ax = plt.subplots(len(ds), 3, figsize=(9, 3 * len(ds)))
    for i in range(len(ds)):
        x, y = ds[i]
        with torch.no_grad():
            p = (model(x[None])[0, 0] > 0).numpy()
        gt = y.numpy().astype(float); gt[gt < 0] = np.nan
        ax[i, 0].imshow(x[0], cmap="gray"); ax[i, 1].imshow(gt, cmap="Blues"); ax[i, 2].imshow(p, cmap="Blues")
        for j, t in enumerate(["SAR (VV)", "Ground truth", "Prediction"]):
            ax[i, j].set_title(t if i == 0 else ""); ax[i, j].axis("off")
    plt.tight_layout(); plt.savefig("reports/predictions.png", dpi=120); plt.close()
    print("saved figures in reports/")


if __name__ == "__main__":
    main()
