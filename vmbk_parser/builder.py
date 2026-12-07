# Panasonic KX-NS Call Recording Backup Parser & Packer
# Copyright (c) 2020-present Lans Stranger
# Licensed under the MIT License (see LICENSE file for details)

import csv
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from .archive import VmbkArchive
from .header import VmbkHeader
from .section import CallDirection, VmbkSection


DIRECTION_CODE_MAP = {
    CallDirection.INCOMING: 252,
    CallDirection.OUTGOING: 253,
    CallDirection.LOCAL: 0,
}


def get_file_creation_datetime(filepath: Path) -> datetime:
    """
    Returns the file creation date and time.
    Uses st_birthtime (or st_ctime) on Windows/macOS,
    and st_birthtime if available on Linux, falling back to modification time (st_mtime).
    """
    stat = filepath.stat()
    birth_ts = getattr(stat, "st_birthtime", None)
    if birth_ts is not None:
        return datetime.fromtimestamp(birth_ts)

    if hasattr(stat, "st_file_attributes"):
        return datetime.fromtimestamp(stat.st_ctime)

    return datetime.fromtimestamp(min(stat.st_ctime, stat.st_mtime))


def load_metadata_map_from_csv(csv_path: str | Path) -> Dict[str, dict]:
    """Loads a metadata dictionary from CSV keyed by filename."""
    result: Dict[str, dict] = {}
    with Path(csv_path).open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            fname = (row.get("filename") or "").strip()
            if fname:
                result[Path(fname).name] = row
    return result


def build_section_from_wav(
    wav_path: str | Path,
    *,
    direction: CallDirection = CallDirection.LOCAL,
    incoming_phone: str = "",
    outgoing_phone: str = "",
    local_phone: str = "",
    section_flag: bytes = b"\x00\x00",
    override_meta: Optional[dict] = None,
) -> VmbkSection:
    """Creates a VmbkSection object from a WAV file, extracting the date from the file creation time."""
    path = Path(wav_path).resolve()
    created_dt = get_file_creation_datetime(path)
    file_size = path.stat().st_size

    call_type = DIRECTION_CODE_MAP[direction]
    in_phone = incoming_phone
    out_phone = outgoing_phone
    loc_phone = local_phone
    flag = section_flag

    if override_meta:
        if override_meta.get("call_type"):
            call_type = int(override_meta["call_type"])
        if override_meta.get("section_flag"):
            try:
                flag = bytes.fromhex(override_meta["section_flag"].replace(" ", ""))
            except ValueError:
                pass
        in_phone = override_meta.get("incoming_phone", in_phone)
        out_phone = override_meta.get("outgoing_phone", out_phone)
        loc_phone = override_meta.get("local_phone", loc_phone)
        if override_meta.get("timestamp"):
            try:
                created_dt = datetime.strptime(override_meta["timestamp"], "%Y-%m-%d %H:%M:%S")
            except ValueError:
                pass

    section = VmbkSection(
        section_flag=flag,
        filename=path.name,
        payload_size=file_size,
        incoming_phone=in_phone,
        outgoing_phone=out_phone,
        local_phone=loc_phone,
        call_type=call_type,
        payload=None,
        _source_path=path,
        _source_offset=0,
    )
    section.timestamp = created_dt
    return section


def build_archive_from_directory(
    source_dir: str | Path,
    *,
    recursive: bool = False,
    sort_by_date: bool = True,
    direction: CallDirection = CallDirection.LOCAL,
    incoming_phone: str = "",
    outgoing_phone: str = "",
    local_phone: str = "",
    metadata_csv: Optional[str | Path] = None,
    header: Optional[VmbkHeader] = None,
) -> VmbkArchive:
    """Scans a directory of WAV files and builds a VmbkArchive ready for saving."""
    root = Path(source_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: '{root}'")

    pattern = "**/*.wav" if recursive else "*.wav"
    wav_files: List[Path] = [
        p for p in root.glob(pattern) if p.is_file() and p.suffix.lower() == ".wav"
    ]

    if not wav_files:
        all_candidates: Iterable[Path] = root.rglob("*") if recursive else root.iterdir()
        wav_files = [p for p in all_candidates if p.is_file() and p.suffix.lower() == ".wav"]

    meta_map = load_metadata_map_from_csv(metadata_csv) if metadata_csv else {}

    sections: List[VmbkSection] = []
    for wav_path in wav_files:
        sec = build_section_from_wav(
            wav_path,
            direction=direction,
            incoming_phone=incoming_phone,
            outgoing_phone=outgoing_phone,
            local_phone=local_phone,
            override_meta=meta_map.get(wav_path.name),
        )
        sections.append(sec)

    if sort_by_date:
        sections.sort(key=lambda s: (s.timestamp, s.filename))
    else:
        sections.sort(key=lambda s: s.filename)

    return VmbkArchive(header=header or VmbkHeader(), sections=sections)
