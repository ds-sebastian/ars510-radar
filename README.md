# ARS510 radar for openpilot

> **The pull requests already exist.** To get the `acc` parser into openpilot or a fork, there is nothing new to
> write: the fork's maintainers need to review and merge the pull request below. Comment there with a test report
> (car, firmware, drive) rather than asking for a new port. Follow each link for its live status.
>
> | where | pull request | state |
> |---|---|---|
> | openpilot (opendbc) | [commaai/opendbc#3860](https://github.com/commaai/opendbc/pull/3860) | open, mergeable, CI green; no maintainer review yet · [counter matching and wrap limit](docs/17_upstream.md#matching-acc-frames) |
> | StarPilot | [#329](https://github.com/StarPilotHQ/StarPilot/pull/329), [#354](https://github.com/StarPilotHQ/StarPilot/pull/354) | **in StarPilot `stable`**: `acc` on the RAV4 2022 / 2023, C-HR and Yaris, also with alpha long and no CAN filter, with the PCS alarm and fault flag; 7.1.2 adds the review fixes from #3860 ([#374](https://github.com/StarPilotHQ/StarPilot/pull/374): track IDs, PCS alarm expiry) and counter matching with a 100 ms limit on the receive-time spread |
> | sunnypilot | [sunnypilot/opendbc#563](https://github.com/sunnypilot/opendbc/pull/563) | open, mergeable, waiting for review (Linux CI green; the two macOS jobs were cancelled, not failed) |
> | FrogPilot | [FrogAi/FrogPilot#324](https://github.com/FrogAi/FrogPilot/pull/324) | open, mergeable on FrogPilot's latest `MAKE-PRS-HERE`, waiting for review |
> | any fork, today | [`openpilot/install.py`](openpilot/README.md) | installs `acc` on openpilot, sunnypilot, StarPilot and CarrotPilot without waiting for a merge |
>
> These ports share the same output model, with the ACC target as one radar point and
> `radarUnavailableTemporary` while the radar's fault flag is held, on the RAV4 2022-25, C-HR and Yaris (the fork PRs and installer also forward the radar's bus-1 PCS alarm as `stockFcw`, kept out of #3860 for a separate follow-up PR). **Left out on
> purpose: the lateral-distance unwrap** (a target more than 21 m to the left reads 41 m too far right; in replay it changed
> no planner output, [17](docs/17_upstream.md#towards-an-upstream-comma-interface)); the installer's `acc` file has it.

> **Frame matching.** #3860 matches the three ACC frames by rolling counter. The installer checks which addresses arrived.
> Both have [limits under frame loss](docs/17_upstream.md#matching-acc-frames).
>
> **Status of `acc`.** The confirmed fields (●) include the radar’s ACC
> target (distance, lateral position, closing speed, target ID, cycle clock) and its PCS alarm. The radar’s fault flag is
> likely (◐). It is the one installable profile here.
> What is still open is research it does not depend on: the raw object list's far-range speed excursions
> ([07](docs/07_velocity_excursions.md)) and a physical speed reference for moving targets, plus road miles on the C-HR
> and Yaris.

openpilot drives the radar-ACC Toyotas, the **RAV4 2022-25, C-HR 2021-22 and Yaris** ([supported cars](#supported-cars)),
on camera alone, because their front radar, a **Continental ARS510**, speaks its own segmented object-list format, so
stock openpilot takes its leads from the camera. This repo decodes that radar and plugs it into openpilot and its forks, so radard gets radar leads with
measured distance and speed. It contains the decoder, an installer, the evidence behind every decoded field, and
replay comparisons against vision only. In replay `acc` brakes unnecessarily less than vision only in both chill and
experimental mode, and misses less braking in both ([what to expect](#what-to-expect-on-the-road)).

![decoded objects on the highway](docs/img/shots/highway_busy.jpg)

*Decoded radar objects projected onto the road camera: each box is one object at its decoded distance and lateral
position, with track ID, distance, lateral offset and relative speed.*

## Supported cars

Every radar-ACC Toyota in openpilot carries the ARS510: each radar firmware these platforms list sends the same radar
bus, and the integration selects the parser by the car model ([01](docs/01_radar_bus.md#radar-firmware)).

| car | openpilot platform | radar firmware (0x750 / 0x0f) | status |
|---|---|---|---|
| Toyota RAV4 / RAV4 Hybrid 2022 | `TOYOTA_RAV4_TSS2_2022` | `8821F0R01100`, `8821F0R03100` | ● the decode, replays and road drives (owner's car) |
| Toyota RAV4 / RAV4 Hybrid 2023-25 | `TOYOTA_RAV4_TSS2_2023` | `8821F0R03100` | ● replays and road drives (a second driver's 2025 Hybrid); 715 verified raw-rlog segments, 13 filtered PCS alarms (11 from deliberate approaches), 6 sonar ICS/PKSB auto-brakes (`B0`–`B7`, 52 segs), and held-out replays (`H1`–`H4`, 348 segs / 5.58 moving h, 0.00 / 0.00 s vs oracle in chill and experimental; live-patched `F0`–`F6`, 58 segs / 0.64 moving h) on a third driver's 2025 ICE (#273, #275) |
| Toyota C-HR 2021, C-HR Hybrid 2021-22 | `TOYOTA_CHR_TSS2` | `8821FF410200` to `8821FF410500` | ◐ same radar frames on comma's test routes; **testers wanted** |
| Toyota Yaris 2020, 2023 (non-US) | `TOYOTA_YARIS` | `8821F0D04100`, `8821F0D05300` | ◐ same radar frames on comma's test routes; road-verified on a 2020 EU Yaris Hybrid (`8821F0D04100`, stock ACC, #248); **testers wanted** (openpilot longitudinal) |

The C-HR row (and the Yaris openpilot-longitudinal case) still rest on a minute of each car's test route, mostly parked or on an empty road
([`chr_yaris_radar.json`](data/analysis/summaries/chr_yaris_radar.json)): a drive report from either car is the
most useful test right now.

## Try it (testers)

You need one of the [supported cars](#supported-cars) and a comma device running openpilot or a fork with openpilot's
`opendbc_repo` layout (sunnypilot, StarPilot, CarrotPilot, ...).

```bash
cd /data && git clone https://github.com/ds-sebastian/ars510-radar
python /data/ars510-radar/openpilot/install.py /data/openpilot     # installs the `acc` profile
sudo reboot                                                          # required: the manager pre-imports the car code
```

1. **Check it took:** `python /data/ars510-radar/openpilot/install.py /data/openpilot --check` should report the hook as
   present and `profile: acc`. On the next drive, leads should be radar-backed (`radarUnavailable` false).
2. **Drive normally.** Press the bookmark (flag) button whenever braking feels wrong, a lead looks stuck, or the car
   brakes late.
3. **Tell us how it went** in a [drive report](https://github.com/ds-sebastian/ars510-radar/issues/new?template=drive_report.yml):
   fork and version, the `--check` output, and the time and description of each flagged moment. Keep route
   IDs, dongle IDs, VINs, GPS and identifying video private; say in the report if you can share logs privately.
4. **Undo at any time:** `install.py /data/openpilot --uninstall` (then reboot) restores the fork exactly. Updating
   the fork resets `/data/openpilot`, so run the installer again after an update.

More on installing, the self-check and troubleshooting: [`openpilot/README.md`](openpilot/README.md).
For the routes and controlled captures that help most, see [16: Routes and tests](docs/16_routes_and_tests.md).
The [test priorities](docs/16_routes_and_tests.md#priorities) are ordered by the two current goals: for `acc`,
engaged drives with the profile installed, then stock-ACC drives through cut-ins, then two-car motion
references; for AEB, openpilot longitudinal drives with the radar disabled and both buses logged, then facility tests, then
any natural PCS event with both buses.

## What to expect on the road

From replaying recorded drives through openpilot's unchanged radard and planner, judged against what the driver did and
against a hindsight lead ([11](docs/11_profiles_compared.md)). `acc`, the profile, against vision only (stock openpilot
on this car) as the baseline, with two variants that are not installable for comparison: `acc_summaries` (`acc` plus
the radar's summary cars) and `fused`, the object-list filter (research):

| replay result | vision only | `acc` | `acc_summaries` (not installable) | `fused` (not installable) |
|---|---|---|---|---|
| radar lead share of lead time, 20 held-out routes | 0 % | 84.8 % | 85.9 % | 83.1 % |
| first braking request vs vision, mean (95 % CI) | — | −0.04 s (−0.09 … +0.00) | −0.04 s (−0.09 … +0.00) | −0.01 s (−0.06 … +0.03) |
| brake presses already answered with ≤ −1 m/s² (167) | 40.1 % | 44.9 % | 44.9 % | 44.9 % |
| braking only the radar asked for, per hour | 0 | 0 | 0 | 0 |
| unnecessary braking against the hindsight lead, 140 routes (33.15 moving h) | 217.0 s | 36.1 s | 36.0 s | 54.8 s |
| missed braking against the hindsight lead, 140 routes | 65.1 s | 34.2 s | 34.4 s | 30.2 s |
| lead flips between radar and vision, per hour, 140 routes | 0 | 301 | 324 | 325 |
| same 140 routes, all forced to chill: unnecessary / missed braking | 288.7 s / 70.0 s | 54.7 s / 34.3 s | not replayed | not replayed |
| same 140 routes, all forced to experimental: unnecessary / missed braking | 48.1 s / 55.5 s | 10.6 s / 31.4 s | not replayed | not replayed |
| 26 owner routes held out from every replay (2.56 moving h): unnecessary / missed braking | 40.1 s / 9.9 s | 7.7 s / 5.3 s | 7.7 s / 5.5 s | 11.4 s / 3.6 s |

![acc against vision only, with the acc_summaries variant (not installable)](docs/img/analysis/upstream_vs_vision.png)

*In the figure `acc (default)` is `acc`, the one profile; `acc_summaries` is a variant that is not installable.*

![acc against vision only, chill and experimental mode](docs/img/analysis/upstream_vs_vision_modes.png)

*The same 140 routes replayed once with every drive forced to chill and once forced to experimental mode; the hindsight
lead is replayed in the same mode.*

- **Chill and experimental mode.** The table replays each drive in the mode it was recorded in. Forced to one mode,
  `acc` cuts vision only's unnecessary braking from 288.7 to 54.7 s in chill and from 48.1 to 10.6 s in experimental mode,
  where the driving model's own request decides about 40 % of moving time for both
  ([17](docs/17_upstream.md#against-vision-only-what-the-pr-adds-over-today)).
- **The hindsight lead favours the radar** (it is built mostly from the ACC target). Where it agrees with a camera-only
  hindsight lead, vision only still brakes unnecessarily 3.22 s per moving hour against `acc`'s 0.67 (−2.55, 95 % CI
  −4.40 … −1.09); against the camera-only lead alone they tie. The gain is largest on the second car and the 27
  replay drives and smallest on the owner's road set ([17](docs/17_upstream.md#against-vision-only-what-the-pr-adds-over-today)).
- **The radar's measured distance reaches radard** for about 85 % of the time a lead exists. `acc` publishes only the
  car the radar's own ACC follows; other cars come from the camera.
- **`acc` brakes less unnecessarily than the object-list filter.** Over every set held out of tuning (90 routes, 18.16 moving h)
  `acc` has 0.96 s less unnecessary braking per moving hour than `fused` (95 % CI 0.27 … 1.86) and 6 hard episodes against 4
  (the difference includes zero); over every drive (152 routes, 35.08 moving h) it flips between a radar and a vision lead less often
  (−21 per hour, 95 % CI −32 … −10; held-out drives alone −14, −29 … +3) and publishes a
  newly seen stationary vehicle at once, where `fused` waits 3.6 s ([11](docs/11_profiles_compared.md#why-acc-is-the-profile)).
  `fused` lets object-list speed excursions through (below), so it is not installable.
  `acc` has a small road record (the owner's nine drives, 1.6 engaged hours, and a second driver's 26 drives, 0.9 engaged
  hours) ([08](docs/08_openpilot_integration.md#on-the-road)).
- **The `acc_summaries` variant (not installable) adds up to two other moving cars from the radar's summaries** within
  40 m to `acc`, in 99 code lines. Over every drive replayed with both (140 routes, 33.15 moving h) it brakes like `acc` (the same hard episodes, unnecessary and missed braking within 0.01 s
  per hour, mild episodes +0.12 per hour), and it flips more (+23 per hour, 95 % CI +17 … +31); on the 276 close cut-ins of the 23-hour design set it becomes radar-backed 0.09 s earlier. A 60 m limit
  braked slightly more than `acc` on held-out drives; 40 m removes that ([11](docs/11_profiles_compared.md#acc_summaries-acc-plus-the-summary-cars)). The
  summary cars add lead flips without braking better, so `acc` is the profile; about 54 engaged road minutes were driven with `acc_summaries`
  ([08](docs/08_openpilot_integration.md#on-the-road)).
- **On some real slowdowns the radar sees the closing first** (curves, far leads); on others vision does.
- **A far car closing fast** reaches the planner through the camera until the radar's ACC picks it, about 1 s later
  than the object list first sees it ([12](docs/12_kalman_filter.md#far-cars-beyond-60-m)).
- **Second car.** Replayed on a second car held out of all tuning (6.19 moving h) `acc` and the variants `acc_summaries` and `fused` (not installable) start braking within 0.05 s of
  vision's onset with far less unnecessary braking (vision 56.5 s; `acc` 9.9 s, `acc_summaries` 10.2 s, `fused` 15.5 s;
  [11](docs/11_profiles_compared.md#head-to-head)), and the radar's speed noise matches the owner's unit
  ([06](docs/06_accuracy.md#velocity)). On its 38 latest drives (6.26 moving h) `acc` and `acc_summaries` (not installable) cut vision's
  70.3 s of unnecessary braking to 4.0 / 4.9 s with every radar-only episode a real closing; `fused` reached 16.8 s,
  including one −3.31 m/s² request for a list track at 54 m whose closing speed read 23.7 m/s at a constant range
  ([`second_car_batch3.json`](data/analysis/summaries/second_car_batch3.json)).
- **Third car (held out, highway-heavy).** Replayed on 4 held-out routes (`H1`–`H4`, 348 segments, 5.58 moving h,
  92 % ≥ 20 m/s; [`third_car_heldout_replay.json`](data/analysis/summaries/third_car_heldout_replay.json)) through
  unmodified `openpilot 10b9e73` `RadarD` + `LongitudinalPlanner`, `acc` kept leads 92.5 % radar-backed (96.3 % within
  80 m) at 55.5 flips/h (`fused` 90.8 % / 94.8 %, 59.8 flips/h) and cut unnecessary / missed braking to 0.00 / 0.00 s
  against both `ORACLE` and `AGREE` in `chill` (`vision only` 12.90 / 3.40 s vs `ORACLE`, 8.35 / 2.85 s vs `AGREE`) and
  `experimental` (`vision only` 2.45 / 2.85 s vs `ORACLE`, 0.80 / 2.35 s vs `AGREE`), with 0 unconfirmed hard brakes
  and 0 driver-on-gas episodes. On the follow-up live-patched held-out batch (`F0`–`F6`, 58 segments, 0.64 moving h;
  [`third_car_f0_f6_replay.json`](data/analysis/summaries/third_car_f0_f6_replay.json)), `acc` recorded 0.93 / 0.00 s/h
  vs `ORACLE` and 0.85 / 0.00 vs `AGREE` in `chill` (`vision only` 11.98 / 0.00 and 7.16 / 0.00), 0.00 / 0.00 s/h vs
  both in `experimental`, 0 unconfirmed hard brakes, and 0 replay ticks differing across `F6`'s 5 wrapped `0x237` cycles.
- **On the road** `acc` matched its replays on both cars: radard's radar lead was the ACC target, and the hard
  request followed a real slowing lead ([08](docs/08_openpilot_integration.md#on-the-road)).

## `acc`, the summary cars and the object-list filter

The radar sends its raw object list with a speed-error code per object (`240|7`, ◐) and also its own, smoother tracker
output for the car its ACC function follows (the ACC target) and short summaries of its two nearest moving tracks. The
`acc` profile uses only the ACC target. Two variants are compared with it and not installable: `acc_summaries` adds the
summary cars, and `fused`, the object-list filter in `ars510/`, is research code.

| | `acc` (the profile) | `acc_summaries` (not installable) | `fused` (not installable) |
|---|---|---|---|
| publishes | the ACC target as one point | the ACC target + up to two summary cars within 40 m | every radar car, one Kalman speed filter per track |
| speed source | the radar's own tracker | ACC target; summary cars: Kalman filter on their range over the radar's clock | object list (σ = 0.045 m/s × `240\|7`) and ACC target (σ = 0.13 m/s) weighted by uncertainty |
| range of the followed car | ACC distance, 0.025 m per code | ACC distance (summary cars: 1/16 m) | ACC distance (other tracks: object-list range) |
| gates | the radar's target-present flags | target-present flags, 40 m limit, ACC car skipped within 1 m / 0.5 m | path gate beyond 15 m, 60 cycles of age, speed std ≤ 0.75 m/s, far rule beyond 60 m |
| code | 45 code lines reading 7 signals of the DBC | 99 code lines, no DBC | `FUSED_CONFIG` in `ars510/` |
| strength / limit | smallest and closest to Toyota's own ACC; speed and range come from the ACC target alone; opendbc-compatible | the nearest other cars as radar points while staying small | every radar car; damps most object-list speed excursions, but some still reach the planner |

The object-list filter runs as:

```text
predict  v⁻ = v,  P⁻ = P + (1.5 m/s² · Δt)²
update   K = P⁻ / (P⁻ + σ²),  v = v⁻ + K · clamp(z − v⁻, ±3√(P⁻ + σ²)),  P = (1 − K) P⁻
σ:       object list 0.045 m/s × 240|7 (× 1.8 for young tracks, tapering to × 1 by age 100) · ACC target 0.13 m/s
```

![the Kalman filter on one track](docs/img/analysis/kalman_trace.png)

*During an object-list excursion the object list (grey) dives to −6 m/s; each of its readings moves the estimate by
about 2 %, each ACC target reading by about half, so the estimate (green) stays with the radar's tracker. radard then
runs its usual filter on top.* The object list's speed sometimes drifts into a false closing at range for about a second (90 % under 5 s) while the
radar's own ACC distance and the camera hold steady ([07](docs/07_velocity_excursions.md)); `acc` takes its speed from
the ACC target, `fused` from the filter, which still passes some excursions (on the second car's latest drives a
false 23.7 m/s closing at 54 m became a −3.31 m/s² request). The followed car is published at the radar's ACC distance, which agrees with the
vision lead and has a per-frame scatter of 0.002-0.035 m against 0.1-2.8 m for the object-list range. Model, constants,
matching and variants tested: [docs/12](docs/12_kalman_filter.md); the profiles and the filter on the same drives:
[docs/11](docs/11_profiles_compared.md).

## Profile

| profile | install | what it does | use it for |
|---|---|---|---|
| **`acc`** | `install.py /data/openpilot` | the radar's ACC target as one point ([`upstream/ars510_acc_target.py`](upstream/ars510_acc_target.py), 45 code lines and a [DBC](upstream/toyota_tss2_ars510.dbc); the car Toyota's own ACC follows); every other car from the camera; the upstream proposal | everyday driving ([docs/11](docs/11_profiles_compared.md#why-acc-is-the-profile)) |

`acc` is the only profile. The installer accepts other profile names and installs `acc` with a note, also when it finds
one installed. These are not installable: `acc_summaries` (`acc` plus the summary cars), which brakes like `acc` and flips
between radar and vision leads more often ([11](docs/11_profiles_compared.md#acc_summaries-acc-plus-the-summary-cars)),
and the object-list profiles (`fused`, its single-file form `openpilot`, `raw`, `shared_speed`, `shared_range`, and
older names such as `anchor` / `steady`), while the object list's speed excursions reach the planner
([07](docs/07_velocity_excursions.md)). The `ars510/` package keeps the object-list decode and the `fused` filter for
decoding logs, Cabana and replay research ([docs/12](docs/12_kalman_filter.md)). `acc` and the variants against vision
only, pros and cons, assumptions and a comparison with openpilot's other radar interfaces: [docs/11](docs/11_profiles_compared.md) and
[docs/17](docs/17_upstream.md#compared-with-the-other-radar-interfaces-in-openpilot).

## Status

| | state |
|---|---|
| **Object list** (0x80): transport, CRC, 20 slots, track IDs | ● decoded |
| **Distance, lateral position, speed over ground** | ● field layout, range scale, lateral sign and scale, speed over ground; ◐ range zero and speed scale ([06](docs/06_accuracy.md)) |
| **Object attributes**: lane assignment, class and its confidence, size, heading, lateral speed and acceleration, existence, uncertainties, camera association | ◐ decoded; some physical names and scales ○ ([03](docs/03_slot_fields.md)) |
| **Radar's ACC target** (0x235 / 0x237 / 0x239 / 0x23B, 50 Hz) | ● mapped bit for bit: closing speed 0.125 m/s, relative acceleration 0.125 m/s² and distance 0.025 m per code, class, cycle timestamp, check bytes (CRC-8 0x1D over the serialized signals); ◐ lateral 0.01 m per code, lateral speed and acceleration, in-path state, width; ◐ sent by the radar itself; ◐ the radar's own tracker, not derived from the object list; ◐ the followed car lies inside a corridor of about ±2.5 m around the radar's own path on 88-97 % of acquisitions ([05](docs/05_acc_target_and_support.md)) |
| **Target summaries** (0x190-0x194) | ● 0x192 / 0x194 = position of one internal track in the object list's encoding (range ●, lateral unit ●), ◐ on the ACC car (70-74 % of moving ACC-target cycles) the ACC target's state rounded down to 1/16 m; ◐ slots that are not the ACC target are up to two further tracker-quality moving cars (no speed field, slope speed 0.16-0.19 m/s) ranked by longitudinal range (the nearer in slot 0 in 99.9 % of cycles; a displayed car keeps its place, entry is decided tracker-side); ● 0x190 counts them; ◐ 0x191 / 0x193 carry the class template (car / truck size) ([05](docs/05_acc_target_and_support.md)) |
| **Car-bus target report** (0x366, 5 Hz) | ◐ the ACC target while one exists, plus other states: relative speed 0.5 km/h, distance ≈ 0.8 m, lateral 0.34 m per code, the target number; ● a PCS alarm bit (9 alarms on 8 cars) ([13](docs/13_car_bus_messages.md), [15](docs/15_aeb_pcs.md)) |
| **Dash follow-up dots** (camera 0x412 `LKAS_HUD`, car bus) | not radar; moved to [toyota-openpilot-research](https://github.com/ds-sebastian/toyota-openpilot-research/blob/main/docs/dash/lta_display.md) |
| **Single-object stream** (0x680, 2 Hz) | ● range at 1/32 m; ● the same car as the ACC target whenever its ID is 0 (◐ that this is the tracker's track number 0), otherwise mostly stationary roadside objects: lateral position and speed, ● 3-bit tracker class (exact 0x239 `CLASS`) and 3-bit motion state (● structure, ◐ meanings) ([05](docs/05_acc_target_and_support.md)) |
| **Event pair** (0x195 / 0x196) | ● raw payloads; ● 0x195 object range 0.05 m while active; ◐ its speed, acceleration, ego travel to collision and path curvature; ◐ 0x196 required deceleration and (bytes 4-7, owner car) lateral gaps to an ego-corridor's edges; ◐ a short-time-to-collision state ([05](docs/05_acc_target_and_support.md#0x195--0x196-event-pair)) |
| **Metadata cells** (0x85) | ◐ ten lane / road-boundary curves; remaining cell fields raw ([04](docs/04_metadata_record_0x85.md)) |
| **openpilot integration** | ● `acc`, the one profile: installable on openpilot, sunnypilot, StarPilot and CarrotPilot; replayed end to end; driven by the owner on FrogPilot, StarPilot and sunnypilot; upstream as [commaai/opendbc#3860](https://github.com/commaai/opendbc/pull/3860) ([08](docs/08_openpilot_integration.md)) |

● confirmed · ◐ likely · ○ candidate

## Scope and limits

- **One owner's car.** The decode and the 27-drive replays come from one RAV4 2022 with radar firmware `8821F0R03100`; a second
  driver's 2025 RAV4 Hybrid with the same firmware reported similar road numbers ([08](docs/08_openpilot_integration.md#on-the-road)).
  Firmware `8821F0R01100`, the other RAV4 radar in openpilot's fingerprints, sends the same messages: on opendbc's two
  2022 RAV4 test routes (Hybrid and ICE) it carries the full ARS510 bus, and the `acc` parser and the object-list decoder decode it
  ([01](docs/01_radar_bus.md#radar-firmware)). The integration therefore selects the parser by the car model.
  The C-HR and Yaris radars send the same frames on opendbc's test routes; the integration enables them for testing,
  but no drive in traffic has been checked yet ([01](docs/01_radar_bus.md#c-hr-and-yaris)).
- **Far range.** The object list's speed sometimes reads a far car closing several m/s faster than it is, for about a second (90 % under 5 s)
  ([07](docs/07_velocity_excursions.md)), which is why no object-list profile is installable. The ACC target is present
  for 99 % of radar-lead time at 15-80 m and 66 % beyond 80 m ([08](docs/08_openpilot_integration.md#on-the-road)); the
  camera supplies the other far cars.
- **Range and speed.** The object list's range rate and its speed differ by 10-20 %
  ([12](docs/12_kalman_filter.md#what-runs-before-and-around-the-filter)). At 50-100 m the object-list
  range reads 5-8 % short of the radar's own ACC distance, which `acc` publishes for the followed car;
  against wheel odometry on stopped cars at 60-80 m the ACC distance follows it within about 0.2 m ([06](docs/06_accuracy.md#distance)).
- **openpilot longitudinal, checked on one firmware.** openpilot's radar-disable request silences the radar's
  car-bus messages; the object list, ACC target and summaries on bus 1 keep arriving at full rate (an unfiltered
  `8821F0R03100` car through 26 min of alpha long, [01](docs/01_radar_bus.md#openpilots-radar-disable)).
- **AEB under openpilot longitudinal** relies on a [radar CAN filter](https://github.com/ds-sebastian/toyota-openpilot-research/blob/main/docs/radar-can-filter/guide.md): the radar disable takes the car's AEB with it, and
  stock ACC keeps AEB; on 2,420 filtered segments the radar's PCS frames reach the car (no PCS event recorded there). A relay of the radar's own decision and the one recording it needs are in
  [15](docs/15_aeb_pcs.md#aeb-on-an-unfiltered-radar-line).
- **Community integration.** It installs on top of openpilot; `acc` is open upstream as
  [commaai/opendbc#3860](https://github.com/commaai/opendbc/pull/3860) (ready for review; [17](docs/17_upstream.md#towards-an-upstream-comma-interface)).

## How it fits into openpilot

```mermaid
flowchart LR
    CAN["CAN: bus 1 radar<br/>+ bus 0 wheel speed, yaw rate"] --> card --> RI["Toyota RadarInterface"]
    RI -- "radar-ACC Toyota<br/>(car model)" --> A["Ars510RadarInterface<br/>acc: ACC target frames"]
    A -- "RadarPoints: 16.6 Hz" --> radard["radard (unchanged)"] --> planner["planner (unchanged)"]
```

The installer adds the decoder package and appends one hook block to the end of Toyota's `interface.py`. The rest of
the fork (card, radard, the planner) runs as shipped.

## Decode in Python

```bash
pip install -e .[dev]    # the decoder itself is pure standard-library Python
pytest
python tools/decode_log.py data/sample/highway_following_30s.csv.gz -o points.csv
```

The decoder also runs the object list and its research filter on a PC (not installable in openpilot):

```python
from ars510 import FUSED_CONFIG, Ars510NativeRadarInterface

radar = Ars510NativeRadarInterface(FUSED_CONFIG)
for t, bus, addr, data in can_frames:            # all buses: bus 1 = radar (incl. 0x235 ACC target), bus 0 = car (0xB4 speed, 0x24 yaw rate)
    out = radar.update_frame(t, bus, addr, data)
    if out:                                       # one per radar cycle (60 ms)
        for p in out["radarData"]["points"]:
            print(p["trackId"], p["dRel"], p["yRel"], p["vRel"])
```

## The core decode

The object list arrives on **bus 1, 0x80** as a 742-byte record split over 106 CAN frames: a header, 20 slots of 36
bytes and a CRC32. Each slot is one little-endian bit field:

| field | bits | decode |
|---|---|---|
| dRel (forward) | `32\|12` | `(code − 160) / 16` m |
| yRel (left +) | `44\|12` | `(code − 2048) × 0.015` m |
| speed over ground | `64\|10` | `(code − 510.5) × 0.15` m/s; vRel = this − ego speed |
| age | `24\|7` | radar cycles; a restart is a new track |
| speed uncertainty | `240\|7` | about 0.043-0.045 m/s per count against the radar's ACC target |
| lane weights (right / left / ego) | `148\|4`, `152\|4`, `156\|4` | 0-15, summing to 15 or 16 |
| class | `163\|3` | 1 new, 2 car, 3 large vehicle, 4 pedestrian, 5 cyclist / person (○), 6 two-wheeler |

Scales and zero points are nominal ([06](docs/06_accuracy.md#encoding-constants-and-motion-geometry)). The object-list
interface decodes ground speed at the DBC's 0.15 m/s per code and subtracts Toyota's 0xB4 ego speed scaled to carState vEgo (0xB4 reads
1.35 % low). Every field:
[docs/03](docs/03_slot_fields.md).

## Documentation

New here? [00 Start here](docs/00_start_here.md) walks from CAN frames to openpilot's planner in pictures, with the key
numbers and a glossary.

| doc | contents |
|---|---|
| [00 Start here](docs/00_start_here.md) | the parser in pictures: nine steps, the numbers that matter, how to read the evidence, glossary |
| [01 Radar bus](docs/01_radar_bus.md) | every message on the radar bus, power-up timeline |
| [02 Object list](docs/02_object_list.md) | 0x80 transport, header, track IDs, an object's life, which objects the radar lists |
| [03 Slot fields](docs/03_slot_fields.md) | every bit of an object: kinematics, lifecycle, lane assignment, class and size, uncertainty |
| [04 Metadata record](docs/04_metadata_record_0x85.md) | 0x85: pairing with 0x80, prefix flags, lane / road-boundary curve cells |
| [05 ACC target and support messages](docs/05_acc_target_and_support.md) | 0x235 / 0x237, target summaries, timing, readiness |
| [06 Accuracy](docs/06_accuracy.md) | distance, lateral, speed and identity against camera and odometry |
| [07 Velocity excursions](docs/07_velocity_excursions.md) | the far-range false-closing issue: what it looks like, how often, what the radar reports about it |
| [08 openpilot integration](docs/08_openpilot_integration.md) | how it hooks in, profiles, what radard does, replay and road results, on-car checks |
| [09 Tools and data](docs/09_tools_and_data.md) | decoding logs, Cabana, replaying drives through openpilot, the dataset, testing on your car |
| [10 Research directions](docs/10_research_directions.md) | open problems and the data that would answer each, ordered by how directly the answer improves the radar in openpilot |
| [11 Profiles compared](docs/11_profiles_compared.md) | `acc` against vision only and two variants that are not installable (`acc_summaries` and the object-list filter), why `acc` is the profile, driving pros and cons, assumptions |
| [12 Kalman speed filter](docs/12_kalman_filter.md) | the object-list filter (`fused`, research, not installable): model, gains, constants and their sources, what each part is worth, variants tested |
| [13 Car-bus messages](docs/13_car_bus_messages.md) | the radar's nine Toyota driving-support messages on bus 0 (ACC command, PCS / AEB, lead distance), CAN filter versus radar disable, what happens to AEB |
| [14 Forks](docs/14_forks.md) | what sunnypilot, FrogPilot and StarPilot do with the radar lead, and what that does with this radar (replays of their own radard and MPC lead code) |
| [15 AEB and PCS](docs/15_aeb_pcs.md) | the recorded stock PCS alarm, AEB on an unfiltered radar line, relaying the radar's decision, open questions, and the professional/passive recording specification |
| [16 Routes and tests](docs/16_routes_and_tests.md) | fourteen capture procedures and current requests: ordinary routes, diagnostics, measured references, selection/identity/class/lane tests and what to send back |
| [17 Upstream proposals](docs/17_upstream.md) | the `acc` opendbc proposal, the evidence for the ACC target alone, what review will ask, other radar interfaces |

## Repository layout

| path | contents |
|---|---|
| [`ars510/`](ars510) | pure-Python decoder: reassembly, CRC, slot decode, track IDs, the object-list interface with its research configurations (`FUSED_CONFIG`, `BASE_CONFIG`), support decoders used by the installed interface |
| [`openpilot/`](openpilot) | installer, the RadarInterface wrapper, the on-PC self-check, an optional radard patch |
| [`upstream/`](upstream) | the upstream proposal: `opendbc_ars510.patch` for opendbc master, with its DBC (`toyota_tss2_ars510.dbc`) and the ACC-target interface (`ars510_acc_target.py`) |
| [`dbc/`](dbc) | DBCs for inspecting the radar in Cabana (the decoder works from raw frames) |
| [`tools/`](tools) | log decoder, Cabana exporter, openpilot replay harness, figure and statistics scripts |
| [`data/`](data) | three CAN samples, an anonymised analysis dataset (3 drives, 88 min) and the summary JSONs behind every number in the docs |
| [`docs/`](docs) | the documentation above |
| [`tests/`](tests) | decoder, interface, profile and installer tests (`pytest`) |

## Where the evidence comes from

One owner's 2022 RAV4, logged with openpilot: three reference drives (A development, B city, C highway; 88 minutes)
with camera and odometry references; 399 one-minute segments from 24 drives for field statistics; 27 drives replayed
through openpilot against the driver (20 held-out routes with 4.6 h of driver-controlled speed, 4 further drives, 3
owner sunnypilot drives); 8 later drives held back for fresh checks; and closed-loop drives on FrogPilot,
StarPilot and sunnypilot. The repo carries anonymised drives (A/B/C, D1-D4, O#, U#, S#) and decoded values.

## Contributing

Drive reports, code, docs and research results are all welcome, through pull requests: see
[CONTRIBUTING.md](CONTRIBUTING.md) (and [AGENTS.md](AGENTS.md) for AI coding agents). Good first contributions: a drive
report from another car or radar firmware, a CAN excerpt of an interesting moment, or one of the open problems in
[docs/10](docs/10_research_directions.md).

## License

MIT (see [LICENSE](LICENSE)). The DBCs and docs are yours to reuse in opendbc or elsewhere.
