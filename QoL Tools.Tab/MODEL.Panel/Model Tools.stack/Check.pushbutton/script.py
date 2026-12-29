#! python3
# -*- coding: utf-8 -*-
"""Room Distance Check

Workflow:
  1. "Select Rooms in Revit..." (or preselect them before running).
  2. Clear distances between opposing walls of each Room.
  3. Along every straight Room side: corner to door/window, and between
     doors/windows.
  4. Door and window width, height, sill height and head height.
  5. Optionally spacing between adjacent curtain-wall grid lines.
  6. "Place dimensions" dimensions the wrong values: distances and widths in a
     plan view; sill, head and height in a section or elevation facing the wall.

Limitations:
  - Only host-model walls and the doors/windows hosted in them. Linked models,
    curtain-wall doors and curved sides are not checked.
  - Opening edges are taken from the family Width. A dimension is kept only if
    the family's reference planes give the same value.
"""

__title__ = "Whole Number\nCheck"
__author__ = ""

import os
import sys
import uuid

# Shared QoL Tools look (lib folder next to the .tab folder).
_qol_root = os.path.dirname(os.path.abspath(__file__))
while not os.path.isdir(os.path.join(_qol_root, "lib")) and os.path.dirname(_qol_root) != _qol_root:
    _qol_root = os.path.dirname(_qol_root)
sys.path.insert(0, os.path.join(_qol_root, "lib"))
import qol_ui
import qol_highlight
import qol_roomcheck
import importlib
importlib.reload(qol_roomcheck)     # CPython keeps old lib copies in memory

import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    BuiltInCategory, BuiltInParameter, Dimension, ElementId, FamilyInstance,
    FamilyInstanceReferenceType,
    FilteredElementCollector, HostObjectUtils, Line, LocationPoint, PlanarFace,
    ReferenceArray, ShellLayerType, SpatialElementBoundaryLocation,
    SpatialElementBoundaryOptions, StorageType, Transaction, TransactionStatus,
    ViewPlan, ViewSection, Wall, WallKind, XYZ)
from Autodesk.Revit.DB import Options
from Autodesk.Revit.DB.Architecture import Room
from Autodesk.Revit.UI.Selection import ObjectType, ISelectionFilter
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


STEP = {"mm": 10.0}          # set from the options window


def is_whole(value_mm, tol_mm):
    """"Whole" means a multiple of the chosen step (10 mm by default)."""
    return qol_roomcheck.fits_step(value_mm, tol_mm, STEP["mm"])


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


class RoomSelectionFilter(ISelectionFilter):
    # A unique namespace avoids Python.NET interface-type collisions on reruns.
    __namespace__ = "QoLCheckDistRoomFilter_" + uuid.uuid4().hex

    def AllowElement(self, element):
        try:
            return isinstance(element, Room)
        except Exception:
            return False

    def AllowReference(self, reference, position):
        return False


def unique_rooms(element_ids):
    rooms, seen = [], set()
    for element_id in element_ids:
        element = doc.GetElement(element_id)
        if isinstance(element, Room) and idv(element.Id) not in seen:
            seen.add(idv(element.Id))
            rooms.append(element)
    return rooms


def pick_rooms(previous_rooms):
    """Pick Rooms the same way Floor by Room does."""
    try:
        references = uidoc.Selection.PickObjects(
            ObjectType.Element, RoomSelectionFilter(),
            "Select one or more Rooms, then click Finish or press Enter.")
    except OperationCanceledException:
        return previous_rooms
    except Exception as ex:
        alert("Selection error: {}".format(ex))
        return previous_rooms
    return unique_rooms([reference.ElementId for reference in references])


def ask_options(room_count, values_before):
    """Returns (action, values): action is "pick", "run" or None."""
    form = Form()
    form.Text = APP_TITLE
    form.StartPosition = FormStartPosition.CenterScreen
    form.FormBorderStyle = FormBorderStyle.FixedDialog
    form.MaximizeBox = False
    form.MinimizeBox = False
    form.ClientSize = Size(470, 437)

    box = GroupBox()
    box.Text = "Room distance settings (mm)"
    box.Location = Point(12, 10)
    box.Size = Size(446, 139)
    form.Controls.Add(box)

    fields = {}
    for i, (key, caption, default) in enumerate((
            ("step", "Dimensions must be in steps of", "10"),
            ("tol", "Allowed deviation", "0.01"),
            ("max_gap", "Ignore wall gaps larger than", "10000"),
            ("overlap", "Minimum overlap of opposing walls", "100"))):
        label = Label()
        label.Text = caption
        label.AutoSize = True
        label.Location = Point(14, 25 + i * 27)
        field = TextBox()
        field.Text = values_before.get(key, default)
        field.Location = Point(320, 22 + i * 27)
        field.Size = Size(105, 22)
        box.Controls.Add(label)
        box.Controls.Add(field)
        fields[key] = field

    c_grids = CheckBox()
    c_grids.Text = "Check spacing between adjacent curtain-wall grid lines only"
    c_grids.AutoSize = True
    c_grids.Checked = values_before.get("grids", True)
    c_grids.Location = Point(18, 163)
    form.Controls.Add(c_grids)

    c_select = CheckBox()
    c_select.Text = "Select elements with wrong results after the check"
    c_select.AutoSize = True
    c_select.Checked = values_before.get("select", False)
    c_select.Location = Point(18, 191)
    form.Controls.Add(c_select)

    c_highlight = CheckBox()
    c_highlight.Text = "Temporarily highlight failing elements in the active view"
    c_highlight.AutoSize = True
    c_highlight.Checked = values_before.get("highlight", False)
    c_highlight.Location = Point(18, 219)
    form.Controls.Add(c_highlight)

    hint = Label()
    hint.Text = ("Doors and windows: width, height, sill and head height,\n"
                 "distances to Room corners and to each other.\n"
                 "Curtain walls: grid-to-grid only; panel and edge spacings excluded.")
    hint.AutoSize = True
    hint.ForeColor = Color.DimGray
    hint.Location = Point(20, 259)
    form.Controls.Add(hint)

    pick = Button()
    pick.Text = "Select Rooms in Revit..."
    pick.DialogResult = DialogResult.Retry
    pick.Location = Point(18, 339)
    pick.Size = Size(200, 34)
    form.Controls.Add(pick)
    selected = Label()
    selected.Text = "Selected rooms: {}".format(room_count)
    selected.AutoSize = True
    selected.Location = Point(232, 347)
    form.Controls.Add(selected)

    ok = Button()
    ok.Text = "Run"
    ok.Enabled = room_count > 0
    ok.DialogResult = DialogResult.OK
    ok.Location = Point(276, 395)
    ok.Size = Size(82, 28)
    cancel = Button()
    cancel.Text = "Cancel"
    cancel.DialogResult = DialogResult.Cancel
    cancel.Location = Point(368, 395)
    cancel.Size = Size(82, 28)
    form.Controls.Add(ok)
    form.Controls.Add(cancel)
    form.AcceptButton = ok
    form.CancelButton = cancel

    qol_ui.style_form(form)
    result = form.ShowDialog()
    state = dict((key, field.Text) for key, field in fields.items())
    state.update(grids=c_grids.Checked, select=c_select.Checked,
                 highlight=c_highlight.Checked)
    if result == DialogResult.Retry:
        return "pick", state
    if result == DialogResult.OK:
        return "run", state
    return None, state


def parse_options(state):
    try:
        values = dict((key, float(state[key].replace(",", ".")))
                      for key in ("step", "tol", "max_gap", "overlap"))
    except ValueError:
        alert("Settings must be valid numbers.")
        return None

    if values["max_gap"] <= 0 or values["overlap"] < 0:
        alert("Maximum gap must be greater than zero and minimum overlap cannot be negative.")
        return None

    if values["step"] <= 0:
        alert("The step must be greater than zero.")
        return None

    return {
        "step": values["step"],
        "tol": max(abs(values["tol"]), MIN_TOL_MM),
        "max_gap": values["max_gap"],
        "overlap": values["overlap"],
        "grids": state["grids"],
        "select": state["select"],
        "highlight": state["highlight"],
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


OPENING_WIDTH = (
    _get_built_in_parameters("DOOR_WIDTH", "WINDOW_WIDTH", "FAMILY_WIDTH_PARAM"),
    ("Width",))
OPENING_HEIGHT = (
    _get_built_in_parameters("DOOR_HEIGHT", "WINDOW_HEIGHT", "FAMILY_HEIGHT_PARAM"),
    ("Height",))
OPENING_SILL = (
    _get_built_in_parameters("INSTANCE_SILL_HEIGHT_PARAM"), ("Sill Height",))
OPENING_HEAD = (
    _get_built_in_parameters("INSTANCE_HEAD_HEIGHT_PARAM"), ("Head Height",))


def read_length(instance, parameter_spec):
    """Read a length parameter from an instance or its type, in feet."""
    built_ins, parameter_names = parameter_spec
    owners = [instance]
    try:
        if instance.Symbol is not None:
            owners.append(instance.Symbol)
    except Exception:
        pass
    for owner in owners:
        candidates = [(owner.get_Parameter, item) for item in built_ins]
        candidates += [(owner.LookupParameter, item) for item in parameter_names]
        for getter, key in candidates:
            try:
                parameter = getter(key)
                if parameter is not None and parameter.HasValue and \
                        parameter.StorageType == StorageType.Double:
                    return parameter.AsDouble()
            except Exception:
                continue
    return None


def opening_name(instance):
    if isinstance(instance, CurtainOpening):
        return instance.wall.Name
    try:
        return "{}: {}".format(instance.Symbol.FamilyName, instance.Name)
    except Exception:
        return "Opening"


def opening_kind(instance):
    if isinstance(instance, CurtainOpening):
        return "Curtain wall"
    try:
        if idv(instance.Category.Id) == int(BuiltInCategory.OST_Doors):
            return "Door"
    except Exception:
        pass
    return "Window"


def openings_by_wall():
    """{wall id: [door / window instances]} for the whole model."""
    result = {}
    for category in (BuiltInCategory.OST_Doors, BuiltInCategory.OST_Windows):
        for instance in (FilteredElementCollector(doc).OfCategory(category)
                         .WhereElementIsNotElementType()):
            try:
                if isinstance(instance, FamilyInstance) and isinstance(instance.Host, Wall) \
                        and isinstance(instance.Location, LocationPoint):
                    result.setdefault(idv(instance.Host.Id), []).append(instance)
            except Exception:
                continue
    return result


class CurtainOpening(object):
    """A curtain wall set into a basic wall, checked like a window."""

    def __init__(self, curtain, host):
        self.wall, self.Host, self.Id = curtain, host, curtain.Id
        curve = curtain.Location.Curve
        self.start, self.end = curve.GetEndPoint(0), curve.GetEndPoint(1)

    def lengths(self):
        """{label: feet} like a window's parameters."""
        values = {"Width": ((self.end.X - self.start.X) ** 2 +
                            (self.end.Y - self.start.Y) ** 2) ** 0.5}
        try:
            offset = self.wall.get_Parameter(BuiltInParameter.WALL_BASE_OFFSET).AsDouble()
            height = self.wall.get_Parameter(BuiltInParameter.WALL_USER_HEIGHT_PARAM).AsDouble()
            values.update({"Height": height, "Sill height": offset,
                           "Head height": offset + height})
        except Exception:
            pass
        return values


def embedded_curtain_walls():
    """Curtain walls lying inside the thickness and length of a basic wall."""
    basic, curtain = [], []
    for wall in (FilteredElementCollector(doc).OfClass(Wall)
                 .WhereElementIsNotElementType()):
        try:
            if not isinstance(wall.Location.Curve, Line):
                continue
            if wall.WallType.Kind == WallKind.Curtain:
                curtain.append(wall)
            elif wall.WallType.Kind == WallKind.Basic:
                basic.append(wall)
        except Exception:
            continue

    # Read each host wall's curve, direction, width and length once instead
    # of repeating those Revit API calls for every curtain wall.
    hosts = []
    for host in basic:
        try:
            host_line = host.Location.Curve
            hosts.append((host, host_line.GetEndPoint(0), host_line.Direction,
                          float(host.Width), float(host_line.Length)))
        except Exception:
            continue

    result = {}
    for item in curtain:
        try:
            line = item.Location.Curve
            p0, p1 = line.GetEndPoint(0), line.GetEndPoint(1)
            line_direction = line.Direction
        except Exception:
            continue
        for host, a, d, width, host_length in hosts:
            if abs(line_direction.X * d.Y - line_direction.Y * d.X) > 1e-4:
                continue
            if abs(p0.Z - a.Z) > 30.0:                  # another storey
                continue
            across = abs((p0.Y - a.Y) * d.X - (p0.X - a.X) * d.Y)
            if across > width / 2.0 + 50 * MM:
                continue
            ends = [(p.X - a.X) * d.X + (p.Y - a.Y) * d.Y for p in (p0, p1)]
            if min(ends) >= -50 * MM and max(ends) <= host_length + 50 * MM:
                result[idv(item.Id)] = CurtainOpening(item, host)
                break
    return result


def room_runs(room, curtains):
    """Straight sides of a Room, collinear boundary segments joined."""
    options = SpatialElementBoundaryOptions()
    options.SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish
    runs = []
    for loop in (room.GetBoundarySegments(options) or []):
        segments = []
        for segment in loop:
            curve = segment.GetCurve()
            element = doc.GetElement(segment.ElementId)
            if isinstance(curve, Line):
                p0, p1 = curve.GetEndPoint(0), curve.GetEndPoint(1)
                segments.append(((p0.X, p0.Y), (p1.X, p1.Y), element))
            else:
                segments.append(None)
        segments = qol_roomcheck.flatten_recesses(
            segments, lambda e: e is not None and isinstance(e, Wall) and idv(e.Id) in curtains,
            600 * MM)
        runs.extend(qol_roomcheck.merge_runs(segments))
    return runs


def curtain_span(item, start, direction, room_box):
    """(left, right) of a curtain wall along a Room side, or None."""
    (x0, y0), (ux, uy) = start, direction
    line = item.wall.Location.Curve.Direction
    if abs(line.X * uy - line.Y * ux) > 1e-4:
        return None
    across = abs((item.start.Y - y0) * ux - (item.start.X - x0) * uy)
    if across > item.Host.Width + 100 * MM:
        return None
    if room_box is not None:
        box = item.wall.get_BoundingBox(None)
        if box is not None and (box.Max.Z <= room_box.Min.Z or box.Min.Z >= room_box.Max.Z):
            return None
    ends = [(p.X - x0) * ux + (p.Y - y0) * uy for p in (item.start, item.end)]
    return min(ends), max(ends)


def check_room_openings(room, wall_openings, curtains, tol_mm):
    """Return (sizes, distances, checked count) for one Room."""
    sizes, distances, checked = {}, [], {}
    room_box = room.get_BoundingBox(None)
    for run in room_runs(room, curtains):
        (x0, y0), (x1, y1) = run["start"], run["end"]
        length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        if length <= 1e-6:
            continue
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        spans, by_key = [], {}
        walls = dict((idv(w.Id), w) for w in run["parts"] if isinstance(w, Wall))
        for wall_id, wall in walls.items():
            for instance in wall_openings.get(wall_id, []):
                point = instance.Location.Point
                along = (point.X - x0) * ux + (point.Y - y0) * uy
                across = abs((point.Y - y0) * ux - (point.X - x0) * uy)
                if across > wall.Width + 100 * MM:
                    continue
                width = read_length(instance, OPENING_WIDTH)
                if width is None:
                    # only report it if it sits on this side of the Room
                    if 0 <= along <= length:
                        checked[idv(instance.Id)] = instance
                    continue
                if along + width / 2.0 <= 0 or along - width / 2.0 >= length:
                    continue
                checked[idv(instance.Id)] = instance
                key = idv(instance.Id)
                by_key[key] = instance
                spans.append((along - width / 2.0, along + width / 2.0, key))

        for key, item in curtains.items():
            span = curtain_span(item, (x0, y0), (ux, uy), room_box)
            if span is None or span[1] <= 0 or span[0] >= length:
                continue
            checked[key] = item
            by_key[key] = item
            spans.append((span[0], span[1], key))

        for start, start_key, end, end_key in qol_roomcheck.clear_distances(length, spans):
            value_mm = (end - start) * FT_TO_MM
            if value_mm <= tol_mm or is_whole(value_mm, tol_mm):
                continue
            distances.append({
                "mm": value_mm, "from": by_key.get(start_key), "to": by_key.get(end_key),
                "start": (x0 + ux * start, y0 + uy * start), "direction": (ux, uy),
                "corner": run["before"] if start_key is None else (
                    run["after"] if end_key is None else None)})

    for key, instance in checked.items():
        values = []
        for label, spec in (("Width", OPENING_WIDTH), ("Height", OPENING_HEIGHT),
                            ("Sill height", OPENING_SILL), ("Head height", OPENING_HEAD)):
            if isinstance(instance, CurtainOpening):
                feet = instance.lengths().get(label)
            else:
                feet = read_length(instance, spec)
            if feet is not None and not is_whole(feet * FT_TO_MM, tol_mm):
                values.append((label, feet * FT_TO_MM))
        if values:
            sizes[key] = (instance, values)
    distances.sort(key=lambda item: item["mm"])
    ordered = sorted(sizes.values(), key=lambda item: opening_name(item[0]).lower())
    return ordered, distances, len(checked)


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

        status = transaction.Commit()
        started = False
        if status != TransactionStatus.Committed:
            return 0, len(findings), "Dimension transaction did not commit (status: {}).".format(status)
    except Exception as ex:
        if started:
            try:
                if transaction.GetStatus() == TransactionStatus.Started:
                    transaction.RollBack()
            except Exception:
                pass
        return 0, len(findings), "Dimension transaction failed: {}".format(ex)

    detail = "; ".join("{} {}".format(count, reason)
                        for reason, count in reasons.items())
    return created, skipped, detail


def family_reference(instance, reference_type):
    try:
        references = list(instance.GetReferences(reference_type))
        return references[0] if references else None
    except Exception:
        return None


def corner_reference(element, point, direction):
    """Face of the wall that closes a Room side at `point` (x, y)."""
    if not isinstance(element, Wall):
        return None
    geometry = wall_geometry(element)
    if geometry is None:
        return None
    for face, reference in zip(geometry["faces"], geometry["references"]):
        nx, ny, ox, oy = face[:4]
        if abs(nx * direction[0] + ny * direction[1]) < 0.9999:
            continue
        if abs(nx * (point[0] - ox) + ny * (point[1] - oy)) < 2 * MM:
            return reference
    return None


def jamb_reference(host, position, direction):
    """Face of the host wall's opening, square to the side, at `position`."""
    options = Options()
    options.ComputeReferences = True
    for solid in host.get_Geometry(options):
        for face in (getattr(solid, "Faces", None) or []):
            if not isinstance(face, PlanarFace):
                continue
            normal, origin = face.FaceNormal, face.Origin
            if abs(normal.X * direction[0] + normal.Y * direction[1]) < 0.9999:
                continue
            if abs((position[0] - origin.X) * direction[0] +
                   (position[1] - origin.Y) * direction[1]) < 2 * MM:
                return face.Reference
    return None


def edge_reference(instance, position, direction):
    """The Left or Right reference of an opening nearest a position along a side."""
    if isinstance(instance, CurtainOpening):
        return jamb_reference(instance.Host, position, direction)
    point = instance.Location.Point
    towards = ((position[0] - point.X) * direction[0] +
               (position[1] - point.Y) * direction[1])
    hand = instance.HandOrientation
    right = hand.X * direction[0] + hand.Y * direction[1]
    sides = [FamilyInstanceReferenceType.Right, FamilyInstanceReferenceType.Left]
    if towards * right <= 0:
        sides.reverse()          # flipped families: the other one is tried too
    return [family_reference(instance, side) for side in sides]


def add_dimension(view, line, first, second, expected_mm, existing):
    """Place one dimension and keep it only if it shows the checked value.
    first / second may be lists of candidate references.
    Returns None on success, otherwise the reason."""
    firsts = [r for r in (first if isinstance(first, list) else [first]) if r is not None]
    seconds = [r for r in (second if isinstance(second, list) else [second]) if r is not None]
    reason = "no usable reference (family plane or corner face)"
    for one in firsts:
        for two in seconds:
            key = stable_reference_pair(one, two)
            if key is not None and key in existing:
                return "dimension already exists"
            references = ReferenceArray()
            references.Append(one)
            references.Append(two)
            try:
                dimension = doc.Create.NewDimension(view, line, references)
            except Exception:
                reason = "Revit rejected the references"
                continue
            if dimension is None:
                reason = "Revit did not create it"
                continue
            value = dimension.Value
            if value is None:
                # Only pay for a full regeneration when Revit needs one.
                doc.Regenerate()
                value = dimension.Value
            if value is not None and abs(value * FT_TO_MM - expected_mm) <= 0.05:
                if key is not None:
                    existing.add(key)
                return None
            doc.Delete(dimension.Id)
            reason = "family planes do not match the checked value"
    return reason


def plan_distance_job(view, room, item):
    ux, uy = item["direction"]
    sx, sy = item["start"]
    length = item["mm"] * MM
    z = view.GenLevel.ProjectElevation
    # offset the dimension into the Room
    nx, ny = -uy, ux
    probe = XYZ(sx + ux * length / 2 + nx * 0.3, sy + uy * length / 2 + ny * 0.3, z + 3.0)
    if not room.IsPointInRoom(probe):
        nx, ny = -nx, -ny
    offset = 400 * MM
    end = (sx + ux * length, sy + uy * length)
    line = Line.CreateBound(XYZ(sx + nx * offset, sy + ny * offset, z),
                            XYZ(end[0] + nx * offset, end[1] + ny * offset, z))
    refs = []
    for instance, position in ((item["from"], item["start"]), (item["to"], end)):
        if instance is None:
            refs.append(corner_reference(item["corner"], position, item["direction"]))
        else:
            refs.append(edge_reference(instance, position, item["direction"]))
    return line, refs[0], refs[1], item["mm"]


def curtain_width_job(view, item, value_mm):
    line = item.wall.Location.Curve
    u = line.Direction
    z = view.GenLevel.ProjectElevation
    shift = item.Host.Width / 2.0 + 250 * MM
    a = XYZ(item.start.X - u.Y * shift, item.start.Y + u.X * shift, z)
    b = XYZ(item.end.X - u.Y * shift, item.end.Y + u.X * shift, z)
    refs = [jamb_reference(item.Host, (p.X, p.Y), (u.X, u.Y)) for p in (item.start, item.end)]
    return Line.CreateBound(a, b), refs[0], refs[1], value_mm


def plan_width_job(view, instance, value_mm):
    hand, facing = instance.HandOrientation, instance.FacingOrientation
    point = instance.Location.Point
    z = view.GenLevel.ProjectElevation
    offset = instance.Host.Width / 2.0 + 250 * MM
    half = value_mm * MM / 2.0
    cx, cy = point.X + facing.X * offset, point.Y + facing.Y * offset
    line = Line.CreateBound(XYZ(cx - hand.X * half, cy - hand.Y * half, z),
                            XYZ(cx + hand.X * half, cy + hand.Y * half, z))
    return (line, family_reference(instance, FamilyInstanceReferenceType.Left),
            family_reference(instance, FamilyInstanceReferenceType.Right), value_mm)


def vertical_job(view, instance, label, value_mm):
    """Sill / head from the level, or height from sill to head."""
    level = doc.GetElement(instance.LevelId)
    point = instance.Location.Point
    right = view.RightDirection
    width = read_length(instance, OPENING_WIDTH) or 3.0
    shift = {"Sill height": 150, "Head height": 350, "Height": 550}[label] * MM + width / 2.0
    x, y = point.X + right.X * shift, point.Y + right.Y * shift
    bottom = family_reference(instance, FamilyInstanceReferenceType.Bottom)
    top = family_reference(instance, FamilyInstanceReferenceType.Top)
    base = level.ProjectElevation
    sill = read_length(instance, OPENING_SILL) or 0.0
    if label == "Height":
        first, second, z0 = bottom, top, base + sill
    else:
        first = level.GetPlaneReference()
        second, z0 = (bottom if label == "Sill height" else top), base
    z1 = z0 + value_mm * MM
    if abs(z1 - z0) < 1 * MM:
        z1 = z0 + 1.0
    return (Line.CreateBound(XYZ(x, y, z0), XYZ(x, y, z1)), first, second, value_mm)


def create_opening_dimensions(room_results):
    """Dimension wrong distances / sizes in the active view.
    Returns (created, {reason: count})."""
    view = doc.ActiveView
    is_plan = isinstance(view, ViewPlan) and view.GenLevel is not None
    is_elevation = isinstance(view, ViewSection)
    created, reasons, jobs = 0, {}, []

    def skip(reason):
        reasons[reason] = reasons.get(reason, 0) + 1

    visible = set(idv(e.Id) for e in FilteredElementCollector(doc, view.Id)
                  .WhereElementIsNotElementType())
    seen = set()
    for result in room_results:
        room = result["room"]
        for item in result["opening_distances"]:
            ends = [e for e in (item["from"], item["to"]) if e is not None]
            if not is_plan:
                skip("distance: open a plan view")
            elif any(idv(e.Id) not in visible for e in ends):
                skip("opening is not visible in this view")
            else:
                jobs.append((plan_distance_job, (view, room, item)))
        for instance, values in result["opening_sizes"]:
            for label, value_mm in values:
                if (idv(instance.Id), label) in seen:
                    continue
                seen.add((idv(instance.Id), label))
                if label == "Width":
                    if not is_plan:
                        skip("width: open a plan view")
                    elif idv(instance.Id) not in visible:
                        skip("opening is not visible in this view")
                    else:
                        build = curtain_width_job if isinstance(
                            instance, CurtainOpening) else plan_width_job
                        jobs.append((build, (view, instance, value_mm)))
                elif isinstance(instance, CurtainOpening):
                    skip("curtain wall heights are reported only")
                elif not is_elevation or abs(view.ViewDirection.DotProduct(
                        instance.FacingOrientation)) < 0.999:
                    skip("sill/head/height: open a section or elevation facing the wall")
                elif idv(instance.Id) not in visible:
                    skip("opening is not visible in this view")
                else:
                    jobs.append((vertical_job, (view, instance, label, value_mm)))

    existing = set()
    for dimension in (FilteredElementCollector(doc, view.Id).OfClass(Dimension)
                      .WhereElementIsNotElementType()):
        try:
            references = dimension.References
            if references.Size == 2:
                existing.add(stable_reference_pair(references.get_Item(0), references.get_Item(1)))
        except Exception:
            continue

    if jobs:
        transaction = Transaction(doc, "Dimension wrong door / window values")
        transaction.Start()
        try:
            for build, arguments in jobs:
                try:
                    line, first, second, expected = build(*arguments)
                    reason = add_dimension(view, line, first, second, expected, existing)
                except Exception:
                    reason = "Revit rejected the references"
                if reason is None:
                    created += 1
                else:
                    skip(reason)
            status = transaction.Commit()
            if status != TransactionStatus.Committed:
                raise Exception("Revit did not commit the dimensions (status: {}).".format(status))
        except Exception:
            try:
                if transaction.GetStatus() == TransactionStatus.Started:
                    transaction.RollBack()
            except Exception:
                pass
            raise
    return created, reasons


def ask_place_dimensions(count):
    """Results window with the dimension button."""
    form = Form()
    form.Text = APP_TITLE
    form.StartPosition = FormStartPosition.CenterScreen
    form.FormBorderStyle = FormBorderStyle.FixedDialog
    form.MaximizeBox = False
    form.MinimizeBox = False
    form.TopMost = True
    form.ClientSize = Size(420, 140)
    label = Label()
    label.Text = ("{} wrong value(s) found. The full list is in the report window.\n\n"
                  "Dimensions are placed in the active view.").format(count)
    label.Location = Point(16, 16)
    label.Size = Size(390, 70)
    form.Controls.Add(label)
    place = Button()
    place.Text = "Place dimensions"
    place.DialogResult = DialogResult.OK
    place.Location = Point(150, 96)
    place.Size = Size(160, 30)
    close = Button()
    close.Text = "Close"
    close.DialogResult = DialogResult.Cancel
    close.Location = Point(320, 96)
    close.Size = Size(84, 30)
    form.Controls.Add(place)
    form.Controls.Add(close)
    form.AcceptButton = place
    form.CancelButton = close
    qol_ui.style_form(form)
    qol_ui.style_button(place, "approve")
    return form.ShowDialog() == DialogResult.OK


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
    rooms = unique_rooms(uidoc.Selection.GetElementIds())   # preselection
    state = {}
    while True:
        action, state = ask_options(len(rooms), state)
        if action == "pick":
            rooms = pick_rooms(rooms)
            continue
        if action != "run" or not rooms:
            return
        opts = parse_options(state)
        if opts is not None:
            break
    STEP["mm"] = opts["step"]

    all_gap_findings = []
    all_grid_findings = []
    failing_element_ids = []
    room_results = []
    wall_openings = openings_by_wall()
    curtains = embedded_curtain_walls()

    for room in rooms:
        walls, skipped_non_wall = room_boundary_walls(room)
        gaps, measured, usable_walls, skipped_geometry = check_room_wall_gaps(
            room, walls, opts["tol"], opts["max_gap"], opts["overlap"])
        grids, checked_grid_walls, skipped_grid_walls = ([], 0, 0)
        if opts["grids"]:
            grids, checked_grid_walls, skipped_grid_walls = check_room_curtain_grids(
                room, walls, opts["tol"])

        opening_sizes, opening_distances, openings_checked = check_room_openings(
            room, wall_openings, curtains, opts["tol"])

        all_gap_findings.extend(gaps)
        all_grid_findings.extend(grids)

        for finding in gaps:
            failing_element_ids.extend([finding[2].Id, finding[3].Id])
        for finding in grids:
            failing_element_ids.append(finding[1].Id)
        for instance, values in opening_sizes:
            failing_element_ids.extend([instance.Id, instance.Host.Id])
        for item in opening_distances:
            for end in (item["from"], item["to"]):
                if end is not None:
                    failing_element_ids.extend([end.Id, end.Host.Id])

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
            "opening_sizes": opening_sizes,
            "opening_distances": opening_distances,
            "openings_checked": openings_checked,
        })

    opening_error_count = sum(
        len(result["opening_distances"]) +
        sum(len(values) for _, values in result["opening_sizes"])
        for result in room_results)
    total_bad = len(all_gap_findings) + len(all_grid_findings) + opening_error_count

    lines = []
    lines.append("# {} value(s) not in {:g} mm steps".format(total_bad, opts["step"]) if total_bad
                 else "# All checked Room distances are in {:g} mm steps".format(opts["step"]))
    lines.append("**Rooms selected:** {}  |  **Tolerance:** {} mm  |  **Maximum wall gap:** {} mm".format(
        len(rooms), opts["tol"], opts["max_gap"]))
    lines.append("**Method:** opposing wall-face gaps within each Room, distances along Room sides, door/window sizes, sill and head heights, and optional curtain-grid spacing.")

    for result in room_results:
        room = result["room"]
        lines.append("## Room {}".format(room_label(room)))
        lines.append("**Boundary walls:** {}  |  **Opposing wall pairs measured:** {}  |  **Wrong gaps:** {}".format(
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

        lines.append("### Doors and windows")
        lines.append("**Checked:** {}  |  **With wrong sizes:** {}  |  **Wrong distances:** {}".format(
            result["openings_checked"], len(result["opening_sizes"]),
            len(result["opening_distances"])))
        for instance, values in result["opening_sizes"][:MAX_LISTED]:
            value_text = "; ".join("{} **{:.3f} mm**".format(label, mm)
                                    for label, mm in values)
            lines.append("- {} {} | {} | {}".format(
                opening_kind(instance), link(instance.Id), opening_name(instance), value_text))
        for item in result["opening_distances"][:MAX_LISTED]:
            ends = [("corner" if e is None else "{} {}".format(opening_kind(e).lower(), link(e.Id)))
                    for e in (item["from"], item["to"])]
            lines.append("- Distance **{:.3f} mm** | {} to {}".format(item["mm"], ends[0], ends[1]))

        if opts["grids"]:
            lines.append("### Curtain-wall grids")
            lines.append("**Curtain walls checked:** {}  |  **Wrong grid spacings:** {}".format(
                result["grid_walls"], len(result["grids"])))
            if result["skipped_grid_walls"]:
                lines.append("{} curtain wall(s) skipped while reading grids.".format(
                    result["skipped_grid_walls"]))
            for _, wall, label, mm in result["grids"][:MAX_LISTED]:
                lines.append("- {} **{:.3f} mm** | curtain wall {}".format(
                    label, mm, link(wall.Id)))

        if not result["gaps"] and not result["opening_sizes"] and \
                not result["opening_distances"] and not result["grids"]:
            lines.append("- Nothing wrong found.")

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
                lines.append("Use the existing DimCheck clear-highlight action to remove the override.")
            else:
                qol_highlight.clear(doc, doc.ActiveView)
        except Exception as ex:
            lines.append("**Highlight not applied:** {}".format(ex))

    show_report(lines)

    dimensionable = len(all_gap_findings) + opening_error_count
    if dimensionable and ask_place_dimensions(total_bad):
        created, reasons = 0, {}
        try:
            created, reasons = create_opening_dimensions(room_results)
            if all_gap_findings:
                wall_created, wall_skipped, detail = create_gap_dimensions(all_gap_findings)
                created += wall_created
                if detail:
                    reasons["wall gaps: " + detail] = wall_skipped
            summary = "Placed {} dimension(s).".format(created)
            if reasons:
                summary += "\n\nSkipped:\n" + "\n".join(
                    "- {} ({})".format(reason, count) for reason, count in reasons.items())
        except Exception as ex:
            summary = "Could not place dimensions: {}".format(ex)
        alert(summary)

    if opts["select"] and unique_failing_ids:
        try:
            selection_ids = List[ElementId]()
            for element_id in unique_failing_ids:
                selection_ids.Add(element_id)
            uidoc.Selection.SetElementIds(selection_ids)
        except Exception:
            pass


main()
