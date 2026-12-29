# -*- coding: utf-8 -*-
"""WPF Fluent (dark) settings window for Views Align.

Shows settings and a live preview only; script.py does the Revit changes.
All preview units are sheet feet, converted to WPF units when drawn.
"""

import math

import clr
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

from System.Diagnostics import Process
from System.Windows import (HorizontalAlignment, SystemParameters, TextAlignment, TextTrimming,
                            Thickness, VerticalAlignment, Visibility)
from System.Windows.Controls import (Button, Canvas, ComboBox, Dock, DockPanel,
                                     Slider, TextBlock)
from System.Windows.Controls.Primitives import ToggleButton
from System.Windows.Input import Cursors, Keyboard, ModifierKeys, MouseButton
from System.Windows.Interop import WindowInteropHelper
from System.Windows.Markup import XamlReader
from System.Windows.Media import Color, DoubleCollection, SolidColorBrush
from System.Windows.Shapes import Line, Rectangle

import qol_layout
import qol_ui
import qol_wpf

SORT_MODES = ("Detail Number (ascending)", "Detail Number (descending)",
              "View Name (A-Z)", "View Name (Z-A)", "Current Position (auto)")
LAYOUTS = ("Horizontal", "Vertical", "Matrix")
FILL_LEFT_TO_RIGHT = u"Matrix fill: left \u2192 right"
FILL_TOP_TO_BOTTOM = u"Matrix fill: top \u2193 bottom"

XAML = u"""
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Width="1180" Height="720" MinWidth="900" MinHeight="560"
        WindowStartupLocation="CenterScreen"
        FontFamily="Segoe UI" FontSize="13" UseLayoutRounding="True"
        TextOptions.TextFormattingMode="Display"
        TextOptions.TextRenderingMode="ClearType">
  <Window.Resources>
@PILL@
    <Style x:Key="Choice" TargetType="RadioButton">
      <Setter Property="Foreground" Value="#D3C6AA"/>
      <Setter Property="Background" Value="#3D484D"/>
      <Setter Property="Margin" Value="3"/>
      <Setter Property="Height" Value="40"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="RadioButton">
            <Border x:Name="Face" CornerRadius="8" BorderThickness="2"
                    Background="{TemplateBinding Background}" BorderBrush="#475258">
              <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="Face" Property="Background" Value="#475258"/>
              </Trigger>
              <Trigger Property="IsChecked" Value="True">
                <Setter TargetName="Face" Property="BorderBrush" Value="#A7C080"/>
              </Trigger>
              <Trigger Property="IsKeyboardFocused" Value="True">
                <Setter TargetName="Face" Property="BorderBrush" Value="#D3C6AA"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
  </Window.Resources>
  <DockPanel>
    <Border x:Name="Footer" DockPanel.Dock="Bottom" Padding="16,12" Background="#2F383D">
      <DockPanel>
        <StackPanel x:Name="Buttons" DockPanel.Dock="Right" Orientation="Horizontal"/>
        <TextBlock x:Name="Warning" VerticalAlignment="Center" TextWrapping="Wrap"
                   Foreground="#9DA9A0"/>
      </DockPanel>
    </Border>
    <Border DockPanel.Dock="Left" Width="128" Background="#333C43" Padding="6,12">
      <StackPanel>
        <RadioButton x:Name="NavArrange" GroupName="page" IsChecked="True"
                     Style="{StaticResource Choice}" Height="56" Content="Arrange"/>
        <RadioButton x:Name="NavTitles" GroupName="page"
                     Style="{StaticResource Choice}" Height="56" Content="View titles"/>
      </StackPanel>
    </Border>
    <ScrollViewer DockPanel.Dock="Left" Width="360" VerticalScrollBarVisibility="Auto">
      <Grid Margin="16">
        <StackPanel x:Name="ArrangePage"/>
        <StackPanel x:Name="TitlesPage" Visibility="Collapsed">
          <TextBlock Text="View titles" FontSize="20" FontWeight="SemiBold"/>
          <TextBlock Text="Title position" Margin="0,14,0,6"/>
          <UniformGrid x:Name="Anchors" Rows="3" Columns="3">
            <RadioButton Style="{StaticResource Choice}" Tag="Top Left" ToolTip="Top Left" Content="&#x2196;" FontSize="18"/>
            <RadioButton Style="{StaticResource Choice}" Tag="Top Center" ToolTip="Top Center" Content="&#x2191;" FontSize="18"/>
            <RadioButton Style="{StaticResource Choice}" Tag="Top Right" ToolTip="Top Right" Content="&#x2197;" FontSize="18"/>
            <RadioButton Style="{StaticResource Choice}" Tag="Middle Left" ToolTip="Middle Left" Content="&#x2190;" FontSize="18"/>
            <TextBlock Text="VIEW" HorizontalAlignment="Center" VerticalAlignment="Center"/>
            <RadioButton Style="{StaticResource Choice}" Tag="Middle Right" ToolTip="Middle Right" Content="&#x2192;" FontSize="18"/>
            <RadioButton Style="{StaticResource Choice}" Tag="Bottom Left" ToolTip="Bottom Left" Content="&#x2199;" FontSize="18"/>
            <RadioButton Style="{StaticResource Choice}" Tag="Bottom Center" ToolTip="Bottom Center" Content="&#x2193;" FontSize="18" IsChecked="True"/>
            <RadioButton Style="{StaticResource Choice}" Tag="Bottom Right" ToolTip="Bottom Right" Content="&#x2198;" FontSize="18"/>
          </UniformGrid>
        </StackPanel>
      </Grid>
    </ScrollViewer>
    <DockPanel Margin="0,12,12,12">
      <DockPanel DockPanel.Dock="Top" Margin="0,0,0,8">
        <StackPanel x:Name="PreviewButtons" DockPanel.Dock="Right" Orientation="Horizontal"/>
        <TextBlock VerticalAlignment="Center" Foreground="#9DA9A0" TextTrimming="CharacterEllipsis"
                   Text="Drag views to move  |  Wheel: zoom  |  Drag empty: pan  |  Ctrl: no snapping"/>
      </DockPanel>
      <Border x:Name="Surface" CornerRadius="8" Background="#3D484D" ClipToBounds="True">
        <Canvas x:Name="Preview"/>
      </Border>
    </DockPanel>
  </DockPanel>
</Window>
""".replace("@PILL@", qol_wpf.PILL_STYLE)


def _brush(rgb, alpha=255):
    return SolidColorBrush(Color.FromArgb(alpha, rgb[0], rgb[1], rgb[2]))


def _safe(handler):
    """An error escaping a WPF event can take Revit down, so report it instead."""
    def wrapped(sender, args):
        try:
            handler(sender, args)
        except Exception as error:
            print("Views Align window: {}".format(error))
    return wrapped


class _SliderRow(object):
    """Caption, then  -  slider  +  value."""

    def __init__(self, page, caption, minimum, maximum, step, value, suffix, changed):
        self.suffix, self.changed, self.step = suffix, changed, step
        self.quiet = False

        label = TextBlock()
        label.Text = caption
        label.Margin = Thickness(0, 12, 0, 4)
        page.Children.Add(label)

        self.row = DockPanel()
        minus, plus = Button(), Button()
        minus.Content, plus.Content = u"\u2212", u"+"
        self.text = TextBlock()
        self.text.Width = 58
        self.text.TextAlignment = TextAlignment.Right
        self.text.VerticalAlignment = VerticalAlignment.Center
        self.slider = Slider()
        self.slider.Minimum = minimum
        self.slider.Maximum = maximum
        self.slider.TickFrequency = step
        self.slider.IsSnapToTickEnabled = True
        self.slider.IsMoveToPointEnabled = True
        self.slider.Value = qol_ui.snap(value, minimum, maximum, step)
        self.slider.Margin = Thickness(8, 0, 8, 0)

        for control, side in ((minus, Dock.Left), (self.text, Dock.Right), (plus, Dock.Right)):
            DockPanel.SetDock(control, side)
            self.row.Children.Add(control)
        self.row.Children.Add(self.slider)      # last child fills the gap
        page.Children.Add(self.row)

        minus.Click += _safe(lambda s, a: self._nudge(-1))
        plus.Click += _safe(lambda s, a: self._nudge(1))
        self.slider.ValueChanged += _safe(self._on_value)
        self._show()

    @property
    def value(self):
        return int(round(self.slider.Value))

    def set(self, value):
        """Change the value without calling `changed`."""
        self.quiet = True
        self.slider.Value = value
        self.quiet = False
        self._show()

    def enable(self, enabled):
        self.row.IsEnabled = enabled

    def _nudge(self, direction):
        self.slider.Value = qol_ui.snap(
            self.value + direction * self.step,
            int(self.slider.Minimum), int(self.slider.Maximum), self.step)

    def _show(self):
        self.text.Text = u"{}{}".format(self.value, self.suffix)

    def _on_value(self, sender, args):
        self._show()
        if not self.quiet:
            self.changed()


def _combo(page, caption, options):
    label = TextBlock()
    label.Text = caption
    label.Margin = Thickness(0, 12, 0, 4)
    box = ComboBox()
    for option in options:
        box.Items.Add(option)
    box.SelectedIndex = 0
    box.HorizontalAlignment = HorizontalAlignment.Stretch
    page.Children.Add(label)
    page.Children.Add(box)
    return box


def ask_settings(sheet_number, items, frames, sort_viewports, title_target):
    """Returns (settings, ordered items, planned centres), or None if cancelled."""
    palette = qol_ui.GRAPHITE
    count = len(items)
    columns = int(math.ceil(math.sqrt(count)))
    frame_names = list(frames.keys())
    # The palette is fixed; reuse its brushes across every preview repaint.
    brush_cache = {}

    def preview_brush(rgb, alpha=255):
        key = (tuple(rgb), alpha)
        if key not in brush_cache:
            brush_cache[key] = _brush(rgb, alpha)
        return brush_cache[key]

    window = XamlReader.Parse(qol_wpf.themed_xaml(XAML, palette))
    qol_wpf.apply_theme(window, palette["accent"], palette["text"])
    window.Title = u"Viewport Aligner - " + sheet_number
    window.Background = _brush(palette["bg"])
    window.Foreground = _brush(palette["text"])
    window.Width = min(1180.0, SystemParameters.WorkArea.Width)
    window.Height = min(720.0, SystemParameters.WorkArea.Height)
    window.MinWidth = min(900.0, window.Width)
    window.MinHeight = min(560.0, window.Height)
    WindowInteropHelper(window).Owner = Process.GetCurrentProcess().MainWindowHandle

    find = window.FindName
    surface, canvas = find("Surface"), find("Preview")
    anchors = [c for c in find("Anchors").Children if hasattr(c, "IsChecked")]
    ready = {"value": False}
    place = {"center": None}       # dragged block centre in sheet feet
    nav = {"zoom": 1.0, "x": 0.0, "y": 0.0, "mode": None,
           "start": (0.0, 0.0), "last": (0.0, 0.0), "box": None}
    view = {"rects": [], "scale": 1.0, "box": None}
    controls = {}

    def current():
        checked = [str(r.Tag) for r in anchors if r.IsChecked]
        return {
            "layout": LAYOUTS[layout_box.SelectedIndex],
            "sort": SORT_MODES[sort_box.SelectedIndex],
            "anchor": checked[0] if checked else "Bottom Center",
            "h_gap": controls["h_gap"].value,
            "v_gap": controls["v_gap"].value,
            "title_gap": controls["title_gap"].value,
            "columns": controls["columns"].value,
            "fill_lr": bool(fill_toggle.IsChecked),
        }

    def arrange(settings):
        fill_lr = settings["fill_lr"]
        if settings["layout"] == "Matrix" and settings["sort"] == "Current Position (auto)":
            ordered = qol_layout.order_rows_by_position(
                items, settings["columns"], fill_lr)
        else:
            ordered = sort_viewports(items, settings["sort"], settings["layout"])
        centres = qol_layout.plan(
            ordered, settings["layout"], settings["h_gap"] / 304.8,
            settings["v_gap"] / 304.8, settings["columns"], fill_lr)
        if place["center"] is not None:
            centres = qol_layout.move_block_to(ordered, centres, place["center"])
        return ordered, centres

    def frame():
        return frames[frame_names[max(0, frame_box.SelectedIndex)]]

    def add_rect(area, fill=None, stroke=None, width=1.0, radius=0.0):
        shape = Rectangle()
        shape.Width, shape.Height = area[2], area[3]
        shape.Fill = fill
        shape.Stroke = stroke
        shape.StrokeThickness = width
        shape.RadiusX = shape.RadiusY = radius
        Canvas.SetLeft(shape, area[0])
        Canvas.SetTop(shape, area[1])
        canvas.Children.Add(shape)

    def add_text(value, x, y, width, rgb, centred=True):
        block = TextBlock()
        block.Text = value
        block.Width = max(1.0, width)
        block.Foreground = _brush(rgb)
        block.TextTrimming = TextTrimming.CharacterEllipsis
        if centred:
            block.TextAlignment = TextAlignment.Center
        Canvas.SetLeft(block, x)
        Canvas.SetTop(block, y)
        canvas.Children.Add(block)

    def render():
        if not ready["value"]:
            return
        canvas.Children.Clear()
        width, height = surface.ActualWidth, surface.ActualHeight
        if width < 40 or height < 40:
            return
        settings = current()
        ordered, centres = arrange(settings)

        shapes = []
        for item, (x, y) in zip(ordered, centres):
            box = {"left": x - item["width"] / 2.0, "right": x + item["width"] / 2.0,
                   "bottom": y - item["height"] / 2.0, "top": y + item["height"] / 2.0}
            label, tag = item["label"], None
            if label is not None:
                left, bottom = title_target(
                    box, label, settings["anchor"], settings["title_gap"] / 304.8)
                tag = {"left": left, "right": left + label["width"],
                       "bottom": bottom, "top": bottom + label["height"]}
            shapes.append((item, box, tag))

        paper = frame()
        # Scale to the sheet only, so changing a gap never resizes the sheet.
        # Views that spill off it are reached by zooming out or panning.
        low_x, high_x = paper["left"], paper["right"]
        low_y, high_y = paper["bottom"], paper["top"]
        fit = min((width - 48) / max(high_x - low_x, 1e-6),
                  (height - 48) / max(high_y - low_y, 1e-6))
        scale = fit * nav["zoom"]
        shift_x = (width - (high_x - low_x) * fit) / 2.0 * nav["zoom"] + nav["x"]
        shift_y = (height - (high_y - low_y) * fit) / 2.0 * nav["zoom"] + nav["y"]

        def to_x(value):
            return shift_x + (value - low_x) * scale

        def to_y(value):
            return shift_y + (high_y - value) * scale

        def rect(b):
            return (to_x(b["left"]), to_y(b["top"]),
                    max(2.0, (b["right"] - b["left"]) * scale),
                    max(2.0, (b["top"] - b["bottom"]) * scale))

        sheet = rect(paper)
        add_rect(sheet, stroke=preview_brush(palette["muted"]), width=1.5)
        add_text(frame_names[max(0, frame_box.SelectedIndex)], sheet[0] + 6, sheet[1] + 4,
                 sheet[2] - 12, palette["muted"], centred=False)

        for number, (item, box, tag) in enumerate(shapes, 1):
            area = rect(box)
            add_rect(area, fill=preview_brush(palette["accent"], 60),
                     stroke=preview_brush(palette["accent"]), width=2.0, radius=3.0)
            add_text(u"{}. {}".format(number, item["view_name"]), area[0] + 4,
                     area[1] + area[3] / 2.0 - 9, area[2] - 8, palette["text"])
            if tag is not None:
                add_rect(rect(tag), fill=preview_brush(palette["muted"]))

        # Sheet centre lines: solid green while the block sits on them.
        block = qol_layout.block_bounds(ordered, centres)
        tolerance = 0.75 / max(scale, 1e-9)
        frame_cx = (paper["left"] + paper["right"]) / 2.0
        frame_cy = (paper["bottom"] + paper["top"]) / 2.0
        on_x = any(abs(v - frame_cx) <= tolerance for v in (
            block["left"], block["right"], (block["left"] + block["right"]) / 2.0))
        on_y = any(abs(v - frame_cy) <= tolerance for v in (
            block["bottom"], block["top"], (block["bottom"] + block["top"]) / 2.0))
        for hot, points in (
                (on_x, (to_x(frame_cx), sheet[1] - 8, to_x(frame_cx), sheet[1] + sheet[3] + 8)),
                (on_y, (sheet[0] - 8, to_y(frame_cy), sheet[0] + sheet[2] + 8, to_y(frame_cy)))):
            guide = Line()
            guide.X1, guide.Y1, guide.X2, guide.Y2 = points
            guide.Stroke = preview_brush(palette["accent" if hot else "muted"])
            guide.StrokeThickness = 1.5 if hot else 1.0
            if not hot:
                dashes = DoubleCollection()
                dashes.Add(5.0)
                dashes.Add(4.0)
                guide.StrokeDashArray = dashes
            canvas.Children.Add(guide)

        view["rects"] = [rect(s[1]) for s in shapes]
        view["scale"] = scale
        view["box"] = block

        outside = [s for s in shapes if s[1]["left"] < paper["left"]
                   or s[1]["right"] > paper["right"] or s[1]["bottom"] < paper["bottom"]
                   or s[1]["top"] > paper["top"]]
        find("Warning").Text = (
            "{} view(s) would extend past the sheet edge.".format(len(outside))
            if outside else "Grey bars show where the view titles will be.")

    def refresh(sender=None, args=None):
        if not ready["value"]:
            return
        layout = LAYOUTS[layout_box.SelectedIndex]
        matrix = layout == "Matrix"
        controls["h_gap"].enable(layout != "Vertical")
        controls["v_gap"].enable(layout != "Horizontal")
        controls["columns"].enable(matrix)
        controls["rows"].enable(matrix)
        fill_toggle.Visibility = Visibility.Visible if matrix else Visibility.Collapsed
        render()

    def fill_changed(sender=None, args=None):
        fill_toggle.Content = (FILL_LEFT_TO_RIGHT if bool(fill_toggle.IsChecked)
                               else FILL_TOP_TO_BOTTOM)
        render()

    def columns_changed():
        _, rows = qol_layout.matrix_shape(count, columns=controls["columns"].value)
        controls["rows"].set(rows)
        refresh()

    def rows_changed():
        # several row counts can give the same columns; keep the two consistent
        new_columns, _ = qol_layout.matrix_shape(count, rows=controls["rows"].value)
        _, rows = qol_layout.matrix_shape(count, columns=new_columns)
        controls["columns"].set(new_columns)
        controls["rows"].set(rows)
        refresh()

    # ----- page 1: arrangement, sorting, distances -----
    page = find("ArrangePage")
    heading = TextBlock()
    heading.Text = "Arrange"
    heading.FontSize = 20
    page.Children.Add(heading)
    info = TextBlock()
    info.Text = u"Sheet: {}    |    Selected viewports: {}".format(sheet_number, count)
    info.Foreground = _brush(palette["muted"])
    page.Children.Add(info)
    layout_box = _combo(page, "Arrangement", LAYOUTS)
    sort_box = _combo(page, "Sort order", SORT_MODES)
    # Matrix-only toggle: pressed = fill left to right, released = top to bottom.
    fill_toggle = ToggleButton()
    fill_toggle.Content = FILL_LEFT_TO_RIGHT
    fill_toggle.IsChecked = True
    fill_toggle.HorizontalAlignment = HorizontalAlignment.Stretch
    fill_toggle.Height = 32
    fill_toggle.Margin = Thickness(0, 12, 0, 0)
    fill_toggle.Visibility = Visibility.Collapsed
    fill_toggle.ToolTip = ("Matrix fill direction: left to right, then top to bottom "
                           "when on; top to bottom, then left to right when off.")
    page.Children.Add(fill_toggle)
    controls["h_gap"] = _SliderRow(page, "Horizontal gap", 0, 100, 5, 30, " mm", refresh)
    controls["v_gap"] = _SliderRow(page, "Vertical gap", 0, 100, 5, 30, " mm", refresh)
    controls["columns"] = _SliderRow(page, "Matrix columns", 1, count, 1, columns,
                                     "", columns_changed)
    controls["rows"] = _SliderRow(page, "Matrix rows", 1, count, 1,
                                  qol_layout.matrix_shape(count, columns=columns)[1],
                                  "", rows_changed)
    frame_box = _combo(page, "Sheet frame", frame_names)

    # ----- page 2: view titles -----
    controls["title_gap"] = _SliderRow(find("TitlesPage"), "View to title gap",
                                       0, 30, 1, 5, " mm", refresh)

    def show_page(sender, args):
        arranging = bool(find("NavArrange").IsChecked)
        find("ArrangePage").Visibility = Visibility.Visible if arranging else Visibility.Collapsed
        find("TitlesPage").Visibility = Visibility.Collapsed if arranging else Visibility.Visible

    # ----- preview mouse -----
    def point(args):
        position = args.GetPosition(surface)
        return position.X, position.Y

    def over_view(x, y):
        return any(r[0] <= x <= r[0] + r[2] and r[1] <= y <= r[1] + r[3]
                   for r in view["rects"])

    def mouse_down(sender, args):
        if args.ChangedButton not in (MouseButton.Left, MouseButton.Middle, MouseButton.Right):
            return
        x, y = point(args)
        nav["last"] = nav["start"] = (x, y)
        surface.CaptureMouse()
        surface.Cursor = Cursors.SizeAll
        if args.ChangedButton == MouseButton.Left and view["box"] is not None and over_view(x, y):
            nav["mode"] = "move"
            nav["box"] = dict(view["box"])
        else:
            nav["mode"] = "pan"

    def mouse_move(sender, args):
        x, y = point(args)
        if nav["mode"] == "move":
            scale = max(view["scale"], 1e-9)
            dx = (x - nav["start"][0]) / scale
            dy = -(y - nav["start"][1]) / scale
            start = nav["box"]
            if (int(Keyboard.Modifiers) & int(ModifierKeys.Control)) == 0:
                dx, dy = qol_layout.snap_to_centerlines(start, dx, dy, frame(), 8 / scale)
            place["center"] = ((start["left"] + start["right"]) / 2.0 + dx,
                               (start["bottom"] + start["top"]) / 2.0 + dy)
            render()
        elif nav["mode"] == "pan":
            nav["x"] += x - nav["last"][0]
            nav["y"] += y - nav["last"][1]
            nav["last"] = (x, y)
            render()
        else:
            surface.Cursor = Cursors.Hand if over_view(x, y) else Cursors.Arrow

    def end_drag(sender, args):
        if nav["mode"] is None:
            return
        nav["mode"] = None
        surface.ReleaseMouseCapture()
        surface.Cursor = Cursors.Arrow
        render()

    def wheel(sender, args):
        x, y = point(args)
        zoom = max(0.25, min(8.0, nav["zoom"] * math.pow(1.15, args.Delta / 120.0)))
        factor = zoom / nav["zoom"]
        # keep the sheet point under the mouse still
        nav["x"] = x + (nav["x"] - x) * factor
        nav["y"] = y + (nav["y"] - y) * factor
        nav["zoom"] = zoom
        render()

    def reset_view(sender, args):
        nav.update({"zoom": 1.0, "x": 0.0, "y": 0.0})
        render()

    def reset_position(sender, args):
        place["center"] = None
        render()

    # ----- buttons -----
    result = {"value": None}

    def apply(sender, args):
        settings = current()
        ordered, centres = arrange(settings)
        result["value"] = (settings, ordered, centres)
        window.Close()

    def cancel(sender, args):
        window.Close()

    for caption, handler in (("Reset position", reset_position), ("Reset view", reset_view)):
        button = Button()
        button.Content = caption
        button.Margin = Thickness(8, 0, 0, 0)
        button.Click += _safe(handler)
        find("PreviewButtons").Children.Add(button)

    for caption, role, handler in (("Cancel", "refuse", cancel), ("Apply", "approve", apply)):
        button = Button()
        button.Content = caption
        button.Style = window.FindResource("Pill")
        button.Width = 110
        button.Background = _brush(palette[role])
        button.BorderBrush = _brush(palette[role + "_border"])
        button.IsDefault = role == "approve"
        button.IsCancel = role == "refuse"
        button.Click += _safe(handler)
        find("Buttons").Children.Add(button)

    for box in (layout_box, sort_box, frame_box):
        box.SelectionChanged += _safe(refresh)
    fill_toggle.Checked += _safe(fill_changed)
    fill_toggle.Unchecked += _safe(fill_changed)
    for radio in anchors:
        radio.Checked += _safe(refresh)
    find("NavArrange").Checked += _safe(show_page)
    find("NavTitles").Checked += _safe(show_page)
    surface.SizeChanged += _safe(lambda s, a: render())
    surface.MouseDown += _safe(mouse_down)
    surface.MouseMove += _safe(mouse_move)
    surface.MouseUp += _safe(end_drag)
    surface.LostMouseCapture += _safe(end_drag)
    surface.MouseWheel += _safe(wheel)

    ready["value"] = True
    refresh()
    window.ShowDialog()
    return result["value"]
