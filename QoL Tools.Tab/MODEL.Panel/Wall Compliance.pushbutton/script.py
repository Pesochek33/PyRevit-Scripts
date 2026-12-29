#! python3
# -*- coding: utf-8 -*-
"""Wall Compliance

Checks host-model walls against level-specific client profiles.
The script does not modify wall parameters or geometry. It can select matching
walls or temporarily isolate them in the active view.

Version 0.2.0: CPython 3 / WinForms with the shared QoL Tools Graphite look.
"""

__title__ = "Wall\nCompliance"
__author__ = ""

import configparser
import json
import os
import sys
import tempfile
import traceback

# Shared QoL Tools look (lib folder next to the .tab folder).
_qol_root = os.path.dirname(os.path.abspath(__file__))
while (not os.path.isdir(os.path.join(_qol_root, "lib"))
       and os.path.dirname(_qol_root) != _qol_root):
    _qol_root = os.path.dirname(_qol_root)
sys.path.insert(0, os.path.join(_qol_root, "lib"))
import qol_ui

import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

import System
import System.Drawing as SD
import System.Windows.Forms as WF
from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    BuiltInParameter,
    ElementId,
    FilteredElementCollector,
    Group,
    Level,
    StorageType,
    Transaction,
    TransactionStatus,
    ViewPlan,
    Wall,
)

APP_TITLE = "Wall Compliance"


def alert(message, title=APP_TITLE):
    qol_ui.message(message, title)


def _element_id(value):
    return ElementId(System.Int64(int(value)))


# -----------------------------------------------------------------------------
# Revit / parameter helpers
# -----------------------------------------------------------------------------

CM_PER_FOOT = 30.48
DEFAULT_TOLERANCE_CM = 0.1

PARAMS = {
    "base_constraint": BuiltInParameter.WALL_BASE_CONSTRAINT,
    "base_offset": BuiltInParameter.WALL_BASE_OFFSET,
    "top_constraint": BuiltInParameter.WALL_HEIGHT_TYPE,
    "top_offset": BuiltInParameter.WALL_TOP_OFFSET,
    "base_extension": BuiltInParameter.WALL_BOTTOM_EXTENSION_DIST_PARAM,
    "top_extension": BuiltInParameter.WALL_TOP_EXTENSION_DIST_PARAM,
}

CRITERIA_LABELS = {
    "base_constraint": "Base Constraint",
    "base_offset": "Base Offset",
    "top_constraint": "Top Constraint",
    "top_offset": "Top Offset",
    "base_extension": "Base Extension Distance",
    "top_extension": "Top Extension Distance",
}

LENGTH_CRITERIA = [
    "base_offset",
    "top_offset",
    "base_extension",
    "top_extension",
]


def _id_value(element_id):
    """Return a stable string for ElementId across Revit API versions."""
    if element_id is None:
        return None
    try:
        return str(element_id.Value)
    except Exception:
        try:
            return str(element_id.IntegerValue)
        except Exception:
            return None


def _is_invalid_id(element_id):
    try:
        return element_id is None or element_id == ElementId.InvalidElementId
    except Exception:
        return True


def _get_parameter(element, bip):
    try:
        return element.get_Parameter(bip)
    except Exception:
        return None


def _level_name(doc, level_id):
    if _is_invalid_id(level_id):
        return "Unconnected / Not set"
    try:
        level = doc.GetElement(level_id)
        if level:
            return level.Name
    except Exception:
        pass
    return "Unknown level ({0})".format(_id_value(level_id))


def _get_levels(doc):
    levels = list(
        FilteredElementCollector(doc)
        .OfClass(Level)
        .WhereElementIsNotElementType()
        .ToElements()
    )
    levels.sort(key=lambda lvl: (lvl.Elevation, lvl.Name.lower()))
    return levels


def _get_wall_profile_level_id(wall):
    """Return the level used to choose a wall profile.

    Revit walls do not expose an independent Schedule Level in the same way
    many other model categories do. Their associated level is the base level,
    represented by WALL_BASE_CONSTRAINT / Element.LevelId.
    """
    p = _get_parameter(wall, BuiltInParameter.WALL_BASE_CONSTRAINT)
    if p and p.StorageType == StorageType.ElementId:
        try:
            return p.AsElementId()
        except Exception:
            pass
    try:
        return wall.LevelId
    except Exception:
        return ElementId.InvalidElementId


def _read_length_cm(element, bip):
    p = _get_parameter(element, bip)
    if p is None or p.StorageType != StorageType.Double:
        return None, "Parameter unavailable"
    try:
        if hasattr(p, "HasValue") and not p.HasValue:
            return None, "Parameter has no value"
        return p.AsDouble() * CM_PER_FOOT, None
    except Exception as ex:
        return None, "Could not read parameter: {0}".format(ex)


def _read_level_id(element, bip):
    p = _get_parameter(element, bip)
    if p is None or p.StorageType != StorageType.ElementId:
        return None, "Parameter unavailable"
    try:
        if hasattr(p, "HasValue") and not p.HasValue:
            # Top Constraint may be InvalidElementId for an unconnected wall.
            if bip == BuiltInParameter.WALL_HEIGHT_TYPE:
                return ElementId.InvalidElementId, None
            return None, "Parameter has no value"
        return p.AsElementId(), None
    except Exception as ex:
        return None, "Could not read parameter: {0}".format(ex)


def _parse_cm(text, label):
    value = str(text).strip().replace(",", ".")
    if not value:
        raise Exception("{0}: enter a value in centimetres.".format(label))
    try:
        return float(value)
    except Exception:
        raise Exception("{0}: '{1}' is not a valid number.".format(label, text))


def _fmt_cm(value):
    try:
        return "{0:.2f} cm".format(value)
    except Exception:
        return str(value)


def _default_profile(level, next_level):
    """Create a safe, unconfigured profile. Criteria start unchecked."""
    return {
        "enabled": True,
        "criteria": {
            "base_constraint": False,
            "base_offset": False,
            "top_constraint": False,
            "top_offset": False,
            "base_extension": False,
            "top_extension": False,
        },
        "values": {
            "base_constraint": _id_value(level.Id),
            "base_offset": "0",
            "top_constraint": _id_value(next_level.Id) if next_level else "UNCONNECTED",
            "top_offset": "0",
            "base_extension": "0",
            "top_extension": "0",
        },
    }




# -----------------------------------------------------------------------------
# Saved settings (%APPDATA%\QoLTools\wall_compliance.json)
# -----------------------------------------------------------------------------

def _settings_path():
    folder = os.path.join(os.environ.get("APPDATA") or tempfile.gettempdir(),
                          "QoLTools")
    if not os.path.isdir(folder):
        os.makedirs(folder)
    return os.path.join(folder, "wall_compliance.json")


def _legacy_settings():
    """Settings saved by the 0.1.x versions in pyRevit_config.ini, if any."""
    path = os.path.join(os.environ.get("APPDATA") or "",
                        "pyRevit", "pyRevit_config.ini")
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
            parser.read_file(handle)
    except Exception:
        return {}

    for section in parser.sections():
        if not parser.has_option(section, "wall_compliance_profiles_json"):
            continue
        found = {}
        for key, raw in parser.items(section):
            if not key.startswith("wall_compliance_"):
                continue
            try:
                found[key[len("wall_compliance_"):]] = json.loads(raw)
            except Exception:
                found[key[len("wall_compliance_"):]] = raw
        return found
    return {}


def _read_settings():
    try:
        with open(_settings_path(), "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (IOError, OSError, ValueError):
        pass

    # First run of this version: bring the old profiles across.
    legacy = _legacy_settings()
    if not legacy:
        return {}
    try:
        profiles = json.loads(legacy.get("profiles_json") or "{}")
        if not isinstance(profiles, dict):
            profiles = {}
    except Exception:
        profiles = {}

    tolerance = legacy.get("tolerance_cm", DEFAULT_TOLERANCE_CM)
    if str(legacy.get("units", "mm")).lower() != "cm":
        # Versions before 0.1.6 stored every length in mm.
        for profile in profiles.values():
            values = profile.get("values", {}) if isinstance(profile, dict) else {}
            for key in LENGTH_CRITERIA:
                try:
                    values[key] = str(float(str(values[key]).replace(",", ".")) / 10.0)
                except (KeyError, ValueError):
                    pass
        try:
            old = str(legacy.get("tolerance_mm", 1.0)).replace(",", ".")
            tolerance = str(float(old) / 10.0)
        except ValueError:
            tolerance = DEFAULT_TOLERANCE_CM

    return {
        "profiles": profiles,
        "tolerance_cm": str(tolerance),
        "scope": legacy.get("scope", "Active View"),
        "mode": legacy.get("mode", "Non-matching walls"),
        "exclude_grouped": str(legacy.get("exclude_grouped", "")).lower() == "true",
    }


def _load_profiles(doc):
    levels = _get_levels(doc)
    profiles = _read_settings().get("profiles", {})
    if not isinstance(profiles, dict):
        profiles = {}

    # Add profiles for levels created since the previous run.
    for index, level in enumerate(levels):
        key = _id_value(level.Id)
        next_level = levels[index + 1] if index + 1 < len(levels) else None
        default = _default_profile(level, next_level)
        if key not in profiles:
            profiles[key] = default
            continue
        # Fill missing fields when the profile comes from an older version.
        existing = profiles.get(key) or {}
        existing.setdefault("enabled", True)
        existing.setdefault("criteria", {})
        existing.setdefault("values", {})
        for criterion, enabled in default["criteria"].items():
            existing["criteria"].setdefault(criterion, enabled)
        for criterion, value in default["values"].items():
            existing["values"].setdefault(criterion, value)
        profiles[key] = existing
    return levels, profiles


def _save_config(profiles, tolerance_text, scope, mode, exclude_grouped=False):
    data = {
        "profiles": profiles,
        "tolerance_cm": str(tolerance_text),
        "scope": str(scope),
        "mode": str(mode),
        "exclude_grouped": bool(exclude_grouped),
    }
    target = _settings_path()
    temporary = target + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(data, handle, sort_keys=True, indent=1)
    os.replace(temporary, target)


def _collect_walls(doc, active_view, scope):
    if scope == "Active View":
        collector = FilteredElementCollector(doc, active_view.Id)
    else:
        collector = FilteredElementCollector(doc)
    return list(
        collector.OfClass(Wall)
        .WhereElementIsNotElementType()
        .ToElements()
    )


def _profile_has_active_criteria(profile):
    if not profile or not profile.get("enabled", True):
        return False
    criteria = profile.get("criteria", {})
    for key in CRITERIA_LABELS.keys():
        if criteria.get(key, False):
            return True
    return False


def _evaluate_wall(doc, wall, profile, tolerance_cm):
    failures = []
    criteria = profile.get("criteria", {})
    values = profile.get("values", {})

    for key in CRITERIA_LABELS.keys():
        if not criteria.get(key, False):
            continue

        expected = values.get(key, "")
        label = CRITERIA_LABELS[key]

        if key in LENGTH_CRITERIA:
            try:
                expected_cm = _parse_cm(expected, label)
            except Exception as ex:
                raise Exception("Profile error: {0}".format(ex))
            actual_cm, error = _read_length_cm(wall, PARAMS[key])
            if error:
                failures.append("{0}: {1}".format(label, error))
            elif abs(actual_cm - expected_cm) > tolerance_cm:
                failures.append(
                    "{0}: expected {1}, actual {2}".format(
                        label, _fmt_cm(expected_cm), _fmt_cm(actual_cm)
                    )
                )
        else:
            actual_id, error = _read_level_id(wall, PARAMS[key])
            if error:
                failures.append("{0}: {1}".format(label, error))
                continue

            if key == "top_constraint" and expected == "UNCONNECTED":
                expected_matches = _is_invalid_id(actual_id)
                expected_name = "Unconnected"
            else:
                expected_matches = (
                    _id_value(actual_id) == str(expected)
                    if actual_id is not None else False
                )
                try:
                    expected_element = doc.GetElement(_element_id(expected))
                    expected_name = expected_element.Name if expected_element else str(expected)
                except Exception:
                    expected_name = str(expected)

            if not expected_matches:
                actual_name = _level_name(doc, actual_id)
                failures.append(
                    "{0}: expected {1}, actual {2}".format(
                        label, expected_name, actual_name
                    )
                )

    return failures


def _evaluate_document(doc, active_view, scope, profiles, tolerance_cm, selected_profile_level_key, exclude_grouped=False):
    """Evaluate walls against one selected level profile.

    Profile assignment and Base Constraint checking are deliberately separated
    when the search scope is an associated plan view:
      - The plan view's GenLevel assigns the profile.
      - Base Constraint remains an ordinary criterion and can therefore fail.

    For Entire Project (or non-plan views), Revit walls have no independent
    built-in Level instance parameter. The dependable project-wide association
    is therefore Base Constraint; the report explicitly identifies this mode.
    """
    all_scoped_walls = _collect_walls(doc, active_view, scope)
    excluded_grouped_walls = 0
    if exclude_grouped:
        filtered_walls = []
        for candidate in all_scoped_walls:
            try:
                in_group = not _is_invalid_id(candidate.GroupId)
            except Exception:
                in_group = False
            if in_group:
                excluded_grouped_walls += 1
            else:
                filtered_walls.append(candidate)
        all_scoped_walls = filtered_walls
    selected_key = str(selected_profile_level_key)
    profile = profiles.get(selected_key)
    selected_level = doc.GetElement(_element_id(selected_key))
    level_label = selected_level.Name if selected_level else "Unknown level"

    walls = []
    excluded_other_levels = 0
    assignment_source = "Wall Base Constraint"
    assignment_note = ""
    view_level_label = None

    # In an associated plan view, the view level is independent of each wall's
    # Base Constraint. This allows misassigned walls visible in that plan to be
    # checked against the selected level profile.
    view_level = None
    if scope == "Active View":
        try:
            if isinstance(active_view, ViewPlan):
                view_level = active_view.GenLevel
        except Exception:
            view_level = None

    if view_level is not None:
        view_level_key = _id_value(view_level.Id)
        view_level_label = view_level.Name
        assignment_source = "Active plan view Level"
        if view_level_key == selected_key:
            walls = list(all_scoped_walls)
            assignment_note = (
                "All walls visible in the active plan view are checked; "
                "Base Constraint is evaluated separately."
            )
        else:
            walls = []
            excluded_other_levels = len(all_scoped_walls)
            assignment_note = (
                "No check performed because active view level '{0}' does not "
                "match selected profile '{1}'."
            ).format(view_level_label, level_label)
    else:
        # Whole-project scope has no single view context. Use the standard wall
        # base level as the profile association and disclose this limitation.
        for wall in all_scoped_walls:
            wall_level_key = _id_value(_get_wall_profile_level_id(wall))
            if wall_level_key == selected_key:
                walls.append(wall)
            else:
                excluded_other_levels += 1
        assignment_source = "Wall Base Constraint"
        assignment_note = (
            "For project-wide checks, Base Constraint assigns the profile. "
            "A separate built-in Level parameter is not available on standard walls."
        )

    matching = []
    nonmatching = []
    unprofiled = []
    details = []

    for wall in walls:
        if not _profile_has_active_criteria(profile):
            unprofiled.append((wall, level_label))
            continue

        try:
            failures = _evaluate_wall(doc, wall, profile, tolerance_cm)
        except Exception as ex:
            failures = [str(ex)]

        if failures:
            nonmatching.append(wall)
            details.append((wall, level_label, failures))
        else:
            matching.append(wall)
            details.append((wall, level_label, []))

    return {
        "scanned": len(all_scoped_walls),
        "profile_level_scanned": len(walls),
        "excluded_other_levels": excluded_other_levels,
        "excluded_grouped_walls": excluded_grouped_walls,
        "exclude_grouped_enabled": bool(exclude_grouped),
        "profile_level": level_label,
        "assignment_source": assignment_source,
        "assignment_note": assignment_note,
        "view_level": view_level_label,
        "matching": matching,
        "nonmatching": nonmatching,
        "unprofiled": unprofiled,
        "details": details,
    }


def _element_label(wall, level_label, failures=None):
    try:
        wall_type = wall.WallType.Name
    except Exception:
        wall_type = "Wall"
    try:
        eid = _id_value(wall.Id)
    except Exception:
        eid = "?"
    line = "ID {0} | {1} | Profile: {2}".format(eid, wall_type, level_label)
    if failures:
        line += "\n    - " + "\n    - ".join(failures)
    return line


def _build_report(result, mode):
    lines = []
    lines.append("WALL COMPLIANCE CHECK")
    lines.append("=" * 64)
    lines.append("Search scope walls: {0}".format(result["scanned"]))
    lines.append("Active profile level: {0}".format(result.get("profile_level", "Not set")))
    lines.append("Profile assignment source: {0}".format(result.get("assignment_source", "Unknown")))
    if result.get("view_level"):
        lines.append("Active plan view level: {0}".format(result.get("view_level")))
    if result.get("assignment_note"):
        lines.append(result.get("assignment_note"))
    lines.append("Walls assigned to this profile level: {0}".format(result.get("profile_level_scanned", 0)))
    lines.append("Walls from other levels excluded: {0}".format(result.get("excluded_other_levels", 0)))
    lines.append("Matching: {0}".format(len(result["matching"])))
    lines.append("Non-matching: {0}".format(len(result["nonmatching"])))
    lines.append("Walls in selected level without active criteria: {0}".format(len(result["unprofiled"])))
    lines.append("")

    if mode == "Non-matching walls":
        lines.append("NON-MATCHING WALLS (failed at least one enabled criterion)")
        selected = [d for d in result["details"] if d[2]]
    else:
        lines.append("MATCHING WALLS (passed every enabled criterion)")
        selected = [d for d in result["details"] if not d[2]]

    max_items = 250
    for wall, level_label, failures in selected[:max_items]:
        lines.append(_element_label(wall, level_label, failures))

    if len(selected) > max_items:
        lines.append("... {0} more results omitted from this preview.".format(len(selected) - max_items))

    if result["unprofiled"]:
        lines.append("")
        lines.append("NOT CHECKED - the selected level profile is disabled or has no enabled criteria")
        for wall, level_label in result["unprofiled"][:50]:
            lines.append(_element_label(wall, level_label))
        if len(result["unprofiled"]) > 50:
            lines.append("... {0} more unprofiled walls omitted.".format(len(result["unprofiled"]) - 50))

    return "\n".join(lines)


def _expand_group_members_for_isolation(doc, seed_ids):
    """Include all members of groups so Revit can isolate grouped results."""
    expanded = {}
    visited_groups = set()

    def add_id(eid):
        key = _id_value(eid)
        if key is None or key in expanded:
            return
        expanded[key] = eid
        element = doc.GetElement(eid)
        if element is None:
            return
        if isinstance(element, Group):
            group_key = _id_value(element.Id)
            if group_key in visited_groups:
                return
            visited_groups.add(group_key)
            try:
                for member_id in element.GetMemberIds():
                    add_id(member_id)
            except Exception:
                pass
        try:
            group_id = element.GroupId
            if not _is_invalid_id(group_id):
                group = doc.GetElement(group_id)
                if group is not None:
                    add_id(group.Id)
        except Exception:
            pass

    for seed in seed_ids:
        add_id(seed)
    return list(expanded.values())


# -----------------------------------------------------------------------------
# Window (WinForms + shared QoL Tools Graphite look)
# -----------------------------------------------------------------------------

SCOPES = ("Active View", "Entire Project")
MODES = ("Non-matching walls", "Matching walls")

CRITERIA_ROWS = (
    ("base_constraint", "Base Constraint", "combo"),
    ("base_offset", "Base Offset (cm)", "text"),
    ("top_constraint", "Top Constraint", "combo"),
    ("top_offset", "Top Offset (cm)", "text"),
    ("base_extension", "Base Extension Distance (cm)", "text"),
    ("top_extension", "Top Extension Distance (cm)", "text"),
)

TOP_LEFT = WF.AnchorStyles.Top | WF.AnchorStyles.Left
TOP_WIDE = TOP_LEFT | WF.AnchorStyles.Right
FILL = TOP_WIDE | WF.AnchorStyles.Bottom
BOTTOM_LEFT = WF.AnchorStyles.Bottom | WF.AnchorStyles.Left
BOTTOM_RIGHT = WF.AnchorStyles.Bottom | WF.AnchorStyles.Right
BOTTOM_WIDE = BOTTOM_LEFT | WF.AnchorStyles.Right


def _add(parent, control, x, y, width, height, anchor=TOP_LEFT):
    control.Location = SD.Point(x, y)
    control.Size = SD.Size(width, height)
    control.Anchor = anchor
    parent.Controls.Add(control)
    return control


def _label(parent, text, x, y, width, height=20, muted=False, anchor=TOP_LEFT):
    label = _add(parent, WF.Label(), x, y, width, height, anchor)
    label.Text = text
    if muted:
        label.ForeColor = SD.Color.DimGray      # qol_ui renders this as muted
    return label


def _combo(parent, items, x, y, width):
    combo = WF.ComboBox()
    combo.DropDownStyle = WF.ComboBoxStyle.DropDownList
    _add(parent, combo, x, y, width, 24)
    for item in items:
        combo.Items.Add(item)
    return combo


def _textbox(parent, text, x, y, width):
    box = _add(parent, WF.TextBox(), x, y, width, 23)
    box.Text = str(text)
    return box


def _checkbox(parent, text, x, y, width):
    box = _add(parent, WF.CheckBox(), x, y, width, 22)
    box.Text = text
    return box


def _button(parent, text, x, y, width, handler, height=32, anchor=TOP_LEFT):
    button = _add(parent, WF.Button(), x, y, width, height, anchor)
    button.Text = text
    button.Click += handler
    return button


def _group(parent, text, x, y, width, height, anchor=TOP_WIDE):
    group = _add(parent, WF.GroupBox(), x, y, width, height, anchor)
    group.Text = text
    return group


class WallComplianceWindow(object):
    def __init__(self, doc, uidoc, levels, profiles):
        self.doc = doc
        self.uidoc = uidoc
        self.profiles = profiles
        self.level_keys = [_id_value(level.Id) for level in levels]
        self.level_names = [level.Name for level in levels]
        self.current_index = -1          # level whose profile is in the editor
        self.is_loading = False
        self.action = None
        self.action_mode = None
        self.action_walls = []

        self._build_ui()
        self._load_saved_general_settings()
        self.level_combo.SelectedIndex = 0

    def _build_ui(self):
        form = self.form = WF.Form()
        form.Text = APP_TITLE
        form.StartPosition = WF.FormStartPosition.CenterScreen
        form.FormBorderStyle = WF.FormBorderStyle.Sizable
        form.MinimizeBox = False
        form.MaximizeBox = True
        form.ClientSize = SD.Size(880, 740)

        heading = _label(form, "Check walls against client construction rules",
                         20, 12, 840, 26)
        heading.Font = qol_ui.font(13.0, SD.FontStyle.Bold)
        _label(form,
               "In an active plan view, the view's Level assigns the profile; Base "
               "Constraint is checked independently.\nFor Entire Project or non-plan "
               "views, Base Constraint assigns the profile.",
               20, 40, 840, 36, muted=True)

        # Search and comparison settings
        box = _group(form, "Search and comparison", 20, 82, 840, 120)
        _label(box, "Search scope", 16, 29, 140)
        self.scope_combo = _combo(box, SCOPES, 160, 25, 240)
        _label(box, "Find", 440, 29, 80)
        self.mode_combo = _combo(box, MODES, 530, 25, 240)
        _label(box, "Length tolerance (cm)", 16, 60, 140)
        self.tolerance_box = _textbox(box, DEFAULT_TOLERANCE_CM, 160, 57, 100)
        _label(box, "A length is correct when it is within the tolerance.",
               280, 60, 420, muted=True)
        self.exclude_grouped_checkbox = _checkbox(
            box, "Exclude walls belonging to model groups", 160, 87, 420)

        # Level profile editor
        box = _group(form, "Level-specific client profile", 20, 210, 840, 310)
        _label(box, "Edit profile for level", 16, 29, 140)
        self.level_combo = _combo(box, self.level_names, 160, 25, 280)
        self.level_combo.SelectedIndexChanged += self._on_level_changed
        self.profile_enabled = _checkbox(box, "Use this level profile", 460, 26, 220)

        _label(box, "Copy current profile to", 16, 63, 140)
        self.copy_to_combo = _combo(box, self.level_names, 160, 59, 280)
        self.copy_to_combo.SelectedIndex = 1 if len(self.level_names) > 1 else 0
        _button(box, "Copy Profile", 456, 56, 130, self._on_copy_profile, 30)

        _label(box, "Tick only the parameters that the client requires for this "
                    "level. Unchecked parameters are ignored.",
               16, 94, 800, muted=True)
        for text, x, width in (("Use", 16, 44), ("Parameter", 70, 220),
                               ("Expected value", 300, 200)):
            _label(box, text, x, 118, width).Font = qol_ui.font(9.0, SD.FontStyle.Bold)

        self.tips = WF.ToolTip()
        self.criteria_controls = {}
        y = 142
        for key, caption, kind in CRITERIA_ROWS:
            check = _checkbox(box, "", 24, y, 22)
            _label(box, caption, 70, y + 2, 220)
            values = None
            if kind == "combo":
                values = list(self.level_keys)
                names = list(self.level_names)
                if key == "top_constraint":
                    values.insert(0, "UNCONNECTED")
                    names.insert(0, "Unconnected")
                control = _combo(box, names, 300, y, 280)
            else:
                control = _textbox(box, "0", 300, y, 160)
                self.tips.SetToolTip(
                    control,
                    "Enter a distance in centimetres. Negative values are allowed.")
            self.criteria_controls[key] = {
                "check": check, "control": control, "values": values}
            y += 27

        # Report preview
        box = _group(form, "Check report", 20, 528, 840, 128, FILL)
        self.report_box = WF.TextBox()
        self.report_box.Multiline = True
        self.report_box.ReadOnly = True
        self.report_box.ScrollBars = WF.ScrollBars.Vertical
        _add(box, self.report_box, 12, 24, 816, 92, FILL)

        # Footer: status on top, actions below
        self.footer = _add(form, WF.Panel(), 0, 666, 880, 74, BOTTOM_WIDE)
        self.status_label = _label(form, "Run Check to preview the results.",
                                   20, 672, 840, 20, anchor=BOTTOM_WIDE)
        self.status_label.AutoEllipsis = True
        save = _button(form, "Save Profiles", 20, 698, 140, self._on_save,
                       32, BOTTOM_LEFT)
        run = _button(form, "Run Check", 376, 698, 130, self._on_check,
                      32, BOTTOM_RIGHT)
        _button(form, "Select Results", 516, 698, 120, self._on_select,
                32, BOTTOM_RIGHT)
        _button(form, "Isolate Results", 646, 698, 120, self._on_isolate,
                32, BOTTOM_RIGHT)
        close = _button(form, "Close", 776, 698, 84, self._on_close,
                        32, BOTTOM_RIGHT)
        self.footer.SendToBack()
        form.AcceptButton = run
        form.CancelButton = close
        form.MinimumSize = SD.Size(896, 660)

        qol_ui.style_form(form)

        # Reapplied after the shared styler so the footer shade is retained.
        footer_color = qol_ui.color("footer")
        self.footer.BackColor = footer_color
        self.status_label.BackColor = footer_color
        self.status_label.ForeColor = qol_ui.color("accent")
        self.report_box.Font = SD.Font("Consolas", 8.5)

    def show(self):
        self.form.ShowDialog()
        self.form.Dispose()

    # -- editor state ---------------------------------------------------------

    def _load_saved_general_settings(self):
        settings = _read_settings()
        self.scope_combo.SelectedIndex = (
            1 if settings.get("scope") == "Entire Project" else 0)
        self.mode_combo.SelectedIndex = (
            1 if settings.get("mode") == "Matching walls" else 0)
        self.tolerance_box.Text = str(
            settings.get("tolerance_cm", DEFAULT_TOLERANCE_CM))
        self.exclude_grouped_checkbox.Checked = bool(
            settings.get("exclude_grouped", False))

    def _selected_level_key(self):
        index = self.current_index
        return self.level_keys[index] if index >= 0 else None

    def _on_level_changed(self, sender, args):
        if self.is_loading:
            return
        new_index = self.level_combo.SelectedIndex
        if new_index == self.current_index:
            return
        # Preserve edits to the profile being left before loading the new one.
        if self.current_index >= 0:
            try:
                self._save_current_profile()
            except Exception as ex:
                # Revert the selector so invalid edits are not silently discarded.
                self.is_loading = True
                try:
                    self.level_combo.SelectedIndex = self.current_index
                finally:
                    self.is_loading = False
                alert(str(ex))
                return
        self.current_index = new_index
        self._load_current_profile()

    def _load_current_profile(self):
        profile = self.profiles.get(self._selected_level_key())
        if not profile:
            return
        self.profile_enabled.Checked = bool(profile.get("enabled", True))
        criteria = profile.get("criteria", {})
        values = profile.get("values", {})
        for criterion, controls in self.criteria_controls.items():
            controls["check"].Checked = bool(criteria.get(criterion, False))
            if controls["values"] is not None:
                wanted = str(values.get(criterion, ""))
                controls["control"].SelectedIndex = (
                    controls["values"].index(wanted)
                    if wanted in controls["values"] else -1)
            else:
                controls["control"].Text = str(values.get(criterion, "0"))

    def _save_current_profile(self):
        key = self._selected_level_key()
        if not key:
            raise Exception("Select a level profile first.")
        # Work on a copy so a validation error leaves the stored profile intact.
        profile = json.loads(json.dumps(
            self.profiles.get(key, {"enabled": True, "criteria": {}, "values": {}})))
        profile["enabled"] = bool(self.profile_enabled.Checked)
        profile.setdefault("criteria", {})
        profile.setdefault("values", {})

        for criterion, controls in self.criteria_controls.items():
            required = bool(controls["check"].Checked)
            profile["criteria"][criterion] = required
            if controls["values"] is not None:
                index = controls["control"].SelectedIndex
                if index < 0:
                    if required:
                        raise Exception("Choose an expected value for {0}.".format(
                            CRITERIA_LABELS[criterion]))
                    profile["values"][criterion] = ""
                else:
                    profile["values"][criterion] = controls["values"][index]
            else:
                value = controls["control"].Text.strip()
                if required:
                    _parse_cm(value, CRITERIA_LABELS[criterion])
                profile["values"][criterion] = value
        self.profiles[key] = profile

    def _get_general_settings(self):
        scope = SCOPES[max(0, self.scope_combo.SelectedIndex)]
        mode = MODES[max(0, self.mode_combo.SelectedIndex)]
        tolerance = _parse_cm(self.tolerance_box.Text, "Length tolerance")
        if tolerance < 0:
            raise Exception("Length tolerance cannot be negative.")
        return scope, mode, tolerance

    # -- actions --------------------------------------------------------------

    def _run_check(self):
        self._save_current_profile()
        scope, mode, tolerance = self._get_general_settings()
        exclude_grouped = bool(self.exclude_grouped_checkbox.Checked)
        result = _evaluate_document(
            self.doc, self.uidoc.ActiveView, scope, self.profiles, tolerance,
            self._selected_level_key(), exclude_grouped)
        _save_config(self.profiles, self.tolerance_box.Text, scope, mode,
                     exclude_grouped)
        # A WinForms text box needs Windows line endings.
        self.report_box.Text = _build_report(result, mode).replace("\n", "\r\n")
        chosen = result["matching" if mode == "Matching walls" else "nonmatching"]
        self.status_label.Text = (
            "Profile {0}: {1} walls checked | {2} matching | {3} non-matching | "
            "{4} not checked | {5} selected by current mode".format(
                result.get("profile_level", "?"), result["profile_level_scanned"],
                len(result["matching"]), len(result["nonmatching"]),
                len(result["unprofiled"]), len(chosen)))
        return result, mode

    def _on_copy_profile(self, sender, args):
        try:
            self._save_current_profile()
            source_key = self._selected_level_key()
            target_index = self.copy_to_combo.SelectedIndex
            if target_index < 0:
                raise Exception("Choose a destination level.")
            target_key = self.level_keys[target_index]
            if target_key == source_key:
                raise Exception("Choose a different destination level.")
            # JSON round-trip gives the destination an independent copy.
            self.profiles[target_key] = json.loads(
                json.dumps(self.profiles[source_key]))
            self.status_label.Text = (
                "Profile copied to {0}. Save Profiles or run the check to keep "
                "the change.".format(self.level_names[target_index]))
        except Exception as ex:
            alert(str(ex))

    def _on_save(self, sender, args):
        try:
            self._save_current_profile()
            scope, mode, _ = self._get_general_settings()
            _save_config(self.profiles, self.tolerance_box.Text, scope, mode,
                         bool(self.exclude_grouped_checkbox.Checked))
            self.status_label.Text = "Profiles saved for future runs."
        except Exception as ex:
            alert(str(ex))

    def _on_check(self, sender, args):
        try:
            self._run_check()
        except Exception as ex:
            alert(str(ex))

    def _finish_action(self, action):
        try:
            result, mode = self._run_check()
            selected = result[
                "matching" if mode == "Matching walls" else "nonmatching"]
            if not selected:
                alert("No walls were found for the selected mode.")
                return
            # Freeze the exact wall set and mode produced by this action's check.
            self.action = action
            self.action_mode = mode
            self.action_walls = list(selected)
            self.form.Close()
        except Exception as ex:
            alert(str(ex))

    def _on_select(self, sender, args):
        self._finish_action("select")

    def _on_isolate(self, sender, args):
        self._finish_action("isolate")

    def _on_close(self, sender, args):
        self.form.Close()


# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------

def main():
    uidoc = __revit__.ActiveUIDocument
    if uidoc is None or uidoc.Document is None:
        alert("Open a Revit project before running this tool.")
        return
    doc = uidoc.Document

    try:
        levels, profiles = _load_profiles(doc)
        if not levels:
            alert("No project levels were found.")
            return

        window = WallComplianceWindow(doc, uidoc, levels, profiles)
        window.show()
        if not window.action:
            return

        mode = window.action_mode or "Non-matching walls"
        # Defensive de-duplication keeps SetElementIds deterministic.
        chosen_ids_by_key = {}
        for wall in window.action_walls:
            chosen_ids_by_key[_id_value(wall.Id)] = wall.Id
        chosen_ids = list(chosen_ids_by_key.values())

        if window.action == "select":
            id_list = List[ElementId]()
            for element_id in chosen_ids:
                id_list.Add(element_id)
            uidoc.Selection.SetElementIds(id_list)
            alert("Selected {0} {1}.\n\nNo model parameters were modified.".format(
                len(chosen_ids),
                "matching walls" if mode == "Matching walls" else "non-matching walls"))

        elif window.action == "isolate":
            # Revit requires complete group membership for group isolation.
            isolation_ids = _expand_group_members_for_isolation(doc, chosen_ids)
            id_list = List[ElementId]()
            for element_id in isolation_ids:
                id_list.Add(element_id)
            # IsolateElementsTemporary changes the active view's temporary
            # hide/isolate state, which Revit requires inside a transaction.
            transaction = Transaction(doc, "Wall Compliance - Temporary Isolate")
            transaction.Start()
            try:
                uidoc.ActiveView.IsolateElementsTemporary(id_list)
                status = transaction.Commit()
                if status != TransactionStatus.Committed:
                    raise Exception(
                        "Revit did not commit the temporary isolate (status: {}).".format(status))
            except Exception:
                try:
                    if transaction.GetStatus() == TransactionStatus.Started:
                        transaction.RollBack()
                except Exception:
                    pass
                raise
            uidoc.RefreshActiveView()
            message = "Temporarily isolated {0} result walls in the active view.".format(
                len(chosen_ids))
            extra = len(isolation_ids) - len(chosen_ids)
            if extra > 0:
                message += ("\n\n{0} additional group members were included so grouped "
                            "walls can be isolated correctly.".format(extra))
            message += ("\n\nUse Revit's Reset Temporary Hide/Isolate command to "
                        "restore the view.")
            alert(message)

    except Exception as ex:
        alert("The tool could not complete the operation.\n\n{0}\n\n{1}".format(
            ex, traceback.format_exc()), APP_TITLE + " - Error")


main()
