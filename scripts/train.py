#!/usr/bin/env python
"""Train ShipNet on the chips and score it on dates it has never seen.

Reads data/processed/chips/chips.npz (from scripts/make_chips.py).
The test set is every chip from --test-dates (whole images held out), so the
score says how the model does on a new day, not on ships it already saw.
Writes models/shipnet.pt, outputs/training_curves.png, outputs/test_results.png
and prints the test scores next to two simple baselines.

Example:
    python scripts/train.py --epochs 60
"""

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from torch import nn  # noqa: E402

from messina.chips import CLASSES, split_by_date  # noqa: E402
from messina.model import ShipNet, augment, class_weights  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TEST = ["2026-11-12", "2026-11-19", "2026-11-20"]


def evaluate(model, X, y, logL, device):
    model.eval()
    with torch.no_grad():
        scores, pred_logL = model(X.to(device))
    pred = scores.argmax(1).cpu().numpy()
    acc = (pred == y.numpy()).mean()
    length_err = np.abs(np.exp(pred_logL.cpu().numpy()) - np.exp(logL.numpy()))
    return pred, np.exp(pred_logL.cpu().numpy()), acc, np.median(length_err)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--lr", type=float, default=3e-4,
                        help="starting learning rate; it then decreases smoothly to 0")
    parser.add_argument("--length-weight", type=float, default=1.0,
                        help="how much the length error counts next to the class error")
    parser.add_argument("--test-dates", nargs="+", default=DEFAULT_TEST)
    parser.add_argument("--drop-dates", nargs="*", default=[],
                        help="dates left out completely (use the real test dates here "
                             "while tuning on validation dates passed as --test-dates)")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    torch.manual_seed(args.seed)
    np.random.seed(args.seed)

    d = dict(np.load(PROJECT_ROOT / "data/processed/chips/chips.npz"))
    keep = ~np.isin(d["date"], args.drop_dates)
    d = {k: v[keep] for k, v in d.items()}
    test = split_by_date(d["date"], args.test_dates)
    X = torch.tensor(d["X"]).unsqueeze(1)            # (N, 1, 64, 64): 1 channel
    y = torch.tensor(d["cls"], dtype=torch.long)
    logL = torch.tensor(np.log(d["length"]), dtype=torch.float32)
    Xtr, ytr, Ltr = X[~test], y[~test], logL[~test]
    Xte, yte, Lte = X[test], y[test], logL[test]
    print(f"train {len(ytr)} chips ({len(set(d['date'][~test]))} dates), "
          f"test {len(yte)} chips (dates {', '.join(args.test_dates)})")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"device: {device}")
    model = ShipNet(len(CLASSES)).to(device)
    print(f"parameters to learn: {sum(p.numel() for p in model.parameters()):,}")
    ce = nn.CrossEntropyLoss(weight=class_weights(ytr.numpy(), len(CLASSES)).to(device))
    huber = nn.SmoothL1Loss()
    opt = torch.optim.Adam(model.parameters(), lr=args.lr, weight_decay=1e-4)
    # Cosine schedule: big steps at the start, ever smaller steps at the end,
    # so the weights settle instead of jumping around until the last epoch.
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=args.epochs)

    history = []
    for epoch in range(1, args.epochs + 1):
        model.train()
        order = torch.randperm(len(ytr))
        total = 0.0
        for start in range(0, len(order), args.batch):
            idx = order[start:start + args.batch]
            xb = augment(Xtr[idx]).to(device)
            scores, pred_logL = model(xb)
            loss = ce(scores, ytr[idx].to(device)) + args.length_weight * huber(
                pred_logL, Ltr[idx].to(device))
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        sched.step()
        _, _, tr_acc, tr_err = evaluate(model, Xtr, ytr, Ltr, device)
        _, _, te_acc, te_err = evaluate(model, Xte, yte, Lte, device)
        history.append((total / len(ytr), tr_acc, te_acc, tr_err, te_err))
        if epoch % 5 == 0 or epoch == 1:
            print(f"epoch {epoch:3d}  loss {total / len(ytr):.3f}  "
                  f"class acc train {tr_acc:.0%} test {te_acc:.0%}  "
                  f"length err (median) train {tr_err:.0f} m test {te_err:.0f} m")

    (PROJECT_ROOT / "models").mkdir(exist_ok=True)
    torch.save(model.state_dict(), PROJECT_ROOT / "models/shipnet.pt")

    # Final scores and baselines on the test dates.
    pred, pred_len, acc, err = evaluate(model, Xte, yte, Lte, device)
    true_len = np.exp(Lte.numpy())
    majority = np.bincount(ytr.numpy()).argmax()
    base_acc = (yte.numpy() == majority).mean()
    base_err = np.median(np.abs(np.median(np.exp(Ltr.numpy())) - true_len))
    px_len = d["length_px"][test] * 10.0
    px_err = np.median(np.abs(px_len - true_len))
    balanced = np.mean([(pred[yte.numpy() == c] == c).mean()
                        for c in range(len(CLASSES)) if (yte.numpy() == c).any()])
    print("\nTEST (dates never seen in training)")
    print(f"  class accuracy           {acc:.0%}   (always '{CLASSES[majority]}': {base_acc:.0%})")
    print(f"  balanced accuracy        {balanced:.0%}   (mean of per-class accuracies; chance 25%)")
    print(f"  length error (median)    {err:.0f} m   (always the median length: {base_err:.0f} m,"
          f" bright-pixel size x 10 m: {px_err:.0f} m)")
    conf = np.zeros((len(CLASSES), len(CLASSES)), int)
    for t, p in zip(yte.numpy(), pred):
        conf[t, p] += 1
    print("  confusion (rows = true, columns = predicted):")
    print("            " + " ".join(f"{c[:6]:>7s}" for c in CLASSES))
    for c, row in zip(CLASSES, conf):
        print(f"  {c:9s} " + " ".join(f"{v:7d}" for v in row))

    h = np.array(history)
    fig, ax = plt.subplots(1, 3, figsize=(14, 4.4), layout="constrained")
    fig.suptitle("Training curves (one point per epoch = one pass over the training chips)")
    ax[0].plot(h[:, 0]); ax[0].set_title("training loss"); ax[0].set_xlabel("epoch")
    ax[0].set_ylabel("cross-entropy + w × Huber(log length) (no unit)")
    ax[1].set_ylabel("fraction of chips with the right class")
    ax[2].set_ylabel("median |predicted − AIS length| (m)")
    ax[1].plot(h[:, 1], label="train"); ax[1].plot(h[:, 2], label="test")
    ax[1].axhline(base_acc, ls="--", c="gray", label="always majority")
    ax[1].set_title("class accuracy"); ax[1].legend(); ax[1].set_xlabel("epoch")
    ax[2].plot(h[:, 3], label="train"); ax[2].plot(h[:, 4], label="test")
    ax[2].axhline(base_err, ls="--", c="gray", label="always median")
    ax[2].set_title("median length error (m)"); ax[2].legend(); ax[2].set_xlabel("epoch")
    fig.savefig(PROJECT_ROOT / "outputs/training_curves.png", dpi=110, bbox_inches="tight")

    fig, ax = plt.subplots(1, 2, figsize=(12, 4.8), layout="constrained")
    fig.suptitle(f"Results on the held-out test dates ({len(true_len)} chips)")
    im = ax[0].imshow(conf, cmap="Blues")
    ax[0].set_xticks(range(len(CLASSES)), CLASSES); ax[0].set_yticks(range(len(CLASSES)), CLASSES)
    ax[0].set_xlabel("predicted"); ax[0].set_ylabel("true (AIS)")
    for i in range(len(CLASSES)):
        for j in range(len(CLASSES)):
            ax[0].text(j, i, conf[i, j], ha="center", va="center")
    ax[0].set_title(f"test class confusion (accuracy {acc:.0%})")
    fig.colorbar(im, ax=ax[0], fraction=0.046, label="number of test chips")
    ax[1].scatter(true_len, pred_len, s=15, label="test chip")
    lim = [0, max(true_len.max(), pred_len.max()) * 1.05]
    ax[1].plot(lim, lim, "k--", lw=1, label="perfect prediction (1:1)")
    ax[1].legend(loc="upper left")
    ax[1].set_xlim(lim); ax[1].set_ylim(lim)
    ax[1].set_xlabel("AIS length (m)"); ax[1].set_ylabel("predicted length (m)")
    ax[1].set_title(f"test length (median error {err:.0f} m)")
    fig.savefig(PROJECT_ROOT / "outputs/test_results.png", dpi=110, bbox_inches="tight")
    print("\nSaved models/shipnet.pt, outputs/training_curves.png, outputs/test_results.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
