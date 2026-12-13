# The math behind the code

Each section explains one idea the code relies on, with the formula, the
intuition, and a worked example with real numbers from this project. The
matching code is in [`code-explained.md`](code-explained.md).

**This file is updated every time new code needs new math.**

---

## 1. What a radar pixel measures

Sentinel-1 sends a microwave pulse (wavelength 5.5 cm, "C-band") sideways
and down, and records the echo. Each pixel stores a **digital number (DN)**
proportional to the **amplitude** *A* of the echo.

- **Calm water** acts like a mirror. The pulse bounces *away* from the satellite, so the pixel is dark.
- **A ship** has a deck and a hull at right angles. Together with the sea surface they form a **corner reflector**: the wave bounces deck → hull → back to the satellite. That's a very strong echo, so the pixel is bright.
- **Wind** roughens the sea, so more energy comes back and the sea looks greyer. This is why one fixed threshold can't work everywhere (§7).

**Intensity** is amplitude squared, *I = A²*. It's proportional to the echo's power.

---

## 2. Decibels (dB)

Radar brightness spans a huge range. A ship can be 10,000× brighter than calm
sea. The logarithmic **decibel** scale compresses that:

$$\text{dB} = 10\log_{10}(I) = 10\log_{10}(A^2) = 20\log_{10}(A)$$

So `20 * log10(DN)` (amplitude) and `10 * log10(intensity)` give the same number.
To go back: $I = 10^{\text{dB}/10}$ (`db_to_linear`).

Useful rule: **+10 dB = 10× the power, +3 dB ≈ 2×.**
In our image, calm sea is ~35–41 dB and ships reach 60–70 dB, i.e. 10²–10³·⁵
(100 to 3,000) times brighter.

Why use dB for **looking** but intensity for **statistics**? Averages and
variances (§7) must be computed on the physical quantity (power). The mean of
the dB values is *not* the dB of the mean.

---

## 3. Speckle: why the sea looks grainy

Inside each 10 m pixel there are many small scatterers (wavelets). Their echoes
add up with random phases, sometimes reinforcing and sometimes cancelling.
The result is **speckle**: random grain, even over perfectly uniform sea.

Statistics: averaging *L* independent looks (Sentinel-1 GRD has *L* ≈ 4.4, the
"equivalent number of looks") makes intensity follow a **Gamma distribution**:

$$p(I) = \frac{L^L I^{L-1}}{\Gamma(L)\,\mu^L} e^{-L I/\mu}, \qquad \text{mean } = \mu,\quad \text{std } = \frac{\mu}{\sqrt{L}}$$

The key fact is that **the tail is much heavier than a Gaussian's.** Very bright
speckle pixels are rare but far from impossible. See §7 for why that mattered.

---

## 4. Linear interpolation (AIS position at image time)

A ship reports position $P_a$ at time $t_a$ and $P_b$ at $t_b$. The image was
taken at $t$, with $t_a \le t \le t_b$. Assuming straight, constant-speed
motion over a few seconds:

$$f = \frac{t - t_a}{t_b - t_a}, \qquad P(t) = P_a + f\,(P_b - P_a)$$

$f$ is the fraction of the way travelled: 0 at $a$, 1 at $b$.

**Example:** reports at 05:23:45 (lat 55.700) and 05:23:55 (lat 55.702), image
at 05:23:50, so $f = 5/10 = 0.5$ and lat = 55.700 + 0.5·0.002 = **55.701**.

Doing this with latitude/longitude directly is fine over seconds (metres), because the
Earth's curvature is negligible at that scale.

---

## 5. Otsu's threshold (sea vs land)

After smoothing, the image histogram has two humps: dark sea and bright land.
Otsu's method picks the cut value *t* that best separates them. It
**maximises the between-class variance**:

$$\sigma_B^2(t) = w_0(t)\,w_1(t)\,\big(m_0(t) - m_1(t)\big)^2$$

- $w_0, w_1$ = number of pixels below / above *t*
- $m_0, m_1$ = their average values

Intuition: we want both groups to be big *and* far apart. This is equivalent to
minimising the spread *inside* each group. The code computes $\sigma_B^2$ for all
256 possible cuts at once using running sums (`cumsum`).

---

## 6. Morphology (cleaning the mask)

The mask is a grid of True/False. With a small square "brush":

- **Erosion**: a pixel stays True only if *all* its neighbours are True. That shrinks regions by 1 px.
- **Dilation**: a pixel becomes True if *any* neighbour is True. That grows regions by 1 px.
- **Opening** = erosion, then dilation. Small specks vanish (they're eroded to nothing and can't grow back), while big regions keep their shape.
- **Closing** = dilation, then erosion. Small holes get filled.

`binary_erosion(..., iterations=50)` = 50 px × 10 m = **500 m coastal buffer**.

**Connected components** (`label`): a flood-fill gives each separate region its
own number. Counting pixels per region lets us drop lakes under 50 km²
(500,000 px × 100 m² per px).

---

## 7. CFAR: the detector

### The test
For each pixel with intensity $I$, we estimate the local sea from a **ring**
around it: the square of side 81 px (810 m) minus the inner square of side 31 px (310 m).
The inner "guard" area is excluded so the ship's own pixels don't inflate the
background. Detection if

$$I > \hat\mu + k\,\hat\sigma$$

### Mean and variance from sums
With $n$ ring pixels, $S_1 = \sum I$ and $S_2 = \sum I^2$:

$$\hat\mu = \frac{S_1}{n}, \qquad \hat\sigma^2 = \frac{S_2}{n} - \hat\mu^2$$

(variance = "mean of squares minus square of mean").

### Why it's fast
A ring sum = (sum over big square) − (sum over small square). A box sum can be
computed for **every** pixel with a moving average (`uniform_filter`), whose
cost doesn't depend on the window size. That's ~68 million pixels in ~6 s.

### Why "Constant False Alarm Rate"
The threshold adapts to the local $\hat\mu$, $\hat\sigma$. Calm or windy, the
*probability that a pure-sea pixel passes* (the **false-alarm probability**,
$P_{FA}$) stays about the same.

### Why k = 5 failed and k = 12 works (real numbers)
Expected false alarms = $P_{FA}$ × number of sea pixels (≈ 27 million here).

| k | If sea were Gaussian | Gamma, L = 4.4 (§3) | Observed on 20 Nov |
|---|---|---|---|
| 5 | 2.9·10⁻⁷ → ~8 px | 4.2·10⁻⁴ → ~11,000 px | **33,490 px** |
| 12 | ~0 | 1.6·10⁻⁹ → ~0 px | 3,251 px (mostly real targets) |

The Gaussian assumption underestimates false alarms by a factor of about 4,000. Real sea is
even heavier-tailed than Gamma (wind streaks and waves add "texture").
**Lesson: pick thresholds from the real distribution, not from a habit.**

---

## 8. Grouping pixels and the object centre

Touching detected pixels (8-connectivity: diagonals count) form one object.
Its position is the **intensity-weighted centre of mass**:

$$\bar r = \frac{\sum_i I_i\,r_i}{\sum_i I_i}, \qquad \bar c = \frac{\sum_i I_i\,c_i}{\sum_i I_i}$$

Brighter pixels pull the centre toward them. That's usually the ship's strongest
reflector (superstructure), which is more stable than the blob's edge.

---

## 9. Pairing detections with AIS: the assignment problem

We have *D* detections and *S* AIS ships, with distance $d_{ij}$ in metres.
We want pairs where each detection and each ship is used **at most once**,
minimising the total distance:

$$\min \sum_{i,j} d_{ij}\,x_{ij} \quad \text{with } x_{ij}\in\{0,1\},\ \textstyle\sum_j x_{ij}\le 1,\ \sum_i x_{ij}\le 1$$

The **Hungarian algorithm** (`linear_sum_assignment`) solves this exactly.

**Why not just "nearest ship"?** Greedy can be wrong. Detections at x = 0 and
x = 100 m, ships at 50 m and 400 m:
- Greedy: det(100)→ship(50) costs 50, which leaves det(0)→ship(400) at 400. **Total 450 m.**
- Optimal: det(0)→ship(50) costs 50 and det(100)→ship(400) costs 300. **Total 350 m.**

(This is exactly the case in `test_match_ais_one_to_one_with_distance_limit`.)
Pairs farther apart than 1 km get cost 10⁹, so they're never chosen, and they're
dropped afterwards.

Distance: in UTM metres, $d = \sqrt{\Delta x^2 + \Delta y^2}$ (`np.hypot`).

---

## 10. Coordinates, map grids and reprojection

- **WGS84 lat/lon (EPSG:4326)**: angles on the globe. One degree of longitude isn't a fixed distance (at 55.7 °N it's ~63 km, versus ~111 km for latitude).
- **UTM zone 33N (EPSG:32633)**: a flat projection in **metres** (easting x, northing y), accurate within its 6°-wide zone. That makes "10 m pixels" and "1 km radius" meaningful.

**Affine transform**: a regular grid maps pixel (row, col) to map (x, y) with

$$x = x_0 + (c + 0.5)\cdot 10, \qquad y = y_0 - (r + 0.5)\cdot 10$$

($x_0, y_0$ = top-left corner. The minus sign is there because rows go *down* while northing goes *up*. The +0.5 points at the pixel centre.)

**Ground control points (GCPs)**: the raw radar image is *not* a regular grid.
It carries a lattice of (row, col) → (lon, lat) tie points. GDAL fits a smooth
**polynomial** through them, roughly

$$\text{lon} \approx a_0 + a_1 c + a_2 r + a_3 c r + \dots$$

and uses it (and its inverse) to find, for each output map pixel, where to
read in the radar image.

**Bilinear resampling**: that read position is usually between 4 pixels.
With fractional offsets $u, v \in [0,1)$:

$$I = (1-u)(1-v)\,I_{00} + u(1-v)\,I_{01} + (1-u)v\,I_{10} + uv\,I_{11}$$

**AOI coverage**: $\text{coverage} = \dfrac{\text{area}(\text{footprint} \cap \text{box})}{\text{area}(\text{box})}$.

---

## 11. Why moving ships appear shifted (Doppler azimuth shift)

The satellite works out *along-track* position (azimuth) from the **Doppler
frequency** of the echo, which changes as the satellite flies past a target. If the
target itself moves toward or away from the radar with speed $v_r$, its
Doppler gets an extra shift, and the processor places it at the wrong azimuth:

$$\Delta x \approx -\frac{R}{V}\,v_r$$

- $R$ ≈ 850 km = distance satellite → ship
- $V$ ≈ 7,600 m/s = satellite speed
- So $R/V$ ≈ **112 m of shift per 1 m/s** of radial speed.

A ferry at 13 knots (6.7 m/s) moving mostly toward the radar can shift by
**several hundred metres** along the flight direction. For our descending pass
that's roughly north–south. That matches what we saw (median 125–140 m, up
to ~400 m), and it's why we pair detections within **1 km** instead of trusting the AIS pixel.

---

## 12. Recall and precision (how we score the detector)

- **Recall** = found ships ÷ all real ships. On 20 Nov: 23 / 26 = **88%**.
- **Precision** = real ships ÷ everything we flagged. 23 / 100 = 23% *if* all
  77 unmatched objects were false. Many are fixed structures (wind turbines, bridge) or
  boats without AIS, so the true precision is higher. The next step
  (persistence across dates) will separate those.

Raising *k* trades recall for precision. We picked k = 12 because going from 5 to 12
cut objects from 2,654 to 169 while losing only 3 of 30 ships.

---

## 13. Finding fixed objects across images

**Idea:** a ship's position is effectively random from one image to the next, while a
turbine's position is fixed. Count, for each detection, how many **different
images** have a detection within radius *r* = 60 m.

**How unlikely is it for ships to fool this?** Suppose busy water has a density
of ρ ships per km². The chance that *some* ship happens to be within 60 m of a
given spot in one image is about

$$p \approx \rho \cdot \pi r^2 = \rho \cdot \pi (0.06\ \text{km})^2 \approx 0.011\,\rho$$

Even in a shipping lane with ρ = 1 ship/km², p ≈ 1%. Being there by chance in 3
images out of 11 is then roughly $\binom{11}{3} p^3 \approx 165 \times 10^{-6} \approx 0.02\%$.
A turbine, though, is there 11 times out of 11. So "≥ 3 scenes" separates them cleanly.
(Ferries in port do repeat, but the coastal mask already removes ports.)

**k-d tree:** comparing every detection with every other one costs N² operations.
A k-d tree splits the plane in halves again and again (alternately along x and y),
so a "neighbours within r" query only looks into nearby boxes. That's
~log N steps instead of N.

---

## 14. Why the median (and not the mean) across dates

For one pixel we have 11 values, one per date. Suppose the sea pixel is ~38 dB on
10 dates, but a ship sits on it once at 70 dB:

- **Mean** in power: the single ship is ~1,500× brighter, so it drags the average up by
  ~+20 dB → it looks like land/clutter.
- **Median** (the middle value after sorting): still ~38 dB. One extreme value
  can't move it.

The median ignores anything present in fewer than half the dates: ships,
a windy day, a wet field after rain. It keeps what's there most of the time.
That's exactly what a land/sea map should show. (In statistics this is called a
**robust** estimator: its "breakdown point" is 50%, versus 0% for the mean,
where one bad value can move it arbitrarily far.)

**Result on our data:** per-image masks gave 14–42% "sea". The shared mask gives
42% on every date, the detections on land disappeared, and the AIS ships found on open
sea went from 238 of 273 (87%) to **295 of 329 (90%)**.

---

## 15. Normalising the input

The network multiplies inputs by weights that start small and random (around ±0.1).
If raw chips (values around 48 dB) went in, every first-layer output would be huge
and the gradients would explode or vanish. So each chip becomes

$$z = \frac{x - \operatorname{median}(x)}{10}$$

The sea goes to ≈ 0 and a ship 20–30 dB above the sea goes to +2…+3. Using the
**median** of the chip (not of the whole image) also removes the wind:
a windy day lifts all sea pixels by a few dB, and the median moves with them (see §14 on why the median is robust).

---

## 16. What a convolutional network computes

**Convolution.** A 3×3 filter has 9 weights $w_{ij}$ and a bias $b$. At every
pixel it computes

$$y(r,c) = b + \sum_{i=-1}^{1}\sum_{j=-1}^{1} w_{ij}\, x(r+i,\,c+j)$$

so the **same 9 weights** are reused at every position. A filter that has
learned "bright line running north-east" fires wherever such a line is. With 16
input maps the filter has 16×9 weights and sums over all of them.

**ReLU:** $\max(0, y)$. Without it, stacked layers would collapse into one
linear operation, and linear operations can't separate "long and thin" from
"short and round".

**Max-pooling 2×2** keeps the largest of 4 values. After 3 poolings one number
summarises a 16×16 pixel area (160 m), which is the size of a ship.

**Batch normalisation:** for each filter, over a batch,
$\hat y = \gamma\,\frac{y - \mu_{batch}}{\sigma_{batch}} + \beta$, with $\gamma,\beta$ learned.
At test time the stored running averages of μ and σ are used instead.

**Learning = gradient descent.** The loss $L$ is a number that is large when the
guesses are bad. Back-propagation (the chain rule of calculus, applied layer by
layer) gives $\partial L / \partial w$ for every weight. Then every weight takes a small step downhill:

$$w \leftarrow w - \eta\, \frac{\partial L}{\partial w}$$

where η is the **learning rate**. **Adam** is a refinement: it keeps a running mean
of each weight's gradient (momentum, to smooth the noise of small batches) and of
its square (so each weight gets its own step size).

**Cosine schedule:** $\eta_t = \tfrac{\eta_0}{2}\left(1 + \cos\frac{\pi t}{T}\right)$
for epoch $t$ of $T$. It starts at η₀ = 3·10⁻⁴ and glides to 0, so the last epochs
make tiny adjustments instead of jumping around.

---

## 17. Softmax and cross-entropy (the class error)

The class head gives 4 scores $s_k$. **Softmax** turns them into probabilities:

$$p_k = \frac{e^{s_k}}{\sum_j e^{s_j}}$$

Scores (2, 0, 0, −1) become (0.80, 0.11, 0.11, 0.04). The **cross-entropy** loss for
a chip whose true class is $t$ is

$$L_{class} = -\,w_t \log p_t$$

If the model gives the true class 0.80, the loss is 0.22. At 0.04 it's 3.2. Confident
wrong answers are punished hardest. $w_t$ is the **class weight**:

$$w_k = \frac{N}{K\, n_k}$$

(N chips, K = 4 classes, $n_k$ chips of class k). With our training set, Cargo (104 chips) gets
0.51 and Passenger (19 chips) 2.78. A Passenger mistake costs as much as about 5.5 Cargo
mistakes, so ignoring the small classes no longer pays.

---

## 18. Predicting length on a log scale, and the Huber loss

Lengths run from 5 m to 274 m. If the network predicted metres directly, a
40 m error on a 250 m tanker and a 40 m error on a 15 m tug would count the same. But the first is
a 16% error and the second is 270%. On the log scale

$$\log \hat L - \log L = \log \frac{\hat L}{L}$$

is a **relative** error: a 10% overestimate costs ≈ 0.095 whatever the ship's size.

The **Huber** (smooth L1) loss on $d = \log\hat L - \log L$:

$$h(d) = \begin{cases} \tfrac12 d^2 & |d| < 1 \\ |d| - \tfrac12 & |d| \ge 1 \end{cases}$$

It's quadratic for small errors (smooth, precise) and linear for big ones, so a single
wrong AIS length (transponders sometimes send nonsense) can't dominate the training.
The total loss is $L_{class} + \lambda\, h$, with λ = `--length-weight` = 1.

---

## 19. Honest testing: splitting by date, validation, baselines

**Why by date.** The same ferry crosses the Øresund in almost every image. With a
random split, the test set would contain ferries the network already saw in
training, and the score would measure memory, not skill. Holding out whole
dates (11-12, 11-19, 11-20 → 65 chips) asks the real question: *how well does it
do on a day it has never seen?* That's the situation in Messina.

**Why a separate validation set.** Every choice made by looking at test scores
(learning rate, number of epochs…) leaks a little of the test set into the model.
So choices were made with the test dates **removed** (`--drop-dates`), scoring on
two other dates (10-31, 11-07). The test dates were used **once**, at the end.

**Why baselines.** 46% accuracy sounds bad, but it's what "always say Cargo" gets.
A score is only meaningful next to the simplest rule that needs no learning.

**Small-sample noise.** With n = 65 test chips, an accuracy p has a standard error of

$$\sqrt{\frac{p(1-p)}{n}} = \sqrt{\frac{0.4 \cdot 0.6}{65}} \approx 6\%$$

so 40% means "somewhere around 28–52%". The validation runs (about 50 chips) moved by
10 points just from changing the number of epochs. With this little data, differences of
a few points are noise.

**First results (run 1, 211 training chips):**

| | model | simple rule |
|---|---|---|
| class accuracy | 40% | 46% (always Cargo) |
| balanced accuracy | 39% | 25% (chance) |
| median length error | 28 m | 32 m (always median), 29 m (bright spot × 10 m) |

The network picks up some signal: it is well above chance on the rarer classes, and best on
"Other" (7 of 9), which are mostly small boats. It doesn't yet beat the simple rules
overall. The training curves show the usual sign of **too little data**: training
accuracy keeps rising while test accuracy stays flat. The cure is more examples.
