# -*- coding: utf-8 -*-
"""WPF Fluent (dark) message and confirm dialogs for QoL Tools.

Needs .NET 9 or newer. qol_ui falls back to WinForms when this cannot load.
"""

import clr
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")
clr.AddReference("PresentationFramework.Fluent")

from System import Uri, UriKind
from System.Diagnostics import Process
from System.Windows import ResourceDictionary, Visibility
from System.Windows.Interop import WindowInteropHelper
from System.Windows.Markup import XamlReader

FLUENT_DARK = ("pack://application:,,,/PresentationFramework.Fluent;"
               "component/Themes/Fluent.Dark.xaml")

# Theme brushes that Fluent paints with the Windows accent colour, and their opacity.
ACCENT_BRUSHES = (
    ("AccentTextFillColorPrimaryBrush", 1.0),
    ("AccentTextFillColorSecondaryBrush", 1.0),
    ("AccentTextFillColorTertiaryBrush", 1.0),
    ("AccentFillColorSelectedTextBackgroundBrush", 1.0),
    ("AccentFillColorDefaultBrush", 1.0),
    ("AccentFillColorSecondaryBrush", 0.9),
    ("AccentFillColorTertiaryBrush", 0.8),
    ("SystemFillColorAttentionBrush", 1.0),
    ("AccentButtonBackground", 1.0),
    ("AccentButtonBackgroundPointerOver", 0.9),
    ("AccentButtonBackgroundPressed", 0.8),
    ("CalendarViewSelectedBackground", 1.0),
    ("CalendarViewSelectedBorderBrush", 1.0),
    ("CalendarViewTodayBackground", 1.0),
    ("CheckBoxCheckBackgroundFillIndeterminate", 1.0),
    ("CheckBoxCheckBackgroundFillIndeterminatePointerOver", 0.9),
    ("CheckBoxCheckBackgroundFillIndeterminatePressed", 0.8),
    ("CheckBoxCheckBackgroundFillChecked", 1.0),
    ("CheckBoxCheckBackgroundFillCheckedPointerOver", 0.9),
    ("CheckBoxCheckBackgroundFillCheckedPressed", 0.8),
    ("CheckBoxCheckBackgroundStrokeIndeterminate", 1.0),
    ("CheckBoxCheckBackgroundStrokeIndeterminatePointerOver", 0.9),
    ("CheckBoxCheckBackgroundStrokeIndeterminatePressed", 0.8),
    ("CheckBoxCheckBackgroundStrokeChecked", 1.0),
    ("CheckBoxCheckBackgroundStrokeCheckedPointerOver", 0.9),
    ("CheckBoxCheckBackgroundStrokeCheckedPressed", 0.8),
    ("ComboBoxBorderBrushFocused", 1.0),
    ("ComboBoxItemPillFillBrush", 1.0),
    ("DataGridRowSelectedBackgroundThemeBrush", 1.0),
    ("DatePickerBorderBrushFocused", 1.0),
    ("HyperlinkForeground", 1.0),
    ("HyperlinkForegroundPointerOver", 1.0),
    ("HyperlinkButtonForeground", 1.0),
    ("HyperlinkButtonForegroundPointerOver", 0.9),
    ("HyperlinkButtonForegroundPressed", 0.8),
    ("InfoBarInformationalSeverityIconBackground", 1.0),
    ("ListBoxItemSelectedBackgroundThemeBrush", 0.6),
    ("ListBoxItemSelectedBackgroundPointerOverThemeBrush", 0.8),
    ("ListBoxItemSelectedBackgroundPressedThemeBrush", 0.9),
    ("ListViewItemPillFillBrush", 1.0),
    ("NavigationViewSelectionIndicatorForeground", 1.0),
    ("ProgressBarForeground", 1.0),
    ("ProgressRingForegroundThemeBrush", 1.0),
    ("RadioButtonOuterEllipseCheckedStroke", 1.0),
    ("RadioButtonOuterEllipseCheckedStrokePointerOver", 0.9),
    ("RadioButtonCheckOuterEllipseCheckedStrokePressed", 0.8),
    ("RadioButtonCheckOuterEllipseCheckedFillPointerOver", 0.9),
    ("RadioButtonCheckOuterEllipseCheckedFillPressed", 0.8),
    ("RadioButtonOuterEllipseCheckedFill", 1.0),
    ("RatingControlSelectedForeground", 1.0),
    ("SliderThumbBackground", 1.0),
    ("SliderThumbBackgroundPointerOver", 0.9),
    ("TextControlSelectionHighlightColor", 1.0),
    ("TextControlFocusedBorderBrush", 1.0),
    ("ThumbRateForeground", 1.0),
    ("ToggleButtonBackgroundChecked", 1.0),
    ("ToggleButtonBackgroundCheckedPointerOver", 0.9),
    ("ToggleButtonBackgroundCheckedPressed", 0.8),
    ("ToggleSwitchStrokeOn", 1.0),
    ("ToggleSwitchStrokeOnPointerOver", 1.0),
    ("ToggleSwitchFillOn", 1.0),
    ("ToggleSwitchFillOnPointerOver", 0.9),
    ("TreeViewItemSelectionIndicatorForeground", 1.0),
    ("DatePickerFocusedBorderBrush", 1.0),
    ("ListBoxItemBackgroundSelectedPressedThemeBrush", 0.9),
    ("TextControlElevationBorderFocusedBrush", 1.0),
    ("TextControlBorderBrushFocused", 1.0),
)

# Replaces the Fluent dropdown, which drops in from 90 px above and looks bouncy.
COMBO_STYLE = u"""
<ResourceDictionary xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
                    xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml">
  <Style TargetType="{x:Type ComboBox}">
    <Setter Property="Foreground" Value="{DynamicResource ComboBoxForeground}"/>
    <Setter Property="Background" Value="{DynamicResource ComboBoxBackground}"/>
    <Setter Property="BorderBrush" Value="{DynamicResource ComboBoxBorderBrush}"/>
    <Setter Property="MinHeight" Value="32"/>
    <Setter Property="MaxDropDownHeight" Value="320"/>
    <Setter Property="SnapsToDevicePixels" Value="True"/>
    <Setter Property="Template">
      <Setter.Value>
        <ControlTemplate TargetType="{x:Type ComboBox}">
          <Grid>
            <Border x:Name="Face" CornerRadius="4" BorderThickness="1.5"
                    Background="{TemplateBinding Background}"
                    BorderBrush="{TemplateBinding BorderBrush}"/>
            <ToggleButton Focusable="False" ClickMode="Press"
                          IsChecked="{Binding IsDropDownOpen, Mode=TwoWay,
                                      RelativeSource={RelativeSource TemplatedParent}}">
              <ToggleButton.Template>
                <ControlTemplate TargetType="{x:Type ToggleButton}">
                  <Border Background="Transparent"/>
                </ControlTemplate>
              </ToggleButton.Template>
            </ToggleButton>
            <ContentPresenter Margin="12,4,32,4" IsHitTestVisible="False"
                              VerticalAlignment="Center"
                              Content="{TemplateBinding SelectionBoxItem}"
                              ContentTemplate="{TemplateBinding SelectionBoxItemTemplate}"/>
            <Path Data="M 0,0 L 4,4 L 8,0" StrokeThickness="1.4" IsHitTestVisible="False"
                  Stroke="{TemplateBinding Foreground}" Margin="0,0,12,0"
                  HorizontalAlignment="Right" VerticalAlignment="Center"/>
            <Popup x:Name="PART_Popup" Placement="Bottom" Focusable="False"
                   AllowsTransparency="True"
                   IsOpen="{TemplateBinding IsDropDownOpen}">
              <Border x:Name="Drop" CornerRadius="8" BorderThickness="1.5" Padding="0,4"
                      Margin="0,2,0,0" MinWidth="{Binding ActualWidth,
                          RelativeSource={RelativeSource TemplatedParent}}"
                      Background="{DynamicResource ComboBoxDropDownBackground}"
                      BorderBrush="{DynamicResource ComboBoxDropDownBorderBrush}">
                <Border.RenderTransform><TranslateTransform/></Border.RenderTransform>
                <ScrollViewer MaxHeight="{TemplateBinding MaxDropDownHeight}">
                  <ItemsPresenter KeyboardNavigation.DirectionalNavigation="Contained"/>
                </ScrollViewer>
              </Border>
            </Popup>
          </Grid>
          <ControlTemplate.Triggers>
            <Trigger Property="IsMouseOver" Value="True">
              <Setter TargetName="Face" Property="Background"
                      Value="{DynamicResource ComboBoxBackgroundPointerOver}"/>
            </Trigger>
            <Trigger Property="IsKeyboardFocusWithin" Value="True">
              <Setter TargetName="Face" Property="BorderBrush"
                      Value="{DynamicResource ComboBoxBorderBrushFocused}"/>
            </Trigger>
            <Trigger Property="IsEnabled" Value="False">
              <Setter Property="Opacity" Value="0.45"/>
            </Trigger>
            <Trigger Property="IsDropDownOpen" Value="True">
              <Trigger.EnterActions>
                <BeginStoryboard>
                  <Storyboard>
                    <DoubleAnimation Storyboard.TargetName="Drop"
                        Storyboard.TargetProperty="Opacity"
                        From="0" To="1" Duration="0:0:0.18"/>
                    <DoubleAnimation Storyboard.TargetName="Drop"
                        Storyboard.TargetProperty="(UIElement.RenderTransform).(TranslateTransform.Y)"
                        From="-8" To="0" Duration="0:0:0.22">
                      <DoubleAnimation.EasingFunction>
                        <CubicEase EasingMode="EaseOut"/>
                      </DoubleAnimation.EasingFunction>
                    </DoubleAnimation>
                  </Storyboard>
                </BeginStoryboard>
              </Trigger.EnterActions>
            </Trigger>
          </ControlTemplate.Triggers>
        </ControlTemplate>
      </Setter.Value>
    </Setter>
  </Style>
</ResourceDictionary>
"""

PILL_STYLE = u"""
    <Style x:Key="Pill" TargetType="Button">
      <Setter Property="Foreground" Value="#FFFFFF"/>
      <Setter Property="FontWeight" Value="Bold"/>
      <Setter Property="MinWidth" Value="88"/>
      <Setter Property="Height" Value="32"/>
      <Setter Property="Margin" Value="8,0,0,0"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="Button">
            <Border x:Name="Face" CornerRadius="16" BorderThickness="2"
                    Background="{TemplateBinding Background}"
                    BorderBrush="{TemplateBinding BorderBrush}">
              <ContentPresenter HorizontalAlignment="Center"
                                VerticalAlignment="Center" Margin="12,0"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="Face" Property="Opacity" Value="0.88"/>
              </Trigger>
              <Trigger Property="IsPressed" Value="True">
                <Setter TargetName="Face" Property="Opacity" Value="0.72"/>
              </Trigger>
              <Trigger Property="IsKeyboardFocused" Value="True">
                <Setter TargetName="Face" Property="BorderBrush" Value="#F2F2F2"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
"""

# Antialiasing: WPF smooths shape edges by default (EdgeMode is left alone,
# never "Aliased"). Text is set to ClearType, fitted to the pixel grid.
XAML = u"""
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Width="480" SizeToContent="Height" ResizeMode="NoResize"
        WindowStartupLocation="CenterScreen" Topmost="True"
        FontFamily="Segoe UI" FontSize="13" UseLayoutRounding="True"
        TextOptions.TextFormattingMode="Display"
        TextOptions.TextRenderingMode="ClearType"
        TextOptions.TextHintingMode="Fixed">
  <Window.Resources>
@PILL@
  </Window.Resources>
  <StackPanel>
    <DockPanel Margin="20,20,20,16">
      <Grid x:Name="Badge" DockPanel.Dock="Left" Width="32" Height="32"
            Margin="0,0,14,0" VerticalAlignment="Top">
        <Ellipse x:Name="BadgeCircle"/>
        <TextBlock x:Name="BadgeText" Foreground="White" FontSize="19"
                   FontWeight="Bold" HorizontalAlignment="Center"
                   VerticalAlignment="Center"/>
      </Grid>
      <ScrollViewer MaxHeight="360" VerticalScrollBarVisibility="Auto">
        <TextBlock x:Name="Message" TextWrapping="Wrap" VerticalAlignment="Top"/>
      </ScrollViewer>
    </DockPanel>
    <Border x:Name="Footer" Padding="20,12">
      <StackPanel x:Name="Buttons" Orientation="Horizontal"
                  HorizontalAlignment="Right"/>
    </Border>
  </StackPanel>
</Window>
""".replace("@PILL@", PILL_STYLE)


def _brush(rgb):
    from System.Windows.Media import Color, SolidColorBrush
    return SolidColorBrush(Color.FromRgb(*rgb))


def apply_theme(window, accent):
    """Fluent dark for this window only, in our orange instead of the Windows accent."""
    from System.Windows.Media import Color, SolidColorBrush
    theme = ResourceDictionary()
    theme.Source = Uri(FLUENT_DARK, UriKind.Absolute)
    window.Resources.MergedDictionaries.Add(theme)
    # custom COMBO_STYLE switched off: use the standard Fluent dropdown
    # window.Resources.MergedDictionaries.Add(XamlReader.Parse(COMBO_STYLE))
    for key, opacity in ACCENT_BRUSHES:
        brush = SolidColorBrush(Color.FromRgb(*accent))
        brush.Opacity = opacity
        window.Resources[key] = brush


def build(text, title, buttons, icon_symbol, palette):
    """Return (window, answer). buttons is a list of (caption, value, role).

    answer["value"] holds the clicked value, or None if the window was closed.
    """
    from System.Windows.Controls import Button

    window = XamlReader.Parse(XAML)

    apply_theme(window, palette["accent"])

    window.Title = str(title)
    window.Background = _brush(palette["bg"])
    window.Foreground = _brush(palette["text"])
    window.FindName("Footer").Background = _brush(palette["footer"])
    window.FindName("Message").Text = str(text)
    window.FindName("Message").Foreground = _brush(palette["text"])

    if icon_symbol:
        window.FindName("BadgeCircle").Fill = _brush(palette["accent"])
        window.FindName("BadgeText").Text = icon_symbol
    else:
        window.FindName("Badge").Visibility = Visibility.Collapsed

    answer = {"value": None}

    def clicker(value):
        def on_click(sender, args):
            answer["value"] = value
            window.Close()
        return on_click

    row = window.FindName("Buttons")
    for caption, value, role in buttons:
        button = Button()
        button.Content = caption
        button.Style = window.FindResource("Pill")
        button.Background = _brush(palette[role])
        button.BorderBrush = _brush(palette[role + "_border"])
        button.IsDefault = role == "approve"       # Enter
        button.IsCancel = role == "refuse" or len(buttons) == 1    # Esc
        button.Click += clicker(value)
        row.Children.Add(button)

    handle = Process.GetCurrentProcess().MainWindowHandle
    WindowInteropHelper(window).Owner = handle

    return window, answer
