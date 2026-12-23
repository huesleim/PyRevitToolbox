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
from sketch_geometry import (
    area_calc,
    build_groups,
    compare_all_polygons,
    resolve_parentship,
)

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
    sketch = doc.GetElement(elem.SketchId)
    return [list(curve_array) for curve_array in sketch.Profile]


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
