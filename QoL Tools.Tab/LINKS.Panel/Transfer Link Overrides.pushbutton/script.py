#! python3
# -*- coding: utf-8 -*-
"""Copy Link Graphics Settings

Copies the Revit Links display settings (By Host View / By Linked View,
view filters, view range, phase, detail level, discipline, ...) of one
linked RVT from a main view to many target views.

Extras: defaults to the active view as the main view, search boxes,
"Copy ALL linked RVTs" option, and a result report in the output window.
"""

__title__ = "Copy Link\nSettings"
__author__ = ""

import clr

clr.AddReference("RevitAPI")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

from Autodesk.Revit.DB import (
    FilteredElementCollector, View, RevitLinkType, RevitLinkInstance,
    ModelPathUtils, ExternalFileUtils, Transaction, SubTransaction
)
from System.Windows.Forms import (
    Form, Label, ComboBox, ComboBoxStyle, TextBox, Button, ListView,
    View as WinView, GroupBox, CheckBox, MessageBox, MessageBoxButtons,
    MessageBoxIcon, FormStartPosition, ScrollBars, DialogResult
)
from System.Drawing import Point, Size, Font, FontStyle, Color

from pyrevit import forms, script

doc = __revit__.ActiveUIDocument.Document

if doc.IsFamilyDocument:
    forms.alert("Open a project (not a family) and run again.",
                title="Copy Link Settings", exitscript=True)

results_log = []  # one entry per Apply click, printed when the dialog closes

# -----------------------------------------------------------------------------
# Utility functions
# -----------------------------------------------------------------------------
def id_value(element_id):
    """Return a stable integer value for an ElementId in Revit 2025."""
    try:
        return int(element_id.Value)
    except:
        try:
            return int(element_id.IntegerValue)
        except:
            return -1


def safe_text(value):
    try:
        return str(value)
    except:
        return ""


def get_link_filename(link_type, instances, linked_doc):
    """Get the actual linked RVT filename, with reliable fallbacks."""

    # First choice: filename from the external file reference.
    try:
        external_ref = ExternalFileUtils.GetExternalFileReference(doc, link_type.Id)
        if external_ref is not None:
            model_path = None
            try:
                model_path = external_ref.GetPath()
            except:
                try:
                    model_path = external_ref.GetAbsolutePath()
                except:
                    model_path = None

            if model_path is not None:
                try:
                    path_text = ModelPathUtils.ConvertModelPathToUserVisiblePath(model_path)
                except:
                    path_text = safe_text(model_path)

                if path_text:
                    normalized = safe_text(path_text).replace("\\", "/")
                    filename = normalized.rstrip("/").split("/")[-1]
                    if filename:
                        return filename
    except:
        pass

    # Second choice: title of the loaded linked document.
    try:
        if linked_doc is not None:
            title = safe_text(linked_doc.Title).strip()
            if title:
                return title
    except:
        pass

    # Third choice: the Revit link type name.
    try:
        name = safe_text(link_type.Name).strip()
        if name:
            return name
    except:
        pass

    # Fourth choice: the first placed link instance name.
    for instance in instances:
        try:
            name = safe_text(instance.Name).strip()
            if name:
                return name
        except:
            pass

    return "Linked RVT - Name unavailable"


def element_name(element):
    try:
        return safe_text(element.Name)
    except:
        try:
            return safe_text(element.get_Parameter)
        except:
            return "<Unnamed>"


def view_label(view):
    try:
        name = safe_text(view.Name)
    except:
        name = "<Unnamed View>"
    try:
        view_type = safe_text(view.ViewType)
    except:
        view_type = "View"
    return "{0}  |  {1}  [ID {2}]".format(name, view_type, id_value(view.Id))


def matches_search(label, query):
    """Case-insensitive AND matching: all typed words must occur in the label."""
    words = [w.lower() for w in safe_text(query).split() if w.strip()]
    if not words:
        return True
    text_value = safe_text(label).lower()
    return all(word in text_value for word in words)


def enum_text(value):
    try:
        return value.ToString()
    except:
        return safe_text(value)


def get_linked_view_name(link_record, linked_view_id):
    target_id = id_value(linked_view_id)
    if target_id < 0:
        return "(No linked view assigned)"
    linked_doc = link_record.get("linked_doc")
    if linked_doc is None:
        return "Element ID {0} (linked model is not loaded)".format(target_id)
    try:
        linked_view = linked_doc.GetElement(linked_view_id)
        if linked_view is not None:
            return safe_text(linked_view.Name)
    except:
        pass
    return "Element ID {0} (view name unavailable)".format(target_id)


def settings_summary(source_view, link_record):
    """Read and describe the complete RevitLinkGraphicsSettings data."""
    try:
        settings = source_view.GetLinkOverrides(link_record["element"].Id)
    except Exception as ex:
        return None, "Could not read settings from the main view:\r\n{0}".format(safe_text(ex))

    if settings is None:
        return None, (
            "The Revit API returned no link graphics settings for this link in the main view.\r\n"
            "Choose a different main view or check the link's Revit Links display settings."
        )

    lines = []
    try:
        lines.append("Link visibility: {0}".format(enum_text(settings.LinkVisibilityType)))
    except:
        pass
    try:
        lines.append("Linked view: {0}".format(get_linked_view_name(link_record, settings.LinkedViewId)))
    except:
        pass

    for prop_name, title in [
        ("ViewFilterType", "View filters"),
        ("ViewRange", "View range"),
        ("ColorFill", "Color fill"),
        ("ObjectStyles", "Object styles"),
        ("NestedLinks", "Nested links")
    ]:
        try:
            lines.append("{0}: {1}".format(title, enum_text(getattr(settings, prop_name))))
        except:
            pass

    try:
        lines.append("Discipline: {0} ({1})".format(
            enum_text(settings.GetDiscipline()), enum_text(settings.GetDisciplineType())))
    except:
        pass
    try:
        phase_id = settings.GetPhaseId()
        lines.append("Phase: {0} ({1})".format(
            id_value(phase_id), enum_text(settings.GetPhaseType())))
    except:
        pass
    try:
        phase_filter_id = settings.GetPhaseFilterId()
        lines.append("Phase filter: {0} ({1})".format(
            id_value(phase_filter_id), enum_text(settings.GetPhaseFilterType())))
    except:
        pass
    try:
        lines.append("Detail level: {0} ({1})".format(
            enum_text(settings.GetViewDetailLevel()), enum_text(settings.GetViewDetailLevelType())))
    except:
        pass

    lines.append("")
    lines.append("API-exposed link graphics settings will be copied.")
    lines.append("Element hide/unhide state is not part of these link graphics settings.")
    if enum_text(settings.LinkVisibilityType).lower() == "custom":
        lines.append("")
        lines.append("CAUTION: Custom mode detected. Revit 2025.3 added Custom-mode support to SetLinkOverrides, but the API does not expose every individual Custom-tab control as a separate setting. Verify category-level visibility and graphic overrides in the target views after copying.")
    return settings, "\r\n".join(lines)


# -----------------------------------------------------------------------------
# Collect all eligible project views and linked RVT types
# -----------------------------------------------------------------------------
view_records = []
views_by_key = {}
EXCLUDED_VIEW_TYPES = set([
    "DrawingSheet", "Schedule", "ProjectBrowser", "SystemBrowser",
    "Internal", "Undefined", "CostReport"
])
try:
    all_project_views = FilteredElementCollector(doc).OfClass(View).ToElements()
    for view in all_project_views:
        try:
            if view is None or view.IsTemplate:
                continue
            view_type_name = enum_text(view.ViewType)
            if view_type_name in EXCLUDED_VIEW_TYPES:
                continue
            # A view must be a real project view with a stable name and ID.
            key = id_value(view.Id)
            if key < 0:
                continue
            record = {"key": key, "element": view, "label": view_label(view)}
            view_records.append(record)
            views_by_key[key] = view
        except:
            pass
    view_records.sort(key=lambda r: r["label"].lower())
except:
    view_records = []
    views_by_key = {}

all_links = []
try:
    link_types = list(
        FilteredElementCollector(doc)
        .OfClass(RevitLinkType)
        .ToElements()
    )

    link_instances = list(
        FilteredElementCollector(doc)
        .OfClass(RevitLinkInstance)
        .ToElements()
    )

    instances_by_type = {}
    for inst in link_instances:
        try:
            key = id_value(inst.GetTypeId())
            instances_by_type.setdefault(key, []).append(inst)
        except:
            pass

    for link_type in link_types:
        key = id_value(link_type.Id)
        instances = instances_by_type.get(key, [])
        linked_doc = None

        for inst in instances:
            try:
                linked_doc = inst.GetLinkDocument()
                if linked_doc is not None:
                    break
            except:
                pass

        name = get_link_filename(link_type, instances, linked_doc)
        label = "{0}  |  {1} instance(s)  |  Type ID {2}".format(
            name, len(instances), key
        )

        all_links.append({
            "key": key,
            "element": link_type,
            "name": name,
            "label": label,
            "instances": instances,
            "linked_doc": linked_doc
        })

    all_links.sort(key=lambda x: x["label"].lower())
except:
    all_links = []


# -----------------------------------------------------------------------------
# Windows Forms UI
# -----------------------------------------------------------------------------
form = Form()
form.Text = "Revit Link Graphics Settings Copier"
form.StartPosition = FormStartPosition.CenterScreen
form.Size = Size(1050, 740)
form.MinimumSize = Size(1050, 740)
form.MaximizeBox = False
form.MinimizeBox = True
form.Font = Font("Segoe UI", 9)

header = Label()
header.Text = "Copy the graphical settings of one linked RVT from any project view to multiple target views."
header.Location = Point(18, 12)
header.Size = Size(990, 28)
header.Font = Font("Segoe UI", 10, FontStyle.Bold)
form.Controls.Add(header)

# Source view group
source_group = GroupBox()
source_group.Text = "1. Main view (source of settings)"
source_group.Location = Point(18, 45)
source_group.Size = Size(480, 245)
form.Controls.Add(source_group)

lbl_source_search = Label()
lbl_source_search.Text = "Search main views:"
lbl_source_search.Location = Point(12, 23)
lbl_source_search.Size = Size(150, 20)
source_group.Controls.Add(lbl_source_search)

source_search = TextBox()
source_search.Location = Point(12, 45)
source_search.Size = Size(450, 25)
source_group.Controls.Add(source_search)

source_combo = ComboBox()
source_combo.Location = Point(12, 78)
source_combo.Size = Size(450, 27)
source_combo.DropDownStyle = ComboBoxStyle.DropDownList
source_group.Controls.Add(source_combo)

source_hint = Label()
source_hint.Text = "This view's settings for the selected link will be copied."
source_hint.Location = Point(12, 111)
source_hint.Size = Size(450, 22)
source_hint.ForeColor = Color.DimGray
source_group.Controls.Add(source_hint)

# Link group
link_group = GroupBox()
link_group.Text = "2. Select one linked RVT"
link_group.Location = Point(18, 300)
link_group.Size = Size(480, 150)
form.Controls.Add(link_group)

lbl_link_search = Label()
lbl_link_search.Text = "Search linked RVT files:"
lbl_link_search.Location = Point(12, 22)
lbl_link_search.Size = Size(200, 20)
link_group.Controls.Add(lbl_link_search)

link_search = TextBox()
link_search.Location = Point(12, 44)
link_search.Size = Size(450, 25)
link_group.Controls.Add(link_search)

link_combo = ComboBox()
link_combo.Location = Point(12, 78)
link_combo.Size = Size(450, 27)
link_combo.DropDownStyle = ComboBoxStyle.DropDownList
link_group.Controls.Add(link_combo)

link_hint = Label()
link_hint.Text = "Settings are copied for this link type (all its placed instances)."
link_hint.Location = Point(12, 111)
link_hint.Size = Size(450, 22)
link_hint.ForeColor = Color.DimGray
link_group.Controls.Add(link_hint)

all_links_check = CheckBox()
all_links_check.Text = "Copy ALL linked RVTs (ignore the selection above)"
all_links_check.Location = Point(12, 123)
all_links_check.Size = Size(450, 22)
link_group.Controls.Add(all_links_check)

# Source settings summary group
summary_group = GroupBox()
summary_group.Text = "Settings detected in the main view"
summary_group.Location = Point(18, 460)
summary_group.Size = Size(480, 205)
form.Controls.Add(summary_group)

summary_box = TextBox()
summary_box.Location = Point(12, 22)
summary_box.Size = Size(450, 170)
summary_box.Multiline = True
summary_box.ReadOnly = True
summary_box.ScrollBars = ScrollBars.Vertical
summary_box.WordWrap = True
summary_box.BackColor = Color.White
summary_group.Controls.Add(summary_box)

# Target view group
target_group = GroupBox()
target_group.Text = "3. Select target views (settings will be copied to these views)"
target_group.Location = Point(515, 45)
target_group.Size = Size(493, 620)
form.Controls.Add(target_group)

lbl_target_search = Label()
lbl_target_search.Text = "Search target views:"
lbl_target_search.Location = Point(12, 23)
lbl_target_search.Size = Size(180, 20)
target_group.Controls.Add(lbl_target_search)

target_search = TextBox()
target_search.Location = Point(12, 45)
target_search.Size = Size(465, 25)
target_group.Controls.Add(target_search)

select_visible_btn = Button()
select_visible_btn.Text = "Select All Visible"
select_visible_btn.Location = Point(12, 79)
select_visible_btn.Size = Size(135, 29)
target_group.Controls.Add(select_visible_btn)

clear_visible_btn = Button()
clear_visible_btn.Text = "Clear Visible"
clear_visible_btn.Location = Point(155, 79)
clear_visible_btn.Size = Size(120, 29)
target_group.Controls.Add(clear_visible_btn)

select_all_btn = Button()
select_all_btn.Text = "Select All Views"
select_all_btn.Location = Point(283, 79)
select_all_btn.Size = Size(130, 29)
target_group.Controls.Add(select_all_btn)

# Using ListView rather than CheckedListBox keeps checkbox interaction confined
# to the checkbox/state-image area; clicking the view name only selects the row.
target_list = ListView()
target_list.Location = Point(12, 117)
target_list.Size = Size(465, 430)
target_list.View = WinView.Details
target_list.CheckBoxes = True
target_list.FullRowSelect = True
target_list.MultiSelect = False
target_list.HideSelection = False
target_list.GridLines = True
target_list.Columns.Add("Target view (tick checkbox to include)", 440)
target_group.Controls.Add(target_list)

target_count_label = Label()
target_count_label.Text = "Selected target views: 0"
target_count_label.Location = Point(12, 555)
target_count_label.Size = Size(465, 22)
target_count_label.Font = Font("Segoe UI", 9, FontStyle.Bold)
target_group.Controls.Add(target_count_label)

target_note = Label()
target_note.Text = "The main view is automatically excluded from the target list."
target_note.Location = Point(12, 580)
target_note.Size = Size(465, 34)
target_note.ForeColor = Color.DimGray
target_group.Controls.Add(target_note)

# Bottom buttons and status
status_label = Label()
status_label.Text = "Ready. Choose a main view, link, and target views from the project."
status_label.Location = Point(20, 675)
status_label.Size = Size(700, 24)
status_label.ForeColor = Color.DarkSlateGray
form.Controls.Add(status_label)

apply_btn = Button()
apply_btn.Text = "Apply Changes"
apply_btn.Location = Point(755, 670)
apply_btn.Size = Size(145, 34)
apply_btn.Enabled = False
form.Controls.Add(apply_btn)

close_btn = Button()
close_btn.Text = "Close"
close_btn.Location = Point(915, 670)
close_btn.Size = Size(93, 34)
form.Controls.Add(close_btn)

# -----------------------------------------------------------------------------
# UI state and population
# -----------------------------------------------------------------------------
selected_target_ids = set()
loading_targets = False
loading_source = False
loading_link = False
current_settings = None
last_result = {
    "status": "Not applied",
    "updated": [],
    "failed": [],
    "source_view": None,
    "link": None
}


def get_selected_source():
    try:
        label = safe_text(source_combo.SelectedItem)
        key = source_label_to_key.get(label)
        return views_by_key.get(key)
    except:
        return None


def get_selected_link():
    try:
        label = safe_text(link_combo.SelectedItem)
        key = link_label_to_key.get(label)
        for item in all_links:
            if item["key"] == key:
                return item
    except:
        pass
    return None


source_label_to_key = {}
link_label_to_key = {}


def current_source_key():
    view_obj = get_selected_source()
    return id_value(view_obj.Id) if view_obj is not None else None


def update_target_count():
    target_count_label.Text = "Selected target views: {0}".format(len(selected_target_ids))
    refresh_apply_enabled()


def refresh_apply_enabled():
    source_view = get_selected_source()
    link_record = get_selected_link()
    valid_targets = [k for k in selected_target_ids if k in views_by_key and k != current_source_key()]
    apply_btn.Enabled = (source_view is not None
                         and (link_record is not None or (all_links_check.Checked and len(all_links) > 0))
                         and len(valid_targets) > 0)


def populate_source_combo():
    global loading_source, source_label_to_key
    selected_key = current_source_key()
    if selected_key is None:
        try:
            selected_key = id_value(doc.ActiveView.Id)
        except:
            selected_key = None
    query = source_search.Text
    loading_source = True
    source_combo.Items.Clear()
    source_label_to_key = {}
    filtered = [r for r in view_records if matches_search(r["label"], query)]
    for record in filtered:
        source_combo.Items.Add(record["label"])
        source_label_to_key[record["label"]] = record["key"]
    chosen_index = -1
    for i, record in enumerate(filtered):
        if record["key"] == selected_key:
            chosen_index = i
            break
    if chosen_index < 0 and filtered:
        chosen_index = 0
    if chosen_index >= 0:
        source_combo.SelectedIndex = chosen_index
    loading_source = False
    populate_target_list()
    refresh_summary()
    refresh_apply_enabled()


def populate_link_combo():
    global loading_link, link_label_to_key
    selected = get_selected_link()
    selected_key = selected["key"] if selected else None
    query = link_search.Text
    loading_link = True
    link_combo.Items.Clear()
    link_label_to_key = {}
    filtered = [r for r in all_links if matches_search(r["label"], query)]
    for record in filtered:
        link_combo.Items.Add(record["label"])
        link_label_to_key[record["label"]] = record["key"]
    chosen_index = -1
    for i, record in enumerate(filtered):
        if record["key"] == selected_key:
            chosen_index = i
            break
    if chosen_index < 0 and filtered:
        chosen_index = 0
    if chosen_index >= 0:
        link_combo.SelectedIndex = chosen_index
    loading_link = False
    refresh_summary()
    refresh_apply_enabled()


def populate_target_list():
    global loading_targets
    source_key = current_source_key()
    query = target_search.Text
    loading_targets = True
    target_list.BeginUpdate()
    target_list.Items.Clear()
    visible_count = 0
    for record in view_records:
        if record["key"] == source_key:
            continue
        if not matches_search(record["label"], query):
            continue
        item = target_list.Items.Add(record["label"])
        item.Tag = str(record["key"])
        item.Checked = record["key"] in selected_target_ids
        visible_count += 1
    target_list.EndUpdate()
    loading_targets = False
    if visible_count == 0:
        target_note.Text = "No project views match the current search."
    else:
        target_note.Text = "Click a checkbox to include a view; clicking its name only selects the row."
    update_target_count()


def refresh_summary():
    global current_settings
    source_view = get_selected_source()
    link_record = get_selected_link()
    current_settings = None
    if source_view is None:
        summary_box.Text = "Select a main view."
        refresh_apply_enabled()
        return
    if all_links_check.Checked:
        lines = ["Every linked RVT will be copied from the main view.", "", "Detected link display modes:"]
        for rec in all_links:
            s, _text = settings_summary(source_view, rec)
            mode = enum_text(s.LinkVisibilityType) if s is not None else "could not read"
            lines.append("  {0}: {1}".format(rec["name"], mode))
        summary_box.Text = "\r\n".join(lines)
        refresh_apply_enabled()
        return
    if link_record is None:
        summary_box.Text = "Select a linked RVT file."
        refresh_apply_enabled()
        return
    current_settings, summary = settings_summary(source_view, link_record)
    summary_box.Text = summary
    refresh_apply_enabled()


def initialize_project_views():
    global selected_target_ids
    selected_target_ids = set()
    source_search.Text = ""
    target_search.Text = ""
    populate_source_combo()
    if not view_records:
        status_label.Text = "No eligible project views were found. View templates, sheets and schedules are excluded."
    else:
        status_label.Text = "Found {0} eligible project view(s). Choose any source and target views.".format(len(view_records))


# -----------------------------------------------------------------------------
# Apply settings
# -----------------------------------------------------------------------------
def apply_changes(sender, args):
    global current_settings
    source_view = get_selected_source()
    selected_link = get_selected_link()
    copy_all = all_links_check.Checked
    if copy_all:
        links_to_copy = list(all_links)
    else:
        links_to_copy = [selected_link] if selected_link is not None else []

    if source_view is None or not links_to_copy:
        MessageBox.Show("Select a main view and a linked RVT file first.",
                        "Missing selection", MessageBoxButtons.OK, MessageBoxIcon.Warning)
        return

    source_key = id_value(source_view.Id)
    target_keys = [k for k in selected_target_ids if k in views_by_key and k != source_key]
    target_keys.sort(key=lambda k: safe_text(views_by_key[k].Name).lower())
    if not target_keys:
        MessageBox.Show("Select at least one target view.",
                        "No target views", MessageBoxButtons.OK, MessageBoxIcon.Warning)
        return

    # Read the source settings of every link that will be copied
    readable = []
    failed = []
    first_text = ""
    for rec in links_to_copy:
        settings, text = settings_summary(source_view, rec)
        if not first_text:
            first_text = text
        if settings is None:
            failed.append(("{0} (read from main view)".format(rec["name"]), text.split("\r\n")[0]))
        else:
            readable.append((rec, settings))
    if not copy_all:
        current_settings = readable[0][1] if readable else None
        summary_box.Text = first_text

    if not readable:
        MessageBox.Show("The settings could not be read from the main view. No changes were made.\r\n\r\n" + first_text,
                        "Cannot copy settings", MessageBoxButtons.OK, MessageBoxIcon.Error)
        return

    source_name = safe_text(source_view.Name)
    link_name = "ALL linked RVTs ({0})".format(len(readable)) if copy_all else readable[0][0]["name"]
    is_custom_mode = any(enum_text(s.LinkVisibilityType).lower() == "custom" for _r, s in readable)

    if is_custom_mode:
        answer = MessageBox.Show(
            "The main view uses Custom link display settings for at least one link.\r\n\r\n"
            "Revit 2025.3 added API support for the Custom link-visibility mode (earlier 2025 updates may reject it), "
            "but not every individual Custom-tab control is exposed separately by the API. The tool will attempt the copy, "
            "but you must verify category visibility and graphic overrides in the target views afterward.\r\n\r\n"
            "Continue?",
            "Custom link settings detected", MessageBoxButtons.YesNo, MessageBoxIcon.Warning)
        if answer != DialogResult.Yes:
            status_label.Text = "Copy cancelled. No changes were made."
            return

    updated = []
    tx = Transaction(doc, "Copy link graphics settings to views")
    started = False
    try:
        tx.Start()
        started = True
        for key in target_keys:
            target_view = views_by_key[key]
            target_name = safe_text(target_view.Name)
            for rec, settings in readable:
                label = "{0} / {1}".format(target_name, rec["name"]) if copy_all else target_name
                sub = SubTransaction(doc)
                sub_started = False
                try:
                    sub.Start()
                    sub_started = True
                    # Fresh settings object per target, applied to the whole link type
                    fresh = source_view.GetLinkOverrides(rec["element"].Id)
                    if fresh is None:
                        raise Exception("The main view returned no settings for this link.")
                    target_view.SetLinkOverrides(rec["element"].Id, fresh)
                    check_settings = target_view.GetLinkOverrides(rec["element"].Id)
                    if check_settings is None:
                        raise Exception("Revit did not return link settings after applying them.")
                    if enum_text(check_settings.LinkVisibilityType) != enum_text(settings.LinkVisibilityType):
                        raise Exception("The target view did not retain the source link visibility mode.")
                    sub.Commit()
                    updated.append(label)
                except Exception as ex:
                    if sub_started:
                        try:
                            sub.RollBack()
                        except:
                            pass
                    hint = ""
                    try:
                        if id_value(target_view.ViewTemplateId) != -1:
                            hint = " (view has a view template)"
                    except:
                        pass
                    failed.append((label, safe_text(ex) + hint))
        tx.Commit()
        started = False
    except Exception as ex:
        if started:
            try:
                tx.RollBack()
            except:
                pass
        MessageBox.Show("The operation could not be completed.\r\n\r\n{0}".format(safe_text(ex)),
                        "Transaction failed", MessageBoxButtons.OK, MessageBoxIcon.Error)
        results_log.append({"status": "Transaction failed - rolled back", "source": source_name,
                            "link": link_name, "targets": len(target_keys),
                            "updated": [], "failed": [("Transaction", safe_text(ex))]})
        status_label.Text = "Transaction failed. No completed changes were retained."
        return

    results_log.append({"status": "Completed", "source": source_name, "link": link_name,
                        "targets": len(target_keys), "updated": updated, "failed": failed,
                        "custom": is_custom_mode})

    report_lines = [
        "Source view: {0}".format(source_name),
        "Linked RVT: {0}".format(link_name),
        "Target views: {0}".format(len(target_keys)),
        "Successfully updated: {0}".format(len(updated)),
        "Failed: {0}".format(len(failed)),
        ""
    ]
    if failed:
        report_lines.append("FAILED:")
        for name, error in failed:
            report_lines.append("  - {0}: {1}".format(name, error))
        report_lines.append("")
    report_lines.append("Note: Link element hide/unhide state is not copied by this tool.")
    report_lines.append("The full list is printed in the output window when you close this dialog.")
    summary_box.Text = "\r\n".join(report_lines)
    status_label.Text = "Finished: {0} updated, {1} failed.".format(len(updated), len(failed))

    MessageBox.Show(
        "Link graphics settings copied.\r\n\r\nUpdated: {0}\r\nFailed: {1}".format(len(updated), len(failed)),
        "Copy complete", MessageBoxButtons.OK, MessageBoxIcon.Information)


# -----------------------------------------------------------------------------
# Event handlers
# -----------------------------------------------------------------------------
def on_source_changed(sender, args):
    if loading_source:
        return
    source_key = current_source_key()
    if source_key in selected_target_ids:
        selected_target_ids.discard(source_key)
    populate_target_list()
    refresh_summary()


def on_link_changed(sender, args):
    if loading_link:
        return
    refresh_summary()


def on_target_item_checked(sender, args):
    if loading_targets:
        return
    try:
        key = int(safe_text(args.Item.Tag))
        if args.Item.Checked:
            selected_target_ids.add(key)
        else:
            selected_target_ids.discard(key)
    except:
        pass
    update_target_count()


def select_visible(sender, args):
    for item in target_list.Items:
        try:
            selected_target_ids.add(int(safe_text(item.Tag)))
        except:
            pass
    populate_target_list()


def clear_visible(sender, args):
    for item in target_list.Items:
        try:
            selected_target_ids.discard(int(safe_text(item.Tag)))
        except:
            pass
    populate_target_list()


def select_all_views(sender, args):
    source_key = current_source_key()
    for record in view_records:
        if record["key"] != source_key:
            selected_target_ids.add(record["key"])
    populate_target_list()


def on_source_search_changed(sender, args):
    populate_source_combo()


def on_target_search_changed(sender, args):
    populate_target_list()


def on_link_search_changed(sender, args):
    populate_link_combo()


def on_all_links_toggled(sender, args):
    link_combo.Enabled = not all_links_check.Checked
    link_search.Enabled = not all_links_check.Checked
    refresh_summary()


populate_link_combo()
all_links_check.CheckedChanged += on_all_links_toggled
source_combo.SelectedIndexChanged += on_source_changed
link_combo.SelectedIndexChanged += on_link_changed
target_list.ItemChecked += on_target_item_checked
select_visible_btn.Click += select_visible
clear_visible_btn.Click += clear_visible
select_all_btn.Click += select_all_views
source_search.TextChanged += on_source_search_changed
target_search.TextChanged += on_target_search_changed
link_search.TextChanged += on_link_search_changed
apply_btn.Click += apply_changes
close_btn.Click += lambda sender, args: form.Close()

# Initialize source and target lists with every eligible project view.
initialize_project_views()

# Show the form modally so Dynamo/Revit remains in a predictable state.
form.ShowDialog()

# Result report in the pyRevit output window
if results_log:
    output = script.get_output()
    output.set_title("Copy Link Graphics Settings")
    output.print_md("# Copy Link Graphics Settings - result")
    output.print_md("Each Apply is one undo step in Revit (Ctrl+Z).")
    for n, r in enumerate(results_log, 1):
        output.print_md("## Run {0}: {1}".format(n, r["status"]))
        output.print_md("**Source view:** {0}  |  **Link:** {1}  |  **Target views:** {2}".format(
            r["source"], r["link"], r["targets"]))
        output.print_md("**Updated:** {0}  |  **Failed:** {1}".format(len(r["updated"]), len(r["failed"])))
        if r["failed"]:
            output.print_md("### Failed")
            for name, error in r["failed"]:
                output.print_md("- {0}: {1}".format(name, error))
        if r["updated"]:
            output.print_md("### Updated")
            for name in r["updated"]:
                output.print_md("- " + name)
        if r.get("custom"):
            output.print_md("**Important:** Custom link settings need a visual check of category visibility and graphics in the target views.")
        output.print_md("Link element hide/unhide state is not copied by this tool.")
