"""
Turns a source drawing's paperspace layout(s) into flattened layouts in a
target drawing: everything a viewport shows gets clipped + transformed into
sheet coordinates, and non-viewport paperspace content (title blocks, sheet
notes) is copied through untouched.

Everything is also scaled from the source's drawing unit to millimeters
(Revit exports in meters), so a sheet lands at paper size: A4 = 297 x 210.
"""
import re

from ezdxf import units
from ezdxf.addons import Importer
from ezdxf.math import Matrix44

from .clipping import process_entity
from .viewport import real_viewports, viewport_boundary, viewport_transform

_ILLEGAL_NAME_CHARS = re.compile(r'[<>/\\":;?*|=`,]')
MAX_LAYOUT_NAME_LEN = 255

# Merged drawing unit: millimeters ($INSUNITS 4).
TARGET_UNITS = units.MM
# Source with $INSUNITS 0 (unitless): assume the Revit export unit (meter).
FALLBACK_SOURCE_UNITS = units.M


def mm_factor(source_doc) -> float:
    """Factor that converts source drawing units to millimeters."""
    src = source_doc.header.get("$INSUNITS", 0) or FALLBACK_SOURCE_UNITS
    return units.conversion_factor(src, TARGET_UNITS)


def sanitize_layout_name(name: str) -> str:
    name = _ILLEGAL_NAME_CHARS.sub("_", name).strip()
    return name[:MAX_LAYOUT_NAME_LEN] or "Sheet"


def unique_layout_name(target_doc, base_name: str) -> str:
    existing = set(target_doc.layouts.names())
    name = base_name
    counter = 2
    while name in existing:
        suffix = f"_{counter}"
        name = base_name[: MAX_LAYOUT_NAME_LEN - len(suffix)] + suffix
        counter += 1
    return name


def flatten_layout(source_doc, source_layout, target_doc, target_layout_name):
    """Flattens one paperspace layout of source_doc into a new layout named
    target_layout_name in target_doc. Returns the new target layout."""
    layout_name = unique_layout_name(target_doc, sanitize_layout_name(target_layout_name))
    target_layout = target_doc.layouts.new(layout_name)

    factor = mm_factor(source_doc)
    to_mm = Matrix44.scale(factor, factor, factor)

    to_import = []
    for vp in real_viewports(source_layout):
        matrix = viewport_transform(vp)
        boundary = viewport_boundary(vp, source_doc)
        for entity in source_doc.modelspace():
            for part in process_entity(entity, matrix, boundary):
                part.transform(to_mm)
                to_import.append(part)

    for entity in source_layout:
        if entity.dxftype() != "VIEWPORT":
            copy = entity.copy()
            try:
                copy.transform(to_mm)
            except NotImplementedError:
                continue
            to_import.append(copy)

    if to_import:
        importer = Importer(source_doc, target_doc)
        importer.import_entities(to_import, target_layout=target_layout)
        importer.finalize()

    return target_layout


def is_empty_layout(layout):
    """True for a layout with no real viewport and nothing drawn on it (only
    the background viewport) -- default tabs like an untouched 'Layout1'
    that are not sheets and would become empty layouts in the merge."""
    if real_viewports(layout):
        return False
    return all(entity.dxftype() == "VIEWPORT" for entity in layout)


def paperspace_layout_names(doc):
    """All non-empty layout names in a document except modelspace itself,
    in the order they appear on the layout tabs."""
    return [
        name for name in doc.layouts.names_in_taborder()
        if name != "Model" and not is_empty_layout(doc.layouts.get(name))
    ]


def flatten_document(source_doc, target_doc, sheet_base_name):
    """Flattens every paperspace layout in source_doc into target_doc.
    Layouts are named '<sheet_base_name>' for a single-layout source, or
    '<sheet_base_name>_<layout>' when the source has several."""
    names = paperspace_layout_names(source_doc)
    single = len(names) == 1
    created = []
    for name in names:
        source_layout = source_doc.layouts.get(name)
        target_name = sheet_base_name if single else f"{sheet_base_name}_{name}"
        created.append(flatten_layout(source_doc, source_layout, target_doc, target_name))
    return created
