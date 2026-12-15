# -*- coding: utf-8 -*-
import helpers
from pyrevit import forms
from Autodesk.Revit.DB import (
    BoundingBoxXYZ,
    BuiltInCategory,
    Element,
    ElementCategoryFilter,
    FilteredElementCollector,
    FindReferenceTarget,
    ReferenceIntersector,
    SpotDimensionType,
    Transaction,
    Transform,
    View3D,
    ViewFamily,
    ViewFamilyType,
    XYZ,
)

RAY_HEIGHT = 3.0    # pés acima do ponto sondado (origem do raio)
BOX_BELOW = 5.0     # pés abaixo da tag mais baixa (caixa de corte da vista auxiliar)
BOX_ABOVE = 10.0    # pés acima da tag mais alta
BOX_MARGIN = 50.0   # folga XY em volta das tags
PROBE_STEPS = 20    # passos do ponto da tag até o ponto do ambiente
MAX_SKIPPED = 20    # ambientes pulados listados no aviso final
GAP_PAPER_MM = 1.5  # folga entre a tag e a cota, em mm de papel (igual em qualquer escala)
CALIBRATION_MM = 50.0  # mm de papel: texto da cota provisória acima da seta (medição do texto)


def resolve_helper_view(doc, tags_data):
    view_types = FilteredElementCollector(doc).OfClass(ViewFamilyType).ToElements()
    view3d_type = next(
        vt for vt in view_types if vt.ViewFamily == ViewFamily.ThreeDimensional
    )
    helper_view = View3D.CreateIsometric(doc, view3d_type.Id)

    # Caixa de corte: só o pavimento da vista, para o raio não enxergar a torre inteira
    points = [data["location"] for data in tags_data.values()]
    box = BoundingBoxXYZ()
    box.Min = XYZ(
        min(p.X for p in points) - BOX_MARGIN,
        min(p.Y for p in points) - BOX_MARGIN,
        min(p.Z for p in points) - BOX_BELOW,
    )
    box.Max = XYZ(
        max(p.X for p in points) + BOX_MARGIN,
        max(p.Y for p in points) + BOX_MARGIN,
        max(p.Z for p in points) + BOX_ABOVE,
    )
    helper_view.SetSectionBox(box)
    doc.Regenerate()
    return helper_view


def resolve_tagged_rooms(existing_room_tags):
    tags_data = {}
    for tag in existing_room_tags:
        if tag.IsOrphaned:
            continue

        if tag.IsTaggingLink:
            link_elem_id = tag.TaggedRoomId
            link_instance = doc.GetElement(link_elem_id.LinkInstanceId)
            link_doc = link_instance.GetLinkDocument()
            room = link_doc.GetElement(link_elem_id.LinkedElementId)
            transform = link_instance.GetTotalTransform()
        else:
            room = tag.Room
            transform = Transform.Identity

        if room is None:
            continue

        if room.Location is None or room.Area == 0:
            continue

        room_name = Element.Name.GetValue(room)
        extents = view_extents(tag.get_BoundingBox(currentview))

        tags_data[tag] = {
            "room": room_name,
            "room_obj": room,
            "transform": transform,
            "location": tag.Location.Point,
            "tag_extents": extents,
            "anchor": bottom_center(extents, tag.Location.Point.Z),
        }

    return tags_data


def view_extents(bbox):
    """(min, max) da caixa na horizontal e na vertical da vista."""
    right = currentview.RightDirection
    up = currentview.UpDirection
    corners = [XYZ(x, y, 0) for x in (bbox.Min.X, bbox.Max.X) for y in (bbox.Min.Y, bbox.Max.Y)]
    rs = [c.DotProduct(right) for c in corners]
    us = [c.DotProduct(up) for c in corners]
    return min(rs), max(rs), min(us), max(us)


def bottom_center(extents, z):
    """Ponto no centro horizontal e na borda de baixo da caixa."""
    min_r, max_r, min_u, _ = extents
    p = currentview.RightDirection * ((min_r + max_r) / 2) + currentview.UpDirection * min_u
    return XYZ(p.X, p.Y, z)


def resolve_gap():
    return GAP_PAPER_MM / 304.8 * currentview.Scale


def overlap_shift(spot_elevation, data, gap):
    """(dr, du_centered, du): dr centraliza a caixa da cota no centro horizontal
    da tag; du_centered e du descem (negativo, direção 'up' da vista) para a
    caixa ficar a 'gap' abaixo da caixa inteira da tag, com e sem centralizar."""
    doc.Regenerate()
    bbox = spot_elevation.get_BoundingBox(currentview)
    if bbox is None:
        return 0.0, 0.0, 0.0
    extents = view_extents(bbox)
    tag_min_r, tag_max_r = data["tag_extents"][:2]
    dr = (tag_min_r + tag_max_r) / 2 - (extents[0] + extents[1]) / 2
    return dr, drop_shift(extents, data, gap, dr), drop_shift(extents, data, gap, 0.0)


def drop_shift(extents, data, gap, dr):
    """Quanto descer a caixa (deslocada 'dr' na horizontal) para não sobrepor a tag. 0 se não sobrepõe."""
    tag_min_r, tag_max_r, tag_min_u, tag_max_u = data["tag_extents"]
    min_r, max_r, min_u, max_u = extents
    overlaps = (
        min_r + dr < tag_max_r and max_r + dr > tag_min_r
        and min_u < tag_max_u and max_u > tag_min_u - gap
    )
    if not overlaps:
        return 0.0
    return (tag_min_u - gap) - max_u


def in_room(data, point):
    room = data["room_obj"]
    local = data["transform"].Inverse.OfPoint(point)
    return room.IsPointInRoom(XYZ(local.X, local.Y, room.Location.Point.Z + 1.0))


def find_probe_point(data):
    """Ponto da tag se estiver dentro do ambiente; senão anda em direção ao ponto do ambiente."""
    tag_point = data["location"]
    if in_room(data, tag_point):
        return tag_point

    center = data["transform"].OfPoint(data["room_obj"].Location.Point)
    for i in range(1, PROBE_STEPS + 1):
        f = float(i) / PROBE_STEPS
        point = XYZ(
            tag_point.X + (center.X - tag_point.X) * f,
            tag_point.Y + (center.Y - tag_point.Y) * f,
            tag_point.Z,
        )
        if in_room(data, point):
            return point
    return None


def cast_down(intersector, point):
    origin = XYZ(point.X, point.Y, point.Z + RAY_HEIGHT)
    intersections = intersector.Find(origin, XYZ(0, 0, -1))
    if not intersections:
        return None
    return min(intersections, key=lambda i: i.Proximity).GetReference()


def resolve_reference(tags_data, helper_view, offset):
    filter = ElementCategoryFilter(BuiltInCategory.OST_Floors)
    intersector = ReferenceIntersector(filter, FindReferenceTarget.Face, helper_view)
    intersector.FindReferencesInRevitLinks = True

    up = currentview.UpDirection

    for data in tags_data.values():
        probe = find_probe_point(data)
        if probe is None:
            data["skip"] = "nenhum ponto dentro do ambiente"
            continue

        # Ponto padrão: logo abaixo da tag. Sem linha de chamada se cair no piso do ambiente.
        below = data["anchor"] - up * offset
        data["below"] = below
        if in_room(data, below):
            data["reference"] = cast_down(intersector, below)
        # Piso no ponto do ambiente: origem da linha de chamada, se precisar
        data["probe_reference"] = cast_down(intersector, probe)
        if not data.get("reference") and not data["probe_reference"]:
            data["skip"] = "sem piso abaixo"

    return intersector


def new_spot(reference, origin, text_point, gap):
    """Cota sem linha de chamada em 'origin', ou com chamada até 'text_point'."""
    if text_point is None:
        spot_elevation = doc.Create.NewSpotElevation(
            currentview, reference, origin, origin, origin, origin, False
        )
    else:
        end = text_point + currentview.RightDirection * gap
        spot_elevation = doc.Create.NewSpotElevation(
            currentview, reference, origin, text_point, end, origin, True
        )
    new_id = spot_elevation.ChangeTypeId(selected_type.Id)  # o id pode mudar
    return doc.GetElement(new_id) or spot_elevation


def place_without_leader(data, intersector, gap):
    """Cota no ponto padrão; se sobrepõe a tag, recria mais abaixo.
    Retorna False se o ponto deslocado sair do ambiente (vira linha de chamada)."""
    reference = data["reference"]
    spot_elevation = new_spot(reference, reference.GlobalPoint, None, gap)
    dr, du_centered, du = overlap_shift(spot_elevation, data, gap)
    if abs(dr) < 1e-6 and du_centered == 0.0:
        return True

    # Cota sem chamada não pode ser movida (sai da referência): apaga e recria.
    # Tenta o ponto centralizado; fora do ambiente, o ponto sem centralizar.
    # O piso é procurado no ponto final.
    origin = reference.GlobalPoint
    right = currentview.RightDirection
    up = currentview.UpDirection
    targets = (origin + right * dr + up * du_centered, origin + up * du)
    doc.Delete(spot_elevation.Id)
    for target in targets:
        moved = cast_down(intersector, target) if in_room(data, target) else None
        if moved:
            new_spot(moved, moved.GlobalPoint, None, gap)
            return True
    return False


def measure_leader_text(reference, gap):
    """Distância da ponta da chamada até o topo do texto (direção 'up' da vista),
    lida numa cota provisória com o texto bem acima da seta. A caixa da cota com
    chamada inclui a linha até a seta, por isso o texto é medido assim."""
    up = currentview.UpDirection
    origin = reference.GlobalPoint
    text_point = origin + up * (CALIBRATION_MM / 304.8 * currentview.Scale)
    spot_elevation = new_spot(reference, origin, text_point, gap)
    doc.Regenerate()
    bbox = spot_elevation.get_BoundingBox(currentview)
    doc.Delete(spot_elevation.Id)
    if bbox is None:
        return 0.0
    return view_extents(bbox)[3] - text_point.DotProduct(up)


def place_with_leader(data, text_top, gap):
    """Seta no piso do ambiente; texto abaixo da caixa inteira da tag."""
    up = currentview.UpDirection
    reference = data["probe_reference"]
    origin = reference.GlobalPoint
    below = data["below"]
    text_point = XYZ(below.X, below.Y, origin.Z)
    # desce (só para baixo) até o topo do texto ficar a 'gap' abaixo da tag
    du = (data["tag_extents"][2] - gap - text_top) - text_point.DotProduct(up)
    if du < 0:
        text_point = text_point + up * du
    new_spot(reference, origin, text_point, gap)


def create_elevations(tags_data, intersector, gap):
    created, with_leader, skipped = 0, 0, []
    text_top = None  # medido uma vez, na primeira cota com chamada
    for data in tags_data.values():
        if "skip" in data:
            skipped.append("{} ({})".format(data["room"], data["skip"]))
            continue

        try:
            placed = data.get("reference") and place_without_leader(data, intersector, gap)
            if not placed:
                if not data["probe_reference"]:
                    skipped.append("{} (sem piso para a linha de chamada)".format(data["room"]))
                    continue
                if text_top is None:
                    text_top = measure_leader_text(data["probe_reference"], gap)
                place_with_leader(data, text_top, gap)
                with_leader += 1
            created += 1
        except Exception:
            helpers.print_error("Não foi possível criar cota para: {}".format(data["room"]))
            skipped.append("{} (erro)".format(data["room"]))

    msg = "Cotas criadas: {} ({} com linha de chamada).".format(created, with_leader)
    if skipped:
        msg += "\n\nPulados:\n" + "\n".join(skipped[:MAX_SKIPPED])
        if len(skipped) > MAX_SKIPPED:
            msg += "\n... (+{})".format(len(skipped) - MAX_SKIPPED)
    return msg


uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document
currentview = doc.ActiveView
t = Transaction(doc, "Colocar elevações de ponto")

try:
    elevation_types = (
        FilteredElementCollector(doc).OfClass(SpotDimensionType).ToElements()
    )
    name_to_type = {Element.Name.GetValue(et): et for et in elevation_types}
    selected_name = forms.SelectFromList.show(list(name_to_type.keys()))

    if not selected_name:
        forms.alert("Nenhum tipo de elevação de ponto selecionado.", exitscript=True)

    selected_type = name_to_type[selected_name]

    existing_room_tags = (
        FilteredElementCollector(doc, currentview.Id)
        .OfCategory(BuiltInCategory.OST_RoomTags)
        .WhereElementIsNotElementType()
        .ToElements()
    )

    tags_data = resolve_tagged_rooms(existing_room_tags)
    if not tags_data:
        forms.alert("Nenhuma tag de ambiente válida na vista.", exitscript=True)

    t.Start()
    offset = resolve_gap()
    helper_view = resolve_helper_view(doc, tags_data)
    intersector = resolve_reference(tags_data, helper_view, offset)
    msg = create_elevations(tags_data, intersector, offset)
    doc.Delete(helper_view.Id)
    t.Commit()
    forms.alert(msg)  # depois do commit

except Exception:
    helpers.print_error("Falha ao cotar níveis")
    if t.HasStarted():
        t.RollBack()
