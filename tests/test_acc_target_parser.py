"""upstream/ars510_acc_target.py (the ACC target alone, docs/17) must publish exactly the decoded ACC target.

opendbc's CANParser is replaced by a small decoder that reads the signals from upstream/toyota_tss2_ars510.dbc, so these
tests also check the DBC against ars510.support. upstream/opendbc_ars510.patch must carry the same files.
"""
from __future__ import annotations

import csv
import gzip
import importlib.util
import re
import sys
import types
from pathlib import Path

import pytest

from ars510.support import acc_check, parse_acc_target
from opendbc_stub import fake_opendbc

REPO = Path(__file__).resolve().parents[1]
DBC_FILE = REPO / "upstream" / "toyota_tss2_ars510.dbc"
SAMPLE = REPO / "data" / "sample" / "highway_acc_anchor_24s.csv.gz"
IDLE_235, IDLE_237 = bytes.fromhex("0061648000000000"), bytes.fromhex("00000000003E8000")  # no target: status 1, bit 10 clear


def _dbc_messages(path: Path) -> dict[str, tuple[int, list]]:
  """name -> (address, [(signal, start, length, big_endian, scale, offset)]) from BO_ / SG_ lines."""
  msgs, cur = {}, None
  for line in path.read_text().splitlines():
    if m := re.match(r"BO_ (\d+) (\w+):", line):
      cur = msgs[m[2]] = (int(m[1]), [])
    elif cur and (m := re.match(r"\s*SG_ (\w+) : (\d+)\|(\d+)@([01])\+ \(([-\d.e]+),([-\d.e]+)\)", line)):
      cur[1].append((m[1], int(m[2]), int(m[3]), m[4] == "0", float(m[5]), float(m[6])))
  return msgs


def _decode(dat: bytes, start: int, length: int, big_endian: bool) -> int:
  if big_endian:  # DBC Motorola start bit = MSB; msb_first counts from bit 7 of byte 0
    msb_first = 8 * (start // 8) + 7 - start % 8
    return (int.from_bytes(dat, "big") >> (64 - msb_first - length)) & ((1 << length) - 1)
  return (int.from_bytes(dat, "little") >> start) & ((1 << length) - 1)


class FakeCANParser:
  """opendbc.can.CANParser for one bus: vl[name][signal], can_valid while every message is younger than 10 periods."""
  def __init__(self, dbc_name, messages, bus):
    assert dbc_name == DBC_FILE.stem and bus == 1
    dbc = _dbc_messages(DBC_FILE)
    self.msgs = {dbc[name][0]: (name, dbc[name][1], 1e9 / freq * 10) for name, freq in messages}
    self.vl = {name: {s[0]: 0.0 for s in dbc[name][1]} for name, _ in messages}
    self.seen, self.now, self.can_valid_reads = {}, 0, 0

  def update(self, strings):
    updated = set()
    for nanos, frames in strings:
      self.now = nanos
      for addr, dat, src in frames:
        if src == 1 and addr in self.msgs and len(dat) == 8:
          name, sigs, _ = self.msgs[addr]
          self.vl[name] = {s: _decode(dat, st, ln, be) * sc + off for s, st, ln, be, sc, off in sigs}
          self.seen[addr] = nanos
          updated.add(addr)
    return updated

  @property
  def can_valid(self):
    self.can_valid_reads += 1
    return all(a in self.seen and self.now - self.seen[a] <= tmo for a, (_, _, tmo) in self.msgs.items())


@pytest.fixture(scope="module")
def mod():
  names = ("opendbc", "opendbc.can", "opendbc.car", "opendbc.car.structs", "opendbc.car.interfaces")
  saved = {k: sys.modules.get(k) for k in names}
  fake = fake_opendbc()
  fake["opendbc.car.structs"] = fake["opendbc.car"].structs
  fake["opendbc.can"] = types.SimpleNamespace(CANParser=FakeCANParser)
  sys.modules.update(fake)
  try:
    spec = importlib.util.spec_from_file_location("ars510_acc_target", REPO / "upstream" / "ars510_acc_target.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    yield m
  finally:
    for k, v in saved.items():
      if v is None:
        sys.modules.pop(k, None)
      else:
        sys.modules[k] = v


def clock(us: int) -> bytes:
  """0x239 with the radar's cycle clock (ACC_TARGET_3 TIMESTAMP, Motorola start bit 26, 32 bits)."""
  return (us << 3).to_bytes(8, "big")


def test_publishes_the_decoded_acc_target_once_per_radar_cycle(mod):
  # the bundled sample has no 0x239: its clock is added here, advancing every third 0x237 (60 ms), as on the car
  ri, last, reports, points, n237 = mod.RadarInterface(None), {}, 0, 0, 0
  prev = None  # (radar TARGET_ID, published trackId) of the last report with a point
  for row in csv.DictReader(gzip.open(SAMPLE, "rt")):
    t, bus, addr, dat = float(row["t_s"]), int(row["bus"]), int(row["address"], 0), bytes.fromhex(row["data_hex"])
    frames = [(addr, dat, bus)]
    if bus == 1 and addr in (0x235, 0x237):
      last[addr] = dat
    if bus == 1 and addr == 0x237:
      frames.append((0x239, clock(60000 * (1 + n237 // 3)), 1))
      n237 += 1
    out = ri.update([(int(t * 1e9), frames)])
    if out is None:
      continue
    reports += 1
    want = parse_acc_target(last[0x235], last[0x237]) if len(last) == 2 else None
    assert (want is None) == (not out.points)
    if want is None:
      prev = None
    else:
      (p,) = out.points
      points += 1
      # the same track while the radar keeps its TARGET_ID, a new one (never reused) when it changes
      assert (p.trackId == prev[1]) if prev and prev[0] == want.target_id else (prev is None or p.trackId > prev[1])
      prev = (want.target_id, p.trackId)
      assert (p.dRel, p.yRel, p.vRel) == pytest.approx((want.d_rel, want.y_rel, want.v_rel), abs=1e-9)
  assert reports == -(-n237 // 3) and points > 0.99 * reports  # one report per radar cycle


def test_no_target_reports_keep_coming_and_a_silent_radar_publishes_nothing(mod):
  ri = mod.RadarInterface(None)
  outs = [ri.update([(int(i * 2e7), [(0x235, IDLE_235, 1), (0x237, IDLE_237, 1), (0x239, clock(60000 * (1 + i // 3)), 1)])])
          for i in range(30)]
  outs = [o for o in outs if o is not None]
  assert len(outs) == 10 and all(o.points == [] and not o.errors.canError for o in outs)  # no target: empty reports, no error
  assert all(ri.update([(int(1e9 + i * 1e7), [(0x100, bytes(8), 0)])]) is None for i in range(100))


WRAPPED_237, PRESENT_235 = bytes.fromhex("AD026580F2E8C550"), bytes.fromhex("EA056C81CBDFAA1B")  # recorded; LAT_DIST reads -19.70 m


def test_a_wrapped_lat_dist_is_published_40_96_m_further_left(mod):
  ri = mod.RadarInterface(None)
  (p,) = ri.update([(int(6e7), [(0x235, PRESENT_235, 1), (0x237, WRAPPED_237, 1), (0x239, clock(60000), 1)])]).points
  assert p.yRel == pytest.approx(-19.70 + 40.96) and p.dRel == pytest.approx(30.675)


def test_the_wrap_check_matches_the_decoders_check_byte_on_every_bundled_frame(mod):
  frames = [bytes.fromhex(r["data_hex"]) for path in sorted((REPO / "data" / "sample").glob("*.csv.gz"))
            for r in csv.DictReader(gzip.open(path, "rt")) if r["bus"] == "1" and int(r["address"], 16) == 0x237]
  lvl6_rev = bytes.fromhex("D6 B0 52 BF C9 1A B4 60")
  lvl6_off = bytes.fromhex("EC 95 2F B6 19 1A B9 E0")
  wrap_f6 = bytes.fromhex("2E 35 C8 14 92 17 DD 50")
  startup = bytes.fromhex("00 0F FF FF FF FF FF F8")
  frames.extend([WRAPPED_237, lvl6_rev, lvl6_off, wrap_f6, startup])
  assert len(frames) > 1000
  assert all(mod.lat_dist_wrapped(d) == (acc_check(0x237, d) == "wrapped") for d in frames)
  assert mod.lat_dist_wrapped(wrap_f6) is True
  assert all(mod.lat_dist_wrapped(d) is False for d in (lvl6_rev, lvl6_off, startup))


def test_opendbc_patch_carries_the_full_dbc_and_matches_counters():
  patch = (REPO / "upstream" / "opendbc_ars510.patch").read_text()
  body = patch.split("+++ b/opendbc/dbc/toyota_tss2_ars510.dbc\n", 1)[1].split("\ndiff --git", 1)[0]
  assert [line[1:] for line in body.splitlines() if line.startswith("+")] == (REPO / "upstream" / "toyota_tss2_ars510.dbc").read_text().splitlines()
  assert "dbc_dict('toyota_nodsu_pt_generated', 'toyota_tss2_ars510')" in patch
  for line in ("('ACC_TARGET_3', 50)", "clock = rcp.vl['ACC_TARGET_3']",
               "if target['STATE'] == 5 and position['PRESENT']:", "('EVENT_STATE', float('nan'))",
               "can_valid = rcp.can_valid",
               "if can_valid and not (target['COUNTER'] == position['COUNTER'] == clock['COUNTER']):",
               "self.track_id += 1", "self.pts = {target_id: RadarData.RadarPoint(trackId=self.track_id)}",
               "rcp.vl['EVENT_STATE']['RADAR_FAULT']", "elif self.ars510_fault_cycles >= 2:"):
    assert line in patch, line
  assert "carstate.py" not in patch
  src = (REPO / "upstream" / "ars510_acc_target.py").read_text()
  assert '("ACC_TARGET_3", 50)' in src and 'self.rcp.vl["ACC_TARGET_3"]["TIMESTAMP"]' in src


def test_track_ids_are_not_reused_and_a_cycle_waits_for_its_own_position_frame(mod):
  def frames(k, present=True, target_id=7, dist=40.0, counter=0, drop=()):
    f235 = bytearray(PRESENT_235); f237 = bytearray(WRAPPED_237)
    f235[7] = (f235[7] & 0xC0) | target_id
    if not present:
      f235[1] = (f235[1] & 0xF0) | 1
    return [(a, bytes(d), 1) for a, d in ((0x235, f235), (0x237, f237), (0x239, clock(60000 * k))) if a not in drop]
  ri = mod.RadarInterface(None)
  ids = []
  for k, (present, tid) in enumerate([(True, 7)] * 2 + [(False, 7)] + [(True, 7)] * 2 + [(True, 9)] * 2):
    reads_before = ri.rcp.can_valid_reads
    out = ri.update([(int((k + 1) * 6e7), frames(k, present, tid))])
    assert ri.rcp.can_valid_reads - reads_before == 1  # can_valid mutates can_invalid_cnt in opendbc: read at most once
    ids.append(out.points[0].trackId if out.points else None)
  assert ids[0] == 0 and ids[0] == ids[1] and ids[2] is None and ids[3] == ids[4] and ids[5] == ids[6]
  assert len({ids[0], ids[3], ids[5]}) == 3
  assert ri.update([(int(8 * 6e7), frames(7, drop=(0x237,)))]) is None  # new clock, no ACC_TARGET_2 yet
  assert ri.update([(int(8 * 6e7 + 2e7), frames(7))]).points  # the 20 ms repeat publishes the cycle
