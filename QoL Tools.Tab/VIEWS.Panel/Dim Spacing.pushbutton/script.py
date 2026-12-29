#! python3
# -*- coding: utf-8 -*-
"""Space parallel linear dimensions evenly, starting from the one you pick."""

import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

from Autodesk.Revit.DB import Dimension, ElementTransformUtils, Line, Transaction
from Autodesk.Revit.UI.Selection import ObjectType

import qol_ui

TITLE = "DimOffset"
DEFAULT_MM = 8.0        # on paper
SAME_ROW_MM = 2.0       # closer than this on paper = one row (side by side)


def plan_offsets(offsets, spacing, same_row):
    """offsets: signed distance of each dimension from the fixed one.
    Returns the new distances. Order and side are kept; the fixed row is 0."""
    result = [0.0] * len(offsets)
    for sign in (1, -1):
        side = sorted((abs(v), i) for i, v in enumerate(offsets)
                      if v * sign > same_row)
        row, previous = 0, None
        for distance, index in side:
            if previous is None or distance - previous > same_row:
                row += 1
            previous = distance
            result[index] = sign * row * spacing
    return result


def ask_spacing():
    """Spacing in paper millimetres, or None if cancelled."""
    import importlib
    import qol_wpf
    importlib.reload(qol_wpf)      # CPython may still hold an older copy
    from System.Windows import Visibility
    from System.Windows.Controls import Button
    from System.Windows.Markup import XamlReader
    from System.Windows.Media import Color, SolidColorBrush

    window = XamlReader.Parse(u"""
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="DimOffset" Width="360" SizeToContent="Height" ResizeMode="NoResize"
        WindowStartupLocation="CenterScreen"
        FontFamily="Segoe UI" FontSize="13" UseLayoutRounding="True">
  <Window.Resources>
""" + qol_wpf.PILL_STYLE + u"""
  </Window.Resources>
  <StackPanel Margin="20">
    <TextBlock Text="Spacing between dimension lines (mm on paper)" TextWrapping="Wrap"/>
    <TextBox x:Name="Value" Margin="0,8,0,0"/>
    <TextBlock x:Name="Error" TextWrapping="Wrap" Margin="0,6,0,0"
               Visibility="Collapsed"/>
    <StackPanel x:Name="Buttons" Orientation="Horizontal"
                HorizontalAlignment="Right" Margin="0,16,0,0"/>
  </StackPanel>
</Window>""")

    palette = qol_ui.GRAPHITE

    def brush(name):
        return SolidColorBrush(Color.FromRgb(*palette[name]))

    qol_wpf.apply_theme(window, palette["accent"], palette["text"])
    qol_wpf.own(window)
    qol_wpf.fit_window(window)
    window.Background, window.Foreground = brush("bg"), brush("text")
    box = window.FindName("Value")
    box.Text = "{:g}".format(DEFAULT_MM)
    box.Background, box.Foreground = brush("field"), brush("text")
    error_text = window.FindName("Error")
    error_text.Foreground = brush("refuse")
    answer = {"value": None}

    def clear_error(sender=None, args=None):
        if error_text.Visibility != Visibility.Collapsed:
            error_text.Visibility = Visibility.Collapsed
            error_text.Text = ""

    def accept(sender, args):
        try:
            value = float(box.Text.strip().replace(",", "."))
        except ValueError:
            value = 0
        if value > 0:
            answer["value"] = value
            window.Close()
        else:
            error_text.Text = "Enter a spacing above 0 mm."
            error_text.Visibility = Visibility.Visible
            box.Focus()
            box.SelectAll()

    def cancel(sender, args):
        window.Close()

    box.TextChanged += clear_error

    for caption, role, handler in (("Cancel", "refuse", cancel), ("Apply", "approve", accept)):
        button = Button()
        button.Content = caption
        button.Style = window.FindResource("Pill")
        button.Background = brush(role)
        button.BorderBrush = brush(role + "_border")
        button.IsDefault = role == "approve"
        button.IsCancel = role == "refuse"
        button.Click += handler
        window.FindName("Buttons").Children.Add(button)

    window.ShowDialog()
    return answer["value"]


def straight_line(element):
    """The dimension line, or None for angular, radial and spot dimensions."""
    if not isinstance(element, Dimension):
        return None
    try:
        curve = element.Curve
    except Exception:
        return None
    if curve is None or curve.GetType().Name != "Line":
        return None
    return curve


def pick_dimensions(uidoc, doc):
    elements = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
    if not any(straight_line(e) for e in elements):
        refs = uidoc.Selection.PickObjects(
            ObjectType.Element, "Select the dimensions, then press Finish")
        elements = [doc.GetElement(r) for r in refs]
    dims = [e for e in elements if straight_line(e)]
    rejected = sum(1 for e in elements
                   if isinstance(e, Dimension) and straight_line(e) is None)
    return dims, rejected


def main():
    uidoc = __revit__.ActiveUIDocument
    doc = uidoc.Document
    view = doc.ActiveView

    dims, rejected = pick_dimensions(uidoc, doc)
    ref = uidoc.Selection.PickObject(
        ObjectType.Element, "Click the dimension that stays in place")
    base = doc.GetElement(ref)
    base_line = straight_line(base)
    if base_line is None:
        qol_ui.message("Pick a linear dimension as the fixed one.", TITLE)
        return

    direction = base_line.Direction.Normalize()
    normal = view.ViewDirection.CrossProduct(direction).Normalize()

    others, offsets, skipped = [], [], rejected
    for dim in dims:
        if dim.Id == base.Id:
            continue
        line = straight_line(dim)
        parallel = abs(line.Direction.Normalize().DotProduct(direction)) > 0.9999
        if not parallel or dim.Pinned:
            skipped += 1
            continue
        others.append(dim)
        offsets.append(line.Origin.Subtract(base_line.Origin).DotProduct(normal))

    if not others:
        qol_ui.message("Nothing to move. Select at least one other unpinned "
                       "dimension parallel to the fixed one.", TITLE)
        return

    spacing_mm = ask_spacing()
    if spacing_mm is None:
        return

    to_model = view.Scale / 304.8       # paper mm -> model feet
    targets = plan_offsets(offsets, spacing_mm * to_model, SAME_ROW_MM * to_model)

    failed = 0
    transaction = Transaction(doc, TITLE)
    transaction.Start()
    try:
        for dim, now, target in zip(others, offsets, targets):
            if abs(target - now) < 1e-6:
                continue
            try:
                ElementTransformUtils.MoveElement(
                    doc, dim.Id, normal.Multiply(target - now))
            except Exception:
                failed += 1
        transaction.Commit()
    except Exception:
        transaction.RollBack()
        raise

    if skipped or failed:
        qol_ui.message("Skipped (not linear, not parallel or pinned): {}\nCould not move: {}".format(
            skipped, failed), TITLE)


try:
    main()
except Exception as error:
    # pressing Esc while picking is not an error
    if "OperationCanceled" not in type(error).__name__ \
            and "aborted the pick" not in str(error):
        qol_ui.message("DimOffset failed:\n{}".format(error), TITLE)
