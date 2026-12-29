#! python3
# -*- coding: utf-8 -*-
"""Revit Link Tools (Link Manager + Link Transfer, two tabs)

TAB 1 - LINK MANAGER: select project views, then show / hide each Revit link
  and choose "By Host View" or a view of the linked model.
TAB 2 - LINK TRANSFER: choose one source view and one or more target views,
  then copy link display settings. The linked view / display mode is retained
  on each target by default; transfer it from the source only when requested.

In the Link Manager, the views SELECTED (highlighted) on the left are the targets
(Ctrl/Shift-click or Ctrl+A for several). Views with queued changes are coloured;
views with the same queued change share a colour and are grouped at the top.
In the Link Transfer target list, click a checkbox or its view name to tick / untick;
Ctrl-click / Shift-click select several rows without ticking. Ctrl+A selects
all rows. The source-view list uses a single highlighted selection.

Nothing is changed until you click Apply Changes (one undo step).
"""

__title__ = "Link\nTools"
__author__ = ""

import os
import tempfile
import traceback

import clr
clr.AddReference("RevitAPI")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    FilteredElementCollector, View, ViewType,
    RevitLinkInstance, LinkVisibility, RevitLinkGraphicsSettings,
    ExternalFileUtils, ModelPathUtils, ElementId, Transaction, SubTransaction
)
from System.Windows.Forms import (
    Form, Label, ComboBox, ComboBoxStyle, TextBox, Button, GroupBox, Panel,
    AnchorStyles, FormStartPosition, FormBorderStyle, DialogResult, FlatStyle,
    CheckBox, TabControl,
    TabPage, ScrollBars, ListView, ListViewItem, ColumnHeaderStyle, ImageList,
    ColorDepth, Keys, Control, MouseButtons, ListViewHitTestLocations,
    TextRenderer, TextFormatFlags, View as WinView, Timer
)
from System.Drawing import (
    Point, Size, Rectangle, Font, FontStyle, Color, Bitmap, Graphics, Pen, SolidBrush)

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

try:
    from pyrevit import script
    output = script.get_output()
    output = qol_ui.style_output(output)
except Exception:
    output = None

APP_TITLE = "Revit Link Tools"
doc = __revit__.ActiveUIDocument.Document
active_view = __revit__.ActiveUIDocument.ActiveView


def alert(message, title=APP_TITLE):
    qol_ui.message(message, title)


if doc.IsFamilyDocument:
    alert("Open a project (not a family) and run again.")
    raise SystemExit


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------
def element_id_value(element_id):
    try:
        return int(element_id.Value)
    except Exception:
        try:
            return int(element_id.IntegerValue)
        except Exception:
            return -1


def safe_text(value):
    try:
        return str(value)
    except Exception:
        return ""


def enum_text(value):
    try:
        return value.ToString()
    except Exception:
        return safe_text(value)


def has_view_template(view):
    try:
        return element_id_value(view.ViewTemplateId) != -1
    except Exception:
        return False


def get_external_file_name(link_type_id):
    try:
        external_ref = ExternalFileUtils.GetExternalFileReference(doc, link_type_id)
        model_path = external_ref.GetPath()
        visible_path = ModelPathUtils.ConvertModelPathToUserVisiblePath(model_path)
        if visible_path:
            return str(visible_path).replace("\\", "/").split("/")[-1]
    except Exception:
        pass
    return None


def link_status_text(link_type):
    try:
        status = str(link_type.GetLinkedFileStatus())
        if status != "Loaded":
            return status
    except Exception:
        pass
    return None


def get_link_display_name(link_type, link_type_id, instances, instance_count):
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


def get_view_display_name(view):
    try:
        label = "{}  |  {}".format(str(view.ViewType), view.Name)
    except Exception:
        label = safe_text(view.Name)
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


EXCLUDED_VIEW_TYPES = set([
    "DrawingSheet", "Schedule", "ProjectBrowser", "SystemBrowser", "Internal",
    "Undefined", "CostReport", "Legend", "DraftingView", "Report",
    "ReportSheet", "ColumnSchedule", "PanelSchedule", "LoadsReport",
    "PresureLossReport", "SystemsAnalysisReport", "Rendering", "Walkthrough"
])


def is_linkable_view(view):
    try:
        if view is None or view.IsTemplate:
            return False
        return enum_text(view.ViewType) not in EXCLUDED_VIEW_TYPES
    except Exception:
        return False


# ---------------------------------------------------------------------
# Collect project views in a stable Project Browser-style order
# ---------------------------------------------------------------------
all_views_by_key = {}
for _v in FilteredElementCollector(doc).OfClass(View).ToElements():
    if is_linkable_view(_v):
        all_views_by_key[element_id_value(_v.Id)] = _v

# Revit's Project Browser organization can be customized per project. This
# list groups views by ViewType first, then sorts each group by view name.
view_records = sorted(
    [{"key": k, "element": v,
      "view_type": enum_text(v.ViewType),
      "label": get_view_display_name(v)}
     for k, v in all_views_by_key.items()],
    key=lambda r: (r["view_type"].lower(), safe_text(r["element"].Name).lower(), r["key"]))

# One row per link TYPE
link_type_info = {}
for instance in (FilteredElementCollector(doc).OfClass(RevitLinkInstance)
                 .WhereElementIsNotElementType().ToElements()):
    try:
        type_id = instance.GetTypeId()
        type_key = element_id_value(type_id)
        link_type = doc.GetElement(type_id)
        if link_type is None:
            continue
        info = link_type_info.setdefault(type_key, {
            "element": link_type, "count": 0, "id": type_id, "instances": []})
        info["count"] += 1
        info["instances"].append(instance)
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
                if is_linkable_view(v)]
            linked_views.sort(key=lambda v: (str(v.Name).lower(), str(v.ViewType).lower()))
        except Exception:
            linked_views = []
    link_records.append({
        "key": key, "id": info["id"], "element": info["element"],
        "count": info["count"], "instances": info["instances"],
        "linked_doc": linked_doc, "linked_views": linked_views,
        "display": get_link_display_name(info["element"], info["id"],
                                         info["instances"], info["count"]),
    })
link_records.sort(key=lambda x: x["display"].lower())
link_record_by_key = {r["key"]: r for r in link_records}
instance_by_key = {}
for _record in link_records:
    for _instance in _record["instances"]:
        instance_by_key[element_id_value(_instance.Id)] = _instance

if not link_records:
    alert("This project has no Revit links.")
    raise SystemExit

# ---------------------------------------------------------------------
# Check lists: tick by clicking the box or the name, Ctrl/Shift select rows
# ---------------------------------------------------------------------
def make_state_glyphs(size=20):
    """Three finished checkbox bitmaps: 0 = grey outline, 1 = orange + tick, 2 = mixed.

    The glyphs live in the ListView's own state image list, so Windows paints
    them natively on every repaint - the boxes no longer depend on the
    owner-draw callback being used by that particular PC."""
    size = max(8, int(size))
    box = max(8, int(round(size * 0.8)))
    inset = (size - box) // 2
    edge_width = float(max(1, int(round(size / 20.0))))
    glyphs = []
    for state in (0, 1, 2):
        bmp = Bitmap(size, size)
        g = Graphics.FromImage(bmp)
        try:
            g.Clear(Color.Transparent)
            g.SmoothingMode = qol_ui.SDD2.SmoothingMode.HighSpeed
            rect = Rectangle(inset, inset, box - 1, box - 1)
            fill = SolidBrush(qol_ui.color("accent") if state == 1 else qol_ui.color("field"))
            edge = Pen(qol_ui.color("accent") if state else qol_ui.color("muted"), edge_width)
            g.FillRectangle(fill, rect)
            g.DrawRectangle(edge, rect)
            fill.Dispose()
            edge.Dispose()
            g.SmoothingMode = qol_ui.SDD2.SmoothingMode.AntiAlias
            if state == 1:
                tick = Pen(qol_ui.color("bg"), float(max(2, int(round(size / 10.0)))))
                x0, y0 = inset + box * 0.22, inset + box * 0.52
                x1, y1 = inset + box * 0.42, inset + box * 0.72
                x2, y2 = inset + box * 0.78, inset + box * 0.28
                g.DrawLine(tick, float(x0), float(y0), float(x1), float(y1))
                g.DrawLine(tick, float(x1), float(y1), float(x2), float(y2))
                tick.Dispose()
            elif state == 2:
                pad = max(3, int(box * 0.28))
                dot = SolidBrush(qol_ui.color("accent"))
                g.FillRectangle(dot, inset + pad, inset + pad, box - 1 - pad * 2, box - 1 - pad * 2)
                dot.Dispose()
        finally:
            g.Dispose()
        glyphs.append(bmp)
    return glyphs


def make_state_images(size=20, glyphs=None):
    """ImageList for the ListView state images, built from the checkbox glyphs."""
    if not glyphs:
        try:
            glyphs = make_state_glyphs(size)
        except Exception:
            glyphs = []
            checked_size = max(1, int(size))
            for _state in (0, 1, 2):
                blank = Bitmap(checked_size, checked_size)
                painter = Graphics.FromImage(blank)
                painter.Clear(Color.Transparent)
                painter.Dispose()
                glyphs.append(blank)
    size = glyphs[0].Width
    images = ImageList()
    images.ImageSize = Size(size, size)
    images.ColorDepth = ColorDepth.Depth32Bit
    for bmp in glyphs:
        images.Images.Add(bmp)
    return images


HIT_STATE = int(ListViewHitTestLocations.StateImage)
HIT_TEXT = int(ListViewHitTestLocations.Label) | int(ListViewHitTestLocations.Image)
MODIFIER_MASK = int(Keys.Control) | int(Keys.Shift)


class CheckList(object):
    """ListView with its own checkboxes (0/1, optionally 2 = mixed).
    - click on the checkbox or the name: toggles it (all selected rows when
      the clicked row is part of a multi-selection)
    - Ctrl/Shift + click on the name: only selects (multi-select)
    - Space toggles the selected rows, Ctrl+A selects all
    - clicking empty space changes nothing
    toggle_on_text=False: only the checkbox toggles, clicking the name just
    selects the row (used for the links list).
    on_change(indices, new_state) is called after a user toggle.

    Tree rows (optional): set_items() entries may be (text, state, level,
    expander) where expander is None (plain row), False (collapsed parent) or
    True (expanded parent). Clicking the arrow, double-clicking the name or
    pressing Right/Left calls on_expand(index)."""

    TREE_INDENT = 18      # px at 96 DPI per nesting level
    TREE_SLOT = 16        # px at 96 DPI reserved for the expand arrow

    def __init__(self, parent, x, y, w, h, anchor, on_change, toggle_on_text=True,
                 on_expand=None):
        self.on_change = on_change
        self.on_expand = on_expand
        self.toggle_on_text = toggle_on_text
        self.levels = []
        self.expanders = []
        self.tree = False
        self.prior_selection = []   # selection as it was just before the last click
        self.states = []        # master copy of the tick states (survives image-list swaps)
        lv = ListView()
        lv.Location = Point(x, y)
        lv.Size = Size(w, h)
        lv.Anchor = anchor
        lv.View = WinView.Details
        lv.HeaderStyle = getattr(ColumnHeaderStyle, "None")
        lv.Columns.Add("", 600)
        lv.MultiSelect = True
        lv.FullRowSelect = False
        lv.HideSelection = False
        lv.CheckBoxes = False
        lv.LabelEdit = False
        lv.OwnerDraw = True
        try:
            self.glyphs = make_state_glyphs()
        except Exception:
            self.glyphs = []
        lv.StateImageList = make_state_images(glyphs=self.glyphs)
        lv.DrawSubItem += self._draw_subitem
        # Windows collapses a multi-selection to the clicked row before
        # MouseDown is raised, so remember what was selected before the click.
        self.before_click = []
        lv.MouseMove += self._remember_selection
        lv.MouseUp += self._remember_selection
        lv.KeyUp += self._remember_selection
        lv.MouseDown += self._mouse_down
        lv.MouseDoubleClick += self._double_click
        lv.KeyDown += self._key_down
        parent.Controls.Add(lv)
        self.lv = lv
        lv.HandleCreated += self._sync_state_image_dpi
        try:
            lv.DpiChangedAfterParent += self._sync_state_image_dpi
        except Exception:
            pass

    def _sync_state_image_dpi(self, sender, args):
        try:
            image_list = self.lv.StateImageList
            target_size = qol_ui.dpi_value(self.lv, 20)
            if image_list is not None and image_list.ImageSize.Width != target_size:
                old_glyphs = self.glyphs
                self.glyphs = make_state_glyphs(target_size)
                replacement = make_state_images(glyphs=self.glyphs)
                self.lv.StateImageList = replacement
                image_list.Dispose()
                for bmp in old_glyphs:
                    try:
                        bmp.Dispose()
                    except Exception:
                        pass
                self._reapply_states()
                self.lv.Invalidate()
        except Exception:
            pass

    def _reapply_states(self):
        """Restore native state indices from the master copy (a swapped
        StateImageList can reset them to -1, which hides the tick boxes)."""
        try:
            for i, state in enumerate(self.states):
                if i < self.lv.Items.Count:
                    self.lv.Items[i].StateImageIndex = state
        except Exception:
            pass

    def _log_draw_error(self):
        """Write the first tick-drawing error to a file instead of hiding it."""
        if getattr(self, "_draw_error_logged", False):
            return
        self._draw_error_logged = True
        try:
            folder = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "QoLTools")
            if not os.path.isdir(folder):
                os.makedirs(folder)
            with open(os.path.join(folder, "checklist_draw_error.txt"), "w") as handle:
                handle.write(traceback.format_exc())
        except Exception:
            pass

    def _draw_plain_box(self, event):
        """Fallback tick box with fixed pixel sizes; returns the text start x."""
        text_left = event.Bounds.X + 28
        try:
            idx = event.Item.Index
            state = self.states[idx] if 0 <= idx < len(self.states) else 0
            size = 14
            x = event.Bounds.X + 6
            y = event.Bounds.Y + max(0, (event.Bounds.Height - size) // 2)
            orange = Color.FromArgb(255, 166, 65)
            grey = Color.FromArgb(184, 184, 184)
            box = Rectangle(x, y, size, size)
            fill = SolidBrush(orange if state == 1 else Color.FromArgb(42, 42, 42))
            try:
                event.Graphics.FillRectangle(fill, box)
            finally:
                fill.Dispose()
            pen = Pen(orange if state else grey, 1.0)
            try:
                event.Graphics.DrawRectangle(pen, box)
            finally:
                pen.Dispose()
            if state == 1:
                tick = Pen(Color.FromArgb(22, 22, 22), 2.0)
                try:
                    event.Graphics.DrawLine(tick, x + 3, y + 7, x + 6, y + 10)
                    event.Graphics.DrawLine(tick, x + 6, y + 10, x + 11, y + 4)
                finally:
                    tick.Dispose()
            elif state == 2:
                inner = SolidBrush(orange)
                try:
                    event.Graphics.FillRectangle(inner, x + 4, y + 4, size - 8, size - 8)
                finally:
                    inner.Dispose()
        except Exception:
            pass
        return text_left

    def _row_layout(self, control, item_x, index):
        """Client x of the arrow slot, tick box and text for one row."""
        level = self.levels[index] if 0 <= index < len(self.levels) else 0
        indent = level * qol_ui.dpi_value(control, self.TREE_INDENT) if self.tree else 0
        slot = qol_ui.dpi_value(control, self.TREE_SLOT) if self.tree else 0
        arrow_x = item_x + qol_ui.dpi_value(control, 2) + indent
        box_x = item_x + qol_ui.dpi_value(control, 4) + indent + slot
        icon = int(self.glyphs[0].Width) if self.glyphs else qol_ui.dpi_value(control, 20)
        text_x = box_x + icon + qol_ui.dpi_value(control, 6)
        return arrow_x, slot, box_x, icon, text_x

    def _draw_arrow(self, graphics, sender, arrow_x, slot, bounds, expanded):
        """Chevron: > collapsed, v expanded."""
        try:
            cx = arrow_x + slot / 2.0
            cy = bounds.Y + bounds.Height / 2.0
            r = float(qol_ui.dpi_value(sender, 4))
            previous = graphics.SmoothingMode
            graphics.SmoothingMode = qol_ui.SDD2.SmoothingMode.AntiAlias
            pen = Pen(qol_ui.color("text"), float(qol_ui.dpi_value(sender, 1.5)))
            try:
                if expanded:
                    graphics.DrawLine(pen, cx - r, cy - r / 2.0, cx, cy + r / 2.0)
                    graphics.DrawLine(pen, cx, cy + r / 2.0, cx + r, cy - r / 2.0)
                else:
                    graphics.DrawLine(pen, cx - r / 2.0, cy - r, cx + r / 2.0, cy)
                    graphics.DrawLine(pen, cx + r / 2.0, cy, cx - r / 2.0, cy + r)
            finally:
                pen.Dispose()
            graphics.SmoothingMode = previous
        except Exception:
            pass

    def _draw_branch(self, graphics, sender, event, idx, arrow_x, slot):
        """Tree branch lines: a stem under an expanded parent, and a
        vertical + horizontal connector (|- or L) in front of each child row."""
        try:
            level = self.levels[idx] if idx < len(self.levels) else 0
            bounds = event.Bounds
            mid = bounds.Y + bounds.Height // 2
            pen = Pen(qol_ui.color("muted"), 1.0)
            try:
                if level == 0:
                    if idx < len(self.expanders) and self.expanders[idx] is True:
                        stem_x = arrow_x + slot // 2
                        graphics.DrawLine(pen, stem_x, mid + qol_ui.dpi_value(sender, 7),
                                          stem_x, bounds.Bottom - 1)
                else:
                    stem_x = (arrow_x - qol_ui.dpi_value(sender, self.TREE_INDENT)) + slot // 2
                    is_last = idx + 1 >= len(self.levels) or self.levels[idx + 1] < level
                    graphics.DrawLine(pen, stem_x, bounds.Y,
                                      stem_x, mid if is_last else bounds.Bottom - 1)
                    graphics.DrawLine(pen, stem_x, mid,
                                      arrow_x + slot - qol_ui.dpi_value(sender, 2), mid)
            finally:
                pen.Dispose()
        except Exception:
            pass

    def _draw_subitem(self, sender, event):
        """Draw checklist rows with Graphite surfaces and orange selection."""
        qol_ui.set_graphics_quality(event.Graphics, False)
        selected = bool(event.Item.Selected)
        if selected:
            row_back = qol_ui.blend((255, 166, 65), 0.24, "field")
        else:
            row_back = qol_ui.color("field")
        row_brush = SolidBrush(row_back)
        try:
            event.Graphics.FillRectangle(row_brush, event.Bounds)
        finally:
            row_brush.Dispose()

        text_left = event.Bounds.X + 5
        if event.ColumnIndex == 0:
            try:
                idx = event.Item.Index
                state_index = (self.states[idx] if 0 <= idx < len(self.states)
                               else int(event.Item.StateImageIndex))
                arrow_x, slot, icon_x, _icon, text_x = self._row_layout(sender, event.Bounds.X, idx)
                if self.tree:
                    self._draw_branch(event.Graphics, sender, event, idx, arrow_x, slot)
                if self.tree and 0 <= idx < len(self.expanders) and self.expanders[idx] is not None:
                    self._draw_arrow(event.Graphics, sender, arrow_x, slot, event.Bounds,
                                     bool(self.expanders[idx]))
                if state_index >= 0:
                    glyph = self.glyphs[min(state_index, len(self.glyphs) - 1)]
                    icon_size = int(glyph.Width)
                    image_y = event.Bounds.Y + max(0, (event.Bounds.Height - icon_size) // 2)
                    event.Graphics.PixelOffsetMode = qol_ui.SDD2.PixelOffsetMode.Default
                    event.Graphics.InterpolationMode = qol_ui.SDD2.InterpolationMode.NearestNeighbor
                    event.Graphics.DrawImage(glyph, icon_x, image_y, icon_size, icon_size)
                    text_left = icon_x + icon_size + qol_ui.dpi_value(sender, 6)
                elif self.tree:
                    text_left = text_x
            except Exception:
                self._log_draw_error()
                text_left = self._draw_plain_box(event)

        text_bounds = Rectangle(
            text_left, event.Bounds.Y + 1,
            max(1, event.Bounds.Right - text_left - 4),
            max(1, event.Bounds.Height - 2))
        TextRenderer.DrawText(
            event.Graphics, str(event.SubItem.Text), sender.Font,
            text_bounds, qol_ui.color("text"),
            TextFormatFlags.Left | TextFormatFlags.VerticalCenter
            | TextFormatFlags.EndEllipsis)
        if selected:
            border_pen = Pen(qol_ui.color("accent"), float(qol_ui.dpi_value(sender, 2)))
            try:
                event.Graphics.DrawRectangle(
                    border_pen, event.Bounds.X + 1, event.Bounds.Y + 1,
                    max(1, event.Bounds.Width - 3), max(1, event.Bounds.Height - 3))
            finally:
                border_pen.Dispose()

    def set_items(self, entries):
        """entries: [(text, state)] or [(text, state, level, expander)]"""
        lv = self.lv
        lv.BeginUpdate()
        lv.Items.Clear()
        self.before_click = []
        self.states = [int(entry[1]) for entry in entries]
        self.levels = [int(entry[2]) if len(entry) > 2 else 0 for entry in entries]
        self.expanders = [entry[3] if len(entry) > 3 else None for entry in entries]
        self.tree = any(x is not None for x in self.expanders)
        try:
            lv.FullRowSelect = self.tree    # indented rows: any click on the row selects it
        except Exception:
            pass
        widest = 0
        for position, entry in enumerate(entries):
            text, state = entry[0], entry[1]
            item = ListViewItem(text)
            item.StateImageIndex = state
            lv.Items.Add(item)
            try:
                text_width = TextRenderer.MeasureText(text, lv.Font).Width
            except Exception:
                text_width = 7 * len(text)
            _ax, _slot, _bx, _icon, text_x = self._row_layout(lv, 0, position)
            widest = max(widest, text_width + (text_x - 30 if self.tree else 0))
        lv.Columns[0].Width = max(widest + 40, lv.ClientSize.Width)
        lv.EndUpdate()

    def count(self):
        return self.lv.Items.Count

    def get_state(self, index):
        if 0 <= index < len(self.states):
            return self.states[index]
        return int(self.lv.Items[index].StateImageIndex)

    def set_state(self, index, state):
        if 0 <= index < len(self.states):
            self.states[index] = int(state)
        self.lv.Items[index].StateImageIndex = state
        self.lv.Invalidate()

    def set_states(self, states):
        """Replace the tick state of every row (no rows added or removed)."""
        for i, state in enumerate(states):
            if i < len(self.states):
                self.states[i] = int(state)
                if i < self.lv.Items.Count:
                    self.lv.Items[i].StateImageIndex = int(state)
        self.lv.Invalidate()

    def selected_indices(self):
        return sorted(int(i) for i in self.lv.SelectedIndices)

    def _expand(self, index):
        if self.on_expand is not None and 0 <= index < len(self.expanders) \
                and self.expanders[index] is not None:
            self.on_expand(index)

    def _hit_test(self, e):
        """Tree-mode hit test -> (row index, 'arrow' | 'box' | 'text' | 'other') or None."""
        item = self.lv.GetItemAt(2, e.Y)
        if item is None:
            return None
        index = int(item.Index)
        arrow_x, slot, box_x, icon, text_x = self._row_layout(self.lv, item.Bounds.X, index)
        pad = qol_ui.dpi_value(self.lv, 2)
        if self.expanders[index] is not None and arrow_x - pad <= e.X < arrow_x + slot:
            return index, "arrow"
        if box_x - 1 <= e.X <= box_x + icon + pad:
            return index, "box"
        try:
            text_width = TextRenderer.MeasureText(str(item.Text), self.lv.Font).Width
        except Exception:
            text_width = 0
        if text_x <= e.X <= text_x + text_width + pad:
            return index, "text"
        return index, "other"

    def _double_click(self, sender, e):
        if not self.tree or e.Button != MouseButtons.Left:
            return
        hit = self._hit_test(e)
        if hit is not None and hit[1] in ("text", "other"):
            self._expand(hit[0])

    def _toggle(self, indices, first):
        new_state = 0 if self.get_state(first) == 1 else 1
        for i in indices:
            self.set_state(i, new_state)
        self.on_change(indices, new_state)

    def _remember_selection(self, sender, e):
        if int(Control.MouseButtons) == 0 or int(e.Button if hasattr(e, "Button") else 0):
            self.before_click = self.selected_indices()

    def _mouse_down(self, sender, e):
        if e.Button != MouseButtons.Left:
            return
        if self.tree:
            hit = self._hit_test(e)
            if hit is None:
                return
            index, region = hit
            if region == "arrow":
                self._expand(index)
                return
            on_box = region == "box"
            on_text = region == "text"
        else:
            info = self.lv.HitTest(e.X, e.Y)
            if info.Item is None:
                return
            where = int(info.Location)
            on_box = (where & HIT_STATE) != 0
            on_text = (where & HIT_TEXT) != 0
            index = info.Item.Index
        if not (on_box or (on_text and self.toggle_on_text)):
            return
        modifiers = int(Control.ModifierKeys) & MODIFIER_MASK
        if modifiers and not on_box:
            return                      # Ctrl/Shift on the name = select only
        selected = self.selected_indices()
        self.prior_selection = [i for i in self.before_click if i < self.count()] or list(selected)
        if on_box and index in self.before_click and len(self.before_click) > 1:
            selected = [i for i in self.before_click if i < self.count()]
            for i in selected:
                self.lv.Items[i].Selected = True
        indices = selected if (index in selected and len(selected) > 1) else [index]
        self.before_click = selected
        self._toggle(indices, index)

    def _key_down(self, sender, e):
        if e.KeyCode == Keys.Space:
            selected = self.selected_indices()
            if selected:
                self.prior_selection = list(selected)
                self._toggle(selected, selected[0])
            e.Handled = True
            e.SuppressKeyPress = True
        elif self.tree and e.KeyCode in (Keys.Right, Keys.Left):
            selected = self.selected_indices()
            if selected and selected[0] < len(self.expanders):
                state = self.expanders[selected[0]]
                if state is not None and ((e.KeyCode == Keys.Right and not state)
                                          or (e.KeyCode == Keys.Left and state)):
                    self._expand(selected[0])
                    e.Handled = True
        elif e.Control and e.KeyCode == Keys.A:
            for item in self.lv.Items:
                item.Selected = True
            e.Handled = True


# ---------------------------------------------------------------------
# Small UI helpers
# ---------------------------------------------------------------------
LEFT_ANCHOR = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left
ALL_ANCHOR = (AnchorStyles.Top | AnchorStyles.Bottom
              | AnchorStyles.Left | AnchorStyles.Right)
BOTTOM_LEFT = AnchorStyles.Bottom | AnchorStyles.Left
TOP_LR = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right


def add(parent, control, x, y, w, h, anchor=None):
    control.Location = Point(x, y)
    control.Size = Size(w, h)
    if anchor is not None:
        control.Anchor = anchor
    parent.Controls.Add(control)
    return control


def label(parent, text, x, y, w=300, h=20, bold=False, gray=False, anchor=None):
    lab = Label()
    lab.Text = text
    if bold:
        lab.Font = Font("Segoe UI", 9, FontStyle.Bold)
    if gray:
        lab.ForeColor = Color.DimGray
    return add(parent, lab, x, y, w, h, anchor)


def check_box(parent, text, x, y, checked=False):
    """AutoSize: only the box and its text react to clicks, not the empty space."""
    cb = CheckBox()
    cb.Text = text
    cb.AutoSize = True
    cb.Checked = checked
    cb.Location = Point(x, y)
    parent.Controls.Add(cb)
    return cb


def button(parent, text, x, y, w, h=28, anchor=None):
    b = Button()
    b.Text = text
    return add(parent, b, x, y, w, h, anchor)


# ---------------------------------------------------------------------
# Project-view pickers
# ---------------------------------------------------------------------
class TargetPicker(object):
    """Searchable checklist containing every eligible project view."""
    def __init__(self, parent, x, y, w, h, on_changed,
                 title="Target Views", initial_keys=None, toggle_on_text=True):
        self.on_changed = on_changed
        self.title = title
        self.checked_view_keys = set(initial_keys or [])
        self.view_choices = []
        self.views = []

        self.group = add(parent, GroupBox(), x, y, w, h, ALL_ANCHOR)
        self.group.Text = title
        self.search = add(self.group, TextBox(), 10, 22, max(120, w - 178), 24, TOP_LR)
        self.tick_button = button(self.group, "Tick all", w - 160, 20, 70, 26,
                                  AnchorStyles.Top | AnchorStyles.Right)
        self.clear_button = button(self.group, "Clear", w - 82, 20, 72, 26,
                                   AnchorStyles.Top | AnchorStyles.Right)
        self.view_list = CheckList(self.group, 10, 52, w - 20, h - 62,
                                   ALL_ANCHOR, self._views_toggled,
                                   toggle_on_text=toggle_on_text)

        self.search.TextChanged += (lambda sender, args: self.populate_views())
        self.tick_button.Click += self._tick_all_listed
        self.clear_button.Click += self._clear_all_listed

    def layout(self, x, y, w, h):
        s = lambda value: qol_ui.dpi_value(self.group, value)
        self.group.Location = Point(x, y)
        self.group.Size = Size(w, h)
        self.search.Width = max(s(120), w - s(178))
        self.tick_button.Location = Point(w - s(160), s(20))
        self.clear_button.Location = Point(w - s(82), s(20))
        self.view_list.lv.Size = Size(w - s(20), h - s(62))

    def populate_views(self):
        tokens = tokens_of(self.search.Text)
        self.view_choices = [r for r in view_records if matches_all(tokens, r["label"])]
        self.view_list.set_items([
            (record["label"], 1 if record["key"] in self.checked_view_keys else 0)
            for record in self.view_choices])
        self._recompute()

    def _views_toggled(self, indices, new_state):
        for i in indices:
            if i < 0 or i >= len(self.view_choices):
                continue
            key = self.view_choices[i]["key"]
            if new_state == 1:
                self.checked_view_keys.add(key)
            else:
                self.checked_view_keys.discard(key)
        self._recompute()

    def _tick_all_listed(self, sender, args):
        for record in self.view_choices:
            self.checked_view_keys.add(record["key"])
        self.populate_views()

    def _clear_all_listed(self, sender, args):
        for record in self.view_choices:
            self.checked_view_keys.discard(record["key"])
        self.populate_views()

    def _recompute(self):
        self.views = [all_views_by_key[r["key"]] for r in view_records
                      if r["key"] in self.checked_view_keys
                      and r["key"] in all_views_by_key]
        self.group.Text = "{} - {} selected ({} shown)   [T] = view template".format(
            self.title, len(self.views), len(self.view_choices))
        self.on_changed()


class SourceViewPicker(object):
    """Single-select project-view list used to choose the transfer source."""
    def __init__(self, parent, x, y, w, h, on_changed, initial_key=None):
        self.on_changed = on_changed
        self.initial_key = initial_key
        # Remembered even while a search hides the row, so filtering never
        # silently changes the chosen source view.
        self.chosen_key = initial_key
        self.view_choices = []
        self.loading = False

        self.group = add(parent, GroupBox(), x, y, w, h, ALL_ANCHOR)
        self.group.Text = "Source View (choose one)"
        self.search = add(self.group, TextBox(), 10, 22, w - 20, 24, TOP_LR)
        self.view_list = ListView()
        self.view_list.Location = Point(10, 52)
        self.view_list.Size = Size(w - 20, h - 62)
        self.view_list.Anchor = ALL_ANCHOR
        self.view_list.View = WinView.Details
        self.view_list.HeaderStyle = getattr(ColumnHeaderStyle, "None")
        self.view_list.Columns.Add("", 600)
        self.view_list.MultiSelect = False
        self.view_list.FullRowSelect = True
        self.view_list.HideSelection = False
        self.view_list.CheckBoxes = False
        self.view_list.LabelEdit = False
        self.view_list.SelectedIndexChanged += self._selection_changed
        self.group.Controls.Add(self.view_list)
        self.search.TextChanged += (lambda sender, args: self.populate_views())

    def layout(self, x, y, w, h):
        s = lambda value: qol_ui.dpi_value(self.group, value)
        self.group.Location = Point(x, y)
        self.group.Size = Size(w, h)
        self.search.Width = w - s(20)
        self.view_list.Size = Size(w - s(20), h - s(62))

    def selected_key(self):
        return self.chosen_key

    def selected_view(self):
        key = self.selected_key()
        return all_views_by_key.get(key) if key is not None else None

    def populate_views(self):
        selected_key = self.chosen_key
        if selected_key is None:
            selected_key = self.initial_key
        tokens = tokens_of(self.search.Text)
        shown = [r for r in view_records if matches_all(tokens, r["label"])]
        self.loading = True
        self.view_list.BeginUpdate()
        self.view_list.Items.Clear()
        self.view_choices = shown
        selected_index = -1
        widest = 0
        for i, record in enumerate(shown):
            item = ListViewItem(record["label"])
            self.view_list.Items.Add(item)
            try:
                widest = max(widest, TextRenderer.MeasureText(record["label"],
                                                               self.view_list.Font).Width)
            except Exception:
                widest = max(widest, 7 * len(record["label"]))
            if record["key"] == selected_key:
                selected_index = i
        if selected_index < 0 and shown and selected_key not in all_views_by_key:
            selected_index = 0
        if selected_index >= 0:
            self.chosen_key = shown[selected_index]["key"]
            self.view_list.Items[selected_index].Selected = True
            self.view_list.Items[selected_index].Focused = True
            try:
                self.view_list.EnsureVisible(selected_index)
            except Exception:
                pass
        self.view_list.Columns[0].Width = max(widest + 30, self.view_list.ClientSize.Width)
        self.view_list.EndUpdate()
        self.loading = False
        self.on_changed()

    def _selection_changed(self, sender, args):
        if self.loading:
            return
        try:
            indices = list(self.view_list.SelectedIndices)
            if indices:
                index = int(indices[0])
                if 0 <= index < len(self.view_choices):
                    self.chosen_key = self.view_choices[index]["key"]
        except Exception:
            pass
        self.on_changed()


# ---------------------------------------------------------------------
# Link Manager view list: the SELECTED (highlighted) rows are the targets.
# Views with queued changes get a colour swatch + tinted row; views with the
# same queued change share a colour and are grouped together at the top.
# ---------------------------------------------------------------------
SWATCH_COLORS = [(230, 126, 34), (46, 134, 222), (39, 174, 96), (155, 89, 182),
                 (231, 76, 60), (22, 160, 133), (214, 170, 10), (214, 51, 132),
                 (121, 85, 72), (96, 125, 139)]
signature_groups = {}      # change signature -> group number (stable colour)


def swatch_back_color(group):
    return qol_ui.blend(SWATCH_COLORS[group % len(SWATCH_COLORS)], 0.28)


def make_swatch_images(size=16):
    """Index 0 = empty (keeps text aligned), 1.. = palette swatches."""
    size = max(1, int(size))
    scale = float(size) / 16.0
    px = lambda value: max(1, int(round(value * scale)))
    images = ImageList()
    images.ImageSize = Size(size, size)
    images.ColorDepth = ColorDepth.Depth32Bit
    blank = Bitmap(size, size)
    gfx = Graphics.FromImage(blank)
    gfx.Clear(Color.Transparent)
    gfx.Dispose()
    images.Images.Add(blank)
    for r, g, b in SWATCH_COLORS:
        bmp = Bitmap(size, size)
        gfx = Graphics.FromImage(bmp)
        qol_ui.set_graphics_quality(gfx, False)
        gfx.Clear(Color.Transparent)
        swatch = SolidBrush(Color.FromArgb(r, g, b))
        swatch_border = Pen(qol_ui.color("border"), max(1.0, scale))
        try:
            gfx.FillRectangle(swatch, px(1), px(2), px(13), px(12))
            gfx.DrawRectangle(swatch_border, px(1), px(2), px(13), px(12))
        finally:
            swatch.Dispose()
            swatch_border.Dispose()
            gfx.Dispose()
        images.Images.Add(bmp)
    return images


def view_change_signature(view_key):
    """Hashable description of everything queued for a view (empty = no changes)."""
    items = []
    for link_key, state in pending.get(view_key, {}).items():
        items.append((link_key, "visibility", str(bool(state[1]))))
    for inst_key, state in pending_inst.get(view_key, {}).items():
        items.append((state[0], "instance {}".format(inst_key), str(bool(state[1]))))
    for link_key, state in pending_link_views.get(view_key, {}).items():
        linked_id = state[2]
        items.append((link_key, str(state[1]),
                      str(element_id_value(linked_id) if linked_id is not None else -1)))
    return tuple(sorted(items))


def view_change_group(signature):
    if signature not in signature_groups:
        signature_groups[signature] = len(signature_groups)
    return signature_groups[signature]


class ViewSelectList(object):
    """Searchable multi-select list of project views (no checkboxes)."""
    def __init__(self, parent, x, y, w, h, on_changed,
                 title="Project Views", initial_keys=None):
        self.on_changed = on_changed
        self.title = title
        self.selected_keys = set(initial_keys or [])
        self.view_choices = []
        self.views = []
        self.loading = False

        self.group = add(parent, GroupBox(), x, y, w, h, ALL_ANCHOR)
        self.group.Text = title
        self.search = add(self.group, TextBox(), 10, 22, max(120, w - 178), 24, TOP_LR)
        self.select_all_button = button(self.group, "Select all", w - 160, 20, 70, 26,
                                        AnchorStyles.Top | AnchorStyles.Right)
        self.clear_button = button(self.group, "Clear", w - 82, 20, 72, 26,
                                   AnchorStyles.Top | AnchorStyles.Right)

        self.legend = label(self.group, "[T] = view template,  colour = queued change",
                            10, h - 24, w - 20, 18, gray=True,
                            anchor=AnchorStyles.Bottom | AnchorStyles.Left)
        lv = ListView()
        lv.Location = Point(10, 52)
        lv.Size = Size(w - 20, h - 82)
        lv.Anchor = ALL_ANCHOR
        lv.View = WinView.Details
        lv.HeaderStyle = getattr(ColumnHeaderStyle, "None")
        lv.Columns.Add("", 600)
        lv.MultiSelect = True
        lv.FullRowSelect = True
        lv.HideSelection = False
        lv.CheckBoxes = False
        lv.LabelEdit = False
        lv.SmallImageList = make_swatch_images()
        lv.SelectedIndexChanged += self._selection_changed
        lv.KeyDown += self._key_down
        self.group.Controls.Add(lv)
        self.lv = lv
        lv.HandleCreated += self._sync_swatch_image_dpi
        try:
            lv.DpiChangedAfterParent += self._sync_swatch_image_dpi
        except Exception:
            pass

        # selecting many rows fires many events: refresh the link list once
        self.timer = Timer()
        self.timer.Interval = 150
        self.timer.Tick += self._timer_tick

        self.search.TextChanged += (lambda sender, args: self.populate_views())
        self.select_all_button.Click += self._select_all_listed
        self.clear_button.Click += self._clear_listed

    def layout(self, x, y, w, h):
        s = lambda value: qol_ui.dpi_value(self.group, value)
        self.group.Location = Point(x, y)
        self.group.Size = Size(w, h)
        self.search.Width = max(s(120), w - s(178))
        self.select_all_button.Location = Point(w - s(160), s(20))
        self.clear_button.Location = Point(w - s(82), s(20))
        self.lv.Size = Size(w - s(20), h - s(82))
        self.legend.Location = Point(s(10), h - s(24))

    def _sync_swatch_image_dpi(self, sender, args):
        try:
            image_list = self.lv.SmallImageList
            target_size = qol_ui.dpi_value(self.lv, 16)
            if image_list is not None and image_list.ImageSize.Width != target_size:
                replacement = make_swatch_images(target_size)
                self.lv.SmallImageList = replacement
                image_list.Dispose()
                self.lv.Invalidate()
        except Exception:
            pass

    def populate_views(self, notify=True):
        tokens = tokens_of(self.search.Text)
        shown = [r for r in view_records if matches_all(tokens, r["label"])]
        changed, plain = [], []
        for record in shown:
            signature = view_change_signature(record["key"])
            if signature:
                changed.append((view_change_group(signature), record))
            else:
                plain.append(record)
        changed.sort(key=lambda pair: pair[0])      # stable: keeps view order inside a group
        ordered = changed + [(-1, record) for record in plain]

        lv = self.lv
        self.loading = True
        lv.BeginUpdate()
        lv.Items.Clear()
        self.view_choices = [record for group, record in ordered]
        widest = 0
        first_selected = -1
        for index, (group, record) in enumerate(ordered):
            queued = (len(pending.get(record["key"], {}))
                      + len(pending_inst.get(record["key"], {}))
                      + len(pending_link_views.get(record["key"], {})))
            text = record["label"]
            if queued:
                text += "   [{} queued]".format(queued)
            item = ListViewItem(text)
            item.UseItemStyleForSubItems = True
            if group >= 0:
                item.ImageIndex = 1 + (group % len(SWATCH_COLORS))
                item.BackColor = swatch_back_color(group)
            else:
                item.ImageIndex = 0
            lv.Items.Add(item)
            try:
                widest = max(widest, TextRenderer.MeasureText(text, lv.Font).Width)
            except Exception:
                widest = max(widest, 7 * len(text))
            if record["key"] in self.selected_keys:
                item.Selected = True
                if first_selected < 0:
                    first_selected = index
        lv.Columns[0].Width = max(widest + 60, lv.ClientSize.Width)
        lv.EndUpdate()
        if first_selected >= 0:
            try:
                lv.EnsureVisible(first_selected)
            except Exception:
                pass
        self.loading = False
        self._recompute(notify)

    def _recompute(self, notify):
        self.views = [all_views_by_key[r["key"]] for r in view_records
                      if r["key"] in self.selected_keys and r["key"] in all_views_by_key]
        self.group.Text = "{} - {} selected ({} shown)".format(
            self.title, len(self.views), len(self.view_choices))
        if notify:
            self.on_changed()

    def _selection_changed(self, sender, args):
        if self.loading:
            return
        for index, item in enumerate(self.lv.Items):
            if index >= len(self.view_choices):
                break
            key = self.view_choices[index]["key"]
            if item.Selected:
                self.selected_keys.add(key)
            else:
                self.selected_keys.discard(key)
        self._recompute(False)
        self.timer.Stop()
        self.timer.Start()

    def _timer_tick(self, sender, args):
        self.timer.Stop()
        self.on_changed()

    def _key_down(self, sender, e):
        if e.Control and e.KeyCode == Keys.A:
            self.loading = True
            for item in self.lv.Items:
                item.Selected = True
            self.loading = False
            self._selection_changed(None, None)
            e.Handled = True
            e.SuppressKeyPress = True

    def _select_all_listed(self, sender, args):
        for record in self.view_choices:
            self.selected_keys.add(record["key"])
        self.populate_views()

    def _clear_listed(self, sender, args):
        for record in self.view_choices:
            self.selected_keys.discard(record["key"])
        self.populate_views()


# ---------------------------------------------------------------------
# State (everything is queued until Apply)
# pending[viewKey][linkTypeId] = (linkTypeId, visible)
# pending_inst[viewKey][instanceId] = (linkTypeKey, visible)
# pending_link_views[viewKey][targetElementId] = (targetElementId, mode, linkedViewId)
# targetElementId may identify either a RevitLinkType or a RevitLinkInstance.
# copy_ops = [ {source_key, link_keys, target_keys, transfer_linked, copy_hidden, text} ]
# ---------------------------------------------------------------------
pending = {}
pending_inst = {}       # pending_inst[viewKey][instanceKey] = (linkKey, visible)
pending_link_views = {}
copy_ops = []
current_link_keys = []  # link key of every list row (instance rows repeat their link's key)
current_rows = []       # one dict per list row: kind = link | parent | instance
expanded_links = set()  # link keys whose instance rows are shown
current_link_view_choices = []
link_label_to_key = {}
link_combo_choice = {"key": None}    # chosen linked RVT, kept while a search hides it
suppress = {"link_combo": False}


def pending_count():
    return (sum(len(v) for v in pending.values())
            + sum(len(v) for v in pending_inst.values())
            + sum(len(v) for v in pending_link_views.values())
            + len(copy_ops))


# ---------------------------------------------------------------------
# Dialog frame
# ---------------------------------------------------------------------
form = Form()
form.Text = APP_TITLE
form.StartPosition = FormStartPosition.CenterScreen
form.FormBorderStyle = FormBorderStyle.Sizable
form.MinimizeBox = False
form.MaximizeBox = True
form.ClientSize = Size(1260, 820)
form.MinimumSize = Size(1180, 760)
form.BackColor = qol_ui.color("bg")
form.Font = Font("Segoe UI", 9)

# Approved near-neutral Graphite footer band (#222523).
footer_panel = Panel()
footer_panel.Location = Point(0, 698)
footer_panel.Size = Size(form.ClientSize.Width, form.ClientSize.Height - 698)
footer_panel.Anchor = AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Bottom

def draw_footer_separator(sender, event):
    pen = Pen(qol_ui.color("border_deep"), float(qol_ui.dpi_value(sender, 1)))
    try:
        event.Graphics.DrawLine(pen, 0, 0, sender.ClientSize.Width, 0)
    finally:
        pen.Dispose()

footer_panel.Paint += draw_footer_separator
footer_panel.BackColor = qol_ui.color("footer")
form.Controls.Add(footer_panel)
footer_panel.SendToBack()

tabs = add(form, TabControl(), 8, 8, 1244, 690, ALL_ANCHOR)
tab_vis = TabPage()
tab_vis.Text = "Link Manager (show / hide links per view)"
tab_vis.UseVisualStyleBackColor = False
tab_vis.BackColor = qol_ui.color("panel")
tab_copy = TabPage()
tab_copy.Text = "Link Transfer (source view -> target views)"
tab_copy.UseVisualStyleBackColor = False
tab_copy.BackColor = qol_ui.color("panel")
tabs.TabPages.Add(tab_vis)
tabs.TabPages.Add(tab_copy)

status_label = add(form, Label(), 14, 704, 1232, 40,
                   AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right)
status_label.Text = "Select one or more project views to manage their Revit links."
pending_label = add(form, Label(), 14, 770, 800, 24, BOTTOM_LEFT)
pending_label.Text = "No pending changes."
pending_label.Font = Font("Segoe UI", 9, FontStyle.Bold)
cancel_button = button(form, "Cancel", 960, 762, 90, 36,
                       AnchorStyles.Bottom | AnchorStyles.Right)
cancel_button.DialogResult = DialogResult.Cancel
apply_button = button(form, "Apply Changes", 1060, 762, 188, 36,
                      AnchorStyles.Bottom | AnchorStyles.Right)
apply_button.DialogResult = DialogResult.OK
apply_button.Font = Font("Segoe UI", 9, FontStyle.Bold)
qol_ui.style_button(apply_button, "approve")
# Enter in a search box must not apply queued changes by accident.
form.CancelButton = cancel_button


def refresh_pending_label():
    n_vis = sum(len(v) for v in pending.values()) + sum(len(v) for v in pending_inst.values())
    n_set = sum(len(v) for v in pending_link_views.values())
    if n_vis + n_set + len(copy_ops) == 0:
        pending_label.Text = "No pending changes."
    else:
        pending_label.Text = ("Pending: {} visibility change(s), {} source-view setting(s), "
                              "{} copy operation(s).".format(n_vis, n_set, len(copy_ops)))


def vis_views():
    return picker_vis.views


def refresh_view_colors():
    """Re-colour / re-group the left view list after queued changes changed."""
    picker_vis.populate_views(notify=False)


# =====================================================================
# TAB 1 - Link Manager
# =====================================================================
RX = 430       # right-hand panel x
RW = 790       # right-hand panel width

label(tab_vis, "Select views on the left (Ctrl/Shift-click). Tick box = link visible in them (mixed = differs). "
               "Expand a link to select an instance for independent graphics settings.", RX, 8, RW, 20, gray=True)
show_hidden_links_checkbox = check_box(tab_vis, "Show links hidden in ALL target views", RX, 32, checked=True)
filter_label = label(tab_vis, "Filter links:", RX + 470, 35, 70, 18)
link_filter = add(tab_vis, TextBox(), RX + 540, 31, 250, 24)

link_list = None   # created below (needs on_change)


def get_instance_visibility_state(view, instance, link_key):
    """True = visible. Queued instance choice, else queued whole-link choice, else the model."""
    view_key = element_id_value(view.Id)
    inst_key = element_id_value(instance.Id)
    queued_instances = pending_inst.get(view_key, {})
    if inst_key in queued_instances:
        return bool(queued_instances[inst_key][1])
    queued_links = pending.get(view_key, {})
    if link_key in queued_links:
        return bool(queued_links[link_key][1])
    try:
        return not bool(instance.IsHidden(view))
    except Exception:
        return True


def get_link_visibility_state(view, link_key, record):
    states = [get_instance_visibility_state(view, instance, link_key)
              for instance in record.get("instances", [])]
    if not states or all(states):
        return "visible"
    if not any(states):
        return "hidden"
    return "mixed"


def tick_state(flags):
    """1 = all visible, 0 = all hidden, 2 = mixed."""
    if all(flags):
        return 1
    if not any(flags):
        return 0
    return 2


def link_row_state(views, link_key, record):
    flags = []
    for view in views:
        state = get_link_visibility_state(view, link_key, record)
        flags.extend([True] if state == "visible" else [False] if state == "hidden" else [True, False])
    return tick_state(flags)


def instance_row_state(views, instance, link_key):
    return tick_state([get_instance_visibility_state(v, instance, link_key) for v in views])


def get_instance_display_name(instance, number):
    try:
        name = safe_text(instance.Name)
    except Exception:
        name = "Link instance"
    return "Instance {}:  {}   (id {})".format(number, name, element_id_value(instance.Id))


def queue_link_visibility(view_key, record, visible):
    """Queue visibility for ALL instances of a link (drops queued per-instance choices)."""
    pending.setdefault(view_key, {})[record["key"]] = (record["id"], bool(visible))
    queued = pending_inst.get(view_key)
    if queued:
        for instance in record["instances"]:
            queued.pop(element_id_value(instance.Id), None)
        if not queued:
            pending_inst.pop(view_key, None)


def queue_instance_visibility(view_key, link_key, inst_key, visible):
    pending_inst.setdefault(view_key, {})[inst_key] = (link_key, bool(visible))


def get_current_link_view_setting(view, target_id, inherited_type_id=None):
    """Read a type or instance setting. An instance without explicit settings inherits its type."""
    settings = None
    try:
        settings = view.GetLinkOverrides(target_id)
    except Exception:
        settings = None

    # Revit returns None when a RevitLinkInstance has no instance-level override.
    # In that case its effective setting is inherited from the associated type.
    if settings is None and inherited_type_id is not None:
        try:
            if element_id_value(target_id) != element_id_value(inherited_type_id):
                settings = view.GetLinkOverrides(inherited_type_id)
        except Exception:
            settings = None

    if settings is None:
        return ("ByHostView", ElementId.InvalidElementId)
    try:
        mode = enum_text(settings.LinkVisibilityType)
    except Exception:
        mode = "ByHostView"
    try:
        linked_view_id = settings.LinkedViewId
    except Exception:
        linked_view_id = ElementId.InvalidElementId
    return (mode, linked_view_id)


def get_desired_link_view_setting(view, target_key, target_id, record):
    queued = pending_link_views.get(element_id_value(view.Id), {})
    type_key = element_id_value(record["id"])
    if target_key in queued:
        queued_state = queued[target_key]
        if queued_state[1] == "InheritFromType":
            if type_key in queued:
                type_state = queued[type_key]
                return (type_state[1], type_state[2])
            # Inheriting means the link type's current setting, not the
            # instance's old explicit override.
            return get_current_link_view_setting(view, record["id"])
        return (queued_state[1], queued_state[2])
    if target_key != type_key:
        # An unqueued instance row follows its type unless it has its own
        # explicit override; a queued type change is therefore inherited too.
        has_override = False
        try:
            has_override = view.GetLinkOverrides(target_id) is not None
        except Exception:
            has_override = False
        if not has_override:
            if type_key in queued:
                type_state = queued[type_key]
                return (type_state[1], type_state[2])
            return get_current_link_view_setting(view, record["id"])
    return get_current_link_view_setting(view, target_id, record["id"])


def link_view_suffix(record, views, target_id=None):
    """Short text with the current / queued setting for this type or instance."""
    if not record.get("linked_views") and not record.get("linked_doc"):
        return ""
    if target_id is None:
        target_id = record["id"]
    target_key = element_id_value(target_id)
    states = [get_desired_link_view_setting(v, target_key, target_id, record) for v in views]
    if not states:
        return ""
    if all(st[0] == "ByHostView" for st in states):
        return "   ->  By Host View"
    first = states[0]
    if all(st[0] == "ByLinkView" and element_id_value(st[1]) == element_id_value(first[1])
           for st in states):
        name = next((v.Name for v in record.get("linked_views", [])
                     if element_id_value(v.Id) == element_id_value(first[1])), "linked view")
        return "   ->  Linked view: {}".format(name)
    if all(st[0] == "Custom" for st in states):
        return "   ->  Custom"
    return "   ->  mixed source views"


def selected_link_targets():
    """Return unique selected targets, preserving type-vs-instance identity."""
    targets = []
    seen = set()
    for index in link_list.selected_indices():
        if index < 0 or index >= len(current_rows):
            continue
        row = current_rows[index]
        record = link_record_by_key.get(row["link_key"])
        if record is None:
            continue

        if row["kind"] == "instance":
            instance = instance_by_key.get(row["inst_key"])
            if instance is None:
                continue
            target_id = instance.Id
            target_kind = "instance"
            target_label = "instance {}".format(row["inst_key"])
        else:
            target_id = record["id"]
            target_kind = "type"
            target_label = "link type"

        target_key = element_id_value(target_id)
        if target_key in seen:
            continue
        seen.add(target_key)
        targets.append({
            "key": target_key,
            "id": target_id,
            "kind": target_kind,
            "label": target_label,
            "record": record
        })
    return targets


def selected_row_ids():
    return [current_rows[i]["id"] for i in link_list.selected_indices()
            if 0 <= i < len(current_rows)]


def load_link_view_control():
    link_view_combo.Items.Clear()
    current_link_view_choices[:] = []
    targets = selected_link_targets()
    if not targets:
        link_view_combo.Enabled = False
        set_link_view_button.Enabled = False
        reset_instance_override_button.Enabled = False
        link_view_combo.Items.Add("Select one or more link / instance rows above first")
        link_view_combo.SelectedIndex = 0
        return
    reset_instance_override_button.Enabled = all(target["kind"] == "instance" for target in targets)
    record = targets[0]["record"]
    if record is None:
        link_view_combo.Enabled = False
        set_link_view_button.Enabled = False
        return
    selected_link_types = set(target["record"]["key"] for target in targets)
    if len(selected_link_types) > 1:
        link_view_combo.Items.Add("Select rows from one linked RVT at a time")
        link_view_combo.SelectedIndex = 0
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
    tokens = tokens_of(link_view_search.Text)
    matched = 0
    for linked_view in all_linked_views:
        try:
            text = "{}  |  {}".format(str(linked_view.ViewType), str(linked_view.Name))
            if matches_all(tokens, str(linked_view.Name)):
                link_view_combo.Items.Add(text)
                current_link_view_choices.append(("ByLinkView", linked_view.Id))
                matched += 1
        except Exception:
            pass
    if matched == 0:
        link_view_combo.Items.Add("-- No linked views match the search --")
        current_link_view_choices.append((None, None))
    link_view_combo.Enabled = True
    set_link_view_button.Enabled = True
    states = [get_desired_link_view_setting(v, target["key"], target["id"], target["record"])
              for target in targets for v in vis_views()]
    if states and all(s[0] == "ByHostView" for s in states):
        link_view_combo.SelectedIndex = 0
    elif states and all(s[0] == "ByLinkView"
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


def load_links_for_views(*_ignored, **options):
    keep_visible = options.get("keep_visible") or set()
    views = vis_views()
    previously_selected = set(selected_row_ids()) if link_list is not None else set()
    current_link_keys[:] = []
    current_rows[:] = []
    entries = []
    if not views:
        link_list.set_items([])
        load_link_view_control()
        status_label.Text = "Select one or more project views on the left to manage link visibility."
        return
    tokens = tokens_of(link_filter.Text)
    hidden_filtered = 0
    text_filtered = 0
    for record in link_records:
        link_key = record["key"]
        if tokens and not matches_all(tokens, record["display"]):
            text_filtered += 1
            continue
        state = link_row_state(views, link_key, record)
        if ((not show_hidden_links_checkbox.Checked) and state == 0
                and link_key not in keep_visible):
            hidden_filtered += 1
            continue
        instances = sorted(record["instances"], key=lambda i: element_id_value(i.Id))
        # Always expose the child instance row, even when only one placement exists.
        # Otherwise a single-instance link could never receive an instance-level override.
        has_instances = bool(instances)
        expanded = has_instances and link_key in expanded_links
        entries.append((record["display"] + link_view_suffix(record, views), state, 0,
                        expanded if has_instances else None))
        current_rows.append({"kind": "parent" if has_instances else "link", "link_key": link_key,
                             "inst_key": None, "expanded": expanded, "id": ("L", link_key)})
        current_link_keys.append(link_key)
        if expanded:
            for number, instance in enumerate(instances, 1):
                inst_key = element_id_value(instance.Id)
                entries.append((get_instance_display_name(instance, number)
                                + link_view_suffix(record, views, instance.Id),
                                instance_row_state(views, instance, link_key), 1, None))
                current_rows.append({"kind": "instance", "link_key": link_key,
                                     "inst_key": inst_key, "expanded": False, "id": ("I", inst_key)})
                current_link_keys.append(link_key)
    link_list.set_items(entries)
    for i, row in enumerate(current_rows):          # keep the row selection
        if row["id"] in previously_selected:
            link_list.lv.Items[i].Selected = True
    load_link_view_control()
    templated = [v.Name for v in views if has_view_template(v)]
    if not current_link_keys:
        status_label.Text = ("No links to show. Links hidden in all target views are filtered out - "
                             "tick 'Show links hidden in ALL target views' to list them.")
    else:
        status_label.Text = ("{} target view(s). {} link(s) hidden everywhere, {} excluded by the filter. "
                             "Select a parent link or an individual instance row to set its linked view."
                             .format(len(views), hidden_filtered, text_filtered))
    if templated:
        status_label.Text += "  Note: {} target view(s) have a view template; it may block link settings.".format(
            len(templated))


def refresh_row_states():
    """Recompute every row's tick (parents aggregate their instances) without rebuilding."""
    views = vis_views()
    states = []
    for row in current_rows:
        record = link_record_by_key.get(row["link_key"])
        if record is None:
            states.append(0)
        elif row["kind"] == "instance":
            instance = instance_by_key.get(row["inst_key"])
            states.append(instance_row_state(views, instance, row["link_key"])
                          if instance is not None else 0)
        else:
            states.append(link_row_state(views, row["link_key"], record))
    link_list.set_states(states)


def on_link_toggled(indices, new_state):
    """Collapsed link (or a link with one instance): all its instances.
    Expanded link: only the selected instance rows."""
    views = vis_views()
    if not views:
        return
    visible = new_state == 1
    chosen_rows = set(link_list.prior_selection) | set(link_list.selected_indices())
    link_targets = []       # link keys changed for ALL their instances
    inst_targets = []       # (link key, instance key) changed one by one
    for i in indices:
        if i >= len(current_rows):
            continue
        row = current_rows[i]
        if row["kind"] == "instance":
            pair = (row["link_key"], row["inst_key"])
            if pair not in inst_targets:
                inst_targets.append(pair)
        elif row["kind"] == "parent" and row["expanded"]:
            for j in sorted(chosen_rows):
                if 0 <= j < len(current_rows) and current_rows[j]["kind"] == "instance" \
                        and current_rows[j]["link_key"] == row["link_key"]:
                    pair = (row["link_key"], current_rows[j]["inst_key"])
                    if pair not in inst_targets:
                        inst_targets.append(pair)
        elif row["link_key"] not in link_targets:
            link_targets.append(row["link_key"])
    if not link_targets and not inst_targets:
        refresh_row_states()
        status_label.Text = ("This link is expanded: tick/untick only changes the instance rows you have "
                             "selected. Select instance rows first, or collapse the link to change all of its instances.")
        return
    for view in views:
        view_key = element_id_value(view.Id)
        for link_key in link_targets:
            record = link_record_by_key.get(link_key)
            if record is not None:
                queue_link_visibility(view_key, record, visible)
        for link_key, inst_key in inst_targets:
            queue_instance_visibility(view_key, link_key, inst_key, visible)
    parts = []
    if link_targets:
        parts.append("{} link(s)".format(len(link_targets)))
    if inst_targets:
        parts.append("{} instance(s)".format(len(inst_targets)))
    status_label.Text = "Pending: {} set to {} in {} view(s). Click Apply Changes to commit.".format(
        " and ".join(parts), "visible" if visible else "hidden", len(views))
    refresh_row_states()
    refresh_pending_label()
    refresh_view_colors()


def on_link_expand(index):
    if not (0 <= index < len(current_rows)):
        return
    row = current_rows[index]
    if row["kind"] != "parent":
        return
    if row["link_key"] in expanded_links:
        expanded_links.discard(row["link_key"])
    else:
        expanded_links.add(row["link_key"])
    load_links_for_views(keep_visible=set(current_link_keys))


link_list = CheckList(tab_vis, RX, 62, RW, 330, AnchorStyles.Top | AnchorStyles.Left, on_link_toggled,
                      toggle_on_text=False, on_expand=on_link_expand)

label_src = label(tab_vis, "Use this view from the linked RVT (source view) for the selected link / instance row(s):",
                  RX, 402, 700, 20, bold=True)
lbl_link_view_search = label(tab_vis, "Search linked views (all words, any order):", RX, 426, 500, 18)
link_view_search = add(tab_vis, TextBox(), RX, 446, RW, 24)
link_view_combo = add(tab_vis, ComboBox(), RX, 476, 390, 26)
link_view_combo.DropDownStyle = ComboBoxStyle.DropDownList
reset_instance_override_button = button(tab_vis, "Inherit from type", RX + 400, 474, 180, 28)
reset_instance_override_button.Enabled = False
set_link_view_button = button(tab_vis, "Set for target views", RX + 590, 474, 200, 28)
show_all_button = button(tab_vis, "Show All", RX, 520, 90, 30)
hide_all_button = button(tab_vis, "Hide All", RX + 98, 520, 90, 30)
keep_checked_button = button(tab_vis, "Keep Ticked Only", RX + 196, 520, 140, 30)
reset_view_button = button(tab_vis, "Reset queued changes", RX + 344, 520, 170, 30)
tip_vis = label(tab_vis, "Tip: only the CHECKBOX ticks visibility; clicking a name selects the row (Ctrl/Shift for several). "
               "The linked-view control applies to the selected parent link type or individual instance rows. "
               "Use Inherit from type to remove an instance override and follow its parent link type.",
      RX, 566, RW, 40, gray=True)


def on_reset_instance_link_overrides(sender, args):
    views = vis_views()
    targets = selected_link_targets()
    if not views:
        return
    if not targets or any(target["kind"] != "instance" for target in targets):
        status_label.Text = "Select only individual instance rows to restore their link-type settings."
        return
    for target in targets:
        for view in views:
            pending_link_views.setdefault(element_id_value(view.Id), {})[target["key"]] = (
                target["id"], "InheritFromType", None)
    load_links_for_views()
    status_label.Text = ("Pending: {} instance override(s) will inherit from their link type in {} view(s). "
                         "Click Apply Changes to commit.".format(len(targets), len(views)))
    refresh_pending_label()
    refresh_view_colors()


def on_set_link_view(sender, args):
    views = vis_views()
    if not views:
        return
    targets = selected_link_targets()
    if not targets:
        status_label.Text = "Select one or more link / instance rows before assigning a linked-model view."
        return
    selected_link_types = set(target["record"]["key"] for target in targets)
    if len(selected_link_types) > 1:
        status_label.Text = "Select rows from one linked RVT at a time when assigning its linked view."
        return
    choice_index = link_view_combo.SelectedIndex
    if choice_index < 0 or choice_index >= len(current_link_view_choices):
        return
    mode, linked_view_id = current_link_view_choices[choice_index]
    if mode is None:
        status_label.Text = "Choose By Host View or a specific linked-model view."
        return
    for target in targets:
        for view in views:
            pending_link_views.setdefault(element_id_value(view.Id), {})[target["key"]] = (
                target["id"], mode, linked_view_id)
    load_links_for_views()      # refresh the "->" source-view text, keeps the selection
    type_count = sum(1 for target in targets if target["kind"] == "type")
    instance_count = sum(1 for target in targets if target["kind"] == "instance")
    target_parts = []
    if type_count:
        target_parts.append("{} link type(s)".format(type_count))
    if instance_count:
        target_parts.append("{} instance(s)".format(instance_count))
    status_label.Text = "Pending: {} will use {} in {} view(s). Click Apply Changes to commit.".format(
        " and ".join(target_parts),
        "By Host View" if mode == "ByHostView" else "the chosen linked view", len(views))
    refresh_pending_label()
    refresh_view_colors()


def set_all_links(state):
    changed = list(range(link_list.count()))
    link_list.prior_selection = link_list.selected_indices()
    for i in changed:
        link_list.set_state(i, state)
    on_link_toggled(changed, state)


def on_keep_checked_only(sender, args):
    views = vis_views()
    if not views:
        return
    for view in views:
        view_key = element_id_value(view.Id)
        for index, row in enumerate(current_rows):
            if row["kind"] == "parent" and row["expanded"]:
                continue                    # its instance rows decide
            keep = link_list.get_state(index) == 1
            if row["kind"] == "instance":
                queue_instance_visibility(view_key, row["link_key"], row["inst_key"], keep)
            else:
                queue_link_visibility(view_key, link_record_by_key[row["link_key"]], keep)
    load_links_for_views()
    status_label.Text = ("Keep Ticked Only queued for {} view(s): fully ticked links stay visible; "
                         "mixed and unticked links are hidden.".format(len(views)))
    refresh_pending_label()
    refresh_view_colors()


def on_reset_views(sender, args):
    for view in vis_views():
        vk = element_id_value(view.Id)
        pending.pop(vk, None)
        pending_inst.pop(vk, None)
        pending_link_views.pop(vk, None)
    load_links_for_views()
    status_label.Text = "Queued visibility / source-view changes discarded for the selected views."
    refresh_pending_label()
    refresh_view_colors()


# =====================================================================
# TAB 2 - Link Transfer
# =====================================================================
picker_copy = None   # created below


def get_linked_view_name(link_record, linked_view_id):
    target_id = element_id_value(linked_view_id)
    if target_id < 0:
        return "(No linked view assigned)"
    linked_doc = link_record.get("linked_doc")
    if linked_doc is None:
        return "Element ID {} (linked model is not loaded)".format(target_id)
    try:
        linked_view = linked_doc.GetElement(linked_view_id)
        if linked_view is not None:
            return safe_text(linked_view.Name)
    except Exception:
        pass
    return "Element ID {} (view name unavailable)".format(target_id)


def settings_summary(source_view, link_record):
    try:
        settings = source_view.GetLinkOverrides(link_record["id"])
    except Exception as ex:
        return None, "Could not read settings from the source view:\r\n{}".format(safe_text(ex))
    if settings is None:
        return None, ("The Revit API returned no link graphics settings for this link in the source view.\r\n"
                      "Choose a different main view.")
    lines = []
    try:
        lines.append("Link visibility: {}".format(enum_text(settings.LinkVisibilityType)))
    except Exception:
        pass
    try:
        lines.append("Linked view: {}".format(get_linked_view_name(link_record, settings.LinkedViewId)))
    except Exception:
        pass
    explicit_instance_overrides = []
    for instance in link_record.get("instances", []):
        try:
            instance_settings = source_view.GetLinkOverrides(instance.Id)
            if instance_settings is not None:
                explicit_instance_overrides.append((instance, instance_settings))
        except Exception:
            pass
    if explicit_instance_overrides:
        lines.append("Explicit per-instance overrides:")
        for instance, instance_settings in explicit_instance_overrides:
            try:
                instance_mode = enum_text(instance_settings.LinkVisibilityType)
                instance_view = get_linked_view_name(link_record, instance_settings.LinkedViewId)
                lines.append("  Instance {}: {} ({})".format(
                    element_id_value(instance.Id), instance_mode, instance_view))
            except Exception:
                lines.append("  Instance {}: explicit override".format(element_id_value(instance.Id)))
    else:
        lines.append("Per-instance overrides: none (instances inherit link-type settings).")
    for prop_name, title in (("ViewFilterType", "View filters"), ("ViewRange", "View range"),
                             ("ColorFill", "Color fill"), ("ObjectStyles", "Object styles"),
                             ("NestedLinks", "Nested links")):
        try:
            lines.append("{}: {}".format(title, enum_text(getattr(settings, prop_name))))
        except Exception:
            pass
    try:
        lines.append("Discipline: {} ({})".format(
            enum_text(settings.GetDiscipline()), enum_text(settings.GetDisciplineType())))
    except Exception:
        pass
    try:
        lines.append("Phase: {} ({})".format(
            element_id_value(settings.GetPhaseId()), enum_text(settings.GetPhaseType())))
    except Exception:
        pass
    try:
        lines.append("Phase filter: {} ({})".format(
            element_id_value(settings.GetPhaseFilterId()), enum_text(settings.GetPhaseFilterType())))
    except Exception:
        pass
    try:
        lines.append("Detail level: {} ({})".format(
            enum_text(settings.GetViewDetailLevel()), enum_text(settings.GetViewDetailLevelType())))
    except Exception:
        pass
    lines.append("")
    if transfer_linked_check.Checked:
        lines.append("The source linked view / display mode (By Host View or By Linked View) "
                     "will also be transferred to each target view.")
    else:
        lines.append("Each target view keeps its current linked view / display mode; the other settings "
                     "above are copied.")
    if enum_text(settings.LinkVisibilityType).lower() == "custom":
        lines.append("")
        lines.append("CAUTION: Custom mode detected. Not every Custom-tab control is exposed by the API; "
                     "verify category visibility and overrides in the target views afterwards.")
    return settings, "\r\n".join(lines)


def get_selected_source():
    return source_picker.selected_view() if source_picker is not None else None


def get_selected_link():
    return link_record_by_key.get(link_combo_choice["key"])


def update_copy_controls():
    queue_copy_button.Enabled = bool(
        get_selected_source() is not None
        and (get_selected_link() is not None or all_links_check.Checked)
        and picker_copy is not None and picker_copy.views)
    clear_copy_button.Enabled = bool(copy_ops)


def source_link_mode_text(source_view, link_record):
    """Just the source view's link display mode; cheap enough for every link."""
    try:
        settings = source_view.GetLinkOverrides(link_record["id"])
        if settings is not None:
            return enum_text(settings.LinkVisibilityType)
    except Exception:
        pass
    return "could not read"


def refresh_summary():
    source_view = get_selected_source()
    link_record = get_selected_link()
    if source_view is None:
        summary_box.Text = "Select a source view."
    elif all_links_check.Checked:
        lines = ["Every linked RVT will be copied from the source view.", "",
                 "Detected link display modes in the source view:"]
        for rec in link_records:
            lines.append("  {}: {}".format(
                rec["display"], source_link_mode_text(source_view, rec)))
        lines.append("")
        lines.append("Linked view / display mode: " +
                     ("TRANSFERRED from source." if transfer_linked_check.Checked
                      else "retained separately in each target view."))
        summary_box.Text = "\r\n".join(lines)
    elif link_record is None:
        summary_box.Text = "Select a linked RVT file."
    else:
        summary_box.Text = settings_summary(source_view, link_record)[1]
    update_copy_controls()


def populate_link_combo():
    selected_key = link_combo_choice["key"]
    tokens = tokens_of(link_search.Text)
    suppress["link_combo"] = True
    link_combo.Items.Clear()
    link_label_to_key.clear()
    shown = [r for r in link_records if matches_all(tokens, r["display"])]
    chosen = -1
    for i, record in enumerate(shown):
        link_combo.Items.Add(record["display"])
        link_label_to_key[record["display"]] = record["key"]
        if record["key"] == selected_key:
            chosen = i
    if chosen < 0 and shown and selected_key not in link_record_by_key:
        chosen = 0
    if chosen >= 0:
        link_combo_choice["key"] = shown[chosen]["key"]
        link_combo.SelectedIndex = chosen
    else:
        link_combo.SelectedIndex = -1
    suppress["link_combo"] = False
    refresh_summary()


def on_link_combo_changed(sender=None, args=None):
    if suppress["link_combo"]:
        return
    key = link_label_to_key.get(safe_text(link_combo.SelectedItem))
    if key is not None:
        link_combo_choice["key"] = key
    refresh_summary()


def on_queue_copy(sender, args):
    source_view = get_selected_source()
    if source_view is None:
        status_label.Text = "Choose a source view first."
        return
    source_key = element_id_value(source_view.Id)
    if all_links_check.Checked:
        link_keys = [r["key"] for r in link_records]
        link_text = "ALL links ({})".format(len(link_keys))
    else:
        record = get_selected_link()
        if record is None:
            status_label.Text = "Choose a linked RVT first."
            return
        link_keys = [record["key"]]
        link_text = record["display"]
    target_keys = [element_id_value(v.Id) for v in picker_copy.views
                   if element_id_value(v.Id) != source_key]
    if not target_keys:
        status_label.Text = ("No target views selected on the right, or all selected targets are "
                             "the source view. The source view itself is never a target.")
        return
    transfer_linked = transfer_linked_check.Checked
    copy_ops.append({
        "source_key": source_key, "link_keys": link_keys, "target_keys": target_keys,
        "transfer_linked": transfer_linked, "copy_hidden": copy_hidden_check.Checked,
        "text": "{} -> {} target view(s), {}, {}".format(
            source_view.Name, len(target_keys), link_text,
            "linked view transferred" if transfer_linked else "target linked view kept")})
    status_label.Text = ("Queued transfer: {}. The source view's current state is read at Apply time. "
                         "Click Apply Changes to commit.".format(copy_ops[-1]["text"]))
    refresh_pending_label()
    update_copy_controls()


def on_clear_copies(sender, args):
    del copy_ops[:]
    status_label.Text = "Queued transfers cleared."
    refresh_pending_label()
    update_copy_controls()


def on_all_links_toggled(sender, args):
    link_combo.Enabled = not all_links_check.Checked
    link_search.Enabled = not all_links_check.Checked
    refresh_summary()


# Link Transfer controls are placed below two equal-height view selectors.
link_search_label = label(tab_copy, "Search linked RVT files:", 8, 380, 260, 18)
link_search = add(tab_copy, TextBox(), 8, 400, 420, 24)
link_combo = add(tab_copy, ComboBox(), 8, 430, 420, 26)
link_combo.DropDownStyle = ComboBoxStyle.DropDownList
all_links_check = check_box(tab_copy, "Transfer ALL linked RVTs", 8, 460)
transfer_linked_check = check_box(
    tab_copy, "Transfer the linked view / display mode too", 460, 400, False)
copy_hidden_check = check_box(
    tab_copy, "Also transfer the link's hidden / visible state", 460, 428, False)
summary_box = add(tab_copy, TextBox(), 8, 492, 1200, 100)
summary_box.Multiline = True
summary_box.ReadOnly = True
summary_box.ScrollBars = ScrollBars.Vertical
summary_box.WordWrap = True
summary_box.BackColor = qol_ui.color("field")
queue_copy_button = button(tab_copy, "Queue Transfer", 820, 610, 210, 34)
clear_copy_button = button(tab_copy, "Clear Queue", 1040, 610, 168, 34)

picker_copy = None
source_picker = None



def on_form_closing(sender, args):
    if form.DialogResult == DialogResult.OK:
        return
    n = pending_count()
    if n:
        answer = qol_ui.confirm(
            "Discard {} queued change(s) without applying them?".format(n),
            APP_TITLE)
        if not answer:
            args.Cancel = True


# ---- wiring
link_filter.TextChanged += (lambda s, a: load_links_for_views())
link_list.lv.SelectedIndexChanged += (lambda s, a: load_link_view_control())
link_view_search.TextChanged += (lambda s, a: load_link_view_control())
show_hidden_links_checkbox.CheckedChanged += (lambda s, a: load_links_for_views())
set_link_view_button.Click += on_set_link_view
reset_instance_override_button.Click += on_reset_instance_link_overrides
show_all_button.Click += (lambda s, a: set_all_links(1))
hide_all_button.Click += (lambda s, a: set_all_links(0))
keep_checked_button.Click += on_keep_checked_only
reset_view_button.Click += on_reset_views
link_search.TextChanged += (lambda s, a: populate_link_combo())
link_combo.SelectedIndexChanged += (lambda s, a: on_link_combo_changed())
all_links_check.CheckedChanged += on_all_links_toggled
transfer_linked_check.CheckedChanged += (lambda s, a: refresh_summary())
copy_hidden_check.CheckedChanged += (lambda s, a: refresh_summary())
queue_copy_button.Click += on_queue_copy
clear_copy_button.Click += on_clear_copies
form.FormClosing += on_form_closing


def layout_vis(*args):
    width, height = tab_vis.ClientSize.Width, tab_vis.ClientSize.Height
    s = lambda value: qol_ui.dpi_value(tab_vis, value)
    if width < s(700) or height < s(400):
        return
    picker_vis.layout(s(8), s(8), s(410), height - s(16))
    rx = s(RX)
    rw = width - rx - s(8)
    list_h = max(s(120), height - s(62) - s(215))
    filter_label.Location = Point(width - s(8) - s(320), s(35))
    link_filter.Location = Point(width - s(8) - s(250), s(31))
    link_list.lv.Size = Size(rw, list_h)
    y = s(62) + list_h + s(8)
    label_src.Location = Point(rx, y)
    lbl_link_view_search.Location = Point(rx, y + s(24))
    link_view_search.Location = Point(rx, y + s(44))
    link_view_search.Size = Size(rw, s(24))
    link_view_combo.Location = Point(rx, y + s(74))
    link_view_combo.Size = Size(max(s(180), rw - s(410)), s(26))
    reset_instance_override_button.Location = Point(rx + rw - s(400), y + s(72))
    reset_instance_override_button.Size = Size(s(180), s(28))
    set_link_view_button.Location = Point(rx + rw - s(210), y + s(72))
    set_link_view_button.Size = Size(s(200), s(28))
    for i, b in enumerate((show_all_button, hide_all_button, keep_checked_button, reset_view_button)):
        b.Location = Point(b.Location.X, y + s(118))
    tip_vis.Location = Point(rx, y + s(160))
    tip_vis.Size = Size(rw, s(40))


def layout_copy(*args):
    width, height = tab_copy.ClientSize.Width, tab_copy.ClientSize.Height
    s = lambda value: qol_ui.dpi_value(tab_copy, value)
    if width < s(700) or height < s(400) or source_picker is None or picker_copy is None:
        return
    gap = s(8)
    margin = s(8)
    col_w = (width - (margin * 2) - gap) // 2
    selector_h = min(s(360), max(s(270), height - s(276)))
    source_picker.layout(margin, s(8), col_w, selector_h)
    picker_copy.layout(margin + col_w + gap, s(8), col_w, selector_h)

    controls_y = selector_h + s(18)
    link_search_label.Location = Point(margin, controls_y)
    link_search.Location = Point(margin, controls_y + s(20))
    link_search.Width = min(s(440), col_w)
    link_combo.Location = Point(margin, controls_y + s(50))
    link_combo.Width = min(s(440), col_w)
    all_links_check.Location = Point(margin, controls_y + s(80))

    option_x = margin + col_w + gap
    transfer_linked_check.Location = Point(option_x, controls_y + s(20))
    copy_hidden_check.Location = Point(option_x, controls_y + s(48))

    summary_y = controls_y + s(112)
    summary_box.Location = Point(margin, summary_y)
    summary_box.Size = Size(width - margin * 2, max(s(64), height - summary_y - s(54)))
    queue_copy_button.Location = Point(width - s(396), height - s(42))
    clear_copy_button.Location = Point(width - s(178), height - s(42))


tab_vis.SizeChanged += layout_vis
tab_copy.SizeChanged += layout_copy
form.Shown += (lambda s, a: (layout_vis(), layout_copy()))
tabs.SelectedIndexChanged += (lambda s, a: (layout_vis(), layout_copy()))

# The Link Manager starts with the active view selected. The Link Transfer
# target list starts empty to avoid an accidental bulk transfer.
active_view_key = element_id_value(active_view.Id)
picker_vis = ViewSelectList(tab_vis, 8, 8, 410, 640, load_links_for_views,
                            title="Project Views",
                            initial_keys=[active_view_key])
source_picker = SourceViewPicker(tab_copy, 8, 8, 600, 340, refresh_summary,
                                 initial_key=active_view_key)
picker_copy = TargetPicker(tab_copy, 616, 8, 600, 340, update_copy_controls,
                           title="Target Views",
                           initial_keys=[])

picker_vis.populate_views()
source_picker.populate_views()
picker_copy.populate_views()
populate_link_combo()
load_link_view_control()
refresh_pending_label()

qol_ui.style_form(form)

# Reapply after the shared styler so the dedicated footer shade is retained.
footer_color = qol_ui.color("footer")
footer_panel.BackColor = footer_color
status_label.BackColor = footer_color
pending_label.BackColor = footer_color
footer_panel.SendToBack()

qol_ui.use_tab_buttons(form, tabs)
# Link Manager V2 — initial tab highlight fix
#
# INSERT this block immediately AFTER:
#     qol_ui.use_tab_buttons(form, tabs)
#
# This is a small patch for the existing script.py, NOT a standalone
# replacement for the complete Link Manager script.

def refresh_link_tools_tab_state(sender=None, args=None):
    """Reapply tab-button styles after WinForms finishes initializing."""
    try:
        if tabs.TabPages.Count and tabs.SelectedIndex < 0:
            tabs.SelectedIndex = 0

        selected_index = tabs.SelectedIndex
        page_titles = [str(tabs.TabPages[i].Text)
                       for i in range(tabs.TabPages.Count)]

        for control in form.Controls:
            if not isinstance(control, Button):
                continue

            try:
                tab_index = page_titles.index(str(control.Text))
            except ValueError:
                continue

            qol_ui.style_button(
                control,
                "tab-active" if tab_index == selected_index else "tab"
            )
            control.Invalidate()
    except Exception:
        # The visual correction must never prevent Link Manager from opening.
        pass


# Reapply after the native form and TabControl handles have been initialized.
form.Shown += refresh_link_tools_tab_state

# Keep the visual state synchronized when the user changes tabs.
tabs.SelectedIndexChanged += refresh_link_tools_tab_state

def show_link_window():
    """WPF window on .NET 9 or newer, otherwise the WinForms one above."""
    from System import Environment
    if Environment.Version.Major >= 9:
        try:
            import link_manager_wpf
            applied = link_manager_wpf.show(globals())
            return DialogResult.OK if applied else DialogResult.Cancel
        except Exception as error:
            print("Link Manager: new window unavailable ({})".format(error))
    return form.ShowDialog()


dialog_result = show_link_window()


# ---------------------------------------------------------------------
# Report helper
# ---------------------------------------------------------------------
def show_report(lines):
    if output is not None:
        try:
            output.set_title(APP_TITLE)
            for line in lines:
                output.print_md(line)
            return
        except Exception:
            pass
    path = os.path.join(tempfile.gettempdir(), "Link_Tools_Report.txt")
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        os.startfile(path)
    except Exception as ex:
        alert("Could not show the report: {}".format(ex))


def template_hint(view):
    return " (view has a view template)" if has_view_template(view) else ""


def keep_target_visibility(settings, target_settings):
    """Copy the target's display mode (and linked view) onto `settings`.

    Returns the mode the target must report after the overrides are applied.
    """
    mode = target_settings.LinkVisibilityType
    settings.LinkVisibilityType = mode
    if enum_text(mode) in ("ByLinkView", "Custom"):
        try:
            settings.LinkedViewId = target_settings.LinkedViewId
        except Exception:
            pass
    return mode


def run_copy_op(op, copied, failed):
    source_view = all_views_by_key.get(op["source_key"])
    if source_view is None:
        failed.append(("Source view {}".format(op["source_key"]), "no longer exists"))
        return
    for target_key in op["target_keys"]:
        target_view = all_views_by_key.get(target_key)
        if target_view is None:
            failed.append(("View id {}".format(target_key), "no longer exists"))
            continue
        for link_key in op["link_keys"]:
            record = link_record_by_key.get(link_key)
            if record is None:
                continue
            name = "{} / {}".format(target_view.Name, record["display"])
            sub = SubTransaction(doc)
            started = False
            try:
                sub.Start()
                started = True
                fresh = source_view.GetLinkOverrides(record["id"])
                if fresh is None:
                    raise Exception("The source view returned no settings for this link.")
                expected_mode = fresh.LinkVisibilityType
                if not op["transfer_linked"]:
                    current = target_view.GetLinkOverrides(record["id"])
                    if current is not None:
                        expected_mode = keep_target_visibility(fresh, current)
                    else:
                        # No target override means the default By Host View mode.
                        fresh.LinkVisibilityType = LinkVisibility.ByHostView
                        try:
                            fresh.LinkedViewId = ElementId.InvalidElementId
                        except Exception:
                            pass
                        expected_mode = LinkVisibility.ByHostView
                target_view.SetLinkOverrides(record["id"], fresh)
                check = target_view.GetLinkOverrides(record["id"])
                if check is None:
                    raise Exception("Revit did not return link settings after applying them.")
                if enum_text(check.LinkVisibilityType) != enum_text(expected_mode):
                    raise Exception("The target view did not keep the expected link visibility mode.")

                # Also transfer explicit per-instance graphics overrides. A null
                # source instance setting means that instance inherits the link type.
                for instance in record["instances"]:
                    source_instance_settings = source_view.GetLinkOverrides(instance.Id)
                    target_instance_settings = target_view.GetLinkOverrides(instance.Id)
                    if source_instance_settings is None:
                        if op["transfer_linked"]:
                            # Reproduce the source by removing the target override.
                            if target_instance_settings is not None:
                                target_view.RemoveLinkOverrides(instance.Id)
                            continue
                        # The target keeps its instance display mode. Without an
                        # instance override it already follows its link type,
                        # whose graphics were updated above with its mode kept.
                        if target_instance_settings is None:
                            continue
                        instance_settings = source_view.GetLinkOverrides(record["id"])
                        if instance_settings is None:
                            instance_settings = RevitLinkGraphicsSettings()
                        expected_instance_mode = keep_target_visibility(
                            instance_settings, target_instance_settings)
                    else:
                        instance_settings = source_instance_settings
                        expected_instance_mode = instance_settings.LinkVisibilityType
                        if not op["transfer_linked"]:
                            # Keep the target's effective mode. If it has no explicit
                            # instance override, that mode is inherited from the type.
                            current_effective = target_instance_settings
                            if current_effective is None:
                                current_effective = target_view.GetLinkOverrides(record["id"])
                            if current_effective is not None:
                                expected_instance_mode = keep_target_visibility(
                                    instance_settings, current_effective)

                    target_view.SetLinkOverrides(instance.Id, instance_settings)
                    instance_check = target_view.GetLinkOverrides(instance.Id)
                    if instance_check is None:
                        raise Exception("Revit did not return overrides for link instance {}.".format(
                            element_id_value(instance.Id)))
                    if enum_text(instance_check.LinkVisibilityType) != enum_text(expected_instance_mode):
                        raise Exception("Link instance {} did not keep its expected visibility mode.".format(
                            element_id_value(instance.Id)))

                if op["copy_hidden"]:
                    for instance in record["instances"]:
                        ids = List[ElementId]()
                        ids.Add(instance.Id)
                        src_hidden = bool(instance.IsHidden(source_view))
                        tgt_hidden = bool(instance.IsHidden(target_view))
                        if src_hidden and not tgt_hidden and instance.CanBeHidden(target_view):
                            target_view.HideElements(ids)
                        elif (not src_hidden) and tgt_hidden:
                            target_view.UnhideElements(ids)
                sub.Commit()
                copied.append(name)
            except Exception as ex:
                if started:
                    try:
                        sub.RollBack()
                    except Exception:
                        pass
                failed.append((name, safe_text(ex) + template_hint(target_view)))


if dialog_result != DialogResult.OK:
    pass
elif pending_count() == 0:
    alert("No changes were queued.")
else:
    vis_changed, set_changed, unchanged, skipped, errors = [], [], [], [], []
    copied, copy_failed = [], []
    t = Transaction(doc, "Link tools")
    started_transaction = False
    try:
        t.Start()
        started_transaction = True
        # 1. queued transfers (the source view's current Revit state is the source)
        for op in copy_ops:
            run_copy_op(op, copied, copy_failed)

        # 2. per-view visibility choices (applied after copies, so they win)
        for view_key, link_states in pending.items():
            view = all_views_by_key.get(view_key)
            if view is None:
                skipped.append("View id {}: no longer exists.".format(view_key))
                continue
            for link_key, state in link_states.items():
                link_id, desired_visible = state
                record = link_record_by_key.get(link_key)
                link_name = record["display"] if record else "Link id {}".format(link_key)
                try:
                    if doc.GetElement(link_id) is None:
                        skipped.append("{} / {}: link type no longer exists.".format(view.Name, link_name))
                        continue
                    instances = record.get("instances", []) if record else []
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
                    errors.append("{} / {}: {}{}".format(view.Name, link_name, link_error,
                                                         template_hint(view)))

        # 2b. per-instance visibility choices (applied after the whole-link choices, so they win)
        for view_key, inst_states in pending_inst.items():
            view = all_views_by_key.get(view_key)
            if view is None:
                skipped.append("View id {}: no longer exists.".format(view_key))
                continue
            for inst_key in list(inst_states.keys()):
                link_key, desired_visible = inst_states[inst_key]
                record = link_record_by_key.get(link_key)
                link_name = record["display"] if record else "Link id {}".format(link_key)
                entry_name = "{} / {} / instance {}".format(view.Name, link_name, inst_key)
                try:
                    instance = instance_by_key.get(inst_key)
                    if instance is None or doc.GetElement(instance.Id) is None:
                        skipped.append("{}: the link instance no longer exists.".format(entry_name))
                        continue
                    try:
                        instance_hidden = bool(instance.IsHidden(view))
                    except Exception:
                        instance_hidden = False
                    if desired_visible != instance_hidden:
                        unchanged.append(entry_name)
                        continue
                    ids = List[ElementId]()
                    ids.Add(instance.Id)
                    if desired_visible:
                        view.UnhideElements(ids)
                        vis_changed.append("{}: ON".format(entry_name))
                    elif instance.CanBeHidden(view):
                        view.HideElements(ids)
                        vis_changed.append("{}: OFF".format(entry_name))
                    else:
                        skipped.append("{}: this instance cannot be hidden in this view.".format(entry_name))
                except Exception as instance_error:
                    errors.append("{}: {}{}".format(entry_name, instance_error, template_hint(view)))

        # 3. per-view linked-model source view choices. The target ID is either
        # a RevitLinkType ID (parent row) or a RevitLinkInstance ID (child row).
        for view_key, link_settings in pending_link_views.items():
            view = all_views_by_key.get(view_key)
            if view is None:
                skipped.append("View id {}: no longer exists (source-view setting).".format(view_key))
                continue
            for target_key, state in link_settings.items():
                target_id, mode, linked_view_id = state
                target_element = doc.GetElement(target_id)
                instance = instance_by_key.get(target_key)
                record = None
                if instance is not None:
                    record = link_record_by_key.get(element_id_value(instance.GetTypeId()))
                else:
                    record = link_record_by_key.get(target_key)
                link_name = record["display"] if record else "Link id {}".format(target_key)
                target_label = ("instance {}".format(target_key) if instance is not None
                                else "link type")
                entry_name = "{} / {} / {}".format(view.Name, link_name, target_label)
                try:
                    if target_element is None:
                        skipped.append("{}: target link element no longer exists.".format(entry_name))
                        continue

                    if mode == "InheritFromType":
                        if instance is None:
                            raise Exception("Only an individual link instance can inherit from its type.")
                        view.RemoveLinkOverrides(target_id)
                        remaining = view.GetLinkOverrides(target_id)
                        if remaining is not None:
                            raise Exception("Revit did not remove the instance-level override.")
                        set_changed.append("{}: Inherits from link type".format(entry_name))
                        continue

                    # GetLinkOverrides(instance.Id) returns None when the instance
                    # has no explicit override. A fresh settings object creates an
                    # independent instance override without modifying its type.
                    settings = view.GetLinkOverrides(target_id)
                    if settings is None:
                        settings = RevitLinkGraphicsSettings()
                    if mode == "ByHostView":
                        settings.LinkVisibilityType = LinkVisibility.ByHostView
                    elif mode == "ByLinkView":
                        if linked_view_id is None or element_id_value(linked_view_id) == -1:
                            raise Exception("A valid linked-model view was not selected.")
                        if record is None or record.get("linked_doc") is None:
                            raise Exception("The linked model is not loaded; its view cannot be validated.")
                        if record["linked_doc"].GetElement(linked_view_id) is None:
                            raise Exception("The selected view does not belong to this linked model.")
                        settings.LinkVisibilityType = LinkVisibility.ByLinkView
                        settings.LinkedViewId = linked_view_id
                    else:
                        raise Exception("Unsupported display mode: {}".format(mode))

                    view.SetLinkOverrides(target_id, settings)
                    check = view.GetLinkOverrides(target_id)
                    if check is None:
                        raise Exception("Revit did not return link settings after applying them.")
                    if enum_text(check.LinkVisibilityType) != enum_text(mode):
                        raise Exception("Revit did not keep the requested link visibility mode.")
                    if mode == "ByLinkView" and element_id_value(check.LinkedViewId) != element_id_value(linked_view_id):
                        raise Exception("Revit did not keep the requested linked view.")
                    set_changed.append("{}: {}".format(entry_name, mode))
                except Exception as setting_error:
                    errors.append("{} (source-view setting): {}{}".format(
                        entry_name, setting_error, template_hint(view)))

        doc.Regenerate()
        t.Commit()
        started_transaction = False
    except Exception as transaction_error:
        if started_transaction:
            try:
                t.RollBack()
            except Exception:
                pass
            errors.append("Transaction failed and was rolled back: {}\n{}".format(
                transaction_error, traceback.format_exc()))
        else:
            errors.append("Could not start the Revit transaction: {}\n{}".format(
                transaction_error, traceback.format_exc()))

    lines = []
    if errors or copy_failed:
        lines.append("# Link Tools - finished with errors")
    elif skipped:
        lines.append("# Link Tools - finished with warnings")
    else:
        lines.append("# Link Tools - done")
    lines.append("**Settings copied:** {}  |  **Copy failures:** {}  |  **Visibility changes:** {}  |  "
                 "**Source-view settings:** {}  |  **Already in requested state:** {}  |  "
                 "**Skipped:** {}  |  **Errors:** {}".format(
                     len(copied), len(copy_failed), len(vis_changed), len(set_changed),
                     len(unchanged), len(skipped), len(errors)))
    lines.append("Applied in one transaction. Use Ctrl+Z in Revit to undo.")
    for op in copy_ops:
        lines.append("- Transfer: " + op["text"])

    def section(title, items):
        if items:
            lines.append("## {} ({})".format(title, len(items)))
            for item in items:
                lines.append("- " + item)

    section("Errors", errors)
    section("Copy failures", ["{}: {}".format(n, e) for n, e in copy_failed])
    section("Skipped", skipped)
    section("Settings copied", copied)
    section("Visibility changed", vis_changed)
    section("Source-view settings changed", set_changed)
    section("Already in requested state", unchanged)
    if copy_ops:
        lines.append("Note: explicit per-instance link graphics overrides are transferred where present. "
                     "Custom-mode category details should still be checked in Revit after transfer.")
    show_report(lines)
