# Panasonic KX-NS Call Recording Backup Parser & Packer
# Copyright (c) 2020-present Lans Stranger
# Licensed under the MIT License (see LICENSE file for details)

from datetime import datetime
import struct
from typing import Tuple


def pack_padded_str(value: str, size: int, encoding: str = "utf-8") -> bytes:
    """Packs a string into a fixed-size buffer: <string> + 0x00 + 0xFF padding."""
    encoded = value.encode(encoding)[: size - 1]
    return (encoded + b"\x00").ljust(size, b"\xff")


def unpack_padded_str(raw: bytes, encoding: str = "utf-8") -> str:
    """Extracts a string from the buffer, truncating at the first 0x00 or 0xFF byte."""
    end_idx = len(raw)
    for i, byte in enumerate(raw):
        if byte in (0x00, 0xFF):
            end_idx = i
            break
    return raw[:end_idx].decode(encoding, errors="replace")


def pack_bcd_phone(phone: str, size: int = 16) -> bytes:
    """
    Packs a phone number into BCD format (2 digits per byte) with 0xFF padding.
    Example: '904488' -> b'\\x90\\x44\\x88\\xff...'
    """
    nibble_map = {str(d): d for d in range(10)}
    nibble_map.update({"*": 0xA, "#": 0xB, "+": 0xC})

    nibbles = [nibble_map[ch] for ch in phone.strip() if ch in nibble_map]
    nibbles = nibbles[: size * 2]

    result = bytearray()
    for i in range(0, len(nibbles), 2):
        high = nibbles[i]
        low = nibbles[i + 1] if (i + 1) < len(nibbles) else 0xF
        result.append((high << 4) | low)

    return bytes(result).ljust(size, b"\xff")


def unpack_bcd_phone(raw: bytes) -> str:
    """
    Decodes a phone number from BCD format, stopping at a 0xF nibble.
    Example: b'\\x90\\x44\\x88\\xff\\xff' -> '904488'
    """
    rev_map = {d: str(d) for d in range(10)}
    rev_map.update({0xA: "*", 0xB: "#", 0xC: "+"})

    digits = []
    for byte in raw:
        high = (byte >> 4) & 0x0F
        low = byte & 0x0F

        if high == 0xF:
            break
        if high in rev_map:
            digits.append(rev_map[high])

        if low == 0xF:
            break
        if low in rev_map:
            digits.append(rev_map[low])

    return "".join(digits)


def pack_vmbk_datetime(dt: datetime) -> bytes:
    """Encodes date and time into 8 bytes in VMBK format (>BHBBBBB)."""
    return struct.pack(
        ">BHBBBBB",
        dt.year // 1000,
        dt.year % 1000,
        dt.month,
        dt.day,
        dt.hour,
        dt.minute,
        dt.second,
    )


def unpack_vmbk_datetime(raw: bytes) -> Tuple[int, int, int, int, int, int]:
    """Decodes 8 bytes of VMBK date and time into a (year, month, day, hour, minute, second) tuple."""
    millennium, year_part, month, day, hour, minute, second = struct.unpack(">BHBBBBB", raw[:8])
    return millennium * 1000 + year_part, month, day, hour, minute, second
