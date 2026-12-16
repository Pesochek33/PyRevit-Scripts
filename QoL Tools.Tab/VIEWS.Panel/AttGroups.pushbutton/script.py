#! python3
# -*- coding: utf-8 -*-
# -*- coding: utf-8 -*-
"""Attached Groups Selector

Manage the visibility of attached Detail Group types belonging to Model Group
instances visible in the active Revit view.

Checked   = show attached Detail Group
Unchecked = hide attached Detail Group

Search filtering preserves checkbox state. Select All / Select None affect
only the currently filtered results. No groups are created, deleted, or
ungrouped.
"""

__title__ = "Attached Groups\nSelector"
__author__ = ""

import clr

clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
import os
import sys

# shared QoL Tools look (lib folder next to the .tab folder)
_qol_root = os.path.dirname(os.path.abspath(__file__))
while not os.path.isdir(os.path.join(_qol_root, "lib")) and os.path.dirname(_qol_root) != _qol_root:
    _qol_root = os.path.dirname(_qol_root)
sys.path.insert(0, os.path.join(_qol_root, "lib"))
import qol_ui

clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

import Autodesk.Revit.DB as DB
import System.Windows.Forms as WF
import System.Drawing as SD


# -----------------------------------------------------------------------------
# DOCUMENT / ACTIVE VIEW
# -----------------------------------------------------------------------------
uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document
view = doc.ActiveView


# -----------------------------------------------------------------------------
# HELPERS
# -----------------------------------------------------------------------------
def id_value(value):
    """Return an ElementId-like value as an int across Revit API versions."""
    if value is None:
        return None
    try:
        return int(value.Value)
    except Exception:
        pass
    try:
        return int(value.IntegerValue)
    except Exception:
        pass
    try:
        return int(value)
    except Exception:
        return None


def id_key(value):
    number = id_value(value)
    return str(number) if number is not None else str(value)


def read_type_name(element):
    if element is None:
        return None

    try:
        name = element.Name
        if name and str(name).strip():
            return str(name)
    except Exception:
        pass

    for parameter_name in ("SYMBOL_NAME_PARAM", "ALL_MODEL_TYPE_NAME"):
        try:
            bip = getattr(DB.BuiltInParameter, parameter_name)
            parameter = element.get_Parameter(bip)
            if parameter is not None and parameter.HasValue:
                value = parameter.AsString()
                if not value:
                    value = parameter.AsValueString()
                if value and str(value).strip():
                    return str(value)
        except Exception:
            pass

    return None


def get_model_group_name(group):
    try:
        name = group.GroupType.Name
        if name and str(name).strip():
            return str(name)
    except Exception:
        pass

    try:
        type_element = doc.GetElement(group.GetTypeId())
        name = read_type_name(type_element)
        if name:
            return name
    except Exception:
        pass

    return "Unnamed Model Group"


def get_detail_group_name(detail_id):
    try:
        detail_type = doc.GetElement(detail_id)
        name = read_type_name(detail_type)
        if name:
            return name
    except Exception:
        pass
    return "Unnamed Detail Group"


def is_model_group(group, model_group_category_id):
    try:
        if group.IsAttached:
            return False
        if group.Category is None:
            return False
        return id_key(group.Category.Id) == model_group_category_id
    except Exception:
        return False


def get_shown_ids(group, active_view):
    try:
        return set(
            id_key(element_id)
            for element_id in group.GetShownAttachedDetailGroupTypeIds(active_view)
        )
    except Exception:
        return set()


def show_error(title, message):
    qol_ui.message(message, title)


# -----------------------------------------------------------------------------
# VALIDATE ACTIVE VIEW
# -----------------------------------------------------------------------------
ALLOWED_VIEW_TYPE_NAMES = (
    "FloorPlan",
    "CeilingPlan",
    "Section",
    "Elevation",
    "EngineeringPlan",
    "AreaPlan",
    "Detail",
)

allowed_view_types = []
for type_name in ALLOWED_VIEW_TYPE_NAMES:
    try:
        allowed_view_types.append(getattr(DB.ViewType, type_name))
    except Exception:
        pass

if view is None:
    show_error("Attached Groups Selector", "There is no active Revit view.")
    raise SystemExit

if view.IsTemplate:
    show_error("Attached Groups Selector", "The active view is a view template. Activate a plan, section, or elevation view.")
    raise SystemExit

if view.ViewType not in allowed_view_types:
    show_error(
        "Attached Groups Selector",
        "The active view type is not supported.\n\n"
        "Activate a plan, section, elevation, or detail view and run the tool again.",
    )
    raise SystemExit


# -----------------------------------------------------------------------------
# COLLECT MODEL GROUP INSTANCES VISIBLE IN THE ACTIVE VIEW
# -----------------------------------------------------------------------------
try:
    model_group_category_id = id_key(DB.ElementId(DB.BuiltInCategory.OST_IOSModelGroups))
except Exception as ex:
    show_error("Attached Groups Selector", "Could not identify the Model Groups category.\n\n" + str(ex))
    raise SystemExit

try:
    collected_groups = (
        DB.FilteredElementCollector(doc, view.Id)
        .OfClass(DB.Group)
        .WhereElementIsNotElementType()
        .ToElements()
    )
except Exception as ex:
    show_error("Attached Groups Selector", "Could not collect Model Groups in the active view.\n\n" + str(ex))
    raise SystemExit

model_groups = [
    group for group in collected_groups
    if is_model_group(group, model_group_category_id)
]

# Group model-group instances by their Model Group type.
groups_by_type = {}
for group in model_groups:
    type_id = id_key(group.GetTypeId())
    if type_id not in groups_by_type:
        groups_by_type[type_id] = {
            "id": type_id,
            "name": get_model_group_name(group),
            "instances": [],
        }
    groups_by_type[type_id]["instances"].append(group)


# -----------------------------------------------------------------------------
# COLLECT AVAILABLE / COMPATIBLE ATTACHED DETAIL GROUP TYPES
# -----------------------------------------------------------------------------
choices = {}
collection_warnings = []

for type_id, bucket in groups_by_type.items():
    instances = bucket["instances"]
    if not instances:
        continue

    representative = instances[0]
    model_name = bucket["name"]

    try:
        available_detail_ids = representative.GetAvailableAttachedDetailGroupTypeIds()
    except Exception as ex:
        collection_warnings.append("{} | {}".format(model_name, str(ex)))
        continue

    for detail_id in available_detail_ids:
        detail_key = id_key(detail_id)
        detail_name = get_detail_group_name(detail_id)

        compatible_instances = []
        shown_count = 0

        for group in instances:
            try:
                compatible = group.IsCompatibleAttachedDetailGroupType(view, detail_id)
                if not compatible:
                    continue

                compatible_instances.append(group)
                if detail_key in get_shown_ids(group, view):
                    shown_count += 1
            except Exception as ex:
                collection_warnings.append(
                    "{} | {} | {}".format(model_name, detail_name, str(ex))
                )

        if not compatible_instances:
            continue

        choice_key = type_id + "|" + detail_key
        if choice_key in choices:
            continue

        choices[choice_key] = {
            "key": choice_key,
            "model_id": type_id,
            "model_name": model_name,
            "detail_id": detail_id,
            "detail_key": detail_key,
            "detail_name": detail_name,
            "instances": compatible_instances,
            # Preserve the source graph behavior: checked if shown on at least
            # one compatible instance. Applying normalizes all compatible
            # instances to the selected state.
            "initial": shown_count > 0,
        }


# Organize choices by Model Group type, then alphabetically by Detail Group.
groups_for_ui = {}
for choice in choices.values():
    model_id = choice["model_id"]
    if model_id not in groups_for_ui:
        groups_for_ui[model_id] = {
            "name": choice["model_name"],
            "choices": [],
        }
    groups_for_ui[model_id]["choices"].append(choice)

sorted_model_groups = sorted(
    groups_for_ui.items(),
    key=lambda item: (item[1]["name"].lower(), item[0]),
)

for model_id, model_data in sorted_model_groups:
    model_data["choices"].sort(key=lambda item: item["detail_name"].lower())

all_choices = list(choices.values())

if not all_choices:
    message = "No compatible attached Detail Groups were found in the active view."
    if not model_groups:
        message += "\n\nNo Model Group instances were found in this view."
    show_error("Attached Groups Selector", message)
    raise SystemExit


# -----------------------------------------------------------------------------
# WINFORMS MANAGER
# -----------------------------------------------------------------------------
selection_state = {
    choice["key"]: bool(choice["initial"])
    for choice in all_choices
}

state = {"applied": False, "selected": set()}
visible_keys = []

form = WF.Form()
form.Text = "Attached Detail Group Manager - " + view.Name
form.Size = SD.Size(900, 680)
form.MinimumSize = SD.Size(650, 480)
form.StartPosition = WF.FormStartPosition.CenterScreen
form.FormBorderStyle = WF.FormBorderStyle.Sizable
form.MaximizeBox = True
form.MinimizeBox = False
form.TopMost = True
form.AutoScaleMode = WF.AutoScaleMode.Font

# Title
title = WF.Label()
title.Text = "Attached Detail Groups"
title.Font = SD.Font("Segoe UI", 13, SD.FontStyle.Bold)
title.Location = SD.Point(20, 15)
title.Size = SD.Size(780, 30)
form.Controls.Add(title)

# Description
description = WF.Label()
description.Text = "Choose which attached Detail Groups should be visible."
description.Location = SD.Point(20, 50)
description.Size = SD.Size(800, 22)
form.Controls.Add(description)

instructions = WF.Label()
instructions.Text = "Checked = SHOW     |     Unchecked = HIDE     |     Search does not reset selections."
instructions.Location = SD.Point(20, 76)
instructions.Size = SD.Size(840, 22)
instructions.ForeColor = SD.Color.DimGray
form.Controls.Add(instructions)

# Search bar
search_label = WF.Label()
search_label.Text = "Search:"
search_label.Location = SD.Point(20, 111)
search_label.Size = SD.Size(60, 25)
search_label.TextAlign = SD.ContentAlignment.MiddleLeft
form.Controls.Add(search_label)

search_box = WF.TextBox()
search_box.Location = SD.Point(82, 108)
search_box.Size = SD.Size(620, 25)
search_box.Anchor = WF.AnchorStyles.Top | WF.AnchorStyles.Left | WF.AnchorStyles.Right
search_box.Font = SD.Font("Segoe UI", 10)
form.Controls.Add(search_box)

counter_label = WF.Label()
counter_label.Location = SD.Point(710, 108)
counter_label.Size = SD.Size(150, 25)
counter_label.Anchor = WF.AnchorStyles.Top | WF.AnchorStyles.Right
counter_label.TextAlign = SD.ContentAlignment.MiddleRight
counter_label.ForeColor = SD.Color.DimGray
form.Controls.Add(counter_label)

# Scrollable Model Group sections
list_panel = WF.Panel()
list_panel.Location = SD.Point(20, 145)
list_panel.Size = SD.Size(840, 375)
list_panel.Anchor = (
    WF.AnchorStyles.Top |
    WF.AnchorStyles.Bottom |
    WF.AnchorStyles.Left |
    WF.AnchorStyles.Right
)
list_panel.AutoScroll = True
list_panel.BorderStyle = WF.BorderStyle.FixedSingle
form.Controls.Add(list_panel)


def make_checkbox_handler(choice_key):
    def on_checked_changed(sender, args):
        selection_state[choice_key] = bool(sender.Checked)
    return on_checked_changed


def refresh_list(sender=None, args=None):
    query = search_box.Text.strip().lower()
    visible_keys[:] = []

    list_panel.SuspendLayout()
    try:
        # Dispose old controls before rebuilding the filtered list.
        for control in list(list_panel.Controls):
            control.Dispose()
        list_panel.Controls.Clear()

        # Rows are rebuilt after the form has been DPI-scaled, so every
        # measurement goes through qol_ui.px (design pixels -> real pixels).
        s = lambda value: qol_ui.px(list_panel, value)
        y = s(8)
        visible_count = 0
        panel_width = max(s(300), list_panel.ClientSize.Width - s(30))

        for model_id, model_data in sorted_model_groups:
            model_name = model_data["name"]
            filtered_choices = []

            for choice in model_data["choices"]:
                searchable = (choice["detail_name"] + " " + choice["model_name"]).lower()
                if not query or query in searchable:
                    filtered_choices.append(choice)

            if not filtered_choices:
                continue

            visible_count += len(filtered_choices)

            section = WF.GroupBox()
            section.Text = model_name
            section.Font = SD.Font("Segoe UI", 9, SD.FontStyle.Bold)
            section.Location = SD.Point(s(8), y)
            section.Width = panel_width
            section.Height = s(32) + len(filtered_choices) * s(27)
            section.Anchor = WF.AnchorStyles.Top | WF.AnchorStyles.Left | WF.AnchorStyles.Right

            item_y = s(25)
            for choice in filtered_choices:
                checkbox = WF.CheckBox()
                checkbox.Text = choice["detail_name"]
                checkbox.Location = SD.Point(s(12), item_y)
                checkbox.Size = SD.Size(max(s(200), panel_width - s(35)), s(24))
                checkbox.Anchor = WF.AnchorStyles.Top | WF.AnchorStyles.Left | WF.AnchorStyles.Right
                checkbox.Font = SD.Font("Segoe UI", 9)
                checkbox.AutoEllipsis = True
                checkbox.Checked = bool(selection_state.get(choice["key"], False))
                checkbox.CheckedChanged += make_checkbox_handler(choice["key"])
                section.Controls.Add(checkbox)

                visible_keys.append(choice["key"])
                item_y += s(27)

            list_panel.Controls.Add(section)
            qol_ui.style_tree(section)
            y += section.Height + s(9)

        counter_label.Text = "{} of {} detail groups".format(visible_count, len(all_choices))
    finally:
        list_panel.ResumeLayout(True)


# Search event
def on_search_changed(sender, args):
    refresh_list()


search_box.TextChanged += on_search_changed

# Select All filtered
select_all = WF.Button()
select_all.Text = "Select All"
select_all.Location = SD.Point(20, 540)
select_all.Size = SD.Size(110, 32)
select_all.Anchor = WF.AnchorStyles.Bottom | WF.AnchorStyles.Left


def on_select_all(sender, args):
    for key in visible_keys:
        selection_state[key] = True
    refresh_list()


select_all.Click += on_select_all
form.Controls.Add(select_all)

# Select None filtered
select_none = WF.Button()
select_none.Text = "Select None"
select_none.Location = SD.Point(140, 540)
select_none.Size = SD.Size(110, 32)
select_none.Anchor = WF.AnchorStyles.Bottom | WF.AnchorStyles.Left


def on_select_none(sender, args):
    for key in visible_keys:
        selection_state[key] = False
    refresh_list()


select_none.Click += on_select_none
form.Controls.Add(select_none)

# Cancel
cancel_button = WF.Button()
cancel_button.Text = "Cancel"
cancel_button.Location = SD.Point(640, 540)
cancel_button.Size = SD.Size(100, 32)
cancel_button.Anchor = WF.AnchorStyles.Bottom | WF.AnchorStyles.Right


def on_cancel(sender, args):
    state["applied"] = False
    form.Close()


cancel_button.Click += on_cancel
form.Controls.Add(cancel_button)

# Apply
apply_button = WF.Button()
apply_button.Text = "Apply"
apply_button.Location = SD.Point(750, 540)
apply_button.Size = SD.Size(110, 32)
apply_button.Anchor = WF.AnchorStyles.Bottom | WF.AnchorStyles.Right


def on_apply(sender, args):
    state["selected"] = set(
        key for key, checked in selection_state.items() if checked
    )
    state["applied"] = True
    form.Close()


apply_button.Click += on_apply
form.Controls.Add(apply_button)
form.AcceptButton = apply_button
form.CancelButton = cancel_button

# Initial list and modal dialog
refresh_list()
qol_ui.style_form(form)
form.ShowDialog()


# -----------------------------------------------------------------------------
# APPLY VISIBILITY CHANGES
# -----------------------------------------------------------------------------
if not state["applied"]:
    raise SystemExit

selected_keys = state["selected"]
operations = []

for choice in all_choices:
    should_show = choice["key"] in selected_keys

    for group in choice["instances"]:
        currently_shown = choice["detail_key"] in get_shown_ids(group, view)
        if currently_shown == should_show:
            continue

        operations.append({
            "group": group,
            "choice": choice,
            "show": should_show,
        })

if not operations:
    raise SystemExit

# Use one main Revit transaction and an individual SubTransaction per
# Model Group instance / Detail Group change so a failed operation does not
# prevent other requested changes from being applied.
transaction = DB.Transaction(doc, "Attached Detail Group Visibility")
error_messages = []

try:
    transaction.Start()

    for operation in operations:
        group = operation["group"]
        choice = operation["choice"]
        detail_id = choice["detail_id"]
        subtransaction = DB.SubTransaction(doc)

        try:
            subtransaction.Start()

            if operation["show"]:
                group.ShowAttachedDetailGroups(view, detail_id)
            else:
                group.HideAttachedDetailGroups(view, detail_id)

            subtransaction.Commit()

        except Exception as ex:
            try:
                subtransaction.RollBack()
            except Exception:
                pass

            error_messages.append(
                "{} | {} | {}".format(
                    choice["model_name"],
                    choice["detail_name"],
                    str(ex),
                )
            )

    doc.Regenerate()
    transaction.Commit()

except Exception as ex:
    try:
        if transaction.GetStatus() == DB.TransactionStatus.Started:
            transaction.RollBack()
    except Exception:
        pass

    show_error(
        "Attached Groups Selector",
        "The visibility changes could not be completed.\n\n" + str(ex),
    )
    raise

# Do not show a success report. Only notify the user if one or more requested
# visibility changes failed.
if error_messages:
    details = "\n".join("• " + item for item in error_messages[:12])
    if len(error_messages) > 12:
        details += "\n... and {} more error(s).".format(len(error_messages) - 12)

    show_error(
        "Attached Groups Selector - Some Changes Failed",
        "{} visibility change(s) could not be applied.\n\n{}".format(
            len(error_messages),
            details,
        ),
    )
