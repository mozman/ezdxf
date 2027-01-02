# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
from __future__ import annotations
from typing import (
    Iterable,
    Iterator,
    cast,
    BinaryIO,
    Union,
    Any,
)
from io import StringIO
from pathlib import Path
from ezdxf.lldxf.const import DXFStructureError
from ezdxf.lldxf.types import is_null_handle
from ezdxf.lldxf.extendedtags import ExtendedTags, DXFTag
from ezdxf.lldxf.tagwriter import TagWriter
from ezdxf.lldxf.tagger import tag_compiler, ascii_tags_loader
from ezdxf.filemanagement import dxf_file_info
from ezdxf.lldxf import fileindex

from ezdxf.entities import DXFGraphic, DXFEntity
from ezdxf.entities import factory
from ezdxf.entities.subentity import entity_linker
from ezdxf.tools.codepage import toencoding

__all__ = [
    "opendxf",
    "single_pass_modelspace",
    "modelspace",
    "IterDXF",
    "IterDXFWriter",
]

SUPPORTED_TYPES = {
    "ARC",
    "LINE",
    "CIRCLE",
    "ELLIPSE",
    "POINT",
    "LWPOLYLINE",
    "SPLINE",
    "3DFACE",
    "SOLID",
    "TRACE",
    "SHAPE",
    "POLYLINE",
    "VERTEX",
    "SEQEND",
    "MESH",
    "TEXT",
    "MTEXT",
    "HATCH",
    "INSERT",
    "ATTRIB",
    "ATTDEF",
    "RAY",
    "XLINE",
    "DIMENSION",
    "LEADER",
    "IMAGE",
    "WIPEOUT",
    "HELIX",
    "MLINE",
    "MLEADER",
}

Filename = Union[Path, str]


class IterDXF:
    """Iterator for DXF entities stored in the modelspace.

    The iterator loads one entity at a time, the source file does not fit
    into memory.

    Args:
        name: Filename of a seekable ASCII DXF file.
        errors: DXF decoding error handler:

            - "surrogateescape" to preserve possible binary data (default)
            - "ignore" to use the replacement char U+FFFD "\ufffd" for invalid data
            - "strict" to raise a :class:`UnicodeDecodeError` for invalid data

    Raises:
        DXFStructureError: Invalid or incomplete DXF file.
        UnicodeDecodeError: If `errors` is "strict" and a decoding error occurs.

    """

    def __init__(self, name: Filename, errors: str = "surrogateescape"):
        self.structure, self.sections = self._load_index(str(name))
        self.errors = errors
        self.file: BinaryIO = open(name, mode="rb")
        try:
            if "ENTITIES" not in self.sections:
                raise DXFStructureError("ENTITIES section not found.")
            if self.structure.version > "AC1009" and "OBJECTS" not in self.sections:
                raise DXFStructureError("OBJECTS section not found.")
        except Exception:
            self.file.close()
            raise

    def _load_index(self, name: str) -> tuple[fileindex.FileStructure, dict[str, int]]:
        structure = fileindex.load(name)
        sections: dict[str, int] = {}
        new_index = []
        for e in structure.index:
            if e.code == 0:
                new_index.append(e)
            elif e.code == 2:
                sections[e.value] = len(new_index) - 1
            # remove all other tags like handles (code == 5)
        structure.index = new_index
        return structure, sections

    @property
    def encoding(self) -> str:
        """DXF encoding of the source file."""
        return self.structure.encoding

    @property
    def dxfversion(self) -> str:
        """DXF version of the source file."""
        return self.structure.version

    def export(self, name: Filename) -> IterDXFWriter:
        """Returns an :class:`IterDXFWriter` object for exporting entities.

        The new file has the same HEADER, CLASSES, TABLES, BLOCKS and OBJECTS
        sections as the source file, all required dependencies are present in
        the new file.

        Args:
            name: Filename of the new DXF file.

        Returns:
            :class:`IterDXFWriter` object.

        """
        doc = IterDXFWriter(name, self)
        # Copy everything from start of source DXF until the first entity
        # of the ENTITIES section to the new DXF.
        location = self.structure.index[self.sections["ENTITIES"] + 1].location
        self.file.seek(0)
        data = self.file.read(location)
        doc.write_data(data)
        return doc

    def copy_objects_section(self, f: BinaryIO) -> None:
        """Copy the OBJECTS section to an open file."""
        start_index = self.sections["OBJECTS"]
        try:
            end_index = self.structure.get(0, "ENDSEC", start_index)
        except ValueError:
            raise DXFStructureError("ENDSEC of OBJECTS section not found.")

        start_location = self.structure.index[start_index].location
        end_location = self.structure.index[end_index + 1].location
        count = end_location - start_location
        self.file.seek(start_location)
        data = self.file.read(count)
        f.write(data)

    def modelspace(self, types: Iterable[str] | None = None) -> Iterable[DXFGraphic]:
        """Returns an iterator for all supported DXF entities in the modelspace.

        The entities are :class:`~ezdxf.entities.DXFGraphic` objects without an
        assigned document. Add simple entities to another document with the
        :meth:`~ezdxf.layouts.BaseLayout.add_foreign_entity` method, entities
        with dependencies on the BLOCKS or OBJECTS section like INSERT are not
        supported.

        For MESH and POLYLINE entities with polyface faces, use the
        :class:`~ezdxf.render.MeshTransformer` class to recreate the entities
        in another document.

        Args:
            types: DXF types like ``['LINE', '3DFACE']`` which should be
                returned, ``None`` returns all supported types.

        """
        linked_entity = entity_linker()
        queued: DXFGraphic | None = None
        requested_types = _requested_types(types)
        for entity in self.load_entities(
            self.sections["ENTITIES"] + 1, requested_types
        ):
            if not linked_entity(entity) and entity.dxf.paperspace == 0:
                # queue one entity for collecting linked entities:
                # VERTEX, ATTRIB
                if queued:
                    yield queued
                queued = entity
        if queued:
            yield queued

    def load_entities(
        self, start: int, requested_types: set[str]
    ) -> Iterable[DXFGraphic]:
        """Load entities from the index position `start` until ENDSEC."""

        def to_str(data: bytes) -> str:
            return data.decode(self.encoding, errors=self.errors).replace("\r\n", "\n")

        index = start
        entry = self.structure.index[index]
        self.file.seek(entry.location)
        while entry.value != "ENDSEC":
            index += 1
            try:
                next_entry = self.structure.index[index]
            except IndexError:
                raise DXFStructureError("Invalid tag structure at the end of file.")
            size = next_entry.location - entry.location
            data = self.file.read(size)
            if entry.value in requested_types:
                xtags = ExtendedTags.from_text(to_str(data))
                yield cast(DXFGraphic, factory.load(xtags))
            entry = next_entry

    def close(self):
        """Close the source DXF file."""
        self.file.close()


class IterDXFWriter:
    """Writes entities of the source file to a new DXF file.

    Created by :meth:`IterDXF.export`, do not create this class directly.
    """

    def __init__(self, name: Filename, loader: IterDXF):
        self.name = str(name)
        self.file: BinaryIO = open(name, mode="wb")
        self.text = StringIO()
        self.entity_writer = TagWriter(self.text, loader.dxfversion)
        self.loader = loader

    def write_data(self, data: bytes):
        """Write raw bytes to the export file."""
        self.file.write(data)

    def write(self, entity: DXFGraphic):
        """Write a DXF entity from the source file to the export file.

        The method writes linked sub-entities like VERTEX and ATTRIB with the
        parent entity.

        Write only entities of the source document. Entities of another
        document have mismatching dependencies and resources.

        """
        # reset text stream
        self.text.seek(0)
        self.text.truncate()
        self.entity_writer.write_handles = not is_null_handle(entity.dxf.handle)

        # export_dxf() writes linked sub-entities (VERTEX, SEQEND, ATTRIB)
        # by itself, do not write them again here.
        entity.export_dxf(self.entity_writer)
        data = self.text.getvalue().encode(
            self.loader.encoding, errors=self.loader.errors
        )
        self.file.write(data)

    def close(self):
        """Close the export file.

        The method writes the ENDSEC tag and copies the OBJECTS section, a
        file without this step is invalid.
        """
        self.file.write(b"  0\r\nENDSEC\r\n")  # for ENTITIES section
        if self.loader.dxfversion > "AC1009":
            self.loader.copy_objects_section(self.file)
        self.file.write(b"  0\r\nEOF\r\n")
        self.file.close()


def opendxf(filename: Filename, errors: str = "surrogateescape") -> IterDXF:
    """Open a DXF file for iterating.

    The file must be a seekable ASCII DXF file. The constructor checks the
    presence of the ENTITIES section and, for DXF versions greater than
    AC1009, of the OBJECTS section.

    Use this function to split up big DXF files.

    Args:
        filename: Filename of a seekable DXF file.
        errors: DXF decoding error handler:

            - "surrogateescape" to preserve possible binary data (default)
            - "ignore" to use the replacement char U+FFFD "\ufffd" for invalid data
            - "strict" to raise a :class:`UnicodeDecodeError` for invalid data

    Raises:
        DXFStructureError: Invalid or incomplete DXF file.
        UnicodeDecodeError: If `errors` is "strict" and a decoding error occurs.

    """
    return IterDXF(filename, errors=errors)


def modelspace(
    filename: Filename,
    types: Iterable[str] | None = None,
    errors: str = "surrogateescape",
) -> Iterable[DXFGraphic]:
    """Iterate over all modelspace entities of a seekable file.

    The entities are :class:`DXFGraphic` objects without an assigned document.

    Use this function to iterate over the modelspace entities of a DXF file.
    Filtering DXF types can speed up iteration if the file contains many
    entities of other types.

    Args:
        filename: Filename of a seekable DXF file.
        types: DXF types like ``['LINE', '3DFACE']`` which should be returned,
            ``None`` returns all supported types.
        errors: DXF decoding error handler:

            - "surrogateescape" to preserve possible binary data (default)
            - "ignore" to use the replacement char U+FFFD "\ufffd" for invalid data
            - "strict" to raise a :class:`UnicodeDecodeError` for invalid data

    Raises:
        DXFStructureError: Invalid or incomplete DXF file.
        UnicodeDecodeError: If `errors` is "strict" and a decoding error occurs.

    """
    info = dxf_file_info(str(filename))
    prev_code: int = -1
    prev_value: Any = ""
    entities = False
    requested_types = _requested_types(types)

    with open(filename, mode="rt", encoding=info.encoding, errors=errors) as fp:
        tagger = ascii_tags_loader(fp)
        queued: DXFGraphic | None = None
        tags: list[DXFTag] = []
        linked_entity = entity_linker()

        for tag in tagger:
            code = tag.code
            value = tag.value
            if entities:
                if code == 0:
                    if len(tags) and tags[0].value in requested_types:
                        entity = cast(
                            DXFGraphic,
                            factory.load(ExtendedTags(tag_compiler(iter(tags)))),
                        )
                        if not linked_entity(entity) and entity.dxf.paperspace == 0:
                            # queue one entity for collecting linked entities:
                            # VERTEX, ATTRIB
                            if queued:
                                yield queued
                            queued = entity
                    tags = [tag]
                else:
                    tags.append(tag)
                if code == 0 and value == "ENDSEC":
                    if queued:
                        yield queued
                    return
                continue  # if entities - nothing else matters
            elif code == 2 and prev_code == 0 and prev_value == "SECTION":
                entities = value == "ENTITIES"

            prev_code = code
            prev_value = value


def single_pass_modelspace(
    stream: BinaryIO,
    types: Iterable[str] | None = None,
    errors: str = "surrogateescape",
) -> Iterable[DXFGraphic]:
    """Iterate over all modelspace entities in a single pass.

    The entities are :class:`DXFGraphic` objects without an assigned document.

    Use this function to iterate over the modelspace entities of a **not**
    seekable binary DXF stream. Filtering DXF types can speed up iteration if
    the stream contains many entities of other types.

    Args:
        stream: Binary DXF stream, the stream is not seekable.
        types: DXF types like ``['LINE', '3DFACE']`` which should be returned,
            ``None`` returns all supported types.
        errors: DXF decoding error handler:

            - "surrogateescape" to preserve possible binary data (default)
            - "ignore" to use the replacement char U+FFFD "\ufffd" for invalid data
            - "strict" to raise a :class:`UnicodeDecodeError` for invalid data

    Raises:
        DXFStructureError: Invalid or incomplete DXF file.
        UnicodeDecodeError: If `errors` is "strict" and a decoding error occurs.

    """
    fetch_header_var: str | None = None
    encoding = "cp1252"
    version = "AC1009"
    prev_code: int = -1
    prev_value: str = ""
    entities = False
    requested_types = _requested_types(types)

    for code, value in binary_tagger(stream):
        if code == 0 and value == b"ENDSEC":
            break
        elif code == 2 and prev_code == 0 and value != b"HEADER":
            # (0, SECTION), (2, name)
            # First section is not the HEADER section
            entities = value == b"ENTITIES"
            break
        elif code == 9 and value == b"$DWGCODEPAGE":
            fetch_header_var = "ENCODING"
        elif code == 9 and value == b"$ACADVER":
            fetch_header_var = "VERSION"
        elif fetch_header_var == "ENCODING":
            encoding = toencoding(value.decode())
            fetch_header_var = None
        elif fetch_header_var == "VERSION":
            version = value.decode()
            fetch_header_var = None
        prev_code = code

    if version >= "AC1021":
        encoding = "utf-8"

    queued: DXFGraphic | None = None
    tags: list[DXFTag] = []
    linked_entity = entity_linker()

    for tag in binary_tagger(stream, encoding, errors):
        code = tag.code
        value = tag.value
        if entities:
            if code == 0:
                if len(tags) and tags[0].value in requested_types:
                    entity = cast(
                        DXFGraphic, factory.load(ExtendedTags(tag_compiler(iter(tags))))
                    )
                    if not linked_entity(entity) and entity.dxf.paperspace == 0:
                        # queue one entity for collecting linked entities:
                        # VERTEX, ATTRIB
                        if queued:
                            yield queued
                        queued = entity
                tags = [tag]
            else:
                tags.append(tag)
            if code == 0 and value == "ENDSEC":
                if queued:
                    yield queued
                return
            continue  # if entities - nothing else matters
        elif code == 2 and prev_code == 0 and prev_value == "SECTION":
            entities = value == "ENTITIES"

        prev_code = code
        prev_value = value


def binary_tagger(
    file: BinaryIO,
    encoding: str | None = None,
    errors: str = "surrogateescape",
) -> Iterator[DXFTag]:
    """Iterate over the DXF tags of a binary DXF stream.

    Args:
        file: Binary DXF stream.
        encoding: Decode tag values with this encoding, keep the raw bytes if
            `None`.
        errors: Decoding error handler.

    Yields:
        DXFTag: Next DXF tag, the tag values are bytes if `encoding` is `None`.

    Raises:
        DXFStructureError: Invalid group code.

    """
    while True:
        line = file.readline()
        if not line:
            return
        try:
            code = int(line)
        except ValueError:
            raise DXFStructureError("Invalid group code")
        value = file.readline().rstrip(b"\r\n")
        yield DXFTag(
            code,
            value.decode(encoding, errors=errors) if encoding else value,
        )


def _requested_types(types: Iterable[str] | None) -> set[str]:
    """Return the supported DXF types to load.

    Add the linked entity types VERTEX, SEQEND and ATTRIB for the parent types
    POLYLINE and INSERT. Only top-level DXF types are meaningful in `types`.
    """
    if types:
        requested = SUPPORTED_TYPES.intersection(set(types))
        if "POLYLINE" in requested:
            requested.add("SEQEND")
            requested.add("VERTEX")
        if "INSERT" in requested:
            requested.add("SEQEND")
            requested.add("ATTRIB")
    else:
        requested = SUPPORTED_TYPES
    return requested
