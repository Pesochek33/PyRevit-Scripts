# -*- coding: utf-8 -*-
"""Graphite color and border refinement for the shared QoL Tools UI.

Import this module immediately after ``import qol_ui`` in a tool script.
It updates the shared palette and button/border styling without changing the
base qol_ui API. Compatible with the CPython 3 / IronPython 2 syntax used by
pyRevit scripts.
"""

import qol_ui as _ui
import System.Drawing as _SD
import System.Windows.Forms as _WF


# Graphite palette: RGB(22, 22, 22) background with neutral graphite surfaces.
GRAPHITE = {
    "bg": (22, 22, 22),
    "panel": (32, 32, 32),
    "field": (42, 42, 42),
    "text": (242, 242, 242),
    "muted": (184, 184, 184),
    "border": (69, 69, 69),
    "button": (51, 51, 51),
    "button_hover": (69, 69, 69),
    "button_pressed": (38, 38, 38),
    "accent": (110, 168, 254),

    # Cold, muted green for Apply / Run / affirmative actions.
    "approve": (43, 70, 61),
    "approve_text": (216, 238, 229),
    "approve_border": (82, 119, 105),
    "approve_hover": (55, 88, 76),
    "approve_pressed": (32, 55, 47),

    # Cold, muted red for Cancel / No / Close actions.
    "refuse": (74, 51, 57),
    "refuse_text": (241, 222, 227),
    "refuse_border": (122, 85, 95),
    "refuse_hover": (93, 62, 70),
    "refuse_pressed": (56, 37, 43),

    "good": (119, 201, 154),
    "bad": (229, 139, 145),
}

_APPROVE_PREFIXES = ("apply", "run", "create floors", "confirm", "yes", "ok")
_REFUSE_PREFIXES = ("cancel", "no", "close", "back")
_PANEL_HOOKS = {}
_GROUP_HOOKS = {}


def _rgb(name):
    value = GRAPHITE.get(name)
    if value is None:
        value = GRAPHITE["border"]
    return _SD.Color.FromArgb(int(value[0]), int(value[1]), int(value[2]))


def _button_role(button, role):
    if role:
        return role
    try:
        caption = str(button.Text).strip().lower()
    except Exception:
        caption = ""
    for prefix in _APPROVE_PREFIXES:
        if caption == prefix or caption.startswith(prefix + " ") or caption.startswith(prefix + "..."):
            return "approve"
    for prefix in _REFUSE_PREFIXES:
        if caption == prefix or caption.startswith(prefix + " ") or caption.startswith(prefix + "..."):
            return "refuse"
    return None


def style_button(button, role=None):
    """Apply the shared graphite button style and semantic action colors."""
    role = _button_role(button, role)
    button.FlatStyle = _WF.FlatStyle.Flat
    button.UseVisualStyleBackColor = False
    button.FlatAppearance.BorderSize = 1

    if role == "approve":
        button.BackColor = _rgb("approve")
        button.ForeColor = _rgb("approve_text")
        button.FlatAppearance.BorderColor = _rgb("approve_border")
        button.FlatAppearance.MouseOverBackColor = _rgb("approve_hover")
        button.FlatAppearance.MouseDownBackColor = _rgb("approve_pressed")
        try:
            button.Font = _ui.font(button.Font.SizeInPoints, _SD.FontStyle.Bold)
        except Exception:
            pass
    elif role == "refuse":
        button.BackColor = _rgb("refuse")
        button.ForeColor = _rgb("refuse_text")
        button.FlatAppearance.BorderColor = _rgb("refuse_border")
        button.FlatAppearance.MouseOverBackColor = _rgb("refuse_hover")
        button.FlatAppearance.MouseDownBackColor = _rgb("refuse_pressed")
        try:
            button.Font = _ui.font(button.Font.SizeInPoints, _SD.FontStyle.Bold)
        except Exception:
            pass
    else:
        button.BackColor = _rgb("button")
        button.ForeColor = _rgb("text")
        button.FlatAppearance.BorderColor = _rgb("border")
        button.FlatAppearance.MouseOverBackColor = _rgb("button_hover")
        button.FlatAppearance.MouseDownBackColor = _rgb("button_pressed")


def _draw_panel_border(sender, event):
    graphics = event.Graphics
    pen = _SD.Pen(_rgb("border"), 1.0)
    try:
        width = int(sender.ClientSize.Width)
        height = int(sender.ClientSize.Height)
        if width > 1 and height > 1:
            graphics.DrawRectangle(pen, 0, 0, width - 1, height - 1)
    finally:
        pen.Dispose()


def _draw_group_border(sender, event):
    graphics = event.Graphics
    pen = _SD.Pen(_rgb("border"), 1.0)
    try:
        width = int(sender.ClientSize.Width)
        height = int(sender.ClientSize.Height)
        if width < 2 or height < 12:
            return
        try:
            measured = _WF.TextRenderer.MeasureText(str(sender.Text), sender.Font)
            title_width = int(measured.Width) + 10
        except Exception:
            title_width = 80
        left_title = 8
        right_title = min(width - 8, left_title + title_width)
        y = 7
        graphics.DrawLine(pen, 0, y, max(0, left_title - 4), y)
        graphics.DrawLine(pen, right_title, y, width - 1, y)
        graphics.DrawLine(pen, 0, y, 0, height - 1)
        graphics.DrawLine(pen, width - 1, y, width - 1, height - 1)
        graphics.DrawLine(pen, 0, height - 1, width - 1, height - 1)
    finally:
        pen.Dispose()


def _theme_control_border(control):
    """Give Panels and GroupBoxes an explicitly palette-matched outline."""
    key = id(control)
    if isinstance(control, _WF.Panel):
        try:
            if control.BorderStyle != getattr(_WF.BorderStyle, "None"):
                control.BorderStyle = getattr(_WF.BorderStyle, "None")
                if key not in _PANEL_HOOKS:
                    control.Paint += _draw_panel_border
                    _PANEL_HOOKS[key] = control
        except Exception:
            pass
    elif isinstance(control, _WF.GroupBox):
        try:
            control.ForeColor = _rgb("text")
            control.FlatStyle = _WF.FlatStyle.Flat
            if key not in _GROUP_HOOKS:
                control.Paint += _draw_group_border
                _GROUP_HOOKS[key] = control
        except Exception:
            pass


def apply():
    """Patch the shared qol_ui module once per pyRevit engine session."""
    if getattr(_ui, "_qol_graphite_theme_applied", False):
        return

    # Use Graphite consistently, regardless of Revit's light/dark setting.
    _ui.DARK.update(GRAPHITE)
    _ui.LIGHT.update(GRAPHITE)
    _ui.is_dark = lambda: True

    # Keep the existing public color() function, but make all Graphite keys
    # available to it through both palette dictionaries.
    _ui.DARK.update(GRAPHITE)
    _ui.LIGHT.update(GRAPHITE)

    _ui.style_button = style_button

    original_style_one = _ui._style_one

    def graphite_style_one(control):
        original_style_one(control)
        _theme_control_border(control)

    _ui._style_one = graphite_style_one
    _ui._qol_graphite_theme_applied = True


apply()
