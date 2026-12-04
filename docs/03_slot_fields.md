# 03. Slot fields: what every bit of an object means

![slot field map](img/analysis/field_map.png)

Each 36-byte slot is **one little-endian bit field**: bit 0 is the LSB of slot byte 0, bit 8 the LSB of byte 1, and so
on. A field `start|len` is

```python
(int.from_bytes(slot, "little") >> start) & ((1 << len) - 1)
```

In a DBC that is Intel `start|len@1+` on the slot bytes. Most numeric fields are **offset binary** (zero near
the middle of the code range).

**Confidence:** ● confirmed (exact rule or replicated on held-out drives) · ◐ likely (consistent structure and
physics; the scale or name is the leading reading) · ○ candidate (a leading interpretation with supporting patterns).

The layout follows Continental's generic ARS object list (kinematics with standard deviations, class and dimensions,
lifecycle and maintenance state, existence probability). That template guided the naming; every decision below comes
from this radar's own data.

## Kinematics

| bits | field | decode | conf. |
|---|---|---|---|
| `32\|12` | **dRel**, forward distance from the radar | `(code − 160) / 16` m | ● field/scale; ◐ physical zero |
| `44\|12` | **yRel**, lateral, left positive | `(code − 2048) × 0.015` m (66.7 codes per metre); \|code − 2048\| ≥ 2000 is a sentinel | ● sign, ● scale ([06](06_accuracy.md#lateral-position)) |
| `64\|10` | **vx over ground** | nominal `(code − 510.5) × 0.15` m/s; vRel = vx − v_ego | ● ground-speed interpretation; ◐ exact zero/scale |
| `74\|10` | **vy over ground**, left positive | nominal `(code − 510.5) × 0.15` m/s (fits 0.142-0.155) | ◐ |
| `84\|10` | **ax over ground**, filtered | `(code − 510.3) ×` about 0.075 m/s²: the track's own acceleration through a first-order filter with a 0.9-1.5 s time constant and no extra delay, so its gain depends on frequency (DC 0.035-0.08 by estimator, about 0.085 at 1-2 Hz; this is why single static fits gave 0.035-0.086); over ground: parked objects move by +2-3 codes per m/s² of ego acceleration | ◐ field and dynamics; ○ DC scale |
| `96\|10` | **ay over ground**, filtered | `(code − 511) × 0.05` m/s²; follows the kinematic value by ~0.5 s | ◐ |
| `208\|6` | **coarse heading over ground**, left positive, clipped to 0-63 | `clip(floor(atan2(vy, vx) × 64/π), 0, 63)` of the radar's unquantized velocity: code × π/64 rad | ● formula |

- **The velocity is over ground**: traffic sits on the ego-speed diagonal, parked objects on 0 and
  oncoming traffic on −v_ego.

  ![over ground](img/analysis/vground_vs_ego.png)

- **Lateral motion and acceleration live in the radar's rotating frame.** With yaw rate ω (left positive):
  `vy = dy/dt + ω·x` and `ay = dvy/dt + ω·vx`. With that correction, `74|10` fits 0.142-0.145 m/s per code on
  three drive groups, and 0.147-0.155 against the gyro in turns (three partitions, 700 segments). `96|10` tracks lateral
  acceleration at r = 0.92 / 0.88 / 0.90 (development / confirmation /
  further drives), 0.84 / 0.78 / 0.83 after removing ego's own lateral acceleration, at about 0.05 m/s² per code (0.045-0.062 on two cars). The "0.5 s lag" is the phase of a first-order filter with a
  1.0-1.3 s time constant and no extra delay, the same kind of filter as `84|10`
  ([`rotating_kinematics.json`](../data/analysis/summaries/rotating_kinematics.json), [`field_units_dynamics.json`](../data/analysis/summaries/field_units_dynamics.json)).
- **The heading output closely follows the clipped velocity angle.** It matches
  `floor(max(atan2(vy, vx), 0) × 64 / π)` on 97.4-98.3% of settled moving samples (99.4-99.7% within one code),
  with the best agreement at zero lag. Rightward headings read 0; oncoming motion reads 60-63, or 0 when it drifts
  slightly right (the angle is then just above −π and clips). Where the heading changes while both velocity codes
  hold, the new code lies inside the angle range those codes allow (±0.075 m/s) on 80 % of cases: the radar computes
  it from its unquantized velocity, so it adds only sub-code direction at code boundaries. Two cars ([`heading_quantization.json`](../data/analysis/summaries/heading_quantization.json)). Counts:
  [`heading_component_bins.json`](../data/analysis/summaries/heading_component_bins.json),
  [`velocity_heading.json`](../data/analysis/summaries/velocity_heading.json).

  Against the road direction where ego later passes the target's position the output correlates at r = 0.89-0.93
  (assuming the target follows that path; `heading_208` in
  [`decode_references.json`](../data/analysis/summaries/decode_references.json); checked cases in
  [`heading_interpretation.json`](../data/analysis/summaries/heading_interpretation.json)).

  `200|7` tells output states apart: code 63 pairs with heading 0 on all 393,268 rows, and code 127 on all but 14 of 35,871. Heading 0
  also covers clipped rightward motion, so `200|7` is read at its full seven bits
  ([`heading_default_state.json`](../data/analysis/summaries/heading_default_state.json)).

  ![heading](img/analysis/heading_field.png)

  ![angle and published component updates](img/analysis/heading_component_updates.png)

  ![angle and neighbouring code states](img/analysis/heading_default_state.png)

Scales and accuracy are in [06](06_accuracy.md).

## Lifecycle and confidence

| bits | field | decode | conf. |
|---|---|---|---|
| `0\|2` | **state** | 0 deleted (the age-0 row: the track's last record, existence 0, shown only in some header timing phases, [02](02_object_list.md#an-objects-life); tracks are born at age 1), 1 measured, 2 coasting: predicted without a new measurement (speed unchanged on 66 % of its records against 36 %, smoother range; half of its spells end the track) | ◐ |
| `2\|6` | **slot index** | 0-19 = this slot's position; 63 = unallocated | ● |
| `8\|5` | **startup code** | `min(30, floor(31 × (2/3)^max(age − 4, 0)))` while the motion code is 5 | ● |
| `13\|1` | flag next to the startup code | set on almost every sample; toggles independently of `8\|5` | raw |
| `14\|1` | **oncoming-like state** | 0/1; can persist after slowing and reset before a native allocation ends | ● structure, ◐ meaning |
| `16\|8` | **existence probability** | % (10-100); `20\|3` is its bits 4-6 (score // 16); `NativeObject.existence_pct`. Never below 10 on a live track: the step that would cross 10 ends it. Falls toward the beam edge: 12-17 points lower at azimuth ≥ 9° than within 2° at 60-130 m ([`camera_assoc_sigma.json`](../data/analysis/summaries/camera_assoc_sigma.json)) | ◐ |
| `24\|7` | **age** | radar cycles: 1 at birth, saturates at 126, 0 = slot retiring | ● |
| `107\|1` | **predicted record** | set on 45% of a track's last five records vs 2.6% elsewhere; clear on all 144 tested velocity excursions; `NativeObject.predicted`, published as `measured = False` | ◐ |
| `109\|3` | **motion code** | see table below | ◐ |

**Score `16|8`.** Commonly sits at 100 on settled tracks and can decline in either state. In state 2 it steps
down by **exactly 20 or 1 per cycle** (every one of 6,330 mature state-2 updates: 20 on 76 %, 1 on 24 %,
[`score16_countdown.json`](../data/analysis/summaries/score16_countdown.json)), and the slot is freed near 20.
When the score is at most 40, the step is 20 and `107|1` is clear, the allocation is removed on the next record 82-86%
of the time ([`score16_outcomes.json`](../data/analysis/summaries/score16_outcomes.json)). `20|3` is bits 4-6 of this byte
(score // 16), so it reads 6 → 5 → 3 → 2 → 1 during that countdown. A track that returns to state 1 shows a higher score on 76 % of 1,041 development-set
returns and a lower one on 24 %. The byte behaves as an
**existence probability in percent**, the quantity the Tesla Model 3's Continental radar sends as `ProbExist`
([`continental_field_map.json`](../data/analysis/summaries/continental_field_map.json)). It reaches 100 % at about age 21 (p90 30), well before
range and velocity converge, which is why the object-list configs (`raw`, `fused`) keep the age-60 publication gate.

**Predicted records `107|1`.** Set on 45% of the last five records of a track's life against 2.6% elsewhere, with lower
range noise while set (median 0.19 vs 0.41 m from the track's own trend) and lower existence (median 80 vs 100): the record behaves as a
prediction (◐), like the Tesla radar's `Meas = 0`. Velocity excursions arrive as measured records: all 144 tested
excursions have `107|1` clear.

**Startup code `8|5`** matches its formula on 134,217 / 134,217 birth samples across 24 drives (the rows of the three groups summed)
([`startup_low5_decay.json`](../data/analysis/summaries/startup_low5_decay.json)): ages 1-4 read 30, then
20, 13, 9, 6, 4, 2, 1, 1, 0. Once the motion code leaves 5 the field takes mature values.

**Motion code `109|3`** ([`full_movement_code.json`](../data/analysis/summaries/full_movement_code.json); the two-bit view `109|2` (`move_state`) omits bit 111):

| code | behaviour | reading |
|---|---|---|
| 0 | positive longitudinal ground velocity | moving forward |
| 1 | slow | slow or standing |
| 2 | negative longitudinal ground velocity | oncoming |
| 3 | lateral velocity < −0.15 m/s on 393 / 393 mature samples | moving right (crossing) |
| 4 | lateral velocity > +0.15 m/s on 600 / 602 mature samples | moving left (crossing) |
| 5 | all 48,044 age-1 to age-3 samples | initializing |
| 7 | slow after sustained motion (81 of 81 reviewed mature histories that end slow) | stopped after moving |

Bit 14 is an **oncoming-like motion state**. It stays set after an oncoming object slows, and it clears
while the same allocation continues (6,618 updates, 119 of them with both velocity codes unchanged), often together
with an angle-state change. Counts are in [`heading_default_state.json`](../data/analysis/summaries/heading_default_state.json)
(the 6,618 in [`decode_claim_sources.json`](../data/analysis/summaries/decode_claim_sources.json)).

## Lane assignment

| bits | field | decode | conf. |
|---|---|---|---|
| `128\|3` | **lane state** | 3 ego lane, 2 right lane, 4 left lane; 1 / 5 / 7 = all lane weights zero | ● structure, ◐ names |
| `120\|3` | **ego-lane boundary crossing** | 0 none; 2 crossing the left boundary moving right (**cut-in from the left**), 3 the left boundary moving left, 4 the right boundary moving right, 5 the right boundary moving left (**cut-in from the right**); bit 120 = moving left | ◐ |
| `148\|4` | **right-lane weight** | 0-15 | ◐ |
| `152\|4` | **left-lane weight** | 0-15 | ◐ |
| `156\|4` | **ego-lane weight** | 0-15 | ◐ |
| `131\|4` | dominant lane weight | the largest of the three weights or one less (99.6-99.7 % of samples with a nonzero weight) | ● derived |

**Lane crossing `120|3`.** It is 0 except while a vehicle crosses a boundary of the ego lane (0.2 % of rows, runs of a few
records): its lateral speed is three times the usual (median 0.68 against 0.23 m/s), the lane state changes within a second
on 98 %, and the sign of the lateral speed matches the code on 92-98 %. A vehicle crossing the whole ego lane reads 2 then 4
(left to right) or 5 then 3 (right to left), and the lane state before and after moves the same way. Values 2 and 5 are a
radar-native cut-in flag; the second car shows the same signs, lane states and order. `NativeObject.lane_crossing_code`
([`decode_round3.json`](../data/analysis/summaries/decode_round3.json), block `lane_crossing_120`).

The three weights **sum to 15 or 16** whenever any is nonzero (191,151 of 191,153 samples; all 54,191 nonzero rows of the bundled drives,
[`midband_weight_triplet.json`](../data/analysis/summaries/midband_weight_triplet.json)): they behave like a
lane-assignment probability in 1/15 steps (◐). The lane state matches the dominant weight on 99.8% of samples (bundled `slots.parquet`) and carries
all-zero weights for codes 1 / 5 / 7 ([`weight_state128.json`](../data/analysis/summaries/weight_state128.json)).

![lane weights](img/analysis/lane_weights.png)

The dominant weight sits one lane width apart: median yRel −3.7 m (right), −0.1 m (ego), +3.5 m (left; settled tracks at 5-120 m,
[`figure_numbers.json`](../data/analysis/summaries/figure_numbers.json)), and it names the right, ego or left lane correctly for 98.5-99.2 % of
rows selected by position ([`weight_lateral_roles.json`](../data/analysis/summaries/weight_lateral_roles.json)). At the lane
edges, weight moves smoothly from one lane to the next. The ego-lane weight behaves as the radar's own **in-path** estimate (◐).
Radard takes the lateral position from the camera's uncertainty ([08](08_openpilot_integration.md#what-radard-does-with-radar-points)).

The decoder exposes the triplet as `NativeObject.raw_weights148` (right, left, ego order as on the wire) and the state
as `raw_weight_state128`.

## Camera association

| bits | field | behaviour | conf. |
|---|---|---|---|
| `112\|3` | **camera-association state** | 0 = radar only; 1 (rarely 2-4) while the camera has the vehicle | ◐ |
| `136\|4` | association confidence | 15 on 91 % of rows with `112\|3` = 0; restarts at 3-7 (median 4) when `112\|3` becomes non-zero (1,279 onsets on the bundled drives) and climbs to 14-15 | ◐ |
| `181\|1` | daylight latch | set on a quarter of mature vehicle rows by day, on 2 of 59,988 at night; one of the five-cycle latches (below): a phase latches after a dip in existence, which about halves over the five records before (mean 92 → 46, median 80 → 39) | ◐ latch structure; ○ meaning |

![camera association by day and night](img/analysis/camera_association.png)

Two slot fields follow what the camera can see (the camera's object data, like the 0x85 lane curves, likely reach the
radar over another link):

- **By day** `112|3` is non-zero on 99.7 % of in-lane vehicles at 5-40 m, on 62 % at 40-50 m and on 0.7 % at 50-80 m:
  a sharp range limit near 45 m at every ego speed. It is non-zero on 98 % within ±6° of boresight and falls to 62-67 % beyond ±20°, reads 0 for pedestrians, two-wheelers and class 5, and is set on 5-21 % of
  oncoming vehicles.
- **At night**, when the camera switches to light-source records ([05](05_acc_target_and_support.md#0x240-0x248-context-frames)),
  the share rises with range: non-zero on 69 % at 5-40 m and on 85 % at 50-80 m (67 % and 99.6 % on a second set of drives).
- The position stays continuous when the state changes (median lateral change 0.03 m, as on any other record).
- **At night the published range and lateral sigma move with the state** on the same track at unchanged range (◐): `224|7` falls 4.2 counts [3.7, 4.8] when the camera association starts
  (negative on 98 % of 123 events) and rises 2.5 [1.8, 3.0] when it ends (positive on 91 % of 98), more at longer range; `232|8` falls 0.5 and rises 0.3. `240|7`, in the record's other update block, shows no clear step (−1.2 [−2.9, +0.3], −0.4 [−1.0, +0.3]).
  No `224|7` step was seen by day at about 41 m (118 events).
- **The real range scatter moves the same way.** Against wheel odometry on stationary vehicles at equal range, fast range scatter with association is 0.66 [0.59, 0.78] of that without it at night on the owner's car and the second car, and 0.80 [0.68, 0.97] on 42 fleet cars, with `224|7` at 0.74 and 0.81. By day below 50 m there is no reduction: 1.11 [1.03, 1.19] and 1.02 [0.96, 1.09], `224|7` 1.08 and 1.03. This compares different objects and covers fast scatter only, so it does not give the range bias or the camera's weight ([`camera_assoc_sigma.json`](../data/analysis/summaries/camera_assoc_sigma.json)).

  ![Night steps of the range and speed sigma codes when the camera association starts or ends](img/analysis/camera_assoc_sigma.png)

- `181|1` is set on 24.5 % of mature vehicle rows (classes 2 and 3) by day and on 2 of 59,988 at night (31.4 % and 0 of 12,136 on the second
  set; 29.8 % and 0 of 8,188 decoded from original logs), and more often at long range (22 % at 10-40 m, 43 % at 80-120 m).

Numbers: [`slot_camera_association.json`](../data/analysis/summaries/slot_camera_association.json).

## Class and size

| bits | field | decode | conf. |
|---|---|---|---|
| `163\|3` | **class** | 1 new, 2 car, 3 large vehicle, 4 pedestrian, 5 cyclist / person (○), 6 two-wheeler | ◐; 5 ○ |
| `140\|3` | class, second encoding | 0, 5, 7, 1, 3, 4 ↔ class 1, 2, 3, 4, 5, 6 (exact on 1,253,081 rows) | ● |
| `115\|5` | **class confidence** | `code × 5` %: mostly 0 while the class is 1, 4-20 otherwise | ◐ |
| `216\|6` | **width** | `(code + 1) × 0.1` m | ◐ |
| `56\|8` | **length** | `code × 0.1` m; eight bits (bit 63 is the MSB): long trucks reach codes 128-137 (12.8-13.7 m), continuous through 127 on every car ([summary](../data/analysis/summaries/slot_length_eight_bits.json)) | ◐ |
| `272\|5` | **coarse length code** | ≈ length / 0.555 m (within one code of the rounded value on 91 %, exact on 66 %); changes with the length estimate, barely with range | ◐ |

**Class confidence `115|5`.** Values are 0 and 4-20, so 20 is 100 %. It is 0 on 83 % of class-1 rows and
4-20 on every car row, starts near 55 % for a track born as a car and settles at 80-90 % (median 16-18 from age 25), and moves by exactly one
step per cycle on 95-96 % of its changes. The class follows it: when a large vehicle is re-classified as a car, the value
has fallen to 5 (25 %) on the record before and restarts at 15 (106 switches; 4-5 before and 14-15 after on the middle
80 %). A track promoted from class 1 to car typically starts at 15 (75 %), to large vehicle at 12. The decoder exposes it as
`NativeObject.class_confidence_pct`. The three bits above it (`120|3`) are the lane-crossing code in the lane section below.

**About a quarter of new objects start with an initialization template.** On 5,774 of 22,501 age-1 outputs,
the association confidence `136|4`, length `56|8`, width `216|6` and full byte `272|8` are all zero, and on all 1,253,081 occupied rows
(700 segments) they are zero together. These rows always have motion code 5, class 1, state 1,
range code 160 (0 m) and lateral code 2047: the position is a placeholder, while the velocity codes already vary.
The radar also flags these rows itself: slot bits `13|3` (`byte 1 >> 5`) read `7` (`111b`) on 100 % of age-1 template
rows (12,472 / 12,472 on two RAV4 `03100` cars plus 3,358 / 3,358 across RAV4 `01100`, Yaris and C-HR) and never
otherwise. (Bit 15 alone is also set on rare live crossing-right rows where `13|3 = 4`, so `13|3 == 7` — or `age == 1`
with zero size codes — is the exact check.)
All four attributes are nonzero from age 2. The decoder marks template rows `geometry_valid = False`, so the object-list
configs (`raw`, `fused`) withhold them. Counts are in
[`initial_attribute_zeros.json`](../data/analysis/summaries/initial_attribute_zeros.json).

![Joint initial attribute and position codes](img/analysis/initial_attribute_zeros.png)

The class code and the two size fields describe one consistent object box. The table is the 399-segment run recorded in
[`decode_claim_sources.json`](../data/analysis/summaries/decode_claim_sources.json) (share and speed over all rows, size over mature rows);
on the bundled drives A-C the settled medians are 1.8 × 4.9 m for cars and 2.0 × 6.1 m for large vehicles
([`figure_numbers.json`](../data/analysis/summaries/figure_numbers.json), figure below), and the per-allocation medians over 700 segments are 1.8 × 4.7 m
and 1.9 × 5.7 m (`class_kinematics` in [`decode_references.json`](../data/analysis/summaries/decode_references.json)):

| class | share of rows | median speed (2-D, all rows) | width | length |
|---|---|---|---|---|
| 1 new | 15% (median age 5) | 2.6 m/s | — | — |
| 2 car | 75% | 9.2 m/s | 1.8 m | 4.9 m |
| 3 large vehicle | 9% | 4.9 m/s | 2.0 m | 5.7 m |
| 4 pedestrian | 1% | 0.7 m/s | 0.5 m | 0.4 m |
| 6 two-wheeler | rare | 9.4 m/s | 0.7 m | 1.7 m |

On 43 strict camera pairs, width agrees with the camera's vehicle width to about 0.05-0.07 m (per-track median, ○).

**Class and size are the radar's own (◐).** Across 75 drives (rows of age ≥ 25):
- **Pedestrians** (1,322 rows) are camera-associated on 0 % of rows and carry 78 % class confidence and a 0.5 × 0.4 m size.
- **Cars** are camera-associated on half their rows and measure 1.8 m wide either way; class confidence is 85 % on rows with `112|3` = 0 against 80 % overall.
- **When the camera associates** with a track, the width changes by more than 0.2 m on 8 % of 245 onsets (4 % elsewhere), the length by more than
  0.5 m on 16 % (6 %) and the class on 17 % (8 %). So the radar creates class and size from its own data, and a camera association refines the length and the class of an
  existing track. Numbers: [`object_size_provenance.json`](../data/analysis/summaries/object_size_provenance.json).

**Class 5 carries candidate cyclist and person associations (○).** Four reviewed lifecycles across three drives align
with visible cyclists, including two that reach mature age. Two runs on another drive nominally follow visible
walkers, including one with 31 mature rows. The camera review covers 21 episodes across 11 drives from a
45-episode inventory. The radar's own kinematics point the same way: class-5 objects measure 1.2 × 0.7 m (length × width, per-object
medians, a different statistic from the row medians in the table above; between pedestrians at 0.5 × 0.6 m and
two-wheelers at 1.6 × 0.7 m on the same per-object basis) and move at 2.0 m/s median, from walking pace up to 6 m/s: the size of
a bicycle at walking-to-cycling speed. All 968 class-5 samples read `136|4` = 15, the value of rows with `112|3` = 0, and their
coarse length code `272|5` spans 4-11. Counts are in [`class5_video_review.json`](../data/analysis/summaries/class5_video_review.json) and
[`decode_references.json`](../data/analysis/summaries/decode_references.json).

![object size](img/analysis/object_size.png)

## Pass-through: the fields in `NativeObject`

`decode_native_slot` returns each field as a raw code or in its nominal unit; confidence is that of the field's own row in this doc.

| output | `NativeObject` attribute | bits |
|---|---|---|
| distance, lateral position | `d_rel`, `y_rel` | `32\|12`, `44\|12` |
| speed over ground (minus ego speed = relative speed) | `v_long_ground`, `vel_code` | `64\|10` |
| lateral speed | `v_lat_ground`, `v_lat_code` | `74\|10` |
| acceleration (filtered, raw code; codes centred on 511; physical zero 510.3, about 0.075 m/s² per code with ego stopped) | `accel_like_code` | `84\|10` |
| tracked / measured | `age`, `predicted` (Meas = 0), `movement_code` | `24\|7`, `107\|1`, `109\|3` |
| existence probability | `existence_pct` | `16\|8` |
| secondary score (track-confidence percent) | `secondary_score_pct` | `184\|8` |
| class, class confidence | `object_class`, `class_confidence_pct` | `163\|3`, `115\|5` |
| size | `length_m`, `width_m`, `height_code` (coarse length code; name kept for compatibility) | `56\|8`, `216\|6`, `272\|5` |
| uncertainty codes | `range_unc_code`, `lateral_unc_code`, `vel_unc_code`, `vlat_unc_code`, `accel_unc_code`, `lateral_accel_unc_code`, `orientation_unc_code` | `224\|7`, `232\|8`, `240\|7`, `248\|7`, `256\|8`, `264\|8`, `200\|7` |

Relative speed is the over-ground speed minus ego speed. The ACC target's relative speed, acceleration and lateral speed are in
[05](05_acc_target_and_support.md); `UNCERTAINTY_PER_COUNT` holds the scales below.

## Uncertainty and quality

| bits | field | behaviour | conf. |
|---|---|---|---|
| `224\|7` | σ dRel (≈ 0.24 m per count below 40 m, 0.23 overall, against the ACC target). Against wheel odometry on stationary objects the range scatter is ≈ 0.34 m + 0.10 m per count on about 200 cars (per-car 0.08-0.13), linear in the code up to 35, so a σ code rather than a variance ([summary](../data/analysis/summaries/range_sigma_odometry.json)) | grows with range (median code 3 below 20 m, 45 beyond 90 m on the bundled drives), shrinks with track age | ◐ field; ○ unit |
| `232\|8` | σ yRel (≈ 0.10 m per count against the ACC target; stationary objects on about 200 cars scatter laterally by ≈ 0.13 m + 0.06 m per count, a lower bound); eight bits: far young tracks reach 128-255, 255 saturated | grows with \|yRel\|, shrinks with age | ◐ |
| `240\|7` | longitudinal velocity error scale (≈ 0.043-0.045 m/s per count against the ACC target at codes 15-35, pooled over range; within a fixed range band the grade depends on the drives, from flat to clearly rising); on stationary objects across about 200 cars it barely grades the speed error (≈ 0.004 m/s per count over a 0.3 m/s floor), so the ACC-referenced unit should not be read as a stationary-object speed σ | grows with range, shrinks with age; higher when vRel disagrees with the camera (AUC 0.62 within range and age strata at 30-60 m, 0.70 pooled) and during velocity excursions below 40 m | ◐ |
| `248\|7` | σ vy | grows with \|yRel\|, shrinks with age; linear and the same on both cars. Against stationary objects (true lateral speed 0) about 0.085 + 0.03 m/s per count; on moving leads, against the ACC target's lateral speed, up to about 0.09 per count; the earlier 0.37 m/s per count was far too wide | ◐ field and form; ◐ unit (stationary objects) |
| `200\|7` | orientation uncertainty | ≈ 3.1 × `248\|7` / speed (m/s) on movers (interquartile 2.5-3.8); 63 for stopped objects, 127 sentinel | ◐ |
| `256\|8` | covariance-like code that grows from zero at track birth | starts at 0-2 when a track is born and grows as about 5.4·√t codes (exponent 0.52-0.54, the same curve at every range) until it reaches a plateau set by range: about 7 below 15 m, 13 at 30-40 m, 17 at 60-80 m, 19 beyond 100 m; min(5.4·√t, plateau) explains R² 0.76 / 0.80 on held-out drives of both cars; it steps up on predicted records. The growth law is confirmed (●); what it measures is a candidate: the uncertainty of an acceleration state that starts at zero (`84\|10` sits within ±1 code of zero for most of the first 0.5 s of a track). Within a range band the code is mostly track age, so near-range grades of the `84\|10` spread (pooled slope 0.06-0.07 per code within 20 m) are confounded with maturity and are not a unit ([summary](../data/analysis/summaries/sigma_256_264_growth.json)) | ● growth, ○ meaning |
| `264\|8` | σ ay-like covariance state | 12-13 at track birth, falling to about 2 within 3-8 s on moving objects at every range (stationary near objects settle at 4-6); it rises on predicted records and falls back; beyond `248\|7` it still grades the scatter of `96\|10` around the track's own lateral-speed change (conditional ρ 0.09-0.26 on held-out drives of both cars) ([summary](../data/analysis/summaries/sigma_256_264_growth.json)) | ◐ |
| `184\|8` | **track-confidence percent** | 0 on the deletion record (age 0), 90-99 on young tracks and 100 within a few cycles; 100 on 98 % of rows. It dips more often on moving vehicles (5.2 % of rows) than on stationary roadside, narrow or driven-over objects (0.1-1.6 %), the opposite of what an obstacle probability would show; the owner drives held few overhead or drive-over objects (11 in-path tracks) | ◐ |
| `168\|10` | no-measurement latch | all ones or all zeros; one of the five-cycle latches (below): a phase latches on a cycle without a near-scan measurement (77-81 % of latch records are predicted, `107\|1`; 96.6 % of predicted rows have it set), so most tracks born far out have it set from their first records (82 % of tracks born beyond 70 m, 34 % inside 40 m) and k follows the range at birth | ◐ latch structure; ◐ trigger |
| 183 | velocity re-initialisation latch | one of the five-cycle latches (below): a phase latches when the track's over-ground speed is re-initialised: across the seven records around the first latch record, 83 % change speed by more than 3 m/s (median +9 m/s among them; 3 % of other records), and the uncertainty codes jump by about 13 | ◐ latch structure; ○ trigger |

**Five-cycle latches (◐).** `168|10`, `181|1` and bit 183 are each five sticky latches, one per phase of the track's age mod 5: a phase,
once set, stays set until the track ends (on, then off five records later: 0 of 1.14 M pairs), so the count of set phases in any five
records never drops. The phase belongs to the track, not to a radar-wide counter or the slot. A steady value therefore says only that the
event happened at some time on that phase; the record where a phase newly sets is the one that carries the event ([`latches_and_pitch_codes.json`](../data/analysis/summaries/latches_and_pitch_codes.json)).

- **Which error each sigma follows** (two drives, within range bins): `224|7` and `240|7` follow longitudinal errors
  (range, speed against the ACC target, acceleration), `232|8` and `248|7` lateral ones (Spearman ≈ 0.4): the
  Continental order distance-long, distance-lat, velocity-long, velocity-lat
  ([`continental_field_map.json`](../data/analysis/summaries/continental_field_map.json)). `264|8` likely continues
  the same alternation for lateral acceleration (`256|8` behaves differently: it grows from zero after a track's birth, see above) and `200|7` is the orientation term
  ([`slot_camera_association.json`](../data/analysis/summaries/slot_camera_association.json)).
- **`240|7` as a speed standard deviation** (`NativeObject.vel_unc_code`): RMS of native vRel minus the ACC target's
  speed is 0.04-0.05 m/s per count at codes 15-35 (700-segment corpus and fresh drives), and σ = 0.045 × code
  gives the right size for the share of far-range excursions on some sets (5.3 % observed against 6.5 % predicted on the corpus, 7.7 % against 5.5 % on fresh drives; 2.4 × too high on the owner's latest drives, [`camera_assoc_sigma.json`](../data/analysis/summaries/camera_assoc_sigma.json);
  [07](07_velocity_excursions.md#far-range-excursions-match-the-reported-velocity-error-scale),
  [`acc_unit_recompute.json`](../data/analysis/summaries/acc_unit_recompute.json), claim 5). The research `fused` filter uses it this way
  (`speed_sigma_per_code = 0.045`).
- **`240|7` follows range much more than target or geometry:** range alone explains 91 % of the log-code variance on routes held out of the fit, no other field adds more than one point on its own, and all together reach 95 %. A large vehicle reads 0.98 of a car at equal range on both held-out sets (0.977 [0.959, 1.019] on the second car; 0.984 [0.814, 1.032] on the owner's drives, too wide to decide). It is not flat with azimuth: 1.09-1.20 at azimuth ≥ 9° against within 2°. Inside one radar it also reads 4.1 counts [3.5, 4.8] higher at night, and `224|7` 2.5 lower, on 92 fleet cars seen in both; excursion onsets do not follow (rate ratio 1.07 [0.92, 1.24]). So its rise with range is not evidence of a signal-strength effect ([`camera_assoc_sigma.json`](../data/analysis/summaries/camera_assoc_sigma.json)).
- **σ- or variance-like (○):** against the ACC target, with each track's slow bias removed, the error spread pooled over
  all ranges grows linearly with `224|7` (log-log slope 1.01; `232|8` 0.79), but within a fixed range band (beyond 15 m)
  it grows about as √code on both cars (0.51 / 0.59 on fresh drives), because code and error both grow with range
  ([`decode_round3.json`](../data/analysis/summaries/decode_round3.json)). Allowing each 5 m range band its own error floor,
  a σ code fits better than a variance code for `240|7`, `248|7` and `232|8` on both cars: the √-like slope is what a σ code
  looks like on top of a floor. `224|7` stays open. The reference is the ACC target, which is not independent
  ([`bus1_transport.json`](../data/analysis/summaries/bus1_transport.json), block `uncertainty_form`).
- **Units against the ACC target** (65 k mature object / ACC pairs on 483 segments; fit sd² = floor² + (k · code)²;
  [summary](../data/analysis/summaries/uncertainty_code_units.json)): `240|7` 0.043 m/s per count, `232|8` 0.10 m (0.10-0.12 m in every
  range band), `224|7` 0.23 m (0.24 below 40 m; beyond, a 4-8 m error floor dominates), `248|7` 0.37 m/s in this joint fit, which overstates it: per-code spreads against stationary objects (about 0.03) and on moving leads (about 0.09) are in the table. Relative units: the
  reference is the radar's own estimate.
- **Axis check from the codes' own jitter:** each code grows with the record-to-record jitter of its own quantity (`232|8` yRel, `248|7` and
  `264|8` lateral speed, `240|7` speed below 25 m; `256|8` also rises with the `84|10` jitter, but that is confounded with track age). For `232|8` and `240|7` the
  jitter is about a fifth of the ACC-referenced error per count, so these codes describe slowly varying tracker error.
- **`240|7` grades the width of the error:** it separates excursion records below 40 m (AUC 0.95, 72 excursions,
  [`continental_field_map.json`](../data/analysis/summaries/continental_field_map.json)) with an AUC of 0.53-0.59 beyond 40 m, where 107 of the 179 excursions happen. Its size follows the error
  width ([07](07_velocity_excursions.md#far-range-excursions-match-the-reported-velocity-error-scale)), so it serves as a per-reading weight in the `fused` filter.
- **Optical check:** against the camera reference (40-80 m) the disagreement grows at 0.049 m/s per count (R² 0.81
  over code deciles), which includes the camera's own error
  ([summary](../data/analysis/summaries/video_truth.json)).

**Reference scope.** The units above measure the disagreement between two estimates of the same target:
`Var(eNative − eACC) = Var(eNative) + Var(eACC) − 2 Cov(eNative, eACC)`. An error both estimates share cancels in it; a
reference with its own known error, such as a second car that logs its speed, gives the physical error per count
([10](10_research_directions.md#for-a-better-ride)). In the `fused` filter the codes set an empirical weight per reading, which the
replays justify ([12](12_kalman_filter.md#what-each-part-is-worth)).

**`168|10`** is 1023 or 0 (768 and 832 on 0.4 % of rows). A track keeps one pattern for life: on in k of every 5 cycles, with the
phase tied to its age (the value equals the one 5 cycles earlier on 97.9 % of rows of mixed tracks). Tracks at
more than 70 m at age 10 are on in 98 % of cycles, those at 40-70 m in 86 % and those inside 40 m in 34-46 %, so the
field likely records how the track was first detected (the far scan)
([`slot_camera_association.json`](../data/analysis/summaries/slot_camera_association.json)).

A saturated velocity (`64|10` = 1023, about +77 m/s over ground) comes with `240|7` = 127 on all 35 bundled rows. It appears in
runs of 1-6 records on mature tracks at 34–97 m (9 events, 33 rows in the 700-segment corpus) and can decay over a few records (bundled drive B: 1023, 1016, 1004, 992, 981). The `raw`
config withholds it; in the `fused` filter the robust update absorbs it
([12](12_kalman_filter.md#what-runs-before-and-around-the-filter)); the installable `acc` profile reads only the radar's ACC target.

![saturated velocity](img/shots/night_dying_track_excursion.jpg)

*Night, drive B: track #2 (a car about 61 m ahead, 7-9 m to the left) jumps to +61 m/s relative
(code 1023, about 77 m/s over ground) and walks out to about 72 m within 0.6 s while the code decays to 981 (+55 m/s relative).*

## Raw and constant bits

- **Bit 182: laterally moving pedestrian (◐).** Set on a few percent of pedestrian tracks, mostly pedestrian class (86-100 % on the owner and second car), never camera-associated, and held from record to record. With the car stopped, pedestrian rows that carry it have a clear lateral speed (`74|10` more than 5 codes from zero) on 77-80 % against 10-20 % without it, and sit farther to the side (median 8.2-8.7 m vs 3.4-5.2 m). On fleet logs it is less pedestrian-specific (55 %). The exact threshold is open ([summary](../data/analysis/summaries/slot_bit182_lateral_pedestrian.json)).
- **Bit 106: predicted outside the field of view (◐).** Set only on predicted rows (`107|1`). Measured rows stay within about ±33° of azimuth near the car, narrowing to ±22-26° beyond 40 m. Predicted rows carry bit 106 on 6-10 % inside that edge and on 75-100 % just beyond it, on the owner car, the second car and fleet cars. Such a row's position is pure extrapolation ([summary](../data/analysis/summaries/slot_bit106_outside_fov.json)).
- **Bits `13|3` (`byte 1 >> 5`, ● structure / value 7 across 3 models / 5 firmwares, ◐ roles):** takes only `{1, 2, 3, 4, 7}` across > 3.1 M rows on RAV4 `01100`/`03100`, Yaris `0D05300` and C-HR `FF410300`/`0500` (`0, 5, 6` never occur): `1` normal forward / stationary, `3` oncoming (bit 14), `7` = 100 % age-1 template, `2` rare near-side oncoming / crossing-left, `4` rare live non-age-1 crossing-right (`n = 184` + `89` cross-platform, median x 13.8 m, heading 0; [`object_680_class_motion.json`](../data/analysis/summaries/object_680_class_motion.json)). Bits 63 and 239 are the most significant bits of length `56|8` and lateral σ `232|8`.
- **Constant in the captured data:** 31, `94|2`, 108, `123|5`, 135, `143|5`, `160|3`, `166|2`, `178|3`, `192|8`, 207,
  `214|2`, `222|2`, 231, 247, 255, `277|11` (zero on all but a handful of rows).

The full per-bit statistics of the original survey are in
[`data/reference/slot_bit_map.json`](../data/reference/slot_bit_map.json); the Cabana DBC
([`dbc/ars510_objects_vbus.dbc`](../dbc/ars510_objects_vbus.dbc)) carries these readings as signal comments.
