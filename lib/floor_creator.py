# -*- coding: utf-8 -*-
"""Shared room-to-floor creation engine for pyRevit 7.1.0 / Revit 2025+.

Two commands use this module:
- manual: user enters Height Offset From Level in project length units.
- type_parameter: reads the Floor Type Length parameter named
  "Floor Offset from Level" and copies it to the created floor instance.
"""

import clr
import time
import uuid

import qol_ui

clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

from Autodesk.Revit import DB
from Autodesk.Revit.UI.Selection import ObjectType, ISelectionFilter
from Autodesk.Revit.Exceptions import OperationCanceledException
from Autodesk.Revit.DB.Architecture import Room
from System.Collections.Generic import List
from System.Windows.Forms import (
    Form, FormBorderStyle, FormStartPosition, Label, ComboBox,
    ComboBoxStyle, Button, TextBox, DialogResult, AnchorStyles
)
from System.Drawing import Point, Size, Font, FontStyle, Color



OFFSET_PARAMETER_NAME = "Floor Offset from Level"
OFFSET_DISPLAY_UNIT = DB.UnitTypeId.Centimeters
BOUNDARY_LOCATION = DB.SpatialElementBoundaryLocation.Finish


# -----------------------------------------------------------------------------
# Revit context and basic helpers
# -----------------------------------------------------------------------------

def get_context(revit):
    uidoc = revit.ActiveUIDocument
    if uidoc is None:
        raise Exception("There is no active Revit document.")
    doc = uidoc.Document
    if doc is None:
        raise Exception("There is no active Revit document.")
    return uidoc, doc, doc.ActiveView


def count_items(collection):
    if collection is None:
        return 0
    try:
        return int(collection.Count)
    except Exception:
        try:
            return len(collection)
        except Exception:
            return 0


def id_string(element_id):
    try:
        return str(element_id.Value)
    except Exception:
        try:
            return str(element_id.IntegerValue)
        except Exception:
            return str(element_id)


def get_type_name(element_type):
    try:
        parameter = element_type.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        if parameter and parameter.AsString():
            return str(parameter.AsString())
    except Exception:
        pass
    try:
        return str(element_type.Name)
    except Exception:
        return "<Unnamed Type>"


def get_type_display_name(floor_type):
    type_name = get_type_name(floor_type)
    try:
        family_name = str(floor_type.FamilyName)
        if family_name and family_name.lower() not in type_name.lower():
            return family_name + " : " + type_name
    except Exception:
        pass
    return type_name


def get_active_view_level(doc, active_view):
    """Resolve the level associated with the active view."""
    try:
        level = active_view.GenLevel
        if isinstance(level, DB.Level):
            return level
    except Exception:
        pass

    try:
        level_id = active_view.LevelId
        if level_id and level_id != DB.ElementId.InvalidElementId:
            level = doc.GetElement(level_id)
            if isinstance(level, DB.Level):
                return level
    except Exception:
        pass
    return None


def get_room_number(room):
    try:
        parameter = room.get_Parameter(DB.BuiltInParameter.ROOM_NUMBER)
        return parameter.AsString() if parameter and parameter.AsString() else ""
    except Exception:
        return ""


def get_level_name(level):
    if level is None:
        return ""
    try:
        return str(level.Name)
    except Exception:
        return ""


def get_floor_types(doc):
    elements = (
        DB.FilteredElementCollector(doc)
        .OfClass(DB.FloorType)
        .WhereElementIsElementType()
        .ToElements()
    )
    result = list(elements)
    result.sort(key=lambda ft: get_type_display_name(ft).casefold())
    return result


def parse_length_input(doc, input_text):
    """Parse in project length units; explicit units are accepted too."""
    text_value = str(input_text or "").strip()
    if not text_value:
        raise Exception("Enter an offset value.")
    try:
        # Python.NET returns (success, parsed_value) for this out-double overload.
        parsed_ok, parsed_value = DB.UnitFormatUtils.TryParse(
            doc.GetUnits(), DB.SpecTypeId.Length, text_value, 0.0
        )
        if not parsed_ok or parsed_value is None:
            raise Exception("Revit could not interpret this length.")
        return float(parsed_value)
    except Exception as ex:
        raise Exception(
            "Invalid offset '{}'. Use the project's length units or add an "
            "explicit unit (for example: 25 mm or -1 cm). Details: {}".format(
                text_value, str(ex)
            )
        )


def get_type_offset_internal(floor_type):
    """Read the exact type parameter and require it to be a Length value."""
    matches = []
    try:
        for parameter in floor_type.Parameters:
            try:
                definition = parameter.Definition
                if (definition and
                        str(definition.Name).strip().casefold() == OFFSET_PARAMETER_NAME.casefold()):
                    matches.append(parameter)
            except Exception:
                pass
    except Exception:
        pass

    if not matches:
        return None, "Missing type parameter '{}'".format(OFFSET_PARAMETER_NAME)
    if len(matches) > 1:
        return None, "More than one parameter named '{}' was found".format(OFFSET_PARAMETER_NAME)

    parameter = matches[0]
    try:
        if parameter.StorageType != DB.StorageType.Double:
            return None, "'{}' must be a Length parameter".format(OFFSET_PARAMETER_NAME)
        try:
            if parameter.Definition.GetDataType() != DB.SpecTypeId.Length:
                return None, "'{}' must be defined as Length".format(OFFSET_PARAMETER_NAME)
        except Exception:
            return None, "Could not verify that '{}' is a Length parameter".format(OFFSET_PARAMETER_NAME)
        if not parameter.HasValue:
            return None, "'{}' has no value".format(OFFSET_PARAMETER_NAME)
        return float(parameter.AsDouble()), None
    except Exception as ex:
        return None, "Could not read the type offset: {}".format(str(ex))


# -----------------------------------------------------------------------------
# Room selection
# -----------------------------------------------------------------------------

class RoomSelectionFilter(ISelectionFilter):
    # A unique namespace avoids Python.NET interface-type collisions on reruns.
    __namespace__ = "PyRevitRoomToFloorFilter_" + uuid.uuid4().hex

    def AllowElement(self, element):
        try:
            return isinstance(element, Room)
        except Exception:
            return False

    def AllowReference(self, reference, position):
        return False


def select_rooms(uidoc, doc, previous_rooms):
    references = uidoc.Selection.PickObjects(
        ObjectType.Element,
        RoomSelectionFilter(),
        "Select one or more Rooms, then click Finish or press Enter."
    )
    picked_rooms = []
    seen_ids = set()
    for reference in references:
        room = doc.GetElement(reference.ElementId)
        if isinstance(room, Room):
            key = id_string(room.Id)
            if key not in seen_ids:
                seen_ids.add(key)
                picked_rooms.append(room)
    return picked_rooms


# -----------------------------------------------------------------------------
# Popup UI
# -----------------------------------------------------------------------------

def build_popup(mode, floor_types, initial_type_index, selected_room_count,
                level_name, status_text, initial_offset_text):
    manual_mode = mode == "manual"

    form = Form()
    form.Text = "Room to Floor Creator"
    form.ClientSize = Size(470, 350 if manual_mode else 300)
    form.FormBorderStyle = FormBorderStyle.FixedDialog
    form.StartPosition = FormStartPosition.CenterScreen
    form.MaximizeBox = False
    form.MinimizeBox = False
    form.ShowInTaskbar = True
    form.Font = Font("Segoe UI", 9.0, FontStyle.Regular)

    state = {
        "type_index": initial_type_index,
        "offset_text": initial_offset_text if initial_offset_text is not None else "0"
    }

    title = Label()
    title.Text = "ROOM TO FLOOR CREATOR"
    title.Font = Font("Segoe UI", 11.0, FontStyle.Bold)
    title.Location = Point(18, 14)
    title.Size = Size(430, 25)
    form.Controls.Add(title)

    level_label = Label()
    level_label.Text = "Creation level: {}".format(level_name)
    level_label.Location = Point(20, 43)
    level_label.Size = Size(430, 22)
    form.Controls.Add(level_label)

    type_label = Label()
    type_label.Text = "Floor Type"
    type_label.Font = Font("Segoe UI", 9.0, FontStyle.Bold)
    type_label.Location = Point(20, 76 if manual_mode else 78)
    type_label.Size = Size(180, 20)
    form.Controls.Add(type_label)

    type_combo = ComboBox()
    type_combo.DropDownStyle = ComboBoxStyle.DropDownList
    type_combo.Location = Point(20, 99 if manual_mode else 101)
    type_combo.Size = Size(430, 27)
    type_combo.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right
    for floor_type in floor_types:
        type_combo.Items.Add(get_type_display_name(floor_type))
    if floor_types:
        if initial_type_index < 0 or initial_type_index >= len(floor_types):
            initial_type_index = 0
        type_combo.SelectedIndex = initial_type_index
    else:
        type_combo.SelectedIndex = -1
    form.Controls.Add(type_combo)

    offset_label = Label()
    offset_label.Font = Font("Segoe UI", 9.0, FontStyle.Bold if manual_mode else FontStyle.Regular)
    offset_label.Location = Point(20, 137 if manual_mode else 133)
    offset_label.Size = Size(430, 20 if manual_mode else 22)
    form.Controls.Add(offset_label)

    offset_box = None
    offset_hint = None
    if manual_mode:
        offset_label.Text = "Height Offset From Level"
        offset_box = TextBox()
        offset_box.Location = Point(20, 160)
        offset_box.Size = Size(430, 25)
        offset_box.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right
        offset_box.Text = state["offset_text"]
        form.Controls.Add(offset_box)

        offset_hint = Label()
        offset_hint.Location = Point(20, 188)
        offset_hint.Size = Size(430, 20)
        offset_hint.ForeColor = Color.DimGray
        form.Controls.Add(offset_hint)

    select_y = 218 if manual_mode else 174
    count_y = 225 if manual_mode else 180
    status_y = 260 if manual_mode else 216
    button_y = 307 if manual_mode else 258

    select_button = Button()
    select_button.Text = "Select Rooms in Revit..."
    select_button.Location = Point(20, select_y)
    select_button.Size = Size(190, 34)
    form.Controls.Add(select_button)

    room_count_label = Label()
    room_count_label.Text = "Selected rooms: {}".format(selected_room_count)
    room_count_label.Location = Point(222, count_y)
    room_count_label.Size = Size(225, 22)
    form.Controls.Add(room_count_label)

    status_label = Label()
    status_label.Text = status_text or (
        "Choose a floor type, enter an offset and select rooms."
        if manual_mode else "Select a floor type and one or more rooms."
    )
    status_label.Location = Point(20, status_y)
    status_label.Size = Size(430, 34)
    form.Controls.Add(status_label)

    create_button = Button()
    create_button.Text = "Create Floors"
    create_button.Location = Point(260, button_y)
    create_button.Size = Size(110, 30)
    create_button.Enabled = False
    form.Controls.Add(create_button)

    cancel_button = Button()
    cancel_button.Text = "Cancel"
    cancel_button.Location = Point(380, button_y)
    cancel_button.Size = Size(70, 30)
    form.Controls.Add(cancel_button)

    def refresh_state(sender=None, event=None):
        index = type_combo.SelectedIndex
        state["type_index"] = index
        valid_type = index >= 0 and index < len(floor_types)
        valid_offset = False

        if manual_mode:
            state["offset_text"] = offset_box.Text
            try:
                # Validate now so Create Floors is enabled only for a valid value.
                # Document is attached by caller after popup creation.
                parse_length_input(_popup_doc, offset_box.Text)
                valid_offset = True
                offset_hint.Text = "Valid length. Unitless values use project units."
                offset_hint.ForeColor = qol_ui.color("good")
            except Exception:
                offset_hint.Text = "Enter a valid length (e.g. 25, -1 cm, 20 mm)."
                offset_hint.ForeColor = qol_ui.color("bad")
        else:
            if valid_type:
                offset_internal, error = get_type_offset_internal(floor_types[index])
                if error:
                    offset_label.Text = "Offset: {}".format(error)
                    offset_label.ForeColor = qol_ui.color("bad")
                else:
                    offset_cm = DB.UnitUtils.ConvertFromInternalUnits(
                        offset_internal, OFFSET_DISPLAY_UNIT
                    )
                    offset_label.Text = "Offset from Level: {:+.2f} cm".format(offset_cm)
                    offset_label.ForeColor = qol_ui.color("good")
                    valid_offset = True
            else:
                offset_label.Text = "No floor types found in this project."
                offset_label.ForeColor = qol_ui.color("bad")

        create_button.Enabled = valid_type and valid_offset and selected_room_count > 0

    def on_select_rooms(sender, event):
        state["type_index"] = type_combo.SelectedIndex
        if manual_mode:
            state["offset_text"] = offset_box.Text
        form.DialogResult = DialogResult.Retry
        form.Close()

    def on_create(sender, event):
        state["type_index"] = type_combo.SelectedIndex
        if manual_mode:
            state["offset_text"] = offset_box.Text
        if state["type_index"] >= 0 and selected_room_count > 0:
            try:
                if manual_mode:
                    parse_length_input(_popup_doc, state["offset_text"])
                else:
                    unused_value, error = get_type_offset_internal(floor_types[state["type_index"]])
                    if error:
                        raise Exception(error)
                form.DialogResult = DialogResult.OK
                form.Close()
            except Exception:
                refresh_state()

    def on_cancel(sender, event):
        if manual_mode:
            state["offset_text"] = offset_box.Text
        form.DialogResult = DialogResult.Cancel
        form.Close()

    type_combo.SelectedIndexChanged += refresh_state
    if manual_mode:
        offset_box.TextChanged += refresh_state
    select_button.Click += on_select_rooms
    create_button.Click += on_create
    cancel_button.Click += on_cancel
    form.CancelButton = cancel_button
    if manual_mode:
        form.AcceptButton = create_button

    qol_ui.style_form(form)
    refresh_state()
    return form, state


# -----------------------------------------------------------------------------
# Boundary extraction and floor creation
# -----------------------------------------------------------------------------

def prepare_room_profiles(rooms, view_level):
    options = DB.SpatialElementBoundaryOptions()
    options.SpatialElementBoundaryLocation = BOUNDARY_LOCATION

    prepared = []
    boundary_errors = []
    boundary_start = time.time()

    for room in rooms:
        room_id = room.Id
        room_number = get_room_number(room)
        try:
            regions = room.GetBoundarySegments(options)
            if count_items(regions) == 0:
                raise Exception("No room boundaries found")

            profile = List[DB.CurveLoop]()
            for region in regions:
                if count_items(region) < 3:
                    raise Exception("Boundary loop has fewer than 3 segments")
                loop = DB.CurveLoop()
                for segment in region:
                    curve = segment.GetCurve()
                    if curve is None:
                        raise Exception("Invalid boundary curve")
                    loop.Append(curve)
                profile.Add(loop)

            if profile.Count == 0:
                raise Exception("Empty floor profile")

            prepared.append({
                "RoomId": room_id,
                "RoomNumber": room_number,
                "Profile": profile,
                "Level": view_level,
                "LevelName": get_level_name(view_level)
            })
        except Exception as ex:
            boundary_errors.append({
                "RoomId": room_id,
                "RoomNumber": room_number,
                "Error": str(ex)
            })

    return prepared, boundary_errors, time.time() - boundary_start


def create_floors(doc, prepared, floor_type, offset_internal):
    created = []
    creation_errors = []
    creation_start = time.time()

    if not prepared:
        return created, creation_errors, 0.0

    transaction = DB.Transaction(doc, "Create floors from rooms")
    try:
        start_status = transaction.Start()
        if start_status != DB.TransactionStatus.Started:
            raise Exception("Could not start the floor creation transaction.")

        for item in prepared:
            subtransaction = DB.SubTransaction(doc)
            try:
                sub_status = subtransaction.Start()
                if sub_status != DB.TransactionStatus.Started:
                    raise Exception("Could not start the room subtransaction.")

                floor = DB.Floor.Create(
                    doc,
                    item["Profile"],
                    floor_type.Id,
                    item["Level"].Id
                )

                floor_offset_parameter = floor.get_Parameter(
                    DB.BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM
                )
                if floor_offset_parameter is None or floor_offset_parameter.IsReadOnly:
                    raise Exception(
                        "Built-in floor Height Offset From Level parameter is unavailable"
                    )
                if not floor_offset_parameter.Set(offset_internal):
                    raise Exception("Could not set the floor Height Offset From Level.")

                commit_status = subtransaction.Commit()
                if commit_status != DB.TransactionStatus.Committed:
                    raise Exception("Floor creation subtransaction did not commit.")

                created.append({
                    "RoomId": item["RoomId"],
                    "RoomNumber": item["RoomNumber"],
                    "FloorId": floor.Id,
                    "LevelName": item["LevelName"]
                })

            except Exception as ex:
                try:
                    if subtransaction.GetStatus() == DB.TransactionStatus.Started:
                        subtransaction.RollBack()
                except Exception:
                    pass
                creation_errors.append({
                    "RoomId": item["RoomId"],
                    "RoomNumber": item["RoomNumber"],
                    "Error": str(ex)
                })
            finally:
                try:
                    subtransaction.Dispose()
                except Exception:
                    pass

        if created:
            doc.Regenerate()

        commit_status = transaction.Commit()
        if commit_status != DB.TransactionStatus.Committed:
            raise Exception("Floor creation transaction did not commit.")

    except Exception:
        try:
            if transaction.GetStatus() == DB.TransactionStatus.Started:
                transaction.RollBack()
        except Exception:
            pass
        raise
    finally:
        try:
            transaction.Dispose()
        except Exception:
            pass

    return created, creation_errors, time.time() - creation_start


# -----------------------------------------------------------------------------
# Select created floors
# -----------------------------------------------------------------------------

def select_created_floors(uidoc, created):
    """Replace the current Revit selection with all floors created by this run."""
    floor_ids = List[DB.ElementId]()
    for item in created:
        floor_id = item.get("FloorId")
        if floor_id is not None:
            floor_ids.Add(floor_id)

    # SetElementIds replaces the current selection, leaving only the new floors selected.
    uidoc.Selection.SetElementIds(floor_ids)


# -----------------------------------------------------------------------------
# Main entry point
# -----------------------------------------------------------------------------

def run(mode, revit):
    if mode not in ("manual", "type_parameter"):
        raise Exception("Unknown floor creation mode: {}".format(mode))

    uidoc, doc, active_view = get_context(revit)

    view_level = get_active_view_level(doc, active_view)
    if view_level is None:
        qol_ui.message(
            "Open a floor plan view of the level where the floors should be created.",
            "Floor by Room")
        return

    floor_types = get_floor_types(doc)
    if not floor_types:
        qol_ui.message("No floor types were found in this project.", "Floor by Room")
        return

    selected_rooms = []
    selected_type_index = 0
    selected_offset_text = "0"
    popup_status = "Choose a floor type and select one or more rooms."
    chosen_type_index = None

    while True:
        global _popup_doc
        _popup_doc = doc
        popup, popup_state = build_popup(
            mode,
            floor_types,
            selected_type_index,
            len(selected_rooms),
            get_level_name(view_level),
            popup_status,
            selected_offset_text
        )
        dialog_result = popup.ShowDialog()
        selected_type_index = popup_state["type_index"]
        selected_offset_text = popup_state["offset_text"]
        popup.Dispose()

        if dialog_result == DialogResult.Retry:
            try:
                selected_rooms = select_rooms(uidoc, doc, selected_rooms)
                popup_status = "Room selection updated. Select another type or create floors."
            except OperationCanceledException:
                popup_status = "Room selection cancelled; previous selection was kept."
            except Exception as pick_error:
                popup_status = "Selection error: {}".format(str(pick_error))
            continue

        if dialog_result == DialogResult.OK:
            chosen_type_index = selected_type_index
        break

    if chosen_type_index is None:
        return

    if chosen_type_index < 0 or chosen_type_index >= len(floor_types):
        return

    # Remove duplicates while preserving selection order.
    rooms = []
    seen_room_ids = set()
    for room in selected_rooms:
        if isinstance(room, Room):
            key = id_string(room.Id)
            if key not in seen_room_ids:
                seen_room_ids.add(key)
                rooms.append(room)

    if not rooms:
        return

    floor_type = floor_types[chosen_type_index]
    if mode == "manual":
        offset_internal = parse_length_input(doc, selected_offset_text)
    else:
        offset_internal, offset_error = get_type_offset_internal(floor_type)
        if offset_error:
            return

    prepared, boundary_errors, boundary_time = prepare_room_profiles(rooms, view_level)
    created, creation_errors, creation_time = create_floors(
        doc, prepared, floor_type, offset_internal
    )

    # Select every floor successfully created during this execution.
    # Any floors that failed creation are naturally omitted from the selection.
    if created:
        select_created_floors(uidoc, created)

    lines = ["Created {} floor(s) from {} selected room(s).".format(
        len(created), len(rooms))]
    problems = []
    for error in boundary_errors:
        problems.append("Room {}: {}".format(
            error["RoomNumber"] or id_string(error["RoomId"]), error["Error"]))
    for error in creation_errors:
        problems.append("Room {}: {}".format(
            error["RoomNumber"] or id_string(error["RoomId"]), error["Error"]))
    if problems:
        lines.append("")
        lines.append("Could not create {} floor(s):".format(len(problems)))
        for problem in problems[:20]:
            lines.append("  - " + problem)
        if len(problems) > 20:
            lines.append("  ... and {} more.".format(len(problems) - 20))
    qol_ui.message("\n".join(lines), "Floor by Room")
