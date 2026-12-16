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

### Calibration, VH and the small-data study (2026-12-14 to 2026-12-16)

- Renamed the package and environment `messina` → `straitwatch`: the tool is for any strait.
  Øresund stays the training area because that's where free historical AIS exists.
- σ0 calibration only helped once I stopped subtracting each chip's median: normalising
  can throw away exactly the information you just added. Absolute brightness: +7 points
  balanced accuracy, −5 m length error, and a paired bootstrap shows it isn't luck.
- VH and feeding the measured length/width made no measurable difference to the CNN.
- Error bars need two parts: seeds (training noise) and bootstrap over test ships (test noise).
  Comparing two runs on the same ships should be **paired**: the shared luck cancels.
- Dropping class weights raised plain accuracy (more "Cargo" answers) but lowered balanced
  accuracy by 8 points. The metric you pick decides what "better" means.
- A random forest on 9 hand-measured numbers beat the CNN on length (11.6 m vs 16.4 m) and tied on class.
  The learning curve shows the CNN still improving with data while the trees have flattened.
  Lesson: with ~1000 examples, try simple models first.

### Conformal prediction (2026-12-16)

- A model can be made to say "Cargo or Tanker" with a guaranteed hit rate, using a calibration set it
  never trained on. The guarantee needs calibration and new ships to be alike (exchangeable).
  Calibrating on October and testing on November cost ~4 points of coverage.
- At 90% the sets hold 2–3 of the 4 types: the honest measure of how unsure the model is.
- An overall guarantee can hide a failing class (Passenger covered 36%); per-class thresholds fix it.

### Transfer learning and dark vessels (2026-12-16)

- Transfer learning = starting from weights learnt on another dataset. It isn't cheating as long as nothing about
  the test ships leaks in and the settings aren't tuned on test scores. Always compare with the same network
  from random weights, or you can't tell "pretraining" from "bigger network".
- ImageNet photos didn't help radar chips (type: no change; length: 7 m worse). Source and target must look alike.
  The bigger ResNet from scratch gave the best length so far (10.3 m).
- Dark vessels: most unpaired detections have ordinary explanations. Radar ghosts appeared exactly where the physics
  predicts (±4.75 km along track). An injection test (pretend real ships lost their AIS) measures how many real dark ships
  the filters keep: 82%. Precision can't be measured without ground truth.

### Self-supervised pretraining (2026-12-16)

- Pretraining on 3180 *unlabelled* radar chips (SimCLR) beat both random weights and ImageNet: 55% balanced accuracy, 9.7 m length.
  The pretraining data must look like the target data, and it must come from training dates only.
