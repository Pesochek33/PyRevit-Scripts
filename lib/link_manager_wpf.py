# -*- coding: utf-8 -*-
"""WPF Fluent (dark) window for Link Manager.

Only the window lives here. Queueing, summaries and Apply stay in script.py:
this module puts WPF objects with the same small interface (Text, Checked,
Enabled, set_items ...) under the names script.py's functions already use.
"""

import clr
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

from System import TimeSpan
from System.Diagnostics import Process
from System.Windows import (CornerRadius, SystemParameters,
                            Thickness, VerticalAlignment, Visibility)
from System.Windows.Controls import (Border, Button, CheckBox, ListBoxItem,
                                     Orientation, SelectionMode, StackPanel,
                                     TextBlock)
from System.Windows.Input import Key
from System.Windows.Interop import WindowInteropHelper
from System.Windows.Markup import XamlReader
from System.Windows.Media import Color, Geometry, SolidColorBrush
from System.Windows.Shapes import Path, Rectangle
from System.Windows.Threading import DispatcherTimer

import qol_ui
import qol_wpf

# Names in script.py that are replaced while this window is open.
REPLACED = ("link_list", "link_view_combo", "set_link_view_button",
            "reset_instance_override_button", "status_label", "pending_label",
            "link_view_search", "link_filter", "link_search", "link_combo",
            "show_hidden_links_checkbox", "all_links_check",
            "transfer_linked_check", "copy_hidden_check", "summary_box",
            "queue_copy_button", "clear_copy_button", "picker_vis",
            "source_picker", "picker_copy")

XAML = u"""
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Width="1280" Height="840" MinWidth="1100" MinHeight="700"
        WindowStartupLocation="CenterScreen"
        FontFamily="Segoe UI" FontSize="13" UseLayoutRounding="True"
        TextOptions.TextFormattingMode="Display"
        TextOptions.TextRenderingMode="ClearType">
  <Window.Resources>
@PILL@
    <Style x:Key="Nav" TargetType="RadioButton">
      <Setter Property="Foreground" Value="#D3C6AA"/>
      <Setter Property="Height" Value="56"/>
      <Setter Property="Margin" Value="3"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="RadioButton">
            <Border x:Name="Face" CornerRadius="8" BorderThickness="2"
                    Background="#3D484D" BorderBrush="#475258">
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
    <Style x:Key="Row" TargetType="ListBoxItem">
      <Setter Property="Background" Value="Transparent"/>
      <Setter Property="Foreground" Value="#D3C6AA"/>
      <!-- Leave room on the right so the overlay scrollbar never covers the row. -->
      <Setter Property="Margin" Value="2,1,18,1"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="ListBoxItem">
            <Border x:Name="Face" CornerRadius="5" BorderThickness="1.5" Padding="6,3"
                    BorderBrush="Transparent" Background="{TemplateBinding Background}">
              <ContentPresenter/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="Face" Property="BorderBrush" Value="#56656A"/>
              </Trigger>
              <Trigger Property="IsSelected" Value="True">
                <Setter TargetName="Face" Property="BorderBrush" Value="#A7C080"/>
                <Setter TargetName="Face" Property="Background" Value="#3B4A40"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
  </Window.Resources>
  <DockPanel>
    <Border x:Name="Footer" DockPanel.Dock="Bottom" Padding="16,10" Background="#2F383D">
      <DockPanel>
        <StackPanel x:Name="Buttons" DockPanel.Dock="Right" Orientation="Horizontal"
                    VerticalAlignment="Center"/>
        <StackPanel Margin="0,0,16,0">
          <TextBlock x:Name="Status" TextWrapping="Wrap" Foreground="#9DA9A0"/>
          <TextBlock x:Name="Pending" FontWeight="Bold" Margin="0,4,0,0"/>
        </StackPanel>
      </DockPanel>
    </Border>
    <Border DockPanel.Dock="Left" Width="128" Background="#333C43" Padding="6,12">
      <StackPanel>
        <RadioButton x:Name="NavVis" GroupName="page" IsChecked="True"
                     Style="{StaticResource Nav}" Content="Visibility"/>
        <RadioButton x:Name="NavCopy" GroupName="page"
                     Style="{StaticResource Nav}" Content="Transfer"/>
      </StackPanel>
    </Border>
    <Grid Margin="12">
      <Grid x:Name="VisPage">
        <Grid.ColumnDefinitions>
          <ColumnDefinition Width="380"/>
          <ColumnDefinition Width="12"/>
          <ColumnDefinition Width="*"/>
        </Grid.ColumnDefinitions>
        <ContentControl x:Name="ViewsHost" Focusable="False"/>
        <Grid Grid.Column="2">
          <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/><RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/><RowDefinition Height="Auto"/>
          </Grid.RowDefinitions>
          <TextBlock TextWrapping="Wrap" Foreground="#9DA9A0"
                     Text="Select views on the left. Tick a box to make a link visible in them (a square means they differ). Expand a link to set one instance on its own."/>
          <DockPanel Grid.Row="1" Margin="0,8">
            <CheckBox x:Name="ShowHidden" DockPanel.Dock="Left" IsChecked="True"
                      Content="Show links hidden in ALL target views"/>
            <TextBox x:Name="LinkFilter" DockPanel.Dock="Right" Width="240"/>
            <TextBlock Text="Filter links:" HorizontalAlignment="Right"
                       VerticalAlignment="Center" Margin="0,0,8,0"/>
          </DockPanel>
          <ListBox x:Name="Links" Grid.Row="2" SelectionMode="Extended"/>
          <StackPanel Grid.Row="3" Margin="0,10,0,0">
            <TextBlock FontWeight="SemiBold" TextWrapping="Wrap"
                       Text="Source view from the linked RVT, for the selected link / instance rows"/>
            <TextBlock Text="Search linked views (all words, any order):" Margin="0,6,0,4"/>
            <TextBox x:Name="ViewSearch"/>
            <DockPanel Margin="0,8,0,0">
              <Button x:Name="SetView" DockPanel.Dock="Right" Content="Set for target views" Margin="8,0,0,0"/>
              <Button x:Name="Inherit" DockPanel.Dock="Right" Content="Inherit from type" Margin="8,0,0,0"/>
              <ComboBox x:Name="LinkView"/>
            </DockPanel>
            <WrapPanel Margin="0,10,0,0">
              <Button x:Name="ShowAll" Content="Show All" Margin="0,0,8,0"/>
              <Button x:Name="HideAll" Content="Hide All" Margin="0,0,8,0"/>
              <Button x:Name="KeepTicked" Content="Keep Ticked Only" Margin="0,0,8,0"/>
              <Button x:Name="ResetQueued" Content="Reset queued changes"/>
            </WrapPanel>
          </StackPanel>
        </Grid>
      </Grid>
      <Grid x:Name="CopyPage" Visibility="Collapsed">
        <Grid.ColumnDefinitions>
          <ColumnDefinition Width="*"/><ColumnDefinition Width="12"/><ColumnDefinition Width="*"/>
        </Grid.ColumnDefinitions>
        <Grid.RowDefinitions>
          <RowDefinition Height="2*"/><RowDefinition Height="Auto"/>
          <RowDefinition Height="*" MinHeight="90"/><RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <ContentControl x:Name="SourceHost" Focusable="False"/>
        <ContentControl x:Name="TargetHost" Grid.Column="2" Focusable="False"/>
        <StackPanel Grid.Row="1" Margin="0,10">
          <TextBlock Text="Search linked RVT files:" Margin="0,0,0,4"/>
          <TextBox x:Name="FileSearch"/>
          <ComboBox x:Name="LinkFile" Margin="0,6"/>
          <CheckBox x:Name="AllLinks" Content="Transfer ALL linked RVTs"/>
        </StackPanel>
        <StackPanel Grid.Row="1" Grid.Column="2" Margin="0,30,0,0">
          <CheckBox x:Name="TransferView" Content="Transfer the linked view / display mode too"/>
          <CheckBox x:Name="CopyHidden" Content="Also transfer the link's hidden / visible state"/>
        </StackPanel>
        <TextBox x:Name="Summary" Grid.Row="2" Grid.ColumnSpan="3" IsReadOnly="True"
                 TextWrapping="Wrap" AcceptsReturn="True"
                 VerticalScrollBarVisibility="Auto" VerticalContentAlignment="Top"/>
        <StackPanel Grid.Row="3" Grid.ColumnSpan="3" Orientation="Horizontal"
                    HorizontalAlignment="Right" Margin="0,8,0,0">
          <Button x:Name="QueueCopy" Content="Queue Transfer" Width="200"/>
          <Button x:Name="ClearCopy" Content="Clear Queue" Width="160" Margin="8,0,0,0"/>
        </StackPanel>
      </Grid>
    </Grid>
  </DockPanel>
</Window>
""".replace("@PILL@", qol_wpf.PILL_STYLE)

# A titled list with a search box and two buttons, used for the view lists.
PICKER = u"""
<GroupBox xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
          xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml">
  <DockPanel>
    <DockPanel DockPanel.Dock="Top" Margin="0,0,0,6">
      <StackPanel x:Name="Actions" DockPanel.Dock="Right" Orientation="Horizontal">
        <Button x:Name="All" Margin="6,0,0,0"/>
        <Button x:Name="Clear" Content="Clear" Margin="6,0,0,0"/>
      </StackPanel>
      <TextBox x:Name="Search"/>
    </DockPanel>
    <TextBlock x:Name="Legend" DockPanel.Dock="Bottom" Foreground="#9DA9A0" Margin="0,6,0,0"/>
    <ListBox x:Name="Rows"/>
  </DockPanel>
</GroupBox>
"""


def _brush(rgb):
    return SolidColorBrush(Color.FromRgb(rgb[0], rgb[1], rgb[2]))


def _safe(handler):
    """An error escaping a WPF event can take Revit down, so report it instead."""
    def wrapped(sender, args):
        try:
            handler(sender, args)
        except Exception as error:
            print("Link Manager window: {}".format(error))
    return wrapped


class _Proxy(object):
    """A WPF control under the property names script.py already uses."""

    def __init__(self, control):
        self.control = control

    Text = property(lambda s: s.control.Text,
                    lambda s, v: setattr(s.control, "Text", v))
    Enabled = property(lambda s: s.control.IsEnabled,
                       lambda s, v: setattr(s.control, "IsEnabled", bool(v)))
    Checked = property(lambda s: bool(s.control.IsChecked),
                       lambda s, v: setattr(s.control, "IsChecked", bool(v)))
    SelectedIndex = property(lambda s: s.control.SelectedIndex,
                             lambda s, v: setattr(s.control, "SelectedIndex", v))
    SelectedItem = property(lambda s: s.control.SelectedItem)
    Items = property(lambda s: s.control.Items)


def _row(window, content):
    item = ListBoxItem()
    item.Style = window.FindResource("Row")
    item.Content = content
    return item


def _words(value):
    block = TextBlock()
    block.Text = value
    block.VerticalAlignment = VerticalAlignment.Center
    return block


def _selected(rows):
    return [i for i, item in enumerate(rows) if item.IsSelected]


class _RowHandle(object):
    def __init__(self, item):
        self.item = item

    Selected = property(lambda s: s.item.IsSelected,
                        lambda s, v: setattr(s.item, "IsSelected", bool(v)))


class CheckList(object):
    """Links (and their instances) with three-state tick boxes.
    Only the box ticks; clicking a name selects (Ctrl/Shift for several)."""

    def __init__(self, window, box, on_change, on_expand, on_select):
        self.window, self.box = window, box
        self.on_change, self.on_expand, self.on_select = on_change, on_expand, on_select
        self.rows, self.states, self.expanders, self.glyphs = [], [], [], []
        self.prior_selection = []
        self.loading = False
        self.Items = []
        self.lv = self                  # script.py uses link_list.lv.Items[i]
        box.SelectionChanged += _safe(self._selection)
        box.PreviewKeyDown += _safe(self._key)

    def set_items(self, entries):
        self.loading = True
        self.box.Items.Clear()
        self.rows, self.glyphs, self.Items = [], [], []
        self.states = [int(e[1]) for e in entries]
        self.expanders = [e[3] if len(e) > 3 else None for e in entries]
        tree = any(x is not None for x in self.expanders)
        for index, entry in enumerate(entries):
            line = StackPanel()
            line.Orientation = Orientation.Horizontal
            level = int(entry[2]) if len(entry) > 2 else 0
            if tree:
                arrow = _words(u"" if entry[3] is None
                               else u"\u25be" if entry[3] else u"\u25b8")
                arrow.Width = 18
                arrow.Margin = Thickness(level * 20, 0, 0, 0)
                arrow.Background = _brush((0, 0, 0))
                arrow.Background.Opacity = 0.0       # clickable, invisible
                arrow.MouseLeftButtonDown += _safe(self._arrow(index))
                line.Children.Add(arrow)
            glyph = Border()
            # Even size + whole-pixel 2px border keeps every tick box crisp
            # and identical; 17 px with a 1.5 px border blurred unevenly.
            glyph.Width = glyph.Height = 18
            glyph.CornerRadius = CornerRadius(4)
            glyph.BorderThickness = Thickness(2)
            glyph.SnapsToDevicePixels = True
            glyph.UseLayoutRounding = True
            glyph.VerticalAlignment = VerticalAlignment.Center
            glyph.Margin = Thickness(0, 0, 8, 0)
            glyph.MouseLeftButtonDown += _safe(self._tick(index))
            line.Children.Add(glyph)
            line.Children.Add(_words(entry[0]))
            item = _row(self.window, line)
            item.MouseDoubleClick += _safe(self._double(index))
            self.glyphs.append(glyph)
            self.rows.append(item)
            self.Items.append(_RowHandle(item))
            self.box.Items.Add(item)
            self._paint(index)
        self.loading = False

    def _paint(self, index):
        state, glyph = self.states[index], self.glyphs[index]
        accent = qol_ui.GRAPHITE["accent"]
        glyph.Background = _brush(accent if state == 1 else qol_ui.GRAPHITE["field"])
        glyph.BorderBrush = _brush(accent if state else qol_ui.GRAPHITE["muted"])
        glyph.Child = None
        if state == 1:
            tick = Path()
            tick.Data = Geometry.Parse("M 3,8 L 6.5,11.5 L 12.5,4.5")
            tick.Stroke = _brush(qol_ui.GRAPHITE["bg"])
            tick.StrokeThickness = 2
            glyph.Child = tick
        elif state == 2:
            square = Rectangle()
            square.Width = square.Height = 7
            square.Fill = _brush(accent)
            glyph.Child = square

    def count(self):
        return len(self.rows)

    def get_state(self, index):
        return self.states[index]

    def set_state(self, index, state):
        self.states[index] = int(state)
        self._paint(index)

    def set_states(self, states):
        for index, state in enumerate(states[:len(self.states)]):
            self.set_state(index, state)

    def selected_indices(self):
        return _selected(self.rows)

    def _toggle(self, first):
        selected = self.selected_indices()
        self.prior_selection = list(selected)
        indices = selected if first in selected and len(selected) > 1 else [first]
        state = 0 if self.states[first] == 1 else 1
        for index in indices:
            self.set_state(index, state)
        self.on_change(indices, state)

    def _expand(self, index):
        if 0 <= index < len(self.expanders) and self.expanders[index] is not None:
            self.on_expand(index)

    def _tick(self, index):
        def handler(sender, args):
            args.Handled = True         # ticking must not change the selection
            self._toggle(index)
        return handler

    def _arrow(self, index):
        def handler(sender, args):
            args.Handled = True
            self._expand(index)
        return handler

    def _double(self, index):
        def handler(sender, args):
            self._expand(index)
        return handler

    def _selection(self, sender, args):
        if not self.loading:
            self.on_select()

    def _key(self, sender, args):
        selected = self.selected_indices()
        if not selected:
            return
        if args.Key == Key.Space:
            args.Handled = True
            self._toggle(selected[0])
        elif args.Key in (Key.Left, Key.Right):
            expanded = self.expanders[selected[0]]
            if expanded is not None and expanded == (args.Key == Key.Left):
                args.Handled = True
                self._expand(selected[0])


class _Picker(object):
    def __init__(self, window, host, title, all_caption):
        self.window, self.title = window, title
        self.group = XamlReader.Parse(PICKER)
        host.Content = self.group
        self.search = self.group.FindName("Search")
        self.box = self.group.FindName("Rows")
        self.legend = self.group.FindName("Legend")
        self.all_button = self.group.FindName("All")
        self.clear_button = self.group.FindName("Clear")
        self.all_button.Content = all_caption
        self.group.Header = title
        self.rows, self.view_choices, self.views = [], [], []
        self.loading = False

    def _listed(self, g):
        tokens = g["tokens_of"](self.search.Text)
        return [r for r in g["view_records"] if g["matches_all"](tokens, r["label"])]

    def _clear(self):
        self.box.Items.Clear()
        self.rows = []

    def _add(self, content):
        item = _row(self.window, content)
        self.rows.append(item)
        self.box.Items.Add(item)
        return item


class ViewSelectList(_Picker):
    """Multi-select views; queued changes are tinted and grouped at the top."""

    def __init__(self, g, window, host, initial_keys):
        _Picker.__init__(self, window, host, "Project Views", "Select all")
        self.g = g
        self.selected_keys = set(initial_keys)
        self.legend.Text = "[T] = view template,  colour = queued change"
        self.box.SelectionMode = SelectionMode.Extended
        self.timer = DispatcherTimer()
        self.timer.Interval = TimeSpan.FromMilliseconds(150)
        self.timer.Tick += _safe(self._tick)
        self.search.TextChanged += _safe(lambda s, a: self.populate_views())
        self.box.SelectionChanged += _safe(self._selection)
        self.all_button.Click += _safe(lambda s, a: self._mark(True))
        self.clear_button.Click += _safe(lambda s, a: self._mark(False))

    def populate_views(self, notify=True):
        g = self.g
        changed, plain = [], []
        for record in self._listed(g):
            signature = g["view_change_signature"](record["key"])
            if signature:
                changed.append((g["view_change_group"](signature), record))
            else:
                plain.append((-1, record))
        changed.sort(key=lambda pair: pair[0])
        ordered = changed + plain
        self.loading = True
        self._clear()
        self.view_choices = [record for _, record in ordered]
        for group, record in ordered:
            key = record["key"]
            queued = sum(len(g[name].get(key, {})) for name in
                         ("pending", "pending_inst", "pending_link_views"))
            text = record["label"]
            if queued:
                text += "   [{} queued]".format(queued)
            item = self._add(_words(text))
            if group >= 0:
                colours = g["SWATCH_COLORS"]
                item.Background = _brush(colours[group % len(colours)])
                item.Background.Opacity = 0.32
            item.IsSelected = key in self.selected_keys
        first = _selected(self.rows)
        if first:
            self.box.ScrollIntoView(self.rows[first[0]])
        self.loading = False
        self._recompute(notify)

    def _recompute(self, notify):
        g = self.g
        self.views = [g["all_views_by_key"][r["key"]] for r in g["view_records"]
                      if r["key"] in self.selected_keys]
        self.group.Header = "{} - {} selected ({} shown)".format(
            self.title, len(self.views), len(self.view_choices))
        if notify:
            g["load_links_for_views"]()

    def _selection(self, sender, args):
        if self.loading:
            return
        for record, item in zip(self.view_choices, self.rows):
            if item.IsSelected:
                self.selected_keys.add(record["key"])
            else:
                self.selected_keys.discard(record["key"])
        self._recompute(False)
        self.timer.Stop()                 # many rows, one refresh
        self.timer.Start()

    def _tick(self, sender, args):
        self.timer.Stop()
        self.g["load_links_for_views"]()

    def _mark(self, on):
        for record in self.view_choices:
            if on:
                self.selected_keys.add(record["key"])
            else:
                self.selected_keys.discard(record["key"])
        self.populate_views()


class SourceViewPicker(_Picker):
    def __init__(self, g, window, host, initial_key):
        _Picker.__init__(self, window, host, "Source View (choose one)", "")
        self.g, self.initial_key = g, initial_key
        # Remembered even while a search hides the row, so filtering never
        # silently changes the chosen source view.
        self.chosen_key = initial_key
        self.group.FindName("Actions").Visibility = Visibility.Collapsed
        self.search.TextChanged += _safe(lambda s, a: self.populate_views())
        self.box.SelectionChanged += _safe(self._selection)

    def selected_view(self):
        return self.g["all_views_by_key"].get(self.chosen_key)

    def populate_views(self):
        wanted = self.chosen_key if self.chosen_key is not None else self.initial_key
        self.loading = True
        self._clear()
        self.view_choices = self._listed(self.g)
        chosen = -1
        for index, record in enumerate(self.view_choices):
            self._add(_words(record["label"]))
            if record["key"] == wanted:
                chosen = index
        if chosen < 0 and wanted not in self.g["all_views_by_key"] and self.rows:
            chosen = 0
            self.chosen_key = self.view_choices[0]["key"]
        if chosen >= 0:
            self.rows[chosen].IsSelected = True
            self.box.ScrollIntoView(self.rows[chosen])
        self.loading = False
        self.g["refresh_summary"]()

    def _selection(self, sender, args):
        if not self.loading:
            picked = _selected(self.rows)
            if picked:
                self.chosen_key = self.view_choices[picked[0]]["key"]
            self.g["refresh_summary"]()


class TargetPicker(_Picker):
    """Tick the views that receive the transfer."""

    def __init__(self, g, window, host):
        _Picker.__init__(self, window, host, "Target Views", "Tick all")
        self.g = g
        self.keys = set()               # starts empty: no accidental bulk transfer
        self.boxes = []
        self.search.TextChanged += _safe(lambda s, a: self.populate_views())
        self.all_button.Click += _safe(lambda s, a: self._mark(True))
        self.clear_button.Click += _safe(lambda s, a: self._mark(False))

    def populate_views(self):
        self._clear()
        self.view_choices = self._listed(self.g)
        for record in self.view_choices:
            check = CheckBox()
            check.Content = _words(record["label"])   # TextBlock keeps "_" as typed
            check.IsChecked = record["key"] in self.keys
            check.Click += _safe(self._ticked(record["key"], check))
            self._add(check)
        self._recompute()

    def _ticked(self, key, check):
        def handler(sender, args):
            if check.IsChecked:
                self.keys.add(key)
            else:
                self.keys.discard(key)
            self._recompute()
        return handler

    def _mark(self, on):
        for record in self.view_choices:
            if on:
                self.keys.add(record["key"])
            else:
                self.keys.discard(record["key"])
        self.populate_views()

    def _recompute(self):
        g = self.g
        self.views = [g["all_views_by_key"][r["key"]] for r in g["view_records"]
                      if r["key"] in self.keys]
        self.group.Header = "{} - {} selected ({} shown)   [T] = view template".format(
            self.title, len(self.views), len(self.view_choices))
        g["update_copy_controls"]()


def show(g):
    """Show the window. Returns True when the user chose Apply Changes.

    g is script.py's globals(). If building fails, g is put back as it was so
    the caller can open the WinForms window instead.
    """
    saved = dict((name, g.get(name)) for name in REPLACED)
    try:
        window, applied = _build(g)
        window.ShowDialog()
    except Exception:
        # Include a failure while showing the window: the caller falls back
        # to the WinForms dialog and must not see WPF proxies.
        g.update(saved)
        raise
    return applied["value"]


def _build(g):
    palette = qol_ui.GRAPHITE
    window = XamlReader.Parse(qol_wpf.themed_xaml(XAML, palette))
    qol_wpf.apply_theme(window, palette["accent"], palette["text"])
    window.Title = g["APP_TITLE"]
    window.Background = _brush(palette["bg"])
    window.Foreground = _brush(palette["text"])
    area = SystemParameters.WorkArea
    window.MinWidth = min(1100.0, area.Width)
    window.MinHeight = min(700.0, area.Height)
    window.Width = min(1280.0, area.Width)
    window.Height = min(840.0, area.Height)
    WindowInteropHelper(window).Owner = Process.GetCurrentProcess().MainWindowHandle
    find = window.FindName

    for name, element in (
            ("status_label", "Status"), ("pending_label", "Pending"),
            ("link_filter", "LinkFilter"), ("link_view_search", "ViewSearch"),
            ("link_view_combo", "LinkView"), ("set_link_view_button", "SetView"),
            ("reset_instance_override_button", "Inherit"),
            ("show_hidden_links_checkbox", "ShowHidden"),
            ("link_search", "FileSearch"), ("link_combo", "LinkFile"),
            ("all_links_check", "AllLinks"), ("transfer_linked_check", "TransferView"),
            ("copy_hidden_check", "CopyHidden"), ("summary_box", "Summary"),
            ("queue_copy_button", "QueueCopy"), ("clear_copy_button", "ClearCopy")):
        g[name] = _Proxy(find(element))

    def call(name, *args):
        return _safe(lambda s, a: g[name](*args))

    g["link_list"] = CheckList(
        window, find("Links"), lambda i, s: g["on_link_toggled"](i, s),
        lambda i: g["on_link_expand"](i), lambda: g["load_link_view_control"]())
    active = g["active_view_key"]
    g["picker_vis"] = ViewSelectList(g, window, find("ViewsHost"), [active])
    g["source_picker"] = None
    g["picker_copy"] = None
    g["source_picker"] = SourceViewPicker(g, window, find("SourceHost"), active)
    g["picker_copy"] = TargetPicker(g, window, find("TargetHost"))

    def combo_changed(sender, args):
        if not g["suppress"]["link_combo"]:
            g["on_link_combo_changed"]()

    find("LinkFilter").TextChanged += call("load_links_for_views")
    find("ViewSearch").TextChanged += call("load_link_view_control")
    find("ShowHidden").Click += call("load_links_for_views")
    find("SetView").Click += call("on_set_link_view", None, None)
    find("Inherit").Click += call("on_reset_instance_link_overrides", None, None)
    find("ShowAll").Click += call("set_all_links", 1)
    find("HideAll").Click += call("set_all_links", 0)
    find("KeepTicked").Click += call("on_keep_checked_only", None, None)
    find("ResetQueued").Click += call("on_reset_views", None, None)
    find("FileSearch").TextChanged += call("populate_link_combo")
    find("LinkFile").SelectionChanged += _safe(combo_changed)
    find("AllLinks").Click += call("on_all_links_toggled", None, None)
    find("TransferView").Click += call("refresh_summary")
    find("CopyHidden").Click += call("refresh_summary")
    find("QueueCopy").Click += call("on_queue_copy", None, None)
    find("ClearCopy").Click += call("on_clear_copies", None, None)

    def show_page(sender, args):
        visibility = bool(find("NavVis").IsChecked)
        find("VisPage").Visibility = Visibility.Visible if visibility else Visibility.Collapsed
        find("CopyPage").Visibility = Visibility.Collapsed if visibility else Visibility.Visible

    find("NavVis").Checked += _safe(show_page)
    find("NavCopy").Checked += _safe(show_page)

    applied = {"value": False}

    def apply(sender, args):
        applied["value"] = True
        window.Close()

    def closing(sender, args):
        count = g["pending_count"]()
        if not applied["value"] and count:
            if not qol_ui.confirm(
                    "Discard {} queued change(s) without applying them?".format(count),
                    g["APP_TITLE"]):
                args.Cancel = True

    for caption, role, width, handler in (
            ("Cancel", "refuse", 110, lambda s, a: window.Close()),
            ("Apply Changes", "approve", 180, apply)):
        button = Button()
        button.Content = caption
        button.Style = window.FindResource("Pill")
        button.Width = width
        button.Background = _brush(palette[role])
        button.BorderBrush = _brush(palette[role + "_border"])
        button.IsCancel = role == "refuse"     # Esc; Enter never applies by accident
        button.Click += _safe(handler)
        find("Buttons").Children.Add(button)
    window.Closing += _safe(closing)

    g["picker_vis"].populate_views()
    g["source_picker"].populate_views()
    g["picker_copy"].populate_views()
    g["populate_link_combo"]()
    g["refresh_pending_label"]()
    return window, applied
