from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from straitwatch.ais_recorder import build_subscription, daily_path, load_config

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG = PROJECT_ROOT / "configs" / "ais.toml"


def test_load_config_reads_project_config():
    cfg = load_config(CONFIG)
    assert cfg["aoi"]["lat_min"] == pytest.approx(37.80)
    assert cfg["aoi"]["lon_max"] == pytest.approx(15.80)
    assert cfg["stream"]["url"].startswith("wss://")
    assert "PositionReport" in cfg["stream"]["message_types"]
    assert cfg["output"]["dir"] == "data/raw/ais"


def test_load_config_missing_section(tmp_path):
    bad = tmp_path / "bad.toml"
    bad.write_text('[stream]\nurl = "wss://x"\nmessage_types = []\n[output]\ndir = "d"\n')
    with pytest.raises(KeyError, match="aoi"):
        load_config(bad)


def test_build_subscription_shape_and_lat_lon_order():
    cfg = load_config(CONFIG)
    sub = build_subscription("KEY123", cfg)
    assert set(sub) == {"APIKey", "BoundingBoxes", "FilterMessageTypes"}
    assert sub["APIKey"] == "KEY123"
    boxes = sub["BoundingBoxes"]
    assert len(boxes) == 1 and len(boxes[0]) == 2
    (lat1, lon1), (lat2, lon2) = boxes[0]
    # [lat, lon] order: latitudes ~38, longitudes ~15.5
    assert (lat1, lon1) == (37.80, 15.30)
    assert (lat2, lon2) == (38.40, 15.80)
    assert sub["FilterMessageTypes"] == cfg["stream"]["message_types"]


def test_daily_path_uses_utc_date(tmp_path):
    # 23:30 at UTC-05:00 is 04:30 UTC the next day
    when = datetime(2026, 11, 25, 23, 30, tzinfo=timezone(timedelta(hours=-5)))
    assert daily_path(tmp_path, when) == tmp_path / "2026-11-26.jsonl"


def test_daily_path_midnight_boundary(tmp_path):
    before = datetime(2026, 11, 25, 23, 59, 59, 999999, tzinfo=timezone.utc)
    after = before + timedelta(microseconds=1)
    assert daily_path(tmp_path, before).name == "2026-11-25.jsonl"
    assert daily_path(tmp_path, after).name == "2026-11-26.jsonl"


def test_daily_path_naive_assumed_utc(tmp_path):
    assert daily_path(tmp_path, datetime(2026, 1, 1, 0, 0)).name == "2026-01-01.jsonl"
