"""Axis-aligned footprints: never infer clearance from the centre alone."""
import math

ROBOT_SIZE = (0.4, 0.4, 0.25)
HUMAN_SIZE = (0.3, 0.3, 0.8)
ZONE_CENTRES = (0.0, 2.0, 4.0)
BAY_Y = -1.3
STATIONS = {1: (-2.2, 0.0), 2: (6.2, 0.0)}


def intersects(position, size, bounds):
    x, y = position
    xmin, xmax, ymin, ymax = bounds
    return (x + size[0] / 2 > xmin + 1e-8 and x - size[0] / 2 < xmax - 1e-8
            and y + size[1] / 2 > ymin + 1e-8 and y - size[1] / 2 < ymax - 1e-8)


def zones_at(position, size=ROBOT_SIZE):
    return {z for z, x in enumerate(ZONE_CENTRES)
            if intersects(position, size, (x - 1, x + 1, -0.5, 0.5))}


def bays_at(position):
    return {z for z, x in enumerate(ZONE_CENTRES)
            if intersects(position, ROBOT_SIZE, (x - 0.45, x + 0.45, -1.8, -0.8))}


def advance(position, target, distance):
    dx, dy = target[0] - position[0], target[1] - position[1]
    length = math.hypot(dx, dy)
    if length <= distance + 1e-8:
        return tuple(target)
    return position[0] + dx / length * distance, position[1] + dy / length * distance
