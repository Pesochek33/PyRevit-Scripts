# -*- coding: utf-8 -*-
"""
Apartment Area Boundary Generator - Linked Rooms
Revit 2025 / pyRevit / IronPython 2.7 compatible

Workflow:
1. Open the HOST Area Plan where the Area Boundaries should be created.
2. Run this command.
3. Pick all Rooms belonging to ONE apartment in ONE linked model instance.
4. The command merges the selected Rooms into one perimeter contour.
5. It creates Area Boundary Lines in the host model and places one Area.

Boundary rules:
- Shared boundary between two selected Rooms: removed (internal apartment wall).
- Wall shared with an unselected Room: offset to the wall's overall centreline.
- Exterior wall with no neighboring Room: offset toward the far side of the core,
  measured from the selected Room's finish boundary, capped at 250 mm.
- Non-wall boundaries (e.g. Room Separation Lines): kept at their existing position.

Important:
- No Apartment ID or other parameters are read or written.
- Run once per apartment. Selecting two touching apartments in one run will merge
  them because there is no parameter or other identifier to distinguish them.
- The source linked model is read-only; all created elements belong to the host.
- Existing Area Boundaries are never deleted or modified.
"""

from pyrevit import revit, DB, forms, script
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException


# ============================================================
# USER SETTINGS
# ============================================================

MAX_EXTERIOR_OFFSET_MM = 250.0   # Maximum offset from Room finish boundary
MAX_JOIN_GAP_MM = 500.0          # Maximum gap bridged at offset wall corners
MIN_CONNECTOR_MM = 1.0           # Gaps smaller than this are left to Revit tolerance
CREATE_AREA = True               # Place one Area inside the generated contour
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


def element_id_key(element_id):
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
            return element_id_key(parameter.AsElementId())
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
    except Exception:
        return None


def curve_midpoint(curve):
    return curve.Evaluate(0.5, True)


def point_signature(point, precision=5):
    return (
        round(point.X, precision),
        round(point.Y, precision),
        round(point.Z, precision)
    )


def curve_signature(curve):
    p0 = point_signature(curve.GetEndPoint(0))
    p1 = point_signature(curve.GetEndPoint(1))
    pm = point_signature(curve_midpoint(curve))
    ends = sorted([p0, p1])
    return (ends[0], ends[1], pm)


def transform_curve_to_host_level(curve, link_transform, host_elevation):
    """Transform linked curve into host coordinates and project it to host Area Plan."""
    transformed = curve.CreateTransformed(link_transform)
    dz = host_elevation - transformed.GetEndPoint(0).Z
    if abs(dz) > 1e-8:
        move = DB.Transform.CreateTranslation(DB.XYZ(0, 0, dz))
        transformed = transformed.CreateTransformed(move)
    return transformed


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

    link_instance_ids = set(
        element_id_key(reference.ElementId) for reference in references
    )

    if len(link_instance_ids) != 1:
        forms.alert(
            "Please select Rooms from one linked model instance only.\n\n"
            "Run the tool separately for each linked model instance."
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

    selected_rooms = {}

    for reference in references:
        room = linked_doc.GetElement(reference.LinkedElementId)
        if isinstance(room, DB.Architecture.Room):
            selected_rooms[element_id_key(room.Id)] = room

    if not selected_rooms:
        forms.alert("No linked Rooms were selected.")
        return None, None, None

    return link_instance, linked_doc, list(selected_rooms.values())


# ============================================================
# ACTIVE HOST AREA PLAN
# ============================================================

def get_active_area_plan():
    view = doc.ActiveView

    if not isinstance(view, DB.ViewPlan) or view.ViewType != DB.ViewType.AreaPlan:
        forms.alert(
            "Open the HOST Area Plan where you want the boundaries created, "
            "then run the tool again.\n\n"
            "The active Area Plan is used as the output view."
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
        "The active Area Plan already contains:"
        "\nArea Boundary Lines: {}"
        "\nAreas: {}"
        "\n\nThe tool will ADD new boundaries and will NOT delete or modify existing elements."
        "\nContinue?".format(len(existing_lines), len(existing_areas)),
        yes=True,
        no=True
    )


# ============================================================
# SOURCE ROOM SET / ADJACENCY
# ============================================================

def get_linked_level_rooms(linked_doc, source_level_id, source_phase_id):
    rooms = []

    collector = (
        DB.FilteredElementCollector(linked_doc)
        .OfCategory(DB.BuiltInCategory.OST_Rooms)
        .WhereElementIsNotElementType()
    )

    for room in collector:
        if not isinstance(room, DB.Architecture.Room):
            continue

        if room.LevelId != source_level_id:
            continue

        if room.Area <= 0:
            continue

        if source_phase_id is not None:
            if room_phase_key(room) != source_phase_id:
                continue

        rooms.append(room)

    return rooms


def build_boundary_adjacency(rooms, boundary_options):
    """Map each boundary-producing element to the Rooms that use it."""
    adjacency = {}

    for room in rooms:
        room_key = element_id_key(room.Id)
        loops = safe_boundary_segments(room, boundary_options)

        if not loops:
            continue

        for loop in loops:
            for segment in loop:
                key = element_id_key(segment.ElementId)
                if key is None:
                    continue

                adjacency.setdefault(key, set()).add(room_key)

    return adjacency


# ============================================================
# WALL CORE / WALL CENTRELINE OFFSETS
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
    Distance from Room finish boundary to the far/exterior surface of the wall core.
    The result is capped at MAX_EXTERIOR_OFFSET_MM.

    Revit CompoundStructure layers are read from exterior to interior.
    Wall.Orientation is used to determine which side contains the selected Room.
    """
    max_offset = mm_to_internal(MAX_EXTERIOR_OFFSET_MM)

    try:
        wall_type = wall.Document.GetElement(wall.GetTypeId())
        compound = wall_type.GetCompoundStructure()

        if compound is None:
            raise Exception("Wall type has no CompoundStructure")

        layers = list(compound.GetLayers())
        first_core = compound.GetFirstCoreLayerIndex()
        last_core = compound.GetLastCoreLayerIndex()

        if first_core < 0 or last_core < first_core or last_core >= len(layers):
            raise Exception("Wall type has no valid core layer range")

        core_width = sum(
            layers[index].Width
            for index in range(first_core, last_core + 1)
        )

        exterior_finish = sum(
            layers[index].Width for index in range(0, first_core)
        )

        interior_finish = sum(
            layers[index].Width for index in range(last_core + 1, len(layers))
        )

        location = wall.Location
        if not isinstance(location, DB.LocationCurve):
            raise Exception("Wall has no LocationCurve")

        wall_midpoint = curve_midpoint(location.Curve)
        room_vector = room_point - wall_midpoint
        exterior_normal = wall.Orientation

        # Positive dot product means the Room is on the wall's exterior side.
        room_is_on_exterior_side = room_vector.DotProduct(exterior_normal) > 0

        if room_is_on_exterior_side:
            room_side_finish = exterior_finish
        else:
            room_side_finish = interior_finish

        # From the Room finish face, cross the Room-side finish layers and
        # the full core to reach the far surface of the core.
        distance = room_side_finish + core_width

        if distance <= 1e-7:
            raise Exception("Calculated core offset is zero")

        return min(distance, max_offset)

    except Exception as ex:
        # Fallback when core layers cannot be read: use the available wall width,
        # capped at 250 mm. The report identifies these walls for review.
        width = get_wall_width(wall)
        if width is None:
            warnings.append(
                "Wall {}: could not read core structure; boundary kept at Room finish face."
                .format(element_id_key(wall.Id))
            )
            return 0.0

        warnings.append(
            "Wall {}: core offset could not be calculated ({}); used capped half-wall fallback."
            .format(element_id_key(wall.Id), ex)
        )
        return min(width / 2.0, max_offset)


def offset_curve_away_from_room(curve, distance, room_point):
    """Offset a boundary curve toward the wall side, away from the Room point."""
    if distance <= 1e-7:
        return curve

    positive = curve.CreateOffset(distance, DB.XYZ.BasisZ)
    negative = curve.CreateOffset(-distance, DB.XYZ.BasisZ)

    positive_mid = curve_midpoint(positive)
    negative_mid = curve_midpoint(negative)

    positive_distance = positive_mid.DistanceTo(room_point)
    negative_distance = negative_mid.DistanceTo(room_point)

    if positive_distance >= negative_distance:
        return positive

    return negative


# ============================================================
# CONTOUR RECONSTRUCTION
# ============================================================

def assemble_one_closed_contour(curves):
    """Order perimeter curves and bridge small corner gaps into one closed loop."""
    if not curves:
        return None, "No perimeter curves were found."

    # Remove duplicated curves (can occur with coincident room separators).
    unique = []
    signatures = set()

    for curve in curves:
        try:
            key = curve_signature(curve)
        except:
            continue

        if key in signatures:
            continue

        signatures.add(key)
        unique.append(curve)

    if not unique:
        return None, "No usable perimeter curves were found."

    remaining = list(unique)
    remaining.sort(key=lambda item: item.Length, reverse=True)

    first = remaining.pop(0)
    ordered = [first]

    start_point = first.GetEndPoint(0)
    current_end = first.GetEndPoint(1)

    max_gap = mm_to_internal(MAX_JOIN_GAP_MM)
    connector_min = mm_to_internal(MIN_CONNECTOR_MM)

    while remaining:
        best_index = None
        best_curve = None
        best_start = None
        best_distance = None

        for index, candidate in enumerate(remaining):
            p0 = candidate.GetEndPoint(0)
            p1 = candidate.GetEndPoint(1)

            d0 = current_end.DistanceTo(p0)
            d1 = current_end.DistanceTo(p1)

            if d0 <= d1:
                distance = d0
                oriented = candidate
                candidate_start = p0
            else:
                distance = d1
                oriented = candidate.CreateReversed()
                candidate_start = p1

            if best_distance is None or distance < best_distance:
                best_index = index
                best_curve = oriented
                best_start = candidate_start
                best_distance = distance

        if best_distance is None or best_distance > max_gap:
            return None, (
                "Perimeter contains disconnected geometry or a gap larger than {} mm."
                .format(MAX_JOIN_GAP_MM)
            )

        if best_distance >= connector_min:
            ordered.append(
                DB.Line.CreateBound(current_end, best_start)
            )

        ordered.append(best_curve)
        current_end = best_curve.GetEndPoint(1)
        remaining.pop(best_index)

    closing_gap = current_end.DistanceTo(start_point)

    if closing_gap > max_gap:
        return None, (
            "The final contour did not close. Closing gap: {:.1f} mm."
            .format(DB.UnitUtils.ConvertFromInternalUnits(
                closing_gap, DB.UnitTypeId.Millimeters
            ))
        )

    if closing_gap >= connector_min:
        ordered.append(DB.Line.CreateBound(current_end, start_point))

    return ordered, None


# ============================================================
# BUILD SELECTED APARTMENT PERIMETER
# ============================================================

def build_selected_apartment_contour(
        linked_doc,
        selected_rooms,
        all_level_rooms,
        boundary_options,
        adjacency,
        selected_room_keys):

    perimeter_curves = []
    warnings = []
    room_seed_points = []

    for room in selected_rooms:
        room_point = get_room_location_point(room)

        if room_point is None:
            warnings.append(
                "Room {} has no LocationPoint; it was skipped."
                .format(room.Number)
            )
            continue

        room_seed_points.append(room_point)
        room_key = element_id_key(room.Id)
        loops = safe_boundary_segments(room, boundary_options)

        if not loops:
            warnings.append(
                "Room {} has no closed boundary; it was skipped."
                .format(room.Number)
            )
            continue

        for loop in loops:
            for segment in loop:
                curve = segment.GetCurve()
                segment_element_id = segment.ElementId
                segment_key = element_id_key(segment_element_id)

                # Determine all other Rooms that use this boundary element.
                neighboring_room_keys = set()
                if segment_key in adjacency:
                    neighboring_room_keys = set(adjacency[segment_key])
                    neighboring_room_keys.discard(room_key)

                selected_neighbors = neighboring_room_keys.intersection(
                    selected_room_keys
                )

                # A wall between two selected Rooms is internal to this
                # apartment: remove the boundary completely.
                if selected_neighbors:
                    continue

                boundary_element = None
                if segment_element_id != DB.ElementId.InvalidElementId:
                    boundary_element = linked_doc.GetElement(segment_element_id)

                if isinstance(boundary_element, DB.Wall):
                    if neighboring_room_keys:
                        # Another Room exists on the other side. Split the
                        # wall thickness equally at its overall centreline.
                        wall_width = get_wall_width(boundary_element)
                        if wall_width is None:
                            warnings.append(
                                "Wall {}: width unavailable; Room finish boundary retained."
                                .format(element_id_key(boundary_element.Id))
                            )
                            offset_distance = 0.0
                        else:
                            offset_distance = wall_width / 2.0
                    else:
                        # No neighboring Room: move to far side of the core,
                        # but never more than 250 mm from the Room finish face.
                        offset_distance = get_exterior_core_offset(
                            boundary_element, room_point, warnings
                        )

                    try:
                        curve = offset_curve_away_from_room(
                            curve, offset_distance, room_point
                        )
                    except Exception as ex:
                        warnings.append(
                            "Wall {}: offset failed ({}); Room finish boundary retained."
                            .format(element_id_key(boundary_element.Id), ex)
                        )

                # Non-wall boundaries, including Room Separation Lines,
                # remain exactly where Revit reports the Room boundary.
                perimeter_curves.append(curve)

    if not perimeter_curves:
        return None, None, warnings, "No usable perimeter curves were collected."

    contour, contour_error = assemble_one_closed_contour(perimeter_curves)
    if contour_error:
        return None, None, warnings, contour_error

    # Use the first selected Room's insertion point as the Area placement point.
    seed = room_seed_points[0] if room_seed_points else None

    return contour, seed, warnings, None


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

# All selected Rooms must be on the same linked Level and Phase.
source_level_id = selected_rooms[0].LevelId
source_phase_id = room_phase_key(selected_rooms[0])

for room in selected_rooms:
    if room.LevelId != source_level_id:
        forms.alert(
            "Selected Rooms belong to different Levels in the linked model.\n\n"
            "Select one apartment on one Level at a time."
        )
        script.exit()

    if room_phase_key(room) != source_phase_id:
        forms.alert(
            "Selected Rooms belong to different Phases in the linked model.\n\n"
            "Select Rooms from one Phase at a time."
        )
        script.exit()

selected_room_keys = set(
    element_id_key(room.Id) for room in selected_rooms
)

boundary_options = DB.SpatialElementBoundaryOptions()
boundary_options.SpatialElementBoundaryLocation = (
    DB.SpatialElementBoundaryLocation.Finish
)

all_level_rooms = get_linked_level_rooms(
    linked_doc, source_level_id, source_phase_id
)

adjacency = build_boundary_adjacency(
    all_level_rooms, boundary_options
)

contour, source_seed, warnings, contour_error = build_selected_apartment_contour(
    linked_doc,
    selected_rooms,
    all_level_rooms,
    boundary_options,
    adjacency,
    selected_room_keys
)

if contour_error:
    message = "Could not create one closed apartment contour.\n\n{}".format(
        contour_error
    )
    if warnings:
        message += "\n\nWarnings:\n" + "\n".join(warnings)
    forms.alert(message, title="Apartment Area Boundary Generator")
    script.exit()

# Transform the output geometry from link coordinates to host coordinates.
try:
    link_transform = link_instance.GetTotalTransform()
except:
    link_transform = link_instance.GetTransform()

host_level = area_plan.GenLevel
host_elevation = host_level.Elevation

host_curves = []
for curve in contour:
    host_curves.append(
        transform_curve_to_host_level(
            curve, link_transform, host_elevation
        )
    )

host_seed = transform_point_to_host_level(
    source_seed, link_transform, host_elevation
)

# Create Area Boundary Lines in HOST document. The linked document is never modified.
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
        doc.Create.NewAreaBoundaryLine(
            sketch_plane,
            curve,
            area_plan
        )
        created_line_count += 1

    doc.Regenerate()

    if CREATE_AREA:
        try:
            area = doc.Create.NewArea(
                area_plan,
                DB.UV(host_seed.X, host_seed.Y)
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
    "APARTMENT AREA BOUNDARY GENERATOR\n\n"
    "Source link: {}\n"
    "Selected Rooms: {}\n"
    "Output Area Plan: {}\n"
    "Area Boundary Lines created: {}\n"
    "Area created: {}\n"
    "Exterior offset cap: {} mm\n"
).format(
    link_instance.Name,
    len(selected_rooms),
    area_plan.Name,
    created_line_count,
    "Yes" if area_created else ("No" if CREATE_AREA else "Disabled"),
    MAX_EXTERIOR_OFFSET_MM
)

if area_error:
    message += "\nArea placement warning: {}\n".format(area_error)

if warnings:
    message += "\nWARNINGS:\n" + "\n".join(warnings)

message += (
    "\n\nIMPORTANT: all selected Rooms were treated as ONE apartment. "
    "Run separately for each apartment."
)

forms.alert(
    message,
    title="Apartment Area Boundary Generator",
    warn_icon=bool(warnings or area_error)
)

