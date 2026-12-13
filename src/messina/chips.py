"""Cut small square images ("chips") around detected ships, with AIS labels.

Each chip is a size x size window of the dB image centred on a detection.
The label comes from the AIS ship it was paired with: a class (4 groups) and
the length in metres. These chips are the training data for the CNN.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

CLASSES = ["Cargo", "Tanker", "Passenger", "Other"]


def class_index(ship_type) -> int:
    """Map an AIS ship type text to 0..3; every type not named in CLASSES is Other."""
    return CLASSES.index(ship_type) if ship_type in CLASSES else CLASSES.index("Other")


def scene_date(scene: str) -> str:
    """'S1D_IW_GRDH_1SDV_20261002T053204_...' -> '2026-10-02'."""
    m = re.search(r"_(\d{4})(\d{2})(\d{2})T\d{6}_", scene)
    if m is None:
        raise ValueError(f"no date in scene name {scene!r}")
    return "-".join(m.groups())


def training_rows(dets: pd.DataFrame) -> pd.DataFrame:
    """Keep detections paired with AIS, with a known length, that are not fixed objects."""
    keep = dets["mmsi"].notna() & ~dets["static"].astype(bool) & (dets["length"] > 0)
    rows = dets[keep].copy()
    rows["cls"] = rows["ship_type"].map(class_index)
    rows["date"] = rows["scene"].map(scene_date)
    return rows.reset_index(drop=True)


def cut_chip(db: np.ndarray, row: float, col: float, size: int = 64) -> np.ndarray | None:
    """Return the size x size window centred on (row, col), or None if it leaves the image."""
    half = size // 2
    r0, c0 = int(round(row)) - half, int(round(col)) - half
    if r0 < 0 or c0 < 0 or r0 + size > db.shape[0] or c0 + size > db.shape[1]:
        return None
    chip = db[r0:r0 + size, c0:c0 + size]
    if np.isnan(chip).any():
        return None
    return chip.astype(np.float32)


def normalise(chip: np.ndarray) -> np.ndarray:
    """Subtract the chip's median (the local sea level) and divide by 10 dB.

    The sea is brighter on windy days; removing the median makes chips from
    different dates comparable, so the network looks at the ship, not the weather.
    """
    return ((chip - np.median(chip)) / 10.0).astype(np.float32)


def split_by_date(dates: np.ndarray, test_dates: list[str]) -> np.ndarray:
    """True where the sample belongs to the test set (whole dates are held out)."""
    return np.isin(dates, test_dates)
