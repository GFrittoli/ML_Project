# The code, explained line by line

This file walks through every module in `src/messina/` and every script in
`scripts/`, in the order the data flows. Code is quoted in small blocks, and
each block is followed by what it does and why.

The math behind the logic (formulas, statistics, geometry) is in
[`math.md`](math.md). For a shorter tour, see [`code-walkthrough.md`](code-walkthrough.md).

**This file is updated every time code is added or changed.**

---

## 0. Python basics that appear everywhere

| Pattern | Meaning |
|---|---|
| `from __future__ import annotations` | Lets type hints such as `str \| Path` work smoothly. It doesn't change behaviour. |
| `def f(x: int, y: float = 2.0) -> str:` | A function. `x: int` is a *type hint* (documentation, not enforcement). `= 2.0` is a default value. `-> str` is what the function returns. |
| `"""..."""` under a `def` | The *docstring*: the function's own documentation. |
| `log = logging.getLogger("name")` and `log.info(...)` | Prints timestamped progress messages instead of `print`, which can also go to a file. |
| `Path("data") / "raw"` | `pathlib` builds file paths with `/`, which works on every operating system. |
| `with open(...) as fh:` | Opens something and **closes it automatically** at the end of the block, even after an error. |
| `np.` / `pd.` | NumPy (fast arrays of numbers) and pandas (tables called *DataFrames*). |
| `df[mask]` | Keeps the rows of a table where `mask` is `True`. |
| `if __name__ == "__main__": sys.exit(main())` | At the bottom of scripts: run `main()` only when the file is executed, not when it's imported. The exit code (0 = OK) goes back to the shell. |

---

## 1. `src/messina/dma_ais.py`: Danish AIS download and filter

### Imports and constants

```python
import tomllib, urllib.error, urllib.request, zipfile
from datetime import date
import pandas as pd
```
`tomllib` reads TOML config files. `urllib` downloads over HTTP. `zipfile`
reads zip archives. All three are built into Python, so nothing extra to install.

```python
CHUNK_ROWS = 1_000_000
DOWNLOAD_BLOCK = 1 << 20  # 1 MiB
```
- `1_000_000`: underscores make big numbers readable, and Python ignores them.
- `1 << 20` means 2²⁰ = 1,048,576 bytes = 1 MiB (a *bit shift*).

```python
COLUMNS = {"# Timestamp": "timestamp", "Type of mobile": "mobile_type", "MMSI": "mmsi", ...}
SHIP_MOBILE_TYPES = ("Class A", "Class B")
```
A dictionary from original CSV column names to short names. Only these
columns are ever loaded. The tuple lists the AIS transmitter classes we keep
(ships), which leaves out base stations and buoys.

### `load_config(path)`

```python
with open(path, "rb") as fh:
    cfg = tomllib.load(fh)
```
Opens the file in binary mode (`"rb"`, which `tomllib` requires) and parses it into
nested dictionaries, e.g. `cfg["aoi"]["lat_min"]`.

```python
for section, keys in {"source": ("base_url",), "aoi": (...), "output": (...)}.items():
    if section not in cfg:
        raise KeyError(f"config is missing section [{section}]")
    for key in keys:
        if key not in cfg[section]:
            raise KeyError(f"config is missing {section}.{key}")
return cfg
```
Checks that every required setting exists, and stops with a clear message if
one is missing. `f"..."` is an *f-string*: `{section}` gets replaced by the
variable's value.

### `zip_name(day)` and `candidate_urls(base_url, day)`

```python
return f"aisdk-{day:%Y-%m-%d}.zip"
```
`{day:%Y-%m-%d}` formats a date as `2026-11-20`.

```python
base = base_url.rstrip("/")
return [f"{base}/{name}", f"{base}/{day:%Y}/{name}"]
```
`rstrip("/")` removes a trailing slash so we never produce `//`. It returns two
URLs: recent files sit at the top level, older ones in a year folder.

### `download_day(base_url, day, raw_dir, attempts)` and `_find_url`

```python
if dest.exists():
    return dest
part = dest.with_suffix(".zip.part")
url, total = _find_url(base_url, day)
```
If the finished zip already exists, it stops here (*idempotent*: running it twice
does no extra work). Otherwise `_find_url` sends a **HEAD** request (asks
"does this file exist and how big is it?" without downloading it) to each
candidate URL, and returns the first that exists plus its size `total`.

```python
for attempt in range(1, attempts + 1):
    done = part.stat().st_size if part.exists() else 0
    if done >= total:
        break
    req = urllib.request.Request(url, headers={"Range": f"bytes={done}-"})
```
Up to 8 attempts. `done` = how many bytes we already have on disk.
The **`Range: bytes=N-`** header asks the server for the file *starting at byte N*,
so after a dropped connection we **resume** instead of starting over.

**Why this exists (real bug, 12 Dec):** the Danish server closed the connection
after 88 of 568 MB *without any error*. The old code thought it was finished and
renamed the partial file to `.zip`, and the filter then crashed with
`BadZipFile`. Lesson: **never trust that a download is complete; check its size.**

```python
with urllib.request.urlopen(req, timeout=60) as resp:
    if done and getattr(resp, "status", 206) != 206:
        done = 0
        part.unlink()
```
A server that honours `Range` answers with status **206 Partial Content**.
If it answers 200 instead, it's sending the whole file again, so we delete the
partial file and start over (appending would corrupt it).

```python
    with open(part, "ab") as fh:
        while block := resp.read(DOWNLOAD_BLOCK):
            fh.write(block)
            done += len(block)
```
`"ab"` = **a**ppend in **b**inary mode: new bytes go after the existing ones.
`:=` (the "walrus" operator) reads 1 MiB *and* checks that it isn't empty in one step.

```python
except (OSError, urllib.error.URLError) as exc:
    log.warning("  connection problem: %s", exc)
...
if done != total:
    raise IOError(...)
part.rename(dest)
```
A network error just triggers the next attempt. At the end, the file is only
renamed to `.zip` if its size is **exactly** what the server announced.

### `scripts/fetch_dma_ais.py`: skipping finished days
```python
if (processed_dir / f"aisdk-{day:%Y-%m-%d}.parquet").exists():
    continue
```
If that day's Parquet already exists, it skips the day, even when the zip was deleted
with `--delete-zip`, so re-running a batch never downloads the same day twice.

### `_clean_chunk(chunk, aoi)`

```python
chunk = chunk.rename(columns=COLUMNS)
mask = (
    chunk["mobile_type"].isin(SHIP_MOBILE_TYPES)
    & chunk["lat"].between(aoi["lat_min"], aoi["lat_max"])
    & chunk["lon"].between(aoi["lon_min"], aoi["lon_max"])
)
out = chunk.loc[mask].copy()
```
- `isin`: True where the value is in the list.
- `between(a, b)`: True where a ≤ value ≤ b. Missing values (NaN) give False.
- `&` combines conditions element by element (both must hold). Each condition is in brackets.
- `.loc[mask]` keeps the True rows. `.copy()` makes an independent table, so later edits don't touch the original.

```python
out["timestamp"] = pd.to_datetime(out["timestamp"], format="%d/%m/%Y %H:%M:%S", utc=True)
for col in ("sog", "cog", "heading", "width", "length", "draught"):
    out[col] = pd.to_numeric(out[col], errors="coerce")
```
Converts the text `20/11/2026 05:23:41` into a real UTC time. `format` tells
pandas the exact pattern (day first!). `to_numeric(..., errors="coerce")` turns
text into numbers, and anything unreadable becomes NaN instead of crashing.

```python
mmsi = pd.to_numeric(out["mmsi"], errors="coerce")
bad = int(mmsi.isna().sum())
if bad:
    log.warning("  dropped %d rows with an invalid MMSI", bad)
out = out.loc[mmsi.notna()].copy()
out["mmsi"] = mmsi.loc[mmsi.notna()].astype("int64")
```
Same idea for the ship ID: bad IDs are counted, reported and dropped, then the
column becomes a 64-bit integer.

### `filter_day(zip_path, aoi, processed_dir)`

```python
with zipfile.ZipFile(zip_path) as zf:
    csv_names = [n for n in zf.namelist() if n.endswith(".csv")]
```
A *list comprehension*: "every name in the zip that ends with .csv". We expect
exactly one.

```python
    with zf.open(csv_names[0]) as fh:
        reader = pd.read_csv(fh, usecols=list(COLUMNS), dtype=str, chunksize=CHUNK_ROWS)
        for chunk in reader:
            n_in += len(chunk)
            for col in ("Latitude", "Longitude"):
                chunk[col] = pd.to_numeric(chunk[col], errors="coerce")
            kept.append(_clean_chunk(chunk, aoi))
```
- `zf.open` decompresses **as it reads**, so the 2.7 GB CSV never lands on disk.
- `chunksize` turns `read_csv` into a loop that hands over 1 million rows at a time, which keeps memory flat.
- `dtype=str` reads everything as text first (safe), then we convert the columns we need.
- Each cleaned chunk (about 5% of the rows) is added to the `kept` list.

```python
df = pd.concat(kept, ignore_index=True)
df.to_parquet(dest, index=False)
```
Glues the pieces into one table, numbers the rows 0..N again, and saves it as
Parquet.

### `scripts/fetch_dma_ais.py`

```python
parser.add_argument("start", type=date.fromisoformat)
parser.add_argument("--end", type=date.fromisoformat)
parser.add_argument("--delete-zip", action="store_true")
```
`argparse` reads the command line. `type=date.fromisoformat` turns
`"2026-11-20"` into a date. `action="store_true"` makes `--delete-zip` an
on/off switch.

```python
day, end = args.start, args.end or args.start
while day <= end:
    zip_path = download_day(...)
    filter_day(zip_path, cfg["aoi"], processed_dir)
    if args.delete_zip:
        zip_path.unlink()
    day += timedelta(days=1)
```
`args.end or args.start`: if no `--end` was given, do one day. The loop runs
day by day. `unlink()` deletes a file.

---

## 2. `src/messina/s1_catalog.py`: which satellite images exist?

```python
def aoi_polygon(aoi):
    return box(aoi["lon_min"], aoi["lat_min"], aoi["lon_max"], aoi["lat_max"])
```
`shapely.geometry.box` makes a rectangle polygon. Note the order: **x = longitude, y = latitude**.

```python
flt = (
    "Collection/Name eq 'SENTINEL-1'"
    f" and OData.CSC.Intersects(area=geography'SRID=4326;{poly}')"
    f" and ContentDate/Start ge {start:%Y-%m-%d}T00:00:00.000Z"
    ...
)
params = {"$filter": flt, "$top": str(top), "$orderby": "ContentDate/Start asc"}
return ODATA_URL + "?" + urllib.parse.urlencode(params)
```
Builds a search in the catalogue's query language (OData): "Sentinel-1 *and*
footprint intersects our rectangle *and* within these dates *and* product type
IW_GRDH_1S". `SRID=4326` means plain latitude/longitude. `urlencode` escapes
spaces and quotes so the text can travel inside a URL.

```python
def footprint_wkt(odata_footprint):
    if text.startswith("geography'"):
        text = text[len("geography'"):].rstrip("'")
    if text.upper().startswith("SRID="):
        text = text.split(";", 1)[1]
```
The catalogue wraps each image outline as `geography'SRID=4326;POLYGON((...))'`.
This peels off the wrapper and keeps the plain `POLYGON((...))` text (WKT, *well-known text*).

```python
fp = wkt.loads(footprint_wkt(p["Footprint"]))
...
"pass": "descending" if start.hour < 12 else "ascending",
"aoi_coverage": round(fp.intersection(area).area / area.area, 3),
```
- `wkt.loads` turns the text into a shapely polygon.
- The pass direction is a shortcut: over Europe, morning passes fly north→south (descending) and evening passes south→north (ascending).
- **Coverage** = area of (image ∩ our box) ÷ area of our box. 1.0 means the whole box is in the image.

```python
def fetch_all(url, page_size=1000):
    products = []
    while url:
        with urllib.request.urlopen(url, timeout=120) as r:
            data = json.load(r)
        page = data.get("value", [])
        products.extend(page)
        if data.get("@odata.nextLink"):
            url = data["@odata.nextLink"]
        elif len(page) == page_size:
            url = _with_skip(url, len(products))
        else:
            url = ""
    return products
```
**Pagination**: the server sends at most 1,000 results per answer. Keep asking
until an answer is short. If the server gives a "next page" link we follow it,
otherwise we add `$skip=<already received>`. `url = ""` is false, so it ends
the `while`.

### `scripts/search_s1.py`
It loads the AOI, calls `search`, keeps rows with `aoi_coverage >= --min-coverage`,
saves `data/processed/s1_catalog.csv` and prints the table plus the total GB.

---

## 3. `src/messina/s1_download.py`: download an image

```python
def credentials_from_env():
    user = os.environ.get("CDSE_USERNAME", "").strip()
    ...
    if not user or not password:
        raise MissingCredentialsError(...)
```
Reads the login from environment variables (filled from `.env` by
`load_dotenv`). `.strip()` removes accidental spaces. With no login, the program
stops with a clear message.

```python
body = urllib.parse.urlencode({"grant_type": "password", "client_id": "cdse-public",
                               "username": username, "password": password}).encode()
return urllib.request.Request(TOKEN_URL, data=body, method="POST")
```
Builds an **OAuth2 token request**: we POST our login once and get back an
*access token*, a long random string valid for about 10 minutes. `.encode()` turns text into bytes.

```python
with urllib.request.urlopen(token_request(username, password), timeout=60) as r:
    return json.load(r)["access_token"]
```
Sends it and pulls `access_token` out of the JSON answer.

```python
req = urllib.request.Request(DOWNLOAD_URL.format(id=product_id),
                             headers={"Authorization": f"Bearer {token}"})
```
Every download request carries the header `Authorization: Bearer <token>`.
That proves we're logged in without sending the password again.

The rest copies the `.part` pattern from the AIS downloader. There's one extra safety check:
```python
if total and done != total:
    raise IOError(f"incomplete download: ...")
```
If the connection dropped early, we refuse to rename the file.

### `scripts/download_s1.py`
```python
picked = cat[cat["start_utc"].str[:10].isin(args.dates)]
for row in picked.itertuples():
    token = get_token(user, password)
    download_product(row.id, row.name, token, args.out_dir)
```
`.str[:10]` takes the first 10 characters of the time text (`2026-11-20`) to
match the requested dates. It gets a **fresh token for each image**, because a
download can outlast a token's 10 minutes.

---

## 4. `src/messina/s1_crop.py`: cut out and map-project the image

```python
UTM33N = CRS.from_epsg(32633)
```
A *coordinate reference system*: UTM zone 33 North measures positions in
**metres** (easting, northing) instead of degrees. That's ideal for 10 m pixels
and distances. EPSG:32633 is its official code.

### `measurement_path(safe_zip, pol)`
```python
hits = [n for n in zf.namelist()
        if "/measurement/" in n and f"-{pol.lower()}-" in n and n.endswith(".tiff")]
return f"/vsizip/{Path(safe_zip).resolve()}/{hits[0]}"
```
The product zip contains a `measurement/` folder with one TIFF per polarisation
(VV and VH). We pick VV. `/vsizip/` is a GDAL trick that lets rasterio read
a file **inside** a zip without unzipping it.

### `aoi_window(gcps, aoi, shape, pad)`
```python
t = GCPTransformer(gcps)
rows, cols = t.rowcol(lons, lats)
```
The raw image has ground control points (pixel ↔ lon/lat). The transformer fits
a smooth function through them, so we can ask "which pixel is at this
lon/lat?". We do that for the 4 corners of our box.

```python
r0 = max(min(rows) - pad, 0)
r1 = min(max(rows) + pad, shape[0])
...
return Window(c0, r0, c1 - c0, r1 - r0)
```
Takes the smallest rectangle of pixels around those 4 points, adds a 200-pixel
margin, and clips to the image edges. `Window(col, row, width, height)`.

### `utm_grid(aoi, res)`
```python
tr = Transformer.from_crs("EPSG:4326", UTM33N, always_xy=True)
xs, ys = tr.transform([lon corners], [lat corners])
x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
width, height = int(np.ceil((x1 - x0) / res)), int(np.ceil((y1 - y0) / res))
return from_origin(x0, y1, res, res), width, height
```
Converts the box corners to UTM metres, then defines an output grid of 10 m
squares covering them. `from_origin(left, top, 10, 10)` builds the *affine
transform*: the rule "pixel (row, col) → map (x, y)". `np.ceil` rounds up so
the grid fully covers the box.

### `crop_to_aoi(...)`
```python
with rasterio.open(measurement_path(safe_zip, pol)) as src:
    gcps, gcp_crs = src.gcps
    win = aoi_window(gcps, aoi, (src.height, src.width))
    data = src.read(1, window=win).astype("float32")
```
Opens the VV band, reads its GCPs, and reads **only our window** (band 1) as
32-bit floats.

```python
shifted = [GroundControlPoint(row=g.row - win.row_off, col=g.col - win.col_off,
                              x=g.x, y=g.y, z=g.z) for g in gcps]
```
The GCPs refer to the full image. Our array starts at `(row_off, col_off)`, so
we subtract that from every GCP. Otherwise they'd point to the wrong pixels.

```python
dst = np.full((height, width), np.nan, dtype="float32")
data[data == 0] = np.nan
reproject(source=data, destination=dst, gcps=shifted, src_crs=gcp_crs,
          dst_transform=transform, dst_crs=UTM33N, resampling=Resampling.bilinear, ...)
```
Makes an empty output grid (NaN = no data) and marks 0-valued pixels as no
data. `reproject` fills each output pixel by finding where it falls in the
radar image (through the GCPs) and blending the 4 nearest pixels (*bilinear*).

```python
with np.errstate(divide="ignore", invalid="ignore"):
    db = 20 * np.log10(dst)
```
Converts to **decibels** (see math.md). `errstate` silences the warning about
log(NaN).

```python
with rasterio.open(out_path, "w", driver="GTiff", ..., crs=UTM33N, transform=transform,
                   nodata=np.nan, compress="deflate", tiled=True) as out:
    out.write(db, 1)
```
Writes a GeoTIFF: the pixels plus the map information (CRS + transform), so
any GIS program knows where every pixel is. `deflate` compresses losslessly.
`tiled` stores it in blocks, so reading a small window later is fast.

---

## 5. `src/messina/ais_match.py`: where was each ship at image time?

```python
near = ais[(ais["timestamp"] >= when - max_gap) & (ais["timestamp"] <= when + max_gap)]
for mmsi, g in near.sort_values("timestamp").groupby("mmsi"):
```
Keeps reports within ±5 minutes of the image, sorts them by time, and handles
one ship (`mmsi`) at a time. `g` is that ship's mini-table.

```python
before = g[g["timestamp"] <= when]
after = g[g["timestamp"] >= when]
if before.empty or after.empty:
    continue
a, b = before.iloc[-1], after.iloc[0]
```
`a` = the last report before the image, `b` = the first after it. If one side is
missing, we skip the ship (no guessing). `iloc[-1]` is the last row, `iloc[0]` the first.

```python
span = (b["timestamp"] - a["timestamp"]).total_seconds()
f = 0.0 if span == 0 else (when - a["timestamp"]).total_seconds() / span
"lat": a["lat"] + f * (b["lat"] - a["lat"]),
"lon": a["lon"] + f * (b["lon"] - a["lon"]),
```
**Linear interpolation** (math.md §4). `f` is the fraction of the way from `a` to `b`.

```python
"gap_s": min((when - a["timestamp"]).total_seconds(), (b["timestamp"] - when).total_seconds()),
```
How far, in seconds, the nearest real report is. Small = trustworthy position.

### `scripts/overlay_ais.py`
```python
start, stop = re.findall(r"_(\d{8}T\d{6})", name)[:2]
return t0 + (t1 - t0) / 2
```
A *regular expression* finds the two `YYYYMMDDTHHMMSS` times in the product
name (start and stop of the 25-second acquisition). We use the midpoint.

```python
to_utm = Transformer.from_crs("EPSG:4326", UTM33N, always_xy=True)
ships["x"], ships["y"] = to_utm.transform(ships["lon"].values, ships["lat"].values)
```
Puts the AIS positions into the same metres coordinate system as the image.

```python
lo, hi = np.nanpercentile(img, [2, 99.5])
ax.imshow(img, cmap="gray", vmin=lo, vmax=hi, extent=(b.left, b.right, b.bottom, b.top))
```
Contrast stretch: the darkest 2% turn black and the brightest 0.5% turn white.
`extent` lines the picture up with map coordinates, so the AIS points land in the right place.

---

## 6. `src/messina/detect.py`: find ships

### `db_to_linear(db)`
```python
return np.power(10.0, db / 10.0)
```
Undoes the dB conversion and gives **intensity** (DN²), which is what the
statistics need. See math.md §2.

### `sea_mask(db, block, threshold_db, coast_buffer, min_water_px)`
```python
valid = np.isfinite(db)
filled = np.where(valid, db, np.nanmedian(db))
```
`valid` = pixels with data. `np.where(cond, a, b)` picks `a` where cond is
True, else `b`, so gaps get filled with the median to keep the filters happy.

```python
smooth = ndimage.median_filter(filled[::5, ::5], size=max(block // 5, 3))
smooth = np.repeat(np.repeat(smooth, 5, axis=0), 5, axis=1)[: db.shape[0], : db.shape[1]]
```
- `filled[::5, ::5]` takes every 5th pixel (a 50 m preview, 25× less work).
- `median_filter(size=10)` replaces each pixel with the median of a 10×10 neighbourhood (500 m), which smooths out speckle and ships.
- `np.repeat` blows it back up to full size, and the slice trims any extra edge.

```python
if threshold_db is None:
    threshold_db = otsu_threshold(smooth[valid])
sea = (smooth < threshold_db) & valid
```
Picks the sea/land threshold automatically (Otsu, math.md §5). Sea = darker than it.

```python
sea = ndimage.binary_opening(sea, iterations=3)
sea = ndimage.binary_closing(sea, iterations=10)
```
*Morphology* (math.md §6). **Opening** erases small specks of "sea" (e.g. dark
fields on land). **Closing** fills small holes in the sea (e.g. where a big ship
raised the average).

```python
labels, n = ndimage.label(sea)
sizes = ndimage.sum(sea, labels, np.arange(1, n + 1))
keep = np.flatnonzero(sizes >= min_water_px) + 1
sea = np.isin(labels, keep)
```
- `label` gives every separate blob of water its own number 1..n.
- `sum` counts the pixels of each blob.
- `flatnonzero` finds which blobs are at least 50 km². We add 1 because label numbers start at 1 while array positions start at 0.
- `isin` keeps only those blobs, which drops lakes.

```python
sea = ndimage.binary_erosion(sea, iterations=coast_buffer)
```
**Erosion** shaves 1 pixel off the sea's edge per iteration. 50 iterations = 500 m away from the coast.

### `otsu_threshold(values, bins)`
```python
hist, edges = np.histogram(values, bins=bins)
centers = (edges[:-1] + edges[1:]) / 2
w0 = np.cumsum(hist); w1 = w0[-1] - w0
m0 = np.cumsum(hist * centers) / np.maximum(w0, 1)
m1 = (np.sum(hist * centers) - np.cumsum(hist * centers)) / np.maximum(w1, 1)
between = w0 * w1 * (m0 - m1) ** 2
```
Builds a 256-bar histogram. For **every possible cut** at once (thanks to
`cumsum`, running totals): `w0`, `w1` = how many values fall below/above the cut,
`m0`, `m1` = their averages. `between` is Otsu's score (math.md §5).
`np.maximum(w0, 1)` avoids dividing by zero.

```python
best = np.flatnonzero(between >= between.max() * (1 - 1e-9))
return float(centers[best].mean())
```
If several cuts tie (an empty gap between sea and land), it takes the middle of them.

### `cfar(intensity, sea, guard, background, k)`
```python
x = np.where(sea, intensity, 0.0)
w = sea.astype(float)
```
`x` = intensity on sea, 0 on land. `w` = 1 on sea, 0 on land (a *weight*), so
land never pollutes the sea statistics.

```python
def box_sum(a, size):
    return ndimage.uniform_filter(a, size=size, mode="constant") * size * size
```
`uniform_filter` computes the **average** over a size×size square around each
pixel, very fast. Multiplying by size² turns the average into a **sum**.

```python
n  = box_sum(w, background) - box_sum(w, guard)
s1 = box_sum(x, background) - box_sum(x, guard)
s2 = box_sum(x * x, background) - box_sum(x * x, guard)
```
Big square minus small square = **ring**. For every pixel we get:
`n` = number of sea pixels in the ring, `s1` = sum of their intensities,
`s2` = sum of squared intensities.

```python
mean = s1 / n
var = np.maximum(s2 / n - mean**2, 0.0)
enough = n > 0.25 * (background**2 - guard**2)
return sea & enough & (intensity > mean + k * np.sqrt(var))
```
Mean and variance from the sums (math.md §7). `np.maximum(..., 0)` guards
against tiny negative values from rounding. `enough`: at least 25% of the ring
must be sea. Detection = on sea, with a valid ring, and brighter than
mean + k·std.

### `group_detections(hits, db, transform, min_pixels)`
```python
labels, n = ndimage.label(hits, structure=np.ones((3, 3)))
```
Numbers each group of touching detected pixels. `np.ones((3,3))` means
diagonal neighbours count as touching (*8-connectivity*).

```python
weights = np.where(hits, db_to_linear(np.nan_to_num(db, nan=0.0)), 0.0)
rows_cols = ndimage.center_of_mass(weights, labels, idx)
sizes = ndimage.sum(hits, labels, idx)
peaks = ndimage.maximum(np.nan_to_num(db, nan=-np.inf), labels, idx)
slices = ndimage.find_objects(labels)
```
For each object: the **brightness-weighted centre** (math.md §8), the number
of pixels, the brightest value, and the bounding box (`slices`).

```python
if size < min_pixels:
    continue
x, y = rasterio.transform.xy(transform, r, c)
h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
```
Skips tiny objects. Converts the centre's (row, col) into map metres with the
affine transform. The bounding box height/width gives a rough length in pixels.

### `match_ais(dets, ships, max_dist)`
```python
d = np.hypot(dets["x"].values[:, None] - ships["x"].values[None, :],
             dets["y"].values[:, None] - ships["y"].values[None, :])
```
*Broadcasting*: `[:, None]` makes a column and `[None, :]` a row, so the
subtraction produces a full table, **every detection × every ship**.
`hypot(dx, dy)` = √(dx²+dy²), the straight-line distance in metres.

```python
rows, cols = linear_sum_assignment(np.where(d <= max_dist, d, 1e9))
for r, c in zip(rows, cols):
    if d[r, c] > max_dist:
        continue
```
The **Hungarian algorithm** (math.md §9) finds the one-to-one pairing with the
smallest total distance. Pairs beyond 1 km get a huge cost (1e9) so they're
never preferred, and they're thrown away afterwards.

```python
out.loc[out.index[r], ["mmsi", "ship_type", "length", "sog", "match_dist"]] = [...]
```
Copies the ship's AIS info onto the matched detection row.

### `median_composite(paths, block_rows)` and `scripts/build_sea_mask.py`: one mask for all dates

**Why:** the per-image mask varied from 14% to 42% "sea" depending on the day
(windy sea looks bright like land, wet fields look dark like sea), and some
detections ended up on land. A mask built from **all dates together** is stable.

```python
srcs = [rasterio.open(p) for p in paths]
if any((s.height, s.width) != (height, width) for s in srcs):
    raise ValueError("all images must share the same grid")
```
Opens every cropped image. They must all be on the same 10 m UTM grid, which
`crop_to_aoi` guarantees, because pixel (r, c) has to be the same spot in every image.

```python
for r0 in range(0, height, block_rows):
    win = ((r0, min(r0 + block_rows, height)), (0, width))
    stack = np.stack([s.read(1, window=win) for s in srcs])
    out[win[0][0]:win[0][1]] = np.nanmedian(stack, axis=0)
```
Works in **strips** of 1,000 rows so memory stays small. `np.stack` piles the
same strip from all 11 images into a 3-D array (date × row × col).
`np.nanmedian(..., axis=0)` takes the median **along the date axis** for every
pixel, ignoring NaN (no data).

```python
finally:
    for s in srcs:
        s.close()
```
`finally` runs even if something fails, so files are always closed.

`build_sea_mask.py` runs the usual `sea_mask()` on that median image and saves
`sea_mask.tif` (1 = sea) plus the composite itself.

In `detect_ships.py`:
```python
if shared.exists():
    with rasterio.open(shared) as m:
        sea = (m.read(1) == 1) & np.isfinite(db)
```
If the shared mask exists, it's used, limited to pixels this particular image
actually covers (`isfinite`: not NaN). Otherwise it falls back to the old per-image mask.

### `scripts/detect_ships.py`
It runs the four steps above and logs counts and timings. Then it:
```python
rows, cols = rasterio.transform.rowcol(transform, ships["x"], ships["y"])
ships.loc[inside, "on_open_sea"] = sea[np.array(rows)[inside], np.array(cols)[inside]]
```
looks up each AIS ship's pixel in the sea mask, so we only judge the detector on
ships it could actually see (not ones in port). Then it saves
`data/processed/detections/<scene>.csv` and draws green/red/yellow markers.

---

## 7. `src/messina/static_clutter.py`: things that never move

```python
xy = dets[["x", "y"]].to_numpy()
scenes = dets["scene"].to_numpy()
```
Takes the detections of **all** images together: their map positions (an N×2
array) and the image each came from.

```python
tree = cKDTree(xy)
neighbours = tree.query_ball_point(xy, r=radius)
```
A **k-d tree** is an index that answers "which points are within 60 m of this
one?" quickly, without comparing every pair (math.md §13).
`query_ball_point` returns, for every detection, the list of row numbers of its
neighbours, itself included.

```python
n_scenes = np.array([len(set(scenes[idx])) for idx in neighbours])
return pd.Series(n_scenes >= min_scenes, index=dets.index)
```
For each detection: look up the scenes of its neighbours, and `set(...)` removes
duplicates, so two detections in the *same* image count once. If the spot shows
up in at least 3 different images, it's static (True).

## 8. `scripts/process_scenes.py`: run everything on every image

```python
for safe_zip in sorted((PROJECT_ROOT / "data/raw/s1").glob("*.SAFE.zip")):
    scene = safe_zip.name.removesuffix(".SAFE.zip")
    day = f"{scene[17:21]}-{scene[21:23]}-{scene[23:25]}"
```
Loops over every downloaded image. `glob` finds files matching a pattern. The
date is cut out of the product name by position: characters 17–24 are `YYYYMMDD`.

```python
if not (ais_dir / f"aisdk-{day}.parquet").exists():
    continue
if not (PROJECT_ROOT / f"data/processed/labels/{scene}.csv").exists():
    run("overlay_ais.py", str(safe_zip))
run("detect_ships.py", scene)
```
Skips images whose AIS day isn't ready yet. It crops and computes AIS positions only if
not already done, then runs detection. `run` starts the other script with
`subprocess.run(..., check=True)`, the same as typing it in a terminal, and stops if
it fails.

```python
dets = pd.concat(frames, ignore_index=True)
dets["static"] = flag_static(dets, radius=args.radius, min_scenes=args.min_scenes)
```
Stacks all images' detections into one table and adds the `static` column.
The summary counts: training examples (paired with AIS), static objects, and
moving objects without AIS.

---

## 11. `scripts/keep_awake.sh`: don't let the laptop sleep during long jobs

```bash
set -euo pipefail
```
Bash "strict mode": stop on any error (`-e`), on unset variables (`-u`), and on
a failure anywhere in a pipe (`pipefail`).

**Layer 1: GNOME (screen and desktop idle).**
```bash
gnome-session-inhibit --inhibit idle --inhibit suspend --app-id ML_Project \
  --reason "project jobs running" --inhibit-only &
GNOME_PID=$!
trap 'kill "$GNOME_PID" 2>/dev/null || true' EXIT
```
The desktop normally blanks and locks the screen after 5 minutes of no
keyboard or mouse use. That *looks* like sleep, even though the computer keeps
working (on 12 Dec the system logs showed **0 real suspends** while downloads
continued). This asks GNOME not to treat the session as idle. `--inhibit-only`
means "just hold the block". `&` runs it in the background, `$!` is its process
id, and `trap ... EXIT` kills it automatically when the script ends, however it
ends.

**Layer 2: the system (real sleep, including closing the lid).**
```bash
systemd-inhibit --what="sleep:idle:handle-lid-switch" --who=ML_Project --mode=block "$@"
```
Asks Linux's power manager to block sleep, idle suspend, and suspend-on-lid-close
**for as long as the wrapped command runs**. `"$@"` is the command you passed.

```bash
PATTERN='scripts/(fetch_dma_ais|download_s1|process_scenes|detect_ships|overlay_ais|train)'
... bash -c "while pgrep -f '$PATTERN' >/dev/null; do sleep 60; done"
```
With no command given, the wrapped command is a small loop: every minute,
`pgrep -f` checks whether any project script is still running. When none is
left, the loop ends and both blocks are released.

Check it's active: `systemd-inhibit --list` and `gnome-session-inhibit -l`
(both show `ML_Project`).

**Bug found while writing this:** at first both tools were chained in one command,
but `gnome-session-inhibit` tried to read the *other* tool's options
(`--what=...`) as its own and refused to start. That's why it now runs separately
in the background.

---

## 9. `src/messina/ais_recorder.py` (parked, Messina live feed)

The short version is in `code-walkthrough.md` §2. The key lines:

```python
async with websockets.connect(url, open_timeout=15) as ws:
    await asyncio.wait_for(ws.send(json.dumps(subscription)), SUBSCRIBE_DEADLINE_S)
    async for raw in ws:
```
`async`/`await` lets the program wait for network messages without freezing,
while a second task prints status every 60 s. `async for` handles each message
as it arrives.

```python
sleep_s = delay + random.uniform(0, delay / 2)
await asyncio.sleep(sleep_s)
delay = min(delay * 2, BACKOFF_MAX_S)
```
Exponential backoff with jitter: wait 1, 2, 4… s (max 60), plus a random extra.

---

## 10. Tests (`tests/`)

Each `test_*` function builds tiny fake data and `assert`s the result.
Examples:
- `test_filter_day_keeps_only_ships_in_aoi`: a 4-row fake zip. Only the 2 ships inside the box survive.
- `test_interpolates_halfway`: reports at −10 s and +10 s. The position at 0 s must be exactly halfway.
- `test_cfar_finds_both_ships_and_little_else`: a synthetic 400×400 image with land, speckle and 2 "ships". The detector must find exactly 2 objects.
- `test_match_ais_one_to_one_with_distance_limit`: checks the Hungarian pairing beats the greedy "closest first" choice.
- `test_turbine_seen_in_every_scene_is_static_ship_is_not`: a fake turbine (same spot in 4 images) is flagged, and a ship moving 800 m between images is not.
- `test_cut_chip_centred_and_refuses_edges`: a bright pixel at (50, 50) must land in the middle of the chip. Chips that leave the image or contain empty (NaN) pixels are refused.
- `test_normalise_removes_sea_level`: the same chip made 7 dB brighter (a windier day) must give exactly the same normalised chip.
- `test_shipnet_output_shapes`: 5 fake chips in, 5×4 class scores and 5 lengths out.
- `test_augment_keeps_pixel_values`: rotating or mirroring moves pixels around but never changes them.

`monkeypatch` (in `test_fetch_all_paginates`) temporarily swaps the real
internet call for a fake one, so the test runs offline in milliseconds.

---

## 12. `src/messina/chips.py`: small images around each ship

```python
CLASSES = ["Cargo", "Tanker", "Passenger", "Other"]

def class_index(ship_type) -> int:
    return CLASSES.index(ship_type) if ship_type in CLASSES else CLASSES.index("Other")
```
AIS has about 15 ship types, but most have only a handful of examples (7 military,
3 pilot boats…). A network can't learn a class from 3 pictures, so everything
except the three big groups goes into **Other** (tugs, dredgers, fishing,
sailing…). `CLASSES.index("Tanker")` gives 1: the network works with numbers, not words.

```python
m = re.search(r"_(\d{4})(\d{2})(\d{2})T\d{6}_", scene)
```
`scene_date` pulls the date out of the product name with a **regular expression**:
`\d{4}` means "4 digits", the brackets capture year, month and day, and `T\d{6}`
matches the time that follows. Result: `2026-10-02`.

```python
keep = dets["mmsi"].notna() & ~dets["static"].astype(bool) & (dets["length"] > 0)
```
`training_rows` keeps a detection only if it is **paired with AIS** (it has an MMSI,
so we know the truth), **not static** (not a turbine), and its AIS length is
known (some transponders send 0). `~` means "not", `&` means "and", element by element.
Two new columns are added: `cls` (0–3) and `date`.

```python
half = size // 2
r0, c0 = int(round(row)) - half, int(round(col)) - half
if r0 < 0 or c0 < 0 or r0 + size > db.shape[0] or c0 + size > db.shape[1]:
    return None
chip = db[r0:r0 + size, c0:c0 + size]
```
`cut_chip`: the detection centre (row, col) is rounded to a whole pixel, and the
top-left corner is 32 pixels up and left of it. `db[r0:r0+64, c0:c0+64]` is a
**slice**: rows r0 to r0+63 and columns c0 to c0+63, a 64×64 window = 640 m × 640 m.
A window that would stick out of the image, or that contains NaN (no data), is skipped.

```python
return ((chip - np.median(chip)) / 10.0).astype(np.float32)
```
`normalise`: most of a chip is sea, so its **median is the sea level**. Subtracting it
makes the sea ≈ 0 on every date (the sea is brighter when it's windy). Dividing by 10
puts the ship at about +1 to +3. Neural networks learn best when inputs are around
−1…+3, not around 48 (math.md §15).

```python
return np.isin(dates, test_dates)
```
`split_by_date`: True for every chip whose date is in the test list. **Whole dates**
are held out, never single chips, because the same ship can appear in two images
of the same week. With a random split, the network could "recognise" a ship it
already saw instead of learning ships in general (math.md §19).

## 13. `scripts/make_chips.py`: build the dataset file

```python
for scene, group in rows.groupby("scene"):
    with rasterio.open(PROJECT_ROOT / f"data/processed/s1/{scene}_vv_db.tif") as src:
        db = src.read(1)
    for i, r in group.iterrows():
        chip = cut_chip(db, r["row"], r["col"], args.size)
```
`groupby("scene")` handles the ships image by image, so each 270 MB image is read
**once** (not once per ship). `iterrows` walks over the ships of that image.
The row and column were saved by `detect_ships.py`, so no coordinate maths is needed here.

```python
np.savez_compressed(out / "chips.npz", X=np.stack(chips), cls=..., length=..., date=..., ...)
```
`np.stack` turns the list of 276 arrays of 64×64 into one array of shape
(276, 64, 64). `savez_compressed` stores several named arrays in one zipped file
(~4 MB). Training then loads it in a fraction of a second, without touching the big images.

The picture `outputs/chips_examples.png` shows 6 chips per class with the AIS length.

## 14. `src/messina/model.py`: the neural network

```python
def block(c_in, c_out):
    return nn.Sequential(
        nn.Conv2d(c_in, c_out, 3, padding=1), nn.BatchNorm2d(c_out), nn.ReLU(),
        nn.Conv2d(c_out, c_out, 3, padding=1), nn.BatchNorm2d(c_out), nn.ReLU(),
        nn.MaxPool2d(2),
    )
```
One **block** of the network:
- `Conv2d(c_in, c_out, 3, padding=1)`: `c_out` small 3×3 filters slide over the image. Each one learns to respond to a local pattern (a bright edge, a line at some angle…). `padding=1` adds a 1-pixel border so the size stays 64×64 (math.md §16).
- `BatchNorm2d`: rescales each filter's output to mean 0 and spread 1 over the batch. This makes training faster and steadier.
- `ReLU`: keeps positive values and sets negative ones to 0. This "bend" is what lets the network learn non-linear things.
- `MaxPool2d(2)`: keeps the largest value of each 2×2 square. The image halves (64→32) and the next block "sees" a wider area.

```python
self.features = nn.Sequential(block(1, 16), block(16, 32), block(32, 64),
                              nn.AdaptiveAvgPool2d(1), nn.Flatten())
```
Three blocks: 64×64×1 → 32×32×16 → 16×16×32 → 8×8×64. Early filters see edges,
later ones see whole ship shapes. `AdaptiveAvgPool2d(1)` averages each of the
64 maps into one number, so a chip becomes **64 numbers that describe it**.
Averaging over position also means it doesn't matter exactly where in the chip the ship sits.

```python
self.dropout = nn.Dropout(0.3)
self.class_head = nn.Linear(64, n_classes)
self.length_head = nn.Linear(64, 1)
```
Two **heads** share the same 64 numbers:
- `class_head`: 4 scores, one per class. The highest score is the answer.
- `length_head`: one number, log(length in metres).

`Dropout(0.3)` randomly zeroes 30% of the 64 numbers during training only, so the network
can't rely on a single number. This fights **overfitting** (learning the training
ships by heart). There are 72,565 weights in total, learned from 211 chips.

```python
k = torch.randint(0, 4, (x.shape[0],))
flip = torch.rand(x.shape[0]) < 0.5
c = torch.rot90(x[i], int(k[i]), dims=(1, 2))
out[i] = torch.flip(c, dims=(2,)) if flip[i] else c
```
`augment` (**data augmentation**): each time a chip is used, it is turned by 0, 90,
180 or 270 degrees and maybe mirrored. That gives 8 versions of every ship. A ship
sailing north is the same ship as one sailing east, and this teaches the network that.

```python
counts = np.bincount(labels, minlength=n_classes)
w = counts.sum() / (n_classes * counts)
```
`class_weights`: Cargo has 134 examples and Passenger 30. Mistakes on rare classes get
a bigger weight in the loss, so the network can't win by always saying "Cargo" (math.md §17).

## 15. `scripts/train.py`: training and testing

```python
d = dict(np.load(".../chips.npz"))
keep = ~np.isin(d["date"], args.drop_dates)
test = split_by_date(d["date"], args.test_dates)
X = torch.tensor(d["X"]).unsqueeze(1)
logL = torch.tensor(np.log(d["length"]))
```
Loads the chips. `--drop-dates` removes dates completely: used while **tuning**, to set aside
the real test dates and score on other "validation" dates instead.
`unsqueeze(1)` adds the channel axis: (N, 64, 64) → (N, 1, 64, 64), because convolution
layers expect "number of channels" (1 for grey radar, 3 for a colour photo).
Lengths are learned as `log(length)` (math.md §18).

```python
device = "cuda" if torch.cuda.is_available() else "cpu"
model = ShipNet(len(CLASSES)).to(device)
```
Puts the network on the RTX 4050 GPU. `.to(device)` copies the weights into GPU memory.
Each batch is copied there too.

```python
ce = nn.CrossEntropyLoss(weight=class_weights(...))
huber = nn.SmoothL1Loss()
opt = torch.optim.Adam(model.parameters(), lr=args.lr, weight_decay=1e-4)
sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=args.epochs)
```
- `CrossEntropyLoss`: the class error (math.md §17).
- `SmoothL1Loss`: the length error (Huber loss, math.md §18).
- `Adam`: the optimiser that nudges the weights to lower the loss (math.md §16). `weight_decay` gently pulls weights towards 0, another guard against overfitting.
- The **cosine schedule** shrinks the step size from 3e-4 to 0 over the epochs. In the first run, without it, accuracy jumped between 30% and 73% from one epoch to the next.

```python
for epoch in range(1, args.epochs + 1):
    model.train()
    order = torch.randperm(len(ytr))
    for start in range(0, len(order), args.batch):
        idx = order[start:start + args.batch]
        xb = augment(Xtr[idx]).to(device)
        scores, pred_logL = model(xb)
        loss = ce(scores, ytr[idx]) + args.length_weight * huber(pred_logL, Ltr[idx])
        opt.zero_grad()
        loss.backward()
        opt.step()
    sched.step()
```
**The training loop.** One **epoch** = every training chip seen once.
- `model.train()` switches dropout and batch-norm to training behaviour.
- `randperm` shuffles the order every epoch.
- The chips go in **batches** of 32. For each batch:
  1. augment and send to the GPU;
  2. **forward pass**: the network's guesses;
  3. the loss = class error + length error;
  4. `zero_grad` clears the old gradients, `backward()` computes how each of the 72,565 weights should change to lower the loss (back-propagation), and `opt.step()` changes them.

60 epochs × 7 batches = 420 small steps, taking a few seconds on the GPU.

```python
model.eval()
with torch.no_grad():
    scores, pred_logL = model(X)
pred = scores.argmax(1)
```
`evaluate`: `eval()` turns dropout off and makes batch-norm use its stored averages.
`no_grad()` skips the gradient bookkeeping, since we're only measuring. `argmax(1)` picks
the class with the highest score. Lengths come back with `exp` (undoing the log).

```python
majority = np.bincount(ytr.numpy()).argmax()
base_acc = (yte.numpy() == majority).mean()
base_err = np.median(np.abs(np.median(np.exp(Ltr.numpy())) - true_len))
px_err = np.median(np.abs(d["length_px"][test] * 10.0 - true_len))
balanced = np.mean([(pred[yte == c] == c).mean() for c in ...])
```
**Baselines**: a model only means something if it beats simple rules.
- "Always answer the most common class" (Cargo).
- "Always answer the median training length".
- "Length = longest side of the bright spot × 10 m" (the detector already measures this).

**Balanced accuracy** is the average of the per-class hit rates. It's the fair score when classes have different sizes, and chance level is 25%.
The **confusion matrix** counts, for each true class (row), what the model answered (column).
