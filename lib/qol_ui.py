# -*- coding: utf-8 -*-
"""Shared Graphite appearance for every QoL Tools window.

Graphite is enforced globally; no Revit/light theme override is available.
Compatible with the pyRevit CPython 3 engine.
"""

import os

import clr
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

import System.Drawing as SD
import System.Drawing.Drawing2D as SDD2
import System.Windows.Forms as WF
import System.Drawing.Text as SDT

try:
    import ctypes
except Exception:
    ctypes = None

FONT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "fonts", "Huninn-Regular.ttf")

APPROVE_TEXTS = ("run", "apply", "apply changes", "create floors", "create floor", "confirm", "save", "update", "continue", "ok", "yes", "set for target views", "queue transfer")
REFUSE_TEXTS = ("cancel", "no", "close", "back", "not now")

# ---------------------------------------------------------------------
# Fixed global Graphite palette
# ---------------------------------------------------------------------
GRAPHITE = {
    # Surfaces
    "bg": (22, 22, 22),
    "footer": (34, 37, 35),  # approved subtle green-charcoal footer
    "panel": (32, 32, 32),
    "panel_alt": (37, 37, 37),
    "field": (42, 42, 42),

    # Text and outlines
    "text": (242, 242, 242),
    "muted": (184, 184, 184),
    "border": (69, 69, 69),
    "border_deep": (42, 46, 54),  # darker divider
    "tab_active_border": (157, 126, 91),  # warm muted bronze, distinct from Apply green

    # Neutral controls
    "button": (51, 51, 51),
    "button_hover": (69, 69, 69),
    "button_pressed": (38, 38, 38),
    "accent": (110, 168, 254),

    # Positive / affirmative controls
    "approve": (43, 70, 61),
    "approve_text": (216, 238, 229),
    "approve_border": (82, 119, 105),
    "approve_hover": (55, 88, 76),
    "approve_pressed": (32, 55, 47),

    # Negative / dismissive controls
    "refuse": (74, 51, 57),
    "refuse_text": (241, 222, 227),
    "refuse_border": (122, 85, 95),
    "refuse_hover": (93, 62, 70),
    "refuse_pressed": (56, 37, 43),

    # Status accents
    "good": (119, 201, 154),
    "bad": (229, 139, 145),
    "warning": (224, 185, 112),
    "info": (132, 176, 224),
}


def get_theme():
    """Return the single supported QoL Tools theme."""
    return "graphite"


def save_theme(name="graphite"):
    """Compatibility shim: Graphite is the only supported appearance."""
    if str(name).strip().lower() != "graphite":
        raise ValueError("Graphite is the only supported QoL Tools appearance.")
    return "graphite"


def _active_palette():
    return GRAPHITE


def is_dark():
    """All QoL Tools windows always use the dark Graphite surface."""
    return True


def color(name):
    palette = _active_palette()
    r, g, b = palette.get(name, palette["text"])
    return SD.Color.FromArgb(int(r), int(g), int(b))


def blend(rgb, amount, base="field"):
    """rgb mixed into a Graphite surface (amount 0..1 of rgb)."""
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


def _round_button(button, radius=8):
    """Clip a WinForms button to a softly rounded rectangle."""
    try:
        width = max(1, int(button.Width))
        height = max(1, int(button.Height))
        radius = max(2, min(int(radius), int(height / 2), int(width / 2)))
        path = SDD2.GraphicsPath()
        diameter = radius * 2
        path.AddArc(0, 0, diameter, diameter, 180, 90)
        path.AddArc(width - diameter - 1, 0, diameter, diameter, 270, 90)
        path.AddArc(width - diameter - 1, height - diameter - 1,
                    diameter, diameter, 0, 90)
        path.AddArc(0, height - diameter - 1, diameter, diameter, 90, 90)
        path.CloseFigure()
        old_region = button.Region
        button.Region = SD.Region(path)
        path.Dispose()
        if old_region is not None:
            old_region.Dispose()
    except Exception:
        pass


_ROUNDED_BUTTONS = set()


def style_button(button, role=None):
    if role is None:
        role = _button_role_from_text(button.Text)
    button.FlatStyle = WF.FlatStyle.Flat
    button.UseVisualStyleBackColor = False
    # No bright/native outline around ordinary buttons. Also clear the
    # WinForms default-button state explicitly; it can draw a thick ring
    # even when FlatAppearance.BorderSize is zero.
    button.FlatAppearance.BorderSize = 0
    try:
        button.NotifyDefault(False)
    except Exception:
        pass
    # Prevent the native dotted focus cue on the primary Apply/Run and
    # custom tab buttons. Leave ordinary and Cancel buttons keyboard-reachable.
    try:
        button.TabStop = role not in ("approve", "tab-active")
    except Exception:
        pass

    if role == "approve":
        button.BackColor = color("approve")
        button.ForeColor = color("approve_text")
        button.FlatAppearance.MouseOverBackColor = color("approve_hover")
        button.FlatAppearance.MouseDownBackColor = color("approve_pressed")
        button.Font = font(button.Font.SizeInPoints, SD.FontStyle.Bold)
    elif role == "refuse":
        button.BackColor = color("refuse")
        button.ForeColor = color("refuse_text")
        button.FlatAppearance.MouseOverBackColor = color("refuse_hover")
        button.FlatAppearance.MouseDownBackColor = color("refuse_pressed")
        button.Font = font(button.Font.SizeInPoints, SD.FontStyle.Bold)
    elif role == "tab-active":
        button.BackColor = color("panel")
        button.ForeColor = color("text")
        button.FlatAppearance.BorderSize = 1
        button.FlatAppearance.BorderColor = color("tab_active_border")
        button.FlatAppearance.MouseOverBackColor = color("panel_alt")
        button.FlatAppearance.MouseDownBackColor = color("panel_alt")
    else:
        button.BackColor = color("button")
        button.ForeColor = color("text")
        button.FlatAppearance.MouseOverBackColor = color("button_hover")
        button.FlatAppearance.MouseDownBackColor = color("button_pressed")

    _round_button(button, 8)
    key = id(button)
    if key not in _ROUNDED_BUTTONS:
        def refresh_rounding(sender, args):
            _round_button(sender, 8)
        button.SizeChanged += refresh_rounding
        _ROUNDED_BUTTONS.add(key)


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


def _set_surface(control, background="panel"):
    """Apply a consistent non-white surface and readable foreground."""
    control.BackColor = color(background)
    control.ForeColor = color("text")


def _style_one(control):
    old = control.Font
    if old is not None and old.FontFamily.Name != "Segoe UI Symbol":
        control.Font = font(old.SizeInPoints, old.Style)

    try:
        muted = control.ForeColor.ToArgb() == SD.Color.DimGray.ToArgb()
    except Exception:
        muted = False

    # Buttons are always handled by the shared semantic colour rules.
    if isinstance(control, WF.Button):
        style_button(control)
        return

    # Tab pages can otherwise keep the native Visual Styles background.
    if isinstance(control, WF.TabPage):
        control.UseVisualStyleBackColor = False
        _set_surface(control, "panel")
        return

    if isinstance(control, WF.TabControl):
        control.BackColor = color("bg")
        control.ForeColor = color("text")
        control.Appearance = WF.TabAppearance.FlatButtons
        try:
            for page in control.TabPages:
                page.UseVisualStyleBackColor = False
                page.BackColor = color("panel")
                page.ForeColor = color("text")
                for child in list(page.Controls):
                    style_tree(child)
        except Exception:
            pass
        return

    if isinstance(control, WF.DataGridView):
        control.BackgroundColor = color("panel")
        control.GridColor = color("border")
        control.EnableHeadersVisualStyles = False
        control.DefaultCellStyle.BackColor = color("field")
        control.DefaultCellStyle.ForeColor = color("text")
        control.DefaultCellStyle.SelectionBackColor = color("accent")
        control.DefaultCellStyle.SelectionForeColor = color("bg")
        control.ColumnHeadersDefaultCellStyle.BackColor = color("panel_alt")
        control.ColumnHeadersDefaultCellStyle.ForeColor = color("text")
        control.RowHeadersDefaultCellStyle.BackColor = color("panel_alt")
        control.RowHeadersDefaultCellStyle.ForeColor = color("text")
        control.AlternatingRowsDefaultCellStyle.BackColor = color("panel")
        _native_theme(control)
        return

    if isinstance(control, (WF.TextBox, WF.RichTextBox, WF.ListView,
                            WF.ListBox, WF.CheckedListBox, WF.TreeView)):
        control.BackColor = color("field")
        control.ForeColor = color("text")
        if isinstance(control, (WF.TextBox, WF.RichTextBox, WF.ListView,
                                WF.TreeView)):
            try:
                control.BorderStyle = WF.BorderStyle.FixedSingle
            except Exception:
                pass
        _native_theme(control)
        return

    if isinstance(control, WF.ComboBox):
        control.FlatStyle = WF.FlatStyle.Flat
        control.BackColor = color("field")
        control.ForeColor = color("text")
        _native_theme(control, "DarkMode_CFD")
        return

    if isinstance(control, (WF.NumericUpDown, WF.DateTimePicker)):
        control.BackColor = color("field")
        control.ForeColor = color("text")
        _native_theme(control, "DarkMode_CFD")
        return

    if isinstance(control, WF.GroupBox):
        _set_surface(control, "panel")
        control.FlatStyle = WF.FlatStyle.Flat
        key = id(control)
        if key not in _GROUPBOX_BORDER_HOOKS:
            control.Paint += _draw_groupbox_border
            _GROUPBOX_BORDER_HOOKS.add(key)
        return

    if isinstance(control, WF.Panel):
        _set_surface(control, "panel")
        try:
            # "None" is a Python keyword, so access the .NET enum member
            # through getattr rather than invalid dotted syntax.
            no_border = getattr(WF.BorderStyle, "None")
            if control.BorderStyle != no_border:
                control.BorderStyle = no_border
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
        _set_surface(control, "panel")
        return

    # Safe fallback for any other WinForms control: never leave its default
    # (usually white) surface in place.
    try:
        control.BackColor = color("bg")
        control.ForeColor = color("muted" if muted else "text")
    except Exception:
        pass


def style_tree(control):
    """Style a control and everything inside it."""
    _style_one(control)
    for child in list(control.Controls):
        style_tree(child)


_FORM_KEY_HANDLERS = {}


def _remove_default_button_outline(form):
    """Keep Enter-to-activate behavior without WinForms' default-button ring."""
    try:
        default_button = form.AcceptButton
    except Exception:
        default_button = None

    if default_button is None:
        return

    try:
        # The default AcceptButton is drawn with a special outer ring by
        # WinForms even when FlatAppearance.BorderSize is zero.
        form.AcceptButton = None
        form.KeyPreview = True

        def handle_enter(sender, args):
            if args.KeyCode != WF.Keys.Enter:
                return

            active = sender.ActiveControl
            # Let an explicitly focused button or a multiline editor handle
            # Enter itself; otherwise invoke the form's intended Apply/Run.
            try:
                if isinstance(active, WF.Button):
                    return
                if isinstance(active, WF.ComboBox) and active.DroppedDown:
                    return
                if (isinstance(active, WF.TextBoxBase)
                        and active.Multiline and active.AcceptsReturn):
                    return
            except Exception:
                pass

            try:
                default_button.NotifyDefault(False)
                if default_button.Enabled and default_button.Visible:
                    args.Handled = True
                    args.SuppressKeyPress = True
                    default_button.PerformClick()
            except Exception:
                pass

        form.KeyDown += handle_enter
        _FORM_KEY_HANDLERS[id(form)] = handle_enter
    except Exception:
        # Never prevent the form from opening if this optional polish fails.
        try:
            form.AcceptButton = default_button
        except Exception:
            pass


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
    _remove_default_button_outline(form)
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
            style_button(item, "tab-active" if active else None)
            if not active:
                item.BackColor = color("panel")
                item.FlatAppearance.BorderSize = 0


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
# pyRevit HTML output styling
# ---------------------------------------------------------------------
_OUTPUT_RENDER_METHODS = frozenset((
    "print_md", "print_html", "print_code", "print_table",
    "print_html_table", "print_image", "print_rst", "print_json",
))


class _LazyStyledOutput(object):
    """Apply report CSS only when the script actually writes output.

    Calling output.add_style() during command initialization starts the
    pyRevit output renderer and can leave an empty second window when the
    command later exits without producing a report. This proxy delays that
    call until the first output operation.
    """

    def __init__(self, output, css):
        self._output = output
        self._css = css
        self._style_applied = False
        self._pending_title = None

    def _ensure_style(self):
        if self._style_applied:
            return

        self._style_applied = True
        try:
            self._output.add_style(self._css)
        except Exception:
            try:
                self._output.inject_to_head("style", self._css)
            except Exception:
                # A styling failure must not stop the actual report.
                pass

        # set_title accesses the underlying output window too. Apply it only
        # after the first real report write, so title-only commands stay silent.
        if self._pending_title is not None:
            args, kwargs = self._pending_title
            self._pending_title = None
            try:
                self._output.set_title(*args, **kwargs)
            except Exception:
                pass

    def __getattr__(self, name):
        member = getattr(self._output, name)
        if name == "set_title" and callable(member):
            def defer_title(*args, **kwargs):
                self._pending_title = (args, kwargs)
                return None
            return defer_title
        if name in _OUTPUT_RENDER_METHODS and callable(member):
            def styled_call(*args, **kwargs):
                self._ensure_style()
                return member(*args, **kwargs)
            return styled_call
        return member


def style_output(output):
    """Return a proxy that styles reports only when content is written.

    Assign the returned value:
        output = qol_ui.style_output(output)
    """
    if output is None:
        return None
    if isinstance(output, _LazyStyledOutput):
        return output

    css = """
    :root {
        color-scheme: dark !important;
        background: #161616 !important;
    }
    html, body {
        background: #161616 !important;
        color: #F2F2F2 !important;
    }
    body, main, #main, #output, .output, .markdown-body,
    .content, .container {
        background-color: #161616 !important;
        color: #F2F2F2 !important;
    }
    h1, h2, h3, h4, h5, h6, p, li, dt, dd, label,
    .markdown-body, .markdown-body p, .markdown-body li {
        color: #F2F2F2 !important;
    }
    a, a:visited {
        color: #84B0E0 !important;
    }
    table {
        background: #202020 !important;
        color: #F2F2F2 !important;
        border-collapse: collapse !important;
        border: 1px solid #454545 !important;
    }
    thead, th {
        background: #252525 !important;
        color: #F2F2F2 !important;
        border: 1px solid #454545 !important;
    }
    tr, td {
        background: #202020 !important;
        color: #F2F2F2 !important;
        border: 1px solid #454545 !important;
    }
    pre, code, blockquote {
        background: #2A2A2A !important;
        color: #F2F2F2 !important;
        border-color: #454545 !important;
    }
    hr {
        border: 0 !important;
        border-top: 1px solid #454545 !important;
    }
    input, select, textarea {
        color: #F2F2F2 !important;
        background: #2A2A2A !important;
        border: 1px solid #454545 !important;
    }
    button, button:focus, button:active {
        color: #F2F2F2 !important;
        background: #2A2A2A !important;
        border: 0 !important;
        border-radius: 8px !important;
        outline: none !important;
    }
    ::selection {
        color: #161616 !important;
        background: #6EA8FE !important;
    }
    """

    return _LazyStyledOutput(output, css)


# ---------------------------------------------------------------------
# Global settings dialog
# ---------------------------------------------------------------------
def show_settings():
    """Show the enforced global Graphite appearance."""
    form = WF.Form()
    form.Text = "QoL Settings"
    form.StartPosition = WF.FormStartPosition.CenterScreen
    form.FormBorderStyle = WF.FormBorderStyle.FixedDialog
    form.MaximizeBox = False
    form.MinimizeBox = False
    form.ShowInTaskbar = False
    form.ClientSize = SD.Size(500, 198)

    heading = WF.Label()
    heading.Text = "Graphite appearance"
    heading.Location = SD.Point(20, 20)
    heading.Size = SD.Size(450, 28)
    heading.Font = font(11.0, SD.FontStyle.Bold)
    form.Controls.Add(heading)

    description = WF.Label()
    description.Text = (
        "Graphite is now the only supported appearance.\n"
        "It is applied automatically to every QoL Tools window."
    )
    description.Location = SD.Point(20, 62)
    description.Size = SD.Size(450, 52)
    form.Controls.Add(description)

    palette = WF.Label()
    palette.Text = (
        "Near-black backgrounds  |  graphite borders  |  "
        "soft green Apply / Run  |  soft red Cancel / Close"
    )
    palette.Location = SD.Point(20, 122)
    palette.Size = SD.Size(450, 28)
    palette.ForeColor = color("muted")
    form.Controls.Add(palette)

    close_button = WF.Button()
    close_button.Text = "Close"
    close_button.Location = SD.Point(390, 154)
    close_button.Size = SD.Size(80, 30)
    close_button.DialogResult = WF.DialogResult.Cancel
    form.Controls.Add(close_button)
    form.CancelButton = close_button

    style_form(form)
    style_button(close_button, "refuse")
    form.ShowDialog()
    form.Dispose()
    return True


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
