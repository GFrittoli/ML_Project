# Code walkthrough (data collection stage)

> For a line-by-line explanation see [code-explained.md](code-explained.md); for the math see [math.md](math.md).

This explains every file written so far: what it does, how it works and why
it was built that way. Read it top to bottom once; later use it as a map.

## The big picture

To train a ship classifier we need **pairs**: a satellite radar image
(Sentinel-1) and, for the same minutes, the list of ships that were there
with their type and length (AIS). The code so far handles the **AIS side**.

```
                       ┌───────────────────────────┐
 aisstream.io (live) ─▶│ ais_recorder.py           │─▶ data/raw/ais/YYYY-MM-DD.jsonl
                       └───────────────────────────┘   (Messina; parked: no coverage)

                       ┌───────────────────────────┐
 Danish DMA (history)─▶│ dma_ais.py                │─▶ data/raw/dma_ais/aisdk-….zip
                       │  download_day + filter_day│─▶ data/processed/dma_ais/aisdk-….parquet
                       └───────────────────────────┘   (Øresund; what we train on)
```

Project layout reminder:

| Folder | What lives there | In git? |
|---|---|---|
| `src/messina/` | the reusable Python package (the real logic) | yes |
| `scripts/` | small command-line entry points that call the package | yes |
| `configs/` | settings in TOML files (areas, URLs, folders) | yes |
| `tests/` | automated tests run with `pytest` | yes |
| `data/` | downloaded and processed data | **no** (too big, re-creatable) |
| `logs/` | log files written while programs run | no |
| `.env` | your secret API key | **no, never** |

**Design rule used everywhere:** logic in `src/`, settings in `configs/`,
thin scripts in `scripts/`. This way you change the area of interest by
editing a TOML file, not code, and the same functions can be reused later
from notebooks.

---

## 1. Danish AIS: `src/messina/dma_ais.py`

The Danish Maritime Authority publishes one zip per day,
`aisdk-YYYY-MM-DD.zip` (~570 MB zipped, ~2.7 GB unzipped), containing one CSV
with every AIS message received in Danish waters that day (~15 million rows).

### Constants at the top

- `COLUMNS` maps the original CSV column names (`"# Timestamp"`,
  `"Ship type"`…) to short snake_case names (`timestamp`, `ship_type`…).
  Columns not listed are never even loaded, which saves memory.
- `SHIP_MOBILE_TYPES = ("Class A", "Class B")`: AIS is also transmitted by
  base stations, buoys and aircraft. Class A = big commercial ships
  (mandatory AIS), Class B = small boats (cheaper transponders). We keep only
  these two.
- `CHUNK_ROWS = 1_000_000`: how many rows we read at a time (see below).

### `load_config(path)`

Reads `configs/dma_ais.toml` with Python's built-in `tomllib` and checks that
every required key is there. Failing early with "config is missing aoi.lat_min"
is much friendlier than a mysterious crash halfway through a download.

### `zip_name(day)` and `candidate_urls(base_url, day)`

Build the file name and the URLs to try. The DMA keeps recent days at the
top of its storage bucket and moves older ones into a `YYYY/` folder, and the
cut-off moves over time, so we try both places.

### `download_day(base_url, day, raw_dir)`

1. If the zip is already on disk, skip (re-running is free; this property is
   called *idempotent*).
2. Download in 1 MiB blocks with `urllib` (standard library, no extra
   install), logging progress every 10%.
3. Write to `aisdk-….zip.part` and only **rename** to `.zip` when complete.
   If the download is interrupted you're left with an obvious `.part` file,
   never a truncated zip that looks finished.
4. On HTTP 404 try the next URL; if none works raise `FileNotFoundError`.

### `filter_day(zip_path, aoi, processed_dir)` — the important one

The problem: 2.7 GB of CSV would be slow and memory-hungry to load at once,
and we only want ~5% of it (our area).

The solution: **streaming in chunks.**

1. `zipfile.ZipFile(...).open(csv)` gives a file handle that decompresses
   *on the fly*, so nothing is unzipped to disk.
2. `pd.read_csv(fh, usecols=..., dtype=str, chunksize=1_000_000)` returns an
   iterator: each loop step hands us the next million rows as a DataFrame.
   Memory stays roughly constant no matter how big the file is.
   `dtype=str` reads everything as text first, so a weird value in one row
   can't make pandas guess the wrong type for a whole column.
3. Each chunk goes through `_clean_chunk`, which
   - renames columns,
   - builds a boolean **mask**: ship type is Class A/B **and** latitude and
     longitude are inside the box (`Series.between`),
   - keeps only those rows,
   - converts types: timestamp text `22/11/2026 10:15:00` → a real UTC
     datetime; speed/course/length → numbers (`errors="coerce"` turns junk
     into `NaN` instead of crashing).
4. Kept pieces are concatenated and saved with `to_parquet`.

**Why Parquet instead of CSV?** It's a columnar, compressed, typed format:
the 22 Nov day went from 2.7 GB CSV to a 15 MB Parquet that loads in a
fraction of a second and remembers that `timestamp` is a datetime and
`length` a number.

### `scripts/fetch_dma_ais.py`

The command-line wrapper. `argparse` defines the arguments:

```bash
python scripts/fetch_dma_ais.py 2026-11-22                       # one day
python scripts/fetch_dma_ais.py 2026-11-20 --end 2026-11-22      # a range
python scripts/fetch_dma_ais.py 2026-11-22 --delete-zip          # free disk after
```

It loads the config, then for each day calls `download_day` then
`filter_day`.

### `configs/dma_ais.toml`

The bucket URL, the Øresund box (55.3–56.3 °N, 12.2–13.1 °E) and the output
folders. Change the area here.

---

## 2. Live AIS recorder: `src/messina/ais_recorder.py` (parked)

Built first for Messina; works, but aisstream.io has no receivers near the
strait, so it records almost nothing there. Kept because it's a good piece of
code and could be used for any area with coverage.

Key ideas:

- **WebSocket**: unlike a normal web request (ask → answer → done), a
  websocket stays open and the server pushes messages whenever a ship
  transmits. We use the `websockets` library with Python's `asyncio`, which
  lets one program wait on the network *and* print a status line every 60 s
  at the same time.
- `build_subscription()`: right after connecting we must send, within 3
  seconds, a JSON message with the API key, the bounding box (as
  `[[lat_min, lon_min], [lat_max, lon_max]]`) and which message types we want.
- **Raw storage**: every message is saved untouched as one JSON line in a
  daily file (`_DailyWriter`, which switches file at UTC midnight). Raw data is
  never modified; parsing happens later, so a parsing bug never destroys data.
- **Auto-reconnect with exponential backoff + jitter** (`record_async`): if
  the connection drops, wait 1 s, then 2, 4, 8… up to 60 s, plus a random
  extra bit. Doubling avoids hammering a struggling server; the randomness
  (jitter) stops thousands of clients reconnecting at the exact same moment.
  The wait resets to 1 s as soon as a message arrives.
- **Bad API key** → stop with exit code 3 instead of retrying forever.
- **Secrets**: the key is read from `.env` via `python-dotenv`, never written
  in code or config, and `.env` is in `.gitignore`.
- Logs go both to the terminal and to `logs/ais_recorder.log`.

Run it with `python scripts/record_ais.py` (Ctrl+C to stop).

---

## 3. Tests: `tests/`

Run all with:

```bash
conda activate messina
python -m pytest -v tests/
```

`pytest` finds every function named `test_…` and checks its `assert`s.

- `test_ais_recorder.py` (6 tests): config loading, subscription format and
  the `[lat, lon]` order (easy to get backwards), daily file naming at the
  midnight boundary and across time zones.
- `test_dma_ais.py` (3 tests): config, URL building, and the main one,
  `test_filter_day_keeps_only_ships_in_aoi`, which builds a **tiny fake zip**
  with 4 rows (a cargo ship and a yacht inside the box, a base station
  inside, a tanker outside) and checks only the two ships survive, with the
  right types and a correct UTC timestamp.

`tmp_path` is a pytest *fixture*: a fresh temporary folder per test, so tests
never touch your real `data/`.

**Why tests matter here:** a wrong filter would silently produce bad labels,
and bad labels quietly ruin a model. A 4-row fake file proves the logic
in milliseconds without downloading 570 MB.

---

## 4. Supporting files

- `environment.yml` / `environment.lock.yml`: the conda environment recipe
  and the exact versions installed, so the project can be rebuilt identically.
- `pyproject.toml`: makes `src/messina` an installable package (installed in
  "editable" mode, so code edits take effect immediately and scripts can
  `import messina`).
- `.gitignore`: tells git to ignore `data/`, `logs/`, `.env`, caches, editor
  swap files.
- `.env.example`: a template showing which secrets exist, without values.

## Where we are

1. Done: AIS days and Sentinel-1 images for 11 dates over the Øresund.
2. Done: ship detection (CFAR), pairing with AIS, fixed-object filter (code-explained §6–8).
3. Done: 64×64 chips around 276 AIS-paired ships, and a first CNN that predicts
   class and length (code-explained §12–15, math.md §15–19).
4. Next: more images (more training ships), then run the model on Messina.
