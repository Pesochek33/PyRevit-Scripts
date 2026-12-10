# -*- coding: utf-8 -*-
"""
Apartment Area Boundary Generator - LINKED ROOMS v2
Revit 2025 / pyRevit / IronPython 2.7

SOURCE:
    Rooms in one selected Revit link instance.

OUTPUT:
    Area Boundary Lines and optionally one Area in the active HOST Area Plan.

WORKFLOW:
    1. Open the host Area Plan where the boundaries should be created.
    2. Run this command.
    3. Pick all Rooms belonging to ONE apartment in ONE linked model instance.
    4. The script offsets each selected Room boundary according to adjacent walls.
    5. It unions the room footprints in 2D and creates the resulting outer contour
       (plus any interior void loops) in the host Area Plan.

BOUNDARY RULES:
    - Any wall with a neighboring Room: wall overall centreline.
      This assigns half of the wall thickness to each side.
    - Wall with no neighboring Room: far/core-outer face measured from the Room
      finish boundary, capped at 250 mm.
    - Room Separation Lines / non-wall boundaries: existing position.
    - All selected Rooms are unioned. No Room parameters or Model Group names
      are read. Run once per apartment.

NOTES:
    - Linked model remains read-only. All output is created in the host model.
    - Existing Area Boundary Lines are never deleted or modified.
    - Uses WPF planar geometry union (PresentationCore/WindowsBase) to handle
      multiple Room loops and junctions. Curves are flattened to line segments
      at a small tolerance for the Boolean union.
"""

from pyrevit import revit, DB, forms, script
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

import clr
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")
from System.Windows import Point as WpfPoint
from System.Windows.Media import PathGeometry, PathFigure, PolyLineSegment
from System.Windows.Media import Geometry, GeometryCombineMode, FillRule, ToleranceType


# ============================================================
# SETTINGS
# ============================================================

MAX_EXTERIOR_CORE_OFFSET_MM = 250.0
GEOMETRY_TOLERANCE_MM = 2.0       # tolerance used by the planar union
MIN_OUTPUT_SEGMENT_MM = 1.0       # ignore tiny output fragments
MAX_MITER_MM = 1200.0             # maximum corner extension for line-line joins
CREATE_AREA = True
WARN_IF_VIEW_NOT_EMPTY = True


doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()


# ============================================================
# GENERAL HELPERS
# ============================================================

def mm_to_internal(value):
    return DB.UnitUtils.ConvertToInternalUnits(
        float(value), DB.UnitTypeId.Millimeters
    )


def internal_to_mm(value):
    return DB.UnitUtils.ConvertFromInternalUnits(
        float(value), DB.UnitTypeId.Millimeters
    )


def id_key(element_id):
    if element_id is None:
        return None
    try:
        return str(element_id.Value)
    except:
        try:
            return str(element_id.IntegerValue)
        except:
            return str(element_id)


def room_phase_key(room):
    try:
        parameter = room.get_Parameter(DB.BuiltInParameter.ROOM_PHASE)
        if parameter and parameter.HasValue:
            return id_key(parameter.AsElementId())
    except:
        pass
    return None


def get_room_location_point(room):
    try:
        location = room.Location
        if isinstance(location, DB.LocationPoint):
            return location.Point
    except:
        pass
    return None


def safe_boundary_segments(room, boundary_options):
    try:
        return room.GetBoundarySegments(boundary_options)
    except:
        return None


def curve_midpoint(curve):
    return curve.Evaluate(0.5, True)


def point_distance_xy(a, b):
    dx = a.X - b.X
    dy = a.Y - b.Y
    return (dx * dx + dy * dy) ** 0.5


def transform_point_to_host_level(point, link_transform, host_elevation):
    transformed = link_transform.OfPoint(point)
    return DB.XYZ(transformed.X, transformed.Y, host_elevation)


# ============================================================
# LINKED ROOM SELECTION
# ============================================================

class LinkedRoomSelectionFilter(ISelectionFilter):

    def AllowElement(self, element):
        return isinstance(element, DB.RevitLinkInstance)

    def AllowReference(self, reference, position):
        try:
            link_instance = doc.GetElement(reference.ElementId)
            if not isinstance(link_instance, DB.RevitLinkInstance):
                return False
            linked_doc = link_instance.GetLinkDocument()
            if linked_doc is None:
                return False
            linked_element = linked_doc.GetElement(reference.LinkedElementId)
            return isinstance(linked_element, DB.Architecture.Room)
        except:
            return False


def pick_linked_rooms():
    try:
        references = uidoc.Selection.PickObjects(
            ObjectType.LinkedElement,
            LinkedRoomSelectionFilter(),
            "Select all Rooms belonging to ONE apartment in ONE Revit link. Finish with Finish/Esc."
        )
    except OperationCanceledException:
        return None, None, None

    if not references:
        return None, None, None

    link_ids = set(id_key(ref.ElementId) for ref in references)
    if len(link_ids) != 1:
        forms.alert(
            "Select Rooms from one linked model instance only.\n\n"
            "Run the tool separately for each linked instance."
        )
        return None, None, None

    link_instance = doc.GetElement(references[0].ElementId)
    if not isinstance(link_instance, DB.RevitLinkInstance):
        forms.alert("The selected linked instance could not be found.")
        return None, None, None

    linked_doc = link_instance.GetLinkDocument()
    if linked_doc is None:
        forms.alert("The selected Revit link is unloaded or unavailable.")
        return None, None, None

    selected = {}
    for reference in references:
        room = linked_doc.GetElement(reference.LinkedElementId)
        if isinstance(room, DB.Architecture.Room):
            selected[id_key(room.Id)] = room

    if not selected:
        forms.alert("No linked Rooms were selected.")
        return None, None, None

    return link_instance, linked_doc, list(selected.values())


# ============================================================
# ACTIVE HOST AREA PLAN
# ============================================================

def get_active_area_plan():
    view = doc.ActiveView
    if not isinstance(view, DB.ViewPlan) or view.ViewType != DB.ViewType.AreaPlan:
        forms.alert(
            "Open the HOST Area Plan where you want the boundaries created, "
            "then run the tool again."
        )
        return None
    if view.GenLevel is None:
        forms.alert("The active Area Plan has no associated Level.")
        return None
    return view


def warn_if_area_plan_has_content(area_plan):
    if not WARN_IF_VIEW_NOT_EMPTY:
        return True

    existing_lines = list(
        DB.FilteredElementCollector(doc, area_plan.Id)
        .OfCategory(DB.BuiltInCategory.OST_AreaSchemeLines)
        .WhereElementIsNotElementType()
        .ToElements()
    )
    existing_areas = list(
        DB.FilteredElementCollector(doc, area_plan.Id)
        .OfCategory(DB.BuiltInCategory.OST_Areas)
        .WhereElementIsNotElementType()
        .ToElements()
    )

    if not existing_lines and not existing_areas:
        return True

    return forms.alert(
        "The active Area Plan already contains:\n"
        "Area Boundary Lines: {}\nAreas: {}\n\n"
        "The script will ADD new boundaries and will NOT delete or modify existing elements.\n"
        "Continue?".format(len(existing_lines), len(existing_areas)),
        yes=True, no=True
    )


# ============================================================
# SOURCE ROOMS / ADJACENCY
# ============================================================

def get_linked_level_rooms(linked_doc, source_level_id, source_phase_id):
    result = []
    collector = (
        DB.FilteredElementCollector(linked_doc)
        .OfCategory(DB.BuiltInCategory.OST_Rooms)
        .WhereElementIsNotElementType()
    )

    for room in collector:
        if not isinstance(room, DB.Architecture.Room):
            continue
        if room.LevelId != source_level_id or room.Area <= 0:
            continue
        if source_phase_id is not None and room_phase_key(room) != source_phase_id:
            continue
        result.append(room)

    return result


def build_boundary_adjacency(rooms, boundary_options):
    """Map boundary element ID -> all linked Room IDs using that boundary."""
    adjacency = {}

    for room in rooms:
        room_key = id_key(room.Id)
        loops = safe_boundary_segments(room, boundary_options)
        if not loops:
            continue

        for loop in loops:
            for segment in loop:
                key = id_key(segment.ElementId)
                if key is not None:
                    adjacency.setdefault(key, set()).add(room_key)

    return adjacency


# ============================================================
# WALL OFFSET CALCULATIONS
# ============================================================

def get_wall_width(wall):
    try:
        width = wall.Width
        if width and width > 1e-7:
            return width
    except:
        pass
    try:
        wall_type = wall.Document.GetElement(wall.GetTypeId())
        width = wall_type.Width
        if width and width > 1e-7:
            return width
    except:
        pass
    return None


def get_exterior_core_offset(wall, room_point, warnings):
    """
    Offset from Room finish boundary to the far surface of the wall core.
    It is capped at 250 mm from the Room finish boundary.
    """
    maximum = mm_to_internal(MAX_EXTERIOR_CORE_OFFSET_MM)

    try:
        wall_type = wall.Document.GetElement(wall.GetTypeId())
        compound = wall_type.GetCompoundStructure()
        if compound is None:
            raise Exception("Wall type has no compound structure")

        layers = list(compound.GetLayers())
        first_core = compound.GetFirstCoreLayerIndex()
        last_core = compound.GetLastCoreLayerIndex()

        if first_core < 0 or last_core < first_core or last_core >= len(layers):
            raise Exception("Wall type has no valid core layer range")

        core_width = sum(layers[i].Width for i in range(first_core, last_core + 1))
        exterior_finish = sum(layers[i].Width for i in range(0, first_core))
        interior_finish = sum(layers[i].Width for i in range(last_core + 1, len(layers)))

        location = wall.Location
        if not isinstance(location, DB.LocationCurve):
            raise Exception("Wall has no LocationCurve")

        wall_mid = curve_midpoint(location.Curve)
        room_vector = room_point - wall_mid
        exterior_normal = wall.Orientation
        room_on_exterior_side = room_vector.DotProduct(exterior_normal) > 0

        room_side_finish = exterior_finish if room_on_exterior_side else interior_finish
        offset = room_side_finish + core_width
        return min(offset, maximum)

    except Exception as ex:
        width = get_wall_width(wall)
        if width is None:
            warnings.append(
                "Wall {}: could not calculate core offset ({}); finish boundary retained."
                .format(id_key(wall.Id), ex)
            )
            return 0.0

        warnings.append(
            "Wall {}: core layers unavailable ({}); fallback to wall width capped at 250 mm."
            .format(id_key(wall.Id), ex)
        )
        return min(width, maximum)


def offset_curve_away_from_room(curve, distance, room_point):
    if distance <= 1e-7:
        return curve

    positive = curve.CreateOffset(distance, DB.XYZ.BasisZ)
    negative = curve.CreateOffset(-distance, DB.XYZ.BasisZ)

    positive_distance = curve_midpoint(positive).DistanceTo(room_point)
    negative_distance = curve_midpoint(negative).DistanceTo(room_point)

    return positive if positive_distance >= negative_distance else negative


# ============================================================
# OFFSET ROOM LOOPS
# ============================================================

def line_line_intersection(line_a, line_b):
    """2D infinite-line intersection, returned at the common boundary Z."""
    a0 = line_a.GetEndPoint(0)
    a1 = line_a.GetEndPoint(1)
    b0 = line_b.GetEndPoint(0)
    b1 = line_b.GetEndPoint(1)

    rx = a1.X - a0.X
    ry = a1.Y - a0.Y
    sx = b1.X - b0.X
    sy = b1.Y - b0.Y

    denominator = rx * sy - ry * sx
    if abs(denominator) < 1e-10:
        return None

    qpx = b0.X - a0.X
    qpy = b0.Y - a0.Y
    t = (qpx * sy - qpy * sx) / denominator

    return DB.XYZ(a0.X + t * rx, a0.Y + t * ry, a0.Z)


def average_points(a, b):
    return DB.XYZ(
        (a.X + b.X) / 2.0,
        (a.Y + b.Y) / 2.0,
        (a.Z + b.Z) / 2.0
    )


def get_join_point(previous_offset, current_offset, original_joint):
    """Miter two offset lines when safe; otherwise bevel with a midpoint join."""
    p_end = previous_offset.GetEndPoint(1)
    c_start = current_offset.GetEndPoint(0)

    if isinstance(previous_offset, DB.Line) and isinstance(current_offset, DB.Line):
        intersection = line_line_intersection(previous_offset, current_offset)
        if intersection is not None:
            limit = mm_to_internal(MAX_MITER_MM)
            if (intersection.DistanceTo(original_joint) <= limit and
                    intersection.DistanceTo(p_end) <= limit and
                    intersection.DistanceTo(c_start) <= limit):
                return intersection

    return average_points(p_end, c_start)


def clean_xy_points(points):
    cleaned = []
    tolerance = mm_to_internal(0.1)

    for point in points:
        p = DB.XYZ(point.X, point.Y, point.Z)
        if not cleaned or point_distance_xy(cleaned[-1], p) > tolerance:
            cleaned.append(p)

    if len(cleaned) > 1 and point_distance_xy(cleaned[0], cleaned[-1]) <= tolerance:
        cleaned.pop()

    return cleaned


def offset_room_loop_to_points(room, loop, linked_doc, adjacency, room_seed, warnings):
    original_curves = []
    offset_curves = []

    room_key = id_key(room.Id)

    for segment in loop:
        curve = segment.GetCurve()
        original_curves.append(curve)

        segment_key = id_key(segment.ElementId)
        neighbors = set(adjacency.get(segment_key, set()))
        neighbors.discard(room_key)

        boundary_element = None
        if segment.ElementId != DB.ElementId.InvalidElementId:
            boundary_element = linked_doc.GetElement(segment.ElementId)

        offset_distance = 0.0

        if isinstance(boundary_element, DB.Wall):
            if neighbors:
                # Any Room on the opposite side -> overall wall centreline.
                wall_width = get_wall_width(boundary_element)
                if wall_width is None:
                    warnings.append(
                        "Wall {}: width unavailable; Room finish boundary retained."
                        .format(id_key(boundary_element.Id))
                    )
                    offset_distance = 0.0
                else:
                    offset_distance = wall_width / 2.0
            else:
                # No neighboring Room -> far/core-outer face, capped at 250 mm.
                offset_distance = get_exterior_core_offset(
                    boundary_element, room_seed, warnings
                )

        try:
            offset_curve = offset_curve_away_from_room(
                curve, offset_distance, room_seed
            )
        except Exception as ex:
            warnings.append(
                "Room {}: boundary offset failed ({}); original boundary retained."
                .format(room.Number, ex)
            )
            offset_curve = curve

        offset_curves.append(offset_curve)

    if not offset_curves:
        return None

    # The Room boundary segments are already in loop order. Resolve each corner
    # between consecutive offset curves instead of greedily joining unrelated edges.
    join_points = []
    count = len(offset_curves)

    for i in range(count):
        previous_index = (i - 1) % count
        original_joint = original_curves[i].GetEndPoint(0)
        join = get_join_point(
            offset_curves[previous_index],
            offset_curves[i],
            original_joint
        )
        join_points.append(join)

    polygon_points = []

    for i, curve in enumerate(offset_curves):
        start_join = join_points[i]
        end_join = join_points[(i + 1) % count]

        if isinstance(curve, DB.Line):
            polygon_points.append(start_join)
            polygon_points.append(end_join)
        else:
            polygon_points.append(start_join)
            try:
                tessellated = list(curve.Tessellate())
                for point in tessellated[1:-1]:
                    polygon_points.append(point)
            except:
                pass
            polygon_points.append(end_join)

    polygon_points = clean_xy_points(polygon_points)
    if len(polygon_points) < 3:
        return None

    return polygon_points


# ============================================================
# WPF PLANAR GEOMETRY UNION
# ============================================================

def room_geometry_from_loops(room, linked_doc, adjacency, origin_x, origin_y, warnings):
    seed = get_room_location_point(room)
    if seed is None:
        warnings.append("Room {} has no LocationPoint and was skipped.".format(room.Number))
        return None

    boundary_options = DB.SpatialElementBoundaryOptions()
    boundary_options.SpatialElementBoundaryLocation = DB.SpatialElementBoundaryLocation.Finish
    loops = safe_boundary_segments(room, boundary_options)

    if not loops:
        warnings.append("Room {} has no closed boundary and was skipped.".format(room.Number))
        return None

    path = PathGeometry()
    path.FillRule = FillRule.EvenOdd

    for loop in loops:
        points = offset_room_loop_to_points(
            room, loop, linked_doc, adjacency, seed, warnings
        )
        if not points or len(points) < 3:
            continue

        figure = PathFigure()
        figure.StartPoint = WpfPoint(points[0].X - origin_x, points[0].Y - origin_y)
        figure.IsClosed = True
        figure.IsFilled = True

        polyline = PolyLineSegment()
        for point in points[1:]:
            polyline.Points.Add(WpfPoint(point.X - origin_x, point.Y - origin_y))

        figure.Segments.Add(polyline)
        path.Figures.Add(figure)

    if path.Figures.Count == 0:
        return None

    return path


def geometry_union_for_rooms(rooms, linked_doc, adjacency, warnings):
    first_seed = get_room_location_point(rooms[0])
    if first_seed is None:
        return None, None, "The first selected Room has no location point."

    # Translate geometry near the origin to improve WPF numerical stability
    # when Revit models use large shared coordinates.
    origin_x = first_seed.X
    origin_y = first_seed.Y

    union_geometry = None

    for room in rooms:
        room_geometry = room_geometry_from_loops(
            room, linked_doc, adjacency, origin_x, origin_y, warnings
        )

        if room_geometry is None:
            continue

        if union_geometry is None:
            union_geometry = room_geometry
        else:
            union_geometry = Geometry.Combine(
                union_geometry,
                room_geometry,
                GeometryCombineMode.Union,
                None,
                mm_to_internal(GEOMETRY_TOLERANCE_MM),
                ToleranceType.Absolute
            )

    if union_geometry is None:
        return None, None, "No valid closed Room footprints were available for union."

    return union_geometry, (origin_x, origin_y, first_seed.Z), None


def extract_flattened_rings(union_geometry):
    tolerance = mm_to_internal(GEOMETRY_TOLERANCE_MM)
    flattened = union_geometry.GetFlattenedPathGeometry(
        tolerance, ToleranceType.Absolute
    )

    rings = []
    for figure in flattened.Figures:
        points = [figure.StartPoint]

        for segment in figure.Segments:
            # Flattened PathGeometry normally contains PolyLineSegment and/or LineSegment.
            if hasattr(segment, "Points"):
                for point in segment.Points:
                    points.append(point)
            elif hasattr(segment, "Point"):
                points.append(segment.Point)

        cleaned = []
        for point in points:
            if not cleaned:
                cleaned.append(point)
            else:
                dx = point.X - cleaned[-1].X
                dy = point.Y - cleaned[-1].Y
                if (dx * dx + dy * dy) ** 0.5 > mm_to_internal(0.1):
                    cleaned.append(point)

        if len(cleaned) > 1:
            dx = cleaned[0].X - cleaned[-1].X
            dy = cleaned[0].Y - cleaned[-1].Y
            if (dx * dx + dy * dy) ** 0.5 <= mm_to_internal(0.1):
                cleaned.pop()

        if len(cleaned) >= 3 and figure.IsClosed:
            rings.append(cleaned)

    return rings


def ring_area(ring):
    area = 0.0
    count = len(ring)
    for i in range(count):
        p1 = ring[i]
        p2 = ring[(i + 1) % count]
        area += p1.X * p2.Y - p2.X * p1.Y
    return abs(area) / 2.0


def point_in_ring(point, ring):
    x = point.X
    y = point.Y
    inside = False
    j = len(ring) - 1

    for i in range(len(ring)):
        xi, yi = ring[i].X, ring[i].Y
        xj, yj = ring[j].X, ring[j].Y

        intersects = ((yi > y) != (yj > y))
        if intersects:
            x_cross = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_cross:
                inside = not inside
        j = i

    return inside


def classify_outer_rings(rings):
    """Return number of top-level disconnected filled components."""
    areas = [ring_area(ring) for ring in rings]
    outer_count = 0

    for i, ring in enumerate(rings):
        test_point = ring[0]
        containers = 0

        for j, other in enumerate(rings):
            if i == j or areas[j] <= areas[i]:
                continue
            if point_in_ring(test_point, other):
                containers += 1

        if containers % 2 == 0:
            outer_count += 1

    return outer_count


def rings_to_link_curves(rings, origin_data):
    origin_x, origin_y, z = origin_data
    result = []
    minimum_length = mm_to_internal(MIN_OUTPUT_SEGMENT_MM)

    for ring in rings:
        points = []
        for point in ring:
            points.append(DB.XYZ(
                point.X + origin_x,
                point.Y + origin_y,
                z
            ))

        for i in range(len(points)):
            start = points[i]
            end = points[(i + 1) % len(points)]
            if start.DistanceTo(end) < minimum_length:
                continue
            result.append(DB.Line.CreateBound(start, end))

    return result


# ============================================================
# MAIN
# ============================================================

area_plan = get_active_area_plan()
if area_plan is None:
    script.exit()

if not warn_if_area_plan_has_content(area_plan):
    script.exit()

link_instance, linked_doc, selected_rooms = pick_linked_rooms()
if not selected_rooms:
    script.exit()

source_level_id = selected_rooms[0].LevelId
source_phase_id = room_phase_key(selected_rooms[0])

for room in selected_rooms:
    if room.LevelId != source_level_id:
        forms.alert("Select Rooms from one linked Level at a time.")
        script.exit()
    if room_phase_key(room) != source_phase_id:
        forms.alert("Select Rooms from one linked Phase at a time.")
        script.exit()

boundary_options = DB.SpatialElementBoundaryOptions()
boundary_options.SpatialElementBoundaryLocation = DB.SpatialElementBoundaryLocation.Finish

all_level_rooms = get_linked_level_rooms(
    linked_doc, source_level_id, source_phase_id
)
adjacency = build_boundary_adjacency(all_level_rooms, boundary_options)

warnings = []
union_geometry, origin_data, union_error = geometry_union_for_rooms(
    selected_rooms, linked_doc, adjacency, warnings
)

if union_error:
    message = "Could not calculate the selected Room footprint union.\n\n{}".format(union_error)
    if warnings:
        message += "\n\nWarnings:\n" + "\n".join(warnings)
    forms.alert(message, title="Apartment Area Boundary Generator")
    script.exit()

try:
    rings = extract_flattened_rings(union_geometry)
except Exception as ex:
    forms.alert(
        "The planar union could not be converted to boundary curves.\n\n{}".format(ex),
        title="Apartment Area Boundary Generator"
    )
    script.exit()

if not rings:
    forms.alert("The union returned no closed contours.")
    script.exit()

outer_count = classify_outer_rings(rings)
if outer_count != 1:
    forms.alert(
        "The selected Rooms create {} disconnected filled regions.\n\n"
        "Select all Rooms belonging to one connected apartment, and avoid selecting "
        "separate wings or detached spaces in the same run.".format(outer_count),
        title="Apartment Area Boundary Generator"
    )
    script.exit()

link_curves = rings_to_link_curves(rings, origin_data)
if not link_curves:
    forms.alert("No usable boundary curves were produced.")
    script.exit()

# Transform output from link coordinates into the host Area Plan plane.
try:
    link_transform = link_instance.GetTotalTransform()
except:
    link_transform = link_instance.GetTransform()

host_level = area_plan.GenLevel
host_elevation = host_level.Elevation
host_curves = []

for curve in link_curves:
    transformed = curve.CreateTransformed(link_transform)
    dz = host_elevation - transformed.GetEndPoint(0).Z
    if abs(dz) > 1e-8:
        transformed = transformed.CreateTransformed(
            DB.Transform.CreateTranslation(DB.XYZ(0, 0, dz))
        )
    host_curves.append(transformed)

# Use the first selected Room's point as the Area insertion point.
source_seed = get_room_location_point(selected_rooms[0])
link_seed_host = transform_point_to_host_level(
    source_seed, link_transform, host_elevation
)

# Create Area Boundary Lines in HOST document. Linked document is read-only.
transaction = DB.Transaction(
    doc, "Create Apartment Area Boundaries from Linked Rooms"
)
transaction.Start()

created_line_count = 0
area_created = False
area_error = None

try:
    plane = DB.Plane.CreateByNormalAndOrigin(
        DB.XYZ.BasisZ,
        DB.XYZ(0, 0, host_elevation)
    )
    sketch_plane = DB.SketchPlane.Create(doc, plane)

    for curve in host_curves:
        doc.Create.NewAreaBoundaryLine(sketch_plane, curve, area_plan)
        created_line_count += 1

    doc.Regenerate()

    if CREATE_AREA:
        try:
            area = doc.Create.NewArea(
                area_plan,
                DB.UV(link_seed_host.X, link_seed_host.Y)
            )
            if area is not None:
                area_created = True
            else:
                area_error = "Revit did not return an Area element."
        except Exception as ex:
            area_error = str(ex)

    transaction.Commit()

except Exception as ex:
    transaction.RollBack()
    forms.alert(
        "Creation failed. Revit rolled back all new elements.\n\n{}".format(ex),
        title="Apartment Area Boundary Generator"
    )
    script.exit()


# ============================================================
# REPORT
# ============================================================

message = (
    "APARTMENT AREA BOUNDARY GENERATOR v2\n\n"
    "Source link: {}\n"
    "Selected Rooms: {}\n"
    "Output Area Plan: {}\n"
    "Boundary loops: {}\n"
    "Area Boundary Lines created: {}\n"
    "Area created: {}\n"
    "Exterior offset cap: {} mm\n"
).format(
    link_instance.Name,
    len(selected_rooms),
    area_plan.Name,
    len(rings),
    created_line_count,
    "Yes" if area_created else ("No" if CREATE_AREA else "Disabled"),
    MAX_EXTERIOR_CORE_OFFSET_MM
)

if area_error:
    message += "\nArea placement warning: {}\n".format(area_error)

if warnings:
    message += "\nWARNINGS:\n" + "\n".join(warnings)

message += (
    "\n\nAll selected Rooms were treated as ONE apartment. "
    "No Room parameters or Model Group names were used."
)

forms.alert(
    message,
    title="Apartment Area Boundary Generator",
    warn_icon=bool(warnings or area_error)
)
