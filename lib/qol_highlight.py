# -*- coding: utf-8 -*-
"""Temporary per-element highlight in the active view, with exact restore.

The overrides an element had before are written to a small file under
%APPDATA% and put back when the highlight is cleared.
"""

import json
import os
import tempfile

import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit import DB

COLOR = (255, 128, 0)      # orange, distinct from Check Stairs' red

# property name, setter name, kind
FIELDS = (
    ("ProjectionLineColor", "SetProjectionLineColor", "color"),
    ("ProjectionLineWeight", "SetProjectionLineWeight", "invalid_int"),
    ("ProjectionLinePatternId", "SetProjectionLinePatternId", "id"),
    ("CutLineColor", "SetCutLineColor", "color"),
    ("CutLineWeight", "SetCutLineWeight", "invalid_int"),
    ("CutLinePatternId", "SetCutLinePatternId", "id"),

    ("SurfaceForegroundPatternId", "SetSurfaceForegroundPatternId", "id"),
    ("SurfaceForegroundPatternColor", "SetSurfaceForegroundPatternColor", "color"),
    ("IsSurfaceForegroundPatternVisible", "SetSurfaceForegroundPatternVisible", "bool"),
    ("SurfaceBackgroundPatternId", "SetSurfaceBackgroundPatternId", "id"),
    ("SurfaceBackgroundPatternColor", "SetSurfaceBackgroundPatternColor", "color"),
    ("IsSurfaceBackgroundPatternVisible", "SetSurfaceBackgroundPatternVisible", "bool"),

    ("CutForegroundPatternId", "SetCutForegroundPatternId", "id"),
    ("CutForegroundPatternColor", "SetCutForegroundPatternColor", "color"),
    ("IsCutForegroundPatternVisible", "SetCutForegroundPatternVisible", "bool"),
    ("CutBackgroundPatternId", "SetCutBackgroundPatternId", "id"),
    ("CutBackgroundPatternColor", "SetCutBackgroundPatternColor", "color"),
    ("IsCutBackgroundPatternVisible", "SetCutBackgroundPatternVisible", "bool"),

    ("Halftone", "SetHalftone", "bool"),
    ("Transparency", "SetSurfaceTransparency", "transparency"),
    ("DetailLevel", "SetDetailLevel", "detail"),
)


def _store_path():
    folder = os.path.join(os.environ.get("APPDATA") or tempfile.gettempdir(),
                          "QoLTools")
    if not os.path.isdir(folder):
        os.makedirs(folder)
    return os.path.join(folder, "highlights.json")


def _load():
    try:
        with open(_store_path(), "r") as handle:
            return json.load(handle)
    except Exception:
        return {}


def _save(data):
    """Write highlight state atomically so an interrupted write cannot corrupt it."""
    target = _store_path()
    temporary = target + ".tmp"
    try:
        with open(temporary, "w") as handle:
            json.dump(data, handle)
        os.replace(temporary, target)
    except Exception:
        try:
            if os.path.isfile(temporary):
                os.remove(temporary)
        except Exception:
            pass
        raise


def _idv(element_id):
    try:
        return int(element_id.Value)
    except Exception:
        return int(element_id.IntegerValue)


def _key(doc, view):
    return "{}|{}".format(doc.PathName or doc.Title, view.UniqueId)


def _capture(settings):
    """Serialize every Revit 2025 element-override property we may replace."""
    saved = {}
    for name, _, kind in FIELDS:
        try:
            value = getattr(settings, name)
            if kind == "color":
                if value.IsValid:
                    saved[name] = [int(value.Red), int(value.Green), int(value.Blue)]
            elif kind == "id":
                if _idv(value) != -1:
                    saved[name] = _idv(value)
            elif kind == "invalid_int":
                if int(value) != -1:
                    saved[name] = int(value)
            elif kind == "bool":
                # Store both True and False. Omission would lose explicit
                # false values such as Halftone=False or visible=False.
                saved[name] = bool(value)
            elif kind == "transparency":
                saved[name] = int(value)
            elif kind == "detail":
                saved[name] = str(value)
        except Exception:
            # Keep compatibility with API builds that do not expose a field.
            continue
    return saved


def _restore_settings(saved):
    settings = DB.OverrideGraphicSettings()
    for name, setter, kind in FIELDS:
        if name not in saved:
            continue
        value = saved[name]
        try:
            if kind == "color":
                value = DB.Color(*value)
            elif kind == "id":
                value = DB.ElementId(value)
            elif kind == "invalid_int":
                value = int(value)
            elif kind == "bool":
                value = bool(value)
            elif kind == "transparency":
                value = int(value)
            elif kind == "detail":
                value = getattr(DB.ViewDetailLevel, value)
            getattr(settings, setter)(value)
        except Exception:
            # Do not lose other saved properties if one API field differs.
            continue
    return settings


def _solid_fill_id(doc):
    for element in DB.FilteredElementCollector(doc).OfClass(DB.FillPatternElement):
        if element.GetFillPattern().IsSolidFill:
            return element.Id
    return None


def _with_children(doc, element_ids):
    """Curtain walls draw through their panels and mullions: include them."""
    seen, result = set(), []
    for element_id in element_ids:
        ids = [element_id]
        element = doc.GetElement(element_id)
        grid = getattr(element, "CurtainGrid", None)
        if grid is not None:
            ids += list(grid.GetPanelIds()) + list(grid.GetMullionIds())
        for eid in ids:
            if _idv(eid) not in seen:
                seen.add(_idv(eid))
                result.append(eid)
    return result


def _restore_view(doc, view, saved):
    count = 0
    for unique_id, settings in saved.items():
        element = doc.GetElement(unique_id)
        if element is None:
            continue
        view.SetElementOverrides(element.Id, _restore_settings(settings))
        count += 1
    return count


def clear(doc, view):
    """Restore everything highlighted in this view. Returns the element count."""
    data = _load()
    saved = data.get(_key(doc, view))
    if not saved:
        return 0
    transaction = DB.Transaction(doc, "Clear Check Dist highlight")
    transaction.Start()
    try:
        count = _restore_view(doc, view, saved)
        transaction.Commit()
    except Exception:
        transaction.RollBack()
        raise
    del data[_key(doc, view)]
    _save(data)
    return count


def apply(doc, view, element_ids):
    """Highlight the elements in the view. Returns the element count."""
    if not view.AreGraphicsOverridesAllowed():
        raise Exception("This view does not allow element graphic overrides.")
    clear(doc, view)                      # never stack on an older highlight

    red = DB.Color(*COLOR)
    fill = _solid_fill_id(doc)

    saved, count = {}, 0
    transaction = DB.Transaction(doc, "Check Dist highlight")
    transaction.Start()
    try:
        for element_id in _with_children(doc, element_ids):
            element = doc.GetElement(element_id)
            if element is None:
                continue

            original_settings = view.GetElementOverrides(element_id)
            original = _capture(original_settings)

            # Clone current settings and change only this tool's highlight
            # properties. Existing patterns, transparency, halftone and
            # detail-level overrides remain untouched.
            highlighted_settings = DB.OverrideGraphicSettings(original_settings)
            highlighted_settings.SetProjectionLineColor(red)
            highlighted_settings.SetProjectionLineWeight(6)
            highlighted_settings.SetCutLineColor(red)
            highlighted_settings.SetCutLineWeight(6)
            if fill is not None:
                highlighted_settings.SetSurfaceForegroundPatternId(fill)
                highlighted_settings.SetSurfaceForegroundPatternColor(red)
                highlighted_settings.SetCutForegroundPatternId(fill)
                highlighted_settings.SetCutForegroundPatternColor(red)

            try:
                view.SetElementOverrides(element_id, highlighted_settings)
            except Exception:
                continue
            saved[element.UniqueId] = original
            count += 1
        # stored before commit: if the file cannot be written, nothing changes
        data = _load()
        data[_key(doc, view)] = saved
        _save(data)
        transaction.Commit()
    except Exception:
        transaction.RollBack()
        raise
    return count
