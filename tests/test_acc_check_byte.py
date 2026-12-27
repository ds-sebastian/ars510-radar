"""ACC target check byte (0x235 / 0x237 / 0x239): CRC-8 0x1D over the serialized signals, stored as a linear table."""
import csv
import gzip
from pathlib import Path

from ars510.support import acc_check, parse_0x366, parse_acc_target

SAMPLES = sorted((Path(__file__).resolve().parents[1] / "data" / "sample").glob("*.csv.gz"))


def _acc_frames():
  for path in SAMPLES:
    for row in csv.DictReader(gzip.open(path, "rt")):
      address = int(row["address"], 16)
      if row["bus"] == "1" and address in (0x235, 0x237, 0x239):
        yield address, bytes.fromhex(row["data_hex"])


def test_every_bundled_acc_frame_passes():
  results = [acc_check(a, d) for a, d in _acc_frames()]
  assert len(results) > 1000
  assert all(r in ("ok", "wrapped") for r in results)


def test_a_flipped_bit_fails():
  for address, data in list(_acc_frames())[:300]:
    for byte in range(8):
      bad = bytearray(data); bad[byte] ^= 0x10
      assert acc_check(address, bytes(bad)) == "bad"


def test_wrapped_lateral_fields():
  # LAT_SPEED (0x235) / LAT_DIST (0x237) one bit wider inside the radar: the check byte carries the hidden bit
  assert acc_check(0x235, bytes.fromhex("9DF56E81CBE8001B")) == "wrapped"
  assert acc_check(0x237, bytes.fromhex("AD026580F2E8C550")) == "wrapped"
  assert acc_check(0x235, bytes.fromhex("EA056C81CBDFAA1B")) == "ok"


def test_other_addresses_are_not_checked():
  assert acc_check(0x23B, bytes(3)) is None and acc_check(0x235, bytes(7)) is None


def test_0x366_target_id_and_pcs_alarm():
  t = parse_0x366(bytes.fromhex("50043492300200"))  # recorded during the U3 PCS alarm
  assert t is not None and t.pcs_alarm and t.target_id == 6
  t = parse_0x366(bytes.fromhex("5000341B301200"))  # same target, no alarm
  assert t is not None and not t.pcs_alarm and t.target_id == 6


def test_target_id_is_six_bits_and_its_top_bit_has_its_own_column():
  # a C-HR 2021 radar (8821FF410300) frame with track number 32: byte 7 bit 5 set alone, which the RAV4 radars never sent
  # (bits 7-5 of byte 7 were 000 with a target and 111 idle), so only the three columns' sum was known before
  chr_frame = bytes.fromhex("116569820B347D20")
  assert acc_check(0x235, chr_frame) == "ok"
  assert parse_acc_target(chr_frame, bytes.fromhex("AD026580F2E8C550")).target_id == 32


def test_0x237_flag_columns_level_6_and_startup_sentinel():
  from ars510.support import ACC_CHECK_237

  # F1/seg0 reversing: PRESENT=1, IN_PATH=0, CANDIDATE=0, IN_PATH_LEVEL=6 (b6 low 3 bits = 100, b7 = 0x60)
  for hx in ("D6 B0 52 BF C9 1A B4 60", "F0 C0 52 BF C9 1A B4 60", "95 D0 52 BF C9 1A B4 60"):
    assert acc_check(0x237, bytes.fromhex(hx)) == "ok"
  lvl6 = parse_acc_target(bytes.fromhex("74 B5 60 80 CB 24 03 03"), bytes.fromhex("D6 B0 52 BF C9 1A B4 60"))
  assert lvl6 is not None and lvl6.in_path is False and lvl6.in_path_level == 6 and abs(lvl6.d_rel - 4.125) < 1e-9

  # F6/seg26 off-list coasting: PRESENT=0, IN_PATH=1, CANDIDATE=1, IN_PATH_LEVEL=6 (b6 low 3 bits = 001, b7 = 0xE0)
  off_list = bytes.fromhex("EC 95 2F B6 19 1A B9 E0")
  assert acc_check(0x237, off_list) == "ok"
  assert parse_acc_target(bytes.fromhex("00 95 6B 73 AB 24 37 14"), off_list) is None

  # B2/seg00 reversing dropout (P=0, I=1, C=1, L=6) and B2/seg12 neutral handoff / dropout (L=6)
  assert acc_check(0x237, bytes.fromhex("84 50 87 BE 11 1A C1 E0")) == "ok"
  assert acc_check(0x237, bytes.fromhex("78 80 2B C3 81 2A EC 60")) == "ok"
  assert acc_check(0x237, bytes.fromhex("CC 60 9B 3D E1 12 A9 E0")) == "ok"

  # F6/seg23 wrapped LAT_DIST (third car) and un-CRC'd power-up sentinel (remainder 0x13, matching 0x23B's 00 0f ff)
  assert acc_check(0x237, bytes.fromhex("2E 35 C8 14 92 17 DD 50")) == "wrapped"
  assert acc_check(0x237, bytes.fromhex("00 0F FF FF FF FF FF F8")) == "bad"

  # Verify ACC_CHECK_237 bits 0..52, constant 0xFE, and wrap term 0x14 match exact 10-byte SAE J1850 CRC-8
  def crc8_j1850(buf: bytes) -> int:
    crc = 0xFF
    for byte in buf:
      crc ^= byte
      for _ in range(8):
        crc = ((crc << 1) ^ 0x1D) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc ^ 0xFF

  def ser_crc(dat: bytes, lat_hi: int = 0) -> int:
    bits = int.from_bytes(dat[1:], "big")
    counter = (bits >> 52) & 0xF
    long_dist = (bits >> 39) & 0x1FFF
    lat_dist = ((bits >> 27) & 0xFFF) | (lat_hi << 12)
    trk_a = (bits >> 19) & 0xFF
    trk_b = (bits >> 11) & 0xFF
    flags = (bits >> 3) & 0xFF
    return crc8_j1850(bytes([0x00, counter, long_dist >> 8, long_dist & 0xFF, lat_dist >> 8, lat_dist & 0xFF,
                             trk_a, trk_b, flags, 0x00]))

  const, wrap, cols = ACC_CHECK_237
  base = crc8_j1850(bytes(10))
  assert const == base == 0xFE
  assert wrap == (ser_crc(bytes(8), lat_hi=1) ^ base) == 0x14
  for i in range(53):
    probe = bytes([0]) + (1 << (55 - i)).to_bytes(7, "big")
    assert cols[i] == (ser_crc(probe) ^ base), i

