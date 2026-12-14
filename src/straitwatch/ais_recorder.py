"""Record raw AIS messages for the target strait (configs/ais.toml) from aisstream.io.

Every message received from the websocket is stored verbatim (plus a
``received_utc`` timestamp) as one JSON line in a daily file
``<out_dir>/YYYY-MM-DD.jsonl`` (UTC). This is the immutable raw layer:
nothing is parsed or filtered here; that happens in later processing steps.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Any

import websockets
from dotenv import load_dotenv

log = logging.getLogger("straitwatch.ais_recorder")

STATUS_INTERVAL_S = 60.0
BACKOFF_START_S = 1.0
BACKOFF_MAX_S = 60.0
SUBSCRIBE_DEADLINE_S = 3.0

EXIT_MISSING_KEY = 2
EXIT_INVALID_KEY = 3


class InvalidApiKeyError(RuntimeError):
    """Raised when the server reports that the API key is not valid."""


def load_config(path: str | Path) -> dict[str, Any]:
    """Load the TOML recorder configuration.

    Args:
        path: Path to the TOML file (e.g. ``configs/ais.toml``).

    Returns:
        The parsed configuration as a nested dict.

    Raises:
        KeyError: If a required section or key is missing.
    """
    with open(path, "rb") as fh:
        cfg = tomllib.load(fh)
    for section, keys in {
        "aoi": ("lat_min", "lat_max", "lon_min", "lon_max"),
        "stream": ("url", "message_types"),
        "output": ("dir",),
    }.items():
        if section not in cfg:
            raise KeyError(f"config is missing section [{section}]")
        for key in keys:
            if key not in cfg[section]:
                raise KeyError(f"config is missing {section}.{key}")
    return cfg


def build_subscription(api_key: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """Build the aisstream.io subscription message.

    aisstream expects each bounding box as two corners in ``[lat, lon]`` order.

    Args:
        api_key: The aisstream.io API key.
        cfg: Configuration as returned by :func:`load_config`.

    Returns:
        The subscription payload to send as JSON right after connecting.
    """
    aoi = cfg["aoi"]
    return {
        "APIKey": api_key,
        "BoundingBoxes": [
            [[aoi["lat_min"], aoi["lon_min"]], [aoi["lat_max"], aoi["lon_max"]]]
        ],
        "FilterMessageTypes": list(cfg["stream"]["message_types"]),
    }


def daily_path(out_dir: str | Path, when: datetime) -> Path:
    """Return the JSONL file for the UTC day containing ``when``.

    Args:
        out_dir: Output directory.
        when: A timezone-aware datetime (naive datetimes are assumed UTC).

    Returns:
        ``out_dir / "YYYY-MM-DD.jsonl"`` using the UTC date.
    """
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    day = when.astimezone(timezone.utc).strftime("%Y-%m-%d")
    return Path(out_dir) / f"{day}.jsonl"


def _is_invalid_key_error(text: str) -> bool:
    t = text.lower()
    return "api key" in t or "apikey" in t


class _DailyWriter:
    """Append JSON lines to the current UTC day's file, rotating at midnight."""

    def __init__(self, out_dir: Path) -> None:
        self.out_dir = out_dir
        self.path: Path | None = None
        self._fh: IO[str] | None = None
        self.mmsis_today: set[int] = set()

    def write(self, record: dict[str, Any], now: datetime) -> None:
        path = daily_path(self.out_dir, now)
        if path != self.path:
            self.close()
            self.out_dir.mkdir(parents=True, exist_ok=True)
            self._fh = open(path, "a", encoding="utf-8")
            if self.path is not None:
                log.info("Rotated to new daily file %s", path)
                self.mmsis_today.clear()
            self.path = path
        assert self._fh is not None
        self._fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._fh.flush()

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None


class _Stats:
    def __init__(self) -> None:
        self.interval = 0
        self.total = 0


async def _status_loop(stats: _Stats, writer: _DailyWriter) -> None:
    while True:
        await asyncio.sleep(STATUS_INTERVAL_S)
        log.info(
            "status: %d msgs in last %.0fs | total %d | unique MMSIs today %d | file %s",
            stats.interval,
            STATUS_INTERVAL_S,
            stats.total,
            len(writer.mmsis_today),
            writer.path,
        )
        stats.interval = 0


def _extract_mmsi(obj: dict[str, Any]) -> int | None:
    meta = obj.get("MetaData") or {}
    mmsi = meta.get("MMSI")
    return mmsi if isinstance(mmsi, int) else None


async def _stream_once(
    url: str, subscription: dict[str, Any], writer: _DailyWriter, stats: _Stats,
    on_message: Any,
) -> None:
    """Open one websocket session and record messages until it drops."""
    async with websockets.connect(url, open_timeout=15) as ws:
        await asyncio.wait_for(ws.send(json.dumps(subscription)), SUBSCRIBE_DEADLINE_S)
        log.info("Connected and subscribed to %s", url)
        async for raw in ws:
            now = datetime.now(timezone.utc)
            text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
            try:
                obj = json.loads(text)
            except json.JSONDecodeError:
                obj = None
            if isinstance(obj, dict) and "error" in obj and len(obj) <= 2:
                msg = str(obj["error"])
                log.error("Server error: %s", msg)
                if _is_invalid_key_error(msg):
                    raise InvalidApiKeyError(msg)
                continue
            if isinstance(obj, dict):
                record = {"received_utc": now.isoformat(), **obj}
                mmsi = _extract_mmsi(obj)
            else:
                record = {"received_utc": now.isoformat(), "raw_text": text}
                mmsi = None
            writer.write(record, now)
            if mmsi is not None:
                writer.mmsis_today.add(mmsi)
            stats.interval += 1
            stats.total += 1
            on_message()


async def record_async(cfg: dict[str, Any], api_key: str, project_root: Path) -> None:
    """Record forever, reconnecting with exponential backoff and jitter."""
    out_dir = Path(cfg["output"]["dir"])
    if not out_dir.is_absolute():
        out_dir = project_root / out_dir
    writer = _DailyWriter(out_dir)
    stats = _Stats()
    subscription = build_subscription(api_key, cfg)
    url = cfg["stream"]["url"]

    delay = BACKOFF_START_S

    def reset_backoff() -> None:
        nonlocal delay
        delay = BACKOFF_START_S

    status_task = asyncio.create_task(_status_loop(stats, writer))
    try:
        while True:
            try:
                await _stream_once(url, subscription, writer, stats, reset_backoff)
                log.warning("Connection closed by server")
            except InvalidApiKeyError:
                raise
            except (OSError, asyncio.TimeoutError, websockets.WebSocketException) as exc:
                log.warning("Connection error: %s: %s", type(exc).__name__, exc)
            sleep_s = delay + random.uniform(0, delay / 2)
            log.info("Reconnecting in %.1fs", sleep_s)
            await asyncio.sleep(sleep_s)
            delay = min(delay * 2, BACKOFF_MAX_S)
    finally:
        status_task.cancel()
        writer.close()
        log.info("Recorder stopped. Total messages this run: %d", stats.total)


def record(config_path: str | Path = "configs/ais.toml") -> int:
    """Entry point: load config and API key, then record until Ctrl+C.

    Args:
        config_path: Path to the TOML config, relative to the project root
            or absolute.

    Returns:
        Process exit code (0 on Ctrl+C, 2 if the key is missing, 3 if the
        server rejects the key).
    """
    project_root = Path(__file__).resolve().parents[2]
    log_dir = project_root / "logs"
    log_dir.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_dir / "ais_recorder.log", encoding="utf-8"),
        ],
    )
    load_dotenv(project_root / ".env")
    api_key = os.environ.get("AISSTREAM_API_KEY", "").strip()
    if not api_key:
        log.error(
            "AISSTREAM_API_KEY is not set. Copy .env.example to .env and paste "
            "your aisstream.io key after AISSTREAM_API_KEY="
        )
        return EXIT_MISSING_KEY

    cfg_path = Path(config_path)
    if not cfg_path.is_absolute() and not cfg_path.exists():
        cfg_path = project_root / cfg_path
    cfg = load_config(cfg_path)

    try:
        asyncio.run(record_async(cfg, api_key, project_root))
    except KeyboardInterrupt:
        log.info("Interrupted by user (Ctrl+C), shutting down cleanly")
        return 0
    except InvalidApiKeyError as exc:
        log.error("API key rejected by server (%s). Not retrying.", exc)
        return EXIT_INVALID_KEY
    return 0


if __name__ == "__main__":
    sys.exit(record())
