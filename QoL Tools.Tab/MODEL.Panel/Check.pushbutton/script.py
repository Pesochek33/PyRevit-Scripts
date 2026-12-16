#! python3
# -*- coding: utf-8 -*-
"""Room Distance Check

Workflow:
  1. Select one or more Rooms (preselect them before running, or pick them
     when prompted).
  2. Read each Room's boundary and collect host-model boundary walls.
  3. Check clear distances between opposing, parallel wall faces belonging
     to the same Room. Findings are grouped by Room.
  4. Optionally create Revit dimensions for non-whole-mm wall gaps in the
     active plan view.
  5. Check windows hosted in walls that bound the selected Rooms, including
     width, height, sill height, clearances to host-wall ends, and clear gaps
     between adjacent windows in the same wall.
  6. Optionally check only the spacing between adjacent curtain-wall grid
     lines on curtain walls that bound the selected Rooms.

Curtain-wall panel sizes, wall lengths, wall-edge-to-first/last-grid distances,
and existing dimension annotations are deliberately not checked.

Limitations:
  - Only host-model Walls are used as Room boundaries. Windows must be hosted
    by one of those walls. Linked walls/windows, room-separation lines, columns,
    and other non-Wall boundaries are ignored.
  - Curved walls and non-parallel opposing wall faces are skipped for clear-gap
    checks. The check is geometric, not a full room-dimensioning engine.
  - Dimensions can only be created in a plan view and only when Revit accepts
    the two wall-face references. Curtain-grid spacings are reported but are
    not dimensioned by this option.
"""

__title__ = "Whole Number\nCheck"
__author__ = ""

import os
import sys

# Shared QoL Tools look (lib folder next to the .tab folder).
_qol_root = os.path.dirname(os.path.abspath(__file__))
while not os.path.isdir(os.path.join(_qol_root, "lib")) and os.path.dirname(_qol_root) != _qol_root:
    _qol_root = os.path.dirname(_qol_root)
sys.path.insert(0, os.path.join(_qol_root, "lib"))
import qol_ui
import qol_highlight

import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    BuiltInCategory, BuiltInParameter, Dimension, ElementId, FamilyInstance,
    FilteredElementCollector, HostObjectUtils, Line, LocationPoint, PlanarFace,
    ReferenceArray, ShellLayerType, SpatialElement, SpatialElementBoundaryLocation,
    SpatialElementBoundaryOptions, StorageType, Transaction, ViewPlan, Wall,
    WallKind, XYZ)
from Autodesk.Revit.DB.Architecture import Room
from Autodesk.Revit.Exceptions import OperationCanceledException
from System.Windows.Forms import (
    Form, Label, TextBox, Button, GroupBox, CheckBox, DialogResult,
    FormStartPosition, FormBorderStyle)
from System.Drawing import Point, Size, Color


try:
    from pyrevit import script
    output = script.get_output()
    output = qol_ui.style_output(output)
except Exception:
    output = None

APP_TITLE = "Room Distance Check"
MM = 1.0 / 304.8
FT_TO_MM = 304.8
PARALLEL = 0.99998
MAX_LISTED = 500
MIN_TOL_MM = 0.001

uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document
_geometry_cache = {}


def alert(message, title=APP_TITLE):
    qol_ui.message(message, title)


def idv(element_id):
    try:
        return int(element_id.Value)
    except Exception:
        return int(element_id.IntegerValue)


def is_whole(value_mm, tol_mm):
    return abs(value_mm - round(value_mm)) <= tol_mm


def room_label(room):
    try:
        number = room.Number
    except Exception:
        number = "?"
    try:
        name = room.Name
    except Exception:
        name = "Room"
    return "{} - {}".format(number, name)


def _room_contains_pick(room, point, active_level_id=None):
    """Return True when a picked XY point falls inside this Room.

    PickPoint does not use ISelectionFilter, so this works with CPython3.
    Test the actual picked Z first, then several elevations inside the Room's
    bounding box to handle plan views whose pick plane is not at room height.
    """
    try:
        if active_level_id is not None and idv(room.LevelId) != idv(active_level_id):
            return False
    except Exception:
        pass

    z_values = []
    try:
        bbox = room.get_BoundingBox(None)
        if bbox is not None:
            z_min = bbox.Min.Z
            z_max = bbox.Max.Z
            if z_max <= z_min:
                z_values.append((z_min + z_max) / 2.0)
            else:
                z_values.extend([
                    min(max(point.Z, z_min + 0.02), z_max - 0.02),
                    z_min + (z_max - z_min) * 0.25,
                    z_min + (z_max - z_min) * 0.50,
                    z_min + (z_max - z_min) * 0.75,
                ])
    except Exception:
        pass
    z_values.append(point.Z)

    tested = set()
    for z_value in z_values:
        key = round(float(z_value), 5)
        if key in tested:
            continue
        tested.add(key)
        try:
            if room.IsPointInRoom(XYZ(point.X, point.Y, z_value)):
                return True
        except Exception:
            continue
    return False


def select_rooms():
    """Use preselected Rooms or click inside Rooms to add them.

    This deliberately uses PickPoint instead of PickObjects + ISelectionFilter.
    CPython's .NET interface bridge can reject Python implementations of
    Autodesk.Revit.UI.Selection.ISelectionFilter. A point pick has no element
    filter at all; the point is mapped back to a Room using IsPointInRoom.
    Thus walls, windows, tags, and other model elements cannot be selected.
    """
    selected_rooms = []
    seen = set()

    # Respect real Room elements in the current Revit selection first.
    for element_id in uidoc.Selection.GetElementIds():
        element = doc.GetElement(element_id)
        if isinstance(element, Room):
            key = idv(element.Id)
            if key not in seen:
                selected_rooms.append(element)
                seen.add(key)
    if selected_rooms:
        return selected_rooms

    # Revit's native collector cannot filter directly by Architecture.Room.
    # Collect SpatialElement (a native API class), then retain actual Rooms.
    available_rooms = [
        element for element in
        FilteredElementCollector(doc)
        .OfClass(SpatialElement)
        .WhereElementIsNotElementType()
        if isinstance(element, Room)
    ]
    if not available_rooms:
        alert("No Rooms were found in this project.")
        return []

    active_level_id = None
    try:
        active_level = doc.ActiveView.GenLevel
        if active_level is not None:
            active_level_id = active_level.Id
    except Exception:
        pass

    ignored_points = 0
    try:
        while True:
            point = uidoc.Selection.PickPoint(
                "Click inside each Room to add it. Press ESC when you have finished.")
            matches = [room for room in available_rooms
                       if _room_contains_pick(room, point, active_level_id)]

            if len(matches) == 1:
                room = matches[0]
                key = idv(room.Id)
                if key not in seen:
                    selected_rooms.append(room)
                    seen.add(key)
            elif len(matches) > 1:
                # Ambiguous overlapping Room volumes are not guessed.
                ignored_points += 1
            else:
                ignored_points += 1
    except OperationCanceledException:
        # ESC is the normal way to finish adding Rooms.
        pass
    except Exception as ex:
        alert("Could not complete Room picking: {}".format(ex))
        return []

    if ignored_points:
        alert("Ignored {} click(s) that were outside a unique Room. "
              "Only clicks inside Room areas are accepted.".format(ignored_points))
    if not selected_rooms:
        alert("No Rooms were selected. Click inside one or more Room areas, then press ESC.")
    return selected_rooms


def ask_options():
    form = Form()
    form.Text = APP_TITLE
    form.StartPosition = FormStartPosition.CenterScreen
    form.FormBorderStyle = FormBorderStyle.FixedDialog
    form.MaximizeBox = False
    form.MinimizeBox = False
    form.ClientSize = Size(470, 370)

    box = GroupBox()
    box.Text = "Room distance settings (mm)"
    box.Location = Point(12, 10)
    box.Size = Size(446, 112)
    form.Controls.Add(box)

    fields = {}
    for i, (key, caption, default) in enumerate((
            ("tol", "Tolerance from a whole millimetre", "0.01"),
            ("max_gap", "Ignore wall gaps larger than", "10000"),
            ("overlap", "Minimum overlap of opposing walls", "100"))):
        label = Label()
        label.Text = caption
        label.AutoSize = True
        label.Location = Point(14, 25 + i * 27)
        field = TextBox()
        field.Text = default
        field.Location = Point(320, 22 + i * 27)
        field.Size = Size(105, 22)
        box.Controls.Add(label)
        box.Controls.Add(field)
        fields[key] = field

    c_grids = CheckBox()
    c_grids.Text = "Check spacing between adjacent curtain-wall grid lines only"
    c_grids.AutoSize = True
    c_grids.Checked = True
    c_grids.Location = Point(18, 136)
    form.Controls.Add(c_grids)

    c_dimensions = CheckBox()
    c_dimensions.Text = "Create Revit dimensions for non-whole wall gaps"
    c_dimensions.AutoSize = True
    c_dimensions.Checked = False
    c_dimensions.Location = Point(18, 164)
    form.Controls.Add(c_dimensions)

    c_select = CheckBox()
    c_select.Text = "Select elements with non-whole results after the check"
    c_select.AutoSize = True
    c_select.Checked = False
    c_select.Location = Point(18, 192)
    form.Controls.Add(c_select)

    c_highlight = CheckBox()
    c_highlight.Text = "Temporarily highlight failing elements in the active view"
    c_highlight.AutoSize = True
    c_highlight.Checked = False
    c_highlight.Location = Point(18, 220)
    form.Controls.Add(c_highlight)

    hint = Label()
    hint.Text = ("Selection: click inside Room areas; press ESC to finish.\n"
                 "Windows on selected Room boundary walls: width, height, sill,\n"
                 "wall-end clearances and gaps between adjacent windows.\n"
                 "Curtain walls: grid-to-grid only; panel and edge spacings excluded.")
    hint.AutoSize = True
    hint.ForeColor = Color.DimGray
    hint.Location = Point(20, 250)
    form.Controls.Add(hint)

    ok = Button()
    ok.Text = "Run"
    ok.DialogResult = DialogResult.OK
    ok.Location = Point(276, 330)
    ok.Size = Size(82, 28)
    cancel = Button()
    cancel.Text = "Cancel"
    cancel.DialogResult = DialogResult.Cancel
    cancel.Location = Point(368, 330)
    cancel.Size = Size(82, 28)
    form.Controls.Add(ok)
    form.Controls.Add(cancel)
    form.AcceptButton = ok
    form.CancelButton = cancel

    qol_ui.style_form(form)
    if form.ShowDialog() != DialogResult.OK:
        return None

    try:
        values = dict((key, float(field.Text.replace(",", ".")))
                      for key, field in fields.items())
    except ValueError:
        alert("Settings must be valid numbers.")
        return None

    if values["max_gap"] <= 0 or values["overlap"] < 0:
        alert("Maximum gap must be greater than zero and minimum overlap cannot be negative.")
        return None

    return {
        "tol": max(abs(values["tol"]), MIN_TOL_MM),
        "max_gap": values["max_gap"],
        "overlap": values["overlap"],
        "grids": c_grids.Checked,
        "dimensions": c_dimensions.Checked,
        "select": c_select.Checked,
        "highlight": c_highlight.Checked,
    }


def gap_between(face_a, face_b, min_overlap):
    """Clear distance between two opposing horizontal wall faces, in feet."""
    nax, nay, oax, oay, amin, amax, azmin, azmax = face_a
    nbx, nby, obx, oby, bmin, bmax, bzmin, bzmax = face_b
    if nax * nbx + nay * nby > -PARALLEL:
        return None
    distance = nax * (obx - oax) + nay * (oby - oay)
    if distance <= 1e-6:
        return None
    if min(amax, -bmin) - max(amin, -bmax) < min_overlap:
        return None
    if min(azmax, bzmax) - max(azmin, bzmin) < min_overlap:
        return None
    return distance


def wall_geometry(wall):
    """Return usable planar side-face geometry and references for a straight wall."""
    key = idv(wall.Id)
    if key in _geometry_cache:
        return _geometry_cache[key]

    result = None
    try:
        curve = wall.Location.Curve
        if not isinstance(curve, Line):
            _geometry_cache[key] = None
            return None

        direction = curve.Direction
        if wall.WallType.Kind == WallKind.Curtain:
            # Curtain walls do not expose the same pair of basic-wall side-face
            # references. Use their centre plane offset by half the type width
            # for clear-gap analysis; dimensions will be skipped for these faces.
            p0 = curve.GetEndPoint(0)
            p1 = curve.GetEndPoint(1)
            normal = wall.Orientation
            half_width = max(wall.Width, 0.0) / 2.0
            bbox = wall.get_BoundingBox(None)
            faces = []
            for sign in (1.0, -1.0):
                nx, ny = normal.X * sign, normal.Y * sign
                tx, ty = -ny, nx
                ox = p0.X + nx * half_width
                oy = p0.Y + ny * half_width
                tangent_values = [tx * (point.X + nx * half_width) +
                                  ty * (point.Y + ny * half_width)
                                  for point in (p0, p1)]
                faces.append((nx, ny, ox, oy, min(tangent_values),
                              max(tangent_values), bbox.Min.Z, bbox.Max.Z))
            result = {"faces": faces, "references": [None, None],
                      "box": (min(p0.X, p1.X), min(p0.Y, p1.Y),
                              max(p0.X, p1.X), max(p0.Y, p1.Y)),
                      "direction": direction}
            _geometry_cache[key] = result
            return result

        if wall.WallType.Kind != WallKind.Basic:
            _geometry_cache[key] = None
            return None

        faces, face_references, xs, ys = [], [], [], []
        for layer in (ShellLayerType.Exterior, ShellLayerType.Interior):
            for reference in HostObjectUtils.GetSideFaces(wall, layer):
                face = wall.GetGeometryObjectFromReference(reference)
                if not isinstance(face, PlanarFace):
                    continue
                normal = face.FaceNormal
                if abs(normal.Z) > 1e-3:
                    continue
                tx, ty = -normal.Y, normal.X
                tangent_values, z_values = [], []
                for loop in face.GetEdgesAsCurveLoops():
                    for edge_curve in loop:
                        for point in edge_curve.Tessellate():
                            tangent_values.append(tx * point.X + ty * point.Y)
                            z_values.append(point.Z)
                            xs.append(point.X)
                            ys.append(point.Y)
                if not tangent_values:
                    continue
                origin = face.Origin
                faces.append((normal.X, normal.Y, origin.X, origin.Y,
                              min(tangent_values), max(tangent_values),
                              min(z_values), max(z_values)))
                face_references.append(reference)

        if faces:
            result = {
                "faces": faces,
                "references": face_references,
                "box": (min(xs), min(ys), max(xs), max(ys)),
                "direction": direction,
            }
    except Exception:
        result = None

    _geometry_cache[key] = result
    return result


def room_boundary_walls(room):
    """Get unique host-model Walls represented by the Room's finish boundary."""
    walls = {}
    skipped_non_wall = 0
    options = SpatialElementBoundaryOptions()
    options.SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish
    try:
        loops = room.GetBoundarySegments(options)
    except Exception:
        loops = None

    if loops is None:
        return [], 0

    for loop in loops:
        for segment in loop:
            try:
                boundary_element = doc.GetElement(segment.ElementId)
            except Exception:
                boundary_element = None
            if isinstance(boundary_element, Wall):
                walls[idv(boundary_element.Id)] = boundary_element
            else:
                skipped_non_wall += 1
    return list(walls.values()), skipped_non_wall


def gap_sample_is_inside_room(room, face_a, face_b, distance_ft):
    """Reject wall pairs whose connecting gap does not pass through this Room."""
    nax, nay, oax, oay, amin, amax, azmin, azmax = face_a
    _, _, _, _, bmin, bmax, bzmin, bzmax = face_b
    overlap_start = max(amin, -bmax)
    overlap_end = min(amax, -bmin)
    if overlap_end <= overlap_start:
        return False

    tangent_mid = (overlap_start + overlap_end) / 2.0
    z_low = max(azmin, bzmin)
    z_high = min(azmax, bzmax)
    try:
        room_box = room.get_BoundingBox(None)
        if room_box is not None:
            z_low = max(z_low, room_box.Min.Z)
            z_high = min(z_high, room_box.Max.Z)
    except Exception:
        pass
    if z_high <= z_low:
        return False
    z_mid = (z_low + z_high) / 2.0
    tangent_origin = -nay * oax + nax * oay
    tangent_offset = tangent_mid - tangent_origin
    base_x = oax - nay * tangent_offset
    base_y = oay + nax * tangent_offset

    # Multiple interior samples avoid accepting a pair separated by a wall,
    # shaft, or other non-room area halfway across the measured span.
    try:
        for fraction in (0.25, 0.5, 0.75):
            point = XYZ(base_x + nax * distance_ft * fraction,
                        base_y + nay * distance_ft * fraction, z_mid)
            if not room.IsPointInRoom(point):
                return False
        return True
    except Exception:
        # If Revit cannot evaluate a particular Room solid, retain the geometric
        # result rather than silently dropping a potentially valid measurement.
        return True


def check_room_wall_gaps(room, walls, tol_mm, max_gap_mm, overlap_mm):
    """Find non-whole clear gaps between opposing boundary walls of one Room."""
    geometries = {}
    skipped_geometry = 0
    for wall in walls:
        geo = wall_geometry(wall)
        if geo is None:
            skipped_geometry += 1
        else:
            geometries[idv(wall.Id)] = (wall, geo)

    wall_items = list(geometries.items())
    max_ft = max_gap_mm * MM
    min_overlap_ft = overlap_mm * MM
    findings, measured = [], 0

    for index_a in range(len(wall_items)):
        key_a, (wall_a, geo_a) = wall_items[index_a]
        for index_b in range(index_a + 1, len(wall_items)):
            key_b, (wall_b, geo_b) = wall_items[index_b]
            candidates = []
            for face_a_index, face_a in enumerate(geo_a["faces"]):
                for face_b_index, face_b in enumerate(geo_b["faces"]):
                    distance = gap_between(face_a, face_b, min_overlap_ft)
                    if distance is not None and distance <= max_ft and \
                            gap_sample_is_inside_room(room, face_a, face_b, distance):
                        candidates.append((distance, face_a_index, face_b_index))
            if not candidates:
                continue

            distance_ft, face_a_index, face_b_index = min(
                candidates, key=lambda item: item[0])
            distance_mm = distance_ft * FT_TO_MM
            if distance_mm <= tol_mm:
                continue
            measured += 1
            if not is_whole(distance_mm, tol_mm):
                findings.append((room, distance_mm, wall_a, wall_b,
                                 face_a_index, face_b_index))

    findings.sort(key=lambda item: item[1])
    return findings, measured, len(geometries), skipped_geometry


def _unique_positions(values, eps=1e-7):
    result = []
    for value in sorted(values):
        if not result or abs(value - result[-1]) > eps:
            result.append(value)
    return result


def check_room_curtain_grids(room, walls, tol_mm):
    """Check adjacent grid-line spacing only, excluding edge panels and wall size."""
    findings = []
    checked_walls = 0
    skipped_walls = 0

    for wall in walls:
        try:
            if wall.WallType.Kind != WallKind.Curtain:
                continue
            curve = wall.Location.Curve
            if not isinstance(curve, Line):
                skipped_walls += 1
                continue
            grid = wall.CurtainGrid
            if grid is None:
                continue

            direction = curve.Direction
            vertical_positions, horizontal_positions = [], []
            for grid_ids in (grid.GetUGridLineIds(), grid.GetVGridLineIds()):
                for grid_id in grid_ids:
                    grid_line = doc.GetElement(grid_id)
                    if grid_line is None:
                        continue
                    full_curve = grid_line.FullCurve
                    p0 = full_curve.GetEndPoint(0)
                    p1 = full_curve.GetEndPoint(1)
                    midpoint = (p0 + p1) / 2.0
                    if abs(p1.Z - p0.Z) > 0.7 * full_curve.Length:
                        vertical_positions.append(
                            direction.X * midpoint.X + direction.Y * midpoint.Y)
                    else:
                        horizontal_positions.append(midpoint.Z)

            checked_walls += 1
            for label, positions in (("Vertical grid spacing", vertical_positions),
                                     ("Horizontal grid spacing", horizontal_positions)):
                values = _unique_positions(positions)
                for first, second in zip(values, values[1:]):
                    gap_mm = (second - first) * FT_TO_MM
                    if gap_mm > 0 and not is_whole(gap_mm, tol_mm):
                        findings.append((room, wall, label, gap_mm))
        except Exception:
            skipped_walls += 1

    findings.sort(key=lambda item: item[3])
    return findings, checked_walls, skipped_walls



# ---------------------------------------------------------------------
# Windows hosted by the selected Room boundary walls
# ---------------------------------------------------------------------
def _get_built_in_parameters(*names):
    return [getattr(BuiltInParameter, name) for name in names
            if hasattr(BuiltInParameter, name)]


WINDOW_WIDTH = (
    _get_built_in_parameters("WINDOW_WIDTH", "FAMILY_WIDTH_PARAM"),
    ("Width",))
WINDOW_HEIGHT = (
    _get_built_in_parameters("WINDOW_HEIGHT", "FAMILY_HEIGHT_PARAM"),
    ("Height",))
WINDOW_SILL = (
    _get_built_in_parameters("INSTANCE_SILL_HEIGHT_PARAM"),
    ("Sill Height", "Sill"))


def read_window_length(instance, parameter_spec):
    """Read a length parameter from a window instance or its type, in feet."""
    built_ins, parameter_names = parameter_spec
    owners = [instance]
    try:
        if instance.Symbol is not None:
            owners.append(instance.Symbol)
    except Exception:
        pass

    for owner in owners:
        for built_in in built_ins:
            try:
                parameter = owner.get_Parameter(built_in)
                if parameter is not None and parameter.HasValue and \
                        parameter.StorageType == StorageType.Double:
                    return parameter.AsDouble()
            except Exception:
                continue

    for owner in owners:
        for parameter_name in parameter_names:
            try:
                parameter = owner.LookupParameter(parameter_name)
                if parameter is not None and parameter.HasValue and \
                        parameter.StorageType == StorageType.Double:
                    return parameter.AsDouble()
            except Exception:
                continue
    return None


def window_name(instance):
    try:
        return "{}: {}".format(instance.Symbol.FamilyName, instance.Name)
    except Exception:
        try:
            return instance.Name
        except Exception:
            return "Window"


def check_room_windows(room, boundary_walls, tol_mm):
    """Check hosted windows on selected Room boundary walls.

    Per-window values: width, height, sill height, and clearance from the
    location-line ends of its host wall. Also check clear gaps between
    consecutive windows hosted by the same straight wall.
    """
    boundary_wall_ids = set(idv(wall.Id) for wall in boundary_walls)
    findings_by_id = {}
    host_windows = {}
    checked = 0

    if not boundary_wall_ids:
        return [], [], 0

    windows = (FilteredElementCollector(doc)
               .OfCategory(BuiltInCategory.OST_Windows)
               .WhereElementIsNotElementType())

    def add_value(instance, label, feet):
        if feet is None:
            return
        value_mm = feet * FT_TO_MM
        if not is_whole(value_mm, tol_mm):
            key = idv(instance.Id)
            record = findings_by_id.get(key)
            if record is None:
                record = {"instance": instance, "wall": instance.Host, "values": []}
                findings_by_id[key] = record
            record["values"].append((label, value_mm))

    for instance in windows:
        try:
            if not isinstance(instance, FamilyInstance):
                continue
            host = instance.Host
            if host is None or idv(host.Id) not in boundary_wall_ids:
                continue
            checked += 1

            width = read_window_length(instance, WINDOW_WIDTH)
            height = read_window_length(instance, WINDOW_HEIGHT)
            sill = read_window_length(instance, WINDOW_SILL)

            add_value(instance, "Width", width)
            add_value(instance, "Height", height)
            if sill is not None:
                add_value(instance, "Sill height", sill)

            if width is None or not isinstance(instance.Location, LocationPoint):
                continue
            try:
                host_curve = host.Location.Curve
                if not isinstance(host_curve, Line):
                    continue
                direction = host_curve.Direction
                p0 = host_curve.GetEndPoint(0)
                p1 = host_curve.GetEndPoint(1)
                start_t, end_t = sorted((
                    direction.X * p0.X + direction.Y * p0.Y,
                    direction.X * p1.X + direction.Y * p1.Y))
                point = instance.Location.Point
                centre_t = direction.X * point.X + direction.Y * point.Y
                start_clearance = centre_t - width / 2.0 - start_t
                end_clearance = end_t - (centre_t + width / 2.0)
                # Ignore negative values caused by family insertion/reference
                # conventions or windows intentionally extending past the wall.
                if start_clearance >= -0.5 * MM:
                    add_value(instance, "Clearance to wall start", max(0.0, start_clearance))
                if end_clearance >= -0.5 * MM:
                    add_value(instance, "Clearance to wall end", max(0.0, end_clearance))
                host_windows.setdefault(idv(host.Id), []).append(
                    (centre_t, width, instance, host))
            except Exception:
                continue
        except Exception:
            continue

    window_gaps = []
    for items in host_windows.values():
        items.sort(key=lambda item: item[0])
        for (ta, wa, window_a, host), (tb, wb, window_b, _) in zip(items, items[1:]):
            gap_ft = (tb - wb / 2.0) - (ta + wa / 2.0)
            gap_mm = gap_ft * FT_TO_MM
            if gap_mm > tol_mm and not is_whole(gap_mm, tol_mm):
                window_gaps.append((room, gap_mm, window_a, window_b, host))

    findings = [(room, record["instance"], record["wall"], record["values"])
                for record in findings_by_id.values()]
    findings.sort(key=lambda item: window_name(item[1]).lower())
    window_gaps.sort(key=lambda item: item[1])
    return findings, window_gaps, checked

def stable_reference_pair(ref_a, ref_b):
    try:
        values = (ref_a.ConvertToStableRepresentation(doc),
                  ref_b.ConvertToStableRepresentation(doc))
        return tuple(sorted(values))
    except Exception:
        return None


def create_gap_dimensions(findings):
    """Create dimensions for eligible room wall gaps in the active plan view."""
    view = doc.ActiveView
    if not isinstance(view, ViewPlan):
        return 0, len(findings), "The active view is not a plan view."

    try:
        level = view.GenLevel
        view_z = level.Elevation if level is not None else view.Origin.Z
    except Exception:
        view_z = view.Origin.Z

    try:
        visible_ids = set(idv(wall.Id) for wall in
                          FilteredElementCollector(doc, view.Id).OfClass(Wall).WhereElementIsNotElementType())
    except Exception:
        visible_ids = None

    existing_pairs = set()
    try:
        dimensions = FilteredElementCollector(doc, view.Id).OfClass(
            Dimension).WhereElementIsNotElementType()
        for dimension in dimensions:
            try:
                references = dimension.References
                if references is not None and references.Size == 2:
                    key = stable_reference_pair(references.get_Item(0), references.get_Item(1))
                    if key is not None:
                        existing_pairs.add(key)
            except Exception:
                continue
    except Exception:
        pass

    transaction = Transaction(doc, "Dimension checked room wall gaps")
    started = False
    created, skipped = 0, 0
    reasons = {}

    def skip(reason):
        nonlocal skipped
        skipped += 1
        reasons[reason] = reasons.get(reason, 0) + 1

    try:
        transaction.Start()
        started = True
        for room, distance_mm, wall_a, wall_b, face_a_index, face_b_index in findings:
            try:
                if visible_ids is not None and (
                        idv(wall_a.Id) not in visible_ids or idv(wall_b.Id) not in visible_ids):
                    skip("boundary wall is not visible in active view")
                    continue

                geo_a = wall_geometry(wall_a)
                geo_b = wall_geometry(wall_b)
                if geo_a is None or geo_b is None:
                    skip("wall geometry unavailable")
                    continue
                if face_a_index >= len(geo_a["references"]) or face_b_index >= len(geo_b["references"]):
                    skip("usable face reference unavailable")
                    continue

                ref_a = geo_a["references"][face_a_index]
                ref_b = geo_b["references"][face_b_index]
                if ref_a is None or ref_b is None:
                    skip("curtain-wall face references are not dimensionable")
                    continue
                pair_key = stable_reference_pair(ref_a, ref_b)
                if pair_key is not None and pair_key in existing_pairs:
                    skip("dimension already exists")
                    continue

                face_a = geo_a["faces"][face_a_index]
                face_b = geo_b["faces"][face_b_index]
                nax, nay, oax, oay, amin, amax, azmin, azmax = face_a
                nbx, nby, obx, oby, bmin, bmax, bzmin, bzmax = face_b
                if nax * nbx + nay * nby > -0.999999:
                    skip("wall faces are not parallel enough")
                    continue

                overlap_start = max(amin, -bmax)
                overlap_end = min(amax, -bmin)
                if overlap_end <= overlap_start:
                    skip("wall faces do not overlap")
                    continue

                distance_ft = nax * (obx - oax) + nay * (oby - oay)
                if distance_ft <= 1e-6:
                    skip("invalid face spacing")
                    continue

                tangent_mid = (overlap_start + overlap_end) / 2.0
                tangent_origin = -nay * oax + nax * oay
                tangent_offset = tangent_mid - tangent_origin
                base_x = oax - nay * tangent_offset
                base_y = oay + nax * tangent_offset
                extension = 200.0 * MM
                p1 = XYZ(base_x - nax * extension,
                         base_y - nay * extension, view_z)
                p2 = XYZ(base_x + nax * (distance_ft + extension),
                         base_y + nay * (distance_ft + extension), view_z)
                dim_line = Line.CreateBound(p1, p2)
                references = ReferenceArray()
                references.Append(ref_a)
                references.Append(ref_b)
                dimension = doc.Create.NewDimension(view, dim_line, references)
                if dimension is None:
                    skip("Revit did not create the dimension")
                    continue

                created += 1
                if pair_key is not None:
                    existing_pairs.add(pair_key)
            except Exception:
                skip("Revit rejected this wall pair")

        transaction.Commit()
        started = False
    except Exception as ex:
        if started:
            try:
                transaction.RollBack()
            except Exception:
                pass
        return 0, len(findings), "Dimension transaction failed: {}".format(ex)

    detail = "; ".join("{} {}".format(count, reason)
                        for reason, count in reasons.items())
    return created, skipped, detail


def link(element_id, text=None):
    text = text or str(idv(element_id))
    if output is not None:
        try:
            return output.linkify(element_id, text)
        except Exception:
            pass
    return text


def show_report(lines):
    if output is not None:
        try:
            output.set_title(APP_TITLE)
            for line in lines:
                output.print_md(line)
            return
        except Exception:
            pass
    import tempfile
    path = os.path.join(tempfile.gettempdir(), "Room_Distance_Report.txt")
    try:
        with open(path, "w", encoding="utf-8") as report_file:
            report_file.write("\n".join(lines))
        os.startfile(path)
    except Exception as ex:
        alert("Could not show the report: {}".format(ex))


def main():
    opts = ask_options()
    if opts is None:
        return

    rooms = select_rooms()
    if not rooms:
        alert("No Rooms were selected.")
        return

    all_gap_findings = []
    all_grid_findings = []
    failing_element_ids = []
    room_results = []

    for room in rooms:
        walls, skipped_non_wall = room_boundary_walls(room)
        gaps, measured, usable_walls, skipped_geometry = check_room_wall_gaps(
            room, walls, opts["tol"], opts["max_gap"], opts["overlap"])
        grids, checked_grid_walls, skipped_grid_walls = ([], 0, 0)
        if opts["grids"]:
            grids, checked_grid_walls, skipped_grid_walls = check_room_curtain_grids(
                room, walls, opts["tol"])

        window_findings, window_gaps, windows_checked = check_room_windows(
            room, walls, opts["tol"])

        all_gap_findings.extend(gaps)
        all_grid_findings.extend(grids)

        for finding in gaps:
            failing_element_ids.extend([finding[2].Id, finding[3].Id])
        for finding in grids:
            failing_element_ids.append(finding[1].Id)
        for _, instance, host, values in window_findings:
            failing_element_ids.extend([instance.Id, host.Id])
        for _, _, window_a, window_b, host in window_gaps:
            failing_element_ids.extend([window_a.Id, window_b.Id, host.Id])

        room_results.append({
            "room": room,
            "walls": len(walls),
            "non_wall_boundaries": skipped_non_wall,
            "measured": measured,
            "usable_walls": usable_walls,
            "skipped_geometry": skipped_geometry,
            "gaps": gaps,
            "grids": grids,
            "grid_walls": checked_grid_walls,
            "skipped_grid_walls": skipped_grid_walls,
            "window_findings": window_findings,
            "window_gaps": window_gaps,
            "windows_checked": windows_checked,
        })

    window_value_error_count = sum(
        len(finding[3])
        for result in room_results
        for finding in result["window_findings"])
    window_gap_error_count = sum(
        len(result["window_gaps"]) for result in room_results)
    total_bad = (len(all_gap_findings) + len(all_grid_findings) +
                 window_value_error_count + window_gap_error_count)

    lines = []
    lines.append("# {} non-whole distance(s) found".format(total_bad) if total_bad
                 else "# All checked Room distances are whole millimetres")
    lines.append("**Rooms selected:** {}  |  **Tolerance:** {} mm  |  **Maximum wall gap:** {} mm".format(
        len(rooms), opts["tol"], opts["max_gap"]))
    lines.append("**Method:** opposing wall-face gaps within each Room, plus window dimensions/clearances and optional curtain-grid spacing.")

    for result in room_results:
        room = result["room"]
        lines.append("## Room {}".format(room_label(room)))
        lines.append("**Boundary walls:** {}  |  **Opposing wall pairs measured:** {}  |  **Non-whole gaps:** {}".format(
            result["walls"], result["measured"], len(result["gaps"])))
        if result["walls"] == 0:
            lines.append("No host-model wall boundaries found. The Room may be unbounded or bounded by linked walls, model lines, or other non-Wall elements.")
        if result["non_wall_boundaries"]:
            lines.append("{} non-wall or linked boundary segment(s) ignored.".format(
                result["non_wall_boundaries"]))
        if result["skipped_geometry"]:
            lines.append("{} boundary wall(s) skipped for straight-wall face geometry.".format(
                result["skipped_geometry"]))

        for finding in result["gaps"][:MAX_LISTED]:
            _, mm, wall_a, wall_b, _, _ = finding
            lines.append("- Wall gap **{:.3f} mm** | walls {} and {}".format(
                mm, link(wall_a.Id), link(wall_b.Id)))

        lines.append("### Windows")
        lines.append("**Windows on Room boundary walls:** {}  |  **Windows with non-whole values:** {}  |  **Non-whole gaps between windows:** {}".format(
            result["windows_checked"], len(result["window_findings"]),
            len(result["window_gaps"])))
        for _, instance, host, values in result["window_findings"][:MAX_LISTED]:
            value_text = "; ".join("{} **{:.3f} mm**".format(label, mm)
                                    for label, mm in values)
            lines.append("- Window {} | {} | host wall {} | {}".format(
                link(instance.Id), window_name(instance), link(host.Id), value_text))
        for _, mm, window_a, window_b, host in result["window_gaps"][:MAX_LISTED]:
            lines.append("- Gap between windows **{:.3f} mm** | windows {} and {} | wall {}".format(
                mm, link(window_a.Id), link(window_b.Id), link(host.Id)))

        if opts["grids"]:
            lines.append("### Curtain-wall grids")
            lines.append("**Curtain walls checked:** {}  |  **Non-whole grid spacings:** {}".format(
                result["grid_walls"], len(result["grids"])))
            if result["skipped_grid_walls"]:
                lines.append("{} curtain wall(s) skipped while reading grids.".format(
                    result["skipped_grid_walls"]))
            for _, wall, label, mm in result["grids"][:MAX_LISTED]:
                lines.append("- {} **{:.3f} mm** | curtain wall {}".format(
                    label, mm, link(wall.Id)))

        if not result["gaps"] and not result["window_findings"] and \
                not result["window_gaps"] and not result["grids"]:
            lines.append("- No non-whole wall gaps, window values, or grid spacings found.")

    if opts["dimensions"]:
        if all_gap_findings:
            created, skipped, detail = create_gap_dimensions(all_gap_findings)
            lines.append("## Revit dimensions")
            lines.append("**Created:** {}  |  **Skipped:** {}".format(created, skipped))
            if detail:
                lines.append("Notes: {}".format(detail))
        else:
            lines.append("## Revit dimensions")
            lines.append("No non-whole Room wall gaps were found, so no dimensions were created.")

    # Deduplicate ids while retaining their original order.
    unique_failing_ids = []
    seen_ids = set()
    for element_id in failing_element_ids:
        key = idv(element_id)
        if key not in seen_ids:
            seen_ids.add(key)
            unique_failing_ids.append(element_id)

    if opts["highlight"]:
        try:
            if unique_failing_ids:
                count = qol_highlight.apply(doc, doc.ActiveView, unique_failing_ids)
                lines.append("---")
                lines.append("**Highlighted {} failing element(s)** in active view '{}'.".format(
                    count, doc.ActiveView.Name))
                lines.append("Use the existing Check Dist clear-highlight action to remove the override.")
            else:
                qol_highlight.clear(doc, doc.ActiveView)
        except Exception as ex:
            lines.append("**Highlight not applied:** {}".format(ex))

    show_report(lines)

    if opts["select"] and unique_failing_ids:
        try:
            selection_ids = List[ElementId]()
            for element_id in unique_failing_ids:
                selection_ids.Add(element_id)
            uidoc.Selection.SetElementIds(selection_ids)
        except Exception:
            pass


main()
