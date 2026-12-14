#!/usr/bin/env python
"""Cut a 64x64 chip around every AIS-paired, non-static detection.

Reads data/processed/detections_all.csv (from scripts/process_scenes.py) and the
cropped dB images data/processed/s1/<scene>_vv_db.tif.
Writes data/processed/chips/chips.npz with:
    X      (N, 64, 64) float32  normalised chips
    cls    (N,)  int            0 Cargo, 1 Tanker, 2 Passenger, 3 Other
    length (N,)  float          AIS length in metres
    date, scene, mmsi, ship_type, length_px
and outputs/chips_examples.png (a few chips per class).

Example:
    python scripts/make_chips.py
"""

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import rasterio  # noqa: E402

from messina.chips import CLASSES, cut_chip, normalise, training_rows  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--size", type=int, default=64, help="chip side in pixels (10 m each)")
    args = parser.parse_args()

    dets = pd.read_csv(PROJECT_ROOT / "data/processed/detections_all.csv")
    rows = training_rows(dets)
    print(f"{len(rows)} AIS-paired, non-static detections")

    chips, kept = [], []
    for scene, group in rows.groupby("scene"):
        with rasterio.open(PROJECT_ROOT / f"data/processed/s1/{scene}_vv_db.tif") as src:
            db = src.read(1)
        for i, r in group.iterrows():
            chip = cut_chip(db, r["row"], r["col"], args.size)
            if chip is not None:
                chips.append(normalise(chip))
                kept.append(i)
        print(f"  {scene[:33]}  {len(group)} ships")
    rows = rows.loc[kept]
    print(f"{len(rows)} chips kept ({len(dets) - len(rows)} detections not used)")

    out = PROJECT_ROOT / "data/processed/chips"
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out / "chips.npz", X=np.stack(chips), cls=rows["cls"].to_numpy(),
        length=rows["length"].to_numpy(float), date=rows["date"].to_numpy(str),
        scene=rows["scene"].to_numpy(str), mmsi=rows["mmsi"].to_numpy("int64"),
        ship_type=rows["ship_type"].to_numpy(str), length_px=rows["length_px"].to_numpy(float),
    )
    print(f"Saved {out / 'chips.npz'}")
    for c, name in enumerate(CLASSES):
        print(f"  {name:10s} {(rows['cls'] == c).sum()}")

    # A picture: 6 example chips per class, with the AIS length.
    fig, axes = plt.subplots(len(CLASSES), 6, figsize=(10, 7.6))
    X = np.stack(chips)
    for c, name in enumerate(CLASSES):
        idx = np.flatnonzero(rows["cls"].to_numpy() == c)[:6]
        for j, ax in enumerate(axes[c]):
            ax.axis("off")
            if j < len(idx):
                im = ax.imshow(X[idx[j]], cmap="gray", vmin=-0.5, vmax=2.0)
                ax.set_title(f"{rows['length'].iloc[idx[j]]:.0f} m", fontsize=8)
        axes[c][0].text(-0.3, 0.5, name, transform=axes[c][0].transAxes,
                        ha="right", va="center", fontsize=10)
    fig.suptitle("Training chips: 64×64 pixels = 640 m × 640 m, north up, centred on the detection\n"
                 "6 examples per class; title = ship length from AIS")
    fig.colorbar(im, ax=axes, fraction=0.025, pad=0.02,
                 label="normalised backscatter: (σ0 − chip median) / 10 dB")
    fig.savefig(PROJECT_ROOT / "outputs/chips_examples.png", dpi=110, bbox_inches="tight")
    print("Saved outputs/chips_examples.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
