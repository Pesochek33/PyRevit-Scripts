# -*- coding: utf-8 -*-
"""Shared look for every QoL Tools window: Huninn font, dark / light theme that
follows Revit, soft cold green approve buttons and soft cold red refuse buttons.

Works under both the CPython3 and IronPython engines.
"""

import os

import clr
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

import System.Drawing as SD
import System.Windows.Forms as WF
import System.Drawing.Text as SDT

try:
    import ctypes
except Exception:
    ctypes = None

FONT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "fonts", "Huninn-Regular.ttf")

APPROVE_TEXTS = ("run", "apply", "apply changes", "create floors", "ok", "yes")
REFUSE_TEXTS = ("cancel", "no", "close")

LIGHT = {
    "bg": (246, 247, 249), "field": (255, 255, 255), "text": (28, 32, 38),
    "muted": (104, 112, 124), "border": (196, 202, 212),
    "button": (232, 235, 240), "accent": (52, 122, 176),
    "approve": (172, 219, 202), "approve_text": (16, 62, 50),
    "refuse": (234, 185, 195), "refuse_text": (96, 28, 44),
    "good": (24, 122, 92), "bad": (176, 56, 80),
}
DARK = {
    "bg": (32, 35, 41), "field": (44, 48, 56), "text": (230, 233, 238),
    "muted": (156, 164, 176), "border": (82, 89, 101),
    "button": (58, 63, 73), "accent": (110, 176, 224),
    "approve": (58, 114, 98), "approve_text": (232, 250, 244),
    "refuse": (132, 70, 84), "refuse_text": (253, 236, 240),
    "good": (126, 208, 176), "bad": (238, 146, 164),
}


def is_dark():
    """Revit's own UI theme (2024+); Windows app theme as a fallback."""
    try:
        from Autodesk.Revit.UI import UIThemeManager, UITheme
        return UIThemeManager.CurrentTheme == UITheme.Dark
    except Exception:
        pass
    try:
        from Microsoft.Win32 import Registry
        value = Registry.GetValue(
            r"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion"
            r"\Themes\Personalize", "AppsUseLightTheme", 1)
        return int(value) == 0
    except Exception:
        return False


def color(name):
    r, g, b = (DARK if is_dark() else LIGHT)[name]
    return SD.Color.FromArgb(r, g, b)


def blend(rgb, amount, base="field"):
    """rgb mixed into a theme colour (amount 0..1 of rgb)."""
    under = color(base)
    return SD.Color.FromArgb(
        int(rgb[0] * amount + under.R * (1 - amount)),
        int(rgb[1] * amount + under.G * (1 - amount)),
        int(rgb[2] * amount + under.B * (1 - amount)))


# ---------------------------------------------------------------------
# Font
# ---------------------------------------------------------------------
_fonts = {}


def _load_family():
    if "family" not in _fonts:
        family = None
        try:
            # private to this process: nothing is installed on the PC
            if ctypes is not None and hasattr(ctypes, "windll"):
                ctypes.windll.gdi32.AddFontResourceExW(
                    ctypes.c_wchar_p(FONT_PATH), 0x10, 0)
        except Exception:
            pass
        try:
            collection = SDT.PrivateFontCollection()
            collection.AddFontFile(FONT_PATH)
            _fonts["collection"] = collection      # must stay alive
            family = collection.Families[0]
        except Exception:
            pass
        _fonts["family"] = family
    return _fonts["family"]


def font(size=9.0, style=None):
    style = SD.FontStyle.Regular if style is None else style
    key = (round(float(size), 2), int(style))
    if key not in _fonts:
        family = _load_family()
        for candidate in (family, "Huninn", "Segoe UI"):
            if candidate is None:
                continue
            try:
                made = SD.Font(candidate, float(size), style)
                made.GetHeight()          # fails now, not later, if unusable
                _fonts[key] = made
                break
            except Exception:
                pass
    return _fonts[key]


# ---------------------------------------------------------------------
# Styling
# ---------------------------------------------------------------------
def _native_theme(control, dark_name="DarkMode_Explorer"):
    """Dark scroll bars / drop-downs on native controls (Windows 10+)."""
    if not is_dark() or ctypes is None or not hasattr(ctypes, "windll"):
        return

    def apply_now(sender=None, args=None):
        try:
            ctypes.windll.uxtheme.SetWindowTheme(
                ctypes.c_void_p(control.Handle.ToInt64()),
                ctypes.c_wchar_p(dark_name), None)
        except Exception:
            pass

    control.HandleCreated += apply_now
    if control.IsHandleCreated:
        apply_now()


def _dark_title_bar(form):
    if not is_dark() or ctypes is None or not hasattr(ctypes, "windll"):
        return

    def apply_now(sender=None, args=None):
        try:
            value = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(form.Handle.ToInt64()), 20,
                ctypes.byref(value), 4)
        except Exception:
            pass

    form.HandleCreated += apply_now
    if form.IsHandleCreated:
        apply_now()


def style_button(button, role=None):
    if role is None:
        text = str(button.Text).strip().lower()
        if text in APPROVE_TEXTS:
            role = "approve"
        elif text in REFUSE_TEXTS:
            role = "refuse"
    button.FlatStyle = WF.FlatStyle.Flat
    button.UseVisualStyleBackColor = False
    button.FlatAppearance.BorderSize = 1
    if role in ("approve", "refuse"):
        button.BackColor = color(role)
        button.ForeColor = color(role + "_text")
        button.FlatAppearance.BorderColor = color(role)
        button.Font = font(button.Font.SizeInPoints, SD.FontStyle.Bold)
    else:
        button.BackColor = color("button")
        button.ForeColor = color("text")
        button.FlatAppearance.BorderColor = color("border")


def _style_one(control):
    old = control.Font
    if old is not None and old.FontFamily.Name != "Segoe UI Symbol":
        control.Font = font(old.SizeInPoints, old.Style)
    muted = control.ForeColor.ToArgb() == SD.Color.DimGray.ToArgb()

    if isinstance(control, WF.Button):
        style_button(control)
        return
    if isinstance(control, (WF.TextBox, WF.ListView, WF.ListBox)):
        control.BackColor = color("field")
        control.ForeColor = color("text")
        if isinstance(control, (WF.TextBox, WF.ListView)):
            control.BorderStyle = WF.BorderStyle.FixedSingle
        _native_theme(control)
        return
    if isinstance(control, WF.ComboBox):
        control.FlatStyle = WF.FlatStyle.Flat
        control.BackColor = color("field")
        control.ForeColor = color("text")
        _native_theme(control, "DarkMode_CFD")
        return
    control.BackColor = color("bg")
    control.ForeColor = color("muted" if muted else "text")
    if isinstance(control, WF.Panel):
        _native_theme(control)


def style_tree(control):
    """Style a control and everything inside it."""
    _style_one(control)
    for child in list(control.Controls):
        style_tree(child)


def style_form(form):
    """Call once, after all controls have been added."""
    form.SuspendLayout()
    # positions in these tools are fixed pixels: do not rescale them by font
    form.AutoScaleMode = getattr(WF.AutoScaleMode, "None")
    form.BackColor = color("bg")
    form.ForeColor = color("text")
    form.Font = font(9.0)
    for child in list(form.Controls):
        style_tree(child)
    form.ResumeLayout()
    _dark_title_bar(form)


def use_tab_buttons(form, tabs):
    """WinForms tab headers cannot be themed: hide them, add two buttons."""
    tabs.Appearance = WF.TabAppearance.FlatButtons
    tabs.SizeMode = WF.TabSizeMode.Fixed
    tabs.ItemSize = SD.Size(0, 1)
    buttons = []

    def refresh(sender=None, args=None):
        for index, item in enumerate(buttons):
            active = index == tabs.SelectedIndex
            item.BackColor = color("accent" if active else "button")
            item.ForeColor = color("bg" if active else "text")

    def chooser(index):
        def on_click(sender, args):
            tabs.SelectedIndex = index
        return on_click

    left = tabs.Left + 4
    for index in range(tabs.TabPages.Count):
        item = WF.Button()
        item.Text = tabs.TabPages[index].Text
        item.Location = SD.Point(left, tabs.Top)
        item.Size = SD.Size(330, 30)
        item.Click += chooser(index)
        style_button(item)
        item.Font = font(9.0)
        form.Controls.Add(item)
        buttons.append(item)
        left += 336
    tabs.Top = tabs.Top + 34
    tabs.Height = tabs.Height - 34
    tabs.SelectedIndexChanged += refresh
    refresh()

    # the native frame stays white in dark mode: clip it away
    def clip(sender=None, args=None):
        tabs.Region = SD.Region(SD.Rectangle(4, 4, tabs.Width - 8, tabs.Height - 8))

    tabs.SizeChanged += clip
    clip()


# ---------------------------------------------------------------------
# Message boxes
# ---------------------------------------------------------------------
def _dialog(text, title, buttons):
    form = WF.Form()
    form.Text = title
    form.StartPosition = WF.FormStartPosition.CenterScreen
    form.FormBorderStyle = WF.FormBorderStyle.FixedDialog
    form.MaximizeBox = False
    form.MinimizeBox = False
    form.TopMost = True

    body = WF.Panel()
    body.Location = SD.Point(12, 12)
    body.AutoScroll = True
    message = WF.Label()
    message.Text = str(text)
    message.Font = font(9.5)
    message.AutoSize = True
    message.MaximumSize = SD.Size(420, 0)
    message.Location = SD.Point(4, 4)
    body.Controls.Add(message)
    height = min(360, max(48, message.PreferredHeight + 16))
    body.Size = SD.Size(456, height)
    form.Controls.Add(body)
    form.ClientSize = SD.Size(480, height + 68)

    left = 480 - 12 - 96 * len(buttons)
    for caption, result in buttons:
        item = WF.Button()
        item.Text = caption
        item.DialogResult = result
        item.Location = SD.Point(left, height + 24)
        item.Size = SD.Size(88, 32)
        form.Controls.Add(item)
        if result in (WF.DialogResult.OK, WF.DialogResult.Yes):
            form.AcceptButton = item
        else:
            form.CancelButton = item
        left += 96
    style_form(form)
    answer = form.ShowDialog()
    form.Dispose()
    return answer


def message(text, title="QoL Tools"):
    _dialog(text, title, [("OK", WF.DialogResult.OK)])


def confirm(text, title="QoL Tools"):
    """True when the user answers Yes."""
    return _dialog(text, title, [("No", WF.DialogResult.No),
                                 ("Yes", WF.DialogResult.Yes)]) == WF.DialogResult.Yes


# ---------------------------------------------------------------------
# Slider with fixed steps
# ---------------------------------------------------------------------
def snap(value, minimum, maximum, step):
    steps = int(round((value - minimum) / float(step)))
    return int(max(minimum, min(maximum, minimum + steps * step)))


class Slider(object):
    """Themed slider. Drag or click; arrows buttons move one step."""

    def __init__(self, parent, x, y, width, minimum, maximum, step, value,
                 suffix="", on_change=None):
        self.minimum, self.maximum, self.step = minimum, maximum, step
        self.value = snap(value, minimum, maximum, step)
        self.suffix = suffix
        self.on_change = on_change
        self.enabled = True
        self.track = width - 118

        self.minus = self._step_button(parent, "-", x, y, -1)
        canvas = WF.PictureBox()                 # double buffered by default
        canvas.Location = SD.Point(x + 26, y)
        canvas.Size = SD.Size(self.track, 24)
        canvas.Paint += self._paint
        canvas.MouseDown += self._mouse
        canvas.MouseMove += self._mouse
        parent.Controls.Add(canvas)
        self.canvas = canvas
        self.plus = self._step_button(parent, "+", x + 28 + self.track, y, 1)

        label = WF.Label()
        label.Location = SD.Point(x + 56 + self.track, y + 3)
        label.Size = SD.Size(62, 20)
        parent.Controls.Add(label)
        self.label = label
        self._show()

    def _step_button(self, parent, text, x, y, direction):
        item = WF.Button()
        item.Text = text
        item.Location = SD.Point(x, y)
        item.Size = SD.Size(24, 24)
        item.Click += (lambda s, a: self.set(self.value + direction * self.step))
        parent.Controls.Add(item)
        return item

    def set(self, value, notify=True):
        value = snap(value, self.minimum, self.maximum, self.step)
        if value == self.value:
            return
        self.value = value
        self._show()
        if notify and self.on_change is not None:
            self.on_change()

    def set_enabled(self, enabled):
        self.enabled = enabled
        for control in (self.minus, self.canvas, self.plus, self.label):
            control.Enabled = enabled
        self.canvas.Invalidate()

    def _show(self):
        self.label.Text = "{}{}".format(self.value, self.suffix)
        self.canvas.Invalidate()

    def _fraction(self):
        span = self.maximum - self.minimum
        return (self.value - self.minimum) / float(span) if span else 0.0

    def _paint(self, sender, e):
        g = e.Graphics
        g.Clear(color("bg"))
        usable = self.track - 16
        knob = 8 + int(usable * self._fraction())
        fill = color("accent" if self.enabled else "border")
        g.FillRectangle(SD.SolidBrush(color("border")), 8, 10, usable, 4)
        g.FillRectangle(SD.SolidBrush(fill), 8, 10, knob - 8, 4)
        g.FillEllipse(SD.SolidBrush(fill), knob - 7, 5, 14, 14)

    def _mouse(self, sender, e):
        if e.Button != WF.MouseButtons.Left or not self.enabled:
            return
        fraction = (e.X - 8) / float(max(1, self.track - 16))
        self.set(self.minimum + fraction * (self.maximum - self.minimum))
