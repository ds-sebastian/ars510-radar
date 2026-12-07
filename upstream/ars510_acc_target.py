"""Toyota / Continental ARS510 front radar (RAV4 2022+, fwdRadar 8821F0R03100): the car Toyota's ACC follows.

Besides its raw object list (0x80, one record over 106 frames), the radar sends the one target its own ACC acts on
(ACC_TARGET_1 / ACC_TARGET_2 in toyota_tss2_ars510.dbc, the cycle clock in ACC_TARGET_3): a converged, in-path track chosen by the radar's tracker, with
distance, lateral position, closing speed and an ID that changes when the radar switches targets. Toyota's ACC acts on
this target alone. This interface publishes that target as openpilot's only radar point; radard matches it to the
camera's lead as for any radar, and every other car comes from the camera. The frames repeat at 50 Hz; a report goes out
once per 60 ms radar cycle, when the radar's cycle clock (ACC_TARGET_3) advances, with or without a target. Standalone
form of the radar_interface.py change in ars510-radar's upstream/opendbc_ars510.patch (whose fault-flag check the installer
applies in openpilot/ars510_radar_interface.py), plus one guard the patch leaves out:
LAT_DIST holds the low 12 bits of the radar's 13-bit lateral distance, so a target more than 20.95 m to the left (in turns
and at junctions) reads 40.96 m too far right; the frame's check byte tells when, and the 40.96 m is added back. docs/17
("The ACC target alone") has the evidence.
"""
from opendbc.can import CANParser
from opendbc.car.structs import RadarData
from opendbc.car.interfaces import RadarInterfaceBase

RADAR_DBC = "toyota_tss2_ars510"
# ACC_TARGET_2's CHECK_BYTE is a CRC-8 over the frame's signals, linear in the payload bits: one column per bit (byte 1
# bit 7 first) and a constant 0xFE (docs/05). When LAT_DIST has wrapped, the remainder is the hidden 13th bit's column 0x14.
LAT_CHECK = bytes.fromhex("0f89ca6599c261be5fa1de6fb9d269ba5d0a058c46239fc1ee77b5d46a35944a259c4e279dc06030180c06038f272c2eefef9898771d3a74")
LAT_WRAP_M = 40.96


def lat_dist_wrapped(dat: bytes) -> bool:
  crc = 0xFE ^ dat[0]
  for i, column in enumerate(LAT_CHECK):
    crc ^= column if dat[1 + i // 8] >> (7 - i % 8) & 1 else 0
  return crc == 0x14


class RadarInterface(RadarInterfaceBase):
  def __init__(self, CP, *args, **kwargs):  # forks pass more (sunnypilot: CP_SP)
    super().__init__(CP, *args, **kwargs)
    self.rcp = CANParser(RADAR_DBC, [("ACC_TARGET_1", 50), ("ACC_TARGET_2", 50), ("ACC_TARGET_3", 50)], 1)
    self.trigger_msg = 0x239  # ACC_TARGET_3, the last of the ACC target frames, carries the radar's cycle clock
    self.updated_messages = set()
    self.cycle = 0
    self.lat_wrapped = False
    self.target_id = None  # the radar's TARGET_ID of the published track, to tell a new target from the same one
    self.track = 0  # published trackId: a new one for each new target, as the radar's 6-bit TARGET_ID is reused

  def update(self, can_strings):
    self.updated_messages.update(self.rcp.update(can_strings))
    for _, frames in can_strings:  # CANParser keeps signals, not the payload the check byte covers
      for address, dat, src in frames:
        if address == 0x237 and src == 1 and len(dat) == 8:
          self.lat_wrapped = lat_dist_wrapped(dat)
    if self.trigger_msg not in self.updated_messages:
      return None
    updated, self.updated_messages = self.updated_messages, set()
    cycle = self.rcp.vl["ACC_TARGET_3"]["TIMESTAMP"]
    if cycle == self.cycle:  # the frames repeat at 50 Hz: one report per 60 ms radar cycle
      return None
    if self.rcp.can_valid and not {0x235, 0x237} <= updated:
      return None  # wait for this cycle's ACC_TARGET_1 / 2; they repeat every 20 ms
    self.cycle = cycle

    ret = RadarData()
    target, position = self.rcp.vl["ACC_TARGET_1"], self.rcp.vl["ACC_TARGET_2"]
    if not self.rcp.can_valid:
      ret.errors.canError = True
    elif target["STATE"] == 5 and position["PRESENT"]:  # 1 = idle, with every field zero
      if int(target["TARGET_ID"]) != self.target_id:  # a new target, or the same ID after a cycle without one
        self.target_id = int(target["TARGET_ID"])
        self.track += 1
      pt = RadarData.RadarPoint()
      pt.trackId = self.track
      pt.dRel = position["LONG_DIST"]
      pt.yRel = position["LAT_DIST"] + LAT_WRAP_M * self.lat_wrapped
      pt.vRel = target["REL_SPEED"]
      ret.points = [pt]  # assigned as a list: forks with capnp-backed structs (sunnypilot) take list assignment only
    if not ret.points:
      self.target_id = None
    return ret
