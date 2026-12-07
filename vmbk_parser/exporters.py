# Panasonic KX-NS Call Recording Backup Parser & Packer
# Copyright (c) 2020-present Lans Stranger
# Licensed under the MIT License (see LICENSE file for details)

import csv
from pathlib import Path
from typing import Iterable, List, Tuple

from .section import VmbkSection
from .section_io import copy_section_payload_to_stream


CSV_FIELDNAMES = [
    "timestamp",
    "direction",
    "call_type",
    "section_flag",
    "incoming_phone",
    "outgoing_phone",
    "local_phone",
    "filename",
    "payload_start",
    "payload_size",
    "offset",
]


def extract_section_to_file(
    section: VmbkSection,
    target_path: str | Path,
    chunk_size: int = 65536,
) -> Path:
    """Streams and extracts a single record to a separate file on disk."""
    target = Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as dst:
        copy_section_payload_to_stream(section, dst, chunk_size=chunk_size)
    return target


def extract_sections_to_dir(
    indexed_sections: Iterable[Tuple[int, VmbkSection]],
    output_dir: str | Path,
    overwrite: bool = False,
) -> List[Path]:
    """Extracts a set of records to the specified directory."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    extracted: List[Path] = []

    for orig_idx, sec in indexed_sections:
        safe_name = Path(sec.filename).name if sec.filename else f"record_{orig_idx:04d}.wav"
        target = out_path / safe_name

        if target.exists() and not overwrite:
            target = out_path / f"{target.stem}_{orig_idx:04d}{target.suffix}"

        extracted.append(extract_section_to_file(sec, target))

    return extracted


def export_sections_to_csv(
    sections: Iterable[VmbkSection],
    csv_path: str | Path,
) -> Path:
    """Exports record metadata to a CSV table (UTF-8 with BOM for Excel)."""
    target = Path(csv_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    with target.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES, delimiter=";")
        writer.writeheader()
        for sec in sections:
            writer.writerow(sec.to_dict())

    return target
