# Panasonic KX-NS Call Recording Backup Parser & Packer
# Copyright (c) 2020-present Lans Stranger
# Licensed under the MIT License (see LICENSE file for details)

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, List

from .exceptions import InvalidVmbkError
from .exporters import export_sections_to_csv, extract_sections_to_dir
from .header import VmbkHeader
from .section import VmbkSection
from .section_io import (
    copy_section_payload_to_stream,
    pack_section_header,
    read_section_from_stream,
)


@dataclass
class VmbkArchive:
    """Full VMBK container: main header (0x34 bytes) + region list."""
    header: VmbkHeader = field(default_factory=VmbkHeader)
    sections: List[VmbkSection] = field(default_factory=list)

    def __iter__(self) -> Iterator[VmbkSection]:
        return iter(self.sections)

    def __len__(self) -> int:
        return len(self.sections)

    @classmethod
    def is_valid_file(cls, filepath: str | Path) -> bool:
        path = Path(filepath)
        if not path.is_file() or path.stat().st_size < VmbkHeader.SIZE:
            return False
        with path.open("rb") as f:
            return f.read(4) == VmbkHeader.MAGIC

    @classmethod
    def load(
        cls,
        filepath: str | Path,
        encoding: str = "utf-8",
        strict_size: bool = True,
        lazy: bool = True,
    ) -> "VmbkArchive":
        path = Path(filepath).resolve()
        disk_size = path.stat().st_size

        with path.open("rb") as f:
            header = VmbkHeader.from_bytes(f.read(VmbkHeader.SIZE))
            if strict_size and header.expected_disk_size != disk_size:
                raise InvalidVmbkError(
                    f"Expected size ({header.expected_disk_size} bytes) != actual disk size ({disk_size} bytes)"
                )

            sections: List[VmbkSection] = []
            while True:
                section = read_section_from_stream(
                    f,
                    encoding=encoding,
                    lazy=lazy,
                    source_path=path,
                    file_end_offset=disk_size,
                )
                if section is None:
                    break
                sections.append(section)

        return cls(header=header, sections=sections)

    def save(self, filepath: str | Path, chunk_size: int = 65536) -> None:
        """Recalculates offsets and size (total_size - 24 bytes), then streams and saves the archive."""
        target = Path(filepath).resolve()
        total_size = VmbkHeader.SIZE + sum(
            VmbkSection.HEADER_SIZE + sec.payload_size for sec in self.sections
        )
        self.header.file_size_vmbk = max(0, total_size - VmbkHeader.SIZE_OFFSET)

        temp_target = target.with_suffix(target.suffix + ".tmp")
        with temp_target.open("wb") as out_f:
            out_f.write(self.header.to_bytes())
            for sec in self.sections:
                new_offset = out_f.tell()
                out_f.write(pack_section_header(sec))
                copy_section_payload_to_stream(sec, out_f, chunk_size=chunk_size)
                sec.offset = new_offset

        temp_target.replace(target)
        for sec in self.sections:
            if sec.payload is None:
                sec._source_path = target
                sec._source_offset = None

    def extract_all(self, output_dir: str | Path, overwrite: bool = False) -> List[Path]:
        return extract_sections_to_dir(
            enumerate(self.sections, 1), output_dir=output_dir, overwrite=overwrite
        )

    def export_csv(self, csv_path: str | Path) -> Path:
        return export_sections_to_csv(self.sections, csv_path=csv_path)
