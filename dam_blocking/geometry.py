from __future__ import annotations

from dataclasses import dataclass
from math import hypot, isclose
from typing import Iterable, Sequence


@dataclass(frozen=True)
class Point2D:
    x: float
    z: float

    def rounded(self, digits: int = 9) -> tuple[float, float]:
        return (round(self.x, digits), round(self.z, digits))

    def distance_to(self, other: "Point2D") -> float:
        return hypot(self.x - other.x, self.z - other.z)


def almost_equal(a: float, b: float, tol: float = 1e-6) -> bool:
    return abs(a - b) <= tol


def same_point(a: Point2D, b: Point2D, tol: float = 1e-6) -> bool:
    return a.distance_to(b) <= tol


def polygon_area(points: Sequence[Point2D]) -> float:
    if len(points) < 3:
        return 0.0
    area = 0.0
    for i, point in enumerate(points):
        nxt = points[(i + 1) % len(points)]
        area += point.x * nxt.z - nxt.x * point.z
    return area * 0.5


def point_on_segment(point: Point2D, a: Point2D, b: Point2D, tol: float = 1e-6) -> bool:
    cross = (point.z - a.z) * (b.x - a.x) - (point.x - a.x) * (b.z - a.z)
    if abs(cross) > tol:
        return False
    min_x = min(a.x, b.x) - tol
    max_x = max(a.x, b.x) + tol
    min_z = min(a.z, b.z) - tol
    max_z = max(a.z, b.z) + tol
    return min_x <= point.x <= max_x and min_z <= point.z <= max_z


def segment_parameter(point: Point2D, a: Point2D, b: Point2D, tol: float = 1e-6) -> float:
    if not point_on_segment(point, a, b, tol):
        raise ValueError(f"Point {point} is not on segment {a} -> {b}.")
    dx = b.x - a.x
    dz = b.z - a.z
    denom = dx * dx + dz * dz
    if denom <= tol * tol:
        return 0.0
    return ((point.x - a.x) * dx + (point.z - a.z) * dz) / denom


def orientation(a: Point2D, b: Point2D, c: Point2D) -> float:
    return (b.x - a.x) * (c.z - a.z) - (b.z - a.z) * (c.x - a.x)


def segments_intersect(a: Point2D, b: Point2D, c: Point2D, d: Point2D, tol: float = 1e-6) -> bool:
    o1 = orientation(a, b, c)
    o2 = orientation(a, b, d)
    o3 = orientation(c, d, a)
    o4 = orientation(c, d, b)

    if abs(o1) <= tol and point_on_segment(c, a, b, tol):
        return True
    if abs(o2) <= tol and point_on_segment(d, a, b, tol):
        return True
    if abs(o3) <= tol and point_on_segment(a, c, d, tol):
        return True
    if abs(o4) <= tol and point_on_segment(b, c, d, tol):
        return True
    return (o1 > tol) != (o2 > tol) and (o3 > tol) != (o4 > tol)


def segment_intersection_point(
    a: Point2D, b: Point2D, c: Point2D, d: Point2D, tol: float = 1e-6
) -> Point2D | None:
    if not segments_intersect(a, b, c, d, tol):
        return None

    x1, y1 = a.x, a.z
    x2, y2 = b.x, b.z
    x3, y3 = c.x, c.z
    x4, y4 = d.x, d.z
    denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(denom) <= tol:
        for candidate in (a, b, c, d):
            if point_on_segment(candidate, a, b, tol) and point_on_segment(candidate, c, d, tol):
                return candidate
        return None
    px = ((x1 * y2 - y1 * x2) * (x3 - x4) - (x1 - x2) * (x3 * y4 - y3 * x4)) / denom
    pz = ((x1 * y2 - y1 * x2) * (y3 - y4) - (y1 - y2) * (x3 * y4 - y3 * x4)) / denom
    return Point2D(px, pz)


def point_in_polygon(point: Point2D, polygon: Sequence[Point2D], tol: float = 1e-6) -> bool:
    for i, vertex in enumerate(polygon):
        if point_on_segment(point, vertex, polygon[(i + 1) % len(polygon)], tol):
            return True

    inside = False
    j = len(polygon) - 1
    for i, pi in enumerate(polygon):
        pj = polygon[j]
        intersects = (pi.z > point.z) != (pj.z > point.z)
        if intersects:
            x_at_z = (pj.x - pi.x) * (point.z - pi.z) / (pj.z - pi.z) + pi.x
            if point.x < x_at_z:
                inside = not inside
        j = i
    return inside


def unique_sorted(values: Iterable[float], tol: float = 1e-6) -> list[float]:
    result: list[float] = []
    for value in sorted(values):
        if not result or abs(value - result[-1]) > tol:
            result.append(value)
    return result


class Polyline2D:
    def __init__(self, points: Sequence[Point2D], tolerance: float = 1e-6) -> None:
        if len(points) < 2:
            raise ValueError("A polyline requires at least two points.")
        self.points = tuple(points)
        self.tolerance = tolerance
        self._prefix_lengths = [0.0]
        total = 0.0
        for a, b in self.segments:
            total += a.distance_to(b)
            self._prefix_lengths.append(total)

    @property
    def segments(self) -> list[tuple[Point2D, Point2D]]:
        return list(zip(self.points, self.points[1:]))

    def point_on(self, point: Point2D) -> bool:
        return any(point_on_segment(point, a, b, self.tolerance) for a, b in self.segments)

    def locate(self, point: Point2D) -> tuple[int, float, float]:
        for index, (a, b) in enumerate(self.segments):
            if point_on_segment(point, a, b, self.tolerance):
                t = segment_parameter(point, a, b, self.tolerance)
                distance = self._prefix_lengths[index] + a.distance_to(b) * t
                return index, t, distance
        raise ValueError(f"Point {point} is not on the polyline.")

    def path_between(self, start: Point2D, end: Point2D) -> list[Point2D]:
        start_index, _, start_distance = self.locate(start)
        end_index, _, end_distance = self.locate(end)
        if start_distance <= end_distance:
            path = [start]
            for vertex in self.points[start_index + 1 : end_index + 1]:
                if not same_point(vertex, path[-1], self.tolerance):
                    path.append(vertex)
            if not same_point(path[-1], end, self.tolerance):
                path.append(end)
            return path

        reversed_path = self.path_between(end, start)
        return list(reversed(reversed_path))


def interpolate(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def isclose_point(a: Point2D, b: Point2D, tol: float = 1e-6) -> bool:
    return isclose(a.x, b.x, abs_tol=tol) and isclose(a.z, b.z, abs_tol=tol)
