#! python3
# -*- coding: utf-8 -*-
"""Link Views - recreates a linked model's views in the host file, one set per
link copy (BLD A, and the mirrored BLD B), sets each to 'By Linked
View', then copies the link's sheets and places the views in the same positions.
Revit 2025, pyRevit CPython3."""

import math
import os
import sys
import traceback
import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

_qol_root = os.path.dirname(os.path.abspath(__file__))
while (not os.path.isdir(os.path.join(_qol_root, "lib"))
       and os.path.dirname(_qol_root) != _qol_root):
    _qol_root = os.path.dirname(_qol_root)
_qol_lib = os.path.join(_qol_root, "lib")
if _qol_lib not in sys.path:
    sys.path.insert(0, _qol_lib)
import qol_ui

from System.Collections.Generic import List
from System.Drawing import Size, Point
from System.Windows.Forms import (Form, Label, CheckedListBox, CheckBox, Button,
                                  DialogResult, FormStartPosition, FormBorderStyle)
from Autodesk.Revit.DB import (
    BoundingBoxXYZ, BuiltInCategory, BuiltInParameter, CategoryType, CopyPasteOptions, CurveLoop,
    ElementId, ElementTransformUtils, ElevationMarker,
    FilteredElementCollector, Level, Line, LinkVisibility,
    PlanViewPlane, PlanViewRange, RevitLinkGraphicsSettings,
    RevitLinkInstance, Options, ScheduleSheetInstance, StorageType, Transaction,
    TransactionGroup, TransactionStatus, Transform, View, ViewDrafting,
    ViewDuplicateOption, ViewFamily, ViewFamilyType, ViewPlan,
    ViewSection, ViewSheet, ViewType, Viewport, XYZ)

doc = __revit__.ActiveUIDocument.Document
TITLE = "Link Views"
TOL = 0.0033  # about 1 mm in feet
BAD_CHARS = '\\:{}[]|;<>?`~'
SITE_CATEGORIES = (int(BuiltInCategory.OST_Topography),
                   int(BuiltInCategory.OST_Toposolid),
                   int(BuiltInCategory.OST_Site),
                   int(BuiltInCategory.OST_Planting))

KINDS = [("Floor plans", ViewType.FloorPlan),
         ("Ceiling plans", ViewType.CeilingPlan),
         ("Structural plans", ViewType.EngineeringPlan),
         ("Sections", ViewType.Section),
         ("Elevations", ViewType.Elevation),
         ("Detail views", ViewType.Detail)]
PLAN_FAMILY = {ViewType.FloorPlan: ViewFamily.FloorPlan,
               ViewType.CeilingPlan: ViewFamily.CeilingPlan,
               ViewType.EngineeringPlan: ViewFamily.StructuralPlan}


# ---------------------------------------------------------------- helpers
def clean(name):
    return "".join("-" if c in BAD_CHARS else c for c in name).strip()


_FAMILY_TYPES = {}


def family_type(family):
    cached_id = _FAMILY_TYPES.get(str(family))
    if cached_id is not None:
        cached = doc.GetElement(cached_id)
        if cached is not None:
            return cached
    for t in FilteredElementCollector(doc).OfClass(ViewFamilyType):
        if t.ViewFamily == family:
            _FAMILY_TYPES[str(family)] = t.Id
            return t
    raise Exception("No view type in this file for " + str(family))


def all_links():
    """[(instance, label)] with labels that stay the same between runs."""
    insts = [i for i in FilteredElementCollector(doc).OfClass(RevitLinkInstance)
             if i.GetLinkDocument() is not None]
    insts.sort(key=lambda i: i.Id.Value)
    counts, result = {}, []
    for inst in insts:
        letter = "B" if inst.GetTotalTransform().HasReflection else "A"
        counts[letter] = counts.get(letter, 0) + 1
        label = "BLD " + letter
        if counts[letter] > 1:
            label += " ({})".format(counts[letter])
        result.append((inst, label))
    return result


def ask(links):
    form = Form()
    form.Text = TITLE
    form.ClientSize = Size(460, 400)
    form.StartPosition = FormStartPosition.CenterScreen
    form.FormBorderStyle = FormBorderStyle.FixedDialog
    form.MaximizeBox = False

    def add(ctrl, x, y, w, h, text=None):
        ctrl.Location = Point(x, y)
        ctrl.Size = Size(w, h)
        if text:
            ctrl.Text = text
        form.Controls.Add(ctrl)
        return ctrl

    add(Label(), 12, 10, 436, 20, "Link copies:")
    link_box = add(CheckedListBox(), 12, 32, 436, 110)
    link_box.CheckOnClick = True
    link_box.HorizontalScrollbar = True
    for inst, label in links:
        link_box.Items.Add("{}: {}".format(label, inst.GetLinkDocument().Title), True)

    add(Label(), 12, 150, 436, 20, "View types:")
    kind_box = add(CheckedListBox(), 12, 172, 436, 110)
    kind_box.CheckOnClick = True
    for text, _ in KINDS:
        kind_box.Items.Add(text, True)

    sheets = add(CheckBox(), 12, 296, 436, 24, "Only views placed on sheets in the link")
    copy_sheets = add(CheckBox(), 12, 320, 436, 24, "Copy sheets and view placements")
    copy_sheets.Checked = True
    ok = add(Button(), 262, 350, 90, 30, "Create")
    ok.DialogResult = DialogResult.OK
    cancel = add(Button(), 358, 350, 90, 30, "Cancel")
    cancel.DialogResult = DialogResult.Cancel
    form.AcceptButton = ok
    form.CancelButton = cancel

    qol_ui.style_form(form)

    if form.ShowDialog() != DialogResult.OK:
        return None
    chosen = [links[i] for i in range(len(links)) if link_box.GetItemChecked(i)]
    types = [KINDS[i][1] for i in range(len(KINDS)) if kind_box.GetItemChecked(i)]
    return chosen, types, sheets.Checked, copy_sheets.Checked


def source_views(link_doc, types, sheets_only):
    on_sheets = set(v.ViewId.Value for v in
                    FilteredElementCollector(link_doc).OfClass(Viewport))
    views = [v for v in FilteredElementCollector(link_doc).OfClass(View)
             if not v.IsTemplate and v.ViewType in types
             and (not sheets_only or v.Id.Value in on_sheets)]
    # plans first: elevation markers need a host plan view
    views.sort(key=lambda v: (types.index(v.ViewType), v.Name))
    return views


# ---------------------------------------------------------------- scope boxes
def box_centre_and_axis(box):
    """Centre of a scope box and the plan direction of one of its sides."""
    bb = box.get_BoundingBox(None)
    centre = bb.Min.Add(bb.Max).Multiply(0.5)
    for item in box.get_Geometry(Options()):
        if isinstance(item, Line):
            d = item.Direction
            if abs(d.Z) < 0.001:
                return centre, d
    return centre, XYZ.BasisX


def place_scope_box(src, tf, box):
    """Moves and rotates a host scope box onto this copy of the building."""
    src_centre, src_axis = box_centre_and_axis(src)
    target, direction = tf.OfPoint(src_centre), tf.OfVector(src_axis)
    centre, axis = box_centre_and_axis(box)
    angle = math.atan2(direction.Y, direction.X) - math.atan2(axis.Y, axis.X)
    # a rectangle looks the same turned 180, so never turn views upside down
    while angle > math.pi / 2 + 0.001:
        angle -= math.pi
    while angle <= -math.pi / 2 + 0.001:
        angle += math.pi
    if abs(angle) > 0.0001:
        line = Line.CreateBound(centre, centre.Add(XYZ.BasisZ))
        ElementTransformUtils.RotateElement(doc, box.Id, line, angle)
        doc.Regenerate()
        centre, _ = box_centre_and_axis(box)
    move = target.Subtract(centre)
    if move.GetLength() > TOL:
        ElementTransformUtils.MoveElement(doc, box.Id, move)


def scope_boxes(source_doc):
    return list(FilteredElementCollector(source_doc)
                .OfCategory(BuiltInCategory.OST_VolumeOfInterest)
                .WhereElementIsNotElementType())


def copy_scope_boxes(link_doc, tf, label, failed):
    """{linked scope box id: host scope box} for one copy of the link."""
    result = {}
    host_boxes = dict((b.Name, b) for b in scope_boxes(doc))
    for src in scope_boxes(link_doc):
        name = clean("{} - {}".format(src.Name, label))
        tx = Transaction(doc, "Scope box " + name)
        tx.Start()
        try:
            box = host_boxes.get(name)
            if box is None:
                ids = List[ElementId]()
                ids.Add(src.Id)
                new_ids = ElementTransformUtils.CopyElements(
                    link_doc, ids, doc, Transform.Identity, CopyPasteOptions())
                box = doc.GetElement(list(new_ids)[0])
                box.get_Parameter(BuiltInParameter.VOLUME_OF_INTEREST_NAME).Set(name)
                doc.Regenerate()
            place_scope_box(src, tf, box)
            if tx.Commit() != TransactionStatus.Committed:
                raise Exception("Revit rolled the change back")
            host_boxes[name] = box
            result[src.Id.Value] = box
        except Exception as ex:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
            failed.append("Scope box {}: {}".format(name, str(ex).split("\n")[0]))
            print(traceback.format_exc())
    return result


def set_scope_box(src, target, boxes, which=BuiltInParameter.VIEWER_VOLUME_OF_INTEREST_CROP):
    """Assigns the matching scope box to a view or level; False if it cannot."""
    own = src.get_Parameter(which)
    box = boxes.get(own.AsElementId().Value) if own else None
    if box is None and len(boxes) == 1:
        box = list(boxes.values())[0]
    param = target.get_Parameter(which)
    if box is None or param is None or param.IsReadOnly:
        return False
    param.Set(box.Id)
    return True


# ---------------------------------------------------------------- plans
def copy_levels(link_doc, tf, label, boxes, failed):
    """{linked level id: host level}, one set of levels per building."""
    result = {}
    types = {}
    host_levels = dict((x.Name, x) for x in FilteredElementCollector(doc).OfClass(Level))
    for lv in host_levels.values():
        kind = doc.GetElement(lv.GetTypeId())
        types[kind.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString()] = kind.Id
    for src in FilteredElementCollector(link_doc).OfClass(Level):
        name = clean("{} - {}".format(src.Name, label))
        z = tf.OfPoint(XYZ(0, 0, src.ProjectElevation)).Z
        tx = Transaction(doc, "Level " + name)
        tx.Start()
        try:
            level = host_levels.get(name)
            if level is None:
                level = Level.Create(doc, z)
                level.Name = name
                kind = link_doc.GetElement(src.GetTypeId()).get_Parameter(
                    BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
                if kind in types:
                    level.ChangeTypeId(types[kind])
                story = level.get_Parameter(BuiltInParameter.LEVEL_IS_BUILDING_STORY)
                src_story = src.get_Parameter(BuiltInParameter.LEVEL_IS_BUILDING_STORY)
                if story and src_story and not story.IsReadOnly:
                    story.Set(src_story.AsInteger())
            doc.Regenerate()
            if abs(level.ProjectElevation - z) > TOL:
                level.Elevation = level.Elevation + (z - level.ProjectElevation)
            missed = boxes and not set_scope_box(
                src, level, boxes, BuiltInParameter.DATUM_VOLUME_OF_INTEREST)
            if tx.Commit() != TransactionStatus.Committed:
                raise Exception("Revit rolled the change back")
            host_levels[name] = level
            result[src.Id.Value] = level
            if missed:
                failed.append("Level {}: scope box not assigned".format(name))
        except Exception as ex:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
            failed.append("Level {}: {}".format(name, str(ex).split("\n")[0]))
    return result


def make_plan(src, link_doc, tf, levels):
    src_level = src.GenLevel
    if src_level is None:
        raise Exception("linked plan has no level")
    level = levels.get(src_level.Id.Value)
    if level is None:
        raise Exception("level '{}' was not copied".format(src_level.Name))
    view = ViewPlan.Create(doc, family_type(PLAN_FAMILY[src.ViewType]).Id, level.Id)
    view.ViewTemplateId = ElementId.InvalidElementId
    view.Scale = src.Scale

    # view range, kept at the same real heights
    src_range, new_range = src.GetViewRange(), view.GetViewRange()
    for plane in (PlanViewPlane.TopClipPlane, PlanViewPlane.CutPlane,
                  PlanViewPlane.BottomClipPlane, PlanViewPlane.ViewDepthPlane):
        level_id = src_range.GetLevelId(plane)
        ref = link_doc.GetElement(level_id)
        if isinstance(ref, Level):
            height = tf.OfPoint(XYZ(0, 0, ref.ProjectElevation)).Z + src_range.GetOffset(plane)
            new_range.SetLevelId(plane, PlanViewRange.Current)
            new_range.SetOffset(plane, height - level.ProjectElevation)
        else:
            new_range.SetLevelId(plane, level_id)
            if level_id != PlanViewRange.Unlimited:
                new_range.SetOffset(plane, src_range.GetOffset(plane))
    view.SetViewRange(new_range)

    return view


def model_outline(src, link_doc):
    """Corners, in link coordinates, around the model elements a plan shows."""
    xs, ys = [], []
    for el in FilteredElementCollector(link_doc, src.Id).WhereElementIsNotElementType():
        if el.Category is None or el.Category.CategoryType != CategoryType.Model:
            continue
        if el.Category.Id.Value in SITE_CATEGORIES:
            continue
        bb = el.get_BoundingBox(None)
        if bb is None:
            continue
        xs += [bb.Min.X, bb.Max.X]
        ys += [bb.Min.Y, bb.Max.Y]
    if not xs:
        return []
    x0, x1, y0, y1 = min(xs) - 3, max(xs) + 3, min(ys) - 3, max(ys) + 3
    return [XYZ(x0, y0, 0), XYZ(x1, y0, 0), XYZ(x1, y1, 0), XYZ(x0, y1, 0)]


def crop_plan(src, link_doc, tf, view):
    """Crops the host plan to where this copy of the building actually is."""
    if src.CropBoxActive:
        shape = list(src.GetCropRegionShapeManager().GetCropShape())
        corners = [c.GetEndPoint(0) for c in shape[0]] if shape else []
    else:
        corners = model_outline(src, link_doc)
    if not corners:
        return
    z = view.GenLevel.ProjectElevation
    pts = [tf.OfPoint(c) for c in corners]
    pts = [XYZ(p.X, p.Y, z) for p in pts]
    loop = CurveLoop()
    for i in range(len(pts)):
        loop.Append(Line.CreateBound(pts[i], pts[(i + 1) % len(pts)]))
    view.CropBoxActive = True
    view.GetCropRegionShapeManager().SetCropShape(loop)
    view.CropBoxVisible = src.CropBoxVisible


# ---------------------------------------------------------------- sections / elevations
def cut_geometry(src, tf):
    """Cut-plane corners, view direction, up and depth of a linked view, in host space."""
    box = src.CropBox
    t = box.Transform
    cut_z = t.Inverse.OfPoint(src.Origin).Z
    a, b = box.Min, box.Max
    near = [tf.OfPoint(t.OfPoint(XYZ(x, y, cut_z)))
            for x in (a.X, b.X) for y in (a.Y, b.Y)]
    direction = tf.OfVector(src.ViewDirection).Normalize()  # towards the viewer
    up = tf.OfVector(src.UpDirection).Normalize()
    param = src.get_Parameter(BuiltInParameter.VIEWER_BOUND_OFFSET_FAR)
    depth = param.AsDouble() if param else 0.0
    if depth < 0.01:
        depth = max(b.Z - a.Z, 10.0)
    return near, direction, up, depth


def set_depth(view, depth):
    clip = view.get_Parameter(BuiltInParameter.VIEWER_BOUND_FAR_CLIPPING)
    if clip and not clip.IsReadOnly and clip.AsInteger() == 0:
        clip.Set(1)
    far = view.get_Parameter(BuiltInParameter.VIEWER_BOUND_OFFSET_FAR)
    if far and not far.IsReadOnly:
        far.Set(depth)


def make_section(src, tf):
    detail = src.ViewType == ViewType.Detail
    near, direction, up, depth = cut_geometry(src, tf)
    pts = near + [p.Subtract(direction.Multiply(depth)) for p in near]
    type_id = family_type(ViewFamily.Detail if detail else ViewFamily.Section).Id
    # try both box orientations and keep the one that looks the right way
    for z_axis in (direction, direction.Negate()):
        t = Transform.Identity
        t.Origin = near[0]
        t.BasisX = up.CrossProduct(z_axis).Normalize()
        t.BasisY = up
        t.BasisZ = z_axis
        local = [t.Inverse.OfPoint(p) for p in pts]
        box = BoundingBoxXYZ()
        box.Transform = t
        box.Min = XYZ(min(p.X for p in local), min(p.Y for p in local), min(p.Z for p in local))
        box.Max = XYZ(max(p.X for p in local), max(p.Y for p in local), max(p.Z for p in local))
        create = ViewSection.CreateDetail if detail else ViewSection.CreateSection
        view = create(doc, type_id, box)
        doc.Regenerate()
        if view.ViewDirection.DotProduct(direction) > 0.99:
            view.ViewTemplateId = ElementId.InvalidElementId
            view.Scale = src.Scale
            set_depth(view, depth)
            return view
        doc.Delete(view.Id)
    raise Exception("could not orient the section")


def make_elevation(src, tf):
    near, direction, up, depth = cut_geometry(src, tf)
    plan = next((v for v in FilteredElementCollector(doc).OfClass(ViewPlan)
                 if not v.IsTemplate and v.ViewType == ViewType.FloorPlan), None)
    if plan is None:
        raise Exception("needs at least one floor plan in the host file")
    centre = XYZ(sum(p.X for p in near) / 4, sum(p.Y for p in near) / 4,
                 sum(p.Z for p in near) / 4)
    marker = ElevationMarker.CreateElevationMarker(
        doc, family_type(ViewFamily.Elevation).Id, centre, src.Scale)
    view = marker.CreateElevation(doc, plan.Id, 0)
    view.ViewTemplateId = ElementId.InvalidElementId
    doc.Regenerate()
    angle = view.ViewDirection.AngleOnPlaneTo(direction, XYZ.BasisZ)
    axis = Line.CreateBound(centre, centre.Add(XYZ.BasisZ))
    ElementTransformUtils.RotateElement(doc, marker.Id, axis, angle)
    doc.Regenerate()
    shift = direction.Multiply(centre.Subtract(view.Origin).DotProduct(direction))
    ElementTransformUtils.MoveElement(doc, marker.Id, shift)
    doc.Regenerate()

    box = view.CropBox
    local = [box.Transform.Inverse.OfPoint(p) for p in near]
    box.Min = XYZ(min(p.X for p in local), min(p.Y for p in local), box.Min.Z)
    box.Max = XYZ(max(p.X for p in local), max(p.Y for p in local), box.Max.Z)
    view.CropBox = box
    view.CropBoxActive = True
    set_depth(view, depth)
    return view


# ---------------------------------------------------------------- sheets
def owned_ids(source_doc, view):
    ids = List[ElementId]()
    title_block_category = int(BuiltInCategory.OST_TitleBlocks)
    for el in FilteredElementCollector(source_doc, view.Id):
        if (el.OwnerViewId == view.Id and el.Category is not None
                and not isinstance(el, (Viewport, ScheduleSheetInstance))
                and el.Category.Id.Value != title_block_category):
            ids.Add(el.Id)
    return ids


def host_title_block_type_id():
    """First title block type in the host, or InvalidElementId if none."""
    try:
        for symbol in (FilteredElementCollector(doc)
                       .OfCategory(BuiltInCategory.OST_TitleBlocks)
                       .WhereElementIsElementType()):
            return symbol.Id
    except Exception:
        pass
    return ElementId.InvalidElementId


def copy_contents(link_doc, src, target):
    """Copies annotation from a linked view or sheet; returns how many failed."""
    ids = owned_ids(link_doc, src)
    if not ids.Count:
        return 0
    try:
        ElementTransformUtils.CopyElements(src, ids, target, Transform.Identity,
                                           CopyPasteOptions())
        return 0
    except Exception:
        lost = 0
        for i in ids:
            one = List[ElementId]()
            one.Add(i)
            try:
                ElementTransformUtils.CopyElements(src, one, target, Transform.Identity,
                                                   CopyPasteOptions())
            except Exception:
                lost += 1
        return lost


def copy_parameters(src, target):
    """Copies the sheet's text fields and custom parameters, never its number."""
    named = (BuiltInParameter.SHEET_DRAWN_BY, BuiltInParameter.SHEET_CHECKED_BY,
             BuiltInParameter.SHEET_DESIGNED_BY, BuiltInParameter.SHEET_APPROVED_BY,
             BuiltInParameter.SHEET_ISSUE_DATE)
    wanted = [int(b) for b in named]
    for p in src.Parameters:
        custom = p.Id.Value > 0
        if not p.HasValue or not (custom or p.Id.Value in wanted):
            continue
        q = target.LookupParameter(p.Definition.Name)
        if q is None or q.IsReadOnly or q.StorageType != p.StorageType:
            continue
        if p.StorageType == StorageType.String and p.AsString():
            q.Set(p.AsString())
        elif p.StorageType == StorageType.Integer:
            q.Set(p.AsInteger())
        elif p.StorageType == StorageType.Double:
            q.Set(p.AsDouble())


_VIEW_CACHE = {}


def find_view(view_type, name):
    key = (int(view_type), name)
    cached = _VIEW_CACHE.get(key)
    if cached is not None:
        try:
            if not cached.IsTemplate and cached.Name == name:
                return cached
        except Exception:
            pass
    for v in FilteredElementCollector(doc).OfClass(View):
        if not v.IsTemplate and v.ViewType == view_type and v.Name == name:
            _VIEW_CACHE[key] = v
            return v
    return None


def drafting_or_legend(link_doc, src, label, notes):
    if src.ViewType == ViewType.DraftingView:
        # a drafting view can sit on one sheet only, so one per building
        name = clean("{} - {}".format(src.Name, label))
        view = find_view(ViewType.DraftingView, name)
        if view:
            return view
        view = ViewDrafting.Create(doc, family_type(ViewFamily.Drafting).Id)
    else:
        # legends can go on many sheets, so both buildings share one
        name = clean(src.Name)
        view = find_view(ViewType.Legend, name)
        if view:
            return view
        base = next((v for v in FilteredElementCollector(doc).OfClass(View)
                     if not v.IsTemplate and v.ViewType == ViewType.Legend), None)
        if base is None:
            notes.append("Legend '{}': make one empty legend in the host, then "
                         "run again".format(src.Name))
            return None
        view = doc.GetElement(base.Duplicate(ViewDuplicateOption.Duplicate))
        old = owned_ids(doc, view)
        if old.Count:
            doc.Delete(old)
    view.Name = name
    _VIEW_CACHE[(int(view.ViewType), name)] = view
    view.Scale = src.Scale
    lost = copy_contents(link_doc, src, view)
    if lost:
        notes.append("{}: {} items not copied".format(name, lost))
    return view


def place_viewport(link_doc, sheet, src_vp, src_view, view):
    if not Viewport.CanAddViewToSheet(doc, sheet.Id, view.Id):
        return False  # already placed
    title = view.get_Parameter(BuiltInParameter.VIEW_DESCRIPTION)
    src_title = src_view.get_Parameter(BuiltInParameter.VIEW_DESCRIPTION)
    if title and not title.IsReadOnly:
        title.Set((src_title.AsString() if src_title else "") or src_view.Name)
    vp = Viewport.Create(doc, sheet.Id, view.Id, src_vp.GetBoxCenter())
    wanted = link_doc.GetElement(src_vp.GetTypeId()).Name
    for type_id in vp.GetValidTypes():
        if doc.GetElement(type_id).Name == wanted:
            vp.ChangeTypeId(type_id)
            break
    vp.Rotation = src_vp.Rotation
    doc.Regenerate()
    vp.SetBoxCenter(src_vp.GetBoxCenter())
    vp.LabelOffset = src_vp.LabelOffset
    number = src_vp.get_Parameter(BuiltInParameter.VIEWPORT_DETAIL_NUMBER)
    target = vp.get_Parameter(BuiltInParameter.VIEWPORT_DETAIL_NUMBER)
    if number and target and not target.IsReadOnly:
        try:
            target.Set(number.AsString())
        except Exception:
            pass  # number already used on this sheet
    return True


def copy_link_sheets(inst, label, view_map, failed, notes):
    link_doc = inst.GetLinkDocument()
    prefix = label.replace("BLD ", "").replace(" ", "")
    made, placed = 0, 0
    sheets = [s for s in FilteredElementCollector(link_doc).OfClass(ViewSheet)
              if not s.IsPlaceholder]
    host_sheets = dict((s.SheetNumber, s) for s in FilteredElementCollector(doc).OfClass(ViewSheet))
    title_block_type = host_title_block_type_id()
    for src in sorted(sheets, key=lambda s: s.SheetNumber):
        number = clean("{}-{}".format(prefix, src.SheetNumber))
        tx = Transaction(doc, "Sheet " + number)
        tx.Start()
        try:
            sheet = host_sheets.get(number)
            is_new = sheet is None
            if is_new:
                sheet = ViewSheet.Create(doc, title_block_type)
                sheet.Name = clean("{} - {}".format(src.Name, label))
                lost = copy_contents(link_doc, src, sheet)
                if lost:
                    notes.append("{}: {} sheet items not copied".format(number, lost))
                copy_parameters(src, sheet)
                sheet.SheetNumber = number
                doc.Regenerate()
            count = 0
            for vp_id in src.GetAllViewports():
                src_vp = link_doc.GetElement(vp_id)
                src_view = link_doc.GetElement(src_vp.ViewId)
                if src_view.ViewType in (ViewType.DraftingView, ViewType.Legend):
                    view = drafting_or_legend(link_doc, src_view, label, notes)
                else:
                    view = view_map.get((inst.Id.Value, src_view.Id.Value))
                    if view is None:
                        notes.append("{}: '{}' not placed".format(number, src_view.Name))
                if view is not None and place_viewport(link_doc, sheet, src_vp,
                                                       src_view, view):
                    count += 1
            for item in FilteredElementCollector(link_doc, src.Id).OfClass(ScheduleSheetInstance):
                if not item.IsTitleblockRevisionSchedule:
                    notes.append("{}: schedule '{}' not placed".format(
                        number, link_doc.GetElement(item.ScheduleId).Name))
            if tx.Commit() != TransactionStatus.Committed:
                raise Exception("Revit rolled the change back")
            host_sheets[number] = sheet
            made += 1 if is_new else 0
            placed += count
        except Exception as ex:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
            failed.append("Sheet {}: {}".format(number, str(ex).split("\n")[0]))
            print(traceback.format_exc())
    return made, placed


# ---------------------------------------------------------------- main
def assign(view, inst, src, others):
    settings = RevitLinkGraphicsSettings()
    settings.LinkVisibilityType = LinkVisibility.ByLinkView
    settings.LinkedViewId = src.Id
    view.SetLinkOverrides(inst.Id, settings)
    hide = List[ElementId]()
    for other in others:
        if other.CanBeHidden(view):
            hide.Add(other.Id)
    if hide.Count:
        view.HideElements(hide)


def main():
    links = all_links()
    if not links:
        qol_ui.message("No loaded Revit links in this file.", TITLE)
        return
    answer = ask(links)
    if not answer:
        return
    chosen, types, sheets_only, with_sheets = answer

    existing = dict(((v.ViewType, v.Name), v) for v in
                    FilteredElementCollector(doc).OfClass(View) if not v.IsTemplate)
    created, updated, failed = 0, 0, []
    view_map, notes, sheet_count, port_count = {}, [], 0, 0

    group = TransactionGroup(doc, TITLE)
    group.Start()
    for inst, label in chosen:
        link_doc = inst.GetLinkDocument()
        tf = inst.GetTotalTransform()
        others = [i for i, _ in links
                  if i.Id != inst.Id and i.GetTypeId() == inst.GetTypeId()]
        boxes = copy_scope_boxes(link_doc, tf, label, failed)
        levels = copy_levels(link_doc, tf, label, boxes, failed)
        for src in source_views(link_doc, types, sheets_only):
            name = clean("{} - {}".format(src.Name, label))
            tx = Transaction(doc, name)
            tx.Start()
            try:
                view = existing.get((src.ViewType, name))
                is_new = view is None
                if is_new:
                    if src.ViewType in PLAN_FAMILY:
                        view = make_plan(src, link_doc, tf, levels)
                    elif src.ViewType in (ViewType.Section, ViewType.Detail):
                        view = make_section(src, tf)
                    else:
                        view = make_elevation(src, tf)
                    view.Name = name
                    view.DetailLevel = src.DetailLevel
                if src.ViewType in PLAN_FAMILY:
                    if not set_scope_box(src, view, boxes):
                        crop_plan(src, link_doc, tf, view)
                assign(view, inst, src, others)
                if tx.Commit() != TransactionStatus.Committed:
                    raise Exception("Revit rolled the change back")
                existing[(src.ViewType, name)] = view
                view_map[(inst.Id.Value, src.Id.Value)] = view
                if is_new:
                    created += 1
                else:
                    updated += 1
            except Exception as ex:
                if tx.HasStarted() and not tx.HasEnded():
                    tx.RollBack()
                failed.append("{}: {}".format(name, str(ex).split("\n")[0]))
        if with_sheets:
            made, placed = copy_link_sheets(inst, label, view_map, failed, notes)
            sheet_count += made
            port_count += placed
    group.Assimilate()

    text = ("Views created: {}\nViews re-assigned: {}\nSheets created: {}\n"
            "Views placed: {}\nFailed: {}\nNotes: {}").format(
        created, updated, sheet_count, port_count, len(failed), len(notes))
    report = failed + notes
    if report:
        text += "\n\n" + "\n".join(report[:25])
        print("\n".join(report))
    qol_ui.message(text, TITLE)


main()
