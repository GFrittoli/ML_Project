# Figure catalogue

Every plot the project produces has an entry here: where the file is, a short caption,
what the axes (with units), colours, markers and lines mean, what it shows, and how to read it.

**Every new plot gets an entry in this file when its code is written.**

---

## Status of each figure

| figure | made by | up to date with the improved script? |
|---|---|---|
| `*_overlay.png` (11) | `scripts/overlay_ais.py` | no: the script now draws km axes, a colourbar and merged legend; the PNGs predate this |
| `*_detections.png` (11) | `scripts/detect_ships.py` | no: same (km axes, colourbar, legend entry for the land tint) |
| `*_zoom.png` (1) | one-off, no script | documented as is |
| `summary_11_scenes.png` | one-off, no script | documented as is |
| `chips_examples.png` | `scripts/make_chips.py` | no: the script now adds a colourbar and scale note |
| `training_curves.png`, `test_results.png` | `scripts/train.py` | no: the script now labels every y-axis and the colourbar |
| `doppler_*.png` (3) | `scripts/doppler_check.py` | yes |
| `matcher_comparison.png` | `scripts/compare_matchers.py` | yes |

The older PNGs weren't regenerated, because that means re-cropping the raw images, re-running the
detector or retraining. They pick up the improvements the next time those scripts run.
The descriptions below cover both versions; where they differ, it is said.

The 11 images (the "scenes"): descending passes (morning, ~05:23–05:32 UTC) on 10-02, 10-09, 10-14,
10-26, 11-07, 11-19, 11-20; ascending passes (evening, ~16:52 UTC) on 10-07, 10-19, 10-31, 11-12. All 2026, all over the Øresund.

---

## Per scene: AIS overlay (`outputs/<scene>_overlay.png`, 11 files)

![](../outputs/S1D_IW_GRDH_1SDV_20261002T053204_20261002T053229_004832_009139_2A20_overlay.png)

**Caption.** The radar image of the Øresund with every AIS ship drawn where AIS says it was at the image time.
It's the first check that image and AIS line up, before any detection.

**Description.**
- **Background**: Sentinel-1 VV backscatter σ0 in dB, grey scale, stretched from the 2nd to the 99.5th percentile.
  Calm sea is dark; land, ships and wind-roughened water are bright. In the new version a colourbar gives the dB values.
- **Axes**: UTM zone 33N easting and northing. The current PNGs are in metres (note the "1e6" offset on the
  northing axis, e.g. 6.18 = 6,180 km). The improved script labels them in km.
- **Circles**: one per AIS ship, at its position interpolated to the middle of the acquisition. Colour = AIS ship type:
  orange Cargo, red Tanker, cyan Passenger, green Fishing, pink Pleasure/Sailing, yellow everything else.
  The legend gives the count per type. In the current PNGs, each yellow type has its own legend line; the improved
  script merges them into "other types (n)".
- Example 10-02: 228 AIS ships, many of them pleasure/sailing boats in harbours.

**How to read it.** Good = circles at sea sitting on or near a bright dot. A circle with nothing under it is a ship too small
to see, in port, or a ship that the Doppler shift has moved along the track (math §11/§20). Ships moving fast toward or away
from the radar appear up to ~500 m north or south of their circle. Bright dots with no circle are ships without AIS
or fixed objects (wind turbines, bridge piers).

## Per scene: detections vs AIS (`outputs/<scene>_detections.png`, 11 files)

![](../outputs/S1D_IW_GRDH_1SDV_20261002T053204_20261002T053229_004832_009139_2A20_detections.png)

**Caption.** What the CFAR detector found, compared with AIS: green = found and paired with an AIS ship, red = found but
no AIS ship within 1 km, yellow cross = an AIS ship on open water that was not found.

**Description.**
- **Background**: VV σ0 in dB, grey, shown at 40 m pixels (every 4th pixel) to keep the file small. A colourbar in dB is in the
  improved version.
- **Blue tint**: land and the coastal strip masked out by the sea mask. Nothing is searched there. In the current PNGs
  this is explained in the title; the improved script gives it a legend entry.
- **Axes**: UTM 33N easting/northing, in metres with a 1e6 offset in the current PNGs (unlabelled), in km in the improved version.
- **Lime circles**: detected and paired one-to-one with an AIS ship within 1 km ("detected + AIS (n)").
  **Red circles**: detected, no AIS ship within 1 km. **Yellow crosses**: AIS ships on open sea (inside the mask)
  not paired with any detection. Counts are in the legend. Example 10-02: 29 / 98 / 7.
- **Title**: CFAR threshold k and the image time.

**How to read it.** Good = mostly green and few yellow (high recall on AIS ships). Red isn't automatically wrong:
clusters at the same place in every image are fixed objects (e.g. the Lillgrund wind farm south of the Øresund bridge, bridge piers);
scattered red at sea are ships without AIS or speckle. Yellow crosses are usually small boats below the detector's limit.

## One-off: zoom on large ships (`outputs/S1C_..._20261120T052338_..._zoom.png`)

![](../outputs/S1C_IW_GRDH_1SDV_20261120T052338_20261120T052403_010416_014D11_A7AB_zoom.png)

**Caption.** Eight large ships from the 11-20 image, each in a 1.2 km box centred on its AIS position.
The radar echo often sits hundreds of metres away from the AIS cross, roughly along the north–south flight track.
This is the Doppler azimuth shift that motivated the 1 km pairing radius and the Doppler check (math §20).

**Description.**
- Made once by hand during exploration; no script in the repository produces it.
- **Each panel**: VV backscatter, grey (bright = strong echo; no colourbar, so only relative brightness counts).
  **Axes**: metres east (x) and north (y) of the AIS position, −600 to +600.
- **Red +**: the AIS position interpolated to the image time (the scene's middle).
- **Panel title**: AIS type, length, speed over ground (kn), and "AIS gap" = seconds to the nearest real AIS report.
- The bright cross-shaped streaks are sidelobes of very strong echoes. The long line in the 3rd panel is a linear
  structure or wake next to the ship (not identified).

**How to read it.** A still or along-track-moving ship sits on the cross. A ship with a line-of-sight speed is displaced along the
track (here ~vertical): e.g. the 228 m tanker at 13 kn sits ~300 m south of its cross. Small AIS gaps (0–4 s) rule out AIS timing as
the main cause.

## One-off: summary of all 11 images (`outputs/summary_11_scenes.png`)

![](../outputs/summary_11_scenes.png)

**Caption.** Every detection from the 11 images on one map, split into fixed objects, moving objects without AIS and AIS-paired ships
(the training examples), next to how many training examples each AIS ship type has.

**Description.**
- Made once by hand; no script in the repository produces it.
- **Left, map**: background = per-pixel median of the 11 images (grey VV σ0; moving ships vanish in the median, fixed objects stay).
  No axis labels or colourbar: it uses the same UTM 33N frame as the per-scene maps (about 322–382 km east, 6,130–6,242 km north).
  **Cyan dots**: fixed objects, i.e. detections that recur at the same place in several images (473). **Red open circles**: moving, no AIS (359).
  **Green dots**: detections paired with AIS = training examples (295).
- **Right, bars**: number of training examples per AIS ship type (x-axis "count"). Cargo 135, Tanker 53, Passenger 30, Dredging 17…
  **Inset (orange)**: histogram of AIS ship length; x = length (m), y = number of ships.

**How to read it.** Green follows the shipping lanes (the Øresund's deep-water route), cyan marks wind farms, bridges and harbours,
and red concentrates near coasts and the wind farm. The bars show how unbalanced the classes are: Cargo dominates, which is why
"always say Cargo" is the baseline to beat. (295 here vs 276 chips and 289 Doppler pairs: chips too close to the image edge and pairs
without an AIS track at the exact imaging time were dropped.)

## Training chips (`outputs/chips_examples.png`)

![](../outputs/chips_examples.png)

**Caption.** Six example training chips for each of the four classes the network learns (Cargo, Tanker, Passenger, Other),
each titled with the ship's AIS length.

**Description.**
- **Grid**: rows = class (from the AIS ship type), columns = the first six chips of that class. 276 chips in total:
  Cargo 134, Tanker 50, Passenger 30, Other 62.
- **Each chip**: 64 × 64 pixels of 10 m = 640 m × 640 m, north up, centred on the detection. No axes (pixel positions carry no meaning here).
- **Grey scale**: normalised backscatter = (σ0 − the chip's median) / 10 dB, shown from −0.5 to 2.0. So 0 = the local sea level
  and 1 = 10 dB brighter. The improved script adds this colourbar and the scale note to the title.
- **Title of each chip**: length from AIS, in metres.

**How to read it.** Longer ships give longer bright streaks, which is what the length head learns. Many are tilted along their course.
Very bright ships show a cross of sidelobes (e.g. Passenger 154 m, 110 m). "Other" is mostly small dots (14–18 m boats), and classes
otherwise look alike, which is why class accuracy is low.

## Training curves (`outputs/training_curves.png`)

![](../outputs/training_curves.png)

**Caption.** How the network improved over 60 training epochs: the loss falls, length error drops below the "always the median"
baseline, but class accuracy on the held-out dates stays around the "always Cargo" baseline.

**Description.**
- **x-axis** (all panels): epoch = one pass over all training chips (0–59).
- **Left**: training loss = cross-entropy (class) + w × Huber loss on log length (math §17–18). No unit; lower is better.
- **Middle**: class accuracy, the fraction of chips (0–1) with the right class. **Blue** = training chips, **orange** = test chips
  (held-out dates), **grey dashed** = accuracy of always answering the most common class (0.46).
- **Right**: median |predicted − AIS length| in metres. Blue/orange = train/test; grey dashed = error of always answering the median
  training length (32 m).
- In the current PNG the y-axes have no labels (the unit is only in the right panel's title). The improved script labels all three.

**How to read it.** Good = the orange curves end above the dashed baseline (accuracy) or below it (length error). Length: yes (28 m vs 32 m).
Class: no (orange ends at ~0.40, below 0.46). The gap between blue and orange in the middle panel is overfitting: too few training examples (math §19).

## Test results (`outputs/test_results.png`)

![](../outputs/test_results.png)

**Caption.** How the trained network does on the 65 chips from the held-out dates (11-12, 11-19, 11-20):
40% class accuracy (confusion matrix, left) and a median length error of 28 m (right).

**Description.**
- **Left, confusion matrix**: rows = true class from AIS, columns = the network's prediction. Each cell's number (and its blue shade,
  colourbar 0–15) is how many test chips fall there. The colourbar is labelled "number of test chips" in the improved version.
- **Right, scatter**: x = AIS length (m), y = predicted length (m). **Blue dots** = test chips; **black dashed line** = perfect prediction
  (1:1). The improved script adds a legend for both, and stops the colourbar overlapping this panel's axis label.

**How to read it.** Confusion: good = big numbers on the diagonal (top-left to bottom-right). Here Cargo is mostly right (15 of 30), but
many Cargo go to "Other" (10), and Tanker/Passenger are rarely right. Length: good = points on the dashed line. Short ships are about right,
but ships over ~150 m are under-predicted (points below the line), a typical "regression to the mean" with few long ships to learn from.

---

## Doppler speed check (`scripts/doppler_check.py`, math §20)

Data: 289 detections matched with AIS, in 11 Sentinel-1 images of the Øresund (Aug–Nov 2026).
"Azimuth" = along the satellite's flight direction (along-track). "Range" = across it, away from the radar.
An **outlier** is a ship whose along-track residual has a robust z-score above 3.5 (median and MAD instead
of mean and standard deviation). There are 11 (3.8%), most likely wrong detection–AIS pairs.

### 1. Observed vs predicted azimuth shift

![](../outputs/doppler_predicted_vs_observed.png)

**File:** `outputs/doppler_predicted_vs_observed.png`

**Caption.** How far each ship appears from its AIS position along the satellite track, against the
shift the Doppler formula predicts from its AIS speed. The points follow the 1:1 line (slope 1.02,
95% CI 1.00–1.05), so the formula Δx = −R·v_r/V explains the shift.

**Description.**
- **x-axis**: predicted azimuth shift −R·v_r/V, in metres. R = slant range (m), V = satellite speed (m/s),
  v_r = ship's line-of-sight speed from AIS (m/s, positive = moving away from the radar).
  Positive = displaced forward, in the direction the satellite flies.
- **y-axis**: observed azimuth offset, the detection's position minus the AIS position (interpolated at the
  moment that ship was imaged), projected on the flight direction, in metres.
- **Blue dots**: matched ships (278). **Orange crosses**: outliers (11). The three that fall beyond the axes
  are drawn on the edge.
- **Grey dashed line**: 1:1 (observed = predicted). **Solid blue line**: Theil–Sen robust fit, slope 1.02,
  intercept +8 m.
- Shifts reach ±500 m. Pearson r = 0.98 without outliers (0.79 with them), Spearman ρ = 0.87.

**How to read it.** Good = points on the dashed 1:1 line and a fit line on top of it. A slope below 1 would mean
the formula over-predicts. A slope of −1 would mean the sign convention is wrong. A cloud with no trend would mean
the offsets aren't caused by Doppler. The vertical spread around the line (29 m robust sd) is the measurement noise.
Points far off the line are usually a detection paired with the wrong ship.

### 2. Radial speed: SAR estimate vs AIS

![](../outputs/doppler_speed_sar_vs_ais.png)

**File:** `outputs/doppler_speed_sar_vs_ais.png`

**Caption.** Each ship's line-of-sight speed measured from the radar image alone (by inverting its along-track
shift), against the same speed computed from AIS. They agree within 0.31 m/s (0.60 kn) RMSE, without outliers.

**Description.**
- **x-axis**: v_r from AIS, in m/s: (SOG, COG) projected on the ground-range direction and multiplied by
  sin(incidence). Positive = moving away from the radar.
- **y-axis**: v_r estimated from the SAR shift, v_r = −V·Δx_az/R, in m/s.
- **Blue dots**: matched ships (278). **Orange crosses**: outliers (11, three drawn on the edge).
  **Grey dashed line**: 1:1. **Box, bottom right**: RMSE without outliers.
- v_r covers about −4.5 to +4.5 m/s (≈ ±9 kn). The bias is −0.01 m/s. The vertical column at x ≈ 0 is ships
  standing still or sailing parallel to the track.

**How to read it.** Good = points tight around the 1:1 line, with no tilt or offset. The vertical distance from
the line is the speed error. One 10 m pixel corresponds to 0.09 m/s, and the noise floor is about 0.2 m/s (1σ),
so speeds below ~0.4 m/s (0.8 kn) can't be told from zero. Only the line-of-sight component is measured:
a ship sailing parallel to the track has v_r = 0 whatever its speed.

### 3. Residuals after removing the Doppler shift

![](../outputs/doppler_residuals.png)

**File:** `outputs/doppler_residuals.png`

**Caption.** What is left of the offsets once the predicted Doppler shift is removed. It's about as narrow as
the across-track control (29 m vs 22 m robust sd) and doesn't depend on ship speed, so the formula removes the
speed-related shift.

**Description.**
- **Left, histogram.** x-axis: offset in metres. y-axis: number of ships (outliers excluded, 278).
  **Filled blue bars**: along-track residual, observed − predicted shift. **Black outline**: across-track
  (range) offset with its median (−13 m) removed. This is the **control**: Doppler doesn't move ships
  across-track, so it shows the pure positioning noise (detector + AIS).
- **Right, scatter.** x-axis: AIS speed over ground, in knots. y-axis: along-track residual, observed − predicted,
  in metres. **Blue dots**: matched ships. **Orange crosses**: outliers, clipped to the ±300 m axis.
  **Grey dashed line**: zero residual.

**How to read it.** Good = the blue histogram about as narrow as the black one (it is: 29 vs 22 m), centred on 0,
and a flat cloud on the right with no trend with speed. Without the correction the along-track offsets would spread
over ±500 m (robust sd 115 m). The residual cloud is a bit wider for moving ships (5–17 kn) than for ships at 0 kn.
That fits an AIS timing lag of ~3–4 s, which adds an error proportional to speed (math §20).

---

## Old vs Doppler-aware AIS matcher (`outputs/matcher_comparison.png`, math §21)

![](../outputs/matcher_comparison.png)

**File:** `outputs/matcher_comparison.png`, made by `scripts/compare_matchers.py` (11 images, 1,113 detections).

**Caption.** Left: how far each detection is from the ship it's paired with. Old pairs are spread up to ~1 km
from the AIS position; new pairs sit within 170 m of the Doppler-predicted position. Right: a 15 kn passenger ship
split into two blobs; the new matcher pairs it with the blob where the Doppler shift (+509 m) puts it.

**Description.**
- **Left, histogram.** x-axis: residual distance in metres, detection to the position of its paired ship, in 25 m bins
  (anything over 1 km is drawn in the last bin). y-axis: number of pairs.
  - **Grey bars**: old pairs, distance to the raw AIS position, which is what the old matcher minimises
    (N = 295; median 82 m, 90% 319 m).
  - **Black dashed outline**: the same old pairs, distance to the Doppler-predicted position (median 30 m, 90% 88 m,
    but a tail to 1.26 km of wrong pairs).
  - **Blue outline**: new pairs, distance to the predicted position (N = 281; median 27 m, 90% 67 m, max 169 m).
- **Right, map.** VV backscatter σ0 in dB (grey, colourbar), a 1.4 km × 1.4 km window from the 10-09 image.
  Axes: metres east and north of the window centre.
  - **Blue +**: the ship's AIS position at its imaging time. **Blue arrow and dot**: the predicted Doppler shift
    (+509 m along the flight direction) and the predicted position.
  - **Blue dashed ellipse**: the 99.9% gate of that prediction (squared Mahalanobis distance ≤ 13.8), stretched
    along the ship's course and the track.
  - **Orange circle**: the detection the old matcher chose (nearest the AIS point, 440 m away).
    **Green circle**: the detection the new matcher chose (40 m from the prediction).
  - **White arrow**: the satellite's flight direction (≈ SSW on this descending pass).

**How to read it.** Left: good = the blue outline piled up near 0 with no tail. The difference between grey and
black is the Doppler shift itself (removing it helps every pair). The difference between black and blue is the
matcher: the black tail beyond ~200 m is pairs the new gate rejects. Right: good = the green circle inside the dashed
ellipse, near the blue dot. Here both blobs belong to the same ship (68–120 m apart in all 8 such cases),
so the label doesn't change, but the chip is now centred on the bright hull instead of a faint fragment.

---

## Run figures (from 2026-12-14): `outputs/runs/<tag>/`

Every `scripts/train.py --tag NAME` run writes two figures to `outputs/runs/NAME/`:

**`training_curves.png`**: seed 0's training, one point per epoch.
Left: training loss (cross-entropy + Huber on log length, no unit). Middle: class accuracy, train (blue) and
test (orange), as a fraction 0–1; dashed grey = always the majority class. Right: median |predicted − AIS length|
in metres, train and test; dashed grey = always the median length. A gap that grows between train and test means overfitting.

**`test_results.png`**: left, the confusion matrix summed over all seeds, shown as **row fractions**: row = true
class (AIS), column = predicted, each cell = share of that true class's test ships (rows add to 100%); the
colourbar runs 0–1. The diagonal is each class's recall. Right: predicted vs AIS length (m) for seed 0, one dot per
test ship; dashed black = perfect prediction. Copy of the best CNN's: [`figures/best_cnn_test_results.png`](figures/best_cnn_test_results.png).

## `outputs/runs/comparison_<name>.png` (`scripts/compare_runs.py`)

Copies: [`figures/steps123_comparison.png`](figures/steps123_comparison.png) (steps 1–3),
[`figures/study_comparison.png`](figures/study_comparison.png) (steps, ablations and simple models).

**Caption.** Several experiments on the same 198 November test ships.
Three panels: class accuracy (fraction of test ships), balanced accuracy (mean of the four per-class recalls)
and median length error (metres, lower is better). One bar per run (x axis, run names; `abl_` = ablation,
`ladder_` = simple model on 9 measured numbers). Bar height = mean over 5 seeds; red dots = the single seeds
(training noise); black error bar = 95% bootstrap interval over test ships (test-set noise); dashed grey =
the rule that needs no learning (always Cargo 53.5%, chance 25%, always the median length 28.5 m).
The simple models' dots coincide because they barely depend on the seed.
**How to read it:** overlapping error bars do *not* mean two runs are equal; use the paired test (math.md §26).

## `outputs/runs/learning_curve.png` (`scripts/learning_curve.py`)

Copy: [`figures/learning_curve.png`](figures/learning_curve.png).

**Caption.** Test scores against the number of training ships (x axis, 247 to 998), for the best CNN (blue),
gradient-boosted trees (orange) and the random forest (green). Each point is the mean over 3 random subsets
of training dates (25%, 50%, 75%, then all); the vertical bar is the spread (sd) between those subsets.
Panels and dashed lines as in the comparison figure. **How to read it:** the CNN's lines still climb (balanced accuracy)
and fall (length error) at the right edge, so it would gain from more images; the tree models are nearly flat.

## `outputs/runs/conformal_<run>.png` (`scripts/conformal.py`)

Copies: [`figures/conformal_cnn.png`](figures/conformal_cnn.png) (CNN), [`figures/conformal_boost.png`](figures/conformal_boost.png) (gradient boosting).

**Caption.** Conformal prediction on the 198 November test ships, calibrated on 170 ships from 7 October dates.
**Left, "does the guarantee hold?":** x = requested confidence 1 − α (0.5 to 0.95); y = achieved coverage on test
(share of test ships whose true type, or true length, is inside the set or interval). Blue circles = type sets with one
threshold; orange squares = per-class thresholds; green triangles = length intervals; dashed black = the target
(perfect calibration); grey band = target ± 2 binomial standard errors for 198 ships. Points inside the band mean the
guarantee holds within noise. **Middle, "price of confidence":** y = mean number of ship types in the set (0–4) for each
requested confidence; asking for more confidence makes the sets bigger. **Right:** coverage at 90% for each true type,
blue = one threshold, orange = per-class; dashed = the 90% target. A bar far below the line is a class the method fails.

## `outputs/runs/comparison_transfer.png` (`scripts/compare_runs.py --name transfer`)

Copy: [`figures/transfer_comparison.png`](figures/transfer_comparison.png). Same layout as the other comparison figures: the
old baseline CNN, the best small CNN (`s0_vvvh_abs`), ResNet-18 from random weights (`resnet18_scratch`), ResNet-18
fine-tuned from ImageNet (`resnet18_imagenet`), random forest and gradient boosting, on the 198 November test ships.

## `outputs/dark/ambiguity_offsets.png` (`scripts/dark_vessels.py`)

Copy: [`figures/dark_ambiguity_offsets.png`](figures/dark_ambiguity_offsets.png).
**Caption.** Where are the much brighter detections relative to each faint unpaired detection? Every pair (faint unpaired
detection, detection ≥ 10 dB brighter within 9 km) over 46 images. **Left:** 2D histogram; x = along-track offset (km, along
the satellite's flight direction), y = across-track offset (km, along the look direction); colour = number of pairs in each
200 m × 200 m cell (white = none). **Right:** the pairs within 300 m across track, counted along track in 100 m bins (y = pairs
per bin); red dashed lines = the ambiguity distance predicted from each image's PRFs and FM rate. **How to read it:** random
neighbours would spread evenly; the two spikes at ±4.75 km on the predicted lines are radar ghosts of bright ships.

## `outputs/dark/dark_map.png`

Copy: [`figures/dark_map.png`](figures/dark_map.png).
**Caption.** All 1135 unpaired moving detections from 46 images on one map. Axes: UTM zone 33N easting and northing (km);
blue-grey = sea (shared sea mask), white = land. Colour = the first reason that explains a detection (grey fragment, purple
ambiguity, green AIS ship nearby, olive image edge, light grey too weak); red, larger dots = dark candidates (nothing explains
them). Counts in the legend. Clusters of red along the coast are near harbours and marinas.

## `outputs/dark/dark_sizes_types.png`

Copy: [`figures/dark_sizes_types.png`](figures/dark_sizes_types.png).
**Caption.** Left: histogram of length measured on the image (m, log scale), AIS-paired ships (blue) vs dark candidates
(orange), each normalised to area 1 (y = density). Right: share of ships per type; blue = AIS ships' true type, orange = the random
forest's top guess for dark candidates. Dark candidates are smaller and mostly "Other" (small craft).

## `outputs/runs/ssl_pretrain/loss.png` (`scripts/pretrain_ssl.py`)

Copy: [`figures/ssl_loss.png`](figures/ssl_loss.png).
**Caption.** Self-supervised pretraining on 3180 unlabelled chips. x = epoch (one pass over the chips, 300 in total); y = NT-Xent
contrastive loss (no unit; lower = the network matches the two views of each chip better). Blue = the loss averaged over each
epoch; dashed grey = the value for random guessing, ln(2·256 − 1) = 6.24 with 256 chips per batch. How to read it: a fast drop then a
slow flattening (5.5 → 2.5) means the network learnt features that survive the random alterations; it stays far below the chance line.

## `outputs/runs/comparison_ssl.png`

Copy: [`figures/ssl_comparison.png`](figures/ssl_comparison.png). Same layout as the other comparison figures (bars = 5-seed mean,
red dots = seeds, black = 95% bootstrap interval, dashed = no-learning rule). Runs: best small CNN, ResNet-18 from scratch, from
ImageNet, self-supervised on our chips (`resnet18_ssl`), random forest.

## `outputs/detection/oresund/pr_curve.png` (`scripts/detection_metrics.py`)

Copy: [`figures/detection_pr_curve.png`](figures/detection_pr_curve.png).
**Caption.** Detector precision-recall curve against AIS. x = recall (share of open-sea AIS ships detected, 0–1); y = precision (share of
detections paired with an AIS ship, 0–1; a lower bound since dark ships count as wrong). Each curve is traced by keeping only detections
brighter than a moving threshold: the brightest few (left) are almost all AIS ships; adding dimmer ones raises recall and lowers precision.
Blue = all 46 images, orange = the 9 November test images; AP in the legend = area under each curve. The curve ends where every detection is kept.

## `outputs/detection/oresund/recall_by_length.png`

Copy: [`figures/detection_recall_by_length.png`](figures/detection_recall_by_length.png).
**Caption.** Share of open-sea AIS ships detected, by AIS length band (x, metres); y = recall 0–1; labels = recall and number of ships.
Over 50 m almost all are found; under 25 m (small boats, near the 20 m resolution) most are missed.
