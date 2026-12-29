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

APPROVE_TEXTS = ("run", "apply", "apply changes", "create", "create floors", "create floor", "confirm", "save", "update", "continue", "ok", "yes", "set for target views", "queue transfer")
REFUSE_TEXTS = ("cancel", "deny", "no", "close", "back", "not now")

# ---------------------------------------------------------------------
# Fixed global palette (Everforest, from OpenCode's built-in dark theme)
# ---------------------------------------------------------------------
GRAPHITE = {
    # Surfaces
    "bg": (45, 53, 59),
    "footer": (47, 56, 61),  # subtle green-charcoal footer
    "panel": (51, 60, 67),
    "panel_alt": (52, 63, 68),
    "field": (61, 72, 77),
    "selection": (66, 80, 71),  # selected list row (Everforest bg_green)

    # Text and outlines
    "text": (211, 198, 170),
    "muted": (157, 169, 160),
    "border": (71, 82, 88),
    "border_deep": (61, 72, 77),  # darker divider
    "tab_active_border": (167, 192, 128),  # Everforest green outline

    # Neutral controls
    "button": (61, 72, 77),
    "button_hover": (79, 88, 94),
    "button_pressed": (43, 52, 57),
    "accent": (167, 192, 128),  # green selection and information accent

    # Positive / affirmative controls
    "approve": (167, 192, 128),
    "approve_text": (31, 38, 40),
    "approve_border": (207, 224, 173),
    "approve_hover": (183, 206, 146),
    "approve_pressed": (142, 170, 104),

    # Negative / dismissive controls
    "refuse": (230, 126, 128),
    "refuse_text": (31, 38, 40),
    "refuse_border": (244, 166, 167),
    "refuse_hover": (236, 149, 151),
    "refuse_pressed": (201, 106, 108),

    # Status accents
    "good": (167, 192, 128),
    "bad": (230, 126, 128),
    "warning": (219, 188, 127),
    "info": (131, 192, 146),
}


def get_theme():
    """Return the single supported QoL Tools theme."""
    return "graphite"


def save_theme(name="graphite"):
    """Compatibility shim: Graphite is the only supported appearance."""
    if str(name).strip().lower() != "graphite":
        raise ValueError("Graphite is the only supported QoL Tools appearance.")
    return "graphite"


def _key(control):
    """Stable registry key for a .NET control.

    pythonnet can hand out different Python wrapper objects for the same .NET
    control, so id() is not stable between event handlers. hash() follows the
    object's GetHashCode() and agrees for all wrappers of one control.
    """
    return hash(control)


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

def set_graphics_quality(graphics, smooth_text=True):
    """Apply high-quality GDI+ rendering settings to custom controls."""
    try:
        graphics.SmoothingMode = SDD2.SmoothingMode.AntiAlias
        graphics.PixelOffsetMode = SDD2.PixelOffsetMode.HighQuality
        graphics.CompositingQuality = SDD2.CompositingQuality.HighQuality
        if smooth_text:
            graphics.TextRenderingHint = SDT.TextRenderingHint.ClearTypeGridFit
    except Exception:
        pass


# ---------------------------------------------------------------------
# DPI awareness and runtime scaling
# ---------------------------------------------------------------------
_BASE_DPI = 96.0


def dpi_scale(control=None):
    """Return the current window/system DPI scale relative to 96 DPI."""
    dpi = None
    if control is not None:
        try:
            if control.IsHandleCreated:
                dpi = int(control.DeviceDpi)
        except Exception:
            dpi = None
        if not dpi and ctypes is not None and hasattr(ctypes, "windll"):
            try:
                if control.IsHandleCreated:
                    dpi = int(ctypes.windll.user32.GetDpiForWindow(
                        ctypes.c_void_p(control.Handle.ToInt64())))
            except Exception:
                dpi = None
    if not dpi and ctypes is not None and hasattr(ctypes, "windll"):
        try:
            dpi = int(ctypes.windll.user32.GetDpiForSystem())
        except Exception:
            dpi = None
    if not dpi or dpi <= 0:
        dpi = int(_BASE_DPI)
    dpi = max(72, min(384, dpi))
    return float(dpi) / _BASE_DPI


def dpi_value(control, value):
    """Convert a 96-DPI design measurement to the control's current DPI."""
    scaled = int(round(float(value) * dpi_scale(control)))
    if value > 0:
        return max(1, scaled)
    if value < 0:
        return min(-1, scaled)
    return 0


def px(control, value):
    """Measurement in 96-DPI design pixels, valid at any moment.

    While a form is still being built, WinForms has not scaled it yet and will
    scale every control itself when it is shown, so the value is returned as is.
    Once the form's window exists the scaling has already happened, so controls
    created or moved at runtime (rebuilt lists, resize handlers) must be scaled
    here or they end up too small next to the rest of the window.
    """
    try:
        form = control.FindForm()
        if form is None or not form.IsHandleCreated:
            return value
    except Exception:
        return value
    return dpi_value(control, value)


def fit_to_screen(form):
    """Keep a form inside the working area of the monitor it is on.

    A 900x680 design becomes 1800x1360 at 200%, which is larger than most
    laptop screens, so the size (and minimum size) is capped to what fits.
    """
    try:
        area = WF.Screen.FromControl(form).WorkingArea
        width = min(int(form.Width), int(area.Width))
        height = min(int(form.Height), int(area.Height))
        minimum = form.MinimumSize
        form.MinimumSize = SD.Size(min(int(minimum.Width), width),
                                   min(int(minimum.Height), height))
        if width != int(form.Width) or height != int(form.Height):
            form.Size = SD.Size(width, height)
            try:
                # a window that cannot be resized must still reach every control
                if form.FormBorderStyle in (WF.FormBorderStyle.FixedDialog,
                                            WF.FormBorderStyle.FixedSingle,
                                            WF.FormBorderStyle.Fixed3D):
                    form.AutoScroll = True
            except Exception:
                pass
        left = max(int(area.Left), min(int(form.Left), int(area.Right) - int(form.Width)))
        top = max(int(area.Top), min(int(form.Top), int(area.Bottom) - int(form.Height)))
        if left != int(form.Left) or top != int(form.Top):
            form.Location = SD.Point(left, top)
    except Exception:
        pass


def dpi_description(control=None):
    """Readable DPI value for diagnostics and the UI Gallery."""
    scale = dpi_scale(control)
    return "{} DPI ({}%)".format(
        int(round(_BASE_DPI * scale)), int(round(scale * 100.0)))


_DPI_FORM_HOOKS = {}


def _forget_form(form):
    """Drop every id-keyed registry entry that would keep a closed form alive.

    Module-level dicts hold Python handlers and child controls; without this
    cleanup each dialog opened in a Revit session stays in memory forever.
    """
    try:
        stack = [form]
        while stack:
            control = stack.pop()
            key = _key(control)
            for registry in (_BUTTON_RADIUS, _BUTTON_STATE, _BUTTON_ROLE,
                             _LIST_CHILDREN):
                try:
                    registry.pop(key, None)
                except Exception:
                    pass
            for registry in (_SMOOTH_BUTTONS, _LIST_CONTROL_HOOKED,
                             _LIST_PARENT_HOOKED, _CONTROL_DRAW_HOOKS,
                             _PANEL_BORDER_HOOKS, _GROUPBOX_BORDER_HOOKS):
                try:
                    registry.discard(key)
                except Exception:
                    pass
            try:
                stack.extend(list(control.Controls))
            except Exception:
                pass
        _FORM_KEY_HANDLERS.pop(_key(form), None)
        _DPI_FORM_HOOKS.pop(_key(form), None)
    except Exception:
        pass


def _refresh_dpi_styles(form):
    """Refresh pixel-based styling after WinForms scales the form."""
    def refresh_control(control):
        if isinstance(control, WF.Button):
            # Keep explicit roles (approve/refuse/tab-*) across DPI changes.
            style_button(control, _BUTTON_ROLE.get(_key(control)))
        elif isinstance(control, (WF.CheckBox, WF.RadioButton)):
            try:
                control.FlatAppearance.BorderSize = dpi_value(control, 2)
            except Exception:
                pass
        try:
            for child in list(control.Controls):
                refresh_control(child)
        except Exception:
            pass
        try:
            control.Invalidate()
        except Exception:
            pass

    for child in list(form.Controls):
        refresh_control(child)


def _attach_dpi_form_hooks(form):
    key = _key(form)
    if key in _DPI_FORM_HOOKS:
        return

    def on_shown(sender, args):
        _refresh_dpi_styles(sender)
        fit_to_screen(sender)

    def on_dpi_changed(sender, args):
        # WinForms handles AutoScaleMode.Dpi. Refresh only custom pixel metrics.
        _refresh_dpi_styles(sender)
        fit_to_screen(sender)

    def on_closed(sender, args):
        _forget_form(sender)

    form.Shown += on_shown
    form.FormClosed += on_closed
    try:
        form.DpiChanged += on_dpi_changed
    except Exception:
        pass
    try:
        form.Disposed += on_closed
    except Exception:
        pass

    # Keep Python delegates alive for the lifetime of the form.
    _DPI_FORM_HOOKS[key] = (on_shown, on_dpi_changed)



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
        for candidate in ("Segoe UI", family, "Huninn"):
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


def _rounded_path(x, y, width, height, radius):
    """Closed rounded-rectangle path (float geometry, used for smooth edges)."""
    x, y, width, height = float(x), float(y), float(width), float(height)
    diameter = max(1.0, min(float(radius) * 2.0, width, height))
    path = SDD2.GraphicsPath()
    path.AddArc(x, y, diameter, diameter, 180.0, 90.0)
    path.AddArc(x + width - diameter, y, diameter, diameter, 270.0, 90.0)
    path.AddArc(x + width - diameter, y + height - diameter,
                diameter, diameter, 0.0, 90.0)
    path.AddArc(x, y + height - diameter, diameter, diameter, 90.0, 90.0)
    path.CloseFigure()
    return path


# Buttons used to be clipped with Control.Region, which Windows cuts with hard,
# un-antialiased pixel edges (the "pixelated" look). They are now painted by us
# with anti-aliasing instead. Colours still come from FlatAppearance, so every
# role colour set in style_button is unchanged.
_BUTTON_RADIUS = {}
_BUTTON_STATE = {}
_BUTTON_ROLE = {}
_SMOOTH_BUTTONS = set()


def _backdrop_color(control):
    """Colour actually visible behind a control's corners.

    A button's Parent is often the form while a footer/panel sibling sits
    behind it in z-order, so the parent's BackColor would leave dark corners.
    The nearest opaque sibling behind the button that fully contains it wins.
    """
    parent = control.Parent
    if parent is None:
        return color("bg")
    try:
        bounds = control.Bounds
        controls = parent.Controls
        for index in range(int(controls.GetChildIndex(control)) + 1, int(controls.Count)):
            other = controls[index]
            if (other.Visible and other.BackColor.A == 255
                    and other.Bounds.Contains(bounds)):
                return other.BackColor
    except Exception:
        pass
    return parent.BackColor


def _paint_smooth_button(sender, event):
    graphics = event.Graphics
    width = int(sender.ClientSize.Width)
    height = int(sender.ClientSize.Height)
    if width < 3 or height < 3:
        return
    try:
        parent_back = _backdrop_color(sender)
    except Exception:
        parent_back = color("bg")
    graphics.Clear(parent_back)               # square corners vanish into what is behind
    set_graphics_quality(graphics, False)

    flat = sender.FlatAppearance
    state = _BUTTON_STATE.get(_key(sender), {})
    if not sender.Enabled:
        fill, edge, text_color = color("panel_alt"), color("border_deep"), color("muted")
    else:
        text_color = sender.ForeColor
        edge = flat.BorderColor
        if state.get("down"):
            fill = flat.MouseDownBackColor
        elif state.get("hover"):
            fill = flat.MouseOverBackColor
        else:
            fill = sender.BackColor
        # Apply / Cancel style buttons: the edge follows the button colour
        # instead of a contrasting outline.
        if _BUTTON_ROLE.get(_key(sender)) in ("approve", "refuse"):
            edge = fill

    border = int(flat.BorderSize)
    half = border / 2.0
    shape_w = width - border - 1
    shape_h = height - border - 1
    radius = min(float(dpi_value(sender, _BUTTON_RADIUS.get(_key(sender), 12))),
                 shape_w / 2.0, shape_h / 2.0)
    path = _rounded_path(half, half, shape_w, shape_h, max(1.0, radius))
    brush = SD.SolidBrush(fill)
    try:
        graphics.FillPath(brush, path)
        if border > 0:
            pen = SD.Pen(edge, float(border))
            try:
                graphics.DrawPath(pen, path)
            finally:
                pen.Dispose()
    finally:
        brush.Dispose()
        path.Dispose()

    caption = str(sender.Text).strip()
    if caption in ("+", "-", u"\u2212"):
        # Tiny +/- buttons: draw the symbol as anti-aliased lines. Text drawing
        # pads and ellipsises ("-...") in a 24 px button and is not smoothed.
        cx, cy = width / 2.0, height / 2.0
        arm = max(2.5, min(width, height) * 0.22)
        pen = SD.Pen(text_color, float(max(1.6, dpi_value(sender, 2))))
        try:
            pen.StartCap = SDD2.LineCap.Round
            pen.EndCap = SDD2.LineCap.Round
            graphics.DrawLine(pen, cx - arm, cy, cx + arm, cy)
            if caption == "+":
                graphics.DrawLine(pen, cx, cy - arm, cx, cy + arm)
        finally:
            pen.Dispose()
        return

    pad = dpi_value(sender, 6)
    WF.TextRenderer.DrawText(
        graphics, str(sender.Text), sender.Font,
        SD.Rectangle(pad, 0, max(1, width - pad * 2), height),
        text_color, fill,
        WF.TextFormatFlags.HorizontalCenter | WF.TextFormatFlags.VerticalCenter
        | WF.TextFormatFlags.SingleLine | WF.TextFormatFlags.EndEllipsis
        | WF.TextFormatFlags.HidePrefix | WF.TextFormatFlags.NoPadding)


def _install_smooth_button(button, radius):
    """Replace region clipping with anti-aliased painting (idempotent)."""
    _BUTTON_RADIUS[_key(button)] = radius
    try:
        if button.Region is not None:         # left over from an older style
            old_region = button.Region
            button.Region = None
            old_region.Dispose()
    except Exception:
        pass

    key = _key(button)
    if key not in _SMOOTH_BUTTONS:
        _SMOOTH_BUTTONS.add(key)

        def set_state(**flags):
            def handler(sender, args):
                _BUTTON_STATE.setdefault(_key(sender), {}).update(flags)
                sender.Invalidate()
            return handler

        def invalidate(sender, args):
            sender.Invalidate()

        button.Paint += _paint_smooth_button
        button.MouseEnter += set_state(hover=True)
        button.MouseLeave += set_state(hover=False, down=False)
        button.MouseDown += set_state(down=True)
        button.MouseUp += set_state(down=False)
        button.EnabledChanged += invalidate
        button.TextChanged += invalidate
        button.SizeChanged += invalidate
        try:
            # paint the base button and our shape in one buffer: no flicker
            import System.Reflection as SR
            prop = button.GetType().GetProperty(
                "DoubleBuffered", SR.BindingFlags.Instance | SR.BindingFlags.NonPublic)
            prop.SetValue(button, True, None)
        except Exception:
            pass
    button.Invalidate()


def style_button(button, role=None):
    if role is None:
        role = _button_role_from_text(button.Text)

    button.FlatStyle = WF.FlatStyle.Flat
    button.UseVisualStyleBackColor = False
    button.FlatAppearance.BorderSize = dpi_value(button, 2)
    button.FlatAppearance.BorderColor = color("border")
    try:
        button.NotifyDefault(False)
    except Exception:
        pass

    # Keep every button in the Tab order so keyboard users can reach primary
    # actions. The native flat-button focus cue is the visible focus indicator.
    try:
        button.TabStop = True
    except Exception:
        pass

    if role == "approve":
        button.BackColor = color("approve")
        button.ForeColor = color("approve_text")
        button.FlatAppearance.BorderSize = dpi_value(button, 2)
        button.FlatAppearance.BorderColor = color("approve_border")
        button.FlatAppearance.MouseOverBackColor = color("approve_hover")
        button.FlatAppearance.MouseDownBackColor = color("approve_pressed")
        button.Font = font(button.Font.SizeInPoints, SD.FontStyle.Bold)
        radius = 18
    elif role == "refuse":
        button.BackColor = color("refuse")
        button.ForeColor = color("refuse_text")
        button.FlatAppearance.BorderSize = dpi_value(button, 2)
        button.FlatAppearance.BorderColor = color("refuse_border")
        button.FlatAppearance.MouseOverBackColor = color("refuse_hover")
        button.FlatAppearance.MouseDownBackColor = color("refuse_pressed")
        button.Font = font(button.Font.SizeInPoints, SD.FontStyle.Bold)
        radius = 18
    elif role == "tab-active":
        button.BackColor = color("panel")
        button.ForeColor = color("text")
        button.FlatAppearance.BorderSize = dpi_value(button, 2)
        button.FlatAppearance.BorderColor = color("tab_active_border")
        button.FlatAppearance.MouseOverBackColor = color("panel_alt")
        button.FlatAppearance.MouseDownBackColor = color("panel_alt")
        radius = 16
    elif role == "tab":
        button.BackColor = color("panel")
        button.ForeColor = color("text")
        button.FlatAppearance.BorderSize = dpi_value(button, 2)
        button.FlatAppearance.BorderColor = color("border")
        button.FlatAppearance.MouseOverBackColor = color("panel_alt")
        button.FlatAppearance.MouseDownBackColor = color("panel_alt")
        radius = 16
    else:
        button.BackColor = color("button")
        button.ForeColor = color("text")
        button.FlatAppearance.BorderColor = color("border")
        button.FlatAppearance.MouseOverBackColor = color("button_hover")
        button.FlatAppearance.MouseDownBackColor = color("button_pressed")
        radius = 12

    _BUTTON_ROLE[_key(button)] = role
    _install_smooth_button(button, radius)



# ---------------------------------------------------------------------
# Softly rounded lists
# ---------------------------------------------------------------------
LIST_RADIUS = 6                 # design pixels: "a little"
_LIST_CHILDREN = {}             # _key(parent) -> lists drawn with a rounded frame
_LIST_CONTROL_HOOKED = set()    # list controls that have resize/move handlers
_LIST_PARENT_HOOKED = set()     # parents that paint their children's rounded rings


def _round_list_region(control):
    """Clip a list to a rounded rectangle (the frame ring hides the jagged edge)."""
    try:
        width, height = int(control.Width), int(control.Height)
        if width < 4 or height < 4:
            return
        radius = min(dpi_value(control, LIST_RADIUS), height // 2, width // 2)
        path = _rounded_path(0, 0, width, height, radius)
        old_region = control.Region
        control.Region = SD.Region(path)
        path.Dispose()
        if old_region is not None:
            old_region.Dispose()
    except Exception:
        pass


def _paint_list_rings(parent, event):
    """Anti-aliased rounded border around each list, painted on its parent.

    The ring is centred on the clipped edge: the inner half is hidden behind
    the list, the outer half is smooth, and together they cover the stair-step
    edge that a clipping region always leaves.
    """
    graphics = event.Graphics
    set_graphics_quality(graphics, False)
    pen = SD.Pen(color("border"), float(max(2, dpi_value(parent, 2))))
    try:
        for control in list(_LIST_CHILDREN.get(_key(parent), [])):
            try:
                if control.Parent is not parent or not control.Visible:
                    continue
                bounds = control.Bounds
                radius = min(dpi_value(parent, LIST_RADIUS),
                             int(bounds.Height) // 2, int(bounds.Width) // 2)
                path = _rounded_path(bounds.X, bounds.Y, bounds.Width, bounds.Height, radius)
                try:
                    graphics.DrawPath(pen, path)
                finally:
                    path.Dispose()
            except Exception:
                pass
    finally:
        pen.Dispose()


def _register_list(control):
    """Give a list rounded corners and a smooth frame (idempotent)."""
    key = _key(control)
    try:
        control.BorderStyle = getattr(WF.BorderStyle, "None")   # the ring is the border
    except Exception:
        pass
    _round_list_region(control)

    def attach_parent():
        parent = control.Parent
        if parent is None:
            return
        members = _LIST_CHILDREN.setdefault(_key(parent), [])
        if control not in members:
            members.append(control)
        if _key(parent) not in _LIST_PARENT_HOOKED:
            _LIST_PARENT_HOOKED.add(_key(parent))
            parent.Paint += _paint_list_rings
        parent.Invalidate()

    if key not in _LIST_CONTROL_HOOKED:
        _LIST_CONTROL_HOOKED.add(key)

        def on_resize(sender, args):
            _round_list_region(sender)
            if sender.Parent is not None:
                sender.Parent.Invalidate()

        def on_move(sender, args):
            if sender.Parent is not None:
                sender.Parent.Invalidate()

        def on_parent(sender, args):
            attach_parent()

        control.SizeChanged += on_resize
        control.LocationChanged += on_move
        control.VisibleChanged += on_move
        control.ParentChanged += on_parent
    attach_parent()


_CONTROL_DRAW_HOOKS = set()


def _fill_rect(graphics, rgb, rect):
    """Fill a rectangle with a disposable brush (no GDI handle churn)."""
    brush = SD.SolidBrush(rgb)
    try:
        graphics.FillRectangle(brush, rect)
    finally:
        brush.Dispose()


def _draw_combo_item(sender, event):
    if event.Index < 0:
        return
    selected = (int(event.State) & int(WF.DrawItemState.Selected)) != 0
    background = color("accent") if selected else color("field")
    foreground = color("bg") if selected else color("text")
    _fill_rect(event.Graphics, background, event.Bounds)
    flags = (WF.TextFormatFlags.Left | WF.TextFormatFlags.VerticalCenter
             | WF.TextFormatFlags.EndEllipsis)
    WF.TextRenderer.DrawText(event.Graphics, str(sender.Items[event.Index]),
                             sender.Font, event.Bounds, foreground, flags)


def _draw_listbox_item(sender, event):
    if event.Index < 0:
        return
    selected = (int(event.State) & int(WF.DrawItemState.Selected)) != 0
    _fill_rect(event.Graphics,
               color("selection") if selected else color("field"),
               event.Bounds)
    if selected:
        _fill_rect(event.Graphics, color("accent"),
                   SD.Rectangle(event.Bounds.X, event.Bounds.Y,
                                dpi_value(sender, 3), event.Bounds.Height))
    flags = (WF.TextFormatFlags.Left | WF.TextFormatFlags.VerticalCenter
             | WF.TextFormatFlags.EndEllipsis)
    WF.TextRenderer.DrawText(
        event.Graphics, str(sender.Items[event.Index]), sender.Font,
        SD.Rectangle(event.Bounds.X + dpi_value(sender, 8), event.Bounds.Y,
                     max(1, event.Bounds.Width - dpi_value(sender, 10)), event.Bounds.Height),
        color("text"), flags)


def _draw_checked_listbox_item(sender, event):
    set_graphics_quality(event.Graphics, False)
    if event.Index < 0:
        return
    selected = (int(event.State) & int(WF.DrawItemState.Selected)) != 0
    _fill_rect(event.Graphics,
               color("selection") if selected else color("field"),
               event.Bounds)

    box_size = dpi_value(sender, 16)
    box_rect = SD.Rectangle(
        event.Bounds.X + dpi_value(sender, 5),
        event.Bounds.Y + max(dpi_value(sender, 2), (event.Bounds.Height - box_size) // 2),
        box_size, box_size)
    checked = sender.GetItemChecked(event.Index)
    _fill_rect(event.Graphics, color("accent") if checked else color("field"), box_rect)
    box_pen = SD.Pen(color("accent") if checked else color("muted"),
                     float(dpi_value(sender, 1.75)))
    try:
        event.Graphics.DrawRectangle(box_pen, box_rect)
    finally:
        box_pen.Dispose()
    if checked:
        check_pen = SD.Pen(color("bg"), float(dpi_value(sender, 2.5)))
        try:
            event.Graphics.DrawLine(check_pen, box_rect.X + dpi_value(sender, 3),
                                    box_rect.Y + dpi_value(sender, 7),
                                    box_rect.X + dpi_value(sender, 6),
                                    box_rect.Y + dpi_value(sender, 10))
            event.Graphics.DrawLine(check_pen, box_rect.X + dpi_value(sender, 6),
                                    box_rect.Y + dpi_value(sender, 10),
                                    box_rect.X + dpi_value(sender, 12),
                                    box_rect.Y + dpi_value(sender, 3))
        finally:
            check_pen.Dispose()

    flags = (WF.TextFormatFlags.Left | WF.TextFormatFlags.VerticalCenter
             | WF.TextFormatFlags.EndEllipsis)
    WF.TextRenderer.DrawText(
        event.Graphics, str(sender.Items[event.Index]), sender.Font,
        SD.Rectangle(event.Bounds.X + dpi_value(sender, 26), event.Bounds.Y,
                     max(1, event.Bounds.Width - dpi_value(sender, 28)), event.Bounds.Height),
        color("text"), flags)


def _draw_tree_node(sender, event):
    node = event.Node
    if node is None:
        return
    selected = bool(node.IsSelected)
    bounds = event.Bounds
    if selected:
        _fill_rect(event.Graphics, color("selection"), bounds)
        _fill_rect(event.Graphics, color("accent"),
                   SD.Rectangle(bounds.X, bounds.Y, dpi_value(sender, 3), bounds.Height))
    WF.TextRenderer.DrawText(
        event.Graphics, str(node.Text), sender.Font, bounds,
        color("text"),
        WF.TextFormatFlags.Left | WF.TextFormatFlags.VerticalCenter
        | WF.TextFormatFlags.EndEllipsis)


_PANEL_BORDER_HOOKS = set()
_GROUPBOX_BORDER_HOOKS = set()


def _draw_groupbox_border(sender, event):
    graphics = event.Graphics
    set_graphics_quality(graphics, False)
    stroke = float(max(1, dpi_value(sender, 2)))
    pen = SD.Pen(color("border"), stroke)
    try:
        width = int(sender.ClientSize.Width)
        height = int(sender.ClientSize.Height)
        native_top = max(dpi_value(sender, 4), int(sender.Font.Height) // 2)   # where the native frame sits
        top = int(sender.Font.Height) + dpi_value(sender, 1)    # our frame: right below the caption
        if width < 8 or height < top + 8:
            return
        try:
            measured = WF.TextRenderer.MeasureText(str(sender.Text), sender.Font)
            title_width = int(measured.Width) + dpi_value(sender, 10)
        except Exception:
            title_width = 80
        title_start = dpi_value(sender, 8)
        title_end = min(width - dpi_value(sender, 8), title_start + title_width)
        half = stroke / 2.0
        radius = min(dpi_value(sender, LIST_RADIUS), (height - top) // 2, width // 2)
        path = _rounded_path(half, top + half, width - stroke - 1,
                             height - top - stroke - 1, max(1, radius))
        try:
            # leave a gap in the top edge for the caption
            graphics.ExcludeClip(SD.Rectangle(
                max(0, title_start - 4), 0,
                max(1, title_end - title_start + 4), native_top * 2 + 1))
            # WinForms already drew its own square flat frame under this one;
            # wipe it with the surface colour so only the rounded outline stays.
            band = max(3, dpi_value(sender, 3))
            eraser = SD.SolidBrush(sender.BackColor)
            try:
                graphics.FillRectangle(eraser, 0, max(0, native_top - band), width, band * 2)
                graphics.FillRectangle(eraser, 0, native_top, band, height - native_top)
                graphics.FillRectangle(eraser, width - band, native_top, band, height - native_top)
                graphics.FillRectangle(eraser, 0, height - band, width, band)
            finally:
                eraser.Dispose()
            graphics.ResetClip()
            graphics.DrawPath(pen, path)
        finally:
            path.Dispose()
    finally:
        pen.Dispose()


def _draw_panel_border(sender, event):
    set_graphics_quality(event.Graphics, False)
    pen = SD.Pen(color("border"), float(dpi_value(sender, 2)))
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
        _register_list(control)
        return

    if isinstance(control, (WF.TextBox, WF.RichTextBox, WF.ListView)):
        control.BackColor = color("field")
        control.ForeColor = color("text")
        if isinstance(control, (WF.TextBox, WF.RichTextBox, WF.ListView)):
            try:
                control.BorderStyle = WF.BorderStyle.FixedSingle
            except Exception:
                pass
        _native_theme(control)
        if isinstance(control, WF.ListView):
            _register_list(control)
        return

    if isinstance(control, WF.CheckedListBox):
        control.BackColor = color("field")
        control.ForeColor = color("text")
        try:
            control.DrawMode = WF.DrawMode.OwnerDrawFixed
            key = _key(control)
            if key not in _CONTROL_DRAW_HOOKS:
                control.DrawItem += _draw_checked_listbox_item
                _CONTROL_DRAW_HOOKS.add(key)
        except Exception:
            pass
        _native_theme(control)
        _register_list(control)
        return

    if isinstance(control, WF.ListBox):
        control.BackColor = color("field")
        control.ForeColor = color("text")
        try:
            control.DrawMode = WF.DrawMode.OwnerDrawFixed
            key = _key(control)
            if key not in _CONTROL_DRAW_HOOKS:
                control.DrawItem += _draw_listbox_item
                _CONTROL_DRAW_HOOKS.add(key)
        except Exception:
            pass
        _native_theme(control)
        _register_list(control)
        return

    if isinstance(control, WF.TreeView):
        control.BackColor = color("field")
        control.ForeColor = color("text")
        try:
            control.DrawMode = WF.TreeViewDrawMode.OwnerDrawText
            key = _key(control)
            if key not in _CONTROL_DRAW_HOOKS:
                control.DrawNode += _draw_tree_node
                _CONTROL_DRAW_HOOKS.add(key)
        except Exception:
            pass
        _native_theme(control)
        _register_list(control)
        return

    if isinstance(control, WF.ComboBox):
        control.FlatStyle = WF.FlatStyle.Flat
        control.BackColor = color("field")
        control.ForeColor = color("text")
        try:
            control.DrawMode = WF.DrawMode.OwnerDrawFixed
            key = _key(control)
            if key not in _CONTROL_DRAW_HOOKS:
                control.DrawItem += _draw_combo_item
                _CONTROL_DRAW_HOOKS.add(key)
        except Exception:
            pass
        _native_theme(control, "DarkMode_CFD")
        return

    if isinstance(control, (WF.NumericUpDown, WF.DateTimePicker)):
        control.BackColor = color("field")
        control.ForeColor = color("text")
        _native_theme(control, "DarkMode_CFD")
        return

    if isinstance(control, WF.GroupBox):
        _set_surface(control, "panel")
        try:
            if control.Parent is not None and control.Parent.BackColor.A == 255:
                control.BackColor = control.Parent.BackColor
        except Exception:
            pass
        control.FlatStyle = WF.FlatStyle.Flat
        key = _key(control)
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
                # bordered panels (and scrolling ones, which act as lists)
                # get the same smooth rounded frame as the lists
                _register_list(control)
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
        try:
            control.FlatStyle = WF.FlatStyle.Flat
            control.UseVisualStyleBackColor = False
            control.FlatAppearance.BorderSize = dpi_value(control, 2)
            control.FlatAppearance.BorderColor = color("muted")
            control.FlatAppearance.CheckedBackColor = color("accent")
            control.FlatAppearance.MouseOverBackColor = blend((167, 192, 128), 0.18, "panel")
            control.FlatAppearance.MouseDownBackColor = blend((167, 192, 128), 0.30, "panel")
        except Exception:
            pass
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
        _FORM_KEY_HANDLERS[_key(form)] = handle_enter
    except Exception:
        # Never prevent the form from opening if this optional polish fails.
        try:
            form.AcceptButton = default_button
        except Exception:
            pass


def style_form(form):
    """Apply Graphite styling and DPI-aware automatic scaling to a form."""
    form.SuspendLayout()
    try:
        try:
            # All scripted dialogs are laid out in 96-DPI design pixels.
            # Revit owns process DPI awareness; never change it from an add-in.
            form.AutoScaleDimensions = SD.SizeF(96.0, 96.0)
            form.AutoScaleMode = WF.AutoScaleMode.Dpi
        except Exception:
            try:
                form.AutoScaleMode = getattr(WF.AutoScaleMode, "None")
            except Exception:
                pass
        form.BackColor = color("bg")
        form.ForeColor = color("text")
        form.Font = font(9.0)
        for child in list(form.Controls):
            style_tree(child)
        _remove_default_button_outline(form)
    finally:
        form.ResumeLayout(True)
    _attach_dpi_form_hooks(form)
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
            style_button(item, "tab-active" if active else "tab")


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
        style_button(item, "tab")
        item.Font = font(9.0)
        form.Controls.Add(item)
        buttons.append(item)
        left += 336
    tabs.Top = tabs.Top + 34
    tabs.Height = tabs.Height - 34
    tabs.SelectedIndexChanged += refresh
    refresh()

    # the native frame (and the 1 px header edge) stays white in dark mode:
    # clip the control to the tab page area so none of it is visible
    def clip(sender=None, args=None):
        try:
            rect = SD.Rectangle(4, 6, tabs.Width - 8, tabs.Height - 10)
            if tabs.IsHandleCreated:
                page = tabs.DisplayRectangle
                if page.Width > 8 and page.Height > 8:
                    top = max(int(page.Y), 6)
                    rect = SD.Rectangle(max(int(page.X), 4), top,
                                        int(page.Width) - (max(int(page.X), 4) - int(page.X)),
                                        int(page.Height) - (top - int(page.Y)))
            old_region = tabs.Region
            tabs.Region = SD.Region(rect)
            if old_region is not None:
                old_region.Dispose()
        except Exception:
            pass

    tabs.SizeChanged += clip
    tabs.HandleCreated += clip
    tabs.VisibleChanged += clip
    try:
        form.Shown += clip
    except Exception:
        pass
    clip()


# ---------------------------------------------------------------------
# Message boxes
# ---------------------------------------------------------------------
def _dialog(text, title, buttons, icon_symbol=None):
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

    if icon_symbol:
        badge = WF.Panel()
        badge.Location = SD.Point(4, 4)
        badge.Size = SD.Size(36, 36)
        badge.BackColor = color("panel")

        def draw_dialog_badge(sender, event):
            event.Graphics.SmoothingMode = SDD2.SmoothingMode.AntiAlias
            badge_rect = SD.Rectangle(dpi_value(sender, 1), dpi_value(sender, 1),
                                      dpi_value(sender, 32), dpi_value(sender, 32))
            fill = SD.SolidBrush(color("accent"))
            try:
                event.Graphics.FillEllipse(fill, badge_rect)
            finally:
                fill.Dispose()
            WF.TextRenderer.DrawText(
                event.Graphics, icon_symbol, font(17.0, SD.FontStyle.Bold),
                badge_rect, SD.Color.White,
                WF.TextFormatFlags.HorizontalCenter | WF.TextFormatFlags.VerticalCenter)

        badge.Paint += draw_dialog_badge
        body.Controls.Add(badge)
        message.Location = SD.Point(48, 4)
        message.MaximumSize = SD.Size(392, 0)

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


def _wpf_dialog(text, title, buttons, icon_symbol):
    """Build the WPF Fluent dialog, or return None to use WinForms instead."""
    try:
        import qol_wpf
        if not qol_wpf.available():
            return None
        return qol_wpf.build(text, title, buttons, icon_symbol, GRAPHITE)
    except Exception as error:
        print("QoL Tools: WPF dialog unavailable ({})".format(error))
        return None


def message(text, title="QoL Tools"):
    built = _wpf_dialog(text, title, [("OK", True, "approve")], "i")
    if built:
        built[0].ShowDialog()
        return
    _dialog(text, title, [("OK", WF.DialogResult.OK)], icon_symbol="i")


def confirm(text, title="QoL Tools"):
    """True when the user answers Yes."""
    built = _wpf_dialog(text, title, [("No", False, "refuse"),
                                      ("Yes", True, "approve")], "?")
    if built:
        window, answer = built
        window.ShowDialog()
        return answer["value"] is True
    return _dialog(text, title, [("No", WF.DialogResult.No),
                                 ("Yes", WF.DialogResult.Yes)], icon_symbol="?") == WF.DialogResult.Yes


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

    # Colours come from GRAPHITE (@name@ placeholders) so the palette has one home.
    template = """
    :root {
        color-scheme: dark !important;
        background: @bg@ !important;
    }
    html, body {
        background: @bg@ !important;
        color: @text@ !important;
    }
    body, main, #main, #output, .output, .markdown-body,
    .content, .container {
        background-color: @bg@ !important;
        color: @text@ !important;
    }
    h1, h2, h3, h4, h5, h6, p, li, dt, dd, label,
    .markdown-body, .markdown-body p, .markdown-body li {
        color: @text@ !important;
    }
    a, a:visited {
        color: @accent@ !important;
    }
    table {
        background: @panel@ !important;
        color: @text@ !important;
        border-collapse: collapse !important;
        border: 1px solid @border@ !important;
    }
    thead, th {
        background: @panel_alt@ !important;
        color: @text@ !important;
        border: 1px solid @border@ !important;
    }
    tr, td {
        background: @panel@ !important;
        color: @text@ !important;
        border: 1px solid @border@ !important;
    }
    pre, code, blockquote {
        background: @field@ !important;
        color: @text@ !important;
        border-color: @border@ !important;
    }
    hr {
        border: 0 !important;
        border-top: 1px solid @border@ !important;
    }
    input, select, textarea {
        color: @text@ !important;
        background: @field@ !important;
        border: 1px solid @border@ !important;
    }
    button, button:focus, button:active {
        color: @text@ !important;
        background: @field@ !important;
        border: 0 !important;
        border-radius: 18px !important;
        outline: none !important;
    }
    ::selection {
        color: @approve_text@ !important;
        background: @accent@ !important;
    }
    """
    for name, rgb in GRAPHITE.items():
        template = template.replace("@" + name + "@", "#%02X%02X%02X" % rgb)
    css = template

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
        "Everforest surfaces  |  green selection / info  |  "
        "soft green Apply  |  soft red Deny"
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
        set_graphics_quality(g, False)
        g.Clear(color("bg"))
        inset = dpi_value(sender, 8)
        usable = max(1, int(sender.ClientSize.Width) - inset * 2)
        knob = inset + int(usable * self._fraction())
        track_y = dpi_value(sender, 10)
        track_h = dpi_value(sender, 4)
        fill_rgb = color("accent" if self.enabled else "border")
        track = SD.SolidBrush(color("border"))
        fill = SD.SolidBrush(fill_rgb)
        try:
            g.FillRectangle(track, inset, track_y, usable, track_h)
            g.FillRectangle(fill, inset, track_y, max(0, knob - inset), track_h)
            knob_size = dpi_value(sender, 14)
            g.FillEllipse(fill, knob - knob_size // 2,
                          dpi_value(sender, 5), knob_size, knob_size)
        finally:
            track.Dispose()
            fill.Dispose()

    def _mouse(self, sender, e):
        if e.Button != WF.MouseButtons.Left or not self.enabled:
            return
        inset = dpi_value(sender, 8)
        fraction = (e.X - inset) / float(max(1, sender.ClientSize.Width - inset * 2))
        self.set(self.minimum + fraction * (self.maximum - self.minimum))
