#! python3
# -*- coding: utf-8 -*-
"""Stair Head Clearance

Draws head-clearance detail lines (and dimensions) above stair runs and
landings in the ACTIVE SECTION VIEW. Lines that have something inside the
clearance zone are drawn with the FAIL line style.

Stairs: pre-select them in Revit, or you will be asked to pick them.

Results are displayed in the pyRevit output window with clickable stair and
obstruction IDs.
"""

__title__ = "Stair Head\nClearance"
__author__ = ""

import os
import sys
import uuid

# Shared Graphite appearance for the pyRevit report window.
_qol_root = os.path.dirname(os.path.abspath(__file__))
while (not os.path.isdir(os.path.join(_qol_root, "lib"))
       and os.path.dirname(_qol_root) != _qol_root):
    _qol_root = os.path.dirname(_qol_root)
sys.path.insert(0, os.path.join(_qol_root, "lib"))
import qol_ui

import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    BoundingBoxIntersectsFilter, Color, ElementMulticategoryFilter,
    FilteredElementCollector, Outline, RevitLinkInstance,
    SolidCurveIntersectionOptions,
    LinePattern, LinePatternElement, LinePatternSegment, LinePatternSegmentType,
    BooleanOperationsType, BooleanOperationsUtils, BuiltInCategory, BuiltInParameter,
    Category, CurveLoop, ElementId,
    GeometryCreationUtilities, GeometryInstance, GraphicsStyleType, Line, Options,
    PlanarFace, Plane,
    ReferenceArray, Solid, SolidUtils, Transaction, Transform, ViewDetailLevel,
    ViewSection, XYZ)
from Autodesk.Revit.DB.Architecture import (
    MultistoryStairs, Stairs, StairsLanding, StairsRun)
from pyrevit import script
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException


# ============================================================
# SETTINGS (replace the Dynamo input nodes)
# ============================================================
DEFAULT_RUN_CLEARANCE_MM = 2100
DEFAULT_LANDING_CLEARANCE_MM = 2200
OK_STYLE_NAME = "Headroom OK"        # blue, dashed (created if missing)
FAIL_STYLE_NAME = "Headroom FAIL"    # red, weight 10 (created if missing)

MM = 1.0 / 304.8  # millimetres to Revit internal feet

uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document
view = doc.ActiveView
output = script.get_output()
output = qol_ui.style_output(output)


# ---------- 2D helpers (u = along the view, v = elevation) ----------
def upper_hull(points):
    pts = sorted(set((round(u, 6), round(v, 6)) for u, v in points))
    hull = []
    for p in pts:
        while len(hull) >= 2:
            a, b = hull[-2], hull[-1]
            cross = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
            if cross >= 0:
                hull.pop()
            else:
                break
        hull.append(p)
    return hull


def simplify(chain, tol):
    """Merge segments that are collinear within tol."""
    chain = list(chain)
    i = 1
    while i < len(chain) - 1:
        a, b, c = chain[i - 1], chain[i], chain[i + 1]
        du, dv = c[0] - a[0], c[1] - a[1]
        length = (du * du + dv * dv) ** 0.5
        dist = abs(du * (b[1] - a[1]) - dv * (b[0] - a[0])) / length if length else 0
        if dist < tol:
            del chain[i]
            i = max(i - 1, 1)
        else:
            i += 1
    return chain


def pitch_segments(points):
    """Sloped parts of the upper hull = the line through the nosings."""
    chain = simplify(upper_hull(points), 3 * MM)
    result = []
    for a, b in zip(chain, chain[1:]):
        du, dv = b[0] - a[0], b[1] - a[1]
        long_enough = (du * du + dv * dv) ** 0.5 > 150 * MM
        # between about 15 and 60 degrees
        if long_enough and du > 0 and 0.27 <= abs(dv) / du <= 1.73:
            result.append((a, b))
    if result:  # drop stray slopes running against the main flight
        main = max(result, key=lambda s: s[1][0] - s[0][0])
        rising = main[1][1] > main[0][1]
        result = [s for s in result if (s[1][1] > s[0][1]) == rising]
        # one straight line at the main pitch, so odd run ends do not kink it
        (u1, v1), (u2, v2) = main
        slope = (v2 - v1) / (u2 - u1)
        start = min(s[0][0] for s in result)
        end = max(s[1][0] for s in result)
        result = [((start, v1 + slope * (start - u1)), (end, v1 + slope * (end - u1)))]
    return result


def top_segment(points):
    top = max(v for _, v in points)
    us = [u for u, v in points if top - v < 5 * MM]
    return ((min(us), top), (max(us), top))


def join_lines(runs, landings, reach, rise):
    """Trim/extend each run line and the landing line next to it to a corner.
    Lines are [[u, v], [u, v]] ordered left to right and are edited in place.
    reach = max horizontal move, rise = max vertical gap between the ends."""
    options = []
    for i, run in enumerate(runs):
        (u1, v1), (u2, v2) = run
        if u2 - u1 <= 0 or abs(v2 - v1) / (u2 - u1) < 0.1:
            continue
        slope = (v2 - v1) / (u2 - u1)
        for j, landing in enumerate(landings):
            level = landing[0][1]
            u = u1 + (level - v1) / slope  # where the two lines cross
            for r in (0, 1):      # run end: 0 left, 1 right
                n = 1 - r         # landing end facing it
                move_run = abs(u - run[r][0])
                move_landing = abs(u - landing[n][0])
                keeps_length = (u > landing[0][0]) if n == 1 else (u < landing[1][0])
                if (abs(run[r][1] - level) <= rise and move_run <= reach
                        and move_landing <= reach and keeps_length):
                    options.append((move_run + move_landing, i, r, j, n, u, level))
    used_run, used_landing = set(), set()
    for _, i, r, j, n, u, level in sorted(options):
        if (i, r) in used_run or (j, n) in used_landing:
            continue
        used_run.add((i, r))
        used_landing.add((j, n))
        runs[i][r] = [u, level]
        landings[j][n] = [u, level]
    return len(used_run)


def nosing_positions(points, segment):
    """u of the cut points lying on the pitch line = the nosings."""
    (u1, v1), (u2, v2) = segment
    slope = (v2 - v1) / (u2 - u1)
    return [u for u, v in points if abs(v - (v1 + slope * (u - u1))) < 5 * MM]


# ---------- Revit geometry ----------
def solids_of(geometry):
    if geometry is None:
        return
    for g in geometry:
        if isinstance(g, Solid):
            if g.Faces.Size > 0 and g.Volume > 1e-6:
                yield g
        elif isinstance(g, GeometryInstance):
            for s in solids_of(g.GetInstanceGeometry()):
                yield s


def cut_faces(solid, plane):
    """Faces created where the section plane actually cuts the solid."""
    half = BooleanOperationsUtils.CutWithHalfSpace(solid, plane)
    if half is None:
        return
    for face in half.Faces:
        if (isinstance(face, PlanarFace)
                and abs(face.FaceNormal.DotProduct(plane.Normal)) > 0.999
                and abs(face.Origin.Subtract(plane.Origin).DotProduct(plane.Normal)) < 1e-4):
            yield face


def face_points(face):
    right, origin = view.RightDirection, view.Origin
    pts = []
    for loop in face.GetEdgesAsCurveLoops():
        for curve in loop:
            for p in curve.Tessellate():
                pts.append((p.Subtract(origin).DotProduct(right), p.Z))
    return pts


def top_face_points(solid):
    """(u, v) where the upward faces (tread and landing tops) cross the section.

    Read from the faces themselves, so a tread is still found when Revit cannot
    cut its solid and only the structure under it would be left.
    """
    right, origin = view.RightDirection, view.Origin
    normal = view.ViewDirection
    pts = []
    for face in solid.Faces:
        if not isinstance(face, PlanarFace) or face.FaceNormal.Z < 0.999:
            continue
        for loop in face.GetEdgesAsCurveLoops():
            for curve in loop:
                ends = list(curve.Tessellate())
                for p, q in zip(ends, ends[1:]):
                    dp = p.Subtract(origin).DotProduct(normal)
                    dq = q.Subtract(origin).DotProduct(normal)
                    if dp * dq > 0 or abs(dp - dq) < 1e-9:
                        continue
                    t = dp / (dp - dq)
                    u = (p.Subtract(origin).DotProduct(right) * (1 - t)
                         + q.Subtract(origin).DotProduct(right) * t)
                    pts.append((u, p.Z + (q.Z - p.Z) * t))
    return pts


def level_offsets(stair):
    """Vertical offsets of every copy of a grouped multistorey stair."""
    ms_id = stair.MultistoryStairsId
    if ms_id == ElementId.InvalidElementId:
        return [0.0]
    base_id = stair.get_Parameter(BuiltInParameter.STAIRS_BASE_LEVEL_PARAM).AsElementId()
    base = doc.GetElement(base_id).ProjectElevation
    levels = doc.GetElement(ms_id).GetStairsPlacementLevels(stair)
    offsets = [doc.GetElement(i).ProjectElevation - base for i in levels]
    return offsets or [0.0]


def get_level_name(stair):
    try:
        level = doc.GetElement(stair.LevelId)
        if level is not None:
            return level.Name
    except Exception:
        pass
    return "Unknown level"


def collect_parts(elements):
    """Return {id: (part, is_landing, offsets, owning_stair_id)}."""
    parts, skipped = {}, []

    def add(part, is_landing, stair):
        if part is None:
            return
        parts[part.Id.Value] = (part, is_landing, level_offsets(stair), stair.Id.Value)

    def add_stair(stair):
        for i in stair.GetStairsRuns():
            add(doc.GetElement(i), False, stair)
        for i in stair.GetStairsLandings():
            add(doc.GetElement(i), True, stair)

    for e in elements:
        if isinstance(e, MultistoryStairs):
            for i in e.GetAllStairsIds():
                add_stair(doc.GetElement(i))
        elif isinstance(e, Stairs):
            add_stair(e)
        elif isinstance(e, StairsRun):
            add(e, False, e.GetStairs())
        elif isinstance(e, StairsLanding):
            add(e, True, e.GetStairs())
        else:
            skipped.append("Not a component stair: id {}".format(e.Id.Value))
    return parts, skipped


def dash_pattern_id():
    """The project's 'Dash' line pattern, or one made for the headroom lines."""
    for name in ("Dash", "Headroom Dash"):
        found = LinePatternElement.GetLinePatternElementByName(doc, name)
        if found is not None:
            return found.Id
    segments = List[LinePatternSegment]()
    segments.Add(LinePatternSegment(LinePatternSegmentType.Dash, 3 * MM))
    segments.Add(LinePatternSegment(LinePatternSegmentType.Space, 1.5 * MM))
    pattern = LinePattern("Headroom Dash")
    pattern.SetSegments(segments)
    return LinePatternElement.Create(doc, pattern).Id


def get_or_create_style(name, default_name, rgb, messages, dashed=False, weight=None):
    """Existing line style with this name, or a new one. Needs a transaction.
    Pattern and weight go on new styles and on the script's own default styles."""
    categories = doc.Settings.Categories
    lines = categories.get_Item(BuiltInCategory.OST_Lines)
    category = next((s for s in lines.SubCategories if s.Name == name), None)
    is_new = category is None
    if is_new:
        category = categories.NewSubcategory(lines, name)
        category.LineColor = Color(*rgb)
        messages.append("Line style '{}' created.".format(name))
    if is_new or name == default_name:
        if dashed:
            category.SetLinePatternId(dash_pattern_id(), GraphicsStyleType.Projection)
        if weight is not None:
            category.SetLineWeight(weight, GraphicsStyleType.Projection)
        doc.Regenerate()
    return category.GetGraphicsStyle(GraphicsStyleType.Projection)


def invisible_style():
    """The <Invisible lines> style, or None if it cannot be found."""
    wanted = ElementId(BuiltInCategory.OST_InvisibleLines)
    category = Category.GetCategory(doc, wanted)
    if category is None:
        lines = doc.Settings.Categories.get_Item(BuiltInCategory.OST_Lines)
        category = next((s for s in lines.SubCategories if s.Id == wanted), None)
    if category is None:
        return None
    return category.GetGraphicsStyle(GraphicsStyleType.Projection)


def inside_crop(a, b):
    """Clip a segment to the left/right crop edges. None if fully outside."""
    if not view.CropBoxActive:
        return a, b
    box = view.CropBox
    centre = box.Transform.Origin.Subtract(view.Origin).DotProduct(view.RightDirection)
    lo, hi = centre + box.Min.X, centre + box.Max.X
    (u1, v1), (u2, v2) = sorted([a, b])
    start, end = max(u1, lo), min(u2, hi)
    if end - start <= 0:
        return None

    def at(u):
        return (u, v1 + (v2 - v1) * (u - u1) / (u2 - u1))

    return at(start), at(end)


# ---------- head clearance check ----------
OBSTACLES = [
    "OST_Floors", "OST_Roofs", "OST_Ceilings", "OST_Walls", "OST_StructuralFraming",
    "OST_StructuralColumns", "OST_Columns", "OST_StructuralFoundation",
    "OST_GenericModel", "OST_StairsRuns", "OST_StairsLandings", "OST_StairsSupports",
    "OST_DuctCurves", "OST_DuctFitting", "OST_DuctAccessory", "OST_DuctTerminal",
    "OST_PipeCurves", "OST_PipeFitting", "OST_CableTray", "OST_CableTrayFitting",
    "OST_Conduit", "OST_MechanicalEquipment", "OST_LightingFixtures"]


def nearby_solids(corners, options):
    """Solids of host and linked elements visible in the view around the corners."""
    categories = List[BuiltInCategory]()
    for name in OBSTACLES:
        categories.Add(getattr(BuiltInCategory, name))
    sources = [(None, Transform.Identity)]
    for link in FilteredElementCollector(doc, view.Id).OfClass(RevitLinkInstance):
        if link.GetLinkDocument() is not None:
            sources.append((link, link.GetTotalTransform()))
    pad = 10 * MM
    for link, transform in sources:
        local = [transform.Inverse.OfPoint(p) for p in corners]
        low = XYZ(*[min(getattr(p, k) for p in local) - pad for k in "XYZ"])
        high = XYZ(*[max(getattr(p, k) for p in local) + pad for k in "XYZ"])
        if link is None:
            collector = FilteredElementCollector(doc, view.Id)
        else:
            collector = FilteredElementCollector(doc, view.Id, link.Id)
        collector = (collector.WherePasses(ElementMulticategoryFilter(categories))
                     .WherePasses(BoundingBoxIntersectsFilter(Outline(low, high))))
        for element in collector:
            for solid in solids_of(element.get_Geometry(options)):
                if link is not None:
                    solid = SolidUtils.CreateTransformed(solid, transform)
                yield element.Id.Value, solid


def probe_lines(a, b, gap):
    """Copies of the headroom line, from just below it down to 300 mm above
    the stair, so anything inside the clearance zone is found."""
    (u1, v1), (u2, v2) = a, b
    length = ((u2 - u1) ** 2 + (v2 - v1) ** 2) ** 0.5
    if length <= 60 * MM:
        return []
    du, dv = (u2 - u1) / length * 20 * MM, (v2 - v1) / length * 20 * MM
    lines, drop = [], 5 * MM  # ends pulled in so touching walls are ignored
    while drop <= gap - 300 * MM:
        lines.append(((u1 + du, v1 + dv - drop), (u2 - du, v2 - dv - drop)))
        drop += 50 * MM
    return lines


# ---------- stair selection (replaces the Dynamo selection node) ----------
class StairCategoryFilter(ISelectionFilter):
    __namespace__ = "PyRevitStairCategoryFilter_" + uuid.uuid4().hex

    def AllowElement(self, element):
        try:
            return (element.Category is not None and
                    element.Category.Id == ElementId(BuiltInCategory.OST_Stairs))
        except Exception:
            return False

    def AllowReference(self, reference, position):
        return False


def get_stairs():
    stairs = []
    for eid in uidoc.Selection.GetElementIds():
        el = doc.GetElement(eid)
        if el is not None and el.Category is not None and \
                el.Category.Id == ElementId(BuiltInCategory.OST_Stairs):
            stairs.append(el)
    if stairs:
        return stairs
    try:
        refs = uidoc.Selection.PickObjects(
            ObjectType.Element, StairCategoryFilter(),
            "Select stairs for head clearance check. Press Finish when done.")
    except OperationCanceledException:
        return []
    return [doc.GetElement(r.ElementId) for r in refs]


def main():
    if not isinstance(view, ViewSection):
        return [], [], ["Open a section view and make it active, then run again."], {}, []

    elements = get_stairs()
    if not elements:
        return [], [], ["No stairs selected."], {}, []

    run_gap = DEFAULT_RUN_CLEARANCE_MM * MM
    landing_gap = DEFAULT_LANDING_CLEARANCE_MM * MM

    parts, messages = collect_parts(elements)

    # One report record per actual component-based stair. A selected
    # MultistoryStairs element is expanded into its individual stair instances.
    stair_records = {}

    def register_stair(stair):
        if stair is None:
            return
        sid = stair.Id.Value
        if sid not in stair_records:
            stair_records[sid] = {
                "id": sid,
                # Keep the actual Revit ElementId, exactly as Stair Check does,
                # so pyRevit can create a clickable/selectable output link.
                "element_id": stair.Id,
                "level": get_level_name(stair),
                "parts": set(),
                "cut_parts": set(),
                "segments": [],
                "notes": [],
                "dimensions_expected": 0,
                "dimensions_created": 0
            }

    for element in elements:
        if isinstance(element, MultistoryStairs):
            for stair_id in element.GetAllStairsIds():
                register_stair(doc.GetElement(stair_id))
        elif isinstance(element, Stairs):
            register_stair(element)
        elif isinstance(element, StairsRun) or isinstance(element, StairsLanding):
            register_stair(element.GetStairs())

    for part_id, (part, is_landing, offsets, owner_stair_id) in parts.items():
        owner_stair_id = int(owner_stair_id)
        if owner_stair_id not in stair_records:
            register_stair(doc.GetElement(ElementId(owner_stair_id)))
        if owner_stair_id in stair_records:
            stair_records[owner_stair_id]["parts"].add(int(part_id))

    options = Options()
    options.DetailLevel = ViewDetailLevel.Fine
    origin, right = view.Origin, view.RightDirection
    normal = view.ViewDirection

    stair_solids = []  # includes upper copies of multistorey stairs
    runs, landings = [], []  # [[u, v], [u, v]] already raised by the clearance
    run_nosings, landing_gaps = [], []  # kept in the same order as above
    run_sources, landing_sources = [], []

    for part_id, (part, is_landing, offsets, owner_stair_id) in parts.items():
        owner_stair_id = int(owner_stair_id)
        solids = list(solids_of(part.get_Geometry(options)))
        if not solids:
            messages.append("No solid geometry for id {}".format(part_id))
            if owner_stair_id in stair_records:
                stair_records[owner_stair_id]["notes"].append(
                    "No solid geometry for component {}".format(part_id))
            continue

        part_was_cut = False
        for dz in offsets:
            pts = []  # all solids of the part together (structure + finish)
            for solid in solids:
                try:
                    solid_to_check = solid
                    if abs(dz) > 1e-9:
                        solid_to_check = SolidUtils.CreateTransformed(
                            solid, Transform.CreateTranslation(XYZ(0, 0, dz)))
                    stair_solids.append((int(part_id), solid_to_check))
                    pts.extend(top_face_points(solid_to_check))
                    plane = Plane.CreateByNormalAndOrigin(normal, origin)
                    for face in cut_faces(solid_to_check, plane):
                        pts.extend(face_points(face))
                except Exception as ex:
                    messages.append("Could not cut id {}: {}".format(part_id, ex))
                    if owner_stair_id in stair_records:
                        stair_records[owner_stair_id]["notes"].append(
                            "Could not process component {}: {}".format(part_id, ex))
            if not pts:  # part is not cut by this section at this level offset
                continue

            part_was_cut = True
            if owner_stair_id in stair_records:
                stair_records[owner_stair_id]["cut_parts"].add(int(part_id))

            if is_landing:
                found, gap = [top_segment(pts)], landing_gap
            else:
                found, gap = pitch_segments(pts), run_gap
                if not found:  # section across the flight
                    found = [top_segment(pts)]
                    messages.append(
                        "Run {}: no slope in this cut, flat line drawn.".format(part_id))

            flat = all(abs(a[1] - b[1]) < 1e-6 for a, b in found)
            for a, b in found:
                line = [[a[0], a[1] + gap], [b[0], b[1] + gap]]
                source_info = {
                    "stair_id": owner_stair_id,
                    "part_id": int(part_id),
                    "component": "Landing" if is_landing else "Run",
                    "clearance_mm": DEFAULT_LANDING_CLEARANCE_MM if is_landing
                                    else DEFAULT_RUN_CLEARANCE_MM
                }
                if flat:
                    landings.append(line)
                    landing_gaps.append(gap)
                    landing_sources.append(source_info)
                else:
                    runs.append(line)
                    run_nosings.append(nosing_positions(pts, (a, b)))
                    run_sources.append(source_info)

        if not part_was_cut and owner_stair_id in stair_records:
            stair_records[owner_stair_id]["notes"].append(
                "Component {} is not cut by the active section.".format(part_id))

    def to_xyz(p):
        return XYZ(origin.X + right.X * p[0], origin.Y + right.Y * p[0], p[1])

    corners = join_lines(runs, landings, 600 * MM, 400 * MM)
    messages.append("{} corner(s) joined.".format(corners))
    invisible = invisible_style()
    if invisible is None:
        messages.append("<Invisible lines> not found, marker lines stay visible.")
    tolerance = doc.Application.ShortCurveTolerance
    created, dimensions, done = [], [], set()

    def draw(a, b, line_style):
        detail = doc.Create.NewDetailCurve(view, Line.CreateBound(to_xyz(a), to_xyz(b)))
        if line_style is not None:
            detail.LineStyle = line_style
        return detail

    def unique(clipped):
        key = tuple(tuple(round(c, 4) for c in pt) for pt in clipped)
        if key in done or to_xyz(clipped[0]).DistanceTo(to_xyz(clipped[1])) <= tolerance:
            return False
        done.add(key)
        return True

    wanted = []  # (top reference, end, u, top v, clearance)
    failed = []  # detail lines with something inside the clearance zone
    blockers = set()
    segment_results = []

    # Collect visible obstacle solids once over the combined clearance zones
    # instead of re-running the collectors for every segment.
    obstacle_corners = []
    for line, gap in zip(landings, landing_gaps):
        obstacle_corners.extend(to_xyz((u, v - drop))
                                for u, v in line for drop in (0, gap))
    for line in runs:
        obstacle_corners.extend(to_xyz((u, v - drop))
                                for u, v in line for drop in (0, run_gap))
    if obstacle_corners:
        obstacle_solids = stair_solids + list(nearby_solids(obstacle_corners, options))
    else:
        obstacle_solids = list(stair_solids)

    def zone_prism(a, b, gap):
        """Closed solid covering the whole clearance zone, not sampled lines."""
        length = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
        if length <= 60 * MM:
            return None
        inset = 20 * MM
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        low_drop = 5 * MM
        high_drop = gap - 300 * MM
        if high_drop <= low_drop:
            return None
        start = (a[0] + ux * inset, a[1] + uy * inset)
        end = (b[0] - ux * inset, b[1] - uy * inset)
        corners = [
            (start[0], start[1] - low_drop),
            (end[0], end[1] - low_drop),
            (end[0], end[1] - high_drop),
            (start[0], start[1] - high_drop),
        ]
        depth = 50 * MM
        shift = view.ViewDirection.Multiply(-depth / 2.0)
        points = [to_xyz(p).Add(shift) for p in corners]
        loop = CurveLoop()
        for index in range(len(points)):
            p, q = points[index], points[(index + 1) % len(points)]
            if p.DistanceTo(q) > 1e-6:
                loop.Append(Line.CreateBound(p, q))
        if loop.NumberOfCurves() < 3:
            return None
        loops = List[CurveLoop]()
        loops.Add(loop)
        return GeometryCreationUtilities.CreateExtrusionGeometry(
            loops, view.ViewDirection, depth)

    def check(detail, a, b, gap):
        try:
            probes = [Line.CreateBound(to_xyz(p), to_xyz(q))
                      for p, q in probe_lines(a, b, gap)]
            if not probes:
                return [], "No probe lines generated for this segment."
            zone = None
            try:
                zone = zone_prism(a, b, gap)
            except Exception:
                zone = None
            hits = set()
            candidates = obstacle_solids
            for element_id, solid in candidates:
                if zone is not None:
                    try:
                        overlap = BooleanOperationsUtils.ExecuteBooleanOperation(
                            zone, solid, BooleanOperationsType.Intersect)
                        if overlap is not None and overlap.Volume > 1e-9:
                            hits.add(int(element_id))
                        continue
                    except Exception:
                        pass                    # fall back to probe lines below
                for probe in probes:
                    result = solid.IntersectWithCurve(probe, SolidCurveIntersectionOptions())
                    if result.SegmentCount > 0:
                        hits.add(int(element_id))
                        break
            if hits:
                detail.LineStyle = fail_style
                failed.append(detail)
                blockers.update(hits)
            return sorted(hits), None
        except Exception as ex:
            error_text = str(ex)
            messages.append("Clearance check failed: {}".format(error_text))
            return [], error_text

    def add_segment_result(source_info, segment_label, detail, a, b, gap):
        hits, check_error = check(detail, a, b, gap)
        result = {
            "stair_id": source_info["stair_id"],
            "part_id": source_info["part_id"],
            "component": source_info["component"],
            "segment": segment_label,
            "clearance_mm": source_info["clearance_mm"],
            "blockers": hits,
            "error": check_error,
            "detail_id": detail.Id.Value
        }
        if check_error:
            result["status"] = "ERROR"
        elif hits:
            result["status"] = "FAIL"
        else:
            result["status"] = "PASS"
        segment_results.append(result)
        if source_info["stair_id"] in stair_records:
            stair_records[source_info["stair_id"]]["segments"].append(result)

    t = Transaction(doc, "Stair head clearance")
    t.Start()
    try:
        style = get_or_create_style(
            OK_STYLE_NAME, "Headroom OK", (0, 0, 255), messages, dashed=True)
        fail_style = get_or_create_style(
            FAIL_STYLE_NAME, "Headroom FAIL", (255, 0, 0), messages, weight=10)

        # Landings: one detail line and one dimension at the middle.
        for line, gap, source_info in zip(landings, landing_gaps, landing_sources):
            clipped = inside_crop(tuple(line[0]), tuple(line[1]))
            if clipped is None or not unique(clipped):
                continue
            (u1, v), (u2, _) = clipped
            detail = draw(clipped[0], clipped[1], style)
            created.append(detail)
            wanted.append((detail, None, (u1 + u2) / 2, v, gap, source_info["stair_id"]))
            stair_records[source_info["stair_id"]]["dimensions_expected"] += 1
            add_segment_result(source_info, "Landing", detail, clipped[0], clipped[1], gap)

        # Runs: split at the nosing nearest the middle, dimension at the split.
        for line, nosings, source_info in zip(runs, run_nosings, run_sources):
            clipped = inside_crop(tuple(line[0]), tuple(line[1]))
            if clipped is None or not unique(clipped):
                continue
            (u1, v1), (u2, v2) = clipped
            middle = (u1 + u2) / 2
            inner = [u for u in nosings if u1 + 50 * MM < u < u2 - 50 * MM]
            u = min(inner, key=lambda n: abs(n - middle)) if inner else middle
            v = v1 + (v2 - v1) * (u - u1) / (u2 - u1)

            first = draw(clipped[0], (u, v), style)
            created.append(first)
            add_segment_result(source_info, "Run A", first, clipped[0], (u, v), run_gap)

            second = draw((u, v), clipped[1], style)
            created.append(second)
            add_segment_result(source_info, "Run B", second, (u, v), clipped[1], run_gap)

            wanted.append((first, 1, u, v, run_gap, source_info["stair_id"]))
            stair_records[source_info["stair_id"]]["dimensions_expected"] += 1

        doc.Regenerate()
        # Draw every hidden marker line first, regenerate once, then create
        # all dimensions (instead of regenerating once per dimension).
        markers = []
        for detail, end, u, v, gap, owner_stair_id in wanted:
            try:
                marker = draw((u - 50 * MM, v - gap), (u + 50 * MM, v - gap), invisible)
                markers.append((detail, end, u, v, gap, owner_stair_id, marker))
            except Exception as ex:
                messages.append("Dimension failed: {}".format(ex))
        if markers:
            doc.Regenerate()
        for detail, end, u, v, gap, owner_stair_id, marker in markers:
            try:
                refs = ReferenceArray()
                refs.Append(marker.GeometryCurve.Reference)
                curve = detail.GeometryCurve
                refs.Append(curve.Reference if end is None
                            else curve.GetEndPointReference(end))
                dim_line = Line.CreateBound(to_xyz((u, v - gap)), to_xyz((u, v)))
                dimension = doc.Create.NewDimension(view, dim_line, refs)
                dimensions.append(dimension)
                if owner_stair_id in stair_records:
                    stair_records[owner_stair_id]["dimensions_created"] += 1
            except Exception as ex:
                messages.append("Dimension failed: {}".format(ex))
        t.Commit()
    except Exception:
        t.RollBack()
        raise

    messages.insert(0, "{} clearance line(s) and {} dimension(s) created.".format(
        len(created), len(dimensions)))
    if failed:
        messages.insert(1, "{} clearance line segment(s) FAIL. Obstructing element IDs: {}".format(
            len(failed), ", ".join(str(i) for i in sorted(blockers))))
    elif any(segment["status"] == "ERROR" for segment in segment_results):
        messages.insert(1, "Some clearance segments could not be checked; see the report errors.")
    else:
        messages.insert(1, "No obstructions found in the generated clearance zones.")

    return created, dimensions, messages, stair_records, segment_results


# ============================================================
# REPORT (one PASS / FAIL row per stair, with dimensions created)
# ============================================================
created, dimensions, messages, stair_records, segment_results = main()


def stair_status(record):
    """PASS only if the stair was checked and every expected dimension exists."""
    segments = record.get("segments", [])
    expected_dimensions = record.get("dimensions_expected", 0)
    created_dimensions = record.get("dimensions_created", 0)

    checks_passed = bool(segments) and all(
        segment.get("status") == "PASS" for segment in segments
    )
    dimensions_complete = (
        expected_dimensions > 0 and created_dimensions == expected_dimensions
    )

    if checks_passed and dimensions_complete:
        return "✅ PASS"
    return "❌ FAIL"


if not stair_records:
    output.print_md("# ⚠️ STAIR HEAD CLEARANCE NOT RUN")
    for message in messages:
        output.print_md("- " + str(message))
else:
    total_stairs = len(stair_records)
    passed_stairs = [
        record for record in stair_records.values()
        if stair_status(record) == "✅ PASS"
    ]
    failed_stairs = [
        record for record in stair_records.values()
        if stair_status(record) == "❌ FAIL"
    ]
    failed_lines = [segment for segment in segment_results
                    if segment.get("status") == "FAIL"]
    check_errors = [segment for segment in segment_results
                    if segment.get("status") == "ERROR"]

    if failed_stairs:
        output.print_md(
            "# ❌ STAIR HEAD CLEARANCE FAILED\n\n"
            "**Some stairs have obstructions, incomplete dimensions, or could not be verified.**"
        )
    else:
        output.print_md(
            "# ✅ STAIR HEAD CLEARANCE PASSED\n\n"
            "**All selected stairs passed and all expected dimensions were created.**"
        )

    output.print_md(
        "**Active view:** {}  |  **Stairs selected:** {}  |  **Passed:** {}  |  **Failed / not verified:** {}".format(
            view.Name, total_stairs, len(passed_stairs), len(failed_stairs)
        )
    )
    output.print_md(
        "**Clearance lines:** {}  |  **Dimensions created:** {}  |  **Failed lines:** {}  |  **Check errors:** {}".format(
            len(created), len(dimensions), len(failed_lines), len(check_errors)
        )
    )

    output.print_md("## Inspection criteria")
    output.print_md(
        "- **Stair runs:** {} mm clear height\n"
        "- **Landings:** {} mm clear height\n"
        "- **Checked against:** host model and visible linked-model solids in the active section view".format(
            DEFAULT_RUN_CLEARANCE_MM, DEFAULT_LANDING_CLEARANCE_MM
        )
    )

    output.print_md(
        "## Stair results\n"
        "Every selected stair is listed below. Click a Stair ID to select it in Revit. "
        "PASS means all generated clearance checks passed and all expected dimensions were created. "
        "FAIL means an obstruction was found, a check could not be verified, or a dimension was not created."
    )

    # Print one Markdown row per selected stair instead of relying on
    # output.print_table. In the user's CPython/pyRevit output window the
    # summary rendered, but the HTML table was omitted entirely. This list
    # uses the same output.linkify approach as Stair Check, so each stair ID
    # remains clickable and selectable in Revit.
    output.print_md("**Result | Stair ID | Level | Dimensions created / expected**")
    output.print_md("---")

    report_row_count = 0
    for stair_id in sorted(stair_records):
        record = stair_records[stair_id]
        status = stair_status(record)
        dimensions_created = record.get("dimensions_created", 0)
        dimensions_expected = record.get("dimensions_expected", 0)
        element_id = record.get("element_id")
        try:
            clickable_id = output.linkify(element_id, str(stair_id))
        except Exception:
            clickable_id = str(stair_id)

        level_name = str(record.get("level", "Unknown level"))
        dimension_text = "{} / {}".format(dimensions_created, dimensions_expected)
        output.print_md(
            "{} | **Stair ID:** {} | **Level:** {} | **Dimensions:** {}".format(
                status, clickable_id, level_name, dimension_text
            )
        )
        report_row_count += 1

    if report_row_count == 0:
        output.print_md("**No stair rows were generated.** Check the selection and active view.")

    # Warnings such as "Could not cut id ..." must be visible to be fixed.
    output.print_md("## Notes")
    for message in messages:
        output.print_md("- " + str(message))
