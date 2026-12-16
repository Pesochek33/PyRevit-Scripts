#! python3
# -*- coding: utf-8 -*-
"""Shift-click on Check Dist: remove its highlight from the active view."""

import os
import sys

_root = os.path.dirname(os.path.abspath(__file__))
while not os.path.isdir(os.path.join(_root, "lib")) and os.path.dirname(_root) != _root:
    _root = os.path.dirname(_root)
sys.path.insert(0, os.path.join(_root, "lib"))

import qol_highlight
import qol_ui
import qol_ui_graphite

uidoc = __revit__.ActiveUIDocument
count = qol_highlight.clear(uidoc.Document, uidoc.ActiveView)
uidoc.RefreshActiveView()
qol_ui.message(
    "Highlight removed from {} element(s).".format(count) if count
    else "There is no Check Dist highlight in this view.", "Check Dist")
