"""Classical SAR water detection (Otsu threshold on VV backscatter in dB)."""
import warnings
import numpy as np
from skimage.filters import threshold_otsu
from skimage.morphology import remove_small_objects, binary_opening, disk

warnings.filterwarnings("ignore", module="skimage")
warnings.filterwarnings("ignore", category=FutureWarning)


def water_mask(vv):
    """vv: 2D float array in dB. Returns (bool mask, threshold used)."""
    valid = np.isfinite(vv)
    if valid.sum() < 100:
        return np.zeros(vv.shape, bool), -15.0
    t = min(float(threshold_otsu(vv[valid])), -15.0)  # cap: Otsu can drift on land-heavy scenes
    m = (vv < t) & valid
    m = binary_opening(m, disk(1))
    return remove_small_objects(m, 25), t
