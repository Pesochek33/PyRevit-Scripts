#! python3
# -*- coding: utf-8 -*-
"""QoL Tools: test of the WPF Fluent (dark) theme. Changes nothing in the model."""

import sys

import clr
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

from System import Environment, Uri, UriKind
from System.Windows import ResourceDictionary
from System.Windows.Interop import WindowInteropHelper
from System.Windows.Markup import XamlReader

XAML = u"""
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        Title="QoL Tools - UI test" Width="460" SizeToContent="Height"
        WindowStartupLocation="CenterOwner" ResizeMode="NoResize"
        Background="#161616" Foreground="#F2F2F2" FontFamily="Segoe UI">
  <StackPanel Margin="20">
    <TextBlock Text="Head clearance" FontSize="20" FontWeight="SemiBold"/>
    <TextBlock Text="Sample controls only. Nothing is changed."
               Margin="0,4,0,16" Opacity="0.7"/>
    <TextBlock Text="Level" Margin="0,0,0,4"/>
    <ComboBox SelectedIndex="0">
      <ComboBoxItem Content="Level 01"/>
      <ComboBoxItem Content="Level 02"/>
    </ComboBox>
    <TextBlock Text="Clearance (mm)" Margin="0,12,0,4"/>
    <TextBox Text="2100"/>
    <CheckBox Content="Include scissor stairs" IsChecked="True" Margin="0,12,0,0"/>
    <StackPanel Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,20,0,0">
      <Button Name="CancelButton" Content="Cancel" IsCancel="True" MinWidth="90"/>
      <Button Name="RunButton" Content="Run" IsDefault="True" MinWidth="90" Margin="8,0,0,0"/>
    </StackPanel>
  </StackPanel>
</Window>
"""


def main():
    version = Environment.Version
    print("Running on .NET {}".format(version))
    if version.Major < 9:
        print("The Fluent theme needs .NET 9 or newer.")
        return

    clr.AddReference("PresentationFramework.Fluent")
    window = XamlReader.Parse(XAML)

    # Theme this window only, so Revit's own UI is left alone.
    theme = ResourceDictionary()
    theme.Source = Uri(
        "pack://application:,,,/PresentationFramework.Fluent;"
        "component/Themes/Fluent.Dark.xaml", UriKind.Absolute)
    window.Resources.MergedDictionaries.Add(theme)

    WindowInteropHelper(window).Owner = __revit__.MainWindowHandle

    def close(sender, args):
        window.Close()

    window.FindName("RunButton").Click += close
    window.FindName("CancelButton").Click += close
    window.ShowDialog()


try:
    main()
except Exception as error:
    print("UI test failed: {}".format(error))
    print(sys.version)
