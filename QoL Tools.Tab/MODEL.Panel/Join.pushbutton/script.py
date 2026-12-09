#! python3
# -*- coding: utf-8 -*-
"""Join Geometry by Material

Joins walls to floors (optionally wall-wall and floor-floor) that touch each
other and share the same material. Works on elements inside model groups
(nested groups are expanded) as well as on ungrouped elements.

Filters (combine freely): whole project or current selection, only elements
visible in the active view, chosen worksets, chosen group types.

Notes
  - Revit applies a join made inside a group to THAT group instance only.
  - Every refused join is listed in the report with Revit's message.
  - Use "Preview only" first: it lists the pairs that would be attempted.
  - Apply is one undo step.
"""

__title__ = "Join by\nMaterial"
__author__ = ""

import sys
import traceback
import uuid

import clr
clr.AddReference("RevitAPI")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

from Autodesk.Revit.DB import (
    BuiltInCategory, ElementId, FailureProcessingResult, FailureSeverity,
    FilteredElementCollector, FilteredWorksetCollector, Floor, Group,
    IFailuresPreprocessor, WorksetKind,
    JoinGeometryUtils, MaterialFunctionAssignment, SubTransaction,
    Transaction, Wall, WallKind
)
from System.Windows.Forms import (
    Form, Label, TextBox, Button, GroupBox, CheckBox, RadioButton, CheckedListBox,
    MessageBox, MessageBoxButtons, MessageBoxIcon, DialogResult,
    FormStartPosition, FormBorderStyle
)
from System.Drawing import Point, Size, Font, FontStyle, Color

# pyrevit.forms is used when this pyRevit build supports it under CPython;
# otherwise the script falls back to standard Windows message boxes.
try:
    from pyrevit import forms
except Exception:
    forms = None

# pyRevit output window (when this pyRevit build supports it under CPython)
try:
    from pyrevit import script
    output = script.get_output()
except Exception:
    output = None

APP_TITLE = "Join Geometry by Material"
uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document


def alert(message, title=APP_TITLE, exit_after=False):
    shown = False
    if forms is not None:
        try:
            forms.alert(message, title=title)
            shown = True
        except Exception:
            shown = False
    if not shown:
        MessageBox.Show(message, title, MessageBoxButtons.OK, MessageBoxIcon.Information)
    if exit_after:
        sys.exit()


if doc.IsFamilyDocument:
    alert("Open a project (not a family) and run again.", exit_after=True)

MM = 1.0 / 304.8
BBOX_TOLERANCE = 5 * MM       # elements closer than this are join candidates
GRID_CELL = 10.0              # feet; spatial hash cell for candidate search
MAX_LIST = 200                # longest list printed per report section


def idv(element_id):
    try:
        return int(element_id.Value)
    except Exception:
        return int(element_id.IntegerValue)


def valid_id(element_id):
    try:
        return element_id is not None and idv(element_id) != -1
    except Exception:
        return False


# ---------------------------------------------------------------------
# Data for the filter lists (worksets, group types)
# ---------------------------------------------------------------------
def load_worksets():
    """[(workset id int, name)] of user worksets; empty if not workshared."""
    result = []
    try:
        if doc.IsWorkshared:
            for ws in FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset):
                result.append((int(ws.Id.IntegerValue), str(ws.Name)))
            result.sort(key=lambda t: t[1].lower())
    except Exception:
        pass
    return result


def load_groups():
    """(group instance id -> (type name, parent group id), {type name: count})."""
    info = {}
    counts = {}
    try:
        model_group_cat = int(BuiltInCategory.OST_IWEModelGroups)
        for g in FilteredElementCollector(doc).OfClass(Group).WhereElementIsNotElementType():
            try:
                if g.Category is not None and idv(g.Category.Id) != model_group_cat:
                    continue  # detail groups
                name = str(g.GroupType.Name)
                parent = idv(g.GroupId) if valid_id(g.GroupId) else -1
                info[idv(g.Id)] = (name, parent)
                counts[name] = counts.get(name, 0) + 1
            except Exception:
                pass
    except Exception:
        pass
    return info, counts


workset_list = load_worksets()
group_info, group_counts = load_groups()
group_names = sorted(group_counts.keys(), key=lambda n: n.lower())


# ---------------------------------------------------------------------
# Options dialog
# ---------------------------------------------------------------------
def ask_options():
    form = Form()
    form.Text = APP_TITLE
    form.StartPosition = FormStartPosition.CenterScreen
    form.FormBorderStyle = FormBorderStyle.FixedDialog
    form.MaximizeBox = False
    form.MinimizeBox = False
    form.ClientSize = Size(1020, 560)
    form.Font = Font("Segoe UI", 9)

    def group(text, x, y, w, h):
        g = GroupBox()
        g.Text = text
        g.Location = Point(x, y)
        g.Size = Size(w, h)
        form.Controls.Add(g)
        return g

    def radio(parent, text, y, checked=False):
        r = RadioButton()
        r.Text = text
        r.Location = Point(14, y)
        r.Size = Size(parent.Width - 28, 22)
        r.Checked = checked
        parent.Controls.Add(r)
        return r

    def check(parent, text, y, checked=False):
        c = CheckBox()
        c.Text = text
        c.Location = Point(14, y)
        c.Size = Size(parent.Width - 28, 22)
        c.Checked = checked
        parent.Controls.Add(c)
        return c

    # ---- left column
    g1 = group("1. Which elements", 14, 12, 480, 112)
    r_project = radio(g1, "Entire project (including elements inside groups)", 24, True)
    r_sel = radio(g1, "Current selection only (selected groups are expanded)", 49)
    c_view = check(g1, "Only elements visible in the active view", 76)

    g2 = group("2. Join these pairs (touching elements only)", 14, 130, 480, 112)
    c_wf = check(g2, "Wall - Floor", 24, True)
    c_ww = check(g2, "Wall - Wall", 49, False)
    c_ff = check(g2, "Floor - Floor", 74, False)

    g3 = group("3. Same material means", 14, 248, 480, 112)
    r_primary = radio(g3, "Core (structural layer) materials are the same", 24, True)
    r_any = radio(g3, "Any shared material (includes finish layers)", 49)
    lbl = Label()
    lbl.Text = "Only materials whose name contains (blank = all):"
    lbl.Location = Point(14, 78)
    lbl.Size = Size(270, 20)
    g3.Controls.Add(lbl)
    t_filter = TextBox()
    t_filter.Location = Point(290, 75)
    t_filter.Size = Size(176, 24)
    g3.Controls.Add(t_filter)

    g4 = group("4. Safety", 14, 366, 480, 92)
    c_cross = check(g4, "Also try joins between DIFFERENT groups / group and non-group", 24, True)
    c_preview = check(g4, "Preview only (no changes; lists the pairs that would be attempted)", 49, True)

    # ---- right column
    g5 = group("Worksets  (tick to limit; none ticked = all worksets)", 510, 12, 496, 200)
    ws_list = CheckedListBox()
    ws_list.Location = Point(14, 24)
    ws_list.Size = Size(468, 164)
    ws_list.CheckOnClick = True
    g5.Controls.Add(ws_list)
    if workset_list:
        for _wid, wname in workset_list:
            ws_list.Items.Add(wname)
    else:
        ws_list.Items.Add("(project is not workshared)")
        ws_list.Enabled = False

    g6 = group("Group types  (tick to limit; none ticked = no group filter)", 510, 220, 496, 238)
    grp_list = CheckedListBox()
    grp_list.Location = Point(14, 24)
    grp_list.Size = Size(468, 160)
    grp_list.CheckOnClick = True
    g6.Controls.Add(grp_list)
    if group_names:
        for gname in group_names:
            grp_list.Items.Add("{}   [{} instance(s)]".format(gname, group_counts[gname]))
    else:
        grp_list.Items.Add("(no model groups in the project)")
        grp_list.Enabled = False
    c_partners = check(g6, "Also allow partners OUTSIDE the ticked groups", 192, False)
    note = Label()
    note.Text = "Off: both elements of a pair must be in the ticked groups."
    note.Location = Point(36, 214)
    note.Size = Size(440, 18)
    note.ForeColor = Color.DimGray
    g6.Controls.Add(note)

    ok = Button()
    ok.Text = "Run"
    ok.Location = Point(796, 500)
    ok.Size = Size(100, 34)
    ok.DialogResult = DialogResult.OK
    form.Controls.Add(ok)
    cancel = Button()
    cancel.Text = "Cancel"
    cancel.Location = Point(906, 500)
    cancel.Size = Size(100, 34)
    cancel.DialogResult = DialogResult.Cancel
    form.Controls.Add(cancel)
    form.AcceptButton = ok
    form.CancelButton = cancel

    if form.ShowDialog() != DialogResult.OK:
        return None

    chosen_worksets = set()
    if workset_list:
        for i in ws_list.CheckedIndices:
            chosen_worksets.add(workset_list[int(i)][0])
    chosen_groups = set()
    if group_names:
        for i in grp_list.CheckedIndices:
            chosen_groups.add(group_names[int(i)])
    return {
        "scope": "selection" if r_sel.Checked else "project",
        "view_only": c_view.Checked,
        "ww": c_ww.Checked, "wf": c_wf.Checked, "ff": c_ff.Checked,
        "mode": "any" if r_any.Checked else "primary",
        "filter": [w for w in str(t_filter.Text or "").lower().split() if w],
        "cross": c_cross.Checked,
        "preview": c_preview.Checked,
        "worksets": chosen_worksets,
        "group_types": chosen_groups,
        "partners": c_partners.Checked,
    }


opts = ask_options()
if opts is None:
    sys.exit()
if not (opts["ww"] or opts["wf"] or opts["ff"]):
    alert("Tick at least one pair type.", exit_after=True)


# ---------------------------------------------------------------------
# Collect elements
# ---------------------------------------------------------------------
def expand_group(group_element, out):
    try:
        member_ids = group_element.GetMemberIds()
    except Exception:
        return
    for member_id in member_ids:
        member = doc.GetElement(member_id)
        if member is None:
            continue
        if isinstance(member, Group):
            expand_group(member, out)
        else:
            out.append(member)


def collect(scope):
    """Return (walls, floors) for the chosen scope."""
    if scope == "selection":
        base = []
        for element_id in uidoc.Selection.GetElementIds():
            element = doc.GetElement(element_id)
            if isinstance(element, Group):
                expand_group(element, base)
            elif element is not None:
                base.append(element)
        walls = [e for e in base if isinstance(e, Wall)]
        floors = [e for e in base if isinstance(e, Floor)]
        return walls, floors

    def fresh():
        return FilteredElementCollector(doc)

    walls = list(fresh().OfClass(Wall).WhereElementIsNotElementType().ToElements())
    floors = list(fresh().OfClass(Floor).WhereElementIsNotElementType().ToElements())
    return walls, floors


def structure_materials(structure):
    """(primary material id or None, set of all layer material ids)."""
    all_ids = set()
    primary = None
    thickest = -1.0
    first_valid = None
    for layer in structure.GetLayers():
        if not valid_id(layer.MaterialId):
            continue
        mid = idv(layer.MaterialId)
        all_ids.add(mid)
        if first_valid is None:
            first_valid = mid
        if layer.Function == MaterialFunctionAssignment.Structure and layer.Width > thickest:
            thickest = layer.Width
            primary = mid
    return (primary if primary is not None else first_valid), all_ids


def apply_filters(walls, floors):
    """Active view and workset filters (group filter is applied to pairs)."""
    if opts["view_only"]:
        try:
            visible = set()
            for cls in (Wall, Floor):
                for e in (FilteredElementCollector(doc, doc.ActiveView.Id)
                          .OfClass(cls).WhereElementIsNotElementType()):
                    visible.add(idv(e.Id))
        except Exception:
            alert("The active view cannot be used as a filter (open a plan, section or 3D view).",
                  exit_after=True)
        walls = [w for w in walls if idv(w.Id) in visible]
        floors = [f for f in floors if idv(f.Id) in visible]

    if opts["worksets"]:
        def in_workset(e):
            try:
                return int(e.WorksetId.IntegerValue) in opts["worksets"]
            except Exception:
                return False
        walls = [w for w in walls if in_workset(w)]
        floors = [f for f in floors if in_workset(f)]
    return walls, floors


def in_chosen_group(element):
    """True if the element sits in an instance of a ticked group type
    (nested groups: any ancestor counts)."""
    gid = group_id(element)
    guard = 0
    while gid != -1 and guard < 20:
        name, parent = group_info.get(gid, (None, -1))
        if name in opts["group_types"]:
            return True
        gid = parent
        guard += 1
    return False


def wall_materials(wall):
    try:
        if wall.WallType.Kind != WallKind.Basic:
            return None, set()
        structure = wall.WallType.GetCompoundStructure()
        if structure is None:
            return None, set()
        return structure_materials(structure)
    except Exception:
        return None, set()


def floor_materials(floor):
    try:
        structure = floor.FloorType.GetCompoundStructure()
        if structure is None:
            return None, set()
        return structure_materials(structure)
    except Exception:
        return None, set()


def group_id(element):
    try:
        return idv(element.GroupId) if valid_id(element.GroupId) else -1
    except Exception:
        return -1


def build_items(walls, floors):
    items = []

    def add(element, kind, materials):
        box = element.get_BoundingBox(None)
        if box is None:
            return
        primary, all_ids = materials
        if not all_ids and primary is None:
            return  # no material information: nothing to match
        items.append({
            "el": element, "kind": kind, "id": idv(element.Id),
            "lo": (box.Min.X, box.Min.Y, box.Min.Z),
            "hi": (box.Max.X, box.Max.Y, box.Max.Z),
            "primary": primary, "mats": all_ids, "gid": group_id(element),
            "focus": (in_chosen_group(element) if opts["group_types"] else True),
        })

    if opts["ww"] or opts["wf"]:
        for wall in walls:
            add(wall, "W", wall_materials(wall))
    if opts["wf"] or opts["ff"]:
        for floor in floors:
            add(floor, "F", floor_materials(floor))
    return items


# ---------------------------------------------------------------------
# Candidate pairs (grid hash + bounding box test)
# ---------------------------------------------------------------------
def candidate_pairs(items):
    grid = {}
    for index, it in enumerate(items):
        lo = [c - BBOX_TOLERANCE for c in it["lo"]]
        hi = [c + BBOX_TOLERANCE for c in it["hi"]]
        ranges = [range(int(lo[a] // GRID_CELL), int(hi[a] // GRID_CELL) + 1) for a in range(3)]
        for x in ranges[0]:
            for y in ranges[1]:
                for z in ranges[2]:
                    grid.setdefault((x, y, z), []).append(index)

    seen = set()
    for members in grid.values():
        for pos, i in enumerate(members):
            for j in members[pos + 1:]:
                key = (i, j) if i < j else (j, i)
                if key in seen:
                    continue
                seen.add(key)
                a, b = items[key[0]], items[key[1]]
                if all(a["lo"][k] - BBOX_TOLERANCE <= b["hi"][k]
                       and b["lo"][k] - BBOX_TOLERANCE <= a["hi"][k] for k in range(3)):
                    yield a, b


def shared_material(a, b):
    """Material id that makes the pair 'same material', or None."""
    if opts["mode"] == "primary":
        if a["primary"] is not None and a["primary"] == b["primary"]:
            return a["primary"]
        return None
    common = a["mats"] & b["mats"]
    return min(common) if common else None


def material_name(material_id):
    try:
        return str(doc.GetElement(ElementId(material_id)).Name)
    except Exception:
        return "Material {}".format(material_id)


def pair_allowed(a, b):
    kinds = "".join(sorted(a["kind"] + b["kind"]))
    if kinds == "WW":
        return opts["ww"]
    if kinds == "FW":
        return opts["wf"]
    if kinds == "FF":
        return opts["ff"]
    return False


def focus_ok(a, b):
    """Group-type filter: both in the ticked groups (or one, if partners allowed)."""
    if not opts["group_types"]:
        return True
    if opts["partners"]:
        return a["focus"] or b["focus"]
    return a["focus"] and b["focus"]


def group_rule_ok(a, b):
    if opts["cross"]:
        return True
    return a["gid"] == b["gid"]  # same group instance, or both ungrouped


# ---------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------
walls, floors = collect(opts["scope"])
walls, floors = apply_filters(walls, floors)
items = build_items(walls, floors)

stats = {"walls": len([i for i in items if i["kind"] == "W"]),
         "floors": len([i for i in items if i["kind"] == "F"]),
         "touching": 0, "pair_type": 0, "focus": 0, "material": 0, "group": 0,
         "already": 0, "to_join": 0, "joined": 0}
to_join = []   # (a, b, material_name)

for a, b in candidate_pairs(items):
    stats["touching"] += 1
    if not pair_allowed(a, b):
        stats["pair_type"] += 1
        continue
    if not focus_ok(a, b):
        stats["focus"] += 1
        continue
    material_id = shared_material(a, b)
    if material_id is None:
        stats["material"] += 1
        continue
    name = material_name(material_id)
    if opts["filter"] and not all(w in name.lower() for w in opts["filter"]):
        stats["material"] += 1
        continue
    if not group_rule_ok(a, b):
        stats["group"] += 1
        continue
    try:
        if JoinGeometryUtils.AreElementsJoined(doc, a["el"], b["el"]):
            stats["already"] += 1
            continue
    except Exception:
        pass
    to_join.append((a, b, name))
stats["to_join"] = len(to_join)

failures = []   # (a, b, material, reason)
joined = []     # (a, b, material)


class WarningSwallower(IFailuresPreprocessor):
    __namespace__ = "JoinByMaterialWarnings_" + uuid.uuid4().hex

    def PreprocessFailures(self, accessor):
        try:
            for message in accessor.GetFailureMessages():
                if message.GetSeverity() == FailureSeverity.Warning:
                    accessor.DeleteWarning(message)
        except Exception:
            pass
        return FailureProcessingResult.Continue


if not opts["preview"] and to_join:
    t = Transaction(doc, "Join geometry by material")
    t.Start()
    try:
        try:
            handling = t.GetFailureHandlingOptions()
            handling.SetFailuresPreprocessor(WarningSwallower())
            t.SetFailureHandlingOptions(handling)
        except Exception:
            pass

        for a, b, name in to_join:
            sub = SubTransaction(doc)
            sub.Start()
            try:
                JoinGeometryUtils.JoinGeometry(doc, a["el"], b["el"])
                sub.Commit()
                joined.append((a, b, name))
            except Exception as ex:
                try:
                    sub.RollBack()
                except Exception:
                    pass
                reason = str(ex).strip().split("\n")[0][:160] or ex.__class__.__name__
                failures.append((a, b, name, reason))

        if joined:
            t.Commit()
        else:
            t.RollBack()
    except Exception:
        try:
            t.RollBack()
        except Exception:
            pass
        failures.append((None, None, "", "Transaction failed and was rolled back: "
                         + traceback.format_exc().strip().split("\n")[-1]))
        joined = []
stats["joined"] = len(joined)


# ---------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------
def link(item):
    text = "{} {}".format("Wall" if item["kind"] == "W" else "Floor", item["id"])
    if output is not None:
        try:
            return output.linkify(item["el"].Id, text)
        except Exception:
            pass
    return text


def group_text(a, b):
    if a["gid"] == -1 and b["gid"] == -1:
        return "not in groups"
    if a["gid"] == b["gid"]:
        return "same group"
    if a["gid"] == -1 or b["gid"] == -1:
        return "group + non-group"
    return "different groups"


lines = []
lines.append("# Join Geometry by Material - " + ("PREVIEW (nothing changed)" if opts["preview"] else "result"))
filters = []
if opts["view_only"]:
    filters.append("active view only")
if opts["worksets"]:
    filters.append("{} workset(s)".format(len(opts["worksets"])))
if opts["group_types"]:
    filters.append("groups: " + ", ".join(sorted(opts["group_types"])))
    if opts["partners"]:
        filters.append("partners outside groups allowed")
lines.append("**Scope:** {}  |  **Filters:** {}  |  **Walls:** {}  |  **Floors:** {}".format(
    "selection" if opts["scope"] == "selection" else "entire project",
    "; ".join(filters) if filters else "none", stats["walls"], stats["floors"]))
lines.append("**Touching pairs found:** {}  |  **Other pair type:** {}  |  **Different material:** {}  |  "
             "**Outside group filter:** {}  |  **Blocked by group rule:** {}  |  **Already joined:** {}".format(
                 stats["touching"], stats["pair_type"], stats["material"],
                 stats["focus"], stats["group"], stats["already"]))
if opts["preview"]:
    lines.append("**Pairs that would be attempted:** {}".format(stats["to_join"]))
    lines.append("Run again with 'Preview only' unticked to apply.")
else:
    lines.append("**Joined:** {}  |  **Refused / failed:** {}".format(stats["joined"], len(failures)))
    lines.append("Applied in one transaction. Ctrl+Z in Revit undoes all joins.")
    lines.append("Joins inside a group apply only to that group instance.")

if failures:
    reasons = {}
    for a, b, name, reason in failures:
        reasons[reason] = reasons.get(reason, 0) + 1
    lines.append("## Failure reasons")
    for reason, count in sorted(reasons.items(), key=lambda kv: -kv[1]):
        lines.append("- {} x {}".format(count, reason))
    lines.append("## Refused / failed pairs ({})".format(len(failures)))
    for a, b, name, reason in failures[:MAX_LIST]:
        if a is None:
            lines.append("- " + reason)
        else:
            lines.append("- {} + {}  |  {}  |  {}  |  {}".format(
                link(a), link(b), name, group_text(a, b), reason))
    if len(failures) > MAX_LIST:
        lines.append("- ... and {} more".format(len(failures) - MAX_LIST))

listing = to_join if opts["preview"] else [(a, b, n) for a, b, n in joined]
if listing:
    lines.append("## {} pairs ({})".format("Candidate" if opts["preview"] else "Joined", len(listing)))
    for a, b, name in listing[:MAX_LIST]:
        lines.append("- {} + {}  |  {}  |  {}".format(link(a), link(b), name, group_text(a, b)))
    if len(listing) > MAX_LIST:
        lines.append("- ... and {} more".format(len(listing) - MAX_LIST))
elif not failures:
    lines.append("No touching pairs with the same material were found.")


def show_report(title, report_lines):
    """Output window when available, otherwise a text file in Notepad."""
    if output is not None:
        try:
            output.set_title(title)
            for line in report_lines:
                output.print_md(line)
            return
        except Exception:
            pass
    import os
    import tempfile
    path = os.path.join(tempfile.gettempdir(), "Join_Geometry_Report.txt")
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(report_lines))
        os.startfile(path)
    except Exception as ex:
        alert("Could not show the report: {}".format(ex))


show_report(APP_TITLE, lines)
