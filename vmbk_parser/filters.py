# Panasonic KX-NS Call Recording Backup Parser & Packer
# Copyright (c) 2020-present Lans Stranger
# Licensed under the MIT License (see LICENSE file for details)

from datetime import datetime
from typing import Iterable, List, Optional, Set, Tuple

from .section import CallDirection, VmbkSection


def parse_index_spec(spec: str) -> Set[int]:
    """Parses a range string ('1,3,5-8') into a set of 1-based indices."""
    indices: Set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_str, end_str = part.split("-", 1)
            start, end = int(start_str), int(end_str)
            if start > end:
                raise ValueError(f"Invalid index range: {part}")
            indices.update(range(start, end + 1))
        else:
            indices.add(int(part))
    return indices


def parse_filter_datetime(value: str, is_end: bool = False) -> datetime:
    """Parses a date ('YYYY-MM-DD') or datetime ('YYYY-MM-DD HH:MM[:SS]') string."""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(value.strip(), fmt)
            if fmt == "%Y-%m-%d" and is_end:
                return dt.replace(hour=23, minute=59, second=59)
            return dt
        except ValueError:
            continue
    raise ValueError(f"Invalid date format: '{value}'. Expected YYYY-MM-DD[ HH:MM:SS]")


def filter_sections(
    sections: Iterable[VmbkSection],
    *,
    indices: Optional[Set[int]] = None,
    filename_query: Optional[str] = None,
    direction: Optional[CallDirection] = None,
    phone_query: Optional[str] = None,
    line_query: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
) -> List[Tuple[int, VmbkSection]]:
    """Filters records and returns a list of (original_archive_index, section) tuples."""
    result: List[Tuple[int, VmbkSection]] = list(enumerate(sections, 1))

    if indices is not None:
        result = [(idx, s) for idx, s in result if idx in indices]

    if filename_query:
        needle = filename_query.lower()
        result = [(idx, s) for idx, s in result if needle in s.filename.lower()]

    if direction is not None:
        result = [(idx, s) for idx, s in result if s.call_direction == direction]

    if phone_query:
        result = [
            (idx, s)
            for idx, s in result
            if phone_query in s.display_incoming_phone or phone_query in s.display_outgoing_phone
        ]

    if line_query:
        result = [(idx, s) for idx, s in result if line_query in s.local_phone]

    if date_from is not None:
        result = [(idx, s) for idx, s in result if s.timestamp >= date_from]

    if date_to is not None:
        result = [(idx, s) for idx, s in result if s.timestamp <= date_to]

    return result
