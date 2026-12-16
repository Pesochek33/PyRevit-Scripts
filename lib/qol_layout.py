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


def order_rows_by_position(items, columns):
    """'Current position' order for a matrix: rows top-down, then left-right.
    items need 'x' and 'y' centre values."""
    by_height = sorted(items, key=lambda i: -i["y"])
    result = []
    for start in range(0, len(by_height), columns):
        result.extend(sorted(by_height[start:start + columns], key=lambda i: i["x"]))
    return result


def plan(items, layout, h_gap, v_gap, columns=1):
    """[(centre x, centre y)] for items already in order.
    items need width, height, x, y. layout: Horizontal, Vertical or Matrix."""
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
        widths = [max([items[n]["width"] for n in range(c, len(items), columns)])
                  for c in range(columns)]
        heights = [max(i["height"] for i in items[r * columns:(r + 1) * columns])
                   for r in range(rows)]
        for index, item in enumerate(items):
            row, column = divmod(index, columns)
            x = left + sum(widths[:column]) + h_gap * column + widths[column] / 2.0
            y = top - sum(heights[:row]) - v_gap * row - heights[row] / 2.0
            result.append((x, y))
    return result
