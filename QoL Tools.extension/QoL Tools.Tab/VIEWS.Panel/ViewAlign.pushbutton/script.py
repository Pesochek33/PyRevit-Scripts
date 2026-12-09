# -*- coding: utf-8 -*-
#! python3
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

clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

import Autodesk.Revit.DB as DB
import System.Windows.Forms as WF
import System.Drawing as SD

from Autodesk.Revit.UI import TaskDialog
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


def parse_mm(text):

    value = float(
        str(text).strip().replace(",", ".")
    )

    if math.isnan(value) or math.isinf(value):
        raise ValueError("Invalid distance.")

    if value < 0:
        raise ValueError("Distance cannot be negative.")

    return value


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



def main():
    if uidoc is None or doc is None:
        return

    active_view = doc.ActiveView

    if not isinstance(active_view, DB.ViewSheet):
        TaskDialog.Show(
            "H&V View Align",
            "Please open the target sheet before running H&V View Align."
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
        TaskDialog.Show(
            "H&V View Align",
            "Select at least two placed viewports on the active sheet."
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
        TaskDialog.Show("H&V View Align", message)
        return

    state = {

        "applied": False,

        "layout": "Horizontal",

        "view_gap": 10.0,

        "title_gap": 5.0,

        "sort": "Detail Number (ascending)",

        "anchor": "Bottom Center"

    }


    form = WF.Form()

    form.Text = (
        "Viewport Aligner - " +
        active_view.SheetNumber
    )

    form.Size = SD.Size(700, 480)

    form.MinimumSize = SD.Size(700, 480)

    form.MaximumSize = SD.Size(700, 480)

    form.StartPosition = (
        WF.FormStartPosition.CenterScreen
    )

    form.FormBorderStyle = (
        WF.FormBorderStyle.FixedDialog
    )

    form.MaximizeBox = False

    form.MinimizeBox = False

    form.TopMost = True


    # ------------------------------------------------
    # TITLE
    # ------------------------------------------------

    title = WF.Label()

    title.Text = "Viewport Aligner"

    title.Font = SD.Font(
        "Segoe UI",
        13,
        SD.FontStyle.Bold
    )

    title.Location = SD.Point(20, 16)

    title.Size = SD.Size(620, 30)

    form.Controls.Add(title)


    # ------------------------------------------------
    # SHEET INFO
    # ------------------------------------------------

    info = WF.Label()

    info.Text = (
        "Sheet: {}    |    Selected viewports: {}".format(
            active_view.SheetNumber,
            len(viewport_data)
        )
    )

    info.Location = SD.Point(22, 53)

    info.Size = SD.Size(620, 23)

    info.ForeColor = SD.Color.DimGray

    form.Controls.Add(info)


    # ------------------------------------------------
    # LAYOUT DIRECTION
    # ------------------------------------------------

    layout_label = WF.Label()

    layout_label.Text = "Arrangement:"

    layout_label.Location = SD.Point(22, 100)

    layout_label.Size = SD.Size(145, 25)

    form.Controls.Add(layout_label)


    layout_box = WF.ComboBox()

    layout_box.Location = SD.Point(175, 98)

    layout_box.Size = SD.Size(185, 25)

    layout_box.DropDownStyle = WF.ComboBoxStyle.DropDownList

    layout_options = ["Horizontal (left to right)", "Vertical (top to bottom)"]

    for option in layout_options:

        layout_box.Items.Add(option)

    layout_box.SelectedIndex = 0

    form.Controls.Add(layout_box)


    # ------------------------------------------------
    # VIEW GAP
    # ------------------------------------------------

    view_gap_label = WF.Label()

    view_gap_label.Text = "Gap between views:"

    view_gap_label.Location = SD.Point(22, 135)

    view_gap_label.Size = SD.Size(145, 25)

    form.Controls.Add(view_gap_label)


    view_gap_box = WF.TextBox()

    view_gap_box.Text = "10"

    view_gap_box.Location = SD.Point(175, 133)

    view_gap_box.Size = SD.Size(100, 25)

    form.Controls.Add(view_gap_box)


    view_gap_units = WF.Label()

    view_gap_units.Text = "mm"

    view_gap_units.Location = SD.Point(283, 135)

    view_gap_units.Size = SD.Size(40, 25)

    form.Controls.Add(view_gap_units)


    # ------------------------------------------------
    # SORTING
    # ------------------------------------------------

    sort_label = WF.Label()

    sort_label.Text = "Sort order:"

    sort_label.Location = SD.Point(22, 180)

    sort_label.Size = SD.Size(145, 25)

    form.Controls.Add(sort_label)


    sort_box = WF.ComboBox()

    sort_box.Location = SD.Point(175, 178)

    sort_box.Size = SD.Size(185, 25)

    sort_box.DropDownStyle = (
        WF.ComboBoxStyle.DropDownList
    )

    sort_options = [

        "Detail Number (ascending)",

        "Detail Number (descending)",

        "View Name (A-Z)",

        "View Name (Z-A)",

        "Current Position (auto)"

    ]

    for option in sort_options:

        sort_box.Items.Add(option)

    sort_box.SelectedIndex = 0

    form.Controls.Add(sort_box)


    # ------------------------------------------------
    # TITLE GAP
    # ------------------------------------------------

    title_gap_label = WF.Label()

    title_gap_label.Text = "Gap between view and title:"

    title_gap_label.Location = SD.Point(22, 225)

    title_gap_label.Size = SD.Size(150, 25)

    form.Controls.Add(title_gap_label)


    title_gap_box = WF.TextBox()

    title_gap_box.Text = "5"

    title_gap_box.Location = SD.Point(175, 223)

    title_gap_box.Size = SD.Size(100, 25)

    form.Controls.Add(title_gap_box)


    title_gap_units = WF.Label()

    title_gap_units.Text = "mm"

    title_gap_units.Location = SD.Point(283, 225)

    title_gap_units.Size = SD.Size(40, 25)

    form.Controls.Add(title_gap_units)


    # =================================================
    # TITLE POSITION SELECTOR
    # =================================================

    anchor_panel = WF.GroupBox()

    anchor_panel.Text = "Title Position"

    anchor_panel.Location = SD.Point(390, 85)

    anchor_panel.Size = SD.Size(270, 230)

    form.Controls.Add(anchor_panel)


    anchor_buttons = []


    def add_anchor(text, name, x, y):

        radio = WF.RadioButton()

        radio.Text = text

        radio.Tag = name

        radio.Location = SD.Point(x, y)

        radio.Size = SD.Size(68, 34)

        radio.Font = SD.Font(
            "Segoe UI Symbol",
            13
        )

        radio.TextAlign = (
            SD.ContentAlignment.MiddleCenter
        )

        radio.Checked = (
            name == "Bottom Center"
        )

        anchor_panel.Controls.Add(radio)

        anchor_buttons.append(radio)


    # Top row
    add_anchor("↖", "Top Left", 12, 35)

    add_anchor("↑", "Top Center", 96, 35)

    add_anchor("↗", "Top Right", 180, 35)

    # Middle row
    add_anchor("←", "Middle Left", 12, 91)

    add_anchor("→", "Middle Right", 180, 91)

    # Bottom row
    add_anchor("↙", "Bottom Left", 12, 147)

    add_anchor("↓", "Bottom Center", 96, 147)

    add_anchor("↘", "Bottom Right", 180, 147)


    # Center preview
    center_preview = WF.Label()

    center_preview.Text = "VIEW"

    center_preview.Location = SD.Point(96, 91)

    center_preview.Size = SD.Size(68, 34)

    center_preview.BorderStyle = (
        WF.BorderStyle.FixedSingle
    )

    center_preview.Font = SD.Font(
        "Segoe UI",
        9,
        SD.FontStyle.Bold
    )

    center_preview.TextAlign = (
        SD.ContentAlignment.MiddleCenter
    )

    anchor_panel.Controls.Add(center_preview)


    # ------------------------------------------------
    # DIRECTION INFO
    # ------------------------------------------------

    direction_info = WF.Label()

    direction_info.Text = (
        "First sorted view on LEFT / TOP, depending on arrangement. "
        "All titles use the same anchor."
    )

    direction_info.Location = SD.Point(22, 280)

    direction_info.Size = SD.Size(350, 40)

    direction_info.ForeColor = SD.Color.DimGray

    form.Controls.Add(direction_info)


    # ------------------------------------------------
    # CANCEL
    # ------------------------------------------------

    cancel_button = WF.Button()

    cancel_button.Text = "Cancel"

    cancel_button.Location = SD.Point(465, 390)

    cancel_button.Size = SD.Size(90, 32)


    def on_cancel(sender, args):

        state["applied"] = False

        form.Close()


    cancel_button.Click += on_cancel

    form.Controls.Add(cancel_button)


    # ------------------------------------------------
    # APPLY
    # ------------------------------------------------

    apply_button = WF.Button()

    apply_button.Text = "Apply"

    apply_button.Location = SD.Point(565, 390)

    apply_button.Size = SD.Size(95, 32)


    def on_apply(sender, args):

        try:

            selected_layout = str(layout_box.SelectedItem)

            state["layout"] = (
                "Vertical" if selected_layout.startswith("Vertical")
                else "Horizontal"
            )

            state["view_gap"] = parse_mm(
                view_gap_box.Text
            )

            state["title_gap"] = parse_mm(
                title_gap_box.Text
            )

            state["sort"] = str(
                sort_box.SelectedItem
            )

            selected_anchor = None

            for radio in anchor_buttons:

                if radio.Checked:

                    selected_anchor = str(radio.Tag)

                    break

            if selected_anchor is None:

                raise ValueError(
                    "Select a title position."
                )

            state["anchor"] = selected_anchor

            state["applied"] = True

            form.Close()

        except Exception as ex:

            WF.MessageBox.Show(
                str(ex),
                "Invalid Settings",
                WF.MessageBoxButtons.OK,
                WF.MessageBoxIcon.Warning
            )


    apply_button.Click += on_apply

    form.Controls.Add(apply_button)

    form.AcceptButton = apply_button

    form.CancelButton = cancel_button


    # =================================================
    # DISPLAY POPUP
    # =================================================

    form.ShowDialog()



    if not state["applied"]:
        return

    sorted_data = sort_viewports(
        viewport_data,
        state["sort"],
        state["layout"]
    )

    view_gap_ft = state["view_gap"] / 304.8
    title_gap_ft = state["title_gap"] / 304.8

    # Calculate target viewport positions.
    planned_positions = []

    if state["layout"] == "Horizontal":
        # Place first sorted viewport at the LEFT, then progress right.
        common_y = sum(x["center"].Y for x in sorted_data) / float(len(sorted_data))
        current_left = min(x["box"]["left"] for x in sorted_data)

        for item_data in sorted_data:
            width = item_data["width"]
            target_x = current_left + width / 2.0
            target_y = common_y
            target_z = item_data["center"].Z

            planned_positions.append({
                "data": item_data,
                "x": target_x,
                "y": target_y,
                "z": target_z
            })

            current_left += width + view_gap_ft

    else:
        # Place first sorted viewport at the TOP, then progress down.
        common_x = sum(x["center"].X for x in sorted_data) / float(len(sorted_data))
        current_top = max(x["box"]["top"] for x in sorted_data)

        for item_data in sorted_data:
            height = item_data["height"]
            target_x = common_x
            target_y = current_top - height / 2.0
            target_z = item_data["center"].Z

            planned_positions.append({
                "data": item_data,
                "x": target_x,
                "y": target_y,
                "z": target_z
            })

            current_top -= height + view_gap_ft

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
            TaskDialog.Show("H&V View Align - Error", str(ex))
        except Exception:
            pass
        try:
            script.get_logger().exception("H&V View Align failed")
        except Exception:
            pass
