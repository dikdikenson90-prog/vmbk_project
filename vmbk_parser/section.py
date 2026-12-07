# Panasonic KX-NS Call Recording Backup Parser & Packer
# Copyright (c) 2020-present Lans Stranger
# Licensed under the MIT License (see LICENSE file for details)

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import ClassVar, Optional

from .exceptions import InvalidVmbkError


class CallDirection(Enum):
    """Call direction."""
    OUTGOING = "outgoing"  # 253 (0xFD)
    INCOMING = "incoming"  # 252 (0xFC)
    LOCAL = "local"        # Any other value


@dataclass
class VmbkSection:
    """Model of a region (call recording) inside a VMBK container."""
    MAGIC: ClassVar[bytes] = b"\x80\x00"                 # 0x00..0x01 (2 byte)
    HEADER_SIZE: ClassVar[int] = 0x124                   # 292 bytes (0x00..0x123)

    section_flag: bytes = b"\x00\x00"                    # 0x02..0x03 (2 byte — Region marker)
    year: int = 2026                                     # 0x04..0x06 (3 byte)
    month: int = 11                                      # 0x07     (1 byte)
    day: int = 19                                        # 0x08     (1 byte)
    hour: int = 14                                       # 0x09     (1 byte)
    minute: int = 0                                      # 0x0A     (1 byte)
    second: int = 0                                      # 0x0B     (1 byte)
    unknown_0C: bytes = b"\x00" * 28                     # 0x0C..0x27 (28 bytes)
    filename: str = ""                                   # 0x28..0x67 (64 bytes)
    payload_size: int = 0                                # 0x68..0x6B (4 bytes, uint32 LE)
    unknown_6C: bytes = b"\x00" * 100                    # 0x6C..0xCF (100 bytes)
    incoming_phone: str = ""                             # 0xD0..0xDF (16 bytes, BCD)
    unknown_E0: bytes = b"\x00" * 20                     # 0xE0..0xF3 (20 bytes)
    call_type: int = 0                                   # 0xF4     (1 byte)
    outgoing_phone: str = ""                             # 0xF5..0x104(16 bytes, BCD)
    local_phone: str = ""                                # 0x105..0x114(16 bytes, BCD)
    unknown_115: bytes = (b"\x00" * 12) + (b"\xff" * 3)  # 0x115..0x123(15 bytes)
    payload: Optional[bytes] = None                      # 0x124..   (None in lazy-mode)
    offset: int = 0                                      # Region offset from the start of the archive

    _source_path: Optional[Path] = field(default=None, repr=False, compare=False)
    _source_offset: Optional[int] = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        self.section_flag = self.section_flag.ljust(2, b"\x00")[:2]
        self.unknown_0C = self.unknown_0C.ljust(28, b"\x00")[:28]
        self.unknown_6C = self.unknown_6C.ljust(100, b"\x00")[:100]
        self.unknown_E0 = self.unknown_E0.ljust(20, b"\x00")[:20]
        self.unknown_115 = self.unknown_115.ljust(15, b"\xff")[:15]
        if self.payload is not None:
            self.payload_size = len(self.payload)

    @property
    def is_loaded(self) -> bool:
        return self.payload is not None

    @property
    def payload_start(self) -> int:
        """Offset of the first byte of the file payload relative to the start of the VMBK for f.seek()."""
        if self._source_offset is not None:
            return self._source_offset
        return self.offset + self.HEADER_SIZE

    @property
    def payload_offset(self) -> int:
        return self.payload_start

    @property
    def call_direction(self) -> CallDirection:
        if self.call_type == 253:
            return CallDirection.OUTGOING
        if self.call_type == 252:
            return CallDirection.INCOMING
        return CallDirection.LOCAL

    @property
    def call_direction_label(self) -> str:
        return {
            CallDirection.OUTGOING: "Outgoing",
            CallDirection.INCOMING: "Incoming",
            CallDirection.LOCAL: "Local",
        }[self.call_direction]

    @property
    def display_incoming_phone(self) -> str:
        return "" if self.call_direction == CallDirection.OUTGOING else self.incoming_phone

    @property
    def display_outgoing_phone(self) -> str:
        return "" if self.call_direction == CallDirection.INCOMING else self.outgoing_phone

    @property
    def timestamp(self) -> datetime:
        return datetime(self.year, self.month, self.day, self.hour, self.minute, self.second)

    @timestamp.setter
    def timestamp(self, dt: datetime) -> None:
        self.year, self.month, self.day = dt.year, dt.month, dt.day
        self.hour, self.minute, self.second = dt.hour, dt.minute, dt.second

    def set_payload(self, data: bytes) -> None:
        self.payload = data
        self.payload_size = len(data)
        self._source_offset = None

    def read_payload(self, cache: bool = False) -> bytes:
        """Loads the file payload from disk (if not already in memory)."""
        if self.payload is not None:
            return self.payload
        if self._source_path is None or self.payload_size == 0:
            return b""

        with self._source_path.open("rb") as f:
            f.seek(self.payload_start)
            data = f.read(self.payload_size)

        if len(data) < self.payload_size:
            raise InvalidVmbkError(
                f"Failed to read payload of '{self.filename}': "
                f"expected {self.payload_size} bytes, got {len(data)} bytes"
            )
        if cache:
            self.payload = data
        return data

    def unload_payload(self) -> None:
        """Frees memory while retaining a reference to the offset in the source file."""
        if self._source_path is not None and self.payload is not None:
            self.payload_size = len(self.payload)
            self.payload = None

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "direction": self.call_direction_label,
            "call_type": self.call_type,
            "section_flag": self.section_flag.hex(" "),
            "incoming_phone": self.display_incoming_phone,
            "outgoing_phone": self.display_outgoing_phone,
            "local_phone": self.local_phone,
            "filename": self.filename,
            "payload_start": hex(self.payload_start),
            "payload_size": self.payload_size,
            "offset": hex(self.offset),
        }
