# -*- coding: utf-8 -*-
"""Pure maths for DimCheck (no Revit imports)."""


def merge_runs(segments, angle_tol=1e-5):
    """Join consecutive collinear boundary segments of one closed loop.

    segments: [((x0, y0), (x1, y1), payload)] in loop order, straight only;
    use None for a curved segment (it breaks the run).
    Returns [{"start", "end", "parts": [payload], "before", "after"}] where
    before / after are the payloads of the neighbouring segments (the corners).
    """
    count = len(segments)

    def direction(segment):
        (x0, y0), (x1, y1), _ = segment
        dx, dy = x1 - x0, y1 - y0
        length = (dx * dx + dy * dy) ** 0.5
        if length <= 1e-12:
            return None
        return (dx / length, dy / length)

    def continues(a, b):
        if a is None or b is None:
            return False
        first = direction(a)
        second = direction(b)
        if first is None or second is None:
            return False
        ax, ay = first
        bx, by = second
        return abs(ax * by - ay * bx) <= angle_tol and ax * bx + ay * by > 0

    # begin at a real corner so no run is cut in half
    first = 0
    for index in range(count):
        if not continues(segments[index - 1], segments[index]):
            first = index
            break

    runs, index = [], 0
    while index < count:
        segment = segments[(first + index) % count]
        if segment is None or direction(segment) is None:
            index += 1
            continue
        last = index
        while last + 1 < count and continues(segments[(first + last) % count],
                                             segments[(first + last + 1) % count]):
            last += 1
        members = [segments[(first + i) % count] for i in range(index, last + 1)]
        before = segments[(first + index - 1) % count]
        after = segments[(first + last + 1) % count]
        runs.append({"start": members[0][0], "end": members[-1][1],
                     "parts": [m[2] for m in members],
                     "before": before[2] if before else None,
                     "after": after[2] if after else None})
        index = last + 1
    return runs


def clear_distances(length, openings, eps=1e-6):
    """Clear distances along one room side.

    openings: [(left, right, key)] measured from the side's start.
    Returns [(from_position, from_key, to_position, to_key)]; a key of None
    means the room corner. Openings above one another are treated as one.
    """
    inside = sorted([o for o in openings if o[1] > eps and o[0] < length - eps],
                    key=lambda o: (o[0], o[1]))
    if not inside:
        return []
    result, edge, edge_key = [], 0.0, None
    for left, right, key in inside:
        if left - edge > eps:
            result.append((edge, edge_key, left, key))
        if right > edge:
            edge, edge_key = right, key
    if length - edge > eps:
        result.append((edge, edge_key, length, None))
    return result


def fits_step(value_mm, tol_mm, step_mm):
    """True when the value is a multiple of step_mm (within tolerance)."""
    return abs(value_mm - step_mm * round(value_mm / float(step_mm))) <= tol_mm


def flatten_recesses(segments, is_curtain, max_jog):
    """A curtain wall set into a wall can step the Room boundary in or out.
    Project such segments back onto the wall line and drop the short jogs, so
    the Room side stays one straight run.

    segments: [((x0, y0), (x1, y1), payload) or None], one closed loop.
    """
    def line_of(segment):
        (x0, y0), (x1, y1), _ = segment
        dx, dy = x1 - x0, y1 - y0
        length = (dx * dx + dy * dy) ** 0.5
        if length <= 1e-12:
            return None
        return x0, y0, dx / length, dy / length, length

    result = list(segments)
    count = len(result)
    for index in range(count):
        segment = result[index]
        if segment is None or not is_curtain(segment[2]):
            continue
        line = line_of(segment)
        if line is None:
            continue
        ux, uy = line[2:4]
        # the nearest parallel wall segment on either side, across a short jog
        for direction in (-1, 1):
            jogs, step = [], 1
            while step <= 2:
                other = result[(index + direction * step) % count]
                if other is None or is_curtain(other[2]):
                    break
                other_line = line_of(other)
                if other_line is None:
                    break
                x0, y0, ox, oy, length = other_line
                if abs(ux * oy - uy * ox) < 1e-4 and ux * ox + uy * oy > 0:
                    def onto(point):
                        along = (point[0] - x0) * ox + (point[1] - y0) * oy
                        return (x0 + ox * along, y0 + oy * along)
                    start, end = onto(segment[0]), onto(segment[1])
                    result[index] = (start, end, segment[2])
                    break
                if length > max_jog:
                    break
                jogs.append((index + direction * step) % count)
                step += 1
            if result[index] is not segment:
                break

    kept = []
    for index in range(count):
        segment = result[index]
        if segment is not None and not is_curtain(segment[2]):
            line = line_of(segment)
            if line is None:
                continue
            length = line[4]
            before, after = result[index - 1], result[(index + 1) % count]
            near = [n for n in (before, after) if n is not None and is_curtain(n[2])]
            if near and length <= max_jog:
                near_line = line_of(near[0])
                if near_line is not None:
                    ux, uy = line[2:4]
                    cx, cy = near_line[2:4]
                    if abs(ux * cx + uy * cy) < 1e-4:      # perpendicular jog
                        continue
        kept.append(segment)
    return kept
