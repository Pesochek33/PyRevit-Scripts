#! python3
# -*- coding: utf-8 -*-
"""Split Detail Group

Splits the selected detail group(s) into two detail groups:
  - "<name> - Dimensions": only the dimensions of the group
  - "<name> - Other": everything else that was in it

Select one or more detail group instances in the view first (if nothing is
selected you are asked to pick one). Run it in the view that contains the
group. Only the selected instance is ungrouped; other instances of the
original group type are not touched. One undo step.
"""

__title__ = "Split\nDetail Group"
__author__ = ""

import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("System.Windows.Forms")

from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    BuiltInCategory, Dimension, ElementId, FilteredElementCollector, Group,
    GroupType, SubTransaction, Transaction)
from Autodesk.Revit.UI.Selection import ObjectType
from System.Windows.Forms import MessageBox, MessageBoxButtons, MessageBoxIcon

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
        sub = SubTransaction(doc)
        sub.Start()
        try:
            freed = list(group.UngroupMembers())
            dims = List[ElementId]()
            others = List[ElementId]()
            for member_id in freed:
                member = doc.GetElement(member_id)
                if member is None:
                    continue
                (dims if isinstance(member, Dimension) else others).Add(member_id)
            if dims.Count == 0 or others.Count == 0:
                sub.RollBack()
                problems.append("{}: {}".format(
                    base, "has no dimensions" if dims.Count == 0 else "contains only dimensions"))
                continue
            other_group = doc.Create.NewGroup(others)
            dim_group = doc.Create.NewGroup(dims)
            other_group.GroupType.Name = unique_group_type_name(base + " - Other")
            dim_group.GroupType.Name = unique_group_type_name(base + " - Dimensions")
            sub.Commit()
            new_groups.Add(other_group.Id)
            new_groups.Add(dim_group.Id)
            done.append("{}: {} dimension(s) -> '{}', {} other element(s) -> '{}'".format(
                base, dims.Count, dim_group.GroupType.Name, others.Count, other_group.GroupType.Name))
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
