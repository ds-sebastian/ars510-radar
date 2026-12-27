# 13. The radar's car-bus messages

On the RAV4 2022 / 2023 the ARS510 is also Toyota's driving-support ECU (`DS1` / "DSU" in the DBCs). It sends
nine messages on the **car bus (bus 0)**, the same ones a TSS-P DSU sends. They carry the ACC command, the
pre-collision (PCS / AEB) brake request and the PCS status on the dash. openpilot longitudinal either filters or switches off these
messages, which decides whether the car keeps its automatic emergency braking. The `acc` profile reads the
radar bus (bus 1) in every case; the car-bus messages below are independent of it. Numbers:
[`radar_car_bus_messages.json`](../data/analysis/summaries/radar_car_bus_messages.json) and
[`radar_disable_unfiltered.json`](../data/analysis/summaries/radar_disable_unfiltered.json).

## The nine messages

All nine stop when openpilot disables the radar ([01](01_radar_bus.md#openpilots-radar-disable)), so the radar sends them.

| addr | name (opendbc / Toyota) | rate, DLC | idle payload | content | |
|---|---|---|---|---|---|
| 0x343 | `ACC_CONTROL` / `ACC1S03` | 33 Hz, 8 | `00 00 43 00 00 00 00 91` at power-up | ACC acceleration request and ACC / HUD flags | ● |
| 0x344 | `PRE_COLLISION_2` / `ACC1F01` | 20 Hz, 8 | `00 00 01 00 00 00 00 50` | PCS / AEB deceleration request, pre-fill and alarm triggers; idle with only `PCSOPR` (bit 16) set; PCS alarm: `PCSALM` (bit 17) also set, `00 00 03 … 52` (U3) | ● idle and alarm, ◐ other fields |
| 0x283 | `PRE_COLLISION` / `DS11F01` | 33 Hz, 7 | `00 00 00 00 00 00 8C` | AEB brake force and state (`STATE` 3 = emergency braking); PCS alarm: byte 5 = 0x02 (bit 41, `PCSNOCHG`), force and state 0 (U3) | ● idle and alarm, ◐ braking fields |
| 0x33E | — | 5 Hz, 7 | `7F FF 00 80 00 xx 00` | about the 0x366 target: relative acceleration (≈ 1 m/s² per code), time to collision (≈ 1.6 ms per code) and motion-class flags; ego path radius (≈ 256 m per code) | ◐ |
| 0x365 | `DSU_CRUISE` / `DS11D70` | 5 Hz, 7 | `00 00 00 00 FC 00 00` | **ACC lead distance (m) and relative speed (km/h)** | ● |
| 0x366 | `DS11D71` | 5 Hz, 7 | `50 00 7F FF 00 7A 00` | **target report**: the ACC target while one exists, plus other states: relative speed (0.5 km/h), distance (≈ 0.8 m), lateral offset (0.34 m per code) | ◐ |
| 0x411 | `PCS_HUD` / `DS12F02` | 1 Hz, 8 | `00 20 00 00 00 00 80 00` | PCS state, sensitivity, FCW and the blocked-radar / temperature / beam-alignment alerts; PCS alarm: `10 20 00 03 00 00 80 00` (FCW, byte 3 = 0x03; U3) | ● idle and FCW, ◐ alerts |
| 0x494 | — | 1 Hz, 8 | `82 00 00 00 00 00 00 00` | constant | ○ |
| 0x4FF | `FRD1N01` (front radar → gateway) | ~0.8 Hz, 8 | `3F 00 00 00 00 00 00 00` | front-radar node frame: `FRDNID` byte 0 = 0x3F, `FRDSNG` byte 1 bit 7, `FRDSPF` bytes 2-3, `FRDREV` bytes 4-7 (revision word), all zero here; same on three cars | ◐ |

Toyota names come from the leaked `toyota_2017_ref_pt.dbc` in opendbc. 0x343, 0x344 and 0x283 end in the Toyota
checksum: (address high byte + low byte + DLC + data bytes) & 0xFF. In normal driving 0x283, 0x344, 0x411, 0x494 and 0x4FF hold their idle payloads
(4.1 h of owner drives and U1; 0x411 over 752 owner segments, where it reads `40 20 …`, `PCS_INDICATOR` 1, from about 0.2 s to 3 s
after each of 27 cold starts). 0x33E, 0x365 and 0x366 change with the lead.

**0x283 can stay non-idle with zero force in Park or slow Drive (● frames).** Alongside [brief episodes](../data/analysis/summaries/carbus_feedback.json)
with a close object, longer runs occur. In one RAV4 recording with a filtered radar line,
four runs of `STATE` 4 (`00 00 00 00 10 00 9C`) lasted 126–873 s (all 62,726 frames zero force, Park, `0x344` and `0x100`
idle; [`pcs_park_state.json`](../data/analysis/summaries/pcs_park_state.json)). On the third RAV4 (715 verified segments,
1,383,640 `0x283` frames; [`third_car_braking_ics.json`](../data/analysis/summaries/third_car_braking_ics.json)), three
complete `STATE` 4 runs (3,400 frames, zero force, `0x344` and `0x100` idle) show it is **not Park-only** and is
**independent of sonar ICS / PKSB**: `B5` seg 5→6 (70.37 s, 2,347 frames, Park), `B5` seg 8 (28.36 s, 946 frames, Park),
and `F0` seg 5 (3.17 s, 107 frames, **Drive**, `v = 1.23 → 0.00 m/s`). Each began with a close stationary target ahead
(~0.8–3.9 m across `0x366`, ACC class 0, or `0x80`). It cleared 41–49 ms after shifting into Reverse (`0x3BC` = `00 10`,
2 of 3 runs, while ACC and `0x366` stayed active) or on the exact cycle `0x366` dropped to idle (`B5` seg 6, no gear
change, `brakePressed` = False). During both `B5` Park runs `0x292`, `0x226` `CCS`, `0x32E`, and `0x43A` were 100 % idle,
and `0x283` stayed `STATE` 0 through all six sonar PKSB auto-brakes. The exact braking/standby function remains open (◐).

On a spare Yaris `8821F0D043` unit powered on a bench without a car (#245), bus 0 carries 11 addresses instead of 9: `0x183` (33 Hz), `0x6E9` (5 Hz), and `0x6EA` (5 Hz) appear in place of `0x365`, with 4-byte MAC-like tails on `0x183`, `0x283`, and `0x344`; all 11 stop under UDS `28 01 01` and resume ~5 s after the last `3E 00`.

### 0x365: lead distance and relative speed (●)

Byte 4 is the distance to the radar's ACC target in metres, and 0xFC marks an idle target. Byte 5 is the relative speed in km/h,
signed, negative when closing. The other bytes are zero, including the DSU's RES / SET / CANCEL / MAIN button bits (0 on
74,263 frames). No raw cruise-lever bit was found on buses 0-2 in a scan around 385 set-speed steps, 46 engagements and 67
main toggles, only the PCM's consequences: its 0x1D2 `CRUISE_STATE` (9 / 10) shows the + / − steps. Both fields match the ACC target (0x235 / 0x237,
[05](05_acc_target_and_support.md#the-radars-acc-target-0x235--0x237), 0.125 m/s and 0.025 m per code) on two owner drives and on a second car up to 37 m/s:

| drive | distance: scale, r, MAD | speed: scale, r, MAD | frames |
|---|---|---|---|
| O2 (city, ≤ 22 m/s) | 0.992, 0.9995, 0.24 m | 0.999, 0.9997, 0.14 km/h | 830 |
| O3 (city, ≤ 18 m/s) | 0.997, 0.9992, 0.17 m | 1.001, 0.9995, 0.14 km/h | 474 |
| U1 (expressway, ≤ 37 m/s) | 0.997, 0.9992, 0.22 m | 0.995, 0.993, 0.27 km/h | 1,816 |

This is opendbc's `DSU_CRUISE.LEAD_DISTANCE`, plus the Toyota name `D_VRCC` for byte 5.

### 0x33E: time to collision and motion class of the 0x366 target, ego path radius (◐)

0x33E reports the 0x366 target's relative acceleration, time to collision and motion class, plus the radar's estimate
of ego's own path radius, which is sent with or without a target. Target availability comes from the target report;
the acceleration nibble also uses code 7 for a live target. Counting bits MSB-first:

| bits | field | coding |
|---|---|---|
| `0\|4` | relative acceleration | signed, about 1 m/s² per code (the ACC target's relative acceleration rounded); 7 occurs both at idle and on a live target at high positive acceleration (◐ upper-end saturation) |
| `4\|12` | time to collision | ≈ 1.6 ms (1/625 s) per code: `(code − 29) / 625` matches the ACC target's range / closing speed to a median +0.02 s (interquartile ±0.07 s) below 5 s on an independent sample of 300 segments; 0xFFF = 6.55 s or more (80 % of target frames beyond 6.6 s) |
| `48\|1` | PCS active | byte 6 bit 7: set during the radar's PCS alarm (5 of 982,897 frames in every stored log of the owner, second and other cars, all in U3) and, in comma's fleet logs, also with the 0x344 brake-assist trigger `PBATRGR`, once for 1.9 s without an alarm ([15](15_aeb_pcs.md)) |
| `42\|6` | ego path radius | signed 6 bits, about 256 m per code, positive = right turn; 0 = tighter than about 128 m; while moving the radius comes from the yaw rate, at standstill it is the bicycle-model radius from the steering-wheel angle: code ≈ −9.2 / angle in degrees (wheelbase × steering ratio / angle at 256 m per code), measured from the car's own straight-ahead zero taken from the EPS steering angle in 0x260 (on one car the 0x25 angle's zero is 3° away and its sign agrees only by chance); on unseen drives of three cars the factor is −8.8 to −9.1, and the unfitted −9.2 law lands within one code on 95 % / 77 % of standstill frames on two of them; ±31 = straight (about 7.8 km or more). Follows the yaw-rate radius `vEgo / yaw rate` (255-258 m per code; sign agrees 98-99 % on three cars), not the steering-angle radius |
| `16\|8` | motion-class flags | bit 0 (LSB) moving, bit 1 oncoming, bit 2 not moving in ego's direction (stationary or oncoming), bit 4 set on almost every report of the ACC target, bit 6 set while an oncoming target is still far (98 % beyond 20 m, under 5 % within 10 m, both cars), bit 5 always set on an oncoming report without the moving bit, and otherwise mostly around a change of the reported target (21-37 % of reports within 1 s of the target appearing or dropping out vs 4-12 % in steady tracking, three cars; likely "not a steady track"); bits 4-6 are never all clear or all set and bit 7 is never set (20 k unseen reports, three cars), so bits 4-6 act like one six-valued state; e.g. 0x11 same-direction mover, 0x14 stationary, 0x47 oncoming and still far |

**Code 7 shares the idle and numeric domains.** One recorded frame has code 7, finite TTC code 1599 and a live target
whose preceding ACC report reads +8.125 m/s²; the preceding 0x366 report has the same target number. The observations
support upper-end saturation as a candidate interpretation, with target presence qualified separately
([`car_bus_0x33e_boundary.json`](../data/analysis/summaries/car_bus_0x33e_boundary.json)).

The time is the plain range / closing speed (residual median +0.06 s, spread 0.085 s up to 6.55 s); a constant-
acceleration time to collision fits far worse. Numbers are in ([`decode_round3.json`](../data/analysis/summaries/decode_round3.json), block `car_bus_0x33e`).

### 0x366: target report, the ACC target and other states (◐)

Fields count MSB-first from the first payload bit; `ars510.support.parse_0x366` returns them (`None` for the `7FFF` idle word).

| bits | field | coding |
|---|---|---|
| `16\|9` | relative speed | signed 9 bits: `(s − 155) × 0.5 km/h` with `s = code` below 256 and `code − 512` from 256 |
| `25\|7` | distance | floor(range / 0.79 m), exact on about 97 % of reports against the ACC target on three car groups ([summary](../data/analysis/summaries/car_bus_0x366_distance.json)); 127 = idle target |
| `40\|5` | lateral offset | signed trunc(−lateral / 0.32 m), i.e. right positive and truncated toward zero, exact on about 99 % against the ACC target ([summary](../data/analysis/summaries/car_bus_0x366_distance.json)); 15 = idle target, −16 = invalid (mostly a target beyond ±5 m) |
| `32\|5` | target number | the ACC target's `TARGET_ID` on 98 % of reports (the rest are publication timing); `Target366.target_id` |
| `13\|1` | PCS alarm | set only during the radar's PCS alarm: 5 of 982,875 frames in every stored log of the owner, second and other cars, all inside the recorded alarm U3, with extra frames when it sets and clears ([15](15_aeb_pcs.md)); `Target366.pcs_alarm` |
| `15\|1` | brake-assist trigger echo (◐) | byte 1 bit 0: set in exactly the 4 segments with the 0x344 `PBATRGR` trigger, in the same frame as that bit, and in none of 2.31 M other frames ([15](15_aeb_pcs.md), [`radar_threat_stages.json`](../data/analysis/summaries/radar_threat_stages.json)); an observed correlation in 4 events, the meaning is inferred |

The leaked `DS11D71` layout (14-bit distance at 0.01 m, 11-bit speed at 0.025 m/s, request bits in bytes 0 and 2) does not
match this radar's frame at any start bit; only its roles recur here: target number, lateral position at bit 40 and an alarm request
([summary](../data/analysis/summaries/car_bus_0x366_fields.json)).

**While the radar has an ACC target, 0x366 reports that target.** Against the latest `0x235`/`0x237` on an owner drive
(820 frames) the residuals are 0.06 m/s, 0.26 m and 0.14 m, about the quantization of both frames, and 99 % agree in
distance within 1.5 m ([summary](../data/analysis/summaries/target_366_coding.json)).

**It also reports while the ACC frames say "idle"**: 224 of 1,059 reports on owner drive O2 and 8 of 467 on O3, with fresh
(fresh ACC frames, one span of 32 reports over 6.2 s). On O2 the car moves slowly during them (median ego 1.6 m/s, median relative speed −7 m/s); the 61 that match an
object-list track sit a median 4 m to the side, and their speeds correlate at 0.81; these reports are a candidate PCS target (○)
([coverage](../data/analysis/summaries/target_366_coverage.json)).

![0x366 report coverage](img/analysis/target_366_coverage.png)

**The speed is signed.** Over 2,645 consecutive reports of the same target (0.2 s apart, two cars) the report's own range
slope equals the signed speed with slope 1.000 (r 0.92). The eight reports with codes 442-506 close at 20-28 m/s by their own
range, as `code − 512` gives. They are oncoming cars, not the ACC target
([`decode_round3.json`](../data/analysis/summaries/decode_round3.json), [domain](../data/analysis/summaries/target_366_speed_domain.json)).

**Without an ACC target the report carries other objects (◐).** Of 339 reports sent while the ACC target is idle, 43 % are
oncoming (over-ground speed below −2 m/s) and 43 % stationary; 3 % move in ego's direction, and 16 % carry a target number the
ACC target has within 10 s. With an ACC target the report is that target (98 %). It reads as the car-bus collision-target
report: the ACC target when there is one, otherwise the object with the shortest time to collision, with no path
corridor: on 61 such reports that match one object of the object list, it is the shortest-TTC object on 93 % (chance 52 %),
median 3.6 m to the side and 3.1 s away, i.e. oncoming traffic in the next lane. Three quarters of these reports match no
listed object.

It arrives about 90 ms after 0x365. Byte 0 is 0x50 or 0x52, byte 4 bits 3-7 are raw speed / range-dependent flags, and
the low three bits of byte 5 are constant. The profiles read the same target from the 50 Hz ACC target frames.

![0x366 against 0x365](img/analysis/target_366_coding.png)

### 0x343 from the radar (●)

With stock ACC (U1, 21 min) the radar's own command spans −0.52 to +0.20 m/s². It sends `ACC_TYPE` 1 (after `ACC_TYPE` 0 for
its first 0.69 s after power-up) and `ALLOW_LONG_PRESS` 3 on every frame, `MINI_CAR` 1 while it has a lead (5,086 of 5,134 frames), `PERMIT_BRAKING` 1 on 4,971 frames, and `DISTANCE` pulses on button
presses. `RADAR_DIRTY`, `ACC_MALFUNCTION`, `ACC_CUT_IN` and `CANCEL_REQ` hold 0. openpilot's own `ACC_CONTROL` sends
`ALLOW_LONG_PRESS` 1.
On a second car with a filter board (smartDSU-style) in the radar's car-bus line, the board passes `ACCEL_CMD` and `MINI_CAR` but
forces `ACC_TYPE` 1 and `PERMIT_BRAKING` 1 whenever openpilot is not sending its own 0x343 (73,513 of 73,513 frames on 32 drives);
without the board the same radar sends `PERMIT_BRAKING` 1 on 23-94 % of cruise-on frames per drive. The owner's board passes both
bits as the radar sends them (`ACC_TYPE` 0 for the radar's first 22-23 frames on all 42 starts, `PERMIT_BRAKING` 0 on 12,206 of
12,339 frames before openpilot takes over), so the forcing belongs to that board's firmware, not to every filter.
**`PERMIT_BRAKING` allows the friction brakes (●).** The car's own feedback shows it: with stock ACC commanding −1.0 m/s² or
stronger, the brake ECU's brakes-on flag (0x320 `BRKON`), the engine ECU's ACC-braking state (0x1D2 `ACC_BRAKING`), the ACC brake
lights (0x3B7) and the brake amount (0xA6) are on for 99.5 % of 48 s with the bit set and for at most 1 % of 18 s with it clear,
and when the radar sets or clears the bit under a held command the brakes apply or release within 0.02-0.12 s. With the bit set
the friction brakes join only below about −0.6 to −0.8 m/s² ([`carbus_feedback.json`](../data/analysis/summaries/carbus_feedback.json)).
With stock ACC commanding −0.3 m/s² or more, the car reaches the
command 0.5 s later with the bit set (−0.83 → −0.86 m/s², 166 s) and only about −0.6 with it clear (−1.01 → −0.61, 32 s): with
the bit clear the car brakes on regeneration and engine drag alone. The radar sets it for 99 % of targets within 20 m, 63 % at
40-60 m and 17 % at 80-100 m, and keeps it for tens of seconds rather than following each command
([`stock_acc_unfiltered.json`](../data/analysis/summaries/stock_acc_unfiltered.json)). Stopped behind a lead with cruise off, U1's command is −0.30 m/s² on 96 % of such cycles. How the command follows the ACC target is in
[10](10_research_directions.md#learn-from-toyotas-own-longitudinal-control)
([`stock_acc_law.json`](../data/analysis/summaries/stock_acc_law.json), [`radar_car_bus_messages.json`](../data/analysis/summaries/radar_car_bus_messages.json)).

### The camera's 0x412 on the dash

0x412 `LKAS_HUD` comes from the front camera, not the radar, so its readings now live with the other Toyota (non-radar) work:
the green LTA icon (`LKAS_STATUS` 2), the lane-line highlight (`BARRIERS`), the three follow-up dots (start bit 38), the dash
photos and the openpilot patches are in
[toyota-openpilot-research: dash LTA display](https://github.com/ds-sebastian/toyota-openpilot-research/blob/main/docs/dash/lta_display.md).

## openpilot longitudinal: filter or disable

For a step-by-step guide to building, patching, wiring, over-CAN flashing, and verifying an ocelot Pro (`smart_dsu`) filter
board, see [toyota-openpilot-research: radar CAN filter guide](https://github.com/ds-sebastian/toyota-openpilot-research/blob/main/docs/radar-can-filter/guide.md).

The radar's car-bus link runs to the gateway, which relays it onto the car bus. The comma harness sits at the camera,
so the radar's 0x343 reaches the powertrain on a path that bypasses the panda. In Toyota's RAV4 topology tables
([kaikozlov/toyota-diagnostics](https://github.com/kaikozlov/toyota-diagnostics), `12770`/`12772`), `Front Radar` and
`Front Camera Module` connect to separate branches of `No. 2 CAN Junction Connector` (Bus 1) feeding the gateway
(`EPS` and `ABS/VSC/TRAC` on Bus 4, `ECM`/`HV` on Bus 2, `Combination Meter` on Bus 5), which explains why intercepting
the camera harness does not block the radar's 0x343. With one 0x343 sender allowed on the
bus, openpilot longitudinal needs one of two setups:

| | radar CAN filter (smartDSU-style) | openpilot's radar disable (alpha long) |
|---|---|---|
| how | a board in the radar's line drops the radar's 0x343 while openpilot sends its own (the second car's board otherwise forces two of its bits, above; the owner's passes them); status message 0x2FF (~51 Hz) lets forks detect it | UDS `28 01 01` to 0x750 / 0x0F switches off the radar's car-bus transmit |
| radar's 0x343 | ends as openpilot's begins (3.487 s / 3.501 s after power-up, O4) | silent |
| PCS / AEB (0x283 / 0x344) | **passed to the car**: the radar's AEB stays in place | **silent**: the radar's PCS / AEB request is off with its car-bus output |
| 0x411 on the dash | the radar's: PCS on | openpilot's `40 20 00 00 10 01 00 00`: PCS off |
| car's reaction | normal (0x320 bit 13 clear) | **0x320 bit 13** set (0x344 stopped, below); PCS OFF lamp; "Pre-Collision System Malfunction" only when nothing replaces 0x411 |
| bus 1 (decoder input) | running | running ([01](01_radar_bus.md#openpilots-radar-disable)) |
| follow-distance wheel button | **reported on 0x2FF** byte 0 bit 7 (below) | no frame carries it (◐) |

**The filter also reports the follow-distance button (●).** The filter's 0x2FF heartbeat (4 bytes, ~51 Hz) is opendbc's `SDSU` message:
byte 0 bit 7 is `FD_BUTTON`, "the follow distance button signal as forwarded by the sdsu". Byte 2 holds opendbc's `STATE` nibble and a
4-bit counter, and byte 3 is the Toyota checksum (on all 679,261 frames of two boards), which reads byte 2 + 5 while bytes 0-1 are
zero. `STATE` reads 3 for the first 0.1-0.4 s after power-up, 0 while the board passes the radar's 0x343, and 5 (opendbc's
`FAULT_TIMEOUT`) from 0.47-0.54 s after the last radar 0x343 it passed: the normal state once openpilot's 0x343 has taken over
(99 drive starts on two boards; on one drive where openpilot's 0x343 never went out, the board kept passing the radar's and `STATE`
stayed 0). Over 663 owner segments (661 carry 0x2FF) the bit rose seven
times, each a 90-210 ms pulse, and every one followed the same chain
([`filter_follow_distance_button.json`](../data/analysis/summaries/filter_follow_distance_button.json)):

| step | time |
|---|---|
| 0x2FF bit 7 rises / falls | = the `carState` `gapAdjustCruise` pressed / released event, within 3 ms |
| FrogPilot / StarPilot step the personality (`leadDistanceBars` 3 → 2 → 1 → 3) | 17-20 ms after release |
| openpilot's own 0x343 `DISTANCE` pulse | 20-177 ms after release |
| car's `PCM_FOLLOW_DISTANCE` (0x1D3) follows, `4 − leadDistanceBars` | 57-227 ms after release |

FrogPilot and StarPilot read the bit when the car reports a smartDSU (0x2FF seen; `SMART_DSU` flag) and not a radar filter announced by
0x2AA (`RADAR_CAN_FILTER`), and on release of the button (not a long press) they set `personality = (personality − 1) % 3`. The upstream
radar-ACC path ignores the wheel button, and sunnypilot's `SDSU` read (source snapshot) sits in a branch that TSS2 cars never reach. The press has no other path to openpilot while it sends 0x343:
with the radar on (second car, stock ACC) it is the radar's own 0x343 `DISTANCE` pulse (5 of 5 presses, the PCM follows 20-40 ms
later), and with the radar switched off over UDS no frame in 26 segments changed with a press (◐: no press is known on that drive).

**What the car sees on a filtered setup (◐).** In 2,420 filtered openpilot-longitudinal segments the radar's 0x344, 0x283, 0x411, 0x365, 0x366 and
0x33E keep arriving after openpilot takes over 0x343, and bit 13 of 0x320 stays clear except around the hand-over
([15](15_aeb_pcs.md#aeb-on-an-unfiltered-radar-line), [`pcs_filtered_setups.json`](../data/analysis/summaries/pcs_filtered_setups.json)).
Independently verified raw rlogs on a third filtered RAV4 (2025 ICE, sunnypilot;
[#275](https://github.com/ds-sebastian/ars510-radar/issues/275),
[`pcs_alarm_third_car.json`](../data/analysis/summaries/pcs_alarm_third_car.json),
[`pcs_alarm_third_car_2.json`](../data/analysis/summaries/pcs_alarm_third_car_2.json),
[`third_car_non_heldout.json`](../data/analysis/summaries/third_car_non_heldout.json),
[`third_car_f0_f6_replay.json`](../data/analysis/summaries/third_car_f0_f6_replay.json),
[`third_car_braking_ics.json`](../data/analysis/summaries/third_car_braking_ics.json)) confirm both the filtered-line
check (`0x320` bit 13 set on 272 of 830,442 frames, 0.033 %, across 715 verified segments; in `F0`–`F6` all 39 of 64,407
and in `B0`–`B7` all 53 of 58,104 set frames occurred in segment 0 hand-overs, with 0 outside segment 0)
and two stock warning-stage PCS alarms reaching the car bus and cluster while openpilot longitudinal was actively braking
(the second stayed `longActive` = True with `brakePressed` = False through the entire alarm; ●, autonomous braking remains unverified, [15](15_aeb_pcs.md#aeb-on-an-unfiltered-radar-line)).

**0x320 bit 13 = "0x344 stopped" (●).** 0x320 (`VSC1S07`) is the gateway's brake-system status to the
driving-support ECU. Its bit 13 (byte 1 bit 5; Toyota name `P2BRXMK`) sets about 0.15 s after the radar's 0x344
(`ACC1F01`) stops and clears on the next 0x320 frame (20 Hz) once 0x344 is back. The presence of 0x344 alone clears it (table below): bit 13 stays clear with 0x344 present whether its `PCSOPR` bit
(16, "PCS operational", 1 in the radar's idle frame) is 1 or 0, and idle 0x283 alone leaves it set.

![0x320 bit 13 during the O5 replay test](img/analysis/pcs_flag_0x344.png)

The test was run on O5, the owner's car, parked in P. Toyota's interface disabled the radar with openpilot's UDS request,
then replayed the radar's idle frames from openpilot in 15 s phases:

| on the car bus (O5) | 0x320 frames with bit 13 clear / set |
|---|---|
| radar's own messages | 2,713 / 1 |
| radar silent, replay off | 0 / 1,906 |
| idle 0x283 only | 0 / 307 |
| idle 0x344 (`PCSOPR` 1) | 306 / 0 |
| idle 0x344 with `PCSOPR` 0 | 305 / 1 |
| 0x283 + 0x344, `PCSOPR` 1 / 0 | 305 / 1, 305 / 1 |

The single set frames are each the last frame of a phase, 0.15 s after 0x344 stopped. On U2 (unfiltered, alpha long)
the bit sets 0.17 s after the radar's last car-bus frame and stays set for the whole drive; on U1 and on filtered cars it is clear.

**The dash warning follows the radar's messages (●, O5); 0x411 is the leading candidate for its input (◐).** From about 7 s
after the radar fell silent, the dash showed "Pre-Collision System Malfunction – Visit Your Dealer" with the PCS OFF lamp.
It stayed on in every replay phase (bit 13 clear or set) and cleared by itself once the radar's messages
(including its 0x411) were back. Replaying idle 0x344 therefore satisfies the brake system's link check (bit 13 clear)
while the dash keeps showing that PCS is off, and the radar's PCS brake request stays off.

**The event pair keeps running while the radar is disabled (◐).** On U2 the bus-1 event pair 0x195 / 0x196
([05](05_acc_target_and_support.md#0x195--0x196-event-pair)) became active 6 times (0.1-1.3 s, 4-7 m/s, ACC-target
time to collision 3.6-7.5 s); the state lives on bus 1. On U1 (stock ACC) the 5 comparable short states
left 0x283 / 0x344 / 0x411 idle: the event pair is the radar's threat state, a level below PCS action on the car bus (◐); the PCS brake request
itself travels on the car bus.

## What panda allows openpilot to send

openpilot's Toyota longitudinal TX list (DSU-unplugged TSS-P support) already covers most of these messages:

| message | panda |
|---|---|
| 0x343 | allowed, `ACCEL_CMD` −3.5..+2.0 m/s² |
| 0x344, 0x33E, 0x365, 0x366, 0x411 | allowed with any content (no content check; 0x344 carries the PCS deceleration, pre-fill and brake-assist fields, [15](15_aeb_pcs.md#what-the-pcs-frames-can-request)) |
| 0x283 | allowed with bytes 0-5 zero (the idle frame) |
| 0x494, 0x4FF | outside the TX list |

opendbc's `toyotacan.create_pcs_commands` builds 0x283 + 0x344.


## AEB on an unfiltered radar line

**On the radar-ACC RAV4, stock ACC with openpilot steering leaves the factory PCS path intact.**
With openpilot longitudinal and an unfiltered radar line, the radar's car-bus output stops, including the PCS request
messages. The dash shows "Pre-Collision System Malfunction" and the PCS OFF lamp. The [filtered setups](../data/analysis/summaries/pcs_filtered_setups.json)
preserve the PCS message streams. Automatic brake intervention during openpilot longitudinal remains unverified.

Why the disable takes AEB with it, the recorded stock PCS alarm (U3), how a relay of the radar's own decision would
work, what the dash should show and the recordings that settle the open stages are in [15: AEB and PCS](15_aeb_pcs.md).
