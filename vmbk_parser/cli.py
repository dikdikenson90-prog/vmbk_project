# Panasonic KX-NS Call Recording Backup Parser & Packer
# Copyright (c) 2020-present Lans Stranger
# Licensed under the MIT License (see LICENSE file for details)

import argparse
from pathlib import Path
import sys
from typing import List, Optional, Tuple

from .archive import VmbkArchive
from .builder import build_archive_from_directory
from .exceptions import InvalidVmbkError
from .exporters import export_sections_to_csv, extract_sections_to_dir
from .filters import filter_sections, parse_filter_datetime, parse_index_spec
from .section import CallDirection, VmbkSection

DIRECTION_MAP = {
    "in": CallDirection.INCOMING,
    "incoming": CallDirection.INCOMING,
    "out": CallDirection.OUTGOING,
    "outgoing": CallDirection.OUTGOING,
    "local": CallDirection.LOCAL,
}


def _load_and_select(args: argparse.Namespace) -> Tuple[VmbkArchive, List[Tuple[int, VmbkSection]]]:
    archive = VmbkArchive.load(
        args.file, encoding=args.encoding, strict_size=not args.no_strict_size, lazy=True
    )
    selected = filter_sections(
        archive.sections,
        indices=parse_index_spec(args.index) if args.index else None,
        filename_query=args.name,
        direction=DIRECTION_MAP[args.direction] if args.direction else None,
        phone_query=args.phone,
        line_query=args.line,
        date_from=parse_filter_datetime(args.date_from, is_end=False) if args.date_from else None,
        date_to=parse_filter_datetime(args.date_to, is_end=True) if args.date_to else None,
    )
    return archive, selected


def cmd_info(args: argparse.Namespace) -> int:
    archive, selected = _load_and_select(args)

    print(f"File: {args.file}")
    print(
        f"File size: {archive.header.expected_disk_size:,} bytes | "
        f"Total records: {len(archive)} | Selected: {len(selected)}\n"
    )
    if not selected:
        print("No records found matching the specified criteria.")
        return 0

    header_line = (
        f"{'#':<5} {'Date & Time':<19} {'Type':<10} {'Marker':<7} {'Incoming':<15} "
        f"{'Outgoing':<15} {'Line':<8} {'Offset (seek)':<16} {'Size (B)':<11} {'Filename'}"
    )
    print(header_line)
    print("-" * len(header_line))

    for orig_idx, sec in selected:
        print(
            f"{orig_idx:<5} {sec.timestamp:%Y-%m-%d %H:%M:%S} {sec.call_direction_label:<10} "
            f"{sec.section_flag.hex(' '):<7} {sec.display_incoming_phone:<15} "
            f"{sec.display_outgoing_phone:<15} {sec.local_phone:<8} "
            f"{hex(sec.payload_start):<16} {sec.payload_size:<11} {sec.filename}"
        )
    return 0


def cmd_extract(args: argparse.Namespace) -> int:
    archive, selected = _load_and_select(args)
    if not selected:
        print("No records found to extract matching the specified criteria.")
        return 0

    extracted = extract_sections_to_dir(selected, output_dir=args.output, overwrite=args.overwrite)
    print(f"Successfully extracted files: {len(extracted)} -> {Path(args.output).resolve()}")

    if args.csv:
        csv_path = export_sections_to_csv((s for _, s in selected), args.csv)
        print(f"CSV report saved -> {csv_path.resolve()}")

    if args.vmbk:
        sub_archive = VmbkArchive(header=archive.header, sections=[s for _, s in selected])
        sub_archive.save(args.vmbk)
        print(f"Partial VMBK archive saved -> {Path(args.vmbk).resolve()}")

    return 0


def cmd_csv(args: argparse.Namespace) -> int:
    _, selected = _load_and_select(args)
    csv_path = export_sections_to_csv((s for _, s in selected), args.output)
    print(f"Exported records: {len(selected)} -> {csv_path.resolve()}")
    return 0


def cmd_pack(args: argparse.Namespace) -> int:
    direction = DIRECTION_MAP[args.direction] if args.direction else CallDirection.LOCAL
    archive = build_archive_from_directory(
        args.directory,
        recursive=args.recursive,
        sort_by_date=not args.sort_by_name,
        direction=direction,
        incoming_phone=args.incoming,
        outgoing_phone=args.outgoing,
        local_phone=args.line,
        metadata_csv=args.csv,
    )

    if not archive.sections:
        print(f"No WAV files found in directory '{args.directory}'.")
        return 0

    archive.save(args.output)
    print(
        f"Built VMBK archive: {Path(args.output).resolve()}\n"
        f"Packed files: {len(archive)} | Total size: {archive.header.expected_disk_size:,} bytes"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vmbk",
        description="Utility for inspecting, building, selectively exporting, and extracting VMBK archives.",
    )
    parser.add_argument("--encoding", default="utf-8", help="String encoding (default: utf-8)")
    parser.add_argument("--no-strict-size", action="store_true", help="Ignore size mismatch")

    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_selection_args(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("file", help="Path to the .vmbk file")
        sub.add_argument("-i", "--index", help="One or more record indices or ranges (e.g., 1,4,10-15)")
        sub.add_argument("-n", "--name", help="Filter by filename substring")
        sub.add_argument("-d", "--direction", choices=list(DIRECTION_MAP.keys()), help="Filter by call direction")
        sub.add_argument("-p", "--phone", help="Filter by phone number")
        sub.add_argument("-l", "--line", help="Filter by extension")
        sub.add_argument("--from", dest="date_from", help="Start of period ('YYYY-MM-DD[ HH:MM:SS]')")
        sub.add_argument("--to", dest="date_to", help="End of period ('YYYY-MM-DD[ HH:MM:SS]')")

    p_info = subparsers.add_parser("info", help="Display VMBK archive contents")
    add_selection_args(p_info)
    p_info.set_defaults(func=cmd_info)

    p_extract = subparsers.add_parser("extract", help="Selectively extract records from the archive")
    add_selection_args(p_extract)
    p_extract.add_argument("-o", "--output", default="extracted_calls", help="Directory for WAV files")
    p_extract.add_argument("--overwrite", action="store_true", help="Overwrite duplicate filenames")
    p_extract.add_argument("--csv", help="Also save the record list to CSV")
    p_extract.add_argument("--vmbk", help="Pack selected records into a new .vmbk archive")
    p_extract.set_defaults(func=cmd_extract)

    p_csv = subparsers.add_parser("csv", help="Export selected records to CSV")
    add_selection_args(p_csv)
    p_csv.add_argument("-o", "--output", default="calls_report.csv", help="Output CSV file path")
    p_csv.set_defaults(func=cmd_csv)

    p_pack = subparsers.add_parser("pack", help="Pack a directory of WAV files into a VMBK archive")
    p_pack.add_argument("directory", help="Source directory with WAV files")
    p_pack.add_argument("-o", "--output", default="output.vmbk", help="Output .vmbk file")
    p_pack.add_argument("-r", "--recursive", action="store_true", help="Search for WAV files in subdirectories")
    p_pack.add_argument("--sort-by-name", action="store_true", help="Sort by name instead of date")
    p_pack.add_argument(
        "-d", "--direction", choices=list(DIRECTION_MAP.keys()), default="local", help="Call type"
    )
    p_pack.add_argument("--incoming", default="", help="Default incoming number")
    p_pack.add_argument("--outgoing", default="", help="Default outgoing number")
    p_pack.add_argument("-l", "--line", default="", help="Default internal extension line")
    p_pack.add_argument("--csv", default=None, help="CSV file containing metadata to apply")
    p_pack.set_defaults(func=cmd_pack)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except FileNotFoundError as exc:
        print(f"Error: path or file not found ({exc}).", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Invalid parameter: {exc}", file=sys.stderr)
        return 2
    except InvalidVmbkError as exc:
        print(f"VMBK format error: {exc}", file=sys.stderr)
        return 3
