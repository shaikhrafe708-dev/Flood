import torch


def confusion(logits, y):
    """Returns tp, fp, fn, tn over valid (y>=0) pixels."""
    valid = y >= 0
    p = (logits > 0) & valid
    t = (y == 1) & valid
    tp = (p & t).sum().item(); fp = (p & ~t).sum().item()
    fn = (~p & t & valid).sum().item(); tn = (valid & ~p & ~t).sum().item()
    return tp, fp, fn, tn


def scores(tp, fp, fn, tn):
    eps = 1e-9
    return {
        "iou": tp / (tp + fp + fn + eps),
        "f1": 2 * tp / (2 * tp + fp + fn + eps),
        "precision": tp / (tp + fp + eps),
        "recall": tp / (tp + fn + eps),
        "accuracy": (tp + tn) / (tp + fp + fn + tn + eps),
    }


def loss_fn(logits, y):
    """BCE + soft Dice, ignoring y == -1."""
    valid = (y >= 0).float()
    t = (y == 1).float()
    bce = torch.nn.functional.binary_cross_entropy_with_logits(logits.squeeze(1), t, reduction="none")
    bce = (bce * valid).sum() / valid.sum().clamp(min=1)
    p = torch.sigmoid(logits.squeeze(1)) * valid
    dice = 1 - (2 * (p * t).sum() + 1) / (p.sum() + t.sum() + 1)
    return bce + dice
