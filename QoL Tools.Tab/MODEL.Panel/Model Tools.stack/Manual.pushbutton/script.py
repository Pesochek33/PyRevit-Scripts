#! python3
# -*- coding: utf-8 -*-
"""Floor creation command entry point."""

import os
import sys
import importlib


# Shared QoL Tools library lives in the "lib" folder next to "QoL Tools.Tab",
# so walk upward until that folder is found.
_qol_root = os.path.dirname(os.path.abspath(__file__))
while (not os.path.isdir(os.path.join(_qol_root, "lib"))
       and os.path.dirname(_qol_root) != _qol_root):
    _qol_root = os.path.dirname(_qol_root)
_qol_lib = os.path.normcase(os.path.abspath(os.path.join(_qol_root, "lib")))
if _qol_lib not in [os.path.normcase(os.path.abspath(p or os.curdir)) for p in sys.path]:
    sys.path.insert(0, _qol_lib)

import floor_creator
importlib.reload(floor_creator)
floor_creator.run("manual", __revit__)
