"""Synthetic but physically plausible SAR time series (rising river flood) so the whole app
works with no downloads, no GPU and no internet. Output is clearly flagged mode='demo'."""
import zlib
import numpy as np
from skimage.filters import gaussian


def generate(region_id, size=640, n_frames=8):
    rng = np.random.default_rng(zlib.crc32(region_id.encode()))
    base = gaussian(rng.random((size, size)), sigma=26)
    base = (base - base.min()) / np.ptp(base)
    yy, xx = np.mgrid[0:size, 0:size]
    phase = rng.uniform(0, 6.28)
    centre = size * 0.5 + 0.18 * size * np.sin(2 * np.pi * yy / size * 1.5 + phase)
    dist = np.abs(xx - centre) / (size * 0.5)
    elev = 0.68 * base + 0.32 * np.clip(dist, 0, 1)
    elev = (elev - elev.min()) / np.ptp(elev)

    def sar(level):
        water = elev < level
        speckle = 10 * np.log10(rng.gamma(8, 1 / 8, (size, size)))
        vv = np.where(water, -21.0, -9.0) + 3 * (base - 0.5) + speckle
        vh = vv - 6 + rng.normal(0, 0.8, (size, size))
        return np.stack([vv, vh]).astype("float32")

    # Flood grows along an S-curve to a per-region final extent (so demos span low..severe severity).
    base_frac = 0.012
    final_frac = rng.uniform(0.035, 0.14)
    t = np.linspace(0, 1, n_frames + 1)[1:]
    fracs = base_frac + (final_frac - base_frac) * (3 * t**2 - 2 * t**3 * 0.85)
    levels = np.quantile(elev, fracs)
    before = sar(float(np.quantile(elev, base_frac)))
    frames = [(f"Day {3 * (i + 1)}", sar(l)) for i, l in enumerate(levels)]
    return before, frames


def rainfall_mm(region_id):
    """Synthetic 'rain in the weeks before the event' figure for demo mode."""
    return int(140 + (zlib.crc32(region_id.encode()) % 320))
