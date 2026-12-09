# -*- coding: utf-8 -*-
"""Stair Check

Checks component-based stairs against riser / tread / Blondel limits
and highlights failed stairs RED in the active view.

Pick stairs when prompted. Choose "Clear red overrides" in the first
dialog to reset the overrides instead of running the check.
"""
# pyRevit CPython3 engine (pyRevit 5+, Revit 2025)
#! python3

__title__ = "Stair\nCheck"
__author__ = ""

import uuid

import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")

from Autodesk.Revit.DB import (
    BuiltInCategory, Color, ElementId, FillPatternElement,
    FilteredElementCollector, OverrideGraphicSettings, SpecTypeId,
    StorageType, Transaction, UnitTypeId, UnitUtils
)
from Autodesk.Revit.DB.Architecture import Stairs
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

from pyrevit import forms, script

# ============================================================
# SETTINGS
# ============================================================
MIN_ACTUAL_RISER_MM = 165.0
MAX_ACTUAL_RISER_MM = 175.0
MIN_ACTUAL_TREAD_MM = 260.0
MAX_ACTUAL_TREAD_MM = 300.0
MIN_FORMULA_MM = 610.0
MAX_FORMULA_MM = 630.0
EQUALITY_TOLERANCE_MM = 1.0
BOUNDARY_EPSILON_MM = 0.01

RED = Color(255, 0, 0)
LINE_WEIGHT = 8
SURFACE_TRANSPARENCY = 45

# ============================================================
# DOCUMENT
# ============================================================
uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document
view = doc.ActiveView
output = script.get_output()

# ============================================================
# INPUT (replaces the Dynamo boolean node)
# ============================================================
choice = forms.alert(
    "What do you want to do?",
    title="Stair Check",
    options=["Check stairs", "Clear red overrides"],
)
if not choice:
    script.exit()
reset_overrides = (choice == "Clear red overrides")


# ============================================================
# HELPERS
# ============================================================
def to_mm(value):
    return UnitUtils.ConvertFromInternalUnits(value, UnitTypeId.Millimeters)


def fmt(value):
    return "{:.1f}".format(value)


def fmt_precise(value):
    return "{:.3f}".format(value)


def within_range(value, minimum, maximum):
    return (minimum - BOUNDARY_EPSILON_MM
            <= value
            <= maximum + BOUNDARY_EPSILON_MM)


def supports_graphics_overrides(active_view):
    try:
        if active_view.IsTemplate:
            return False
        return active_view.AreGraphicsOverridesAllowed()
    except Exception:
        return False


can_apply_graphics = supports_graphics_overrides(view)


# ============================================================
# SELECTION
# ============================================================
class StairSelectionFilter(ISelectionFilter):
    __namespace__ = "PyRevitStairSelectionFilter_" + uuid.uuid4().hex

    def AllowElement(self, element):
        try:
            if element.Category is None:
                return False
            if element.Category.Id != ElementId(BuiltInCategory.OST_Stairs):
                return False
            return Stairs.IsByComponent(doc, element.Id)
        except Exception:
            return False

    def AllowReference(self, reference, position):
        return False


selected_stairs = []
selection_cancelled = False
selection_error = None

try:
    prompt = (
        "Select component-based stairs whose graphic overrides should be reset. "
        "Press Finish when done."
        if reset_overrides else
        "Select component-based stairs to check. Press Finish when done."
    )
    refs = uidoc.Selection.PickObjects(
        ObjectType.Element, StairSelectionFilter(), prompt)

    seen = set()
    for ref in refs:
        el = doc.GetElement(ref.ElementId)
        if el is None:
            continue
        key = str(el.Id)
        if key not in seen:
            seen.add(key)
            selected_stairs.append(el)
except OperationCanceledException:
    selection_cancelled = True
except Exception as ex:
    selection_error = str(ex)


# ============================================================
# STAIR INFO
# ============================================================
def get_level_name(stair):
    try:
        level = doc.GetElement(stair.LevelId)
        if level is not None:
            return level.Name
    except Exception:
        pass
    return "Unknown level"


def get_stair_component_ids(stair):
    ids = [stair.Id]
    for method_name in ("GetStairsRuns", "GetStairsLandings", "GetStairsSupports"):
        try:
            for element_id in getattr(stair, method_name)():
                if element_id not in ids:
                    ids.append(element_id)
        except Exception:
            pass
    return ids


# ============================================================
# H AND b PARAMETER CHECKS
# ============================================================
def find_parameter(element, parameter_name):
    try:
        for parameter in element.Parameters:
            if parameter.Definition is None:
                continue
            if parameter.Definition.Name.strip().lower() == parameter_name.lower():
                return parameter
    except Exception:
        pass
    return None


def read_length_parameter(stair, parameter_name):
    sources = [("Instance", stair)]
    try:
        type_element = doc.GetElement(stair.GetTypeId())
        if type_element is not None:
            sources.append(("Type", type_element))
    except Exception:
        pass

    for source_name, element in sources:
        parameter = find_parameter(element, parameter_name)
        if parameter is None:
            continue
        try:
            if parameter.StorageType != StorageType.Double:
                return ("invalid", None, source_name + " parameter is not a length value")
            if parameter.Definition.GetDataType() != SpecTypeId.Length:
                return ("invalid", None, source_name + " parameter is not defined as Length")
            if not parameter.HasValue:
                return ("invalid", None, source_name + " parameter has no value")
            return ("valid", to_mm(parameter.AsDouble()), source_name)
        except Exception as ex:
            return ("invalid", None, str(ex))

    return ("missing", None, "Parameter not found")


def check_named_parameter(stair, parameter_name, actual_mm):
    state, value, source = read_length_parameter(stair, parameter_name)

    # Missing optional parameter: the actual Revit dimension is used.
    if state == "missing":
        return (True, None)
    if state == "invalid":
        return (False, parameter_name + " parameter error: " + source)

    if abs(value - actual_mm) <= EQUALITY_TOLERANCE_MM:
        return (True, None)

    return (False,
            parameter_name + " parameter mismatch: " + fmt(value) +
            " mm; actual = " + fmt(actual_mm) + " mm (" + source + ").")


# ============================================================
# GRAPHIC OVERRIDES
# ============================================================
def find_solid_fill():
    try:
        for pattern_element in FilteredElementCollector(doc).OfClass(FillPatternElement):
            try:
                if pattern_element.GetFillPattern().IsSolidFill:
                    return pattern_element.Id
            except Exception:
                pass
    except Exception:
        pass
    return None


def make_red_override(solid_fill_id):
    s = OverrideGraphicSettings()
    s.SetProjectionLineColor(RED)
    s.SetProjectionLineWeight(LINE_WEIGHT)
    s.SetCutLineColor(RED)
    s.SetCutLineWeight(LINE_WEIGHT)

    if solid_fill_id is not None:
        s.SetCutForegroundPatternId(solid_fill_id)
        s.SetCutForegroundPatternColor(RED)
        s.SetCutForegroundPatternVisible(True)
        s.SetSurfaceForegroundPatternId(solid_fill_id)
        s.SetSurfaceForegroundPatternColor(RED)
        s.SetSurfaceForegroundPatternVisible(True)
        s.SetSurfaceTransparency(SURFACE_TRANSPARENCY)
    return s


def is_script_red_override(s, solid_fill_id):
    try:
        cut = s.CutLineColor
        proj = s.ProjectionLineColor
        base_match = (
            cut.Red == 255 and cut.Green == 0 and cut.Blue == 0 and
            proj.Red == 255 and proj.Green == 0 and proj.Blue == 0 and
            s.CutLineWeight == LINE_WEIGHT and
            s.ProjectionLineWeight == LINE_WEIGHT
        )
        if not base_match:
            return False
        if solid_fill_id is not None:
            return (s.CutForegroundPatternId == solid_fill_id and
                    s.SurfaceForegroundPatternId == solid_fill_id and
                    s.Transparency == SURFACE_TRANSPARENCY)
        return True
    except Exception:
        return False


# ============================================================
# RESET MODE
# ============================================================
run_mode = "reset" if reset_overrides else "check"
reset_is_ready = (reset_overrides and bool(selected_stairs)
                  and not selection_error and not selection_cancelled)

results = []
failed = []
reset_message = ""
reset_errors = []
reset_target_count = 0
reset_stair_ids = []

if reset_is_ready:
    if not can_apply_graphics:
        reset_message = ("The active view does not support element graphic overrides. "
                         "No overrides were reset.")
    else:
        reset_targets = {}
        for st in selected_stairs:
            reset_stair_ids.append(str(st.Id))
            for eid in get_stair_component_ids(st):
                reset_targets[str(eid)] = eid

        t = Transaction(doc, "Reset stair overrides")
        t.Start()
        try:
            for eid in reset_targets.values():
                try:
                    view.SetElementOverrides(eid, OverrideGraphicSettings())
                    reset_target_count += 1
                except Exception as ex:
                    reset_errors.append("Element " + str(eid) + ": " + str(ex))
            t.Commit()
        except Exception:
            t.RollBack()
            raise

        if reset_errors:
            reset_message = ("Reset overrides on " + str(reset_target_count) +
                             " elements. " + str(len(reset_errors)) +
                             " elements could not be reset.")
        else:
            reset_message = ("Graphic overrides reset on " + str(reset_target_count) +
                             " selected stair elements and components in: " + view.Name)

# ============================================================
# CHECK MODE
# ============================================================
for stair in (selected_stairs if run_mode == "check" else []):
    stair_id = stair.Id
    level_name = get_level_name(stair)
    components = get_stair_component_ids(stair)

    try:
        h_actual = to_mm(stair.ActualRiserHeight)
        b_actual = to_mm(stair.ActualTreadDepth)

        actual_riser_ok = within_range(h_actual, MIN_ACTUAL_RISER_MM, MAX_ACTUAL_RISER_MM)
        actual_tread_ok = within_range(b_actual, MIN_ACTUAL_TREAD_MM, MAX_ACTUAL_TREAD_MM)

        formula_value = 2.0 * h_actual + b_actual
        formula_ok = within_range(formula_value, MIN_FORMULA_MM, MAX_FORMULA_MM)

        h_parameter_ok, h_parameter_error = check_named_parameter(stair, "H", h_actual)
        b_parameter_ok, b_parameter_error = check_named_parameter(stair, "b", b_actual)

        dimensions_ok = h_actual > 0 and b_actual > 0

        issues = []
        if not actual_riser_ok:
            issues.append("Actual riser height = " + fmt_precise(h_actual) +
                          " mm; required range: 165-175 mm.")
        if not actual_tread_ok:
            issues.append("Actual tread depth = " + fmt_precise(b_actual) +
                          " mm; required range: 260-300 mm.")
        if not formula_ok:
            issues.append("2h+b = " + fmt_precise(formula_value) +
                          " mm; required range: 610-630 mm.")
        if not h_parameter_ok and h_parameter_error:
            issues.append(h_parameter_error)
        if not b_parameter_ok and b_parameter_error:
            issues.append(b_parameter_error)
        if not dimensions_ok:
            issues.append("Invalid actual stair dimensions.")

        is_ok = (actual_riser_ok and actual_tread_ok and formula_ok and
                 h_parameter_ok and b_parameter_ok and dimensions_ok)

        result = {"id": stair_id, "level": level_name, "h": h_actual,
                  "b": b_actual, "formula": formula_value, "ok": is_ok,
                  "issues": issues, "components": components}
    except Exception as ex:
        result = {"id": stair_id, "level": level_name, "h": None, "b": None,
                  "formula": None, "ok": False,
                  "issues": ["Could not check stair: " + str(ex)],
                  "components": components}

    results.append(result)
    if not result["ok"]:
        failed.append(result)

# ============================================================
# APPLY RED HIGHLIGHT
# ============================================================
highlight_message = ""

if reset_is_ready:
    highlight_message = reset_message

elif can_apply_graphics and results:
    solid_fill_id = find_solid_fill()
    red_settings = make_red_override(solid_fill_id)
    override_errors = []

    t = Transaction(doc, "Stair check - highlight failed stairs")
    t.Start()
    try:
        for result in results:
            for eid in result["components"]:
                try:
                    if result["ok"]:
                        current = view.GetElementOverrides(eid)
                        if is_script_red_override(current, solid_fill_id):
                            view.SetElementOverrides(eid, OverrideGraphicSettings())
                    else:
                        view.SetElementOverrides(eid, red_settings)
                except Exception as ex:
                    override_errors.append("Element " + str(eid) + ": " + str(ex))
        t.Commit()
    except Exception:
        t.RollBack()
        raise

    if override_errors:
        highlight_message = ("Some graphical overrides could not be applied: " +
                             "; ".join(override_errors))
    elif failed:
        highlight_message = "Incorrect stairs highlighted RED in active view: " + view.Name
    else:
        highlight_message = ("All selected stairs passed. Previous script-generated "
                             "red highlights cleared in: " + view.Name)

elif not can_apply_graphics and results:
    highlight_message = ("Active view does not support element graphic overrides. "
                         "Checks completed, but red highlighting was not applied.")

# ============================================================
# OUTPUT (replaces OUT[] and the Watch nodes)
# ============================================================
total = len(results)
failed_count = len(failed)
passed_count = total - failed_count

if selection_error:
    output.print_md("# ❌ SELECTION ERROR\n\n**Stair selection failed.**\n\n" + selection_error)

elif selection_cancelled:
    output.print_md("# ⚠️ SELECTION CANCELLED\n\nNo stairs were checked.")

elif reset_is_ready:
    output.print_md("# GRAPHIC OVERRIDES RESET")
    output.print_md("**Active view:** " + view.Name)
    output.print_md("**Selected stairs:** " + str(len(reset_stair_ids)))
    output.print_md("**Elements reset:** " + str(reset_target_count))
    output.print_md("## Selected stair IDs")
    for sid in reset_stair_ids:
        output.print_md("- " + output.linkify(ElementId(int(sid)), sid))
    if reset_errors:
        output.print_md("## Elements with errors")
        for e in reset_errors:
            output.print_md("- " + e)
    elif not can_apply_graphics:
        output.print_md(reset_message)
    else:
        output.print_md("✅ Element-specific graphic overrides were reset.")

elif total == 0:
    output.print_md("# ⚠️ NO STAIRS SELECTED\n\nSelect component-based stairs and run again.")

else:
    if failed_count == 0:
        output.print_md("# ✅ ALL STAIRS ARE GOOD\n\n**STAIR COMPLIANCE CHECK PASSED**")
    else:
        bad_levels = sorted(set(r["level"] for r in failed), key=lambda x: x.lower())
        output.print_md("# ❌ STAIR COMPLIANCE FAILED\n\n**Some stairs require corrections.**")
        output.print_md("**Affected levels:** " + ", ".join(bad_levels))

    output.print_md("**Stairs checked:** {}  |  **Passed:** {}  |  **Failed:** {}".format(
        total, passed_count, failed_count))

    output.print_md("## Inspection criteria")
    output.print_md("- **Actual riser height:** 165-175 mm\n"
                    "- **Actual tread depth:** 260-300 mm\n"
                    "- **Blondel formula:** 610-630 mm\n"
                    "- **Custom H/b tolerance:** 1 mm")

    rows = []
    for r in results:
        status = "✅ PASS" if r["ok"] else "❌ FAIL"
        if r["h"] is None:
            h_t = b_t = f_t = "-"
        else:
            h_t, b_t, f_t = fmt(r["h"]), fmt(r["b"]), fmt_precise(r["formula"])
        rows.append([status, output.linkify(r["id"], str(r["id"])), h_t, b_t, f_t])

    output.print_table(
        table_data=rows,
        columns=["Result", "Stair ID", "Riser (h)", "Tread (b)", "2h+b"],
    )

    if failed:
        output.print_md("## Problems found")
        for r in failed:
            output.print_md("**Stair ID: " + output.linkify(r["id"], str(r["id"])) + "**")
            for issue in r["issues"]:
                output.print_md("- ❌ " + issue)
        output.print_md("## Failed stair IDs")
        for r in failed:
            output.print_md("- " + output.linkify(r["id"], str(r["id"])))

    if highlight_message:
        output.print_md("---\n**Highlighting:** " + highlight_message)
