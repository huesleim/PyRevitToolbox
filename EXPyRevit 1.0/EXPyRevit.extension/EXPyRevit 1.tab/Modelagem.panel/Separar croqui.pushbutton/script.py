# -*- coding: utf-8 -*-

from Autodesk.Revit.UI.Selection import ObjectType, ISelectionFilter
from Autodesk.Revit.Exceptions import OperationCanceledException
from Autodesk.Revit.DB import (
    BuiltInParameter,
    Ceiling,
    CurveLoop,
    Floor,
    Transaction,
)
from pyrevit import forms
import helpers

uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document

SUPPORTED = (Floor, Ceiling)

HEIGHT_PARAMS = {
    Floor: BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM,
    Ceiling: BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM,
}


class GeometrySelectionFilter(ISelectionFilter):
    def AllowElement(self, elem):
        return isinstance(elem, SUPPORTED)

    def AllowReference(self, reference, position):
        return False


def element_class(elem):
    return next(cls for cls in SUPPORTED if isinstance(elem, cls))


def pick_element():
    ref = uidoc.Selection.PickObject(
        ObjectType.Element,
        GeometrySelectionFilter(),
        "Escolha um piso ou forro"
    )
    return doc.GetElement(ref.ElementId)


def get_profile(elem):
    """Lista de contornos; cada contorno é uma lista de curvas."""
    sketch = doc.GetElement(elem.SketchId)
    return [list(curve_array) for curve_array in sketch.Profile]


def area_calc(points):
    n = len(points)
    area = 0.0
    for i in range(n):
        x0, y0 = points[i].X, points[i].Y
        x1, y1 = points[(i+1) % n].X, points[(i+1) % n].Y
        area += (x0 * y1) - (x1 * y0)
    return abs(area) / 2


def process_profile(elem):

    curve_array_objects_dict = {}

    for i, curves in enumerate(get_profile(elem)):

        points_list = []
        for curve in curves:
            points_list.extend(curve.Tessellate())

        curve_array_objects_dict[i] = {
            "curves": curves,
            "points": points_list,
            "area": area_calc(points_list),
        }

    return curve_array_objects_dict


def check_if_inside(point, polygon_points):
    x, y = point.X, point.Y
    n = len(polygon_points)
    inside = False

    for l in range(n):
        x0, y0 = polygon_points[l].X, polygon_points[l].Y
        x1, y1 = polygon_points[(l + 1) % n].X, polygon_points[(l + 1) % n].Y

        intersects = ((y0 > y) != (y1 > y)) and (
            x < (x1 - x0) * (y - y0) / (y1 - y0) + x0
        )

        if intersects:
            inside = not inside

    return inside


def compare_all_polygons(curve_array_objects_dict):
    polygon_relationship = {}
    for i in curve_array_objects_dict:
        polygon_parents = []

        for j in curve_array_objects_dict:
            if i == j:
                continue
            point = curve_array_objects_dict[i]["points"][0]
            polygon_points = curve_array_objects_dict[j]["points"]
            result = check_if_inside(point, polygon_points)

            if result: polygon_parents.append(j)
        polygon_relationship[i] = polygon_parents
    return polygon_relationship


def resolve_parentship(polygon_relationship, curve_array_objects_dict):
    parentship = {}

    for i in polygon_relationship:

        smallest_area = float("inf")
        closest_parent = None

        for j in polygon_relationship[i]:
            area_j = curve_array_objects_dict[j]["area"]

            if area_j < smallest_area:
                smallest_area = area_j
                closest_parent = j

        parentship.setdefault(closest_parent, []).append(i)

    return parentship


def build_groups(loop, parentship, curve_array_objects_dict):

    profile = [curve_array_objects_dict[loop]["curves"]]

    children = parentship.get(loop, [])

    for child in children:
        profile.append(curve_array_objects_dict[child]["curves"])

    groups = [profile]

    for child in children:
        for grandchild in parentship.get(child, []):
            groups.extend(
                build_groups(grandchild, parentship, curve_array_objects_dict)
            )

    return groups


def to_curve_loops(group):
    curve_loops = []
    for curves in group:
        cl = CurveLoop()
        for c in curves:
            cl.Append(c)
        curve_loops.append(cl)
    return curve_loops


def create_one(elem, group):
    cls = element_class(elem)
    type_id = elem.GetTypeId()
    level_id = elem.LevelId

    if cls is Floor:
        return Floor.Create(doc, to_curve_loops(group), type_id, level_id)

    return Ceiling.Create(doc, to_curve_loops(group), type_id, level_id)


def create_elements(elem, parentship, curve_array_objects_dict, height):
    roots = parentship.get(None, [])
    groups = []
    for root in roots:
        groups.extend(build_groups(root, parentship, curve_array_objects_dict))

    if len(groups) < 2:
        forms.alert("O elemento tem só um contorno; nada a separar.")
        return

    height_param = HEIGHT_PARAMS[element_class(elem)]

    t = Transaction(doc, "Separar croqui")
    t.Start()

    try:
        for group in groups:
            new_elem = create_one(elem, group)
            new_elem.get_Parameter(height_param).Set(height)
        doc.Delete(elem.Id)
        t.Commit()
        forms.alert("{} elementos criados.".format(len(groups)))

    except Exception:
        t.RollBack()
        helpers.print_error("Falha ao separar croqui")


try:
    elem = pick_element()
    height = elem.get_Parameter(HEIGHT_PARAMS[element_class(elem)]).AsDouble()
    curve_array_objects_dict = process_profile(elem)
    polygon_relationship = compare_all_polygons(curve_array_objects_dict)
    parentship = resolve_parentship(polygon_relationship, curve_array_objects_dict)
    create_elements(elem, parentship, curve_array_objects_dict, height)

except OperationCanceledException:
    pass

except Exception:
    helpers.print_error("Falha geral no script")
