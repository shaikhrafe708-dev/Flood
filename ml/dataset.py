"""Sen1Floods11 hand-labeled dataset. Tiles are 512x512, 2 bands (VV, VH) in dB.
Labels: -1 = no data, 0 = not water, 1 = water."""
import os, random
import numpy as np, rasterio, torch
from torch.utils.data import Dataset
from .model import normalize


def read_split(root, split_csv):
    pairs = []
    with open(os.path.join(root, "splits", split_csv)) as f:
        for line in f:
            parts = [p.strip() for p in line.strip().split(",")]
            if len(parts) >= 2 and parts[0]:
                pairs.append((os.path.join(root, "S1Hand", parts[0]),
                              os.path.join(root, "LabelHand", parts[1])))
    return pairs


class FloodDataset(Dataset):
    def __init__(self, pairs, crop=128, train=True, preload=True):
        self.pairs, self.crop, self.train = pairs, crop, train
        self.cache = {}
        if preload:  # tiles are small; keeping them in RAM makes CPU training much faster
            for i in range(len(pairs)):
                self.cache[i] = self._load(i)

    def _load(self, i):
        sp, lp = self.pairs[i]
        with rasterio.open(sp) as s:
            x = np.nan_to_num(s.read().astype("float32"), nan=-30.0)
        with rasterio.open(lp) as l:
            y = l.read(1).astype("int16")
        return normalize(x), y

    def __len__(self):
        return len(self.pairs)

    def __getitem__(self, i):
        x, y = self.cache[i] if i in self.cache else self._load(i)
        _, H, W = x.shape
        c = self.crop
        if self.train:
            t, l = random.randint(0, H - c), random.randint(0, W - c)
            x, y = x[:, t:t + c, l:l + c], y[t:t + c, l:l + c]
            if random.random() < 0.5: x, y = x[:, :, ::-1], y[:, ::-1]
            if random.random() < 0.5: x, y = x[:, ::-1, :], y[::-1, :]
            k = random.randint(0, 3)
            x, y = np.rot90(x, k, (1, 2)), np.rot90(y, k, (0, 1))
        return (torch.from_numpy(np.ascontiguousarray(x)),
                torch.from_numpy(np.ascontiguousarray(y)).long())
