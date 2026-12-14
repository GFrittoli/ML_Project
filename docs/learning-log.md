# Learning log

## Week 1 (2026-11-25)

- Set up the `straitwatch` conda environment from `environment.yml`.
- Learned why environments and version pinning matter: the yml pointed pip at the
  CUDA 12.8 PyTorch index, but pip pulled torch 2.15 built for CUDA 13.2 instead
  (a newer build from PyPI). It happened to work with my driver, but unpinned
  versions mean the same file can produce a different environment next time.
  Fixed by pinning exact torch/torchvision versions and exporting a lock file.

### AIS recorder (2026-11-25)

- Raw AIS messages are stored verbatim (plus a `received_utc` timestamp) in daily
  JSONL files under `data/raw/ais/`. This is the immutable raw layer: it is never
  edited. All parsing, cleaning and filtering happens later and writes to
  `data/processed/`. If a parsing bug is found, the processed data can be rebuilt
  from the raw files; data that was never recorded can't be recovered.
- The websocket connection will drop sometimes (network, server restarts). The
  recorder reconnects automatically with exponential backoff (wait 1 s, 2 s,
  4 s ... up to 60 s) plus random jitter, so it doesn't hammer the server, and
  many clients don't all retry at the same instant. The wait resets to 1 s once
  messages flow again. An invalid API key is not retried, because retrying can't
  fix it.
