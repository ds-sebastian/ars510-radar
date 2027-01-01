# 15. AEB and PCS

The radar is also Toyota's pre-collision (PCS / AEB) ECU. This page collects what is known about its PCS decision, why
openpilot's radar disable takes AEB with it, how a relay of the radar's own decision would work, the open questions, and
how to record PCS events. The car-bus messages themselves, the CAN filter against the radar disable and what panda
allows are in [13](13_car_bus_messages.md).

## AEB on an unfiltered radar line

**On the radar-ACC RAV4, stock ACC with openpilot steering leaves the factory PCS path intact.**
With openpilot longitudinal and an unfiltered radar line, the radar's car-bus output stops, including the PCS request
messages. The dash shows "Pre-Collision System Malfunction" and the PCS OFF lamp. The [filtered setups](../data/analysis/summaries/pcs_filtered_setups.json)
preserve the PCS message streams. Automatic brake intervention during openpilot longitudinal remains unverified.

**Why the disable removes the factory request path.** Toyota's signal names point to 0x283 and 0x344 as the
brake request channels. The exact sequence that produces automatic braking remains unrecorded.
UDS communication control (`28 01 01`) stops all of the
radar's normal car-bus messages at once, 0x283 / 0x344 included: after the request on U2 (12.50 s) the 26 min log holds 0 frames of
0x283 and 0 of 0x344 ([`radar_car_bus_messages.json`](../data/analysis/summaries/radar_car_bus_messages.json)).

**There is no narrower switch (● observed, one car parked, firmware 03100).** The radar answers diagnostics on three
addresses: 0x750 / 0x0F (the one openpilot disables), Radar Cruise2 (0x790) and Pre-Collision 2 (0x791). All three accept
communication control only for normal messages (`28 xx 01`). They refuse the network-management types, every subnet number and the
enhanced-address form. A `28 01 01` on any of the three stops 0x343, 0x344, 0x283, 0x411, 0x365, 0x366 and 0x33E together. No frame
of any of them was seen in six 2 s holds, while bus 1 kept its normal rates. An explicit `28 00 01` brings them back within one send
cycle: 0x283 in 28-31 ms, 0x344 in 37-40 ms, 0x343 in 37-40 ms. If the session is left to time out instead, they return about 5 s
after the last tester-present. The radar is not back to normal at once, though. 0x344 and 0x283 return with their idle payloads, but 0x411
reads `48 20 …` instead of `00 20 …` for about 1.5 s after every re-enable, and 0x366 byte 1 bit 4 is set for the same time. This
happened in all six 2 s holds, after timeouts as well. It goes with a long silence. In 0.06 s holds the gap in 0x344 stayed
under 0.15 s, the car never flagged 0x344 as missing (0x320 bit 13 sets 0.16-0.19 s after the last 0x344), and 0x411 came back as
`00 20 …` at once in 3 of 3 runs. A 2 s hold in the same session showed the window again. It is the car's flag that matters,
not the radar's silence time. With the panda sending the radar's own idle 0x344 (`0000010000000050`, 20 Hz) through a 2 s hold,
the car never set its flag, and the radar came back ready at once in 3 of 3 runs (0x411 `00 20 …`, 0x344 back in 29-40 ms). A plain
2 s hold in the same session showed the window. The frame does not need the bit the reference DBC names PCSOPR (PCS operational). The same idle frame with
that bit cleared (`00 00 00 00 00 00 00 4f`) keeps the car's flag clear too. After 60 s of radar silence with that frame and openpilot's
PCS-off 0x411 (`4020000010010000`, 1 Hz) on the bus, the radar came back ready at once, in 2 of 2 runs (0x320 bit 13 set on 0 of
1,253 frames, 0x411 `00 20 …` on the first frames back). During the hold the owner saw a PCS warning, likely the one seen on unfiltered openpilot-longitudinal drives,
which was later off; its exact text and which frame drives it were not recorded (see [the dash rule](#the-dash-pcs-shows-what-is-true)). Silences
longer than 60 s are untested, and whether PCS brakes after a wake is not known. The dash showed an AEB warning for about a second per disable, and it was clear after an ignition cycle. Pre-Collision 2 (0x791) stays readable over UDS (`0x22`) during `28 01 01` holds, and its braking-validity flag (`0x100B`, bit 10 msb0) follows the car's `0x344`-missing flag: in a plain 5 s hold (`0x320` bit 13 set on 100 of 101 frames) it flips from `e0 00 e0 00` to `e0 20 e0 00` by 3 s, stays set through 1.0 s after wake and clears by 2.0 s alongside `0x411`'s 1.5 s not-ready window, whereas in a 60 s hold with the `PCSOPR=0` idle `0x344` and openpilot's `0x411` (`0x320` bit 13 set on 0 of 1,248 frames, max `0x344` gap 65.3 ms) `0x100B` stays `e0 00 e0 00` throughout the hold and from 0.05 s after wake. The ABS / skid-control ECU (`0x7B0`) adds zero new active or pending DTCs across pre-, mid-hold and post-wake reads (`19 02 FF`, 9 snapshots) despite `0x283` and `0x366` being absent for 60 s. A 1-byte UDS service census across the three addresses shows Radar Cruise2 (`0x790`) refuses SecurityAccess (`0x27`) and IOControl (`0x2F`) with `NRC 0x11` while sharing `0x22`, `0x28`, `0x2E`, `0x31` and `0x85` session support (`0x7F` default / `0x13` extended); Pre-Collision 2 (`0x791`) additionally supports `0x2F` (`0x7F` / `0x13`), and the radar (`0x750` / `0x0F`) supports `0x27` (`0x7F` / `0x13`) but not `0x2F`. Diagnostic validity and unchanged DTCs while parked do not show whether PCS brakes after a wake, and whether `28 01 01` is accepted while moving is not recorded ([`uds_output_control.json`](../data/analysis/summaries/uds_output_control.json)). In [kaikozlov/toyota-diagnostics](https://github.com/kaikozlov/toyota-diagnostics) (`PCS2_P5.ddb` / `ABS_P5.ddb`), `0x100B` (`e0 00 e0 00` → `e0 20 e0 00`) leaves `PCS PBA Invalid` (bit 8) and `PCS Warning Buzzer Invalid` (bit 9) clear while setting `PCS PB Invalid` (bit 10), and bytes 0 and 2 (`0xE0`) match P5's preceding-byte support mask for the three supported flags per pair; `0x791`'s other answering DIDs map to `0x1008` (`PBA Request`), `0x1009` (8 PCS brake-stage flags: `Warning Brake`, `FPB`, `PB`, `AVS Control`, `Prefill`, `PBR`, `PBH`, `LPB`), `0x100E` (`PCS Warning Display Request`) and `0x1014` (`PCS Warning Buzzer Request`), while ABS (`0x7B0`) exposes live `0x102D` bit 60 (`PBA Ctrl Status`), `0x10A1–0x10A4` (TSS acceleration request limits/IDs) and read-only Vehicle Control History (`p5_rob`, UDS `0xAB`: `X2096` *Pre-Collision Brake*, `X2098` *Pre-Collision Brake Assist*, `X20A8` *Secondary Collision Brake*, `X21A9` *ACC Low Pressure*).

**How other openpilot cars keep AEB (◐, opendbc source).** openpilot longitudinal replaces only the ACC command, and panda
forwards every other message from the camera side of the harness, so a stock AEB request in a message of its own keeps reaching
the brakes: Ford `ACCDATA_2` (panda also keeps `CmbbDeny_B_Actl` at 0), Rivian `ACM_AebRequest`, VW MQB `ACC_10` and MEB
`AWV_03`, the `FCA11` / `FCA12` of Hyundai CAN cars whose camera runs SCC, and 0x283 / 0x344 / 0x411 on Toyota TSS2 cars whose
camera sends `ACC_CONTROL`. Where openpilot switches off the ECU that runs ACC (Hyundai radar-SCC and CAN FD ADAS-ECU cars,
Toyota radar-ACC), that ECU's AEB goes with it; opendbc's `disable_ecu` says so in its docstring. On the radar-ACC RAV4 the
radar's car-bus messages reach the car on a path that bypasses the panda
([13](13_car_bus_messages.md#openpilot-longitudinal-filter-or-disable)), so panda cannot take over 0x343 alone: a CAN filter in
the radar's line does that in hardware and keeps the radar's AEB, and a relay of the radar's bus-1 decision would be the
software route ([below](#relaying-the-radars-decision--theoretical)). The route other cars use to keep stock ACC (with its
AEB) under openpilot speed control, stepping the stock set speed with emulated cruise buttons, is closed here: no raw cruise-lever
bit was found on buses 0-2 around 385 set-speed steps, 46 engagements and 67 main toggles, only its effects ([13](13_car_bus_messages.md#0x365-lead-distance-and-relative-speed-)).

**On filtered setups the radar's PCS output reaches the car (◐, observed counts).** On 2,420 segments of openpilot
longitudinal with the radar line filtered (owner car on two forks and the second car, 39 h of car-bus time, 12.9 moving h engaged, firmware
`8821F0R03100`), openpilot sends only 0x343. After the hand-over the radar's own 0x343 is gone (2,418 of 2,420 segments), while its 0x344, 0x283, 0x411,
0x365, 0x366 and 0x33E keep arriving at their normal rates and openpilot sends none of them. The car accepts the stream: 0x320 bit 13 is set on
0.02-0.08 % of 2.95 M frames, against all 266,000 frames of the radar-disabled segments. So stock PCS is not removed on these setups and no
relay is needed there. Stock PCS acting is not shown: no alarm (0x344 `PCSALM` / `PBATRGR`, 0x411 FCW, 0x366 bit 13, 0x33E bit 48) and
no braking field in 0x283 / 0x344 was observed in these segments, which hold 7 alarm-precondition moments against about 1-2 expected from the
radar-on rate (probability of none 0.15-0.37), so the drives neither support nor exclude a hidden suppression. Braking on a filtered setup stays unobserved
([`pcs_filtered_setups.json`](../data/analysis/summaries/pcs_filtered_setups.json)).

Independently verified from raw rlogs (**●**,
[#275](https://github.com/ds-sebastian/ars510-radar/issues/275),
[`pcs_alarm_third_car.json`](../data/analysis/summaries/pcs_alarm_third_car.json),
[`pcs_alarm_third_car_2.json`](../data/analysis/summaries/pcs_alarm_third_car_2.json),
[`third_car_non_heldout.json`](../data/analysis/summaries/third_car_non_heldout.json)), a third RAV4 (2025 ICE,
`TOYOTA_RAV4_TSS2_2023`, `carParams.flags = 0x5da`, firmware `8821F0R03100`, ocelot Pro / `smart_dsu` filter,
sunnypilot `staging` with [`sunnypilot/opendbc#563`](https://github.com/sunnypilot/opendbc/pull/563)) fired **two** stock
warning-stage PCS alarms while openpilot longitudinal was actively braking behind a radar-matched lead. In the first
alarm (`pcs_alarm_third_car.json`), `carControl.longActive` was true 2.37 s of the 3.0 s before onset (`sendcan 0x343`
negative on 81 of 100 frames, peaking −2.03 m/s²; 0 radar `0x343` frames on bus 0; `vEgo` 7.88 → 5.01 m/s, min 0.2 s
`dv/dt` −2.43 m/s² before driver braking); the event pair 0x195 / 0x196 opened at −1.61 s (43 cycles, required
deceleration crossing −1.81 m/s² at +0.07 s and peaking −1.90 m/s², idle at +0.97 s), the driver pressed the brake at
−0.027 s (`0x226` `WSTP=1` at −0.029 s, `PMC` 0.70 → 2.48 MPa peak), and `0x100` byte 0 = `0x02` (16 frames, 1.56 s),
`0x283` `…028e` (53 frames), and `0x411` FCW (2 frames) set in the exact same CAN batch (`carState.stockFcw` +2 ms to
+1.56 s; `longitudinalPlan.fcw` stayed false), followed by `0x344` `PCSALM` at +10 ms (31 frames), `0x366` byte 1 bit 2
at +19 ms (extra frames at +19 ms and +1.58 s, 9 frames), and `0x33E` byte 6 bit 7 at +19 ms (TTC 2.65 → 2.24 → 1.80 →
2.10 s, clearing at +1.72 s) while tracking one car (`ACC` id 0, class 1, width 177 cm, `0x195` range 9.05 m at onset,
`0x366` id 0 / 9.09 m, `0x80` slot 2, `radarState.leadOne` 60/60 radar-sourced; `ACC` `in_path` dipped `5 → 4 → 3 → 4 → 5`,
−1.17 to +0.92 s). In the second alarm (`pcs_alarm_third_car_2.json`, a later 31-segment filtered drive, segments 21–23),
`brakePressed` stayed False across the entire window and `carControl.longActive` stayed True (`pid`) continuously from
−0.72 to +2.54 s (after three gas taps), closing the driver-brake gap from the first alarm; the driver corroborated the
dash brake warning and audible beep (bookmarked +35.3 s after onset) with 0 openpilot `selfdriveState` alerts,
`hudControl.visualAlert` = `none`, and `longitudinalPlan.fcw` = False. `0x100` byte 0 = `0x02` (11 frames, 0.91 s span,
clearing at +1.00 s in the same batch as `0x411`), `0x283` `…028e` (34 frames), and `0x411` FCW (2 frames) set in the
exact same onset batch (`carState.stockFcw` +2 ms to +1.00 s), followed by `0x366` byte 1 bit 2 at +20 ms (6 frames, extra
edge frames at 48 ms and 51 ms gaps), `0x33E` byte 6 bit 7 at +20 ms (6 frames, TTC 2.24 → 2.14 → 1.93 → 2.82 s, clearing
at +1.14 s), and `0x344` `PCSALM` at +31 ms (20 frames). The event pair 0x195 / 0x196 opened at −2.23 s (50 cycles, idle
+0.77 s) with required deceleration peaking at −1.71 m/s² without crossing −1.8 m/s² (−1.62 m/s² at onset), tracking one
car throughout (`ACC` id 1, class 1, width 191 cm, 8.4 m, −3.75 m/s, `in_path_level` 5; `0x195` 8.4 m; `0x366` id 1 /
8.29 m; `0x80` slot 3; `radarState.leadOne` radar-sourced; `modelV2` prob 1.0). Both alarms were warning-stage only
(`0x283` force and state 0, `0x344` deceleration, prefill, autobrake and `PBATRGR` 0, `0x366` byte 1 bit 0 clear,
`0x226` `FBA`/`ABSACT`/`VSCACT` 0, and in the second alarm `WSTP` 0, `PMC` 0.00–0.10 MPa, `0x320` `PCSBRSTA` and bit 13
both 0). In the second alarm, measured `aEgo` peaked at −3.09 m/s² (`0x320` `GVC` −2.80 m/s²) because openpilot's inner
Toyota PID drove `sendcan 0x343` to −2.39 m/s² (`actuators.accel` −2.04 m/s²) and the car's stock brake controller
overshot by ~0.6–0.7 m/s² (−0.71 m/s² vs −0.60 m/s² in non-alarm braking in segment 23; 0 radar `0x343` frames on bus 0).
Across all 715 verified filtered segments on the third car (including the 52-segment low-speed / hard-braking batch
`B0`–`B7`, [`third_car_braking_ics.json`](../data/analysis/summaries/third_car_braking_ics.json)), `0x320` bit 13 was set
on 272 of 830,442 frames (0.033 %; in `B0`–`B7`, all 53 of 58,104 were in segment 0 hand-overs, 0 outside segment 0).
Automatic brake intervention from the radar PCS path on a filtered setup and alarms under `DISABLE_RADAR` remain unverified.

**Eleven more alarms on the third car, all warning stage only (● frames, ◐ who braked).** They came at 2.4-4.7 m/s as the tester
approached a foil-covered box, with openpilot not engaged ([`third_car_deliberate_alarms.json`](../data/analysis/summaries/third_car_deliberate_alarms.json)). The radar had an ACC target in
only 4 of them (class 1, 140 cm wide, 5.5-10.0 m, time to collision 1.3-2.1 s). None of the 177,826 0x344 / 0x283 frames carries a
deceleration, force, trigger or `STATE` 3. The car only coasted until the brake switch closed, and brake-pedal pressure (0x226 `PMC`) explains
the deceleration in all 11, as in ordinary stops on the same car. openpilot's braking looks different there: the car slows with `PMC` at 0. In
the two runs with the longest warning the pedal was untouched for 0.9-1.0 s, down to a time to collision of 1.1-1.2 s, and no brake
request had come by then. 0x226 byte 2 = `0x10` is the normal value, not a sign of system braking.

**Separate sonar-based ICS / PKSB (Parking Support Brake) path (● frames, `B0`–`B7`).** During slow crawls
(`0.35–0.56 m/s`) toward a parked obstacle, the third car's cluster displayed red `BRAKE!` and then `Press Brake Pedal`
with ABS-style pedal cycling while **all four radar PCS messages stayed 100 % idle** (`0x100` / `0x283` / `0x344` / `0x411`
all 0 non-idle frames). The separate clearance-sonar / ICS path moved instead. `0x292` leads the
brake system's reaction by 40–80 ms, so it reads as the brake request (◐); which ECU sends it is not established
([`third_car_braking_ics.json`](../data/analysis/summaries/third_car_braking_ics.json)): six automatic braking stops
(`B5` seg 9 ×2, `B5` seg 10 ×2, `B6` seg 0, `B6` seg 3) plus seven drive-force-cap-only episodes (`0x292` bytes 0–1 > 0,
bytes 2–3 = 0, byte 4 = `0x86` / `0x84`). `0x292` ran at ~31 Hz with a standard Toyota checksum (`90,799 / 90,799` valid
in `B0`–`B7`, `0` non-idle in `F0`–`F6` or segs 21–23):

| message | role in the 6 PKSB stops (`t` relative to `0x292` brake onset) |
|---|---|
| `0x292` (~31 Hz, Toyota sum) | arm byte 4 = `0x86` / `0x96` (`−1.44` to `−0.03 s`); braking byte 4 = `0xAA`, signed bytes 2–3 = `−8930` to `−9000`, stepping to standstill hold `−5000` to `−5080` (`+0.83` to `+1.06 s`) |
| `0x226` byte 2 (`VSC1F06`) | `0x10` (`TRBRKSYS`) → `0x50` (`CCS`, bit 22) set `+0.05` to `+0.07 s`, held `2.76–3.03 s` (`0x90` = `TRBRKSYS \| ECOEN`) |
| `0x320` `BRKABT1` (bit 24) | set `+0.04` to `+0.08 s` (replacing ACC's `BRKABT3`) |
| `0x43A` byte 2 | `0x03` (`−0.07` to `+0.17 s`, red `BRAKE!`) → `0x02` (`+1.38` to `+1.60 s`, `Press Brake Pedal`) |
| `0x32E`, `0x497` | ultrasonic sonar distances `0x32E` active `−2.81` to `−1.44 s` (byte 6 `0x80` → `0xc0`); proximity warning `0x497` (`00` → `20 00 …`) active `−1.40` to `−0.76 s` (also active on non-braking wall approaches) |
| `0x605` (1 Hz + edge, Toyota sum) | PKSB-only ~400 ms status pulses in byte 2 mirroring `0x32E` byte 6 (`0x04` pre-brake in 4/6 runs; `0x02` braking `+0.04` to `+0.17 s` in 6/6 runs), returning to idle at `+1.44` to `+1.57 s` before brake release (`6,143 / 6,143` valid checksums; `0` non-idle in `F0`–`F6`, either radar PCS alarm, or cap-only / manual stops) |
| `0x671` (1 Hz + edge; sender unknown, telematics is a candidate ○) | **not sonar-specific:** sets byte 6 `0x40` `0.00` to `+0.38 s` after PKSB onset **and** `+0.34 s` after both filtered radar PCS alarms (`0x411`), double-pulses at `~60 s` after ignition even in Park (`B0` seg 0→1), and sets byte 2 `0x80` `23–81 ms` before DCM `0x7xx` UDS DTC sweeps (`68` transitions in `B0`–`B7`, `57` in `F0`–`F6`) |
| `0x1D2` (PCM) | cleanly canceled openpilot longitudinal on all 4 runs still engaged at onset (`+0.22` to `+0.57 s`; disengage `+0.34` to `+0.60 s`, `B6` seg 0 also logged `gasPressedOverride` at `+0.23 s`; 0 openpilot faults) |

In the same `B0`–`B7` batch, all 16 moving `aEgo < −2.0 m/s²` stops (strongest `−3.98 m/s²` in `B2` seg 2, `−3.68` in
`B7` seg 4, `−3.57` in `B2` seg 5) were unassisted manual braking on open road with no ACC / `0x366` target and no
`0x195` / `0x196` opening, and all 9 non-power-up `0x195` / `0x196` stretches stayed at `≥ −1.71 m/s²`. The `B5`–`B6`
obstacle approaches stayed in PKSB rather than PCS: speeds stayed `≤ 2.0 m/s` (`1.03–1.49 m/s` pre-onset; the 22 recorded
PCS alarms began at 2.4 m/s or faster), and while `0x235`/`0x237` and `0x366` tracked the obstacle, `0x239` kept
`in_object_list = False` (`0x80` empty, `0x191`/`0x192` idle, `0x23B` width `31–94 cm` / `50 cm` or `140 cm` car floor
vs `170–189 cm` on real cars in `B0`–`B7`). On sonar-equipped RAV4s, low-speed red `BRAKE!` events therefore need to be
attributed against `0x292` / `0x43A` / `0x226` `CCS` versus the radar's `0x100` / `0x283` / `0x344` / `0x411`.

## What the PCS frames can request

Panda passes 0x344 and 0x366 with any content and checks only 0x343 (`ACCEL_CMD` range) and 0x283 (bytes 0-5 zero). The brake
system reads 0x344: without it, 0x320 bit 13 sets ([13](13_car_bus_messages.md)). By their Toyota names both frames can
actuate, so AEB or relay work treats them as commands, not status
([`carbus_feedback.json`](../data/analysis/summaries/carbus_feedback.json)):

| frame | fields that request braking (Toyota names) | recorded: idle → U3 alarm | panda |
|---|---|---|---|
| 0x344 `ACC1F01` (20 Hz) | `DSS1GDRV` deceleration (0.1 m/s²), `PREFILL` / `PBPREPMP` pre-fill, `PBATRGR` / `PBRTRGR` / `IBTRGR` brake-assist triggers, `PCSABK` autobrake, `BRKHLD` hold | all 0 → 0; `PCSALM` 0 → 1, `PCSOPR` 1 throughout; fleet: `PBATRGR` in 4 events (below) | any content |
| 0x283 `DS11F01` (33 Hz) | `FORCE` (2 N), `STATE` (3 = braking), `BRAKE_STATUS`, `PCSABK2`, `PBRTRGR2` | 0 → 0; `PCSNOCHG` 0 → 1; `STATE` 4 with zero force in Park or slow Drive ([13](13_car_bus_messages.md)) | bytes 0-5 zero |
| 0x366 `DS11D71` (5 Hz) | the reference DBC's alarm / autobrake / pre-brake request bits; on this radar those positions carry its target fields, and the PCS alarm is bit 13 | alarm bit 0 → 1 | any content |

In our 3.90 M 0x344 frames (3,337 stored RAV4 logs) and in comma's public fleet logs of radar-ACC cars (7,865 one-minute segments, 108 moving hours
with the radar on, [`fleet_pcs.json`](../data/analysis/summaries/fleet_pcs.json)) the only non-zero fields are `PCSOPR`,
`PCSALM` (the alarms) and `PBATRGR`, the pre-collision brake-assist trigger (◐). `PBATRGR` came in 4 segments on 4 cars:
twice inside an alarm once the driver braked (0.24 s and 0.36 s after the 0x100 onset), once 0.36 s before an alarm with no pedal pressed, and once on its own for
1.9 s while the driver was braking hard behind a closing lead, with no alarm. No deceleration, pre-fill, autobrake or hold
field and no 0x283 force was set in any of these frames, so whether a non-idle 0x344 alone brakes the car is untested.

## A recorded stock PCS alarm (U3)

![U3: stock PCS alarm against the radar's bus-1 0x100](img/analysis/pcs_activation_u3.png)

U3 is a deliberate test on the second car (stock ACC, radar enabled, radar line unfiltered), approached at 7 m/s: an inflatable
decoration stood in the lane, with a pickup parked a few metres behind it. **The radar tracked the pickup.** Its only
object and its ACC target (one ID throughout) read 8 m at the stop, while the inflatable was at the bumper; the
object list held the pickup alone. The radar's **PCS alarm stage** ran from 56.151 to 56.922 s. The driver, off the gas
0.64 s before the alarm, was already braking: master-cylinder pressure rose from 0.04 s after the alarm start, the stop switch
closed at 0.11 s, and ABS was active from 0.62 to 1.26 s after it (peak 2.38 MPa); the car stopped with the inflatable at the
bumper. The radar's braking stages (0x283 `FORCE` / `STATE`, 0x344 `DSS1GDRV`, pre-fill) stayed at 0, and the brake system
reported no system braking or brake assist (0x320 `BRKON`, 0x226 `FBA`)
([`pcs_activation_u3.json`](../data/analysis/summaries/pcs_activation_u3.json), [`carbus_feedback.json`](../data/analysis/summaries/carbus_feedback.json)).

**The alarm was most likely for the pickup (◐).** At the alarm the pickup was at 14.5 m, a time to collision of 2.1 s.
- **The in-path object is a vehicle.** The pickup was the only tracked object (object-list object 2, in path,
  stationary, first seen at 29.1 m) and the ACC target.
- **The camera's logged frames held constant.** On bus 1 the camera's frames (0x101 / 0x102, 0x180, 0x197, 0x210, 0x24D,
  0x500 / 0x501) stayed constant, and 0x240-0x248 only stepped their phase counter with default daytime bodies. On the
  car side only steering messages moved: 0x191, 0x2E4 and 0x371 `LTA_RELATED`.
- **The target of the alarm** is a research question ([open questions](#open-questions),
  [recording](#recording-pcs--aeb-events)): the camera also reaches the radar over a link outside the logged buses
  ([03](03_slot_fields.md#camera-association)), and the object list shows the radar's filtered tracks, so a camera trigger on
  the inflatable and a weak radar detection of it are the two candidates.
- The 0x100 flag marks the alarm in every reading.

**Size range of radar objects.** The radar tracks pedestrians at 0.5 × 0.4 m, and its ACC target has followed stationary
objects as narrow as 23 cm while driving ([05](05_acc_target_and_support.md#class-width-and-timestamp-0x239--0x23b)). The
inflatable's empty object-list position is consistent with a weak reflection at 77 GHz (○).

| t (s) | radar bus (bus 1) | car bus (bus 0) |
|---|---|---|
| 55.09 | event pair 0x195 / 0x196 leaves idle | |
| 55.6 | ACC target appears: the parked pickup, 18.9 m, closing at 7.0 m/s | |
| **56.1506** | **0x100 byte 0 → 0x02** | **same CAN tick:** 0x283 → `… 02 8E`, 0x411 → FCW; 0x344 → `PCSALM` at its next slot (56.180) |
| 56.27 | | driver brake |
| 56.913-56.922 | 0x100 → 0 | 0x411, 0x283, 0x344 back to idle |
| 57.18 | event pair back to idle | |

**0x100 byte 0 = 0x02 is the radar's PCS alarm flag on bus 1 (●, 22 alarms on 9 cars).** It starts and ends with the car-bus
alarm: U3, O8, 7 fleet alarms, 11 deliberate approaches on the third car ([`third_car_deliberate_alarms.json`](../data/analysis/summaries/third_car_deliberate_alarms.json)), and its two road alarms in [#275](https://github.com/ds-sebastian/ars510-radar/issues/275)
([`pcs_alarm_third_car.json`](../data/analysis/summaries/pcs_alarm_third_car.json),
[`pcs_alarm_third_car_2.json`](../data/analysis/summaries/pcs_alarm_third_car_2.json)). In the stored logs of the owner, second and other cars at the time of that scan (3,417 rlogs with bus 1, 2.00 M 0x100 frames) it occurs in U3 and O8. The
other non-zero 0x100 is the `FF FF` first frame after power-up. The event pair fires in many drives with the PCS
outputs idle: it is the radar's threat state, and 0x100 marks the decision to warn. Numbers:
[`pcs_activation_u3.json`](../data/analysis/summaries/pcs_activation_u3.json). comma's public fleet logs hold 7 more stock
alarms (6 cars); all 22 alarms are on radar firmware 8821F0R03100. In each, 0x100 = 0x02 starts in the same CAN tick as 0x283 `PCSNOCHG` and
0x411 FCW, with 0x344 `PCSALM` within 41 ms. The event pair opens a median 0.99 s before the 0x100 onset (0.77-1.27 s in 6 of the 8
alarms, 0.02 s in one); the alarm during hard stock-ACC braking came with the pair idle. The pair's required deceleration reaches
−1.8 m/s² between 0.77 s before and 0.04 s after the onset, and its time to collision reaches 2.5 s between 0.61 s before and 0.03 s after (5 of 8)
([`radar_threat_stages.json`](../data/analysis/summaries/radar_threat_stages.json)); in the second `#275` alarm, 0x196 required
deceleration peaked at −1.71 m/s² without crossing −1.8 m/s². On firmware 8821F0R01100 no alarm was recorded in 34.8 moving hours (0 of 75
comparable threat moments, P = 0.03 at the 03100 rate) with the same PCS sensitivity settings: a candidate (○) firmware
difference in alarm sensitivity ([`fleet_pcs.json`](../data/analysis/summaries/fleet_pcs.json)).

**An alarm can fire with no ACC target and the gas held (O8, ● frames, one event).** Driving by hand at 9.7 m/s on a residential street with no lane lines, on the owner's car with its radar line filtered, cruise off: 0x100, 0x283 and 0x411 set in one CAN tick, 0x344 `PCSALM` 19 ms later, clear after 0.51 s; no brake stage, and the installer's `stockFcw` follows it. There was no ACC target for seconds around it. The event pair opened only 0.03 s after the onset, for 3 frames. The 0x366 frame that sets the alarm and the pair report one stationary object at 24-25 m, a time to collision of about 2.5 s and about −1.8 m lateral: a parked SUV on the right, while the driver steered right around a parked sedan. The alarm cleared as the wheel came back. The nearer sedan (9 m, 2.6 m left, time to collision 1 s) was not the object. So the usual pattern below, an ACC target with no pedal, is not a necessary condition ([`pcs_alarm_o8.json`](../data/analysis/summaries/pcs_alarm_o8.json)).

**On the car bus the radar's 0x366 target report carries the same alarm in byte 1 bit 2 (●, 22 alarms).** In U3 it is set in 5 of
982,875 0x366 frames in the stored logs of the owner, second and other cars at the time of that scan, all inside this alarm (56.17-56.93 s), and the radar sends an extra frame when
it sets and when it clears; the report holds the alarm's target (id 6, the pickup) throughout ([13](13_car_bus_messages.md#0x366-target-report-the-acc-target-and-other-states-),
[`car_bus_0x366_fields.json`](../data/analysis/summaries/car_bus_0x366_fields.json)). In the fleet logs it sets 20 ms after
the 0x100 onset in all 7 alarms and stays clear in the brake-assist event without an alarm; in both `#275` alarms it likewise sets
19-20 ms after onset with extra edge frames on set and clear (70 ms / 30 ms and 48 ms / 51 ms gaps;
[`pcs_alarm_third_car.json`](../data/analysis/summaries/pcs_alarm_third_car.json),
[`pcs_alarm_third_car_2.json`](../data/analysis/summaries/pcs_alarm_third_car_2.json)).

**0x366 byte 1 bit 0 echoes the brake-assist trigger `PBATRGR` (◐).** It is set in exactly the 4 segments where 0x344 `PBATRGR` is set,
in the same frame as the 0x344 bit, and in none of 2.31 M other 0x366 frames ([13](13_car_bus_messages.md#0x366-target-report-the-acc-target-and-other-states-)).
The trigger is the only brake-side stage recorded, and it is a car-bus stage only: no bit on bus 1 steps with it in these 4 events
(a bit-level search of the radar-bus frames and the reassembled 0x80 / 0x85 records, against control slots from the same segments). The radar's
threat judgement is visible on bus 1 as two stages, the event pair opening and then 0x100 = 0x02; no pre-fill, brake-request or autobrake stage steps at any
recorded event ([`radar_threat_stages.json`](../data/analysis/summaries/radar_threat_stages.json)).

**The 0x100 flag is specific but not sensitive (◐).** Across 146.7 moving hours of stored and fleet logs it came in 8 events, 0.054 /h
(95 % interval 0.024-0.108), and in none of 156 driver hard brakes that were not threat-related. Of the 27 threat-relevant driver hard
brakes (the ACC target at a time to collision of 4 s or less at the pedal) it came before or with the pedal in 3 and within 0.05 s of it in 4,
a median 0.07 s from the pedal; the event pair was active before 23 of them (median lead 0.44 s), but the pair opens 15.8 times per hour and only
6 % of its onsets are followed by a hard brake. A relay can forward the 0x100 byte as a warning; it does not carry the radar's brake decision.

**0x33E byte 6 bit 7 marks PCS activity (◐).** It is set in this alarm (5 of 696,137 frames), next to the radar's own time to
collision of the target: 2.19 s just before the alarm and 2.08 s in the frame that announces it, so this alarm started at a
radar TTC of about 2.1 s ([13](13_car_bus_messages.md), [`decode_round3.json`](../data/analysis/summaries/decode_round3.json),
block `car_bus_0x33e`). In the fleet logs it is set in every alarm and also with the 0x344 brake-assist trigger, once
0.36 s before an alarm and once for 1.9 s with no alarm, so it is not alarm-only.

## What autonomous braking looks like on other Toyotas (◐)

No ARS510 car has a recorded autonomous brake. comma's public logs hold two on other Toyotas, which use the same two
frames ([`toyota_autobrake_frames.json`](../data/analysis/summaries/toyota_autobrake_frames.json)). Times count from the first
0x283 `STATE` 3 frame:

| | Camry TSS2 | Corolla 2017-19 |
|---|---|---|
| speed at the request → stop | 9.9 m/s, stopped by 1.6 s | 1.9 m/s, stopped by 0.6 s |
| 0x283 | `STATE` 3, `FORCE` −15,400 N for the whole braking phase | the same |
| 0x344 `DSS1GDRV` | −6.5 m/s², then −9.4 m/s² from 0.35 s | −6.5 m/s² |
| other 0x344 bits | `IBTRGR`, and `PBATRGR` for the first 0.4 s | `IBTRGR`, then `BRKHLD` at the stop |
| alarm | with the request | 0.24-0.29 s before it |
| brake system | 0x226 `CCS` from 0.05 s | 0x320 `BRKON` from 0.02 s |
| driver | gas released 0.3 s before; stop switch closes at 0.25 s and opens at 1.18 s with the car still slowing | already on the brake |
| release | both values ramp through 0 to +5.0 m/s² and +7,700 N, then idle | the same |

- **`PCSABK` stays 0 in both**, as does 0x320 `PCSBRSTA`: neither marks autonomous braking here.
- **openpilot's `stockAeb` condition holds in both** (0x283 bit 41 set with negative `FORCE`).
- **0x226 `CCS` is not specific to parking support**: it confirms this radar / camera braking too.
- The Camry had openpilot longitudinal enabled, and the panda forwarded the request to the car bus.
- These cars carry other radars, so what the ARS510 shows on bus 1 when it brakes is still to record.

## Relaying the radar's decision (○ theoretical)

The disable silences the radar's car-bus side. On bus 1, which the comma reads, the radar keeps sending its object
list, ACC target and threat states at full rate ([01](01_radar_bus.md#openpilots-radar-disable)). Two drives with the disable
active, U2 and opendbc's C-HR Hybrid "radar disabled" route on another radar firmware, show the radar still working (◐,
[`relay_inputs.json`](../data/analysis/summaries/relay_inputs.json)):
- **It still receives the car's yaw rate and speed.** The ego path curvature it reports in 0x195 follows yaw rate / speed with
  r 0.97 (slope 1.04-1.05), and the objects it flags stationary read 0 m/s over ground.
- **Its short time-to-collision event pair (0x195 / 0x196, [05](05_acc_target_and_support.md#0x195--0x196-event-pair)) keeps
  firing**, at 250-330 active frames per moving hour, with required decelerations down to −2.8 m/s².

So its PCS logic keeps running with only its output to the car cut. Whether its alarm stage (0x100) still fires there is not
recorded: the one comparable moment, at a time to collision of 2.2 s, lasted 0.06 s, and the disabled drives hold no moment that meets the
alarm's precondition (an ACC target, no pedal, a time to collision of 2.75 s or less, closing at 4 m/s or more; 0 in 3.1 disabled moving hours, against
23 such moments with the radar on, 6 of them alarmed; O8 alarmed outside it), so 0x100 staying at 0 there says nothing about it. A relay would
reconnect that output through openpilot, so Toyota's own tuned decision logic still decides when to brake.

How it would work:

1. **Listen on bus 1.** Each cycle openpilot reads the radar's PCS state from bus 1: alarm, pre-fill, brake assist,
   autonomous braking, and the requested deceleration. The alarm stage is there: 0x100 byte 0 = 0x02 matches the
   car-bus alarm to the CAN tick (U3, above). Pre-fill and braking need an activation that reaches them; the event pair
   is a threat state.
2. **Translate to the car bus.** openpilot sends the 0x283 / 0x344 / 0x411 frames the radar would have sent for that
   state. The mapping is learned from a car with a radar CAN filter, where both buses are visible at once during a stock
   activation: each bus-1 state lines up with the car-bus frames the radar sent at the same moment.
3. **Keep the streams running.**
   - **0x344 as a continuous stream** (20 Hz, idle `00 00 01 00 00 00 00 50`). The brake system checks for it: 0x320 bit 13
     sets 0.15 s after it stops ([13](13_car_bus_messages.md#openpilot-longitudinal-filter-or-disable)).
   - **0x283 idle** (33 Hz), so an activation only changes the content of a running stream.
   - The stages carry the reference names: alarm (`PCSALM`, `PCSWAR`, FCW in 0x411), brake pre-fill (`PREFILL`),
     brake assist, autonomous braking (0x283 `FORCE` and `STATE` 3, `PRECOLLISION_ACTIVE`; 0x344 `DSS1GDRV`
     deceleration).
4. **Fail safe.** If bus 1 goes stale, a record's CRC mismatches, or openpilot stops, the relay drops to idle frames, and
   the dash shows PCS off (below). The relay adds one openpilot cycle of delay (10-30 ms) to the radar's own timing.
5. **A panda safety mode that allows it.** Upstream panda passes 0x283 with bytes 0-5 zero. A fork would allow
   the radar's brake request with limits: force, duration, only while moving, and only while bus 1 is healthy.

## The dash: PCS shows what is true

The malfunction warning follows the radar's 0x411 (`PCS_HUD`) (◐): with the radar disabled and parked, a second car showing upstream
openpilot's "PCS off" 0x411 (from 0.49 s after the radar's last one) showed only the PCS OFF lamp, while O5, with nothing replacing
0x411, showed "Pre-Collision System Malfunction" after about 7 s ([13](13_car_bus_messages.md#openpilot-longitudinal-filter-or-disable)). The rule for any implementation:

| situation | dash | 0x411 |
|---|---|---|
| relay healthy (radar records arriving, openpilot running, panda in its AEB mode) | PCS on | as the radar's idle frame, `PCS_OFF` 0 |
| any part unhealthy, or the relay unvalidated | PCS off | `PCS_OFF` 1, as upstream openpilot sends today |
| openpilot stopped | malfunction | the car's own check reports it |
| the radar flags itself blocked (0x196 fault flag on ≥ 2 consecutive cycles, or its own 0x411 carries a dust or fault state) | the radar's own alert | the radar's own 0x411 bytes, forwarded unchanged; openpilot already reports the radar temporarily unavailable ([08](08_openpilot_integration.md)) |

"PCS on" also carries the radar's real alerts. By Toyota's DBC, 0x411 has a blocked-sensor bit (`PCS_DUST2`) and a fault state
(`PCS_INDICATOR` 2). `PCS_DUST2` has not appeared on the owner cars, but comma's fleet logs hold it for whole minutes on four
cars, with the radar's 0x196 fault flag held throughout ([05](05_acc_target_and_support.md#0x195--0x196-event-pair)); the covered-radar test (T01) is still what shows which state a
blinded owner radar reaches. When
its object-list output on bus 1 stops (on a second car, when the receiver stopped answering the radar's transfers),
it sets 0x411 byte 0 to `0x48` (`PCS_INDICATOR` 1 plus bit 3) 2.0-2.2 s later for 4-21 s, not latched; `0x40` for the first frames after
power-up is the lamp check ([`stock_acc_unfiltered.json`](../data/analysis/summaries/stock_acc_unfiltered.json)); a relay that always sends the idle frame would report "all clear" whatever the radar's alerts say, which is why the table forwards them. The candidate bus-1
signals for blockage and faults are listed in [17](17_upstream.md#what-radard-gets-from-other-radars); a drive
with a covered or dirty radar shows which candidate reacts, and "PCS on" reports a blinded radar from that point.

## Where a relay stands (for developers)

| relay stage | radar bus (input) | car bus (output) | status |
|---|---|---|---|
| idle link | records arriving | idle 0x283 (33 Hz) and 0x344 (20 Hz), continuous | ● recorded (O5) |
| alarm / FCW | 0x100 byte 0 = 0x02 (radar enabled) | 0x283 `PCSNOCHG`, 0x344 `PCSALM`, 0x411 FCW | ● 22 alarms (U3, O8, 7 in the fleet logs, 11 deliberate approaches on the third car, and two verified filtered third-car alarms in [#275](https://github.com/ds-sebastian/ars510-radar/issues/275), [`pcs_alarm_third_car.json`](../data/analysis/summaries/pcs_alarm_third_car.json) and [`pcs_alarm_third_car_2.json`](../data/analysis/summaries/pcs_alarm_third_car_2.json), warning stage only; the second stayed `longActive` = True with `brakePressed` = False throughout); the installer forwards it as `stockFcw`; with the radar disabled, ◐ expected to fire (its threat stages keep running on bus 1, [13](13_car_bus_messages.md#openpilot-longitudinal-filter-or-disable)), no alarm recorded yet |
| pre-fill, brake assist | none found: no bus-1 bit steps with `PBATRGR` (4 events); only the event pair was active | 0x344 `PBATRGR`, echoed in 0x366 byte 1 bit 0 and 0x33E byte 6 bit 7 (fleet, 4 events); pre-fill not set in any recorded frame | ◐ brake-assist trigger on the car bus only |
| autonomous braking | to record | 0x283 `STATE` 3 with `FORCE` −15,400 N and 0x344 `DSS1GDRV` −6.5 m/s² in the same tick, on two other Toyotas ([below](#what-autonomous-braking-looks-like-on-other-toyotas-)) | ◐ car-bus sequence from other models; ○ on this radar |

What this means for a build today:

- **A braking relay waits for recordings** of the radar-bus values that announce braking, and of the car-bus frames on
  this radar's cars. Any build sends recorded brake requests only.
- **A warning-only relay duplicates openpilot's warning.** openpilot already shows a forward-collision warning and sends
  FCW in 0x411 under alpha long; a relay would swap in Toyota's decision for openpilot's. The alarm-stage frames (0x344
  `PCSALM`, 0x283 `PCSNOCHG`) may also prime brake assist in the brake system, so their effect is the first thing to
  record.
- **A non-idle 0x283 alone cannot identify braking.** The radar has held `STATE` 4 with zero force for
  [873 s in Park](../data/analysis/summaries/pcs_park_state.json) and in slow **Drive** (`F0` seg 5, 3.17 s,
  `v = 1.23 → 0.00 m/s`; [`third_car_braking_ics.json`](../data/analysis/summaries/third_car_braking_ics.json)) while
  `0x100` and `0x344` stayed idle. It clears 41–49 ms after shifting into Reverse (`0x3BC` = `00 10`) or on the exact
  cycle `0x366` drops its close target, and is independent of sonar ICS / PKSB (`0x292` idle during the `B5` Park runs;
  `0x283` `STATE` 0 through all six PKSB auto-brakes). Its exact function remains open. An idle-only reconstruction
  would lose this state, and the upstream panda check requires bytes 0–5 of transmitted 0x283 to be zero.
- **The installer forwards the alarm as `stockFcw`.** It reads 0x100 on bus 1 (the power-up `FF FF` frame ignored) and
  sets `carState.stockFcw`, as opendbc does from 0x411 with the radar enabled. Upstream, this is kept out of
  [commaai/opendbc#3860](https://github.com/commaai/opendbc/pull/3860) for a separate follow-up PR gated on
  `DISABLE_RADAR`, since 0x411 already carries FCW while the radar is enabled. With the radar disabled, 0x100 is expected
  to keep firing (◐, inferred): the disable switches off only the car-bus output, and the radar's bus 1 and its threat
  stages keep running ([13](13_car_bus_messages.md#openpilot-longitudinal-filter-or-disable)); no alarm under the disable has been recorded yet. It is read-only on the car bus, and with
  the radar disabled every drive now logs the alarm if it fires. openpilot's `stockFcw` event has no alert. Giving it
  one (`VisualAlert.fcw`) is an openpilot-side change, and the dash would follow: with the radar disabled, opendbc
  already sends the FCW in 0x411 whenever an alert carries `VisualAlert.fcw`.

## Open questions

*Can a relay bring the radar's AEB back under openpilot longitudinal?* On an unfiltered radar line, openpilot longitudinal
disables the radar and its AEB. The disabled radar keeps assessing threats on bus 1, and openpilot would pass its brake
decision to the car as 0x283 / 0x344, keep 0x344 running for the brake system's link check, and show PCS on the dash only
while the relay is healthy. How it would work, and what is needed first, are above
([relay](#relaying-the-radars-decision--theoretical), [stages](#where-a-relay-stands-for-developers)); the first item is one recorded stock AEB activation with bus 0 and
bus 1 logged ([recordings](#recordings-that-settle-the-open-stages)).

*What does the radar's PCS alarm react to, and from what size of object?* U3's alarm came with a parked pickup tracked at
14.5 m and an inflatable at the bumper that left the object list empty at its position
([above](#a-recorded-stock-pcs-alarm-u3)). The radar tracks pedestrians at 0.5 × 0.4 m, so the
camera's link and a weak 77 GHz reflection are the two candidates. *Data:* a recorded series of alarms on radar-reflective
soft targets of graded size with separately characterised target controls ([recording](#recording-pcs--aeb-events)).

## Recordings that settle the open stages

The professional / passive recording specification, target controls and required logs are [below](#recording-pcs--aeb-events).
These are facility-managed engineering tasks.

1. **The alarm with the radar disabled:** a facility-managed comparison with the radar's car-bus output disabled and
   bus 1 logged. A repeated 0x100 alarm association qualifies that signalling path. Ordinary driving can also settle it:
   the fleet logs hold 2.4 moving hours with the radar disabled and no alarm, but at the stock rate on firmware 03100
   (0.098 alarms per moving hour) that is expected (0.08 alarms). About 30 moving hours (15-76) of disabled driving on
   that firmware, with bus 1 logged, would show whether the alarm survives the disable.
2. **A stock activation that reaches braking**, with bus 0 and bus 1 logged, a validated soft target, independent
   actuator / driver-action labels, and the radar enabled. Bus 0 gives the braking sequence in 0x283 / 0x344; bus 1 shows
   which radar-bus values mark it, next to 0x100. The target is a radar-reflective soft target of the kind made for
   ADAS / NCAP testing (U3's inflatable left the object list empty at its position).
3. **Which object a warning is about:** separate characterised target controls with a clean background and independently
   measured motion distinguish U3's candidate targets.
4. **A fork-level design** of the panda limits and the health check, reviewed before anything brakes the car on the
   road. A relay is a fork-only safety function.

Share recordings through a [research finding](https://github.com/ds-sebastian/ars510-radar/issues/new/choose).

## Recording PCS / AEB events

The radar's PCS output is decoded through an alarm-stage event
([above](#a-recorded-stock-pcs-alarm-u3)). Further evidence needs isolated target identity,
warning-versus-braking stages and the radar's behavior when its car-bus output is disabled. This section specifies
what to record at a professional test facility or during an incidental event in normal driving.
For ordinary routes and other controlled tests, use [16](16_routes_and_tests.md).

Toyota advises leaving PCS testing to professionals
([RAV4 quick-reference guide, PCS section](https://assets.sia.toyota.com/publications/en/om-s/OM19V1QRG/pdf/OM19V1QRG.pdf)).
Keep every approach speed, target design, abort condition and vehicle-control decision with the facility's validated
procedure, and keep driver braking at its normal timing. This section supplies the data requirements; the facility
supplies the safety setup.

### 1. Isolate and identify the target

U3 had an inflatable decoration and a pickup behind it. The object list tracked the pickup and held 0 entries for the inflatable, so either object may be the warning's intended target
([above](#a-recorded-stock-pcs-alarm-u3)). A new experiment controls the target separately.

- Use a facility-approved, radar-characterized ADAS soft target for a radar-target experiment, and as the only object on
  the approach path; keep people, real parked vehicles and homemade reflector assemblies off it.
- Keep the target's background free of other plausible reflectors; record the complete scene and surveyed positions.
- Measure the target's position and motion independently and demonstrate association before interpreting a PCS edge.
- Read a gap in the object list at the target as an association limit: a radar detection below threshold or a camera input outside the log can each be the source of the warning.

### 2. Record the complete event

Keep full rlogs on all available CAN buses, synchronized external video/reference and road-camera frame indices.
Retain at least 30 seconds before and after the event, adjacent segments, driver actions and the actual sensor/
controller configuration. Record the target alias, radar/filter state, longitudinal mode and any dashboard messages.

| Group | Fields to retain |
|---|---|
| threat and alarm | bus-1 0x100, 0x195/0x196; 0x80/0x85; selected targets 0x235/0x237/0x239/0x23B; car-bus 0x33E |
| PCS and brake stages | original car-bus 0x283/0x344/0x411, brake-pressure/force fields where logged, stockFcw/stockAeb |
| driver and motion | brake/gas, carState, pose/IMU, independently logged target/ego motion, controls and planner outputs |
| configuration/health | radar firmware, fork/profile/version, CAN filter or DSU, diagnostics/restriction where available, all messages before/after |

**Leave a CAN filter in place.** A `smart_dsu`-type board drops only the radar's ACC command 0x343; the PCS frames 0x344,
0x283 and 0x411 pass, so the alarm reaches the log with openpilot longitudinal engaged (● on the third car: both alarms
were logged this way), and a braking request would travel in the same frames. Without the board, openpilot longitudinal switches the radar's car-bus
output off, and stock PCS with it ([above](#aeb-on-an-unfiltered-radar-line)). Only the radar's own ACC command needs
stock ACC, or a board patched to copy it.

Verify that the original car-bus outputs reach the log, whatever filter or openpilot configuration is installed. Map
CAN receipt time, video SOF and reference acquisition time to one clock with a measured offset; wall-clock notes and
visual overlap give an approximate alignment.

### 3. Conditions to request from a facility

| Condition | Setup to document | Question |
|---|---|---|
| A: isolated radar-visible target | facility-approved target, radar enabled | whether the alarm and bus-1 0x100 association repeat on a uniquely identified target |
| B: target-visibility control | a separately characterized target, the only reflector in the scene | whether warning behavior differs with radar visibility; input source needs independent evidence |
| C: brake-stage capture | facility-managed warning, brake-assist, pre-fill and autonomous-braking conditions, labelled separately | which car-bus commands and radar-bus values mark each stage |
| D: disabled-output condition | facility-approved control/logging setup with the radar's car-bus output disabled | whether bus-1 threat/alarm signaling remains available; the car's warning or braking is recorded as observed |

Keep runs where warning and braking stay idle, labelled **unexercised**: each records the conditions tried. The facility separates driver braking, brake assist and autonomous action; the
actuator source comes from the brake-pressure/force fields and stage labels, since a pedal press or deceleration trace is
common to all three.

### 4. What the result can support

Repeated, stage-labelled events qualify an alarm or braking decision signal and its timing within the tested
configuration. A safe AEB relay, universal target detection and restoration of stock behavior are separate
questions that need their own fork-level design and safety review
([above](#where-a-relay-stands-for-developers)).
Short-TTC 0x195/0x196 activity with PCS idle is a useful control, with its own label.

Brake requests come from decoded, stage-labelled stock events; a warning-only signal stays a warning, and message
replication is described as replication.

### 5. Share privately, report anonymously

Open a [research finding](https://github.com/ds-sebastian/ars510-radar/issues/new?template=research_finding.yml)
with the condition table, firmware/configuration, relative event times, observed stages, reference uncertainty
and runs labelled unexercised. Offer rlogs and video privately; the maintainer arranges transfer.
Keep route/dongle IDs, VINs, GPS and identifying footage out of public posts. The public repo carries anonymous
signal summaries and reproduction instructions.

## Advanced: a radar setting that drops only 0x343 (○ candidate)

Another route to AEB under openpilot longitudinal is a Toyota-specific setting, if one exists, that mutes only the
radar's ACC command (0x343) while its PCS messages keep running. Communication control is not that setting: on all three of the radar's
diagnostic addresses it mutes every message, and it accepts no other message type or subnet; Radar Cruise2 (`0x790`) also refuses SecurityAccess (`0x27`) and IOControl (`0x2F`) (`NRC 0x11`)
([above](#aeb-on-an-unfiltered-radar-line)).
Someone with Toyota's dealer tool (Techstream) or service information can check whether the radar offers such a setting.
An offline lookup in the Techstream-derived catalog ([kaikozlov/toyota-diagnostics](https://github.com/kaikozlov/toyota-diagnostics),
[#274](https://github.com/ds-sebastian/ars510-radar/issues/274),
[rav4-ars510-radar-findings](https://github.com/S3hlat/rav4-ars510-radar-findings)) across all three radar endpoints and
all 52 RAV4 ECUs (`12770`/`12772`, plus EU/JP variants) found **no Customize setting on any ECU that mutes `0x343`
independently of PCS**: `fr_radsen` (`0x750/0x0F`, `Fr_RadSen_P5.ddb`) and `rcs2` (`0x790`, `RCS2_P5.ddb`) have 0 NA
Customize items (JP `rcs2` adds only `0x2002` *Driver Emergency Stop Assist Function*), and `pcs2_432` (`0x791`,
`PCS2_P5.ddb`) has 11 Customize items (`0x2001–0x2005`), all PCS/FCTA user preferences. `pcs2_432` also defines three
executable `0x31` Active Test routines in extended session (`0xA410` `31 01 11 01 01` *PCS Warning Buzzer*, `0xA411`
`31 01 11 0A` *PCS Reminder Buzzer*, and `0xA412` `31 01 11 0C` *PCS Collision Avoidance Assist* — bench-only candidates
on a spare radar), while `fr_radsen` has no Active Tests (only buzzer tests `0xA410`/`0xA411` on `rcs2`). `fr_radsen`
`0x2093` (*Front Radar Sensor Function Restriction Mode*) is a 1-bit read-only status flag (bit 8: `0=Normal Mode`,
`1=Restriction Mode`; `NRC 0x31` in default session on `03100`).
Explore it **only on a spare radar on the bench**: a changed radar configuration can leave the radar faulted, AEB included.
Report what you find through a [research finding](https://github.com/ds-sebastian/ars510-radar/issues/new/choose).
