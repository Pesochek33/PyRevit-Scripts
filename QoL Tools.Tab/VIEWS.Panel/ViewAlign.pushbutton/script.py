#! python3
# -*- coding: utf-8 -*-
# -*- coding: utf-8 -*-
"""H&V View Align

Aligns selected placed viewports on the active Revit sheet.
Select viewports after the command starts, then choose:
- Horizontal, left to right
- Vertical, top to bottom
The chosen sort order determines which viewport is placed first.
"""

__title__ = "H&V View\nAlign"
__author__ = ""

import clr
import math
import re
import uuid
import os
import sys

import sys
import importlib

# Shared QoL Tools library. CPython can retain an older module in sys.modules
# after the extension files have been updated.
_qol_root = os.path.dirname(os.path.abspath(__file__))
while not os.path.isdir(os.path.join(_qol_root, "lib")) and os.path.dirname(_qol_root) != _qol_root:
    _qol_root = os.path.dirname(_qol_root)
_qol_lib = os.path.normcase(os.path.abspath(os.path.join(_qol_root, "lib")))
_qol_expected_module = os.path.normcase(os.path.join(_qol_lib, "qol_ui.py"))

# Ensure this extension's own library is first and discard a stale module
# imported from a different extension folder.
sys.path[:] = [p for p in sys.path
               if os.path.normcase(os.path.abspath(p or os.curdir)) != _qol_lib]
sys.path.insert(0, _qol_lib)
_qol_cached = sys.modules.get("qol_ui")
if _qol_cached is not None:
    _qol_cached_path = os.path.normcase(os.path.abspath(
        getattr(_qol_cached, "__file__", "") or ""))
    if _qol_cached_path == _qol_expected_module:
        try:
            qol_ui = importlib.reload(_qol_cached)
        except Exception:
            sys.modules.pop("qol_ui", None)
            import qol_ui
    else:
        sys.modules.pop("qol_ui", None)
        import qol_ui
else:
    import qol_ui

# Backward-compatible fallback for a session that still has an older
# shared library loaded. Keep callers working even if reload is unavailable.
if not hasattr(qol_ui, "set_graphics_quality"):
    import System.Drawing.Drawing2D as _qol_drawing2d
    import System.Drawing.Text as _qol_drawingtext

    def _qol_set_graphics_quality(graphics, smooth_text=True):
        try:
            graphics.SmoothingMode = _qol_drawing2d.SmoothingMode.AntiAlias
            graphics.PixelOffsetMode = _qol_drawing2d.PixelOffsetMode.HighQuality
            graphics.CompositingQuality = _qol_drawing2d.CompositingQuality.HighQuality
            if smooth_text:
                graphics.TextRenderingHint = _qol_drawingtext.TextRenderingHint.ClearTypeGridFit
        except Exception:
            pass

    qol_ui.set_graphics_quality = _qol_set_graphics_quality
import qol_layout

clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

import Autodesk.Revit.DB as DB
import System.Windows.Forms as WF
import System.Drawing as SD

from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

from pyrevit import script

uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document if uidoc else None
active_view = doc.ActiveView if doc else None


def get_id_value(value):

    if value is None:
        return None

    try:
        return int(value.Value)
    except:
        pass

    try:
        return int(value.IntegerValue)
    except:
        pass

    try:
        return int(value)
    except:
        return None


def id_key(value):

    number = get_id_value(value)

    if number is not None:
        return str(number)

    return str(value)


def natural_key(value):

    value = str(value).strip().lower()

    parts = re.split(r"(\d+)", value)

    return tuple(
        (0, int(part)) if part.isdigit()
        else (1, part)
        for part in parts if part
    )


def get_view_name(viewport):

    try:
        view = doc.GetElement(viewport.ViewId)

        if view is not None:
            return view.Name

    except:
        pass

    return "Unknown View"


def get_detail_number(viewport):

    try:

        bip = getattr(
            DB.BuiltInParameter,
            "VIEWPORT_DETAIL_NUMBER"
        )

        parameter = viewport.get_Parameter(bip)

        if parameter is not None:

            value = parameter.AsString()

            if not value:
                value = parameter.AsValueString()

            if value:
                return str(value).strip()

    except:
        pass

    try:

        parameter = viewport.LookupParameter(
            "Detail Number"
        )

        if parameter is not None:

            value = parameter.AsString()

            if not value:
                value = parameter.AsValueString()

            if value:
                return str(value).strip()

    except:
        pass

    return ""


def get_outline_bounds(outline):

    minimum = outline.MinimumPoint
    maximum = outline.MaximumPoint

    return {

        "left": float(minimum.X),

        "right": float(maximum.X),

        "bottom": float(minimum.Y),

        "top": float(maximum.Y)

    }


def get_viewport_box(viewport):

    return get_outline_bounds(
        viewport.GetBoxOutline()
    )


def get_viewport_label(viewport):

    try:

        label = viewport.GetLabelOutline()

        if label is None:
            return None

        bounds = get_outline_bounds(label)

        width = bounds["right"] - bounds["left"]

        height = bounds["top"] - bounds["bottom"]

        # An empty label outline indicates that the
        # viewport has no displayed title.

        if width < 0.000001 or height < 0.000001:
            return None

        bounds["width"] = width
        bounds["height"] = height

        return bounds

    except:
        return None


def label_offset_delta(viewport, dx, dy):
    """Convert a sheet-space label movement to Viewport.LabelOffset axes.

    LabelOffset is defined in the viewport's unrotated frame (Rotation None),
    while GetLabelOutline() returns sheet-space coordinates. For a viewport
    rotated 90 degrees, rotate the sheet delta back before adding it.
    """
    try:
        rotation = viewport.Rotation
        if rotation == DB.ViewportRotation.Counterclockwise:
            return dy, -dx
        if rotation == DB.ViewportRotation.Clockwise:
            return -dy, dx
    except Exception:
        pass
    return dx, dy


def sort_viewports(items, mode, layout):
    """Sort according to the user's chosen order.

    The first item is always placed at the start of the chosen layout:
    left for horizontal, top for vertical.
    """
    result = list(items)

    if mode == "Current Position (auto)":
        if layout == "Horizontal":
            # Leftmost viewport first; tie-break by higher Y, then name.
            result.sort(key=lambda x: (
                x["center"].X,
                -x["center"].Y,
                natural_key(x["view_name"])
            ))
        else:
            # Highest viewport first; tie-break by smaller X, then name.
            result.sort(key=lambda x: (
                -x["center"].Y,
                x["center"].X,
                natural_key(x["view_name"])
            ))

    elif mode == "View Name (A-Z)":
        result.sort(key=lambda x: natural_key(x["view_name"]))

    elif mode == "View Name (Z-A)":
        result.sort(key=lambda x: natural_key(x["view_name"]), reverse=True)

    elif mode in ("Detail Number (ascending)", "Detail Number (descending)"):
        numbered = [x for x in result if x["detail_number"].strip()]
        unnumbered = [x for x in result if not x["detail_number"].strip()]
        descending = mode == "Detail Number (descending)"

        numbered.sort(
            key=lambda x: (
                natural_key(x["detail_number"]),
                natural_key(x["view_name"])
            ),
            reverse=descending
        )
        unnumbered.sort(key=lambda x: natural_key(x["view_name"]))
        result = numbered + unnumbered

    return result


class ViewportSelectionFilter(ISelectionFilter):
    __namespace__ = "PyRevitViewportAlignFilter_" + uuid.uuid4().hex

    def __init__(self, sheet_id):
        self.sheet_id = sheet_id

    def AllowElement(self, element):
        try:
            return isinstance(element, DB.Viewport) and element.SheetId == self.sheet_id
        except Exception:
            return False

    def AllowReference(self, reference, position):
        return False


def calculate_title_target(box, label, anchor, gap):

    left = box["left"]
    right = box["right"]

    bottom = box["bottom"]
    top = box["top"]

    box_center_x = (left + right) / 2.0
    box_center_y = (bottom + top) / 2.0

    label_width = label["width"]
    label_height = label["height"]

    # --------------------------------------------
    # Middle Left / Middle Right
    # --------------------------------------------

    if anchor == "Middle Left":

        target_left = (
            left - gap - label_width
        )

        target_bottom = (
            box_center_y - label_height / 2.0
        )

        return target_left, target_bottom


    if anchor == "Middle Right":

        target_left = right + gap

        target_bottom = (
            box_center_y - label_height / 2.0
        )

        return target_left, target_bottom


    # --------------------------------------------
    # Horizontal alignment
    # --------------------------------------------

    if anchor.endswith("Left"):

        target_left = left

    elif anchor.endswith("Center"):

        target_left = (
            box_center_x - label_width / 2.0
        )

    elif anchor.endswith("Right"):

        target_left = (
            right - label_width
        )

    else:

        raise Exception(
            "Unknown title anchor: " + anchor
        )


    # --------------------------------------------
    # Vertical alignment
    # --------------------------------------------

    if anchor.startswith("Top"):

        target_bottom = top + gap

    elif anchor.startswith("Bottom"):

        target_bottom = (
            bottom - gap - label_height
        )

    else:

        raise Exception(
            "Unknown title anchor: " + anchor
        )

    return target_left, target_bottom



def get_sheet_frames(sheet):
    """Candidate sheet frames {name: {left, right, bottom, top}} in sheet
    coordinates (feet). The title block is listed first: sheet.Outline is not
    always the frame that is drawn on the sheet."""
    frames = {}
    try:
        best = None
        collector = (DB.FilteredElementCollector(doc, sheet.Id)
                     .OfCategory(DB.BuiltInCategory.OST_TitleBlocks)
                     .WhereElementIsNotElementType())
        for title_block in collector:
            box = title_block.get_BoundingBox(sheet)
            if box is None:
                continue
            width = float(box.Max.X - box.Min.X)
            height = float(box.Max.Y - box.Min.Y)
            if width <= 0 or height <= 0:
                continue
            if best is None or width * height > best[0]:
                best = (width * height, {"left": float(box.Min.X), "right": float(box.Max.X),
                                         "bottom": float(box.Min.Y), "top": float(box.Max.Y)})
        if best is not None:
            frames["Title block"] = best[1]
    except Exception:
        pass
    try:
        outline = sheet.Outline
        frames["Sheet outline (Revit)"] = {
            "left": float(outline.Min.U), "right": float(outline.Max.U),
            "bottom": float(outline.Min.V), "top": float(outline.Max.V)}
    except Exception:
        pass
    return frames


def ask_settings(sheet, items):
    """Settings dialog with live preview. Returns (settings, ordered items,
    planned centres) or None."""
    count = len(items)
    columns = int(math.ceil(math.sqrt(count)))
    result = {}
    frames = get_sheet_frames(sheet)
    if not frames:
        frames["Selected views"] = {
            "left": min(i["box"]["left"] for i in items), "right": max(i["box"]["right"] for i in items),
            "bottom": min(i["box"]["bottom"] for i in items), "top": max(i["box"]["top"] for i in items)}
    frame_names = list(frames.keys())

    form = WF.Form()
    form.Text = "Viewport Aligner - " + sheet.SheetNumber
    form.ClientSize = SD.Size(1040, 652)
    form.StartPosition = WF.FormStartPosition.CenterScreen
    form.FormBorderStyle = WF.FormBorderStyle.FixedDialog
    form.MaximizeBox = False
    form.MinimizeBox = False
    form.TopMost = True

    def text(parent, value, x, y, w, h=22, muted=False):
        item = WF.Label()
        item.Text = value
        item.Location = SD.Point(x, y)
        item.Size = SD.Size(w, h)
        if muted:
            item.ForeColor = SD.Color.DimGray
        parent.Controls.Add(item)
        return item

    def combo(y, options):
        item = WF.ComboBox()
        item.Location = SD.Point(170, y)
        item.Size = SD.Size(232, 26)
        item.DropDownStyle = WF.ComboBoxStyle.DropDownList
        for option in options:
            item.Items.Add(option)
        item.SelectedIndex = 0
        form.Controls.Add(item)
        return item

    title = text(form, "Viewport Aligner", 20, 14, 300, 30)
    title.Font = SD.Font("Segoe UI", 13, SD.FontStyle.Bold)
    text(form, "Sheet: {}    |    Selected viewports: {}".format(
        sheet.SheetNumber, count), 22, 46, 380, muted=True)

    text(form, "Arrangement", 22, 82, 140)
    layout_box = combo(80, ["Horizontal", "Vertical", "Matrix"])
    text(form, "Sort order", 22, 118, 140)
    sort_box = combo(116, ["Detail Number (ascending)", "Detail Number (descending)",
                           "View Name (A-Z)", "View Name (Z-A)",
                           "Current Position (auto)"])

    # Matrix-only toggle: pressed = fill left to right, released = top to bottom.
    fill_toggle = WF.CheckBox()
    fill_toggle.Appearance = WF.Appearance.Button
    fill_toggle.TextAlign = SD.ContentAlignment.MiddleCenter
    fill_toggle.Text = u"Fill: left \u2192 right"
    fill_toggle.Checked = True
    fill_toggle.Location = SD.Point(234, 286)
    fill_toggle.Size = SD.Size(144, 26)
    fill_toggle.Visible = False
    form.Controls.Add(fill_toggle)

    anchor_panel = WF.GroupBox()
    anchor_panel.Text = "Title position"
    anchor_panel.Location = SD.Point(20, 448)
    anchor_panel.Size = SD.Size(382, 140)
    form.Controls.Add(anchor_panel)
    anchors = []
    for symbol, name, x, y in (
            (u"\u2196", "Top Left", 62, 24), (u"\u2191", "Top Center", 162, 24),
            (u"\u2197", "Top Right", 262, 24), (u"\u2190", "Middle Left", 62, 62),
            (u"\u2192", "Middle Right", 262, 62), (u"\u2199", "Bottom Left", 62, 100),
            (u"\u2193", "Bottom Center", 162, 100), (u"\u2198", "Bottom Right", 262, 100)):
        radio = WF.RadioButton()
        radio.Text = symbol
        radio.Tag = name
        radio.Location = SD.Point(x, y)
        radio.Size = SD.Size(64, 32)
        radio.Font = SD.Font("Segoe UI Symbol", 13)
        radio.Checked = name == "Bottom Center"
        anchor_panel.Controls.Add(radio)
        anchors.append(radio)
    middle = text(anchor_panel, "VIEW", 162, 66, 64, 24)
    middle.TextAlign = SD.ContentAlignment.MiddleCenter

    text(form, "Preview", 424, 14, 50)
    text(form, "Drag views to move  |  Wheel: zoom  |  Drag empty: pan", 478, 15, 322, muted=True)

    preview = WF.PictureBox()
    preview.Location = SD.Point(424, 40)
    preview.Size = SD.Size(596, 548)
    preview.TabStop = True
    form.Controls.Add(preview)

    # Navigation state belongs only to the preview. It does not change
    # the planned viewport positions or any Revit model geometry.
    preview_nav = {
        "zoom": 1.0,
        "offset_x": 0.0,
        "offset_y": 0.0,
        "mode": None,          # None | "pan" | "move" (dragging the sorted views)
        "frozen": None,        # preview bounds kept fixed while moving the views
        "start_x": 0,
        "start_y": 0,
        "start_box": None,
        "last_x": 0,
        "last_y": 0
    }
    # Where the sorted block should sit on the sheet: None = keep the natural
    # anchor of the arrangement, otherwise the (x, y) centre of the block in
    # sheet feet. Set by dragging in the preview.
    place = {"center": None}
    # Geometry of the last paint, used to hit-test and convert mouse movement.
    view_state = {"rects": [], "scale": 1.0, "box": None, "bounds": None}

    reset_position_button = WF.Button()
    reset_position_button.Text = "Reset position"
    reset_position_button.Location = SD.Point(804, 10)
    reset_position_button.Size = SD.Size(94, 26)
    form.Controls.Add(reset_position_button)

    reset_preview_button = WF.Button()
    reset_preview_button.Text = "Reset view"
    reset_preview_button.Location = SD.Point(902, 10)
    reset_preview_button.Size = SD.Size(108, 26)
    form.Controls.Add(reset_preview_button)

    warning = text(form, "", 424, 596, 360, 40, muted=True)
    text(form, "Sheet frame", 22, 604, 140)
    frame_box = combo(600, frame_names)

    controls = {}

    def current():
        layout = str(layout_box.SelectedItem)
        anchor = [str(r.Tag) for r in anchors if r.Checked]
        return {
            "layout": layout,
            "sort": str(sort_box.SelectedItem),
            "anchor": anchor[0] if anchor else "Bottom Center",
            "h_gap": controls["h_gap"].value,
            "v_gap": controls["v_gap"].value,
            "title_gap": controls["title_gap"].value,
            "columns": controls["columns"].value,
            "fill_lr": bool(fill_toggle.Checked),
        }

    def arrange(settings):
        columns_now = settings["columns"]
        fill_lr = settings["fill_lr"]
        if settings["layout"] == "Matrix" and settings["sort"] == "Current Position (auto)":
            ordered = qol_layout.order_rows_by_position(items, columns_now, fill_lr)
        else:
            ordered = sort_viewports(items, settings["sort"], settings["layout"])
        centres = qol_layout.plan(
            ordered, settings["layout"], settings["h_gap"] / 304.8,
            settings["v_gap"] / 304.8, columns_now, fill_lr)
        if place["center"] is not None:
            centres = qol_layout.move_block_to(ordered, centres, place["center"])
        return ordered, centres

    def refresh(sender=None, args=None):
        if len(controls) < 5:
            return
        layout = str(layout_box.SelectedItem)
        matrix = layout == "Matrix"
        controls["h_gap"].set_enabled(layout != "Vertical")
        controls["v_gap"].set_enabled(layout != "Horizontal")
        controls["columns"].set_enabled(matrix)
        controls["rows"].set_enabled(matrix)
        fill_toggle.Visible = matrix
        if fill_toggle.Checked:
            fill_toggle.Text = u"Fill: left \u2192 right"
            fill_toggle.ForeColor = qol_ui.color("approve_text")
            matrix_hint.Text = ("Matrix fills left to right, then top to bottom, "
                                "in the sort order.")
        else:
            fill_toggle.Text = u"Fill: top \u2193 bottom"
            fill_toggle.ForeColor = qol_ui.color("text")
            matrix_hint.Text = ("Matrix fills top to bottom, then left to right, "
                                "in the sort order.")
        preview.Invalidate()

    def columns_changed():
        _, rows = qol_layout.matrix_shape(count, columns=controls["columns"].value)
        controls["rows"].set(rows, notify=False)
        refresh()

    def rows_changed():
        # several row counts can give the same columns; keep the two consistent
        new_columns, rows = qol_layout.matrix_shape(count, rows=controls["rows"].value)
        controls["columns"].set(new_columns, notify=False)
        _, rows = qol_layout.matrix_shape(count, columns=new_columns)
        controls["rows"].set(rows, notify=False)
        refresh()

    def slider(key, caption, y, minimum, maximum, step, value, suffix, changed):
        text(form, caption, 22, y + 3, 140)
        controls[key] = qol_ui.Slider(form, 170, y, 236, minimum, maximum, step,
                                      value, suffix, changed)

    slider("h_gap", "Horizontal gap", 166, 0, 100, 5, 30, " mm", refresh)
    slider("v_gap", "Vertical gap", 202, 0, 100, 5, 30, " mm", refresh)
    slider("title_gap", "View to title gap", 238, 0, 30, 1, 5, " mm", refresh)
    text(form, "Matrix size", 22, 290, 200)
    slider("columns", "Columns", 318, 1, count, 1, columns, "", columns_changed)
    slider("rows", "Rows", 354, 1, count, 1,
           qol_layout.matrix_shape(count, columns=columns)[1], "", rows_changed)
    matrix_hint = text(
        form, "Matrix fills left to right, then top to bottom, in the sort order.",
        22, 392, 380, 40, muted=True)

    def paint(sender, e):
        g = e.Graphics
        g.Clear(qol_ui.color("field"))
        qol_ui.set_graphics_quality(g, True)
        settings = current()
        ordered, centres = arrange(settings)

        shapes = []
        for item, (x, y) in zip(ordered, centres):
            box = {"left": x - item["width"] / 2.0, "right": x + item["width"] / 2.0,
                   "bottom": y - item["height"] / 2.0, "top": y + item["height"] / 2.0}
            label = item["label"]
            tag = None
            if label is not None:
                left, bottom = calculate_title_target(
                    box, label, settings["anchor"], settings["title_gap"] / 304.8)
                tag = {"left": left, "right": left + label["width"],
                       "bottom": bottom, "top": bottom + label["height"]}
            shapes.append((item, box, tag))

        frame_name = str(frame_box.SelectedItem)
        paper = frames.get(frame_name) or frames[frame_names[0]]
        everything = [paper] + [s[1] for s in shapes] + [s[2] for s in shapes if s[2]]
        low_x = min(b["left"] for b in everything)
        high_x = max(b["right"] for b in everything)
        low_y = min(b["bottom"] for b in everything)
        high_y = max(b["top"] for b in everything)

        view_state["bounds"] = (low_x, high_x, low_y, high_y)
        if preview_nav["mode"] == "move" and preview_nav["frozen"] is not None:
            # keep the picture still while the views are dragged
            low_x, high_x, low_y, high_y = preview_nav["frozen"]

        # First calculate the original fit-to-preview transform. Navigation
        # is then applied on top of that transform.
        fit_scale = min((preview.Width - 24) / max(high_x - low_x, 1e-6),
                        (preview.Height - 24) / max(high_y - low_y, 1e-6))
        base_shift_x = (preview.Width - (high_x - low_x) * fit_scale) / 2.0
        base_shift_y = (preview.Height - (high_y - low_y) * fit_scale) / 2.0

        zoom = preview_nav["zoom"]
        scale = fit_scale * zoom
        shift_x = base_shift_x * zoom + preview_nav["offset_x"]
        shift_y = base_shift_y * zoom + preview_nav["offset_y"]

        def rect(b):
            return SD.Rectangle(
                int(shift_x + (b["left"] - low_x) * scale),
                int(shift_y + (high_y - b["top"]) * scale),
                max(2, int((b["right"] - b["left"]) * scale)),
                max(2, int((b["top"] - b["bottom"]) * scale)))

        frame_rect = rect(paper)
        g.DrawRectangle(SD.Pen(qol_ui.color("muted"),
                                float(qol_ui.dpi_value(preview, 1.75))), frame_rect)
        g.DrawString(frame_name, qol_ui.font(8.0), SD.SolidBrush(qol_ui.color("muted")),
                     frame_rect.X + 4, frame_rect.Y + 3)
        centred = SD.StringFormat()
        centred.Alignment = SD.StringAlignment.Center
        centred.LineAlignment = SD.StringAlignment.Center
        centred.Trimming = SD.StringTrimming.EllipsisCharacter
        for number, (item, box, tag) in enumerate(shapes, 1):
            area = rect(box)
            g.FillRectangle(SD.SolidBrush(qol_ui.blend((255, 166, 65), 0.24)), area)
            g.DrawRectangle(
                SD.Pen(qol_ui.color("accent"),
                       float(qol_ui.dpi_value(preview, 2.25))),
                SD.Rectangle(area.X + 1, area.Y + 1,
                             max(1, area.Width - 2), max(1, area.Height - 2)))
            g.DrawString(u"{}. {}".format(number, item["view_name"]), qol_ui.font(9.0),
                         SD.SolidBrush(qol_ui.color("text")),
                         SD.RectangleF(area.X, area.Y, area.Width, area.Height), centred)
            if tag is not None:
                g.FillRectangle(SD.SolidBrush(qol_ui.color("muted")), rect(tag))

        # Sheet centre lines: dashed, orange and solid while the sorted views
        # (centre or an edge) sit on them.
        block = qol_layout.block_bounds(ordered, centres)
        tolerance = 0.75 / max(scale, 1e-9)
        frame_cx = (paper["left"] + paper["right"]) / 2.0
        frame_cy = (paper["bottom"] + paper["top"]) / 2.0
        on_x = any(abs(v - frame_cx) <= tolerance for v in (
            block["left"], block["right"], (block["left"] + block["right"]) / 2.0))
        on_y = any(abs(v - frame_cy) <= tolerance for v in (
            block["bottom"], block["top"], (block["bottom"] + block["top"]) / 2.0))
        line_x = int(shift_x + (frame_cx - low_x) * scale)
        line_y = int(shift_y + (high_y - frame_cy) * scale)
        reach = qol_ui.dpi_value(preview, 8)
        for hot, is_vertical in ((on_x, True), (on_y, False)):
            guide = SD.Pen(qol_ui.color("accent") if hot else qol_ui.color("muted"),
                           float(qol_ui.dpi_value(preview, 1.5 if hot else 1)))
            guide.DashStyle = (qol_ui.SDD2.DashStyle.Solid if hot
                               else qol_ui.SDD2.DashStyle.Dash)
            if is_vertical:
                g.DrawLine(guide, line_x, frame_rect.Y - reach, line_x, frame_rect.Bottom + reach)
            else:
                g.DrawLine(guide, frame_rect.X - reach, line_y, frame_rect.Right + reach, line_y)
            guide.Dispose()

        view_state["rects"] = [rect(s[1]) for s in shapes]
        view_state["scale"] = scale
        view_state["box"] = block

        outside = [s for s in shapes if s[1]["left"] < paper["left"]
                   or s[1]["right"] > paper["right"] or s[1]["bottom"] < paper["bottom"]
                   or s[1]["top"] > paper["top"]]
        message = ("{} view(s) would extend past the sheet edge.".format(len(outside))
                   if outside else "Grey bars show where the view titles will be.")
        message += "\nCtrl while dragging = no snapping to the sheet centre lines."
        if warning.Text != message:
            warning.Text = message

    def preview_mouse_enter(sender, args):
        # PictureBox is not normally in the tab order. Focus it on hover so
        # Windows delivers the mouse-wheel event to the preview control.
        try:
            preview.Focus()
        except:
            pass

    def over_view(x, y):
        return any(r.Contains(x, y) for r in view_state["rects"])

    def preview_mouse_down(sender, args):
        buttons = (WF.MouseButtons.Left, WF.MouseButtons.Middle, WF.MouseButtons.Right)
        if args.Button not in buttons:
            return
        preview_nav["last_x"] = args.X
        preview_nav["last_y"] = args.Y
        preview.Capture = True
        preview.Cursor = WF.Cursors.SizeAll
        if (args.Button == WF.MouseButtons.Left and view_state["box"] is not None
                and over_view(args.X, args.Y)):
            # left-drag on a view moves the whole sorted block
            preview_nav["mode"] = "move"
            preview_nav["start_x"] = args.X
            preview_nav["start_y"] = args.Y
            preview_nav["start_box"] = dict(view_state["box"])
            preview_nav["frozen"] = view_state["bounds"]
        else:
            preview_nav["mode"] = "pan"

    def preview_mouse_move(sender, args):
        mode = preview_nav["mode"]
        if mode == "move":
            scale = max(view_state["scale"], 1e-9)
            dx = (args.X - preview_nav["start_x"]) / scale
            dy = -(args.Y - preview_nav["start_y"]) / scale
            start = preview_nav["start_box"]
            if (int(WF.Control.ModifierKeys) & int(WF.Keys.Control)) == 0:
                frame = frames.get(str(frame_box.SelectedItem)) or frames[frame_names[0]]
                dx, dy = qol_layout.snap_to_centerlines(
                    start, dx, dy, frame, qol_ui.dpi_value(preview, 8) / scale)
            place["center"] = ((start["left"] + start["right"]) / 2.0 + dx,
                               (start["bottom"] + start["top"]) / 2.0 + dy)
            preview.Invalidate()
            return
        if mode != "pan":
            preview.Cursor = (WF.Cursors.Hand if over_view(args.X, args.Y)
                              else WF.Cursors.Default)
            return
        dx = args.X - preview_nav["last_x"]
        dy = args.Y - preview_nav["last_y"]
        preview_nav["offset_x"] += dx
        preview_nav["offset_y"] += dy
        preview_nav["last_x"] = args.X
        preview_nav["last_y"] = args.Y
        preview.Invalidate()

    def preview_mouse_up(sender, args):
        if preview_nav["mode"] is None:
            return
        preview_nav["mode"] = None
        preview_nav["frozen"] = None
        preview.Capture = False
        preview.Cursor = WF.Cursors.Default
        preview.Invalidate()

    def preview_mouse_wheel(sender, args):
        old_zoom = preview_nav["zoom"]
        requested_factor = math.pow(1.15, float(args.Delta) / 120.0)
        new_zoom = max(0.25, min(8.0, old_zoom * requested_factor))
        if abs(new_zoom - old_zoom) < 1e-9:
            return

        actual_factor = new_zoom / old_zoom

        # Keep the sheet point beneath the mouse stationary while zooming.
        preview_nav["offset_x"] = args.X + (
            preview_nav["offset_x"] - args.X
        ) * actual_factor
        preview_nav["offset_y"] = args.Y + (
            preview_nav["offset_y"] - args.Y
        ) * actual_factor
        preview_nav["zoom"] = new_zoom
        preview.Invalidate()

    def reset_preview(sender=None, args=None):
        preview_nav["zoom"] = 1.0
        preview_nav["offset_x"] = 0.0
        preview_nav["offset_y"] = 0.0
        preview_nav["mode"] = None
        preview_nav["frozen"] = None
        preview.Capture = False
        preview.Cursor = WF.Cursors.Default
        preview.Invalidate()

    def reset_position(sender=None, args=None):
        place["center"] = None
        preview.Invalidate()

    preview.Paint += paint
    preview.MouseEnter += preview_mouse_enter
    preview.MouseDown += preview_mouse_down
    preview.MouseMove += preview_mouse_move
    preview.MouseUp += preview_mouse_up
    preview.MouseWheel += preview_mouse_wheel
    reset_preview_button.Click += reset_preview
    reset_position_button.Click += reset_position
    frame_box.SelectedIndexChanged += refresh

    layout_box.SelectedIndexChanged += refresh
    sort_box.SelectedIndexChanged += refresh
    fill_toggle.CheckedChanged += refresh
    for radio in anchors:
        radio.CheckedChanged += refresh

    def button(caption, x, dialog_result):
        item = WF.Button()
        item.Text = caption
        item.Location = SD.Point(x, 604)
        item.Size = SD.Size(110, 34)
        item.DialogResult = dialog_result
        form.Controls.Add(item)
        return item

    form.CancelButton = button("Cancel", 792, WF.DialogResult.Cancel)
    form.AcceptButton = button("Apply", 910, WF.DialogResult.OK)

    qol_ui.style_form(form)
    refresh()

    if form.ShowDialog() != WF.DialogResult.OK:
        return None
    result = current()
    ordered, centres = arrange(result)
    return result, ordered, centres


def show_settings_window(sheet, items):
    """WPF window on .NET 9 or newer, otherwise the WinForms one below."""
    from System import Environment
    if Environment.Version.Major >= 9:
        frames = get_sheet_frames(sheet)
        if not frames:
            frames["Selected views"] = {
                "left": min(i["box"]["left"] for i in items),
                "right": max(i["box"]["right"] for i in items),
                "bottom": min(i["box"]["bottom"] for i in items),
                "top": max(i["box"]["top"] for i in items)}
        try:
            import view_align_wpf
            return view_align_wpf.ask_settings(
                sheet.SheetNumber, items, frames,
                sort_viewports, calculate_title_target)
        except Exception as error:
            print("Views Align: new window unavailable ({})".format(error))
    return ask_settings(sheet, items)


def main():
    if uidoc is None or doc is None:
        return

    active_view = doc.ActiveView

    if not isinstance(active_view, DB.ViewSheet):
        qol_ui.message(
            "Please open the target sheet before running H&V View Align.",
            "H&V View Align"
        )
        return

    # Ask the user to select viewports after the command starts.
    try:
        references = uidoc.Selection.PickObjects(
            ObjectType.Element,
            ViewportSelectionFilter(active_view.Id),
            "Select at least two placed viewports on this sheet. Press Finish when done."
        )
    except OperationCanceledException:
        return

    selected_viewports = []
    seen_ids = set()

    for reference in references:
        viewport = doc.GetElement(reference.ElementId)
        if not isinstance(viewport, DB.Viewport):
            continue
        if viewport.SheetId != active_view.Id:
            continue

        key = id_key(viewport.Id)
        if key not in seen_ids:
            seen_ids.add(key)
            selected_viewports.append(viewport)

    if len(selected_viewports) < 2:
        qol_ui.message(
            "Select at least two placed viewports on the active sheet.",
            "H&V View Align"
        )
        return

    # Collect sheet-space viewport geometry.
    viewport_data = []
    geometry_errors = []

    for viewport in selected_viewports:
        try:
            box = get_viewport_box(viewport)
            center = viewport.GetBoxCenter()

            viewport_data.append({
                "viewport": viewport,
                "id": id_key(viewport.Id),
                "view_name": get_view_name(viewport),
                "detail_number": get_detail_number(viewport),
                "center": center,
                "x": float(center.X),
                "y": float(center.Y),
                "label": get_viewport_label(viewport),
                "box": box,
                "width": box["right"] - box["left"],
                "height": box["top"] - box["bottom"]
            })
        except Exception as ex:
            geometry_errors.append(
                "Viewport {}: {}".format(id_key(viewport.Id), str(ex))
            )

    if len(viewport_data) < 2:
        message = "Not enough valid viewports to align."
        if geometry_errors:
            message += "\n\n" + "\n".join(geometry_errors[:8])
        qol_ui.message(message, "H&V View Align")
        return

    answer = show_settings_window(active_view, viewport_data)
    if answer is None:
        return
    state, ordered, centres = answer
    title_gap_ft = state["title_gap"] / 304.8

    planned_positions = [
        {"data": data, "x": x, "y": y, "z": data["center"].Z}
        for data, (x, y) in zip(ordered, centres)
    ]

    # Run viewport and title alignment in one Revit transaction.
    move_success = 0
    move_errors = 0
    title_success = 0
    title_skipped = 0
    title_errors = 0
    title_targets = []

    transaction = DB.Transaction(doc, "H&V View Align")
    transaction.Start()

    try:
        # STEP 1: Move viewports.
        for item in planned_positions:
            item_data = item["data"]
            viewport = item_data["viewport"]

            try:
                new_center = DB.XYZ(item["x"], item["y"], item["z"])
                viewport.SetBoxCenter(new_center)
                move_success += 1
            except Exception:
                move_errors += 1

        # Regenerate to update sheet geometry.
        doc.Regenerate()

        # STEP 2: Position viewport titles.
        for item in planned_positions:
            item_data = item["data"]
            viewport = item_data["viewport"]
            view_label = item_data["view_name"]

            try:
                box = get_viewport_box(viewport)
                label = get_viewport_label(viewport)

                if label is None:
                    title_skipped += 1
                    continue

                target_left, target_bottom = calculate_title_target(
                    box,
                    label,
                    state["anchor"],
                    title_gap_ft
                )

                current_offset = viewport.LabelOffset
                dx = target_left - label["left"]
                dy = target_bottom - label["bottom"]
                dx, dy = label_offset_delta(viewport, dx, dy)

                viewport.LabelOffset = DB.XYZ(
                    current_offset.X + dx,
                    current_offset.Y + dy,
                    current_offset.Z
                )

                title_targets.append({
                    "viewport": viewport,
                    "view_name": view_label,
                    "left": target_left,
                    "bottom": target_bottom
                })

                title_success += 1

            except Exception:
                title_errors += 1

        # STEP 3: Regenerate and make a final title-outline correction.
        doc.Regenerate()
        correction_count = 0

        for target in title_targets:
            viewport = target["viewport"]

            try:
                actual = get_viewport_label(viewport)
                if actual is None:
                    continue

                correction_x = target["left"] - actual["left"]
                correction_y = target["bottom"] - actual["bottom"]

                if abs(correction_x) > 0.000001 or abs(correction_y) > 0.000001:
                    correction_x, correction_y = label_offset_delta(
                        viewport, correction_x, correction_y)
                    offset = viewport.LabelOffset
                    viewport.LabelOffset = DB.XYZ(
                        offset.X + correction_x,
                        offset.Y + correction_y,
                        offset.Z
                    )
                    correction_count += 1
            except Exception:
                title_errors += 1

        doc.Regenerate()
        transaction.Commit()

    except Exception:
        if transaction.GetStatus() == DB.TransactionStatus.Started:
            transaction.RollBack()
        raise



if __name__ == "__main__":
    try:
        main()
    except Exception as ex:
        try:
            qol_ui.message(str(ex), "H&V View Align - Error")
        except Exception:
            pass
        try:
            script.get_logger().exception("H&V View Align failed")
        except Exception:
            pass
