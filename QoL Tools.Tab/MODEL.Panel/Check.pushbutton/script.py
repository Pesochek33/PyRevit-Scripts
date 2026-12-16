#! python3
# -*- coding: utf-8 -*-
"""Whole Number Check

Finds distances that are not whole millimetres:
  1. DIMENSIONS - the real measured value of every linear dimension (also each
     segment of multi-segment dimensions). Dimensions whose text is overridden
     are flagged too, because the typed text hides the real value.
  2. WALL GAPS - the clear distance between facing faces of parallel straight
     walls (basic AND curtain walls) that overlap in plan and in height
     (room / corridor widths). Curtain walls are measured on their centre
     plane +/- half the type width.
  3. DOORS & WINDOWS - width, height, sill height, distance from each opening
     to the ends of its host wall (measured at the location line, the interior
     face or the exterior face - your choice) and the clear gap between
     neighbouring openings in the same wall.
  4. CURTAIN WALL GRIDS - wall length, spacing between vertical grid lines
     (including the first/last panel to the wall ends) and between horizontal
     grid lines.

Scope: whole project, active view, or the current selection.
Tolerance is adjustable (default 0.01 mm: 1250.004 passes, 1250.02 fails).
It can not go below 0.001 mm: Revit's own geometry carries rounding noise of
that size, so a "0" tolerance would flag perfectly whole values.

Results appear in the output window with clickable IDs. Optionally the failing
elements are selected in Revit. Nothing in the model is changed.

Limitations: curved walls are skipped, a wall in between two facing walls does
not hide the pair (the gap is still reported), and the distance from curtain
grid lines to the wall base/top is not checked.
"""

__title__ = "Whole Number\nCheck"
__author__ = ""

import os
import sys

# shared QoL Tools look (lib folder next to the .tab folder)
_qol_root = os.path.dirname(os.path.abspath(__file__))
while not os.path.isdir(os.path.join(_qol_root, "lib")) and os.path.dirname(_qol_root) != _qol_root:
    _qol_root = os.path.dirname(_qol_root)
sys.path.insert(0, os.path.join(_qol_root, "lib"))
import qol_ui
import qol_highlight

import clr
clr.AddReference("RevitAPI")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    BuiltInCategory, BuiltInParameter, Dimension, DimensionShape, ElementId,
    FamilyInstance, FilteredElementCollector, HostObjectUtils, Line,
    LocationPoint, PlanarFace, ShellLayerType, StorageType, Wall, WallKind)
from System.Windows.Forms import (
    Form, Label, TextBox, Button, GroupBox, CheckBox, RadioButton,
    ComboBox, ComboBoxStyle, MessageBox, MessageBoxButtons, MessageBoxIcon, DialogResult,
    FormStartPosition, FormBorderStyle)
from System.Drawing import Point, Size, Color

try:
    from pyrevit import forms
except Exception:
    forms = None

try:
    from pyrevit import script
    output = script.get_output()
    output = qol_ui.style_output(output)
except Exception:
    output = None

APP_TITLE = "Whole Number Check"
MM = 1.0 / 304.8          # millimetres -> Revit feet
FT_TO_MM = 304.8
PARALLEL = 0.99998        # |cos| of the angle between "parallel" faces (~0.36 deg)
MAX_LISTED = 300
MIN_TOL_MM = 0.001        # floor for the tolerance (floating point / geometry noise)

uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document


def alert(message, title=APP_TITLE):
    qol_ui.message(message, title)


def idv(element_id):
    try:
        return int(element_id.Value)
    except Exception:
        return int(element_id.IntegerValue)


# ---- pure logic begin ------------------------------------------------
def is_whole(value_mm, tol_mm):
    return abs(value_mm - round(value_mm)) <= tol_mm


def gap_between(fa, fb, min_overlap):
    """Clear distance between two facing wall faces (feet) or None.
    face = (nx, ny, ox, oy, tmin, tmax, zmin, zmax): horizontal unit normal,
    a point on the face, extent along t = (-ny, nx), and height range."""
    nax, nay, oax, oay, amin, amax, azmin, azmax = fa
    nbx, nby, obx, oby, bmin, bmax, bzmin, bzmax = fb
    if nax * nbx + nay * nby > -PARALLEL:
        return None                          # not facing each other
    d = nax * (obx - oax) + nay * (oby - oay)
    if d <= 0:
        return None                          # b lies behind a
    # b's own t axis points the opposite way, so its range is mirrored
    if min(amax, -bmin) - max(amin, -bmax) < min_overlap:
        return None
    if min(azmax, bzmax) - max(azmin, bzmin) < min_overlap:
        return None
    return d


def grid_pairs(boxes, cell):
    """boxes: {key: (xmin, ymin, xmax, ymax)} -> set of (key1, key2) sharing a cell."""
    cells = {}
    for key, (x0, y0, x1, y1) in boxes.items():
        for i in range(int(x0 // cell), int(x1 // cell) + 1):
            for j in range(int(y0 // cell), int(y1 // cell) + 1):
                cells.setdefault((i, j), []).append(key)
    pairs = set()
    for members in cells.values():
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                pairs.add((min(members[a], members[b]), max(members[a], members[b])))
    return pairs
def spacings(positions, start, end, eps=1e-5):
    """Gaps between sorted grid positions, including start->first and last->end
    (start/end may be None). Positions outside start..end are ignored."""
    values = sorted(set(round(p, 5) for p in positions))
    if start is not None and end is not None:
        lo, hi = min(start, end), max(start, end)
        values = [v for v in values if lo - eps <= v <= hi + eps]
        values = [lo] + [v for v in values if lo + eps < v < hi - eps] + [hi]
    return [b - a for a, b in zip(values, values[1:]) if b - a > eps]
# ---- pure logic end --------------------------------------------------


def ask_options():
    form = Form()
    form.Text = APP_TITLE
    form.StartPosition = FormStartPosition.CenterScreen
    form.FormBorderStyle = FormBorderStyle.FixedDialog
    form.MaximizeBox = False
    form.MinimizeBox = False
    form.ClientSize = Size(440, 476)

    box = GroupBox(); box.Text = "Scope"
    box.Location = Point(12, 10); box.Size = Size(416, 84)
    form.Controls.Add(box)
    radios = {}
    for i, (key, text) in enumerate((("project", "Whole project"),
                                     ("view", "Active view only"),
                                     ("selection", "Current selection"))):
        r = RadioButton(); r.Text = text; r.AutoSize = True
        r.Location = Point(14, 20 + 20 * i)
        r.Checked = key == "project"
        box.Controls.Add(r)
        radios[key] = r

    box = GroupBox(); box.Text = "Check"
    box.Location = Point(12, 102); box.Size = Size(416, 114)
    form.Controls.Add(box)
    checks = {}
    for i, (key, text) in enumerate((
            ("dims", "Dimensions (real measured values)"),
            ("walls", "Gaps between parallel walls, incl. curtain walls"),
            ("open", "Doors and windows (size, sill, position, spacing)"),
            ("curtain", "Curtain wall grids (length, panel spacing)"))):
        c = CheckBox(); c.Text = text; c.AutoSize = True; c.Checked = True
        c.Location = Point(14, 20 + 22 * i)
        box.Controls.Add(c)
        checks[key] = c

    box = GroupBox(); box.Text = "Settings (mm)"
    box.Location = Point(12, 224); box.Size = Size(416, 138)
    form.Controls.Add(box)
    fields = {}
    for i, (key, text, default) in enumerate((
            ("tol", "Tolerance (distance from a whole number)", "0.01"),
            ("max_gap", "Wall gaps: ignore gaps larger than", "10000"),
            ("overlap", "Wall gaps: minimum overlap of the walls", "100"))):
        lab = Label(); lab.Text = text; lab.AutoSize = True
        lab.Location = Point(14, 24 + 26 * i)
        tb = TextBox(); tb.Text = default
        tb.Location = Point(300, 21 + 26 * i); tb.Size = Size(96, 22)
        box.Controls.Add(lab); box.Controls.Add(tb)
        fields[key] = tb
    lab = Label(); lab.Text = "Openings: distance to wall ends at"; lab.AutoSize = True
    lab.Location = Point(14, 102)
    combo = ComboBox(); combo.DropDownStyle = ComboBoxStyle.DropDownList
    for item in ("Location line ends", "Interior face ends", "Exterior face ends"):
        combo.Items.Add(item)
    combo.SelectedIndex = 0
    combo.Location = Point(250, 99); combo.Size = Size(146, 22)
    box.Controls.Add(lab); box.Controls.Add(combo)

    c_select = CheckBox(); c_select.Text = "Select the failing elements in Revit afterwards"
    c_select.AutoSize = True; c_select.Checked = False
    c_select.Location = Point(16, 372)
    form.Controls.Add(c_select)
    c_highlight = CheckBox()
    c_highlight.Text = "Temporarily highlight wrong elements in the active view"
    c_highlight.AutoSize = True; c_highlight.Checked = False
    c_highlight.Location = Point(16, 398)
    form.Controls.Add(c_highlight)
    hint = Label(); hint.Text = "Shift-click the Check Dist button to remove the highlight."
    hint.AutoSize = True; hint.ForeColor = Color.DimGray
    hint.Location = Point(34, 420)
    form.Controls.Add(hint)

    ok = Button(); ok.Text = "Run"; ok.DialogResult = DialogResult.OK
    ok.Location = Point(250, 440); ok.Size = Size(80, 28)
    cancel = Button(); cancel.Text = "Cancel"; cancel.DialogResult = DialogResult.Cancel
    cancel.Location = Point(342, 440); cancel.Size = Size(80, 28)
    form.Controls.Add(ok); form.Controls.Add(cancel)
    form.AcceptButton = ok; form.CancelButton = cancel

    qol_ui.style_form(form)
    if form.ShowDialog() != DialogResult.OK:
        return None
    try:
        values = dict((k, float(t.Text.replace(",", "."))) for k, t in fields.items())
    except ValueError:
        alert("Settings must be numbers.")
        return None
    return {
        "scope": [k for k, r in radios.items() if r.Checked][0],
        "dims": checks["dims"].Checked, "walls": checks["walls"].Checked,
        "open": checks["open"].Checked, "curtain": checks["curtain"].Checked,
        "end_mode": ("loc", "int", "ext")[combo.SelectedIndex],
        "tol": max(abs(values["tol"]), MIN_TOL_MM), "max_gap": values["max_gap"],
        "overlap": values["overlap"], "select": c_select.Checked,
        "highlight": c_highlight.Checked,
    }


def collect(cls, scope):
    if scope == "selection":
        found = []
        for eid in uidoc.Selection.GetElementIds():
            element = doc.GetElement(eid)
            if isinstance(element, cls):
                found.append(element)
        return found
    if scope == "view":
        collector = FilteredElementCollector(doc, doc.ActiveView.Id)
    else:
        collector = FilteredElementCollector(doc)
    return list(collector.OfClass(cls).WhereElementIsNotElementType())


def collect_openings(scope):
    ids = [ElementId(BuiltInCategory.OST_Doors), ElementId(BuiltInCategory.OST_Windows)]
    if scope == "selection":
        found = []
        for eid in uidoc.Selection.GetElementIds():
            e = doc.GetElement(eid)
            if isinstance(e, FamilyInstance) and e.Category is not None \
                    and e.Category.Id in ids:
                found.append(e)
        return found
    found = []
    for bic in (BuiltInCategory.OST_Doors, BuiltInCategory.OST_Windows):
        if scope == "view":
            col = FilteredElementCollector(doc, doc.ActiveView.Id)
        else:
            col = FilteredElementCollector(doc)
        for e in col.OfCategory(bic).WhereElementIsNotElementType():
            if isinstance(e, FamilyInstance):
                found.append(e)
    return found


# ---------------------------------------------------------------------
# Dimensions
# ---------------------------------------------------------------------
def dimension_parts(dim):
    """[(value_ft, override_text, shown_text)] for the dimension or its segments."""
    parts = []
    try:
        segments = dim.NumberOfSegments
    except Exception:
        segments = 0
    if segments and segments > 0:
        for seg in dim.Segments:
            parts.append((seg.Value, seg.ValueOverride, seg.ValueString))
    else:
        parts.append((dim.Value, dim.ValueOverride, dim.ValueString))
    return parts


def check_dimensions(scope, tol_mm):
    bad, overridden, checked, errors = [], [], 0, 0
    for dim in collect(Dimension, scope):
        try:
            if dim.DimensionShape != DimensionShape.Linear:
                continue
            view = doc.GetElement(dim.OwnerViewId)
            view_name = view.Name if view is not None else "?"
            for value, override, shown in dimension_parts(dim):
                if value is None:
                    continue
                checked += 1
                mm = value * FT_TO_MM
                if not is_whole(mm, tol_mm):
                    bad.append((view_name, dim.Id, mm, shown, override))
                elif override:
                    overridden.append((view_name, dim.Id, mm, shown, override))
        except Exception:
            errors += 1
    return bad, overridden, checked, errors


# ---------------------------------------------------------------------
# Wall gaps
# ---------------------------------------------------------------------
_geometry_cache = {}


def wall_geometry(wall):
    """None for unusable walls, else dict(faces, box, ends, d).
    faces: tuples for gap_between. ends: {'loc'|'int'|'ext': (min, max)} along
    the wall direction d. Basic walls use their real side faces, curtain walls
    their centre plane +/- half the type width."""
    key = idv(wall.Id)
    if key in _geometry_cache:
        return _geometry_cache[key]
    result = None
    try:
        curve = wall.Location.Curve
        if isinstance(curve, Line):
            kind = wall.WallType.Kind
            if kind == WallKind.Basic:
                result = _basic_geometry(wall, curve)
            elif kind == WallKind.Curtain:
                result = _curtain_geometry(wall, curve)
    except Exception:
        result = None
    _geometry_cache[key] = result
    return result


def _basic_geometry(wall, curve):
    d = curve.Direction
    p0, p1 = curve.GetEndPoint(0), curve.GetEndPoint(1)
    ends = {"loc": tuple(sorted((d.X * p0.X + d.Y * p0.Y, d.X * p1.X + d.Y * p1.Y)))}
    faces, xs, ys = [], [], []
    for name, layer in (("ext", ShellLayerType.Exterior), ("int", ShellLayerType.Interior)):
        for ref in HostObjectUtils.GetSideFaces(wall, layer):
            face = wall.GetGeometryObjectFromReference(ref)
            if not isinstance(face, PlanarFace):
                return None
            n = face.FaceNormal
            if abs(n.Z) > 1e-3:
                continue
            tx, ty = -n.Y, n.X
            ts, zs, ds = [], [], []
            for loop in face.GetEdgesAsCurveLoops():
                for c in loop:
                    for p in c.Tessellate():
                        ts.append(tx * p.X + ty * p.Y)
                        ds.append(d.X * p.X + d.Y * p.Y)
                        zs.append(p.Z)
                        xs.append(p.X)
                        ys.append(p.Y)
            if not ts:
                continue
            o = face.Origin
            faces.append((n.X, n.Y, o.X, o.Y, min(ts), max(ts), min(zs), max(zs)))
            ends[name] = (min(ds), max(ds))
    if not faces:
        return None
    return {"faces": faces, "box": (min(xs), min(ys), max(xs), max(ys)), "ends": ends, "d": d}


def _curtain_geometry(wall, curve):
    d = curve.Direction
    p0, p1 = curve.GetEndPoint(0), curve.GetEndPoint(1)
    box = wall.get_BoundingBox(None)
    n0 = wall.Orientation
    half = max(wall.Width, 0.0) / 2.0
    faces = []
    for sign in (1, -1):
        nx, ny = n0.X * sign, n0.Y * sign
        tx, ty = -ny, nx
        ox, oy = p0.X + nx * half, p0.Y + ny * half
        ts = [tx * (p.X + nx * half) + ty * (p.Y + ny * half) for p in (p0, p1)]
        faces.append((nx, ny, ox, oy, min(ts), max(ts), box.Min.Z, box.Max.Z))
    loc = tuple(sorted((d.X * p0.X + d.Y * p0.Y, d.X * p1.X + d.Y * p1.Y)))
    return {"faces": faces,
            "box": (min(p0.X, p1.X), min(p0.Y, p1.Y), max(p0.X, p1.X), max(p0.Y, p1.Y)),
            "ends": {"loc": loc, "int": loc, "ext": loc}, "d": d}


def check_wall_gaps(scope, tol_mm, max_gap_mm, overlap_mm):
    walls, skipped = {}, 0
    for wall in collect(Wall, scope):
        try:
            kind = wall.WallType.Kind
        except Exception:
            continue
        if kind not in (WallKind.Basic, WallKind.Curtain):
            continue
        geo = wall_geometry(wall)
        if geo is None:
            skipped += 1
            continue
        walls[idv(wall.Id)] = (wall, geo["faces"], geo["box"])

    grow = max_gap_mm * MM
    boxes = dict((k, (b[0] - grow, b[1] - grow, b[2] + grow, b[3] + grow))
                 for k, (_, _, b) in walls.items())
    pairs = grid_pairs(boxes, max(20.0, grow * 2))
    max_ft, overlap_ft = max_gap_mm * MM, overlap_mm * MM

    bad, measured = [], 0
    for ka, kb in pairs:
        gaps = []
        for fa in walls[ka][1]:
            for fb in walls[kb][1]:
                d = gap_between(fa, fb, overlap_ft)
                if d is not None and d <= max_ft and d * FT_TO_MM > tol_mm:
                    gaps.append(d * FT_TO_MM)
        if not gaps:
            continue
        measured += 1
        mm = min(gaps)
        if not is_whole(mm, tol_mm):
            bad.append((mm, walls[ka][0], walls[kb][0]))
    bad.sort(key=lambda item: item[0])
    return bad, measured, len(walls), skipped


# ---------------------------------------------------------------------
# Doors and windows
# ---------------------------------------------------------------------
def _bips(*names):
    return [getattr(BuiltInParameter, n) for n in names if hasattr(BuiltInParameter, n)]


WIDTH = (_bips("DOOR_WIDTH", "WINDOW_WIDTH", "FAMILY_WIDTH_PARAM", "CASEWORK_WIDTH"), ("Width",))
HEIGHT = (_bips("DOOR_HEIGHT", "WINDOW_HEIGHT", "FAMILY_HEIGHT_PARAM", "CASEWORK_HEIGHT"), ("Height",))
SILL = (_bips("INSTANCE_SILL_HEIGHT_PARAM"), ())


def read_length(inst, spec):
    """Length parameter in feet from the instance or its type, else None."""
    bips, names = spec
    owners = [inst]
    try:
        owners.append(inst.Symbol)
    except Exception:
        pass
    for owner in owners:
        for bip in bips:
            p = owner.get_Parameter(bip)
            if p is not None and p.HasValue and p.StorageType == StorageType.Double:
                return p.AsDouble()
    for owner in owners:
        for name in names:
            p = owner.LookupParameter(name)
            if p is not None and p.HasValue and p.StorageType == StorageType.Double:
                return p.AsDouble()
    return None


def opening_name(inst):
    try:
        return "{}: {}".format(inst.Symbol.FamilyName, inst.Name)
    except Exception:
        return "opening"


def check_openings(scope, tol_mm, end_mode):
    findings = {}        # id value -> (instance, [(label, mm)])
    pairs = []           # (mm, instance a, instance b, host wall)
    hosts = {}           # host id -> [(t, width, instance, host)]
    checked = 0

    def add(inst, label, feet):
        mm = feet * FT_TO_MM
        if not is_whole(mm, tol_mm):
            findings.setdefault(idv(inst.Id), (inst, []))[1].append((label, mm))

    for inst in collect_openings(scope):
        checked += 1
        try:
            for label, spec in (("Width", WIDTH), ("Height", HEIGHT), ("Sill height", SILL)):
                value = read_length(inst, spec)
                if value is not None:
                    add(inst, label, value)
            host = inst.Host
            if not isinstance(host, Wall) or not isinstance(inst.Location, LocationPoint):
                continue
            geo = wall_geometry(host)
            width = read_length(inst, WIDTH)
            if geo is None or width is None:
                continue
            d, point = geo["d"], inst.Location.Point
            t = d.X * point.X + d.Y * point.Y
            start, end = geo["ends"].get(end_mode, geo["ends"]["loc"])
            add(inst, "Distance to wall start", t - width / 2 - start)
            add(inst, "Distance to wall end", end - (t + width / 2))
            hosts.setdefault(idv(host.Id), []).append((t, width, inst, host))
        except Exception:
            continue

    for items in hosts.values():
        items.sort(key=lambda item: item[0])
        for (ta, wa, ia, host), (tb, wb, ib, _) in zip(items, items[1:]):
            gap = (tb - wb / 2) - (ta + wa / 2)
            if gap * FT_TO_MM > tol_mm and not is_whole(gap * FT_TO_MM, tol_mm):
                pairs.append((gap * FT_TO_MM, ia, ib, host))
    pairs.sort(key=lambda item: item[0])
    return findings, pairs, checked


# ---------------------------------------------------------------------
# Curtain wall grids
# ---------------------------------------------------------------------
def check_curtain_walls(scope, tol_mm):
    findings, checked = [], 0
    for wall in collect(Wall, scope):
        try:
            if wall.WallType.Kind != WallKind.Curtain:
                continue
            curve = wall.Location.Curve
            if not isinstance(curve, Line):
                continue
            checked += 1
            bad = []
            d = curve.Direction
            p0, p1 = curve.GetEndPoint(0), curve.GetEndPoint(1)
            t0, t1 = d.X * p0.X + d.Y * p0.Y, d.X * p1.X + d.Y * p1.Y
            if not is_whole(curve.Length * FT_TO_MM, tol_mm):
                bad.append(("Length", curve.Length * FT_TO_MM))
            height = wall.get_Parameter(BuiltInParameter.WALL_USER_HEIGHT_PARAM)
            if height is not None and height.HasValue and height.AsDouble() > 0 \
                    and not is_whole(height.AsDouble() * FT_TO_MM, tol_mm):
                bad.append(("Height", height.AsDouble() * FT_TO_MM))
            grid = wall.CurtainGrid
            vertical, horizontal = [], []
            if grid is not None:
                for ids in (grid.GetUGridLineIds(), grid.GetVGridLineIds()):
                    for gid in ids:
                        c = doc.GetElement(gid).FullCurve
                        a, b = c.GetEndPoint(0), c.GetEndPoint(1)
                        mid = (a + b) / 2.0
                        if abs(b.Z - a.Z) > 0.7 * c.Length:
                            vertical.append(d.X * mid.X + d.Y * mid.Y)
                        else:
                            horizontal.append(mid.Z)
            for label, values, lo, hi in (("Vertical grid spacing", vertical, t0, t1),
                                          ("Horizontal grid spacing", horizontal, None, None)):
                for gap in spacings(values, lo, hi):
                    if not is_whole(gap * FT_TO_MM, tol_mm):
                        bad.append((label, gap * FT_TO_MM))
            if bad:
                findings.append((wall, bad))
        except Exception:
            continue
    return findings, checked


# ---------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------
def link(element_id, text=None):
    text = text or str(idv(element_id))
    if output is not None:
        try:
            return output.linkify(element_id, text)
        except Exception:
            pass
    return text


def level_name(wall):
    try:
        return doc.GetElement(wall.LevelId).Name
    except Exception:
        return "-"


def show_report(title, lines):
    if output is not None:
        try:
            output.set_title(title)
            for line in lines:
                output.print_md(line)
            return
        except Exception:
            pass
    import os
    import tempfile
    path = os.path.join(tempfile.gettempdir(), "Whole_Number_Report.txt")
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        os.startfile(path)
    except Exception as ex:
        alert("Could not show the report: {}".format(ex))


def main():
    opts = ask_options()
    if opts is None:
        return
    if not (opts["dims"] or opts["walls"] or opts["open"] or opts["curtain"]):
        alert("Tick at least one check.")
        return

    tol = opts["tol"]
    lines, failing = [], []
    total_bad = 0

    if opts["dims"]:
        bad, overridden, checked, errors = check_dimensions(opts["scope"], tol)
        total_bad += len(bad)
        lines.append("## Dimensions")
        lines.append("**Checked values:** {}  |  **Not whole:** {}  |  **Text overridden (value hidden):** {}".format(
            checked, len(bad), len(overridden)))
        if errors:
            lines.append("{} dimension(s) could not be read.".format(errors))
        bad.sort(key=lambda r: (r[0], r[2]))
        for view_name, eid, mm, shown, override in bad[:MAX_LISTED]:
            lines.append("- **{}** | id {} | real **{:.3f} mm** | displayed: {}{}".format(
                view_name, link(eid), mm, shown,
                " | text override: '{}'".format(override) if override else ""))
        if len(bad) > MAX_LISTED:
            lines.append("- ... {} more".format(len(bad) - MAX_LISTED))
        if overridden:
            lines.append("### Whole value, but typed over (check the text is right)")
            for view_name, eid, mm, shown, override in overridden[:MAX_LISTED]:
                lines.append("- **{}** | id {} | real {:.3f} mm | text: '{}'".format(
                    view_name, link(eid), mm, override))
        failing.extend(r[1] for r in bad)

    if opts["walls"]:
        bad, measured, n_walls, skipped = check_wall_gaps(
            opts["scope"], tol, opts["max_gap"], opts["overlap"])
        total_bad += len(bad)
        lines.append("## Wall gaps")
        lines.append("**Straight walls analysed:** {}  |  **Facing wall pairs measured:** {}  |  **Not whole:** {}".format(
            n_walls, measured, len(bad)))
        if skipped:
            lines.append("{} wall(s) skipped (curved, stacked/curtain, or no readable faces).".format(skipped))
        for mm, wa, wb in bad[:MAX_LISTED]:
            lines.append("- **{:.3f} mm** | walls {} and {} | level {}".format(
                mm, link(wa.Id), link(wb.Id), level_name(wa)))
        if len(bad) > MAX_LISTED:
            lines.append("- ... {} more".format(len(bad) - MAX_LISTED))
        for _, wa, wb in bad:
            failing.extend([wa.Id, wb.Id])

    if opts["open"]:
        findings, pairs, checked = check_openings(opts["scope"], tol, opts["end_mode"])
        total_bad += len(findings) + len(pairs)
        lines.append("## Doors and windows")
        lines.append("**Openings checked:** {}  |  **With non-whole values:** {}  |  **Non-whole gaps between openings:** {}".format(
            checked, len(findings), len(pairs)))
        lines.append("Wall ends measured at: {}".format(
            {"loc": "location line", "int": "interior face", "ext": "exterior face"}[opts["end_mode"]]))
        rows = sorted(findings.values(), key=lambda item: opening_name(item[0]))
        for inst, items in rows[:MAX_LISTED]:
            lines.append("- id {} | {} | {}".format(
                link(inst.Id), opening_name(inst),
                "; ".join("{} **{:.3f} mm**".format(lab, mm) for lab, mm in items)))
        if len(rows) > MAX_LISTED:
            lines.append("- ... {} more".format(len(rows) - MAX_LISTED))
        for mm, ia, ib, host in pairs[:MAX_LISTED]:
            lines.append("- gap **{:.3f} mm** between {} and {} in wall {}".format(
                mm, link(ia.Id), link(ib.Id), link(host.Id)))
        failing.extend(inst.Id for inst, _ in rows)
        for _, ia, ib, _ in pairs:
            failing.extend([ia.Id, ib.Id])

    if opts["curtain"]:
        findings, checked = check_curtain_walls(opts["scope"], tol)
        total_bad += len(findings)
        lines.append("## Curtain wall grids")
        lines.append("**Curtain walls checked:** {}  |  **With non-whole values:** {}".format(
            checked, len(findings)))
        for wall, items in findings[:MAX_LISTED]:
            lines.append("- wall {} | level {} | {}".format(
                link(wall.Id), level_name(wall),
                "; ".join("{} **{:.3f} mm**".format(lab, mm) for lab, mm in items)))
        failing.extend(w.Id for w, _ in findings)

    head = ("# ❌ {} non-whole distance(s) found" if total_bad else
            "# ✅ All checked distances are whole mm").format(total_bad)
    if opts["highlight"]:
        try:
            if failing:
                count = qol_highlight.apply(doc, doc.ActiveView, failing)
                lines.append("---")
                lines.append("**Highlighted {} element(s) orange** in view '{}' (elements not shown in "
                             "this view cannot be seen). Shift-click Check Dist to remove.".format(
                                 count, doc.ActiveView.Name))
            else:
                qol_highlight.clear(doc, doc.ActiveView)
        except Exception as ex:
            lines.append("**Highlight not applied:** {}".format(ex))

    lines.insert(0, head)
    lines.insert(1, "**Scope:** {}  |  **Tolerance:** {} mm".format(opts["scope"], tol))
    show_report(APP_TITLE, lines)

    if opts["select"] and failing:
        try:
            ids = List[ElementId]()
            seen = set()
            for eid in failing:
                if idv(eid) not in seen:
                    seen.add(idv(eid))
                    ids.Add(eid)
            uidoc.Selection.SetElementIds(ids)
        except Exception:
            pass


main()
