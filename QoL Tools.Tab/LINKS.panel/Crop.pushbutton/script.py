#! python3
# -*- coding: utf-8 -*-
"""Adjust Annotation Crop Offsets for selected viewports on the active sheet.

Designed for Revit 2025 + pyRevit CPython 3.
Offsets are entered in paper-space millimetres. They are applied to the
annotation crop boundary only; the model crop and viewport placement are not changed.
"""

__title__ = "Adjust Annotation Crop\nOffsets"
__author__ = "QoL Tools"
__doc__ = "Set annotation crop margins for selected viewports on the active sheet."

import importlib
import os
import sys
import uuid

from pyrevit import revit, script

from Autodesk.Revit.DB import (
    BuiltInParameter,
    UnitTypeId,
    UnitUtils,
    Transaction,
    Viewport,
    ViewSheet,
)
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

_qol_root = os.path.dirname(os.path.abspath(__file__))
while (not os.path.isdir(os.path.join(_qol_root, "lib"))
       and os.path.dirname(_qol_root) != _qol_root):
    _qol_root = os.path.dirname(_qol_root)
_qol_lib = os.path.join(_qol_root, "lib")
if _qol_lib not in sys.path:
    sys.path.insert(0, _qol_lib)

import clr
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

import qol_ui
import qol_wpf
importlib.reload(qol_wpf)

from System.Windows import Visibility
from System.Windows.Controls import Button
from System.Windows.Markup import XamlReader
from System.Windows.Media import Color, SolidColorBrush


# Autodesk documents 1/96 ft (3.175 mm) as the minimum annotation-crop offset.
MIN_OFFSET_MM = 3.175
DEFAULT_OFFSET_MM = 25.4
TITLE = "Adjust Annotation Crop Offsets"
FIELD_LABELS = (("top", "Top"), ("bottom", "Bottom"), ("left", "Left"), ("right", "Right"))

DIALOG_XAML = u"""
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Adjust Annotation Crop Offsets" Width="420"
        SizeToContent="Height" ResizeMode="NoResize"
        WindowStartupLocation="CenterScreen"
        FontFamily="Segoe UI" FontSize="13" UseLayoutRounding="True">
  <Window.Resources>
@PILL@
  </Window.Resources>
  <StackPanel Margin="20">
    <TextBlock Text="Set annotation-crop margins for the selected views."
               FontWeight="SemiBold" TextWrapping="Wrap"/>
    <TextBlock Text="Values are paper-space millimetres (printed size)."
               Opacity="0.8" Margin="0,4,0,12" TextWrapping="Wrap"/>
    <Grid>
      <Grid.ColumnDefinitions>
        <ColumnDefinition Width="110"/>
        <ColumnDefinition Width="*"/>
      </Grid.ColumnDefinitions>
      <Grid.RowDefinitions>
        <RowDefinition Height="Auto"/>
        <RowDefinition Height="Auto"/>
        <RowDefinition Height="Auto"/>
        <RowDefinition Height="Auto"/>
      </Grid.RowDefinitions>
      <TextBlock Grid.Row="0" Grid.Column="0" Text="Top (mm)" VerticalAlignment="Center"/>
      <TextBox x:Name="Top" Grid.Row="0" Grid.Column="1" Margin="0,4"/>
      <TextBlock Grid.Row="1" Grid.Column="0" Text="Bottom (mm)" VerticalAlignment="Center"/>
      <TextBox x:Name="Bottom" Grid.Row="1" Grid.Column="1" Margin="0,4"/>
      <TextBlock Grid.Row="2" Grid.Column="0" Text="Left (mm)" VerticalAlignment="Center"/>
      <TextBox x:Name="Left" Grid.Row="2" Grid.Column="1" Margin="0,4"/>
      <TextBlock Grid.Row="3" Grid.Column="0" Text="Right (mm)" VerticalAlignment="Center"/>
      <TextBox x:Name="Right" Grid.Row="3" Grid.Column="1" Margin="0,4"/>
    </Grid>
    <CheckBox x:Name="EnableCrop" Content="Turn on Annotation Crop for these views"
              IsChecked="True" Margin="0,8,0,4"/>
    <TextBlock x:Name="Error" TextWrapping="Wrap" Margin="0,6,0,0"
               Visibility="Collapsed"/>
    <StackPanel x:Name="Buttons" Orientation="Horizontal"
                HorizontalAlignment="Right" Margin="0,14,0,0"/>
  </StackPanel>
</Window>
"""


doc = revit.doc
uidoc = revit.uidoc


class ViewportSelectionFilter(ISelectionFilter):
    """Allow only viewport instances belonging to the active sheet."""

    # Python.NET keeps generated interface types in a process-wide assembly;
    # a unique namespace stops clashes when pyRevit runs the script again.
    __namespace__ = "QoL.AnnotationCrop." + uuid.uuid4().hex

    def __init__(self, sheet_id):
        self.sheet_id = sheet_id

    def AllowElement(self, element):
        return isinstance(element, Viewport) and element.OwnerViewId == self.sheet_id

    def AllowReference(self, reference, position):
        return False


def parse_offset(value, label):
    """Parse a positive paper-space offset in millimetres."""
    try:
        number = float(str(value).strip().replace(",", "."))
    except Exception:
        raise ValueError("{} must be a number.".format(label))

    if number < MIN_OFFSET_MM:
        raise ValueError(
            "{} must be at least {:.3f} mm (Revit API minimum).".format(
                label, MIN_OFFSET_MM
            )
        )
    return number


def show_settings_dialog():
    """Show the Graphite settings dialog and return validated offsets, or None."""
    palette = qol_ui.GRAPHITE

    def brush(name):
        return SolidColorBrush(Color.FromRgb(*palette[name]))

    window = XamlReader.Parse(DIALOG_XAML.replace("@PILL@", qol_wpf.PILL_STYLE))
    qol_wpf.apply_theme(window, palette["accent"], palette["text"])
    qol_wpf.own(window)
    qol_wpf.fit_window(window)
    window.Background, window.Foreground = brush("bg"), brush("text")

    error_text = window.FindName("Error")
    error_text.Foreground = brush("refuse")
    boxes = {}
    for key, label in FIELD_LABELS:
        box = window.FindName(label)
        box.Text = str(DEFAULT_OFFSET_MM)
        box.Background, box.Foreground = brush("field"), brush("text")
        boxes[key] = box
    enable_box = window.FindName("EnableCrop")
    enable_box.Foreground = brush("text")
    answer = {"value": None}

    def clear_error(sender=None, args=None):
        if error_text.Visibility != Visibility.Collapsed:
            error_text.Visibility = Visibility.Collapsed
            error_text.Text = ""

    for box in boxes.values():
        box.TextChanged += clear_error

    def accept(sender, args):
        offsets = {}
        for key, label in FIELD_LABELS:
            try:
                offsets[key] = parse_offset(boxes[key].Text, label)
            except ValueError as error:
                error_text.Text = str(error)
                error_text.Visibility = Visibility.Visible
                boxes[key].Focus()
                boxes[key].SelectAll()
                return
        offsets["enable_crop"] = bool(enable_box.IsChecked)
        answer["value"] = offsets
        window.Close()

    def cancel(sender, args):
        window.Close()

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


def get_sheet_viewports():
    """Return preselected viewports, or prompt to select viewports on active sheet."""
    active_view = doc.ActiveView
    if not isinstance(active_view, ViewSheet):
        qol_ui.message(
            "Open the sheet you want to work on, then select one or more viewports.\n\n"
            "The tool only works from an active sheet.",
            TITLE,
        )
        return []

    sheet_id = active_view.Id
    selected = []
    seen_ids = set()

    try:
        for element_id in uidoc.Selection.GetElementIds():
            element = doc.GetElement(element_id)
            if isinstance(element, Viewport) and element.OwnerViewId == sheet_id:
                key = element.Id.IntegerValue
                if key not in seen_ids:
                    selected.append(element)
                    seen_ids.add(key)
    except Exception:
        pass

    if not selected:
        try:
            references = uidoc.Selection.PickObjects(
                ObjectType.Element,
                ViewportSelectionFilter(sheet_id),
                "Select viewports on this sheet, then click Finish.",
            )
            for reference in references:
                element = doc.GetElement(reference.ElementId)
                if isinstance(element, Viewport) and element.OwnerViewId == sheet_id:
                    key = element.Id.IntegerValue
                    if key not in seen_ids:
                        selected.append(element)
                        seen_ids.add(key)
        except OperationCanceledException:
            return []
        except Exception as ex:
            qol_ui.message("Could not collect viewports:\n{}".format(ex), "Selection Error")
            return []

    return selected


def get_view_name(view):
    try:
        return "{} ({})".format(view.Name, view.ViewType)
    except Exception:
        return view.Name


def apply_offsets(view, offsets):
    """Apply the four annotation-crop offsets to a view in its own transaction."""
    manager = view.GetCropRegionShapeManager()
    if not manager.CanHaveAnnotationCrop:
        raise Exception("This view type does not support Annotation Crop.")

    # Annotation-crop offsets are stored in paper/view units. The API expects feet.
    top = UnitUtils.ConvertToInternalUnits(offsets["top"], UnitTypeId.Millimeters)
    bottom = UnitUtils.ConvertToInternalUnits(offsets["bottom"], UnitTypeId.Millimeters)
    left = UnitUtils.ConvertToInternalUnits(offsets["left"], UnitTypeId.Millimeters)
    right = UnitUtils.ConvertToInternalUnits(offsets["right"], UnitTypeId.Millimeters)

    transaction = Transaction(doc, "Adjust Annotation Crop - {}".format(view.Name))
    transaction.Start()
    try:
        manager.TopAnnotationCropOffset = top
        manager.BottomAnnotationCropOffset = bottom
        manager.LeftAnnotationCropOffset = left
        manager.RightAnnotationCropOffset = right

        if offsets["enable_crop"]:
            # Annotation Crop can only be switched on inside an active crop region.
            if not view.CropBoxActive:
                view.CropBoxActive = True
            annotation_crop_parameter = view.get_Parameter(
                BuiltInParameter.VIEWER_ANNOTATION_CROP_ACTIVE
            )
            if annotation_crop_parameter is None:
                raise Exception("Could not access the Annotation Crop parameter.")
            if annotation_crop_parameter.IsReadOnly:
                raise Exception(
                    "Annotation Crop is controlled by a view template or is read-only."
                )
            annotation_crop_parameter.Set(1)

        transaction.Commit()
    except Exception:
        if transaction.HasStarted():
            transaction.RollBack()
        raise


def main():
    if doc is None or doc.IsFamilyDocument:
        qol_ui.message("This tool must be run in a project document.", "Unsupported Document")
        return

    viewports = get_sheet_viewports()
    if not viewports:
        return

    views = []
    seen_view_ids = set()
    for viewport in viewports:
        view = doc.GetElement(viewport.ViewId)
        if view is not None:
            key = view.Id.IntegerValue
            if key not in seen_view_ids:
                views.append(view)
                seen_view_ids.add(key)

    if not views:
        qol_ui.message("No valid views were found in the selected viewports.", "Nothing to Do")
        return

    offsets = show_settings_dialog()
    if offsets is None:
        return

    sheet = doc.ActiveView
    view_lines = ["- {}".format(get_view_name(view)) for view in views]
    summary = (
        "Sheet: {} - {}\n\n"
        "Selected views: {}\n{}\n\n"
        "Offsets (paper-space mm):\n"
        "Top: {top:.3f} | Bottom: {bottom:.3f}\n"
        "Left: {left:.3f} | Right: {right:.3f}\n\n"
        "Enable Annotation Crop: {enable_crop}\n\n"
        "Apply these settings?"
    ).format(
        sheet.SheetNumber,
        sheet.Name,
        len(views),
        "\n".join(view_lines),
        **offsets
    )

    if not qol_ui.confirm(summary, "Confirm Annotation Crop Changes"):
        return

    success = []
    failures = []

    for view in views:
        try:
            apply_offsets(view, offsets)
            success.append(view.Name)
        except Exception as ex:
            failures.append((view.Name, str(ex)))

    result_lines = ["Updated: {}".format(len(success))]
    if success:
        result_lines.extend(["  - {}".format(name) for name in success])
    result_lines.append("")
    result_lines.append("Skipped / failed: {}".format(len(failures)))
    for name, reason in failures:
        result_lines.append("  - {}: {}".format(name, reason))

    qol_ui.message("\n".join(result_lines), "Annotation Crop Results")


if __name__ == "__main__":
    main()
