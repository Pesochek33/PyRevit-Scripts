# -*- coding: utf-8 -*-
"""Shared appearance and global settings for all QoL Tools windows.

The selected theme is stored per Windows user. The default follows Revit;
Graphite can be selected globally from the QoL Settings ribbon button.
Compatible with the pyRevit CPython 3 engine.
"""

import os
import json
import tempfile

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

APPROVE_TEXTS = ("run", "apply", "apply changes", "create floors", "create floor", "confirm", "save", "update", "continue", "ok", "yes")
REFUSE_TEXTS = ("cancel", "no", "close", "back", "not now")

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


# ---------------------------------------------------------------------
# Global theme preference
# ---------------------------------------------------------------------
GRAPHITE = {
    "bg": (22, 22, 22),
    "panel": (32, 32, 32),
    "panel_alt": (37, 37, 37),
    "field": (42, 42, 42),
    "text": (242, 242, 242),
    "muted": (184, 184, 184),
    "border": (69, 69, 69),
    "button": (51, 51, 51),
    "button_hover": (69, 69, 69),
    "button_pressed": (38, 38, 38),
    "accent": (110, 168, 254),
    "approve": (43, 70, 61),
    "approve_text": (216, 238, 229),
    "approve_border": (82, 119, 105),
    "approve_hover": (55, 88, 76),
    "approve_pressed": (32, 55, 47),
    "refuse": (74, 51, 57),
    "refuse_text": (241, 222, 227),
    "refuse_border": (122, 85, 95),
    "refuse_hover": (93, 62, 70),
    "refuse_pressed": (56, 37, 43),
    "good": (119, 201, 154),
    "bad": (229, 139, 145),
    "warning": (224, 185, 112),
    "info": (132, 176, 224),
}

LIGHT.update({
    "panel": (241, 243, 246), "panel_alt": (234, 237, 242),
    "button_hover": (220, 225, 232), "button_pressed": (204, 211, 220),
    "approve_border": (92, 151, 131), "approve_hover": (159, 211, 192),
    "approve_pressed": (143, 196, 177),
    "refuse_border": (177, 113, 128), "refuse_hover": (241, 200, 208),
    "refuse_pressed": (222, 167, 179),
    "warning": (168, 119, 34), "info": (52, 122, 176),
})
DARK.update({
    "panel": (39, 42, 49), "panel_alt": (46, 50, 59),
    "button_hover": (73, 79, 91), "button_pressed": (48, 53, 62),
    "approve_border": (98, 158, 138), "approve_hover": (70, 131, 112),
    "approve_pressed": (48, 96, 81),
    "refuse_border": (168, 100, 116), "refuse_hover": (151, 83, 101),
    "refuse_pressed": (103, 55, 69),
    "warning": (232, 190, 112), "info": (125, 177, 224),
})

SETTINGS_FOLDER = "QoLTools"
SETTINGS_FILENAME = "ui_settings.json"
VALID_THEMES = ("revit", "graphite")


def _settings_path():
    root = os.environ.get("LOCALAPPDATA")
    if not root:
        root = os.path.expanduser("~")
    return os.path.join(root, SETTINGS_FOLDER, SETTINGS_FILENAME)


def get_theme():
    """Return the persisted theme name: revit or graphite."""
    try:
        with open(_settings_path(), "r") as stream:
            data = json.load(stream)
        name = str(data.get("theme", "revit")).strip().lower()
        return name if name in VALID_THEMES else "revit"
    except Exception:
        return "revit"


def save_theme(name):
    """Persist the global theme for the current Windows user."""
    name = str(name).strip().lower()
    if name not in VALID_THEMES:
        raise ValueError("Unsupported QoL Tools theme: {}".format(name))

    target = _settings_path()
    folder = os.path.dirname(target)
    if not os.path.isdir(folder):
        os.makedirs(folder)

    descriptor, temporary = tempfile.mkstemp(
        prefix="qol_ui_settings_", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(descriptor, "w") as stream:
            json.dump({"version": 1, "theme": name}, stream, indent=2)
        if os.path.isfile(target):
            os.remove(target)
        os.rename(temporary, target)
    except Exception:
        try:
            if os.path.isfile(temporary):
                os.remove(temporary)
        except Exception:
            pass
        raise
    return target


def _active_palette():
    if get_theme() == "graphite":
        return GRAPHITE
    return DARK if is_dark() else LIGHT



def is_dark():
    """True for Graphite or when Revit / Windows is using dark mode."""
    if get_theme() == "graphite":
        return True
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
    palette = _active_palette()
    r, g, b = palette.get(name, palette["text"])
    return SD.Color.FromArgb(int(r), int(g), int(b))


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


def _button_role_from_text(caption):
    caption = str(caption).strip().lower()
    for phrase in APPROVE_TEXTS:
        if caption == phrase or caption.startswith(phrase + " ") or caption.startswith(phrase + "..."):
            return "approve"
    for phrase in REFUSE_TEXTS:
        if caption == phrase or caption.startswith(phrase + " ") or caption.startswith(phrase + "..."):
            return "refuse"
    return None


def style_button(button, role=None):
    if role is None:
        role = _button_role_from_text(button.Text)
    button.FlatStyle = WF.FlatStyle.Flat
    button.UseVisualStyleBackColor = False
    button.FlatAppearance.BorderSize = 1

    if role == "approve":
        button.BackColor = color("approve")
        button.ForeColor = color("approve_text")
        button.FlatAppearance.BorderColor = color("approve_border")
        button.FlatAppearance.MouseOverBackColor = color("approve_hover")
        button.FlatAppearance.MouseDownBackColor = color("approve_pressed")
        button.Font = font(button.Font.SizeInPoints, SD.FontStyle.Bold)
    elif role == "refuse":
        button.BackColor = color("refuse")
        button.ForeColor = color("refuse_text")
        button.FlatAppearance.BorderColor = color("refuse_border")
        button.FlatAppearance.MouseOverBackColor = color("refuse_hover")
        button.FlatAppearance.MouseDownBackColor = color("refuse_pressed")
        button.Font = font(button.Font.SizeInPoints, SD.FontStyle.Bold)
    else:
        button.BackColor = color("button")
        button.ForeColor = color("text")
        button.FlatAppearance.BorderColor = color("border")
        button.FlatAppearance.MouseOverBackColor = color("button_hover")
        button.FlatAppearance.MouseDownBackColor = color("button_pressed")


_PANEL_BORDER_HOOKS = set()
_GROUPBOX_BORDER_HOOKS = set()


def _draw_groupbox_border(sender, event):
    pen = SD.Pen(color("border"), 1.0)
    try:
        width = int(sender.ClientSize.Width)
        height = int(sender.ClientSize.Height)
        if width < 2 or height < 12:
            return
        try:
            measured = WF.TextRenderer.MeasureText(str(sender.Text), sender.Font)
            title_width = int(measured.Width) + 10
        except Exception:
            title_width = 80
        title_start = 8
        title_end = min(width - 8, title_start + title_width)
        y = 7
        graphics = event.Graphics
        graphics.DrawLine(pen, 0, y, max(0, title_start - 4), y)
        graphics.DrawLine(pen, title_end, y, width - 1, y)
        graphics.DrawLine(pen, 0, y, 0, height - 1)
        graphics.DrawLine(pen, width - 1, y, width - 1, height - 1)
        graphics.DrawLine(pen, 0, height - 1, width - 1, height - 1)
    finally:
        pen.Dispose()


def _draw_panel_border(sender, event):
    pen = SD.Pen(color("border"), 1.0)
    try:
        width = int(sender.ClientSize.Width)
        height = int(sender.ClientSize.Height)
        if width > 1 and height > 1:
            event.Graphics.DrawRectangle(pen, 0, 0, width - 1, height - 1)
    finally:
        pen.Dispose()


def _style_one(control):
    old = control.Font
    if old is not None and old.FontFamily.Name != "Segoe UI Symbol":
        control.Font = font(old.SizeInPoints, old.Style)
    try:
        muted = control.ForeColor.ToArgb() == SD.Color.DimGray.ToArgb()
    except Exception:
        muted = False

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

    if isinstance(control, WF.GroupBox):
        control.BackColor = color("panel")
        control.ForeColor = color("text")
        control.FlatStyle = WF.FlatStyle.Flat
        key = id(control)
        if key not in _GROUPBOX_BORDER_HOOKS:
            control.Paint += _draw_groupbox_border
            _GROUPBOX_BORDER_HOOKS.add(key)
        return

    if isinstance(control, WF.Panel):
        control.BackColor = color("panel")
        try:
            if control.BorderStyle != WF.BorderStyle.None:
                control.BorderStyle = WF.BorderStyle.None
                key = id(control)
                if key not in _PANEL_BORDER_HOOKS:
                    control.Paint += _draw_panel_border
                    _PANEL_BORDER_HOOKS.add(key)
        except Exception:
            pass
        _native_theme(control)
        return

    if isinstance(control, WF.Label):
        try:
            control.BackColor = control.Parent.BackColor if control.Parent is not None else color("bg")
        except Exception:
            control.BackColor = color("bg")
        control.ForeColor = color("muted" if muted else "text")
        return

    if isinstance(control, (WF.CheckBox, WF.RadioButton)):
        try:
            control.BackColor = control.Parent.BackColor
        except Exception:
            control.BackColor = color("bg")
        control.ForeColor = color("text")
        return

    if isinstance(control, WF.PictureBox):
        control.BackColor = color("panel")
        control.ForeColor = color("text")
        return

    control.BackColor = color("bg")
    control.ForeColor = color("muted" if muted else "text")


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
# Global settings dialog
# ---------------------------------------------------------------------
def show_settings():
    """Show the per-user global QoL Tools appearance settings."""
    form = WF.Form()
    form.Text = "QoL Settings"
    form.StartPosition = WF.FormStartPosition.CenterScreen
    form.FormBorderStyle = WF.FormBorderStyle.FixedDialog
    form.MaximizeBox = False
    form.MinimizeBox = False
    form.ShowInTaskbar = False
    form.ClientSize = SD.Size(470, 236)

    heading = WF.Label()
    heading.Text = "Global appearance"
    heading.Location = SD.Point(18, 18)
    heading.Size = SD.Size(420, 24)
    heading.Font = font(11.0, SD.FontStyle.Bold)
    form.Controls.Add(heading)

    description = WF.Label()
    description.Text = "Choose the appearance used by every QoL Tools window."
    description.Location = SD.Point(18, 48)
    description.Size = SD.Size(430, 22)
    form.Controls.Add(description)

    theme_label = WF.Label()
    theme_label.Text = "Theme"
    theme_label.Location = SD.Point(18, 91)
    theme_label.Size = SD.Size(100, 22)
    form.Controls.Add(theme_label)

    theme_combo = WF.ComboBox()
    theme_combo.DropDownStyle = WF.ComboBoxStyle.DropDownList
    theme_combo.Location = SD.Point(122, 87)
    theme_combo.Size = SD.Size(320, 28)
    theme_combo.Items.Add("Follow Revit theme (default)")
    theme_combo.Items.Add("Graphite")
    theme_combo.SelectedIndex = 1 if get_theme() == "graphite" else 0
    form.Controls.Add(theme_combo)

    note = WF.Label()
    note.Text = "Graphite uses a near-black background, matching graphite borders,\n"
    note.Text += "soft green Apply / Run buttons and soft red Cancel / Close buttons."
    note.Location = SD.Point(18, 132)
    note.Size = SD.Size(430, 42)
    form.Controls.Add(note)

    apply_button = WF.Button()
    apply_button.Text = "Apply"
    apply_button.Location = SD.Point(266, 188)
    apply_button.Size = SD.Size(82, 30)
    form.Controls.Add(apply_button)

    cancel_button = WF.Button()
    cancel_button.Text = "Cancel"
    cancel_button.Location = SD.Point(358, 188)
    cancel_button.Size = SD.Size(84, 30)
    form.Controls.Add(cancel_button)

    form.AcceptButton = apply_button
    form.CancelButton = cancel_button
    saved = [False]

    def apply_choice(sender, args):
        try:
            selected = "graphite" if theme_combo.SelectedIndex == 1 else "revit"
            save_theme(selected)
            saved[0] = True
            form.Close()
        except Exception as ex:
            message("The QoL Tools theme could not be saved.\n\n{}".format(ex),
                    "QoL Settings")

    apply_button.Click += apply_choice
    cancel_button.Click += (lambda sender, args: form.Close())

    style_form(form)
    style_button(apply_button, "approve")
    style_button(cancel_button, "refuse")

    form.ShowDialog()
    form.Dispose()

    if saved[0]:
        message("Appearance saved. All QoL Tools windows opened from now on "
                "will use the selected theme.", "QoL Settings")
    return saved[0]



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
