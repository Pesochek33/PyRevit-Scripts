#! python3
# -*- coding: utf-8 -*-
"""Split Detail Group

Splits the selected detail group(s) into detail groups:
  - "<name> - Dimensions": only the dimensions of the group
  - "<name> - Tags": the tags of the group (option, on by default)
  - "<name> - Other": everything else that was in it
  - optional "<name> - Tags rotated": a COPY of the tags with every tag
    rotated by the angle you type (the original tag group stays as it is)

Rotation: each copied tag is rotated in place around its head. Revit does not
let every tag family rotate; when a tag refuses, its orientation is set to
Vertical (angle 90 / 270) or Horizontal instead and the tag is reported.

Attached detail groups: a group attached to a model group is split like any
other, but the Revit API cannot attach detail groups, so the new groups are
NOT attached - attach them again with Attach Detail Group (the report says
which groups were attached before).

Select one or more detail group instances in the view first (if nothing is
selected you are asked to pick one). Run it in the view that contains the
group. Only the selected instance is ungrouped; other instances of the
original group type are not touched. One undo step.
"""

__title__ = "Split\nDetail Group"
__author__ = ""

import math

import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("System.Windows.Forms")

from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    BuiltInCategory, Dimension, ElementId, ElementTransformUtils,
    FilteredElementCollector, Group, GroupType, IndependentTag, Line,
    SubTransaction, TagOrientation, Transaction, XYZ)
from Autodesk.Revit.UI.Selection import ObjectType
from System.Windows.Forms import (
    MessageBox, MessageBoxButtons, MessageBoxIcon, Form, Label, TextBox, Button,
    CheckBox, FormStartPosition, FormBorderStyle, DialogResult)
from System.Drawing import Point, Size, Font, Color

try:
    from pyrevit import forms
except Exception:
    forms = None

APP_TITLE = "Split Detail Group"
uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document


def alert(message, title=APP_TITLE):
    if forms is not None:
        try:
            forms.alert(message, title=title)
            return
        except Exception:
            pass
    MessageBox.Show(message, title, MessageBoxButtons.OK, MessageBoxIcon.Information)


def idv(element_id):
    try:
        return int(element_id.Value)
    except Exception:
        try:
            return int(element_id.IntegerValue)
        except Exception:
            return -1


def is_detail_group(element):
    try:
        return (isinstance(element, Group) and element.Category is not None
                and idv(element.Category.Id) == int(BuiltInCategory.OST_IOSDetailGroups))
    except Exception:
        return False


def unique_group_type_name(base):
    names = set(g.Name for g in FilteredElementCollector(doc).OfClass(GroupType))
    name, n = base, 1
    while name in names:
        n += 1
        name = "{} ({})".format(base, n)
    return name


groups = []
skipped = []
for element_id in uidoc.Selection.GetElementIds():
    element = doc.GetElement(element_id)
    if is_detail_group(element):
        groups.append(element)
    elif isinstance(element, Group):
        skipped.append("a model group was ignored (only detail groups are split)")
if not groups:
    try:
        reference = uidoc.Selection.PickObject(ObjectType.Element, "Pick the detail group to split")
        element = doc.GetElement(reference.ElementId)
        if is_detail_group(element):
            groups.append(element)
        else:
            alert("That element is not a detail group.")
            raise SystemExit
    except SystemExit:
        raise
    except Exception:
        raise SystemExit            # picking cancelled

def ask_options():
    form = Form()
    form.Text = APP_TITLE
    form.StartPosition = FormStartPosition.CenterScreen
    form.FormBorderStyle = FormBorderStyle.FixedDialog
    form.MaximizeBox = False
    form.MinimizeBox = False
    form.ClientSize = Size(420, 230)
    form.BackColor = Color.White
    form.Font = Font("Segoe UI", 9)
    controls = {}

    def put(control, x, y, w, h):
        control.Location = Point(x, y)
        control.Size = Size(w, h)
        form.Controls.Add(control)
        return control

    controls["tags"] = put(CheckBox(), 14, 14, 390, 22)
    controls["tags"].Text = "Put the tags in their own group"
    controls["tags"].Checked = True
    controls["copy"] = put(CheckBox(), 14, 44, 390, 22)
    controls["copy"].Text = "Also create a copy of the tag group with rotated tags"
    controls["copy"].Checked = True
    lab = put(Label(), 36, 78, 150, 20)
    lab.Text = "Rotate each tag by (deg):"
    controls["angle"] = put(TextBox(), 190, 75, 70, 24)
    controls["angle"].Text = "90"
    lab2 = put(Label(), 36, 110, 150, 20)
    lab2.Text = "Copy offset X / Y (mm):"
    controls["dx"] = put(TextBox(), 190, 107, 70, 24)
    controls["dx"].Text = "0"
    controls["dy"] = put(TextBox(), 268, 107, 70, 24)
    controls["dy"].Text = "0"
    note = put(Label(), 14, 142, 392, 36)
    note.Text = "Counter-clockwise, in the view. The original tag group is kept unchanged."
    note.ForeColor = Color.DimGray
    ok = put(Button(), 220, 186, 90, 30)
    ok.Text = "Split"
    ok.DialogResult = DialogResult.OK
    cancel = put(Button(), 318, 186, 90, 30)
    cancel.Text = "Cancel"
    cancel.DialogResult = DialogResult.Cancel
    form.AcceptButton = ok
    form.CancelButton = cancel
    controls["tags"].CheckedChanged += (lambda s, a: setattr(controls["copy"], "Enabled", controls["tags"].Checked))
    if form.ShowDialog() != DialogResult.OK:
        return None
    try:
        angle = float(controls["angle"].Text.replace(",", "."))
        dx = float(controls["dx"].Text.replace(",", ".")) / 304.8
        dy = float(controls["dy"].Text.replace(",", ".")) / 304.8
    except ValueError:
        alert("Angle and offsets must be numbers.")
        return None
    return {"tags": controls["tags"].Checked,
            "copy": controls["tags"].Checked and controls["copy"].Checked,
            "angle": angle, "offset": XYZ(dx, dy, 0)}


def rotate_tag(tag, angle_deg, view):
    """Rotate a tag in place; fall back to its orientation. Returns a short result text."""
    try:
        head = tag.TagHeadPosition
        axis = Line.CreateBound(head, head + view.ViewDirection)
        ElementTransformUtils.RotateElement(doc, tag.Id, axis, math.radians(angle_deg))
        return "rotated"
    except Exception:
        pass
    try:
        vertical = round(angle_deg) % 180 == 90
        tag.TagOrientation = TagOrientation.Vertical if vertical else TagOrientation.Horizontal
        return "orientation set to " + ("Vertical" if vertical else "Horizontal")
    except Exception as ex:
        return "could not be rotated ({})".format(str(ex).splitlines()[0])


options = ask_options()
if options is None:
    raise SystemExit

active_id = idv(doc.ActiveView.Id)
done, problems = [], list(skipped)
new_groups = List[ElementId]()
t = Transaction(doc, "Split detail group")
t.Start()
try:
    for group in groups:
        base = group.GroupType.Name
        if idv(group.OwnerViewId) != active_id:
            problems.append("{}: open the view that contains this group and run again.".format(base))
            continue
        parent_text = ""
        try:
            parent_id = group.AttachedParentId
            if idv(parent_id) != -1:
                parent = doc.GetElement(parent_id)
                parent_text = " (was attached to model group '{}' - attach the new groups again)".format(
                    parent.Name if parent is not None else idv(parent_id))
        except Exception:
            pass
        sub = SubTransaction(doc)
        sub.Start()
        try:
            freed = list(group.UngroupMembers())
            dims = List[ElementId]()
            tags = List[ElementId]()
            others = List[ElementId]()
            for member_id in freed:
                member = doc.GetElement(member_id)
                if member is None:
                    continue
                if isinstance(member, Dimension):
                    dims.Add(member_id)
                elif options["tags"] and isinstance(member, IndependentTag):
                    tags.Add(member_id)
                else:
                    others.Add(member_id)
            parts = [(n, ids) for n, ids in (("Other", others), ("Dimensions", dims), ("Tags", tags))
                     if ids.Count]
            if len(parts) < 2 or dims.Count == 0:
                sub.RollBack()
                problems.append("{}: nothing to split ({} dimension(s), {} tag(s), {} other)".format(
                    base, dims.Count, tags.Count, others.Count))
                continue
            made = []
            for part_name, ids in parts:
                new_group = doc.Create.NewGroup(ids)
                new_group.GroupType.Name = unique_group_type_name("{} - {}".format(base, part_name))
                new_groups.Add(new_group.Id)
                made.append("{} {} -> '{}'".format(ids.Count, part_name.lower(), new_group.GroupType.Name))
            if options["copy"] and tags.Count:
                copied = ElementTransformUtils.CopyElements(doc, tags, options["offset"])
                results = {}
                for copy_id in copied:
                    tag = doc.GetElement(copy_id)
                    if isinstance(tag, IndependentTag):
                        text = rotate_tag(tag, options["angle"], doc.ActiveView)
                        results[text] = results.get(text, 0) + 1
                copy_group = doc.Create.NewGroup(copied)
                copy_group.GroupType.Name = unique_group_type_name(
                    "{} - Tags rotated {:g}".format(base, options["angle"]))
                new_groups.Add(copy_group.Id)
                made.append("{} tag copy -> '{}' ({})".format(
                    copied.Count, copy_group.GroupType.Name,
                    ", ".join("{} {}".format(n, t) for t, n in results.items())))
            sub.Commit()
            done.append("{}: {}{}".format(base, "; ".join(made), parent_text))
        except Exception as ex:
            try:
                sub.RollBack()
            except Exception:
                pass
            problems.append("{}: {} (dimensions that reference elements in another group "
                            "can be refused by Revit)".format(base, str(ex).splitlines()[0]))
    t.Commit()
except Exception as ex:
    t.RollBack()
    alert("Nothing was changed: {}".format(ex))
    raise SystemExit

if new_groups.Count:
    try:
        uidoc.Selection.SetElementIds(new_groups)
    except Exception:
        pass
text = []
if done:
    text.append("Split {} group(s):\n".format(len(done)) + "\n".join(done))
if problems:
    text.append("Not split:\n" + "\n".join(problems))
alert("\n\n".join(text) if text else "Nothing to do.")
