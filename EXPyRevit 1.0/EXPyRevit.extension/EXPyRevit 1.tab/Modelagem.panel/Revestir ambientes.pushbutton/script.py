# -*- coding: utf-8 -*-
from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    BuiltInCategory,
    BuiltInParameter,
    CurveLoop,
    Element,
    ElementIntersectsSolidFilter,
    ElementMulticategoryFilter,
    ElementTransformUtils,
    FailureProcessingResult,
    FailureResolutionType,
    FailureSeverity,
    FilteredElementCollector,
    Floor,
    FloorType,
    GeometryCreationUtilities,
    IFailuresPreprocessor,
    JoinGeometryUtils,
    Level,
    Line,
    SpatialElementBoundaryLocation,
    SpatialElementBoundaryOptions,
    SpecTypeId,
    Transaction,
    TransactionGroup,
    TransactionStatus,
    Transform,
    UnitFormatUtils,
    Wall,
    WallKind,
    WallLocationLine,
    WallType,
    XYZ,
)
from Autodesk.Revit.DB.Architecture import RoomTag
from Autodesk.Revit.Exceptions import OperationCanceledException
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType
from pyrevit import forms, script

import helpers
from helpers import log, print_error

uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document

INCLUDE_COLUMNS = True
COLUMN_CATEGORIES = (
    int(BuiltInCategory.OST_Columns),
    int(BuiltInCategory.OST_StructuralColumns),
)
DEFAULT_HEIGHT_FT = 280 / 30.48
PROBE_STEP_FT = 3 / 30.48
FACE_ON_BOUNDARY = int(WallLocationLine.FinishFaceExterior)
WALL_CENTER = int(WallLocationLine.WallCenterline)
LAYER_MAX_FT = 5.001 / 30.48
BEHIND_STEP_FT = 1 / 30.48
BEHIND_PROBE_SIZE_FT = 0.6 / 30.48
ALIGN_TOL_FT = 0.05 / 30.48
HOST_CATEGORIES = List[BuiltInCategory]([
    BuiltInCategory.OST_Walls,
    BuiltInCategory.OST_Columns,
    BuiltInCategory.OST_StructuralColumns,
])


class CladdingFailures(IFailuresPreprocessor):

    def PreprocessFailures(self, failures_accessor):
        resolved = False
        for failure in failures_accessor.GetFailureMessages():
            if failure.GetSeverity() == FailureSeverity.Warning:
                failures_accessor.DeleteWarning(failure)
            elif failure.HasResolutionOfType(FailureResolutionType.DetachElements):
                failure.SetCurrentResolutionType(FailureResolutionType.DetachElements)
                failures_accessor.ResolveFailure(failure)
                resolved = True
            else:
                return FailureProcessingResult.ProceedWithRollBack
        if resolved:
            return FailureProcessingResult.ProceedWithCommit
        return FailureProcessingResult.Continue


def wall_transaction(name="Revestimento"):
    t = Transaction(doc, name)
    options = t.GetFailureHandlingOptions()
    options.SetFailuresPreprocessor(CladdingFailures())
    options.SetClearAfterRollback(True)
    t.SetFailureHandlingOptions(options)
    return t


def room_label(room):
    number = room.Number or ""
    name_param = room.get_Parameter(BuiltInParameter.ROOM_NAME)
    name = name_param.AsString() if name_param else ""
    return "{} - {} - {}".format(room.Level.Name, number, name)


class RoomTagFilter(ISelectionFilter):
    def AllowElement(self, element):
        return isinstance(element, RoomTag)

    def AllowReference(self, reference, position):
        return False


def pick_room_tags():
    preselected = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
    tags = [e for e in preselected if isinstance(e, RoomTag)]
    if tags:
        return tags
    try:
        refs = uidoc.Selection.PickObjects(
            ObjectType.Element,
            RoomTagFilter(),
            "Clique nas tags dos ambientes desta vista e depois em Concluir (Esc cancela)",
        )
    except OperationCanceledException:
        return []
    return [doc.GetElement(r) for r in refs]


def pick_rooms(skipped_tags):
    rooms = {}
    for tag in pick_room_tags():
        if tag.IsOrphaned or tag.IsTaggingLink:
            skipped_tags.append(tag)
            continue
        room = tag.Room
        if room is None or room.Area <= 0:
            skipped_tags.append(tag)
            continue
        rooms[room.UniqueId] = room
    return sorted(rooms.values(), key=lambda r: (r.Level.ProjectElevation, r.Number or ""))


def pick_wall_type():
    types = [
        wt
        for wt in FilteredElementCollector(doc).OfClass(WallType)
        if wt.Kind == WallKind.Basic
    ]
    name_to_type = {Element.Name.GetValue(wt): wt for wt in types}
    selected = forms.SelectFromList.show(
        sorted(name_to_type.keys()),
        title="Escolha o tipo de parede de revestimento",
        multiselect=False,
    )
    return name_to_type.get(selected) if selected else None


UNCONNECTED_LABEL = "Desconectado (sem nível no topo)"


def pick_top_level():
    levels = sorted(FilteredElementCollector(doc).OfClass(Level), key=lambda l: l.ProjectElevation)
    label_to_level = {
        "{} ({})".format(l.Name, format_length(l.ProjectElevation)): l for l in levels
    }
    labels = [UNCONNECTED_LABEL] + [
        "{} ({})".format(l.Name, format_length(l.ProjectElevation)) for l in levels
    ]
    selected = forms.SelectFromList.show(
        labels,
        title="Topo da parede: vincular a um nível?",
        multiselect=False,
    )
    if not selected:
        return False
    return label_to_level.get(selected)


def format_length(value):
    return UnitFormatUtils.Format(doc.GetUnits(), SpecTypeId.Length, value, True)


def parse_length(text):
    result = UnitFormatUtils.TryParse(doc.GetUnits(), SpecTypeId.Length, text)
    if isinstance(result, tuple):
        return result[1] if result[0] else None
    return None


def ask_length(prompt, default_value, allow_zero, allow_negative=False):
    while True:
        typed = forms.ask_for_string(prompt=prompt, default=format_length(default_value))
        if typed is None:
            return None
        value = parse_length(typed)
        if value is not None and (allow_negative or value > 0 or (allow_zero and value >= 0)):
            return value
        forms.alert("Valor inválido: '{}'. Use as unidades do projeto.".format(typed))


def ask_layers():
    while True:
        typed = forms.ask_for_string(
            prompt="Camadas de revestimento a ignorar (paredes de até 5 cm entre o ambiente e o osso)",
            default="0",
        )
        if typed is None:
            return None
        try:
            value = int(typed.strip())
        except ValueError:
            value = -1
        if value >= 0:
            return value
        forms.alert("Valor inválido: '{}'. Use um número inteiro (0, 1, 2...).".format(typed))


def pick_floor_type():
    types = [
        ft for ft in FilteredElementCollector(doc).OfClass(FloorType)
        if not ft.IsFoundationSlab
    ]
    name_to_type = {Element.Name.GetValue(ft): ft for ft in types}
    selected = forms.SelectFromList.show(
        sorted(name_to_type.keys()),
        title="Escolha o tipo de piso",
        multiselect=False,
    )
    return name_to_type.get(selected) if selected else None


def floor_thickness(floor_type):
    structure = floor_type.GetCompoundStructure()
    if structure is not None:
        return structure.GetWidth()
    param = floor_type.get_Parameter(BuiltInParameter.FLOOR_ATTR_DEFAULT_THICKNESS_PARAM)
    return param.AsDouble() if param else 0.0


def is_cladding_host(element):
    if isinstance(element, Wall):
        return element.WallType.Kind != WallKind.Curtain
    if INCLUDE_COLUMNS and element is not None and element.Category is not None:
        return element.Category.Id.IntegerValue in COLUMN_CATEGORIES
    return False


def flatten_to(curve, z):
    start = curve.GetEndPoint(0)
    return curve.CreateTransformed(Transform.CreateTranslation(XYZ(0, 0, z - start.Z)))


def midpoint(curve):
    return curve.Evaluate(0.5, True)


def room_side(curve, room, z_test):
    mid = midpoint(curve)
    tangent = curve.ComputeDerivatives(0.5, True).BasisX.Normalize()
    normal = XYZ.BasisZ.CrossProduct(tangent).Normalize()
    probe = XYZ(mid.X, mid.Y, z_test)
    if room.IsPointInRoom(probe + normal * PROBE_STEP_FT):
        return normal
    if room.IsPointInRoom(probe - normal * PROBE_STEP_FT):
        return normal.Negate()
    return None


def offset_toward(curve, direction, distance):
    offset = curve.CreateOffset(distance, XYZ.BasisZ)
    if (midpoint(offset) - midpoint(curve)).DotProduct(direction) < 0:
        offset = curve.CreateOffset(-distance, XYZ.BasisZ)
    return offset


def wall_top(room, top_height, top_level):
    if top_level is None:
        return top_height
    return top_level.ProjectElevation + top_height - room.Level.ProjectElevation


def probe_solid(point):
    h = BEHIND_PROBE_SIZE_FT / 2
    corners = [
        XYZ(point.X - h, point.Y - h, point.Z - h),
        XYZ(point.X + h, point.Y - h, point.Z - h),
        XYZ(point.X + h, point.Y + h, point.Z - h),
        XYZ(point.X - h, point.Y + h, point.Z - h),
    ]
    loop = CurveLoop()
    for i in range(4):
        loop.Append(Line.CreateBound(corners[i], corners[(i + 1) % 4]))
    loops = List[CurveLoop]()
    loops.Add(loop)
    return GeometryCreationUtilities.CreateExtrusionGeometry(loops, XYZ.BasisZ, 2 * h)


def element_behind(point, exclude_id):
    collector = (
        FilteredElementCollector(doc)
        .WherePasses(ElementMulticategoryFilter(HOST_CATEGORIES))
        .WhereElementIsNotElementType()
        .WherePasses(ElementIntersectsSolidFilter(probe_solid(point)))
    )
    for element in collector:
        if element.Id != exclude_id and is_cladding_host(element):
            return element
    return None


def is_layer(element):
    return isinstance(element, Wall) and element.Width <= LAYER_MAX_FT


def skip_layers(curve, host, inward, layers, probe_z):
    ignored = 0
    while ignored < layers and is_layer(host):
        mid = midpoint(curve)
        probe = XYZ(mid.X, mid.Y, probe_z) - inward * (host.Width + BEHIND_STEP_FT)
        behind = element_behind(probe, host.Id)
        if behind is None:
            break
        curve = offset_toward(curve, inward.Negate(), host.Width)
        host = behind
        ignored += 1
    return curve, host, ignored


def align_to(wall, target, inward, level_z):
    location = flatten_to(wall.Location.Curve, level_z)
    shift = (midpoint(target) - midpoint(location)).DotProduct(inward)
    if abs(shift) > ALIGN_TOL_FT:
        ElementTransformUtils.MoveElement(doc, wall.Id, inward * shift)


def clad_room(room, wall_type, base_offset, top_height, top_level, layers, summary):
    options = SpatialElementBoundaryOptions()
    options.SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish
    level_z = room.Level.ProjectElevation
    z_test = room.get_BoundingBox(None).Min.Z + 0.5
    min_length = doc.Application.ShortCurveTolerance
    label = room_label(room)
    unconnected_height = wall_top(room, top_height, top_level) - base_offset
    probe_z = level_z + base_offset + unconnected_height / 2

    for segments in room.GetBoundarySegments(options):
        for segment in segments:
            host = doc.GetElement(segment.ElementId)
            if not is_cladding_host(host):
                summary["skipped"] += 1
                continue
            curve = flatten_to(segment.GetCurve(), level_z)
            inward = room_side(curve, room, z_test) if curve.Length >= min_length else None
            if inward is None:
                summary["failed"] += 1
                continue
            curve, host, ignored = skip_layers(curve, host, inward, layers, probe_z)
            if ignored < layers:
                summary["no_layer"] += 1
            axis = offset_toward(curve, inward, wall_type.Width / 2)
            t = wall_transaction()
            try:
                t.Start()
                wall = Wall.Create(
                    doc, axis, wall_type.Id, room.LevelId,
                    unconnected_height, base_offset, False, False,
                )
                if top_level is not None:
                    wall.get_Parameter(BuiltInParameter.WALL_HEIGHT_TYPE).Set(top_level.Id)
                    wall.get_Parameter(BuiltInParameter.WALL_TOP_OFFSET).Set(top_height)
                wall.get_Parameter(BuiltInParameter.WALL_KEY_REF_PARAM).Set(WALL_CENTER)
                doc.Regenerate()
                if wall.Orientation.DotProduct(inward) > 0:
                    wall.Flip()
                wall.get_Parameter(BuiltInParameter.WALL_KEY_REF_PARAM).Set(FACE_ON_BOUNDARY)
                doc.Regenerate()
                if wall.Orientation.DotProduct(inward) > 0:
                    wall.Flip()
                    doc.Regenerate()
                align_to(wall, axis, inward, level_z)
                try:
                    JoinGeometryUtils.JoinGeometry(doc, wall, host)
                except Exception:
                    pass
                if t.Commit() == TransactionStatus.Committed:
                    summary["created"] += 1
                else:
                    summary["failed"] += 1
            except Exception:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
                summary["failed"] += 1
                print_error("Falha ao criar revestimento em {}".format(label))


def floor_loops(room):
    options = SpatialElementBoundaryOptions()
    options.SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish
    level_z = room.Level.ProjectElevation
    loops = List[CurveLoop]()
    for segments in room.GetBoundarySegments(options):
        loop = CurveLoop()
        for segment in segments:
            loop.Append(flatten_to(segment.GetCurve(), level_z))
        loops.Add(loop)
    return loops


def floor_room(room, floor_type, top_offset, summary):
    t = wall_transaction("Piso")
    try:
        t.Start()
        floor = Floor.Create(doc, floor_loops(room), floor_type.Id, room.LevelId)
        floor.get_Parameter(BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM).Set(top_offset)
        if t.Commit() == TransactionStatus.Committed:
            summary["floors"] += 1
        else:
            summary["floor_failed"] += 1
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        summary["floor_failed"] += 1
        print_error("Falha ao criar piso em {}".format(room_label(room)))


result = forms.CommandSwitchWindow.show(
    ["Revestir"],
    switches=["Paredes", "Piso"],
    message="Selecione o que revestir",
)
if not result or not result[0]:
    script.exit()
switches = result[1]
do_walls = switches["Paredes"]
do_floor = switches["Piso"]
if not do_walls and not do_floor:
    forms.alert("Escolha Paredes, Piso ou os dois.", exitscript=True)

skipped_tags = []
rooms = pick_rooms(skipped_tags)
if not rooms:
    forms.alert("Nenhuma tag de ambiente selecionada nesta vista.", exitscript=True)

if do_walls:
    wall_type = pick_wall_type()
    if wall_type is None:
        forms.alert("Nenhum tipo de parede selecionado.", exitscript=True)

    layers = ask_layers()
    if layers is None:
        script.exit()

    base_offset = ask_length("Altura inicial / deslocamento da base (unidades do projeto)", 0.0, True)
    if base_offset is None:
        script.exit()

    top_level = pick_top_level()
    if top_level is False:
        script.exit()

    while True:
        if top_level is None:
            top_height = ask_length(
                "Altura do topo, a partir do nível da base (unidades do projeto)", DEFAULT_HEIGHT_FT, False
            )
        else:
            top_height = ask_length(
                "Deslocamento superior a partir do nível {} (unidades do projeto)".format(top_level.Name),
                0.0, True, allow_negative=True,
            )
        if top_height is None:
            script.exit()
        lowest_top = min(wall_top(r, top_height, top_level) for r in rooms)
        if lowest_top > base_offset:
            break
        forms.alert(
            "O topo da parede ({}) precisa ficar acima do deslocamento da base ({}).".format(
                format_length(lowest_top), format_length(base_offset)
            )
        )

if do_floor:
    floor_type = pick_floor_type()
    if floor_type is None:
        forms.alert("Nenhum tipo de piso selecionado.", exitscript=True)

    floor_top = ask_length(
        "Elevação do TOPO do piso em relação ao nível do ambiente (unidades do projeto)\n"
        "Tipo: {}\nEspessura: {}".format(
            Element.Name.GetValue(floor_type), format_length(floor_thickness(floor_type))
        ),
        0.0, True, allow_negative=True,
    )
    if floor_top is None:
        script.exit()

summary = {"created": 0, "skipped": 0, "failed": 0, "no_layer": 0, "floors": 0, "floor_failed": 0}
group = TransactionGroup(doc, "Revestir ambientes")

try:
    group.Start()
    if do_floor:
        for room in rooms:
            floor_room(room, floor_type, floor_top, summary)
    if do_walls:
        for room in rooms:
            clad_room(room, wall_type, base_offset, top_height, top_level, layers, summary)
    group.Assimilate()

    lines = []
    if do_walls:
        lines.append(
            "{} paredes criadas.\n{} trechos ignorados (sem parede/pilar).\n{} falhas.".format(
                summary["created"], summary["skipped"], summary["failed"]
            )
        )
        if layers:
            lines.append("{} trechos sem camada para ignorar (parede de até 5 cm).".format(summary["no_layer"]))
    if do_floor:
        lines.append("{} pisos criados.\n{} falhas no piso.".format(
            summary["floors"], summary["floor_failed"]
        ))
    if skipped_tags:
        lines.append("{} tags ignoradas (vínculo, órfã ou ambiente aberto).".format(len(skipped_tags)))
    forms.alert("\n\n".join(lines))
except Exception:
    if group.HasStarted() and not group.HasEnded():
        group.RollBack()
    print_error("Falha geral no script")
