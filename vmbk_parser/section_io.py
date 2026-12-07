# Panasonic KX-NS Call Recording Backup Parser & Packer
# Copyright (c) 2020-present Lans Stranger
# Licensed under the MIT License (see LICENSE file for details)

import os
from pathlib import Path
import struct
from typing import BinaryIO, Optional

from .exceptions import InvalidVmbkError
from .section import VmbkSection
from .utils import (
    pack_bcd_phone,
    pack_padded_str,
    pack_vmbk_datetime,
    unpack_bcd_phone,
    unpack_padded_str,
    unpack_vmbk_datetime,
)


def pack_section_header(section: VmbkSection) -> bytes:
    """Serializes the 292-byte region header into bytes."""
    actual_size = len(section.payload) if section.payload is not None else section.payload_size
    section.payload_size = actual_size

    raw = (
        VmbkSection.MAGIC
        + section.section_flag
        + pack_vmbk_datetime(section.timestamp)
        + section.unknown_0C
        + pack_padded_str(section.filename, 64)
        + struct.pack("<I", section.payload_size)
        + section.unknown_6C
        + pack_bcd_phone(section.incoming_phone, 16)
        + section.unknown_E0
        + struct.pack("B", section.call_type)
        + pack_bcd_phone(section.outgoing_phone, 16)
        + pack_bcd_phone(section.local_phone, 16)
        + section.unknown_115
    )
    assert len(raw) == VmbkSection.HEADER_SIZE
    return raw


def read_section_from_stream(
    stream: BinaryIO,
    encoding: str = "utf-8",
    lazy: bool = True,
    source_path: Optional[Path] = None,
    file_end_offset: Optional[int] = None,
) -> Optional[VmbkSection]:
    """Reads a single region from the stream. When lazy=True, skips the file payload via seek()."""
    start_offset = stream.tell()
    hdr = stream.read(VmbkSection.HEADER_SIZE)
    if not hdr:
        return None
    if len(hdr) < VmbkSection.HEADER_SIZE:
        raise InvalidVmbkError(
            f"Incomplete region header at offset {hex(start_offset)}: "
            f"{len(hdr)} < {VmbkSection.HEADER_SIZE} bytes"
        )

    if hdr[0x00:0x02] != VmbkSection.MAGIC:
        raise InvalidVmbkError(
            f"Invalid region marker at offset {hex(start_offset)}: {hdr[0x00:0x02]!r}"
        )

    section_flag = hdr[0x02:0x04]
    year, month, day, hour, minute, second = unpack_vmbk_datetime(hdr[0x04:0x0C])
    (payload_size,) = struct.unpack("<I", hdr[0x68:0x6C])
    filename = unpack_padded_str(hdr[0x28:0x68], encoding=encoding)

    if lazy:
        if (
            file_end_offset is not None
            and (start_offset + VmbkSection.HEADER_SIZE + payload_size) > file_end_offset
        ):
            raise InvalidVmbkError(f"Region '{filename}' extends beyond the archive boundaries")
        stream.seek(payload_size, os.SEEK_CUR)
        payload = None
    else:
        payload = stream.read(payload_size)
        if len(payload) < payload_size:
            raise InvalidVmbkError(f"Truncated file payload for '{filename}': expected {payload_size} bytes")

    return VmbkSection(
        section_flag=section_flag,
        year=year,
        month=month,
        day=day,
        hour=hour,
        minute=minute,
        second=second,
        unknown_0C=hdr[0x0C:0x28],
        filename=filename,
        payload_size=payload_size,
        unknown_6C=hdr[0x6C:0xD0],
        incoming_phone=unpack_bcd_phone(hdr[0xD0:0xE0]),
        unknown_E0=hdr[0xE0:0xF4],
        call_type=hdr[0xF4],
        outgoing_phone=unpack_bcd_phone(hdr[0xF5:0x105]),
        local_phone=unpack_bcd_phone(hdr[0x105:0x115]),
        unknown_115=hdr[0x115:0x124],
        payload=payload,
        offset=start_offset,
        _source_path=source_path,
    )


def copy_section_payload_to_stream(
    section: VmbkSection,
    out_stream: BinaryIO,
    chunk_size: int = 65536,
) -> None:
    """Streams the region payload to the output stream without loading it into RAM."""
    if section.payload is not None:
        out_stream.write(section.payload)
        return

    if section._source_path is None or section.payload_size == 0:
        return

    remaining = section.payload_size
    with section._source_path.open("rb") as src_f:
        src_f.seek(section.payload_start)
        while remaining > 0:
            chunk = src_f.read(min(chunk_size, remaining))
            if not chunk:
                raise InvalidVmbkError(f"Unexpected end of data while reading '{section.filename}'")
            out_stream.write(chunk)
            remaining -= len(chunk)
