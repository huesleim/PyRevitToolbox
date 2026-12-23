# -*- coding: utf-8 -*-
def area_calc(points):
    n = len(points)
    area = 0.0
    for i in range(n):
        x0, y0 = points[i].X, points[i].Y
        x1, y1 = points[(i+1) % n].X, points[(i+1) % n].Y
        area += (x0 * y1) - (x1 * y0)
    return abs(area) / 2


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
