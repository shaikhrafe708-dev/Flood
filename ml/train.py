"""Train the small U-Net on CPU.
Usage (from floodwatch folder):
  python -m ml.train --root data\\raw\\sen1floods11 --epochs 20
Resumable: re-run with --resume to continue from models\\last.pt"""
import argparse, json, os, time
import torch
from torch.utils.data import DataLoader
from .dataset import FloodDataset, read_split
from .model import UNet, count_params
from .metrics import confusion, scores, loss_fn


@torch.no_grad()
def evaluate(model, loader):
    model.eval()
    tot = [0, 0, 0, 0]
    for x, y in loader:
        c = confusion(model(x), y)
        tot = [a + b for a, b in zip(tot, c)]
    return scores(*tot), tot


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.join("data", "raw", "sen1floods11"))
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--crop", type=int, default=128)
    ap.add_argument("--base", type=int, default=16, help="8 = tiny/fastest, 16 = default")
    ap.add_argument("--iters", type=int, default=150, help="batches per epoch")
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()

    torch.set_num_threads(max(1, (os.cpu_count() or 2) - 1))
    os.makedirs("models", exist_ok=True); os.makedirs("reports", exist_ok=True)

    train_ds = FloodDataset(read_split(a.root, "flood_train_data.csv"), a.crop, train=True)
    val_ds = FloodDataset(read_split(a.root, "flood_valid_data.csv"), 512, train=False)
    # sample with replacement so an "epoch" is a fixed, short number of batches
    sampler = torch.utils.data.RandomSampler(train_ds, replacement=True, num_samples=a.iters * a.batch)
    tl = DataLoader(train_ds, a.batch, sampler=sampler)
    vl = DataLoader(val_ds, 4)

    model = UNet(2, a.base)
    print(f"params: {count_params(model):,}")
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, a.lr, total_steps=a.epochs * a.iters)
    hist, best, start = [], 0.0, 0
    if a.resume and os.path.exists("models/last.pt"):
        ck = torch.load("models/last.pt")
        model.load_state_dict(ck["model"]); opt.load_state_dict(ck["opt"])
        sched.load_state_dict(ck["sched"]); hist, best, start = ck["hist"], ck["best"], ck["epoch"]
        print("resumed at epoch", start)

    for ep in range(start, a.epochs):
        model.train(); t0 = time.time(); run = 0.0
        for x, y in tl:
            opt.zero_grad(); l = loss_fn(model(x), y); l.backward(); opt.step(); sched.step()
            run += l.item()
        m, _ = evaluate(model, vl)
        hist.append({"epoch": ep + 1, "loss": run / a.iters, **m})
        print(f"ep {ep+1}/{a.epochs} loss {run/a.iters:.3f} val IoU {m['iou']:.3f} F1 {m['f1']:.3f} ({time.time()-t0:.0f}s)")
        if m["iou"] > best:
            best = m["iou"]; torch.save({"model": model.state_dict(), "base": a.base}, "models/best.pt")
        torch.save({"model": model.state_dict(), "opt": opt.state_dict(), "sched": sched.state_dict(),
                    "hist": hist, "best": best, "epoch": ep + 1}, "models/last.pt")
        json.dump(hist, open("reports/train_history.json", "w"), indent=2)
    print("best val IoU:", round(best, 4))


if __name__ == "__main__":
    main()
