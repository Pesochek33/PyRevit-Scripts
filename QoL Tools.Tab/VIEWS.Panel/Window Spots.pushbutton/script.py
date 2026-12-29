#! python3
# -*- coding: utf-8 -*-
"""Spot elevations at the head and sill of selected windows."""

import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

from Autodesk.Revit.DB import (BuiltInCategory, BuiltInParameter, DimensionStyleType,
                              DimensionType, FamilyInstance, FilteredElementCollector,
                              GeometryInstance, Line, Options, Solid, SubTransaction,
                              Transaction, TransactionStatus, Transform, ViewType)
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType

import qol_ui
import uuid

TITLE = "Window Spots"
TOL = 2.0 / 304.8          # edge must be within 2 mm of the head / sill height
MARGIN = 60.0 / 304.8      # sideways allowance around the window
SHOULDER_OFFSET_MM = 3.0  # short vertical shoulder offset, measured on paper


def choose_edges(edges, z, left, right):
    """edges: (z1, z2, s1, s2, depth, item). s = position across the view,
    depth = towards the viewer. Returns matches, front-most first."""
    found = []
    for z1, z2, s1, s2, depth, item in edges:
        low, high = min(s1, s2), max(s1, s2)
        if abs(z1 - z) > TOL or abs(z2 - z) > TOL:
            continue
        if low < left - MARGIN or high > right + MARGIN:
            continue
        found.append((depth, high - low, item))
    found.sort(key=lambda f: (-f[0], -f[1]))
    return [f[2] for f in found]


class WindowFilter(ISelectionFilter):
    # Python.NET keeps generated interface types in a process-wide assembly.
    # A unique namespace prevents collisions when pyRevit runs this script again.
    __namespace__ = "QoL.WindowSpots." + uuid.uuid4().hex

    def AllowElement(self, element):
        return is_window(element)

    def AllowReference(self, reference, point):
        return False


def is_window(element):
    return (isinstance(element, FamilyInstance) and element.Category is not None
            and element.Category.Id.Value == int(BuiltInCategory.OST_Windows))


def get_windows(uidoc, doc):
    windows = [e for e in (doc.GetElement(i) for i in uidoc.Selection.GetElementIds())
               if is_window(e)]
    if windows:
        return windows
    refs = uidoc.Selection.PickObjects(ObjectType.Element, WindowFilter(),
                                       "Select windows, then press Finish")
    return [doc.GetElement(r) for r in refs]


def solid_edges(geometry, transform):
    """Yield (edge, transform to model). Symbol geometry keeps usable references."""
    if geometry is None:
        return
    for item in geometry:
        if isinstance(item, Solid):
            for edge in item.Edges:
                yield edge, transform
        elif isinstance(item, GeometryInstance):
            inner = transform.Multiply(item.Transform)
            for pair in solid_edges(item.GetSymbolGeometry(), inner):
                yield pair


def horizontal_edges(element, view):
    """(z1, z2, s1, s2, depth, (reference, right-hand end, left-hand end))."""
    options = Options()
    options.ComputeReferences = True
    options.View = view
    right, towards = view.RightDirection, view.ViewDirection
    result = []
    for edge, transform in solid_edges(element.get_Geometry(options), Transform.Identity):
        curve = edge.AsCurve()
        if edge.Reference is None or not isinstance(curve, Line):
            continue
        a = transform.OfPoint(curve.GetEndPoint(0))
        b = transform.OfPoint(curve.GetEndPoint(1))
        direction = b.Subtract(a).Normalize()
        if abs(direction.DotProduct(right)) < 0.999:
            continue
        if a.DotProduct(right) > b.DotProduct(right):
            a, b = b, a
        result.append((a.Z, b.Z, a.DotProduct(right), b.DotProduct(right),
                       (a.DotProduct(towards) + b.DotProduct(towards)) / 2.0,
                       (edge.Reference, b, a)))
    return result


def extent(window, view):
    box = window.get_BoundingBox(view)
    if box is None:
        return None
    right = view.RightDirection
    values = [box.Transform.OfPoint(type(box.Min)(x, y, box.Min.Z)).DotProduct(right)
              for x in (box.Min.X, box.Max.X) for y in (box.Min.Y, box.Max.Y)]
    return min(values), max(values)


def height_z(doc, window, parameter):
    level = doc.GetElement(window.LevelId)
    value = window.get_Parameter(parameter)
    if level is None or value is None or not value.HasValue:
        return None
    return level.ProjectElevation + value.AsDouble()


def ask_settings(types):
    """Show settings, restoring the last accepted setup from pyRevit config."""
    import importlib
    import qol_wpf
    from pyrevit import script
    from System.Windows.Controls import Button
    from System.Windows.Markup import XamlReader
    from System.Windows.Media import Color, SolidColorBrush

    importlib.reload(qol_wpf)

    # pyRevit stores these values in this command's user configuration section.
    config = script.get_config()

    def saved(key, default):
        try:
            return config.get_option(key, default)
        except Exception:
            try:
                return getattr(config, key)
            except Exception:
                return default

    try:
        saved_length = float(str(saved("leader_length", 10.0)).replace(",", "."))
        if saved_length <= 0:
            saved_length = 10.0
    except Exception:
        saved_length = 10.0

    saved_side = 1 if int(saved("leader_side", 1)) >= 0 else -1
    saved_head = bool(saved("head", True))
    saved_sill = bool(saved("sill", True))
    saved_leader = bool(saved("leader", True))
    saved_shoulder = bool(saved("shoulder", True))
    saved_type_name = saved("spot_type_name", None)

    window = XamlReader.Parse(u"""
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Window Spots" Width="380" SizeToContent="Height" ResizeMode="NoResize"
        WindowStartupLocation="CenterScreen"
        FontFamily="Segoe UI" FontSize="13" UseLayoutRounding="True">
  <Window.Resources>
""" + qol_wpf.PILL_STYLE + u"""
  </Window.Resources>
  <StackPanel Margin="20">
    <CheckBox x:Name="Head" Content="Head height" IsChecked="True"/>
    <CheckBox x:Name="Sill" Content="Sill height" IsChecked="True" Margin="0,6,0,0"/>
    <CheckBox x:Name="Leader" Content="Leader" IsChecked="True" Margin="0,14,0,0"/>
    <CheckBox x:Name="Shoulder" Content="Leader shoulder" IsChecked="True" Margin="0,6,0,0"/>
    <TextBlock Text="Leader side" Margin="0,14,0,6"/>
    <StackPanel Orientation="Horizontal">
      <RadioButton x:Name="Right" Content="Right" IsChecked="True" Margin="0,0,20,0"/>
      <RadioButton x:Name="Left" Content="Left"/>
    </StackPanel>
    <TextBlock Text="Leader length (mm on paper)" Margin="0,14,0,6"/>
    <TextBox x:Name="Length" Text="10"/>
    <TextBlock Text="Spot elevation type" Margin="0,14,0,6"/>
    <ListBox x:Name="Types" Height="140"/>
    <StackPanel x:Name="Buttons" Orientation="Horizontal"
                HorizontalAlignment="Right" Margin="0,16,0,0"/>
  </StackPanel>
</Window>""")

    palette = qol_ui.GRAPHITE

    def brush(name):
        return SolidColorBrush(Color.FromRgb(*palette[name]))

    # Fluent needs .NET 9+; on older Revit builds apply_theme returns False and
    # the window keeps the explicit palette colours set below.
    qol_wpf.apply_theme(window, palette["accent"], palette["text"])
    qol_wpf.own(window)
    qol_wpf.fit_window(window)
    find = window.FindName
    window.Background, window.Foreground = brush("bg"), brush("text")
    for name in ("Head", "Sill", "Leader", "Shoulder", "Right", "Left"):
        find(name).Foreground = brush("text")
    for name in ("Length", "Types"):
        find(name).Background, find(name).Foreground = brush("field"), brush("text")

    for name, _ in types:
        find("Types").Items.Add(name)

    # Restore the previous type by its name; ElementIds are not portable
    # between different Revit projects.
    selected_type = 0
    if saved_type_name:
        for index, (name, _) in enumerate(types):
            if name == saved_type_name:
                selected_type = index
                break
    find("Types").SelectedIndex = selected_type

    find("Head").IsChecked = saved_head
    find("Sill").IsChecked = saved_sill
    find("Leader").IsChecked = saved_leader
    find("Shoulder").IsChecked = saved_shoulder
    find("Right").IsChecked = saved_side > 0
    find("Left").IsChecked = saved_side < 0
    find("Length").Text = str(saved_length).rstrip("0").rstrip(".") if "." in str(saved_length) else str(saved_length)

    def update_leader_controls(sender=None, args=None):
        enabled = bool(find("Leader").IsChecked)
        for name in ("Shoulder", "Right", "Left", "Length"):
            find(name).IsEnabled = enabled

    find("Leader").Checked += update_leader_controls
    find("Leader").Unchecked += update_leader_controls
    update_leader_controls()

    answer = {"value": None}

    def accept(sender, args):
        try:
            length = float(find("Length").Text.strip().replace(",", "."))
        except ValueError:
            length = 0.0

        head = bool(find("Head").IsChecked)
        sill = bool(find("Sill").IsChecked)
        leader = bool(find("Leader").IsChecked)
        shoulder_selected = bool(find("Shoulder").IsChecked)
        shoulder = shoulder_selected if leader else False
        type_index = find("Types").SelectedIndex

        if not (head or sill) or type_index < 0:
            qol_ui.message("Tick head or sill and select a spot elevation type.", TITLE)
            return
        if leader and length <= 0:
            qol_ui.message("Enter a leader length above 0.", TITLE)
            return
        if length <= 0:
            length = saved_length

        type_name, type_id = types[type_index]
        side = 1 if find("Right").IsChecked else -1
        answer["value"] = {
            "head": head,
            "sill": sill,
            "leader": leader,
            "shoulder": shoulder,
            "length": length,
            "side": side,
            "type": type_id,
        }

        # Remember only an explicitly accepted setup. This is per pyRevit
        # command/user profile, not stored in the Revit project.
        try:
            config.set_option("head", head)
            config.set_option("sill", sill)
            config.set_option("leader", leader)
            config.set_option("shoulder", shoulder_selected)
            config.set_option("leader_length", length)
            config.set_option("leader_side", side)
            config.set_option("spot_type_name", type_name)
            script.save_config()
        except Exception as error:
            # The annotation operation can still proceed if config writing fails.
            qol_ui.message("Settings were applied, but could not be saved:\n{}".format(error), TITLE)

        window.Close()

    def cancel(sender, args):
        window.Close()

    for caption, role, handler in (("Cancel", "refuse", cancel),
                                   ("Apply", "approve", accept)):
        button = Button()
        button.Content = caption
        button.Style = window.FindResource("Pill")
        button.Background = brush(role)
        button.BorderBrush = brush(role + "_border")
        button.IsDefault = role == "approve"
        button.IsCancel = role == "refuse"
        button.Click += handler
        find("Buttons").Children.Add(button)

    window.ShowDialog()
    return answer["value"]


def point_at_right_coordinate(point, view, target_s):
    """Move a point horizontally in the view while preserving height/depth."""
    right = view.RightDirection
    current_s = point.DotProduct(right)
    return point.Add(right.Multiply(target_s - current_s))


def place(doc, view, candidates, settings, vertical, span):
    """Place a spot with a consistent text column and an inward-facing shoulder.

    Head spots step down from the measured edge; sill spots step up. The
    leader end's horizontal coordinate is derived from the window extents,
    not from each geometry edge, so head and sill annotations line up exactly.
    """
    side = settings["side"]
    up = view.UpDirection

    if settings["leader"]:
        step = settings["length"] / 304.8 * view.Scale
        # All spots for this window use the same end coordinate along the
        # view's horizontal axis, even when the selected reference edges differ.
        target_s = span[1] + step if side > 0 else span[0] - step
        shoulder_offset = SHOULDER_OFFSET_MM / 304.8 * view.Scale

    for reference, right_end, left_end in candidates:
        origin = right_end if side > 0 else left_end

        if settings["leader"]:
            # Horizontal leader run to a consistent alignment column.
            bend = point_at_right_coordinate(origin, view, target_s)

            if settings["shoulder"]:
                # The short final segment points inward: head labels step down,
                # while sill labels step up. It is vertical in the view, so it
                # does not rotate the horizontal text/leader run.
                end = bend.Add(up.Multiply(vertical * shoulder_offset))
            else:
                end = bend
        else:
            bend = origin
            end = origin

        sub = SubTransaction(doc)
        try:
            sub.Start()
            spot = doc.Create.NewSpotElevation(
                view, reference, origin, bend, end, origin, settings["leader"])
            if spot is None:
                raise Exception("Revit did not create the spot elevation.")
            spot.ChangeTypeId(settings["type"])
            if settings["leader"]:
                spot.LeaderHasShoulder = settings["shoulder"]
                if settings["shoulder"]:
                    # Enforce the calculated elbow and endpoint after enabling
                    # the shoulder. These SpotDimension properties are exposed
                    # by the Revit API and keep the annotation positions exact.
                    spot.LeaderShoulderPosition = bend
                    spot.LeaderEndPosition = end
            if sub.Commit() != TransactionStatus.Committed:
                raise Exception("Revit did not commit the spot elevation.")
            return True
        except Exception:
            # Discard a half-made spot and try the next candidate edge.
            try:
                if sub.GetStatus() == TransactionStatus.Started:
                    sub.RollBack()
            except Exception:
                pass
    return False


def main():
    uidoc = __revit__.ActiveUIDocument
    doc = uidoc.Document
    view = doc.ActiveView
    if view.ViewType not in (ViewType.Elevation, ViewType.Section, ViewType.Detail):
        qol_ui.message("Open an elevation or section view first.", TITLE)
        return

    types = sorted(
        ((t.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString(), t.Id)
         for t in FilteredElementCollector(doc).OfClass(DimensionType)
         if t.StyleType == DimensionStyleType.SpotElevation),
        key=lambda t: t[0])
    if not types:
        qol_ui.message("The project has no spot elevation types.", TITLE)
        return

    windows = get_windows(uidoc, doc)
    if not windows:
        return
    settings = ask_settings(types)
    if settings is None:
        return

    wanted = []
    if settings["head"]:
        # Place the head annotation just below the head reference.
        wanted.append(("head", BuiltInParameter.INSTANCE_HEAD_HEIGHT_PARAM, -1))
    if settings["sill"]:
        # Place the sill annotation just above the sill reference.
        wanted.append(("sill", BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM, 1))

    placed, problems, wall_edges = 0, [], {}
    transaction = Transaction(doc, TITLE)
    transaction.Start()
    try:
        for window in windows:
            label = u"{} (id {})".format(window.Name, window.Id.Value)
            span = extent(window, view)
            if span is None:
                problems.append(label + ": not visible in this view")
                continue
            # A frontal-facing check is useful in elevations, but it rejects
            # windows viewed in profile or cut by a section plane.
            if (view.ViewType == ViewType.Elevation and
                    abs(window.FacingOrientation.DotProduct(view.ViewDirection)) < 0.99):
                problems.append(label + ": not facing this view")
                continue
            sources = []
            host = window.Host
            if host is not None:
                if host.Id.Value not in wall_edges:
                    wall_edges[host.Id.Value] = horizontal_edges(host, view)
                sources.append(wall_edges[host.Id.Value])   # rough opening first
            sources.append(horizontal_edges(window, view))  # then the family
            for name, parameter, vertical in wanted:
                z = height_z(doc, window, parameter)
                done = z is not None and any(
                    place(doc, view, choose_edges(edges, z, *span), settings, vertical, span)
                    for edges in sources)
                if done:
                    placed += 1
                else:
                    problems.append(u"{}: no edge found at {} height".format(label, name))
        status = transaction.Commit()
        if status != TransactionStatus.Committed:
            raise Exception("Revit did not commit the spot elevations (status: {}).".format(status))
    except Exception:
        try:
            if transaction.GetStatus() == TransactionStatus.Started:
                transaction.RollBack()
        except Exception:
            pass
        raise

    text = "Placed {} spot elevation(s).".format(placed)
    if problems:
        text += "\n\nSkipped:\n" + "\n".join(problems[:20])
        if len(problems) > 20:
            text += "\n... and {} more".format(len(problems) - 20)
    qol_ui.message(text, TITLE)


try:
    main()
except Exception as error:
    # pressing Esc while picking is not an error
    if "OperationCanceled" not in type(error).__name__ \
            and "aborted the pick" not in str(error):
        qol_ui.message("Window Spots failed:\n{}".format(error), TITLE)
