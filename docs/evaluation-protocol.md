# Evaluation protocol v1 (FROZEN: approved 2026-12-17, git tag protocol-v1)

This is the pre-registration for straitwatch's next results. It follows the research-practice audit
(docs/research-practice-audit.md §2–§4, §9). The split definitions are in `configs/splits.toml`. Once approved, the commit
adding both files is tagged `protocol-v1`; the tag's timestamp is the pre-registration. Nothing below may be changed after
the tag except by a new version (protocol-v2) with a NEW sealed test set.

## 1. Why

The 9 November 2026 dates were used for 20+ model comparisons (normalisation, polarisations, class weights, augmentation,
trees vs CNN, ImageNet, self-supervised). Choosing the best of many on one set biases its score upwards, so those dates are
now the **validation set**, and every result reported before this protocol is a **validation** result. A new test set is
sealed now, before any image in it has been scored.

## 2. Splits (Øresund)

| split | dates | used for |
|---|---|---|
| train | Aug–Oct 2026 minus calibration; **odd months** of the Nov 2025–Jul 2026 batch (Nov, Jan, Mar, May, Jul): 29 new images | fitting weights, self-supervised pretraining |
| calibration | 7 October 2026 dates | conformal thresholds, temperature scaling |
| validation | 9 November 2026 dates (formerly "test") | every model, hyperparameter and threshold choice |
| **test (sealed)** | **even months** of the batch: Dec 2025, Feb, Apr, Jun 2026 (19 images) | reported once |
| **Great Belt (sealed)** | Great Belt area, even months, coverage ≥ 60%, AIS present | spatial generalisation, reported once |

**Why alternating months.** The batch runs from November 2025 to July 2026. A single block (e.g. "June–July") would make
the test all-summer and the training all-winter, mixing season with the question. Alternating months spreads every season
over both halves and gives 19 test dates (≥ 15 clusters, audit §4). Images in neighbouring months share some ships; that
is handled by the vessel rule (§4), not by the dates. The rule uses only the calendar, chosen from the number of images per
month, without looking at any image or score.

**Great Belt** images are cut from the same Sentinel-1 acquisitions as the Øresund ones. Restricting them to even months
means no Great Belt test image shares an acquisition (same weather, same pass) with an Øresund training image.

## 3. What the sealed sets may and may not be used for

Allowed before unblinding: download, crop, calibrate, detect, pair with AIS, cut chips, count ships per class (needed to
check the class mix). Not allowed: computing any model output or metric on them, looking at their chips, using them in
self-supervised pretraining, the sea mask or the fixed-object filter. For the sealed images the sea mask and the
fixed-object filter are rebuilt from training + validation images only (no transductive use of test images).

## 4. Vessels (MMSI)

Every score is reported three ways: **all ships**, **new vessels** (MMSI never in training) and **seen vessels**. The
headline is **new vessels**, since a new strait means all-new ships. Within the test set each vessel counts once in the
headline (its chips' scores weighted by 1 / its number of chips). `scripts/split_report.py` reports the overlap.

## 5. Frozen pipeline

Frozen at the tag: CFAR k = 12 and its windows, the Doppler-aware matcher (`configs/doppler_match.toml`), the 200 m match
distance for detection scores, chip size 64 px (80 px for self-supervised), absolute σ0 normalisation, class weights,
augmentation. Model choice happens on validation only (§6). The code commit and the SHA-256 of every evaluated weight file
are written to `outputs/test_access_log.jsonl` by `scripts/evaluate_test.py`, the only script allowed to read sealed data.

## 6. Before unblinding (on validation only)

1. Retrain on the enlarged training set (old + 29 new images); rerun self-supervised pretraining on the enlarged unlabelled
   pool (training dates only).
2. Tune each model family with the same budget on validation (audit §6); log every trial.
3. Declare the final models: **M1** the best network (expected: self-supervised ResNet-18), **M0** the random forest.
   Save all 5 seeds of each.

## 7. Confirmatory tests (run once, on the sealed sets)

| # | hypothesis | metric | pass if |
|---|---|---|---|
| H1 | M1 beats M0 on new Øresund images | macro-F1, new vessels | paired difference > 0, Holm-corrected p < 0.05 |
| H2 | M1 keeps its validation performance in the Great Belt | macro-F1, new vessels | Great Belt ≥ validation − 0.05 |
| H3 | conformal sets keep their promise in the Great Belt | coverage of 90% sets | ≥ 85% |
| H4 | the detector finds big ships in the Great Belt | recall, AIS ships > 50 m | ≥ 80% |

Primary statistics: cluster bootstrap by date (10 000 resamples; paired for H1), Holm correction across H1–H4. Secondary,
reported for every model scored on the sealed sets (not just the winner): accuracy, balanced accuracy, per-class
precision / recall / F1, MCC, log-loss, Brier, ECE, length (median and mean absolute error, median % error, bias),
detection precision (lower bound), recall, F1, AP, recall by length, false alarms per 1000 km².

## 8. After unblinding

Every outcome is reported, pass or fail. Any fix made after seeing sealed scores is new exploratory work and needs a new
sealed test (protocol v2: e.g. images after July 2026 not yet downloaded).
