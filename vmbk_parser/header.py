# Panasonic KX-NS Call Recording Backup Parser & Packer
# Copyright (c) 2020-present Lans Stranger
# Licensed under the MIT License (see LICENSE file for details)

from dataclasses import dataclass
import struct
from typing import ClassVar

from .exceptions import InvalidVmbkError


@dataclass
class VmbkHeader:
    """Main header of the VMBK file (exactly 0x34 / 52 bytes)."""
    MAGIC: ClassVar[bytes] = b"VMBK"
    FORMAT: ClassVar[str] = "<4s4s4s4s4s24s4s4s"
    SIZE: ClassVar[int] = 0x34                  # 52 bytes (0x00..0x33)
    FILE_SIZE_FIELD_BYTES: ClassVar[int] = 24   # 8 bytes (uint64 LE) + 16 bytes (0xFF)
    SIZE_OFFSET: ClassVar[int] = 0x18           # Difference between the actual size and file_size_vmbk (24 bytes)

    unknown_04: bytes = b"\x00" * 4             # 0x04..0x07 (4 bytes)
    unknown_08: bytes = b"\x00" * 4             # 0x08..0x0B (4 bytes)
    unknown_0C: bytes = b"\x00" * 4             # 0x0C..0x0F (4 bytes)
    unknown_10: bytes = b"\x00" * 4             # 0x10..0x13 (4 bytes)
    file_size_vmbk: int = SIZE - SIZE_OFFSET    # 0x14..0x2B (24 bytes: File size minus 24 bytes)
    unknown_2C: bytes = b"\x00" * 4             # 0x2C..0x2F (4 bytes)
    unknown_30: bytes = b"\x00" * 4             # 0x30..0x33 (4 bytes)

    def __post_init__(self) -> None:
        assert struct.calcsize(self.FORMAT) == self.SIZE
        self.unknown_04 = self.unknown_04.ljust(4, b"\x00")[:4]
        self.unknown_08 = self.unknown_08.ljust(4, b"\x00")[:4]
        self.unknown_0C = self.unknown_0C.ljust(4, b"\x00")[:4]
        self.unknown_10 = self.unknown_10.ljust(4, b"\x00")[:4]
        self.unknown_2C = self.unknown_2C.ljust(4, b"\x00")[:4]
        self.unknown_30 = self.unknown_30.ljust(4, b"\x00")[:4]

    @property
    def expected_disk_size(self) -> int:
        """Actual file size on disk accounting for the 24-byte offset."""
        return self.file_size_vmbk + self.SIZE_OFFSET

    @classmethod
    def _pack_file_size(cls, size: int) -> bytes:
        if size < 0 or size >= (1 << 64):
            raise ValueError(f"Invalid size in header: {size}")
        return struct.pack("<Q", size).ljust(cls.FILE_SIZE_FIELD_BYTES, b"\xff")

    @classmethod
    def _unpack_file_size(cls, raw: bytes) -> int:
        raw_24 = raw[: cls.FILE_SIZE_FIELD_BYTES]
        if raw_24[4:8] == b"\xff\xff\xff\xff":
            (size_32,) = struct.unpack("<I", raw_24[:4])
            return size_32
        (size_64,) = struct.unpack("<Q", raw_24[:8])
        return size_64

    def to_bytes(self) -> bytes:
        return struct.pack(
            self.FORMAT,
            self.MAGIC,
            self.unknown_04,
            self.unknown_08,
            self.unknown_0C,
            self.unknown_10,
            self._pack_file_size(self.file_size_vmbk),
            self.unknown_2C,
            self.unknown_30,
        )

    @classmethod
    def from_bytes(cls, data: bytes) -> "VmbkHeader":
        if len(data) < cls.SIZE:
            raise InvalidVmbkError(f"Main header is too short: {len(data)} < {cls.SIZE} bytes")
        magic, u04, u08, u0C, u10, raw_size_block, u2C, u30 = struct.unpack(
            cls.FORMAT, data[: cls.SIZE]
        )
        if magic != cls.MAGIC:
            raise InvalidVmbkError(f"Invalid file signature: {magic!r}")
        return cls(
            unknown_04=u04,
            unknown_08=u08,
            unknown_0C=u0C,
            unknown_10=u10,
            file_size_vmbk=cls._unpack_file_size(raw_size_block),
            unknown_2C=u2C,
            unknown_30=u30,
        )
