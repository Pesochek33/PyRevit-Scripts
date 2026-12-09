#! python3
# -*- coding: utf-8 -*-
"""Revit Link Visibility Manager

Opens a dialog to control Revit links PER VIEW on sheets:
  - pick a sheet (or all listed sheets) and one or more views
  - show / hide each Revit link in the selected views
  - set "By Host View" or a specific view of the linked model
  - nothing is changed until you click Apply Changes (one undo step)

Extras:
  - sheet search box, and an "[ All listed sheets ]" entry
  - link filter box
  - "Copy 1st View to Others": make views match the top selected view
  - warns before discarding queued changes
  - [T] marks views that have a view template
  - shows unloaded / missing links
"""

__title__ = "Link\nManager"
__author__ = ""

import traceback

import clr
clr.AddReference("RevitAPI")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    FilteredElementCollector, ViewSheet, Viewport, View, ViewType,
    RevitLinkInstance, LinkVisibility, RevitLinkGraphicsSettings,
    ExternalFileUtils, ModelPathUtils, ElementId, Transaction
)
from System.Windows.Forms import (
    Form, Label, ComboBox, ComboBoxStyle, ListBox, CheckedListBox, TextBox,
    Button, GroupBox, AnchorStyles, FormStartPosition, FormBorderStyle,
    DialogResult, CheckState, FlatStyle, CheckBox, MessageBox,
    MessageBoxButtons, MessageBoxIcon, SelectionMode, CheckBoxRenderer
)
from System.Windows.Forms.VisualStyles import CheckBoxState
from System.Drawing import Point, Size, Font, FontStyle, Color, Rectangle

from pyrevit import forms, script

doc = __revit__.ActiveUIDocument.Document

if doc.IsFamilyDocument:
    forms.alert("Open a project (not a family) and run again.",
                title="Link Manager", exitscript=True)

APP_TITLE = "Revit Link Visibility Manager"


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------
def element_id_value(element_id):
    """Stable integer key from an ElementId across Revit versions."""
    try:
        return int(element_id.Value)
    except Exception:
        return int(element_id.IntegerValue)


def get_sheet_display_name(sheet):
    try:
        return "{} - {}".format(sheet.SheetNumber, sheet.Name)
    except Exception:
        return sheet.Name


def has_view_template(view):
    try:
        return element_id_value(view.ViewTemplateId) != -1
    except Exception:
        return False


def get_external_file_name(link_type_id):
    """External RVT file name, including unloaded / cloud links."""
    try:
        external_ref = ExternalFileUtils.GetExternalFileReference(doc, link_type_id)
        model_path = external_ref.GetPath()
        visible_path = ModelPathUtils.ConvertModelPathToUserVisiblePath(model_path)
        if visible_path:
            normalized = str(visible_path).replace("\\", "/")
            return normalized.split("/")[-1]
    except Exception:
        pass
    return None


def link_status_text(link_type):
    """None if loaded, otherwise the status (Unloaded, NotFound ...)."""
    try:
        status = str(link_type.GetLinkedFileStatus())
        if status != "Loaded":
            return status
    except Exception:
        pass
    return None


def get_link_display_name(link_type, link_type_id, instances, instance_count):
    """File name first, then the Revit link type name."""
    file_name = get_external_file_name(link_type_id)

    if not file_name:
        for instance in instances:
            try:
                linked_doc = instance.GetLinkDocument()
                if linked_doc is not None and linked_doc.Title:
                    file_name = str(linked_doc.Title)
                    break
            except Exception:
                pass

    try:
        type_name = str(link_type.Name)
    except Exception:
        type_name = "Revit Link"

    if file_name:
        if file_name.lower() == type_name.lower():
            display_name = file_name
        else:
            display_name = "{}  |  {}".format(file_name, type_name)
    else:
        display_name = type_name

    if instance_count > 1:
        display_name += "  [{} instances]".format(instance_count)

    status = link_status_text(link_type)
    if status:
        display_name += "  [{}]".format(status)

    return display_name


def get_view_display_name(view, sheet_number=None):
    try:
        label = "{}  |  {}".format(str(view.ViewType), view.Name)
    except Exception:
        label = view.Name
    if sheet_number:
        label = "{}  |  {}".format(sheet_number, label)
    if has_view_template(view):
        label += "  [T]"
    return label


def tokens_of(text):
    try:
        return [t for t in str(text or "").strip().lower().split() if t]
    except Exception:
        return []


def matches_all(tokens, text):
    text = text.lower()
    return all(t in text for t in tokens)


# ---------------------------------------------------------------------
# Collect sheets, viewports and unique linked file types
# ---------------------------------------------------------------------
sheets = list(FilteredElementCollector(doc).OfClass(ViewSheet)
              .WhereElementIsNotElementType().ToElements())
sheets.sort(key=lambda s: (str(s.SheetNumber).lower(), str(s.Name).lower()))

NO_LINK_VIEW_TYPES = (ViewType.Legend, ViewType.DraftingView)

viewports_by_sheet = {}
for viewport in (FilteredElementCollector(doc).OfClass(Viewport)
                 .WhereElementIsNotElementType().ToElements()):
    try:
        sheet_key = element_id_value(viewport.SheetId)
        view = doc.GetElement(viewport.ViewId)
        if view is None or view.IsTemplate:
            continue
        if view.ViewType in NO_LINK_VIEW_TYPES:
            continue  # legends / drafting views cannot show linked models
        viewports_by_sheet.setdefault(sheet_key, []).append(view)
    except Exception:
        pass

# One row per link TYPE (the Revit Links visibility row is per type)
link_type_info = {}
for instance in (FilteredElementCollector(doc).OfClass(RevitLinkInstance)
                 .WhereElementIsNotElementType().ToElements()):
    try:
        type_id = instance.GetTypeId()
        type_key = element_id_value(type_id)
        link_type = doc.GetElement(type_id)
        if link_type is None:
            continue
        if type_key not in link_type_info:
            link_type_info[type_key] = {"element": link_type, "count": 0,
                                        "id": type_id, "instances": []}
        link_type_info[type_key]["count"] += 1
        link_type_info[type_key]["instances"].append(instance)
    except Exception:
        pass

link_records = []
for key, info in link_type_info.items():
    linked_doc = None
    for instance in info["instances"]:
        try:
            linked_doc = instance.GetLinkDocument()
            if linked_doc is not None:
                break
        except Exception:
            pass

    linked_views = []
    if linked_doc is not None:
        try:
            linked_views = [
                v for v in FilteredElementCollector(linked_doc).OfClass(View).ToElements()
                if not v.IsTemplate
                and v.ViewType not in (ViewType.DrawingSheet, ViewType.Schedule)
            ]
            linked_views.sort(key=lambda v: (str(v.Name).lower(), str(v.ViewType).lower()))
        except Exception:
            linked_views = []

    link_records.append({
        "key": key,
        "id": info["id"],
        "element": info["element"],
        "count": info["count"],
        "instances": info["instances"],
        "linked_doc": linked_doc,
        "linked_views": linked_views,
        "display": get_link_display_name(
            info["element"], info["id"], info["instances"], info["count"]),
    })
link_records.sort(key=lambda x: x["display"].lower())

link_record_by_key = {r["key"]: r for r in link_records}

views_by_sheet_key = {}
view_ref_by_key = {}
sheet_number_by_view_key = {}
for sheet in sheets:
    sheet_key = element_id_value(sheet.Id)
    unique_views = {}
    for view in viewports_by_sheet.get(sheet_key, []):
        unique_views[element_id_value(view.Id)] = view
    view_list = list(unique_views.values())
    view_list.sort(key=lambda v: (str(v.Name).lower(), element_id_value(v.Id)))
    views_by_sheet_key[sheet_key] = view_list
    for view in view_list:
        vk = element_id_value(view.Id)
        view_ref_by_key[vk] = view
        sheet_number_by_view_key.setdefault(vk, str(sheet.SheetNumber))

if not link_records:
    forms.alert("This project has no Revit links.", title="Link Manager",
                exitscript=True)

# ---------------------------------------------------------------------
# UI state. Choices are queued until Apply is pressed.
# pending[viewKey][linkKey] = (linkTypeId, visible_bool)
# pending_link_views[viewKey][linkKey] = (linkTypeId, mode, linkedViewId)
# ---------------------------------------------------------------------
pending = {}
pending_link_views = {}
current_views = []            # selected host views
current_view_items = []       # views listed in the views list box
current_link_keys = []        # links displayed (after filters)
current_link_view_choices = []
sheet_choices = [None]        # index 0 = all listed sheets
loading_links = {"value": False}
suppress_view_events = {"value": False}
# A CheckedListBox raises ItemCheck when the row is clicked, not only the
# glyph. Track the mouse-down hit area so only the glyph changes visibility.
mouse_check_state = {"pending": False, "allowed": False, "index": -1}


def pending_count():
    return (sum(len(v) for v in pending.values())
            + sum(len(v) for v in pending_link_views.values()))


# ---------------------------------------------------------------------
# Build the dialog
# ---------------------------------------------------------------------
form = Form()
form.Text = APP_TITLE
form.StartPosition = FormStartPosition.CenterScreen
form.FormBorderStyle = FormBorderStyle.Sizable
form.MinimizeBox = False
form.MaximizeBox = True
form.ClientSize = Size(1080, 745)
form.MinimumSize = Size(960, 700)
form.BackColor = Color.White

header = Label()
header.Text = "Choose a sheet, select one or more views (Ctrl/Shift-click), then set link visibility for those views."
header.Location = Point(18, 14)
header.Size = Size(1010, 28)
header.Font = Font("Segoe UI", 10, FontStyle.Bold)
form.Controls.Add(header)

sheet_label = Label()
sheet_label.Text = "1. Select sheet   (type in the box on the left to filter sheets by number or name)"
sheet_label.Location = Point(20, 52)
sheet_label.Size = Size(900, 22)
sheet_label.Font = Font("Segoe UI", 9, FontStyle.Bold)
form.Controls.Add(sheet_label)

sheet_search = TextBox()
sheet_search.Location = Point(20, 78)
sheet_search.Size = Size(250, 24)
form.Controls.Add(sheet_search)

sheet_combo = ComboBox()
sheet_combo.Location = Point(280, 78)
sheet_combo.Size = Size(755, 28)
sheet_combo.DropDownStyle = ComboBoxStyle.DropDownList
sheet_combo.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right
form.Controls.Add(sheet_combo)

views_group = GroupBox()
views_group.Text = "2. Select views (Ctrl/Shift-click)   [T] = has view template"
views_group.Location = Point(20, 120)
views_group.Size = Size(340, 475)
views_group.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left
form.Controls.Add(views_group)

views_list = ListBox()
views_list.Location = Point(12, 25)
views_list.Size = Size(314, 365)
views_list.SelectionMode = SelectionMode.MultiExtended
views_list.HorizontalScrollbar = True
views_list.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right
views_group.Controls.Add(views_list)

select_all_views_button = Button()
select_all_views_button.Text = "Select All"
select_all_views_button.Location = Point(12, 405)
select_all_views_button.Size = Size(145, 30)
select_all_views_button.Anchor = AnchorStyles.Bottom | AnchorStyles.Left
views_group.Controls.Add(select_all_views_button)

clear_views_button = Button()
clear_views_button.Text = "Clear Selection"
clear_views_button.Location = Point(169, 405)
clear_views_button.Size = Size(145, 30)
clear_views_button.Anchor = AnchorStyles.Bottom | AnchorStyles.Left
views_group.Controls.Add(clear_views_button)

links_group = GroupBox()
links_group.Text = "3. Revit links for selected view(s)  |  Checked = Visible"
links_group.Location = Point(375, 120)
links_group.Size = Size(660, 475)
links_group.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right
form.Controls.Add(links_group)

show_hidden_links_checkbox = CheckBox()
show_hidden_links_checkbox.Text = "Show links hidden in ALL selected views"
show_hidden_links_checkbox.Location = Point(12, 23)
show_hidden_links_checkbox.Size = Size(330, 22)
show_hidden_links_checkbox.Checked = False
links_group.Controls.Add(show_hidden_links_checkbox)

link_filter_label = Label()
link_filter_label.Text = "Filter links:"
link_filter_label.Location = Point(350, 26)
link_filter_label.Size = Size(70, 18)
link_filter_label.Anchor = AnchorStyles.Top | AnchorStyles.Right
links_group.Controls.Add(link_filter_label)

link_filter = TextBox()
link_filter.Location = Point(422, 21)
link_filter.Size = Size(226, 24)
link_filter.Anchor = AnchorStyles.Top | AnchorStyles.Right
links_group.Controls.Add(link_filter)

links_list = CheckedListBox()
links_list.Location = Point(12, 49)
links_list.Size = Size(636, 245)
links_list.CheckOnClick = False
links_list.HorizontalScrollbar = True
links_list.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right
links_group.Controls.Add(links_list)

link_view_label = Label()
link_view_label.Text = "Use this view from the linked RVT (source view):"
link_view_label.Location = Point(12, 302)
link_view_label.Size = Size(430, 20)
link_view_label.Font = Font("Segoe UI", 8, FontStyle.Bold)
link_view_label.Anchor = AnchorStyles.Bottom | AnchorStyles.Left
links_group.Controls.Add(link_view_label)

link_view_search_label = Label()
link_view_search_label.Text = "Search linked views (all words, any order; case-insensitive):"
link_view_search_label.Location = Point(12, 325)
link_view_search_label.Size = Size(636, 17)
link_view_search_label.Font = Font("Segoe UI", 8)
link_view_search_label.Anchor = AnchorStyles.Bottom | AnchorStyles.Left
links_group.Controls.Add(link_view_search_label)

link_view_search = TextBox()
link_view_search.Location = Point(12, 344)
link_view_search.Size = Size(636, 24)
link_view_search.Anchor = AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right
links_group.Controls.Add(link_view_search)

link_view_combo = ComboBox()
link_view_combo.Location = Point(12, 375)
link_view_combo.Size = Size(430, 26)
link_view_combo.DropDownStyle = ComboBoxStyle.DropDownList
link_view_combo.Anchor = AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right
links_group.Controls.Add(link_view_combo)

set_link_view_button = Button()
set_link_view_button.Text = "Set for Selected Views"
set_link_view_button.Location = Point(450, 374)
set_link_view_button.Size = Size(198, 28)
set_link_view_button.Anchor = AnchorStyles.Bottom | AnchorStyles.Right
links_group.Controls.Add(set_link_view_button)


def make_button(text, x, width):
    b = Button()
    b.Text = text
    b.Location = Point(x, 420)
    b.Size = Size(width, 30)
    b.Anchor = AnchorStyles.Bottom | AnchorStyles.Left
    links_group.Controls.Add(b)
    return b


show_all_button = make_button("Show All", 12, 85)
hide_all_button = make_button("Hide All", 105, 85)
keep_checked_button = make_button("Keep Checked Only", 198, 135)
reset_view_button = make_button("Reset Views", 341, 130)
copy_first_button = make_button("Copy 1st View to Others", 479, 167)

status_label = Label()
status_label.Text = "Select a sheet to see its placed views."
status_label.Location = Point(22, 605)
status_label.Size = Size(1010, 42)
status_label.Anchor = AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right
status_label.Font = Font("Segoe UI", 9)
form.Controls.Add(status_label)

footer_note = Label()
footer_note.Text = ("Choices are remembered per view until you click Apply Changes. "
                    "Links are not unloaded. Apply is one undo step.")
footer_note.Location = Point(22, 648)
footer_note.Size = Size(1010, 24)
footer_note.Anchor = AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right
footer_note.ForeColor = Color.DimGray
form.Controls.Add(footer_note)

pending_label = Label()
pending_label.Text = "No pending changes."
pending_label.Location = Point(22, 698)
pending_label.Size = Size(700, 24)
pending_label.Anchor = AnchorStyles.Bottom | AnchorStyles.Left
pending_label.Font = Font("Segoe UI", 9, FontStyle.Bold)
form.Controls.Add(pending_label)

apply_button = Button()
apply_button.Text = "Apply Changes"
apply_button.Location = Point(850, 696)
apply_button.Size = Size(185, 36)
apply_button.Anchor = AnchorStyles.Bottom | AnchorStyles.Right
apply_button.DialogResult = DialogResult.OK
apply_button.Font = Font("Segoe UI", 9, FontStyle.Bold)
apply_button.BackColor = Color.FromArgb(225, 239, 255)
apply_button.FlatStyle = FlatStyle.Standard
form.Controls.Add(apply_button)

cancel_button = Button()
cancel_button.Text = "Cancel"
cancel_button.Location = Point(750, 696)
cancel_button.Size = Size(90, 36)
cancel_button.Anchor = AnchorStyles.Bottom | AnchorStyles.Right
cancel_button.DialogResult = DialogResult.Cancel
form.Controls.Add(cancel_button)

form.AcceptButton = apply_button
form.CancelButton = cancel_button


def refresh_pending_label():
    n_vis = sum(len(v) for v in pending.values())
    n_set = sum(len(v) for v in pending_link_views.values())
    if n_vis + n_set == 0:
        pending_label.Text = "No pending changes."
    else:
        pending_label.Text = "Pending: {} visibility change(s), {} source-view setting(s) in {} view(s).".format(
            n_vis, n_set, len(set(list(pending.keys()) + list(pending_link_views.keys()))))


# ---------------------------------------------------------------------
# State readers
# ---------------------------------------------------------------------
def get_link_visibility_state(view, link_key, record):
    """visible / hidden / mixed for all instances of one linked file."""
    view_key = element_id_value(view.Id)
    view_pending = pending.get(view_key, {})
    if link_key in view_pending:
        return "visible" if bool(view_pending[link_key][1]) else "hidden"

    instance_states = []
    for instance in record.get("instances", []):
        try:
            instance_states.append(not bool(instance.IsHidden(view)))
        except Exception:
            instance_states.append(True)

    if not instance_states or all(instance_states):
        return "visible"
    if not any(instance_states):
        return "hidden"
    return "mixed"


def get_current_link_view_setting(view, record):
    """Current By Host View / By Linked View override for one link."""
    try:
        settings = view.GetLinkOverrides(record["id"])
        if settings is not None and settings.LinkVisibilityType == LinkVisibility.ByLinkView:
            return ("ByLinkView", settings.LinkedViewId)
    except Exception:
        pass
    return ("ByHostView", ElementId.InvalidElementId)


def get_desired_link_view_setting(view, link_key, record):
    view_key = element_id_value(view.Id)
    queued = pending_link_views.get(view_key, {})
    if link_key in queued:
        return (queued[link_key][1], queued[link_key][2])
    return get_current_link_view_setting(view, record)


# ---------------------------------------------------------------------
# Linked-view dropdown
# ---------------------------------------------------------------------
def load_link_view_control():
    link_view_combo.Items.Clear()
    current_link_view_choices[:] = []

    selected_index = links_list.SelectedIndex
    if selected_index < 0 or selected_index >= len(current_link_keys):
        link_view_combo.Enabled = False
        set_link_view_button.Enabled = False
        link_view_combo.Items.Add("Select a link above first")
        link_view_combo.SelectedIndex = 0
        return

    link_key = current_link_keys[selected_index]
    record = link_record_by_key.get(link_key)
    if record is None:
        link_view_combo.Enabled = False
        set_link_view_button.Enabled = False
        return

    all_linked_views = record.get("linked_views", [])
    if not all_linked_views:
        link_view_combo.Items.Add("Linked model is unloaded / has no eligible views")
        link_view_combo.SelectedIndex = 0
        link_view_combo.Enabled = False
        set_link_view_button.Enabled = False
        return

    link_view_combo.Items.Add("By Host View")
    current_link_view_choices.append(("ByHostView", ElementId.InvalidElementId))
    link_view_combo.Items.Add("-- Mixed / choose a linked view --")
    current_link_view_choices.append((None, None))

    search_tokens = tokens_of(link_view_search.Text)
    matched = 0
    for linked_view in all_linked_views:
        try:
            label = "{}  |  {}".format(str(linked_view.ViewType), str(linked_view.Name))
            if matches_all(search_tokens, str(linked_view.Name)):
                link_view_combo.Items.Add(label)
                current_link_view_choices.append(("ByLinkView", linked_view.Id))
                matched += 1
        except Exception:
            pass

    if matched == 0:
        link_view_combo.Items.Add("-- No linked views match the search --")
        current_link_view_choices.append((None, None))

    link_view_combo.Enabled = True
    set_link_view_button.Enabled = True

    states = [get_desired_link_view_setting(v, link_key, record) for v in current_views]
    if states and all(s[0] == "ByHostView" for s in states):
        link_view_combo.SelectedIndex = 0
    elif states and all(
            s[0] == "ByLinkView"
            and element_id_value(s[1]) == element_id_value(states[0][1])
            for s in states):
        target_id = element_id_value(states[0][1])
        selected = 1
        for idx, choice in enumerate(current_link_view_choices):
            if choice[0] == "ByLinkView" and element_id_value(choice[1]) == target_id:
                selected = idx
                break
        link_view_combo.SelectedIndex = selected
    else:
        link_view_combo.SelectedIndex = 1


# ---------------------------------------------------------------------
# Link list
# ---------------------------------------------------------------------
def load_links_for_views(selected_views):
    """Aggregate link states across selected views, applying the filters."""
    loading_links["value"] = True
    links_list.Items.Clear()
    current_link_keys[:] = []
    current_views[:] = list(selected_views)

    if not current_views:
        loading_links["value"] = False
        load_link_view_control()
        links_group.Text = "3. Revit links for selected view(s)"
        status_label.Text = "Select one or more views to configure their Revit links."
        return

    filter_tokens = tokens_of(link_filter.Text)
    hidden_filtered_count = 0
    text_filtered_count = 0

    for record in link_records:
        link_key = record["key"]

        if filter_tokens and not matches_all(filter_tokens, record["display"]):
            text_filtered_count += 1
            continue

        states = [get_link_visibility_state(v, link_key, record) for v in current_views]

        # Omit a link only when every placement is hidden in every selected view
        if (not show_hidden_links_checkbox.Checked) and all(s == "hidden" for s in states):
            hidden_filtered_count += 1
            continue

        if all(s == "visible" for s in states):
            visual_state = CheckState.Checked
        elif all(s == "hidden" for s in states):
            visual_state = CheckState.Unchecked
        else:
            visual_state = CheckState.Indeterminate

        links_list.Items.Add(record["display"])
        links_list.SetItemCheckState(links_list.Items.Count - 1, visual_state)
        current_link_keys.append(link_key)

    if len(current_views) == 1:
        links_group.Text = "3. Revit links for: {}  |  Checked = Visible".format(current_views[0].Name)
    else:
        links_group.Text = "3. Revit links for {} selected views  |  Mixed = different visibility".format(len(current_views))

    loading_links["value"] = False
    load_link_view_control()

    templated = [v.Name for v in current_views if has_view_template(v)]
    if not current_link_keys:
        status_label.Text = ("No links to show. Links hidden in all selected views are filtered out - "
                             "tick 'Show links hidden in ALL selected views' to list them.")
    else:
        status_label.Text = ("{} view(s) selected. {} link(s) hidden everywhere, {} excluded by the filter. "
                             "Select a link row to choose By Host View or a linked-model view.".format(
                                 len(current_views), hidden_filtered_count, text_filtered_count))
    if templated:
        status_label.Text += "  Note: {} selected view(s) have a view template; it may block link settings.".format(len(templated))


# ---------------------------------------------------------------------
# Sheets / views
# ---------------------------------------------------------------------
def populate_sheets():
    tokens = tokens_of(sheet_search.Text)
    sheet_choices[:] = [None]
    for sheet in sheets:
        if matches_all(tokens, get_sheet_display_name(sheet)):
            sheet_choices.append(sheet)

    sheet_combo.Items.Clear()
    sheet_combo.Items.Add("[ All {} listed sheet(s) ]".format(len(sheet_choices) - 1))
    for sheet in sheet_choices[1:]:
        sheet_combo.Items.Add(get_sheet_display_name(sheet))

    if len(sheet_choices) > 1:
        sheet_combo.SelectedIndex = 1
    else:
        sheet_combo.SelectedIndex = 0


def on_sheet_changed(sender, args):
    suppress_view_events["value"] = True
    views_list.Items.Clear()
    current_view_items[:] = []
    load_links_for_views([])

    index = sheet_combo.SelectedIndex
    if index < 0 or index >= len(sheet_choices):
        suppress_view_events["value"] = False
        status_label.Text = "Select a sheet to see its placed views."
        return

    if index == 0:
        # all listed sheets: unique views, labelled with the sheet number
        unique = {}
        for sheet in sheet_choices[1:]:
            for view in views_by_sheet_key.get(element_id_value(sheet.Id), []):
                unique.setdefault(element_id_value(view.Id),
                                  (str(sheet.SheetNumber), view))
        ordered = sorted(unique.values(),
                         key=lambda t: (t[0].lower(), str(t[1].Name).lower()))
        for sheet_number, view in ordered:
            current_view_items.append(view)
            views_list.Items.Add(get_view_display_name(view, sheet_number))
    else:
        sheet = sheet_choices[index]
        for view in views_by_sheet_key.get(element_id_value(sheet.Id), []):
            current_view_items.append(view)
            views_list.Items.Add(get_view_display_name(view))

    suppress_view_events["value"] = False

    if views_list.Items.Count > 0:
        if index != 0:
            views_list.SetSelected(0, True)
            on_view_selection_changed(None, None)
        else:
            status_label.Text = ("{} view(s) from {} sheet(s). Select views, or click Select All."
                                 .format(views_list.Items.Count, len(sheet_choices) - 1))
    else:
        status_label.Text = "No linkable views are placed on the selected sheet(s). Schedules, legends and drafting views are not listed."


def on_view_selection_changed(sender, args):
    if suppress_view_events["value"]:
        return
    selected_views = []
    for selected_index in views_list.SelectedIndices:
        i = int(selected_index)
        if 0 <= i < len(current_view_items):
            selected_views.append(current_view_items[i])
    load_links_for_views(selected_views)


def select_all_views(sender, args):
    suppress_view_events["value"] = True
    for i in range(views_list.Items.Count):
        views_list.SetSelected(i, True)
    suppress_view_events["value"] = False
    on_view_selection_changed(None, None)


def clear_view_selection(sender, args):
    suppress_view_events["value"] = True
    views_list.ClearSelected()
    suppress_view_events["value"] = False
    load_links_for_views([])


def on_sheet_search_changed(sender, args):
    populate_sheets()


def on_filters_changed(sender, args):
    load_links_for_views(list(current_views))


def on_link_selected(sender, args):
    load_link_view_control()


def on_link_view_search_changed(sender, args):
    load_link_view_control()


# ---------------------------------------------------------------------
# Queue changes
# ---------------------------------------------------------------------
def on_set_link_view(sender, args):
    if not current_views:
        return
    selected_index = links_list.SelectedIndex
    if selected_index < 0 or selected_index >= len(current_link_keys):
        status_label.Text = "Select one link row before assigning a linked-model view."
        return
    choice_index = link_view_combo.SelectedIndex
    if choice_index < 0 or choice_index >= len(current_link_view_choices):
        return
    mode, linked_view_id = current_link_view_choices[choice_index]
    if mode is None:
        status_label.Text = "Choose By Host View or a specific linked-model view."
        return

    link_key = current_link_keys[selected_index]
    record = link_record_by_key.get(link_key)
    if record is None:
        return

    for view in current_views:
        view_key = element_id_value(view.Id)
        pending_link_views.setdefault(view_key, {})[link_key] = (record["id"], mode, linked_view_id)

    if mode == "ByHostView":
        description = "By Host View"
    else:
        description = next((v.Name for v in record.get("linked_views", [])
                            if element_id_value(v.Id) == element_id_value(linked_view_id)),
                           "Selected linked view")
    status_label.Text = "Pending: {} will use {} in {} host view(s). Click Apply Changes to commit.".format(
        record["display"], description, len(current_views))
    refresh_pending_label()


def get_link_checkbox_bounds(index):
    """Checkbox glyph rectangle for one CheckedListBox item."""
    item_rect = links_list.GetItemRectangle(index)
    glyph_width = 16
    glyph_height = 16
    graphics = None
    try:
        graphics = links_list.CreateGraphics()
        glyph_size = CheckBoxRenderer.GetGlyphSize(graphics, CheckBoxState.UncheckedNormal)
        glyph_width = int(glyph_size.Width)
        glyph_height = int(glyph_size.Height)
    except Exception:
        pass
    finally:
        if graphics is not None:
            try:
                graphics.Dispose()
            except Exception:
                pass
    checkbox_x = item_rect.Left + 2
    checkbox_y = item_rect.Top + max(0, (item_rect.Height - glyph_height) // 2)
    return Rectangle(checkbox_x, checkbox_y, glyph_width, glyph_height)


def on_link_mouse_down(sender, args):
    mouse_check_state["pending"] = True
    mouse_check_state["allowed"] = False
    mouse_check_state["index"] = -1
    try:
        index = links_list.IndexFromPoint(args.Location)
        if index < 0 or index >= links_list.Items.Count:
            return
        mouse_check_state["index"] = int(index)
        mouse_check_state["allowed"] = get_link_checkbox_bounds(int(index)).Contains(args.Location)
    except Exception:
        mouse_check_state["allowed"] = False


def on_link_mouse_up(sender, args):
    mouse_check_state["pending"] = False
    mouse_check_state["allowed"] = False
    mouse_check_state["index"] = -1


def on_link_item_check(sender, args):
    if loading_links["value"]:
        return

    # Mouse-initiated check: accept only if the glyph itself was clicked
    if mouse_check_state["pending"]:
        allowed = (mouse_check_state["allowed"]
                   and mouse_check_state["index"] == int(args.Index))
        mouse_check_state["pending"] = False
        mouse_check_state["allowed"] = False
        mouse_check_state["index"] = -1
        if not allowed:
            args.NewValue = args.CurrentValue
            return

    index = args.Index
    if index < 0 or index >= len(current_link_keys):
        return
    link_key = current_link_keys[index]
    record = link_record_by_key.get(link_key)
    if record is None or not current_views:
        return

    desired_visible = (args.NewValue == CheckState.Checked)
    for view in current_views:
        view_key = element_id_value(view.Id)
        pending.setdefault(view_key, {})[link_key] = (record["id"], desired_visible)

    status_label.Text = "Pending: {} set to {} in {} view(s). Click Apply Changes to commit.".format(
        record["display"], "visible" if desired_visible else "hidden", len(current_views))
    refresh_pending_label()


def set_all_links(visible):
    for i in range(links_list.Items.Count):
        links_list.SetItemChecked(i, bool(visible))


def on_keep_checked_only(sender, args):
    if not current_views:
        return
    for view in current_views:
        view_key = element_id_value(view.Id)
        states = pending.setdefault(view_key, {})
        for index, link_key in enumerate(current_link_keys):
            record = link_record_by_key[link_key]
            states[link_key] = (record["id"],
                                links_list.GetItemCheckState(index) == CheckState.Checked)
    views_to_reload = list(current_views)
    load_links_for_views(views_to_reload)
    status_label.Text = ("Keep Checked Only queued for {} view(s): fully checked links stay visible; "
                         "mixed and unchecked links are hidden.".format(len(views_to_reload)))
    refresh_pending_label()


def on_reset_views(sender, args):
    if not current_views:
        return
    for view in current_views:
        view_key = element_id_value(view.Id)
        pending.pop(view_key, None)
        pending_link_views.pop(view_key, None)
    views_to_reload = list(current_views)
    load_links_for_views(views_to_reload)
    status_label.Text = "Pending changes discarded for {} view(s). Current Revit state reloaded.".format(
        len(views_to_reload))
    refresh_pending_label()


def on_copy_first(sender, args):
    """Queue the first selected view's link settings for all other selected views."""
    if len(current_views) < 2:
        status_label.Text = "Select at least two views. The top-most selected view is the source."
        return
    source = current_views[0]
    queued = 0
    for record in link_records:
        link_key = record["key"]
        state = get_link_visibility_state(source, link_key, record)
        setting = get_desired_link_view_setting(source, link_key, record)
        for target in current_views[1:]:
            view_key = element_id_value(target.Id)
            if state != "mixed":
                pending.setdefault(view_key, {})[link_key] = (record["id"], state == "visible")
            pending_link_views.setdefault(view_key, {})[link_key] = (record["id"], setting[0], setting[1])
            queued += 1
    others = len(current_views) - 1
    load_links_for_views(list(current_views))
    status_label.Text = "Copied the link settings of '{}' to {} other view(s). Click Apply Changes to commit.".format(
        source.Name, others)
    refresh_pending_label()


def on_form_closing(sender, args):
    # Applying sets DialogResult.OK before closing; anything else is a cancel
    if form.DialogResult == DialogResult.OK:
        return
    n = pending_count()
    if n:
        answer = MessageBox.Show(
            "Discard {} queued change(s) without applying them?".format(n),
            APP_TITLE, MessageBoxButtons.YesNo, MessageBoxIcon.Question)
        if answer != DialogResult.Yes:
            args.Cancel = True


# ---------------------------------------------------------------------
# Wire events and show the dialog
# ---------------------------------------------------------------------
sheet_search.TextChanged += on_sheet_search_changed
sheet_combo.SelectedIndexChanged += on_sheet_changed
views_list.SelectedIndexChanged += on_view_selection_changed
select_all_views_button.Click += select_all_views
clear_views_button.Click += clear_view_selection
links_list.ItemCheck += on_link_item_check
links_list.MouseDown += on_link_mouse_down
links_list.MouseUp += on_link_mouse_up
links_list.SelectedIndexChanged += on_link_selected
link_filter.TextChanged += on_filters_changed
link_view_search.TextChanged += on_link_view_search_changed
show_hidden_links_checkbox.CheckedChanged += on_filters_changed
set_link_view_button.Click += on_set_link_view
show_all_button.Click += (lambda sender, args: set_all_links(True))
hide_all_button.Click += (lambda sender, args: set_all_links(False))
keep_checked_button.Click += on_keep_checked_only
reset_view_button.Click += on_reset_views
copy_first_button.Click += on_copy_first
form.FormClosing += on_form_closing

if sheets:
    populate_sheets()
else:
    status_label.Text = "No sheets were found in this project."

dialog_result = form.ShowDialog()

if dialog_result != DialogResult.OK:
    pass  # cancelled: nothing changed

elif pending_count() == 0:
    forms.alert("No changes were queued.", title=APP_TITLE)

else:
    # -----------------------------------------------------------------
    # Apply everything in ONE transaction (one undo step)
    # -----------------------------------------------------------------
    vis_changed = []
    set_changed = []
    unchanged = []
    skipped = []
    errors = []

    t = Transaction(doc, "Link visibility manager")
    t.Start()
    try:
        for view_key, link_states in pending.items():
            view = view_ref_by_key.get(view_key)
            if view is None:
                skipped.append("View id {}: no longer exists.".format(view_key))
                continue

            for link_key, state in link_states.items():
                link_id, desired_visible = state
                link_record = link_record_by_key.get(link_key)
                link_name = link_record["display"] if link_record else "Link id {}".format(link_key)
                try:
                    if doc.GetElement(link_id) is None:
                        skipped.append("{} / {}: link type no longer exists.".format(view.Name, link_name))
                        continue

                    instances = link_record.get("instances", []) if link_record else []
                    if not instances:
                        skipped.append("{} / {}: no placed link instance.".format(view.Name, link_name))
                        continue

                    ids_to_change = List[ElementId]()
                    blocked = []
                    for instance in instances:
                        try:
                            instance_hidden = bool(instance.IsHidden(view))
                        except Exception:
                            instance_hidden = False

                        if desired_visible and instance_hidden:
                            ids_to_change.Add(instance.Id)
                        elif (not desired_visible) and (not instance_hidden):
                            try:
                                if instance.CanBeHidden(view):
                                    ids_to_change.Add(instance.Id)
                                else:
                                    blocked.append(element_id_value(instance.Id))
                            except Exception:
                                blocked.append(element_id_value(instance.Id))

                    if ids_to_change.Count > 0:
                        if desired_visible:
                            view.UnhideElements(ids_to_change)
                        else:
                            view.HideElements(ids_to_change)
                        vis_changed.append("{} / {}: {}".format(
                            view.Name, link_name, "ON" if desired_visible else "OFF"))
                    elif blocked:
                        skipped.append("{} / {}: instances {} cannot be hidden in this view.".format(
                            view.Name, link_name, blocked))
                    else:
                        unchanged.append("{} / {}".format(view.Name, link_name))

                    if blocked and ids_to_change.Count > 0:
                        skipped.append("{} / {}: some instances {} could not be hidden.".format(
                            view.Name, link_name, blocked))

                except Exception as link_error:
                    hint = " (view has a view template)" if has_view_template(view) else ""
                    errors.append("{} / {}: {}{}".format(view.Name, link_name, link_error, hint))

        # Linked-model source-view settings (per host view, per link type)
        for view_key, link_settings in pending_link_views.items():
            view = view_ref_by_key.get(view_key)
            if view is None:
                skipped.append("View id {}: no longer exists (source-view setting).".format(view_key))
                continue
            for link_key, state in link_settings.items():
                link_id, mode, linked_view_id = state
                link_record = link_record_by_key.get(link_key)
                link_name = link_record["display"] if link_record else "Link id {}".format(link_key)
                try:
                    settings = RevitLinkGraphicsSettings()
                    if mode == "ByHostView":
                        settings.LinkVisibilityType = LinkVisibility.ByHostView
                    elif mode == "ByLinkView":
                        if linked_view_id is None or element_id_value(linked_view_id) == -1:
                            raise Exception("A valid linked-model view was not selected.")
                        settings.LinkVisibilityType = LinkVisibility.ByLinkView
                        settings.LinkedViewId = linked_view_id
                    else:
                        raise Exception("Unsupported display mode: {}".format(mode))

                    view.SetLinkOverrides(link_id, settings)
                    set_changed.append("{} / {}: {}".format(view.Name, link_name, mode))
                except Exception as setting_error:
                    hint = " (view has a view template)" if has_view_template(view) else ""
                    errors.append("{} / {} (source view): {}{}".format(
                        view.Name, link_name, setting_error, hint))

        doc.Regenerate()
        t.Commit()
    except Exception as transaction_error:
        t.RollBack()
        errors.append("Transaction failed and was rolled back: {}\n{}".format(
            transaction_error, traceback.format_exc()))

    # -----------------------------------------------------------------
    # Result report in the pyRevit output window
    # -----------------------------------------------------------------
    output = script.get_output()
    output.set_title("Link Visibility Manager")

    if errors:
        output.print_md("# Link Visibility Manager - finished with errors")
    elif skipped:
        output.print_md("# Link Visibility Manager - finished with warnings")
    else:
        output.print_md("# Link Visibility Manager - done")

    output.print_md("**Visibility changes applied:** {}  |  "
                    "**Source-view settings applied:** {}  |  "
                    "**Already in requested state:** {}  |  "
                    "**Skipped:** {}  |  **Errors:** {}".format(
                        len(vis_changed), len(set_changed), len(unchanged),
                        len(skipped), len(errors)))
    output.print_md("Applied in one transaction. Use Ctrl+Z in Revit to undo.")

    def section(title, items):
        if items:
            output.print_md("## {} ({})".format(title, len(items)))
            for item in items:
                output.print_md("- " + item)

    section("Errors", errors)
    section("Skipped", skipped)
    section("Visibility changed", vis_changed)
    section("Source-view settings changed", set_changed)
    section("Already in requested state", unchanged)
