"""Find objects that never move (wind turbines, bridge pillars, buoys).

A ship is in a different place in every image; a wind turbine is in exactly
the same place every time. So we pool the detections of many scenes and look
for spots that are detected again and again.

Method: for every detection, count in how many *different scenes* there is a
detection within ``radius`` metres. If that number reaches ``min_scenes``,
the spot is "static" and every detection there is flagged.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree


def flag_static(dets: pd.DataFrame, radius: float = 60.0, min_scenes: int = 3) -> pd.Series:
    """Return a boolean Series: True where the detection is a fixed object.

    Args:
        dets: Detections from several scenes, with columns x, y (UTM metres)
            and scene (an identifier of the image they came from).
        radius: Two detections closer than this are "the same spot". Fixed
            structures repeat to within a few pixels; 60 m = 6 px.
        min_scenes: How many different scenes must show the spot.
    """
    if dets.empty:
        return pd.Series([], dtype=bool, index=dets.index)
    xy = dets[["x", "y"]].to_numpy()
    scenes = dets["scene"].to_numpy()
    tree = cKDTree(xy)
    neighbours = tree.query_ball_point(xy, r=radius)
    n_scenes = np.array([len(set(scenes[idx])) for idx in neighbours])
    return pd.Series(n_scenes >= min_scenes, index=dets.index)
