# -*- coding: utf-8 -*-
import io

from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    BuiltInParameter,
    CurveLoop,
    Element,
    FilledRegion,
    FilledRegionType,
    FilteredElementCollector,
    Level,
    Line,
    Plane,
    SketchPlane,
    Transaction,
    ViewType,
    XYZ,
)
from Autodesk.Revit.Exceptions import OperationCanceledException
from pyrevit import forms

import helpers

uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document
view = doc.ActiveView

M_TO_FT = 1 / 0.3048
FACES = {
    "N1": "N1 - estreita, rooftop no 30º",
    "N2": "N2 - estreita, apto no 30º",
    "L1": "L1 - larga, terraço à esquerda",
    "L2": "L2 - larga, terraço à direita",
}


def to_float(text):
    return float(text.strip().replace(",", "."))


def read_csv(path):
    with io.open(path, encoding="utf-8-sig") as f:
        lines = [l.strip() for l in f if l.strip()]
    header = lines[0].split(";")
    return [dict(zip(header, l.split(";"))) for l in lines[1:]]


def pick_region_type():
    types = FilteredElementCollector(doc).OfClass(FilledRegionType)
    name_to_type = {Element.Name.GetValue(t): t for t in types}
    selected = forms.SelectFromList.show(
        sorted(name_to_type.keys()),
        title="Tipo de região preenchida",
        multiselect=False,
    )
    return name_to_type.get(selected) if selected else None


def ensure_work_plane():
    t = Transaction(doc, "Plano de trabalho da vista")
    t.Start()
    plane = Plane.CreateByNormalAndOrigin(view.ViewDirection, view.Origin)
    view.SketchPlane = SketchPlane.Create(doc, plane)
    t.Commit()


def pick_corner():
    try:
        return uidoc.Selection.PickPoint(
            "Clique na quina ESQUERDA da fachada (Esc cancela)"
        )
    except OperationCanceledException:
        return None


def rectangle(corner, right, x0, x1, z0, z1):
    def pt(x, z):
        return XYZ(corner.X + right.X * x, corner.Y + right.Y * x, z)

    pts = [pt(x0, z0), pt(x1, z0), pt(x1, z1), pt(x0, z1)]
    loop = CurveLoop()
    for a, b in zip(pts, pts[1:] + pts[:1]):
        loop.Append(Line.CreateBound(a, b))
    return List[CurveLoop]([loop])


def create_regions(rows, region_type, corner, levels):
    right = view.RightDirection
    created, missing = 0, set()
    for row in rows:
        base_lvl = levels.get(row["base_level"])
        top_lvl = levels.get(row["top_level"])
        if base_lvl is None or top_lvl is None:
            missing.add(row["base_level"] if base_lvl is None else row["top_level"])
            continue
        z0 = base_lvl.ProjectElevation + to_float(row["base_offset"]) * M_TO_FT
        z1 = top_lvl.ProjectElevation + to_float(row["top_offset"]) * M_TO_FT
        x0 = to_float(row["x_ini"]) * M_TO_FT
        x1 = to_float(row["x_fim"]) * M_TO_FT
        loops = rectangle(corner, right, x0, x1, z0, z1)
        region = FilledRegion.Create(doc, region_type.Id, view.Id, loops)
        comments = region.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        if comments and not comments.IsReadOnly:
            comments.Set(row["id"])
        created += 1
    return created, missing


t = None
try:
    if view.ViewType not in (ViewType.Elevation, ViewType.Section):
        forms.alert("Abra uma vista de elevação da fachada.", exitscript=True)

    csv_path = forms.pick_file(file_ext="csv", title="CSV da paginação")
    if not csv_path:
        forms.alert("Nenhum CSV escolhido.", exitscript=True)

    choice = forms.CommandSwitchWindow.show(
        sorted(FACES.values()), message="Qual fachada é esta vista?"
    )
    if not choice:
        forms.alert("Nenhuma fachada escolhida.", exitscript=True)
    face = [k for k, v in FACES.items() if v == choice][0]

    rows = [r for r in read_csv(csv_path) if r["face"] == face]
    if not rows:
        forms.alert("O CSV não tem manchas da fachada {}.".format(face), exitscript=True)

    region_type = pick_region_type()
    if region_type is None:
        forms.alert("Nenhum tipo de região escolhido.", exitscript=True)

    ensure_work_plane()
    corner = pick_corner()
    if corner is None:
        forms.alert("Quina não escolhida.", exitscript=True)

    levels = {l.Name: l for l in FilteredElementCollector(doc).OfClass(Level)}

    t = Transaction(doc, "Paginação de fachada {}".format(face))
    t.Start()
    created, missing = create_regions(rows, region_type, corner, levels)
    t.Commit()

    msg = "{} manchas criadas na fachada {}.".format(created, face)
    if missing:
        msg += "\n\nNíveis não encontrados (manchas puladas):\n" + "\n".join(sorted(missing))
    forms.alert(msg)

except Exception:
    if t is not None and t.HasStarted() and not t.HasEnded():
        t.RollBack()
    helpers.print_error("Falha ao criar a paginação da fachada")
