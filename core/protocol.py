"""
core/protocol.py — wire format shared with the ESP32 acquisition firmware.

Packet layout (little-endian), 23 bytes total:

    [0xAA][0xAA][uint32 timestamp_us][int16 x 8 channels][uint8 checksum]

Keep this in sync with the `EMGPacket` struct in the .ino sketch — if one
side changes, the other must change with it. There is no version byte in
the current protocol; if the firmware's packet layout changes, bump
PACKET_SIZE/the struct format here and update both at the same time.
"""

from __future__ import annotations

import struct
from typing import List, Tuple

SYNC_BYTES = b"\xAA\xAA"
NUM_CHANNELS = 8

# sync(2) + timestamp_us(4) + channels(8 x 2) + checksum(1)
PACKET_SIZE = 2 + 4 + (NUM_CHANNELS * 2) + 1  # 23

# Struct for everything between the sync bytes and the checksum byte:
# uint32 timestamp + 8x int16 channels.
_BODY_STRUCT = struct.Struct("<I8h")


class ChecksumError(ValueError):
    """Raised when a packet's checksum byte doesn't match its body."""


def compute_checksum(body: bytes) -> int:
    """XOR-fold checksum over the packet body (timestamp + channels)."""
    checksum = 0
    for byte in body:
        checksum ^= byte
    return checksum


def decode_packet(packet: bytes) -> Tuple[int, List[int]]:
    """
    Decode one full 23-byte packet (including sync bytes) into
    (timestamp_us, [ch1..ch8]).

    Raises ValueError on malformed input, ChecksumError on a checksum
    mismatch (both indicate a resync is needed by the caller).
    """
    if len(packet) != PACKET_SIZE:
        raise ValueError(f"expected {PACKET_SIZE} bytes, got {len(packet)}")
    if packet[:2] != SYNC_BYTES:
        raise ValueError("bad sync bytes")

    body = packet[2:22]
    checksum = packet[22]
    if compute_checksum(body) != checksum:
        raise ChecksumError("checksum mismatch")

    timestamp_us, *channels = _BODY_STRUCT.unpack(body)
    return timestamp_us, channels


def encode_packet(timestamp_us: int, channels: List[int]) -> bytes:
    """
    Encode a packet — mainly useful for the hardware mock / synthetic
    EMG generator mentioned in SKILL.md §2 ("Hardware Mocking") and for
    unit tests, so tests don't need a real board to exercise decode_packet.
    """
    if len(channels) != NUM_CHANNELS:
        raise ValueError(f"expected {NUM_CHANNELS} channel values, got {len(channels)}")
    body = _BODY_STRUCT.pack(timestamp_us, *channels)
    checksum = compute_checksum(body)
    return SYNC_BYTES + body + bytes([checksum])
