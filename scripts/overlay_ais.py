#!/usr/bin/env python
"""Crop a Sentinel-1 scene to the AOI and draw the AIS ships on top.

Example:
    python scripts/overlay_ais.py data/raw/s1/S1C_..._A7AB.SAFE.zip
Writes data/processed/s1/<scene>_vv_db.tif, data/processed/labels/<scene>.csv
and outputs/<scene>_overlay.png.
"""

import argparse
import logging
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import rasterio  # noqa: E402
from pyproj import Transformer  # noqa: E402

from messina.ais_match import positions_at  # noqa: E402
from messina.dma_ais import load_config  # noqa: E402
from messina.s1_crop import UTM33N, crop_to_aoi  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TYPE_COLORS = {"Cargo": "tab:orange", "Tanker": "tab:red", "Passenger": "tab:cyan",
               "Fishing": "tab:green", "Pleasure": "tab:pink", "Sailing": "tab:pink"}


def scene_mid_time(name: str) -> pd.Timestamp:
    """Middle of the acquisition, from the start/stop times in the product name."""
    start, stop = re.findall(r"_(\d{8}T\d{6})", name)[:2]
    t0, t1 = (pd.Timestamp(s, tz="UTC") for s in (start, stop))
    return t0 + (t1 - t0) / 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("safe_zip")
    parser.add_argument("--config", default=str(PROJECT_ROOT / "configs/dma_ais.toml"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")

    cfg = load_config(args.config)
    aoi = cfg["aoi"]
    scene = Path(args.safe_zip).name.removesuffix(".SAFE.zip")
    when = scene_mid_time(scene)

    tif = crop_to_aoi(args.safe_zip, aoi, PROJECT_ROOT / f"data/processed/s1/{scene}_vv_db.tif")

    ais_file = PROJECT_ROOT / cfg["output"]["processed_dir"] / f"aisdk-{when:%Y-%m-%d}.parquet"
    ships = positions_at(pd.read_parquet(ais_file), when)
    to_utm = Transformer.from_crs("EPSG:4326", UTM33N, always_xy=True)
    ships["x"], ships["y"] = to_utm.transform(ships["lon"].values, ships["lat"].values)
    labels = PROJECT_ROOT / f"data/processed/labels/{scene}.csv"
    labels.parent.mkdir(parents=True, exist_ok=True)
    ships.to_csv(labels, index=False)
    print(f"{len(ships)} ships at {when:%Y-%m-%d %H:%M:%S} UTC")
    print(ships["ship_type"].value_counts().to_string())

    with rasterio.open(tif) as src:
        img = src.read(1)
        b = src.bounds
    lo, hi = np.nanpercentile(img, [2, 99.5])
    fig, ax = plt.subplots(figsize=(12, 13))
    ax.imshow(img, cmap="gray", vmin=lo, vmax=hi, extent=(b.left, b.right, b.bottom, b.top))
    for stype, g in ships.groupby("ship_type"):
        ax.scatter(g["x"], g["y"], s=60, facecolors="none", linewidths=1.2,
                   edgecolors=TYPE_COLORS.get(stype, "yellow"), label=f"{stype} ({len(g)})")
    ax.legend(loc="upper right", fontsize=9)
    ax.set_title(f"Sentinel-1 VV (dB) {when:%Y-%m-%d %H:%M} UTC with AIS ships, Oresund")
    ax.set_xlabel("UTM 33N easting (m)")
    ax.set_ylabel("northing (m)")
    out_png = PROJECT_ROOT / f"outputs/{scene}_overlay.png"
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=130, bbox_inches="tight")
    print("Saved", out_png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
