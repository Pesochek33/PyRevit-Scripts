#! python3
# -*- coding: utf-8 -*-
"""Pick family types from a list and number or set their Type Marks."""

import re

import clr
clr.AddReference("RevitAPI")
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

from Autodesk.Revit.DB import (BuiltInParameter, CategoryType, ElementType,
                              FilteredElementCollector, StorageType, Transaction)

import qol_ui

TITLE = "Type Marks"
NONE = "(none)"
ALL = "All categories"
NUMBERED = "Number by size (base.1, base.2 ...)"
SAME = "Same mark for all"
NO_PATTERN = re.compile(r"(?<![A-Za-z])NO(?![A-Za-z])", re.IGNORECASE)


# ---------- numbering logic ----------
def number_types(rows, base):
    """rows: dicts with 'category', 'fire', 'width', 'height' (mm or None), 'name'.

    Order: category, without NO first, width, height. Fire rating does not
    change the number. Types with no size at all get one number each.
    """
    def key(r):
        w, h = r["width"], r["height"]
        unsized = w is None and h is None
        return (r["category"], bool(NO_PATTERN.search(r["fire"])),
                unsized, w or 0, h or 0, r["name"] if unsized else "")

    ordered = sorted(rows, key=lambda r: (key(r), r["fire"], r["name"]))
    index, last = 0, None
    for r in ordered:
        if key(r) != last:
            index, last = index + 1, key(r)
        r["mark"] = "{}.{}".format(base, index)
    return ordered


def matches(row, words, category):
    if category != ALL and row["category"] != category:
        return False
    text = u"{} {} {}".format(row["category"], row["name"], row["old"]).lower()
    return all(word in text for word in words)


# ---------- Revit helpers ----------
def text_of(param):
    if param is None:
        return ""
    if param.StorageType == StorageType.String:
        return param.AsString() or ""
    return param.AsValueString() or ""


def mm(param):
    if param is None or param.StorageType != StorageType.Double or not param.HasValue:
        return None
    return int(round(param.AsDouble() * 304.8))


def read_value(symbol, instances, name, getter):
    """Value from the type, else from its instances if they all agree."""
    if name == NONE:
        return getter(None)
    param = symbol.LookupParameter(name)
    if param is not None:
        return getter(param)
    values = set(getter(e.LookupParameter(name)) for e in instances)
    if len(values) > 1:
        raise ValueError("instances have different '{}' values".format(name))
    return values.pop() if values else getter(None)


def collect_rows(doc, selected_ids):
    """Every model type with an editable Type Mark, placed or not."""
    preselected = set()
    for eid in selected_ids:
        element = doc.GetElement(eid)
        if element is None:
            continue
        type_id = eid if isinstance(element, ElementType) else element.GetTypeId()
        preselected.add(type_id.Value)

    symbols = []
    for symbol in FilteredElementCollector(doc).WhereElementIsElementType():
        category = symbol.Category
        if category is None or category.CategoryType != CategoryType.Model:
            continue
        param = symbol.get_Parameter(BuiltInParameter.ALL_MODEL_TYPE_MARK)
        if param is None or param.IsReadOnly:
            continue
        symbols.append((symbol, category, param))

    # Only keep instances whose type is actually listed in the window.
    wanted = set(symbol.Id.Value for symbol, _, _ in symbols)
    instances = {}
    if wanted:
        for element in FilteredElementCollector(doc).WhereElementIsNotElementType():
            try:
                type_key = element.GetTypeId().Value
            except Exception:
                continue
            if type_key in wanted:
                instances.setdefault(type_key, []).append(element)

    rows = []
    for symbol, category, param in symbols:
        type_name = text_of(symbol.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM))
        rows.append({
            "symbol": symbol, "param": param, "old": text_of(param),
            "category": category.Name,
            "name": u"{} : {}".format(symbol.FamilyName, type_name),
            "instances": instances.get(symbol.Id.Value, []),
            "checked": symbol.Id.Value in preselected,
        })
    rows.sort(key=lambda r: (r["category"], r["name"]))
    return rows


# ---------- window ----------
XAML = u"""
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Type Marks" Width="1040" Height="720" MinWidth="900" MinHeight="520"
        WindowStartupLocation="CenterScreen"
        FontFamily="Segoe UI" FontSize="13" UseLayoutRounding="True"
        TextOptions.TextFormattingMode="Display"
        TextOptions.TextRenderingMode="ClearType">
  <Window.Resources>
@PILL@
  </Window.Resources>
  <DockPanel>
    <Border x:Name="Footer" DockPanel.Dock="Bottom" Padding="16,10">
      <DockPanel>
        <StackPanel x:Name="Buttons" DockPanel.Dock="Right" Orientation="Horizontal"/>
        <TextBlock x:Name="Status" VerticalAlignment="Center" TextWrapping="Wrap"/>
      </DockPanel>
    </Border>
    <Border DockPanel.Dock="Right" Width="270" Padding="0,16,16,16">
      <StackPanel>
        <TextBlock Text="Mode" Margin="0,0,0,4"/>
        <ComboBox x:Name="Mode"/>
        <TextBlock Text="Type mark (or base)" Margin="0,12,0,4"/>
        <TextBox x:Name="Mark"/>
        <StackPanel x:Name="Sorting">
          <TextBlock Text="Fire resistance parameter" Margin="0,12,0,4"/>
          <ComboBox x:Name="Fire"/>
          <TextBlock Text="Width parameter" Margin="0,12,0,4"/>
          <ComboBox x:Name="Width"/>
          <TextBlock Text="Height parameter" Margin="0,12,0,4"/>
          <ComboBox x:Name="Height"/>
        </StackPanel>
      </StackPanel>
    </Border>
    <DockPanel Margin="16">
      <Grid DockPanel.Dock="Top">
        <Grid.ColumnDefinitions>
          <ColumnDefinition Width="*"/><ColumnDefinition Width="220"/>
        </Grid.ColumnDefinitions>
        <TextBox x:Name="Search" ToolTip="Search: all words, any order"/>
        <TextBlock x:Name="Hint" Text="Search family, type or mark" Margin="12,0"
                   VerticalAlignment="Center" IsHitTestVisible="False" Opacity="0.55"/>
        <ComboBox x:Name="Category" Grid.Column="1" Margin="8,0,0,0"/>
      </Grid>
      <WrapPanel DockPanel.Dock="Top" Margin="0,10">
        <Button x:Name="CheckShown" Content="Tick all shown" Margin="0,0,8,0"/>
        <Button x:Name="ClearShown" Content="Untick all shown" Margin="0,0,16,0"/>
        <CheckBox x:Name="Placed" Content="Placed types only" IsChecked="True"
                  Margin="0,0,16,0"/>
        <CheckBox x:Name="Ticked" Content="Show ticked only"/>
      </WrapPanel>
      <DockPanel DockPanel.Dock="Top" Margin="34,0,0,4">
        <TextBlock Text="Category" Width="130" FontWeight="SemiBold"/>
        <TextBlock Text="Family : Type" Width="340" FontWeight="SemiBold"/>
        <TextBlock Text="Current" Width="80" FontWeight="SemiBold"/>
        <TextBlock Text="New" FontWeight="SemiBold"/>
      </DockPanel>
      <ListBox x:Name="Types"/>
    </DockPanel>
  </DockPanel>
</Window>"""


def show_window(rows):
    """Return the rows to write (each with 'mark'), or None if cancelled."""
    import importlib
    import qol_wpf
    importlib.reload(qol_wpf)      # CPython may still hold an older copy
    from System.Windows import TextTrimming, Visibility
    from System.Windows.Controls import (Button, CheckBox, ListBoxItem,
                                         Orientation, StackPanel, TextBlock)
    from System.Windows.Markup import XamlReader
    from System.Windows.Media import Color, SolidColorBrush

    palette = qol_ui.GRAPHITE
    window = XamlReader.Parse(qol_wpf.themed_xaml(
        XAML.replace("@PILL@", qol_wpf.PILL_STYLE), palette))

    def brush(name):
        return SolidColorBrush(Color.FromRgb(*palette[name]))

    qol_wpf.apply_theme(window, palette["accent"], palette["text"])
    window.Background, window.Foreground = brush("bg"), brush("text")
    qol_wpf.own(window)
    qol_wpf.fit_window(window)
    find = window.FindName
    find("Footer").Background = brush("footer")
    answer = {"rows": None}
    state = {"busy": True}

    def safe(handler):
        def wrapped(sender, args):
            if state["busy"]:
                return
            try:
                handler()
            except Exception as error:
                find("Status").Text = u"Error: {}".format(error)
        return wrapped

    def fill(combo, items, selected):
        for item in items:
            combo.Items.Add(item)
        combo.SelectedItem = selected

    names = set()
    for row in rows:
        for element in [row["symbol"]] + row["instances"][:1]:
            names.update(p.Definition.Name for p in element.Parameters)
    names = sorted(names)

    def default(*candidates):
        for candidate in candidates:
            for name in names:
                if name.lower() == candidate.lower():
                    return name
        return NONE

    fill(find("Mode"), [NUMBERED, SAME], NUMBERED)
    fill(find("Fire"), [NONE] + names, default("Fire Rating", "Fire Resistance"))
    fill(find("Width"), [NONE] + names, default("Width"))
    fill(find("Height"), [NONE] + names, default("Height"))
    fill(find("Category"), [ALL] + sorted(set(r["category"] for r in rows)), ALL)

    def cell(text, width=None):
        block = TextBlock()
        block.Text = text
        block.TextTrimming = TextTrimming.CharacterEllipsis
        if width:
            block.Width = width
        return block

    def build_item(row):
        line = StackPanel()
        line.Orientation = Orientation.Horizontal
        row["new_cell"] = cell(u"")
        row["new_cell"].Foreground = brush("accent")
        name = cell(row["name"], 340)
        name.ToolTip = row["name"]
        for part in (cell(row["category"], 130), name, cell(row["old"], 80),
                     row["new_cell"]):
            line.Children.Add(part)
        box = CheckBox()
        box.Content = line
        box.IsChecked = row["checked"]

        def toggled(sender, args):
            row["checked"] = bool(sender.IsChecked)
            safe(recalculate)(sender, args)

        box.Checked += toggled
        box.Unchecked += toggled
        item = ListBoxItem()
        item.Content = box
        row["box"], row["item"] = box, item

    def shown_rows():
        words = find("Search").Text.lower().split()
        category = str(find("Category").SelectedItem)
        placed = bool(find("Placed").IsChecked)
        ticked = bool(find("Ticked").IsChecked)
        return [r for r in rows
                if matches(r, words, category)
                and (r["checked"] or not ticked)
                and (r["checked"] or r["instances"] or not placed)]

    def refresh_list():
        find("Hint").Visibility = (Visibility.Collapsed if find("Search").Text
                                   else Visibility.Visible)
        items = find("Types").Items
        items.Clear()
        for row in shown_rows():
            items.Add(row["item"])

    def recalculate():
        same = str(find("Mode").SelectedItem) == SAME
        find("Sorting").Visibility = (Visibility.Collapsed if same
                                      else Visibility.Visible)
        value = find("Mark").Text.strip()
        chosen, problems = [], []
        for row in rows:
            row["new_cell"].Text = u""
            row.pop("mark", None)
            if not row["checked"]:
                continue
            chosen.append(row)
            if same:
                row["mark"] = value
                continue
            try:
                args = (row["symbol"], row["instances"])
                row["fire"] = read_value(*args, str(find("Fire").SelectedItem),
                                         text_of).strip()
                row["width"] = read_value(*args, str(find("Width").SelectedItem), mm)
                row["height"] = read_value(*args, str(find("Height").SelectedItem), mm)
            except ValueError as error:
                problems.append(u"{}: {}".format(row["name"], error))
                row["new_cell"].Text = u"?"

        # any unreadable type would shift the numbers, so show none
        if value and not problems:
            if not same:
                number_types(chosen, value.rstrip("."))
            for row in chosen:
                row["new_cell"].Text = row["mark"]

        ready = bool(chosen and value and not problems)
        state["apply"].IsEnabled = ready
        state["apply"].Opacity = 1.0 if ready else 0.45
        find("Status").Text = (problems[0] if problems else
                               u"{} type(s) ticked".format(len(chosen)))

    def set_shown(checked):
        shown = shown_rows()
        state["busy"] = True
        for row in shown:
            row["checked"] = checked
            row["box"].IsChecked = checked
        state["busy"] = False
        refresh_list()
        recalculate()

    def apply(sender, args):
        answer["rows"] = [r for r in rows if r["checked"]]
        window.Close()

    def cancel(sender, args):
        window.Close()

    for caption, role, handler in (("Cancel", "refuse", cancel),
                                   ("Apply", "approve", apply)):
        button = Button()
        button.Content = caption
        button.Style = window.FindResource("Pill")
        button.Background = brush(role)
        button.BorderBrush = brush(role + "_border")
        button.IsDefault = role == "approve"
        button.IsCancel = role == "refuse"
        button.Click += handler
        find("Buttons").Children.Add(button)
        if role == "approve":
            state["apply"] = button

    for row in rows:
        build_item(row)

    find("Search").TextChanged += safe(refresh_list)
    find("Category").SelectionChanged += safe(refresh_list)
    for name in ("Placed", "Ticked"):
        find(name).Checked += safe(refresh_list)
        find(name).Unchecked += safe(refresh_list)
    for name in ("Mode", "Fire", "Width", "Height"):
        find(name).SelectionChanged += safe(recalculate)
    find("Mark").TextChanged += safe(recalculate)
    find("CheckShown").Click += safe(lambda: set_shown(True))
    find("ClearShown").Click += safe(lambda: set_shown(False))

    state["busy"] = False
    refresh_list()
    recalculate()
    window.ShowDialog()
    return answer["rows"]


# ---------- main ----------
def main():
    uidoc = __revit__.ActiveUIDocument
    doc = uidoc.Document

    rows = collect_rows(doc, uidoc.Selection.GetElementIds())
    if not rows:
        qol_ui.message("No model types with an editable Type Mark were found.", TITLE)
        return

    chosen = show_window(rows)
    if not chosen:
        return

    transaction = Transaction(doc, TITLE)
    transaction.Start()
    try:
        for row in chosen:
            row["param"].Set(row["mark"])
        transaction.Commit()
    except Exception:
        transaction.RollBack()
        raise
    qol_ui.message("Type Mark set on {} type(s).".format(len(chosen)), TITLE)


try:
    main()
except Exception as error:
    qol_ui.message("Type Marks failed:\n{}".format(error), TITLE)
