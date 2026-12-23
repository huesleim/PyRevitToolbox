from collections import namedtuple

import pytest

from sketch_geometry import (
    area_calc,
    build_groups,
    check_if_inside,
    compare_all_polygons,
    resolve_parentship,
)

Point = namedtuple("Point", "X Y")


def square(x, y, side):
    return [Point(x, y), Point(x + side, y), Point(x + side, y + side), Point(x, y + side)]


def split(*outlines):
    """Mesmo caminho do botao: contornos -> grupos, com o nome no lugar das curvas."""
    data = {
        i: {"curves": name, "points": points, "area": area_calc(points)}
        for i, (name, points) in enumerate(outlines)
    }
    parentship = resolve_parentship(compare_all_polygons(data), data)
    groups = []
    for root in parentship.get(None, []):
        groups.extend(build_groups(root, parentship, data))
    return sorted(sorted(group) for group in groups)


OUTER = ("piso", square(0, 0, 100))
HOLE = ("furo", square(10, 10, 60))
ISLAND = ("ilha", square(20, 20, 30))
ISLAND_HOLE = ("furo da ilha", square(25, 25, 10))


@pytest.mark.parametrize("points", [square(0, 0, 10), square(0, 0, 10)[::-1]])
def test_area_does_not_depend_on_direction(points):
    assert area_calc(points) == 100


def test_area_of_l_shape():
    points = [Point(0, 0), Point(4, 0), Point(4, 1), Point(1, 1), Point(1, 3), Point(0, 3)]
    assert area_calc(points) == 6


@pytest.mark.parametrize("x, y, expected", [(5, 5, True), (15, 5, False), (5, -1, False), (-1, 5, False)])
def test_point_in_square(x, y, expected):
    assert check_if_inside(Point(x, y), square(0, 0, 10)) is expected


def test_point_in_the_notch_of_a_concave_outline_is_outside():
    u_shape = [Point(0, 0), Point(9, 0), Point(9, 9), Point(6, 9), Point(6, 3), Point(3, 3), Point(3, 9), Point(0, 9)]
    assert not check_if_inside(Point(4.5, 6), u_shape)
    assert check_if_inside(Point(1.5, 6), u_shape)


def test_separate_outlines_become_separate_floors():
    assert split(("a", square(0, 0, 10)), ("b", square(20, 0, 10))) == [["a"], ["b"]]


def test_hole_stays_with_its_floor():
    assert split(OUTER, HOLE) == [["furo", "piso"]]


def test_island_inside_a_hole_becomes_its_own_floor():
    assert split(OUTER, HOLE, ISLAND) == [["furo", "piso"], ["ilha"]]


def test_hole_of_the_island_goes_with_the_island():
    assert split(OUTER, HOLE, ISLAND, ISLAND_HOLE) == [["furo", "piso"], ["furo da ilha", "ilha"]]


def test_order_of_the_outlines_does_not_change_the_result():
    outlines = [ISLAND_HOLE, HOLE, OUTER, ISLAND]
    assert split(*outlines) == split(*outlines[::-1])


def test_two_holes_in_the_same_floor():
    assert split(OUTER, ("f1", square(10, 10, 10)), ("f2", square(50, 50, 10))) == [["f1", "f2", "piso"]]
