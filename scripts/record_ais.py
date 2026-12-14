#!/usr/bin/env python
"""Record raw AIS messages for the target strait (box in configs/ais.toml). Stop with Ctrl+C."""

import argparse
import sys

from straitwatch.ais_recorder import record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", default="configs/ais.toml", help="path to the recorder TOML config"
    )
    args = parser.parse_args()
    return record(args.config)


if __name__ == "__main__":
    sys.exit(main())
