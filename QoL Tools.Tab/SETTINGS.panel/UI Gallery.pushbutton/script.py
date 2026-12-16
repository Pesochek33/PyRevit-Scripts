#! python3
# -*- coding: utf-8 -*-
"""QoL Tools UI Gallery - interactive samples of the shared Graphite controls."""

import os
import sys
import importlib

import clr
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

from System import Decimal
import System.Drawing as SD
import System.Windows.Forms as WF

# Load the shared UI library from this extension, not a similarly named module.
_extension_root = os.path.dirname(os.path.abspath(__file__))
while not os.path.isdir(os.path.join(_extension_root, "lib")) and os.path.dirname(_extension_root) != _extension_root:
    _extension_root = os.path.dirname(_extension_root)
_qol_lib = os.path.normcase(os.path.abspath(os.path.join(_extension_root, "lib")))
_qol_expected = os.path.normcase(os.path.join(_qol_lib, "qol_ui.py"))
sys.path[:] = [p for p in sys.path
               if os.path.normcase(os.path.abspath(p or os.curdir)) != _qol_lib]
sys.path.insert(0, _qol_lib)
_cached = sys.modules.get("qol_ui")
if _cached is not None:
    _cached_path = os.path.normcase(os.path.abspath(getattr(_cached, "__file__", "") or ""))
    if _cached_path == _qol_expected:
        try:
            qol_ui = importlib.reload(_cached)
        except Exception:
            sys.modules.pop("qol_ui", None)
            import qol_ui
    else:
        sys.modules.pop("qol_ui", None)
        import qol_ui
else:
    import qol_ui

if not hasattr(qol_ui, "set_graphics_quality"):
    import System.Drawing.Drawing2D as _drawing2d
    import System.Drawing.Text as _drawingtext

    def _set_graphics_quality(graphics, smooth_text=True):
        try:
            graphics.SmoothingMode = _drawing2d.SmoothingMode.AntiAlias
            graphics.PixelOffsetMode = _drawing2d.PixelOffsetMode.HighQuality
            graphics.CompositingQuality = _drawing2d.CompositingQuality.HighQuality
            if smooth_text:
                graphics.TextRenderingHint = _drawingtext.TextRenderingHint.ClearTypeGridFit
        except Exception:
            pass
    qol_ui.set_graphics_quality = _set_graphics_quality


def add(parent, control, x, y, width, height):
    control.Location = SD.Point(x, y)
    control.Size = SD.Size(width, height)
    parent.Controls.Add(control)
    return control


def label(parent, caption, x, y, width=180, height=22):
    control = WF.Label()
    control.Text = caption
    return add(parent, control, x, y, width, height)


def group(parent, caption, x, y, width, height):
    control = WF.GroupBox()
    control.Text = caption
    return add(parent, control, x, y, width, height)


def button(parent, caption, x, y, width=142, height=34):
    control = WF.Button()
    control.Text = caption
    return add(parent, control, x, y, width, height)


# ----------------------------------------------------------------------
# Window and pages
# ----------------------------------------------------------------------
form = WF.Form()
form.Text = "QoL Tools - UI Gallery"
form.StartPosition = WF.FormStartPosition.CenterScreen
form.FormBorderStyle = WF.FormBorderStyle.Sizable
form.Size = SD.Size(1180, 820)
form.MinimumSize = SD.Size(1060, 760)
form.MaximizeBox = True
form.MinimizeBox = True

tabs = WF.TabControl()
tabs.Location = SD.Point(16, 72)
tabs.Size = SD.Size(1128, 680)
tabs.Anchor = (WF.AnchorStyles.Top | WF.AnchorStyles.Bottom
               | WF.AnchorStyles.Left | WF.AnchorStyles.Right)

page_inputs = WF.TabPage("Inputs & Options")
page_lists = WF.TabPage("Lists & Data")
page_actions = WF.TabPage("Buttons & Containers")
tabs.TabPages.Add(page_inputs)
tabs.TabPages.Add(page_lists)
tabs.TabPages.Add(page_actions)
form.Controls.Add(tabs)

# ----------------------------------------------------------------------
# Page 1 - inputs
# ----------------------------------------------------------------------
box_fields = group(page_inputs, "Text and numeric inputs", 18, 18, 520, 320)

label(box_fields, "TextBox", 18, 32, 180)
text_input = WF.TextBox()
text_input.Text = "Editable text"
add(box_fields, text_input, 18, 54, 220, 26)

label(box_fields, "ComboBox", 270, 32, 180)
combo = WF.ComboBox()
combo.DropDownStyle = WF.ComboBoxStyle.DropDownList
for item in ("Floor Plan", "Ceiling Plan", "Section", "3D View"):
    combo.Items.Add(item)
combo.SelectedIndex = 0
add(box_fields, combo, 270, 54, 220, 26)

label(box_fields, "NumericUpDown", 18, 98, 180)
numeric = WF.NumericUpDown()
numeric.Minimum = Decimal(0)
numeric.Maximum = Decimal(999)
numeric.Value = Decimal(42)
add(box_fields, numeric, 18, 120, 220, 26)

label(box_fields, "DateTimePicker", 270, 98, 180)
date_picker = WF.DateTimePicker()
date_picker.Format = WF.DateTimePickerFormat.Short
add(box_fields, date_picker, 270, 120, 220, 26)

label(box_fields, "RichTextBox (multi-line)", 18, 164, 220)
rich_text = WF.RichTextBox()
rich_text.Text = "A multi-line text area.\nUse it for notes, explanations, or reports."
add(box_fields, rich_text, 18, 186, 472, 100)

label(box_fields, "Disabled TextBox", 18, 292, 180)
disabled_text = WF.TextBox()
disabled_text.Text = "Disabled sample"
disabled_text.Enabled = False
add(box_fields, disabled_text, 270, 288, 220, 26)

box_options = group(page_inputs, "Options and custom value control", 558, 18, 520, 320)
check_on = WF.CheckBox()
check_on.Text = "Checked option"
check_on.Checked = True
add(box_options, check_on, 18, 42, 220, 26)

check_off = WF.CheckBox()
check_off.Text = "Unchecked option"
check_off.Checked = False
add(box_options, check_off, 18, 74, 220, 26)

check_disabled = WF.CheckBox()
check_disabled.Text = "Disabled option"
check_disabled.Enabled = False
add(box_options, check_disabled, 18, 106, 220, 26)

radio_a = WF.RadioButton()
radio_a.Text = "Radio A"
radio_a.Checked = True
add(box_options, radio_a, 270, 42, 160, 26)

radio_b = WF.RadioButton()
radio_b.Text = "Radio B"
add(box_options, radio_b, 270, 74, 160, 26)

radio_disabled = WF.RadioButton()
radio_disabled.Text = "Disabled radio"
radio_disabled.Enabled = False
add(box_options, radio_disabled, 270, 106, 180, 26)

label(box_options, "Custom slider", 18, 154, 180)
slider = qol_ui.Slider(box_options, 18, 180, 450, 0, 100, 5, 65, "%", None)

label(box_options, "Slider disabled", 18, 232, 180)
disabled_slider = qol_ui.Slider(box_options, 18, 258, 450, 0, 100, 5, 35, "%", None)
disabled_slider.set_enabled(False)

# ----------------------------------------------------------------------
# Page 2 - list and data controls
# ----------------------------------------------------------------------
box_list = group(page_lists, "ListBox", 18, 18, 320, 245)
list_box = WF.ListBox()
for item in ("Ground Floor", "Level 1", "Level 2", "Level 3", "Roof"):
    list_box.Items.Add(item)
list_box.SelectedIndex = 1
add(box_list, list_box, 16, 28, 286, 190)

box_checked = group(page_lists, "CheckedListBox", 350, 18, 320, 245)
checked_list = WF.CheckedListBox()
for item in ("Architecture", "Structure", "MEP", "Landscape", "Interiors"):
    checked_list.Items.Add(item)
checked_list.SetItemChecked(0, True)
checked_list.SetItemChecked(2, True)
add(box_checked, checked_list, 16, 28, 286, 190)

box_tree = group(page_lists, "TreeView", 682, 18, 396, 245)
tree = WF.TreeView()
root = WF.TreeNode("Project Browser")
sheets = WF.TreeNode("Sheets")
sheets.Nodes.Add(WF.TreeNode("A-101 - Ground Floor"))
sheets.Nodes.Add(WF.TreeNode("A-102 - Level 1"))
views = WF.TreeNode("Views")
views.Nodes.Add(WF.TreeNode("Floor Plans"))
views.Nodes.Add(WF.TreeNode("Sections"))
root.Nodes.Add(sheets)
root.Nodes.Add(views)
tree.Nodes.Add(root)
root.ExpandAll()
add(box_tree, tree, 16, 28, 362, 190)

box_lv = group(page_lists, "ListView (details)", 18, 280, 520, 280)
list_view = WF.ListView()
list_view.View = WF.View.Details
list_view.FullRowSelect = True
list_view.HideSelection = False
list_view.Columns.Add("View name", 235)
list_view.Columns.Add("Discipline", 115)
list_view.Columns.Add("State", 100)
for name, discipline, state in (
    ("A-101 Ground Floor", "Architecture", "Visible"),
    ("S-101 Foundation", "Structure", "Hidden"),
    ("M-101 HVAC", "MEP", "Visible"),
    ("A-201 Level 1", "Architecture", "Visible"),
):
    row = WF.ListViewItem(name)
    row.SubItems.Add(discipline)
    row.SubItems.Add(state)
    list_view.Items.Add(row)
list_view.Items[0].Selected = True
add(box_lv, list_view, 16, 28, 488, 225)

box_grid = group(page_lists, "DataGridView", 550, 280, 528, 280)
grid = WF.DataGridView()
grid.AllowUserToAddRows = False
grid.AllowUserToDeleteRows = False
grid.ReadOnly = True
grid.RowHeadersVisible = False
grid.AutoSizeColumnsMode = WF.DataGridViewAutoSizeColumnsMode.Fill
grid.Columns.Add("id", "ID")
grid.Columns.Add("type", "Element")
grid.Columns.Add("status", "Status")
grid.Rows.Add("001", "Wall", "Checked")
grid.Rows.Add("002", "Floor", "Warning")
grid.Rows.Add("003", "Door", "Checked")
grid.Rows.Add("004", "Room", "Not checked")
add(box_grid, grid, 16, 28, 496, 225)

# ----------------------------------------------------------------------
# Page 3 - action buttons, containers and feedback
# ----------------------------------------------------------------------
box_buttons = group(page_actions, "Button styles and states", 18, 18, 520, 218)
apply_button = button(box_buttons, "Apply", 18, 42, 145, 38)
cancel_button = button(box_buttons, "Cancel", 184, 42, 145, 38)
secondary_button = button(box_buttons, "Refresh", 350, 42, 145, 38)
disabled_button = button(box_buttons, "Disabled", 18, 94, 145, 38)
disabled_button.Enabled = False
active_tab_sample = button(box_buttons, "Active tab", 184, 94, 145, 38)
inactive_tab_sample = button(box_buttons, "Inactive tab", 350, 94, 145, 38)
info_button = button(box_buttons, "Preview info dialog", 18, 154, 230, 34)
confirm_button = button(box_buttons, "Preview confirmation", 264, 154, 231, 34)

box_status = group(page_actions, "Status and feedback colours", 558, 18, 520, 218)
status_good = label(box_status, "Success / complete", 18, 40, 220)
status_warning = label(box_status, "Warning / attention", 18, 76, 220)
status_bad = label(box_status, "Error / failed", 18, 112, 220)
status_info = label(box_status, "Information / accent", 18, 148, 220)
status_muted = label(box_status, "Secondary / muted text", 270, 40, 220)
dpi_status = label(box_status, "Window DPI: detecting...", 270, 76, 220)
dpi_note = label(box_status, "Scaling follows Revit / Windows DPI mode.", 270, 108, 230, 46)

box_containers = group(page_actions, "Containers and visual elements", 18, 255, 1060, 295)

panel = WF.Panel()
panel.BorderStyle = WF.BorderStyle.FixedSingle
add(box_containers, panel, 18, 38, 430, 205)
label(panel, "Panel surface with a visible outline", 16, 15, 350)
label(panel, "Panels and GroupBoxes share the Graphite border style.", 16, 48, 390, 40)

picture = WF.PictureBox()
add(box_containers, picture, 475, 45, 170, 125)

def paint_picture(sender, event):
    g = event.Graphics
    qol_ui.set_graphics_quality(g, True)
    g.Clear(qol_ui.color("field"))
    margin = qol_ui.dpi_value(sender, 12)
    pen_width = float(qol_ui.dpi_value(sender, 2))
    g.FillRectangle(SD.SolidBrush(qol_ui.blend((255, 166, 65), 0.22)),
                    margin, margin, sender.Width - margin * 2, sender.Height - margin * 2)
    g.DrawRectangle(SD.Pen(qol_ui.color("accent"), pen_width),
                    margin, margin, sender.Width - margin * 2, sender.Height - margin * 2)
    circle = qol_ui.dpi_value(sender, 36)
    g.DrawEllipse(SD.Pen(qol_ui.color("text"), pen_width),
                  sender.Width // 2 - circle // 2, sender.Height // 2 - circle // 2,
                  circle, circle)

picture.Paint += paint_picture
label(box_containers, "PictureBox / custom drawing", 465, 180, 210)

progress_label = label(box_containers, "ProgressBar (native control)", 700, 48, 260)
progress = WF.ProgressBar()
progress.Minimum = 0
progress.Maximum = 100
progress.Value = 68
add(box_containers, progress, 700, 76, 300, 24)

label(box_containers, "Composite pickers in other tools", 700, 125, 300)
label(box_containers,
      "View lists, target pickers and link checklists are built from these base controls.",
      700, 150, 320, 58)

status_line = WF.Label()
status_line.Text = "Gallery only — these controls do not modify the Revit model."
status_line.Location = SD.Point(20, 756)
status_line.Size = SD.Size(1060, 20)
status_line.Anchor = (WF.AnchorStyles.Left | WF.AnchorStyles.Bottom)
form.Controls.Add(status_line)

# Dialog and demo actions
def set_status(message):
    status_line.Text = message

def on_apply(sender, args):
    set_status("Apply style clicked — this is a visual sample only.")

def on_cancel(sender, args):
    set_status("Cancel style clicked — this is a visual sample only.")

def on_refresh(sender, args):
    set_status("Secondary action clicked.")

def on_info(sender, args):
    qol_ui.message("This is the standard QoL Tools information dialog.", "UI Gallery")

def on_confirm(sender, args):
    answer = qol_ui.confirm("This is the standard confirmation dialog. Continue?", "UI Gallery")
    set_status("Confirmation result: {}".format("Yes" if answer else "No"))

apply_button.Click += on_apply
cancel_button.Click += on_cancel
secondary_button.Click += on_refresh
info_button.Click += on_info
confirm_button.Click += on_confirm

# Apply shared theme after all controls exist, then set intentional semantic samples.
qol_ui.style_form(form)
qol_ui.style_button(active_tab_sample, "tab-active")
qol_ui.style_button(inactive_tab_sample, "tab")

status_good.ForeColor = qol_ui.color("good")
status_warning.ForeColor = qol_ui.color("warning")
status_bad.ForeColor = qol_ui.color("bad")
status_info.ForeColor = qol_ui.color("info")
status_muted.ForeColor = qol_ui.color("muted")

status_line.BackColor = qol_ui.color("footer")
status_line.ForeColor = qol_ui.color("muted")
dpi_status.ForeColor = qol_ui.color("info")
dpi_note.ForeColor = qol_ui.color("muted")

def update_dpi_status(sender=None, args=None):
    dpi_status.Text = "Window DPI: " + qol_ui.dpi_description(form)

form.Shown += update_dpi_status
try:
    form.DpiChanged += update_dpi_status
except Exception:
    pass

# The tab header buttons are generated by the common library.
qol_ui.use_tab_buttons(form, tabs)

form.ShowDialog()
