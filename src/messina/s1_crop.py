"""Cut the area of interest out of a Sentinel-1 GRD scene and map-project it.

A GRD scene is delivered in *radar geometry*: rows follow the satellite's
flight direction and columns the look direction, so the image is not on a map
grid. Instead it carries **GCPs** (ground control points): a grid of
(row, col) -> (lon, lat) tie points. We use them to

1. find which rows/cols contain our AOI, and read only that window
   (a full scene band is ~25,000 x 16,000 pixels, we need ~1/10 of it);
2. *reproject* the window onto a regular map grid (UTM, 10 m pixels), so
   each pixel has known coordinates and AIS positions can be drawn on top.

Values are the raw digital numbers (DN). For looking at ships we convert to
decibels, ``20 * log10(DN)``, which compresses the huge brightness range of
radar (calm sea is dark, steel hulls are extremely bright). Proper radiometric
calibration (sigma0) can come later.
"""

from __future__ import annotations

import logging
import zipfile
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.control import GroundControlPoint
from rasterio.crs import CRS
from rasterio.transform import GCPTransformer, from_origin
from rasterio.warp import Resampling, reproject
from rasterio.windows import Window

log = logging.getLogger("messina.s1_crop")

UTM33N = CRS.from_epsg(32633)  # covers 12-18 E; fine for the Oresund (~12.5 E)


def measurement_path(safe_zip: str | Path, pol: str = "vv") -> str:
    """GDAL path to the polarisation band TIFF inside the downloaded zip."""
    with zipfile.ZipFile(safe_zip) as zf:
        hits = [
            n for n in zf.namelist()
            if "/measurement/" in n and f"-{pol.lower()}-" in n and n.endswith(".tiff")
        ]
    if len(hits) != 1:
        raise FileNotFoundError(f"expected one {pol} measurement in {safe_zip}, got {hits}")
    return f"/vsizip/{Path(safe_zip).resolve()}/{hits[0]}"


def aoi_window(gcps: list[GroundControlPoint], aoi: dict[str, float], shape: tuple[int, int],
               pad: int = 200) -> Window:
    """Pixel window (in radar geometry) that contains the whole AOI."""
    t = GCPTransformer(gcps)
    lons = [aoi["lon_min"], aoi["lon_max"], aoi["lon_min"], aoi["lon_max"]]
    lats = [aoi["lat_min"], aoi["lat_min"], aoi["lat_max"], aoi["lat_max"]]
    rows, cols = t.rowcol(lons, lats)
    r0 = max(min(rows) - pad, 0)
    r1 = min(max(rows) + pad, shape[0])
    c0 = max(min(cols) - pad, 0)
    c1 = min(max(cols) + pad, shape[1])
    return Window(c0, r0, c1 - c0, r1 - r0)


def utm_grid(aoi: dict[str, float], res: float = 10.0):
    """Regular UTM 33N grid covering the AOI: returns (transform, width, height)."""
    tr = Transformer.from_crs("EPSG:4326", UTM33N, always_xy=True)
    xs, ys = tr.transform(
        [aoi["lon_min"], aoi["lon_max"], aoi["lon_min"], aoi["lon_max"]],
        [aoi["lat_min"], aoi["lat_min"], aoi["lat_max"], aoi["lat_max"]],
    )
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    width, height = int(np.ceil((x1 - x0) / res)), int(np.ceil((y1 - y0) / res))
    return from_origin(x0, y1, res, res), width, height


def crop_to_aoi(safe_zip: str | Path, aoi: dict[str, float], out_path: str | Path,
                pol: str = "vv", res: float = 10.0) -> Path:
    """Write a UTM GeoTIFF (float32 dB) of the AOI from one GRD scene."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(measurement_path(safe_zip, pol)) as src:
        gcps, gcp_crs = src.gcps
        win = aoi_window(gcps, aoi, (src.height, src.width))
        log.info("Reading window rows %d-%d, cols %d-%d of %dx%d",
                 win.row_off, win.row_off + win.height, win.col_off,
                 win.col_off + win.width, src.height, src.width)
        data = src.read(1, window=win).astype("float32")
    # Shift the GCPs so they refer to the window instead of the full scene.
    shifted = [
        GroundControlPoint(row=g.row - win.row_off, col=g.col - win.col_off,
                           x=g.x, y=g.y, z=g.z)
        for g in gcps
    ]
    transform, width, height = utm_grid(aoi, res)
    dst = np.full((height, width), np.nan, dtype="float32")
    data[data == 0] = np.nan  # 0 = no data (outside the swath)
    reproject(
        source=data, destination=dst, gcps=shifted, src_crs=gcp_crs,
        dst_transform=transform, dst_crs=UTM33N, resampling=Resampling.bilinear,
        src_nodata=np.nan, dst_nodata=np.nan,
    )
    with np.errstate(divide="ignore", invalid="ignore"):
        db = 20 * np.log10(dst)
    with rasterio.open(
        out_path, "w", driver="GTiff", width=width, height=height, count=1,
        dtype="float32", crs=UTM33N, transform=transform, nodata=np.nan,
        compress="deflate", tiled=True,
    ) as out:
        out.write(db, 1)
    log.info("Wrote %s (%dx%d px, %.0f m)", out_path, width, height, res)
    return out_path
