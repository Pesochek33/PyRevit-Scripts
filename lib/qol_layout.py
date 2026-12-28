# -*- coding: utf-8 -*-
"""Pure geometry for Views Align (no Revit imports): used by both the preview
and the real move, so what is previewed is what gets applied.

A box is a dict: left, right, bottom, top (any unit, Y pointing up).
"""


def matrix_shape(count, columns=None, rows=None):
    """(columns, rows) that hold `count` items, derived from whichever is given."""
    count = max(1, int(count))
    if columns is not None:
        columns = max(1, min(count, int(columns)))
        return columns, (count + columns - 1) // columns
    rows = max(1, min(count, int(rows)))
    return (count + rows - 1) // rows, rows


def order_rows_by_position(items, columns, left_to_right=True):
    """'Current position' order for a matrix.

    left_to_right=True: rows top-down, then left-right within each row.
    left_to_right=False: columns left-right, then top-down within each column.
    items need 'x' and 'y' centre values."""
    if not left_to_right:
        base, extra = divmod(len(items), max(1, int(columns)))
        by_width = sorted(items, key=lambda i: i["x"])
        result = []
        start = 0
        for column in range(max(1, int(columns))):
            size = base + (1 if column < extra else 0)
            result.extend(sorted(by_width[start:start + size], key=lambda i: -i["y"]))
            start += size
        return result
    by_height = sorted(items, key=lambda i: -i["y"])
    result = []
    for start in range(0, len(by_height), columns):
        result.extend(sorted(by_height[start:start + columns], key=lambda i: i["x"]))
    return result


def plan(items, layout, h_gap, v_gap, columns=1, left_to_right=True):
    """[(centre x, centre y)] for items already in order.
    items need width, height, x, y. layout: Horizontal, Vertical or Matrix.
    Matrix fills rows left to right when left_to_right is True (the default),
    otherwise columns top to bottom."""
    if not items:
        return []
    left = min(i["x"] - i["width"] / 2.0 for i in items)
    top = max(i["y"] + i["height"] / 2.0 for i in items)
    count = float(len(items))
    result = []

    if layout == "Horizontal":
        common_y = sum(i["y"] for i in items) / count
        for item in items:
            result.append((left + item["width"] / 2.0, common_y))
            left += item["width"] + h_gap
    elif layout == "Vertical":
        common_x = sum(i["x"] for i in items) / count
        for item in items:
            result.append((common_x, top - item["height"] / 2.0))
            top -= item["height"] + v_gap
    else:
        columns, rows = matrix_shape(len(items), columns=columns)
        if left_to_right:
            # row-major: across a row, then the next row down
            slots = [divmod(index, columns) for index in range(len(items))]
        else:
            # column-major: down a column, then the next column right.
            # Every listed column gets a share of the items; when count does
            # not divide evenly the left-hand columns take the extra one.
            slots = []
            base, extra = divmod(len(items), columns)
            for column in range(columns):
                for row in range(base + (1 if column < extra else 0)):
                    slots.append((row, column))
        widths = [0.0] * columns
        heights = [0.0] * rows
        for item, (row, column) in zip(items, slots):
            widths[column] = max(widths[column], item["width"])
            heights[row] = max(heights[row], item["height"])
        for item, (row, column) in zip(items, slots):
            x = left + sum(widths[:column]) + h_gap * column + widths[column] / 2.0
            y = top - sum(heights[:row]) - v_gap * row - heights[row] / 2.0
            result.append((x, y))
    return result


def block_bounds(items, centres):
    """Bounding box (left, right, bottom, top) of items placed at `centres`.
    items need width and height."""
    return {
        "left": min(x - i["width"] / 2.0 for i, (x, y) in zip(items, centres)),
        "right": max(x + i["width"] / 2.0 for i, (x, y) in zip(items, centres)),
        "bottom": min(y - i["height"] / 2.0 for i, (x, y) in zip(items, centres)),
        "top": max(y + i["height"] / 2.0 for i, (x, y) in zip(items, centres)),
    }


def move_block_to(items, centres, center):
    """Shift every centre so the block's bounding-box centre lands on `center` (x, y)."""
    if not centres:
        return centres
    box = block_bounds(items, centres)
    dx = center[0] - (box["left"] + box["right"]) / 2.0
    dy = center[1] - (box["bottom"] + box["top"]) / 2.0
    return [(x + dx, y + dy) for x, y in centres]


def snap_to_centerlines(box, dx, dy, frame, threshold):
    """Snap a block that is being moved by (dx, dy) to the frame's vertical and
    horizontal centre lines.

    box and frame hold left/right/bottom/top. The block's centre or either
    edge may land on a line; the closest one within `threshold` wins (the
    centre on a tie). Returns the corrected (dx, dy)."""
    def pull(low, high, target):
        best = min((target - (low + high) / 2.0, target - low, target - high), key=abs)
        return best if abs(best) <= threshold else 0.0

    dx += pull(box["left"] + dx, box["right"] + dx, (frame["left"] + frame["right"]) / 2.0)
    dy += pull(box["bottom"] + dy, box["top"] + dy, (frame["bottom"] + frame["top"]) / 2.0)
    return dx, dy
