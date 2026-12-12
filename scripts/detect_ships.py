#!/usr/bin/env python
"""Detect ships in a cropped Sentinel-1 scene and pair them with AIS.

Needs the outputs of scripts/overlay_ais.py for the same scene:
    data/processed/s1/<scene>_vv_db.tif and data/processed/labels/<scene>.csv
Example:
    python scripts/detect_ships.py S1C_IW_GRDH_1SDV_20261120T052338_..._A7AB
Writes data/processed/detections/<scene>.csv and outputs/<scene>_detections.png
"""

import argparse
import logging
import sys
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import rasterio  # noqa: E402

from messina.detect import (  # noqa: E402
    cfar, db_to_linear, group_detections, match_ais, sea_mask, unmatched_ais,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("detect_ships")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scene")
    parser.add_argument("--k", type=float, default=12.0, help="CFAR threshold in std devs")
    parser.add_argument("--max-dist", type=float, default=1000.0, help="AIS match radius (m)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    tif = PROJECT_ROOT / f"data/processed/s1/{args.scene}_vv_db.tif"
    with rasterio.open(tif) as src:
        db = src.read(1).astype("float64")
        transform, bounds = src.transform, src.bounds

    t = time.time()
    shared = PROJECT_ROOT / "data/processed/s1/sea_mask.tif"
    if shared.exists():
        # One mask for all dates (scripts/build_sea_mask.py), limited to
        # pixels this scene actually covers.
        with rasterio.open(shared) as m:
            sea = (m.read(1) == 1) & np.isfinite(db)
        source = "shared multi-date mask"
    else:
        sea = sea_mask(db)
        source = "this image only"
    log.info("1. Sea mask (%s): %.0f%% of the image is open sea (%.0fs)",
             source, 100 * sea.mean(), time.time() - t)

    t = time.time()
    hits = cfar(db_to_linear(np.nan_to_num(db, nan=0.0)), sea, k=args.k)
    log.info("2. CFAR: %d bright pixels flagged (%.0fs)", hits.sum(), time.time() - t)

    dets = group_detections(hits, db, transform)
    log.info("3. Grouping: %d objects of 6+ pixels", len(dets))

    ships = pd.read_csv(PROJECT_ROOT / f"data/processed/labels/{args.scene}.csv")
    # Only AIS ships on open sea could have been detected: look up the mask.
    rows, cols = rasterio.transform.rowcol(transform, ships["x"], ships["y"])
    inside = (np.array(rows) >= 0) & (np.array(rows) < db.shape[0]) & \
             (np.array(cols) >= 0) & (np.array(cols) < db.shape[1])
    ships["on_open_sea"] = False
    ships.loc[inside, "on_open_sea"] = sea[np.array(rows)[inside], np.array(cols)[inside]]
    sea_ships = ships[ships["on_open_sea"]]

    matched = match_ais(dets, sea_ships, max_dist=args.max_dist)
    missed = unmatched_ais(matched, sea_ships)
    n_match = matched["mmsi"].notna().sum()
    log.info("4. AIS pairing (<= %.0f m): %d detections matched, %d detections without AIS, "
             "%d of %d open-sea AIS ships not detected",
             args.max_dist, n_match, len(matched) - n_match, len(missed), len(sea_ships))

    out_csv = PROJECT_ROOT / f"data/processed/detections/{args.scene}.csv"
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    matched.to_csv(out_csv, index=False)

    print("\nMatched detections by AIS type:")
    print(matched["ship_type"].value_counts().to_string())
    print("\nMissed open-sea AIS ships by type (length median):")
    print(missed.groupby("ship_type")["length"].agg(["count", "median"]).to_string())
    print(f"\nMedian AIS-to-detection distance: {matched['match_dist'].median():.0f} m")

    step = 4  # plot at 40 m pixels to keep the figure light
    lo, hi = np.nanpercentile(db[::step, ::step], [2, 99.5])
    fig, ax = plt.subplots(figsize=(12, 13))
    ext = (bounds.left, bounds.right, bounds.bottom, bounds.top)
    ax.imshow(db[::step, ::step], cmap="gray", vmin=lo, vmax=hi, extent=ext)
    ax.imshow(np.where(sea[::step, ::step], np.nan, 1.0), cmap="Blues", alpha=0.25,
              extent=ext, vmin=0, vmax=2)
    m = matched["mmsi"].notna()
    ax.scatter(matched.loc[m, "x"], matched.loc[m, "y"], s=70, facecolors="none",
               edgecolors="lime", linewidths=1.3, label=f"detected + AIS ({m.sum()})")
    ax.scatter(matched.loc[~m, "x"], matched.loc[~m, "y"], s=70, facecolors="none",
               edgecolors="red", linewidths=1.3, label=f"detected, no AIS ({(~m).sum()})")
    ax.scatter(missed["x"], missed["y"], s=50, marker="x", color="yellow",
               linewidths=1.3, label=f"AIS, not detected ({len(missed)})")
    ax.legend(loc="upper right")
    ax.set_title(f"Ship detection (CFAR k={args.k}) vs AIS - {args.scene[17:32]}\n"
                 "blue tint = masked land / coast")
    out_png = PROJECT_ROOT / f"outputs/{args.scene}_detections.png"
    fig.savefig(out_png, dpi=120, bbox_inches="tight")
    print("Saved", out_png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
