#! python3
# -*- coding: utf-8 -*-
"""Open the QoL Tools Tool Guide window."""

import os
import sys
import importlib

_qol_root = os.path.dirname(os.path.abspath(__file__))
while not os.path.isdir(os.path.join(_qol_root, "lib")) and os.path.dirname(_qol_root) != _qol_root:
    _qol_root = os.path.dirname(_qol_root)
_qol_lib = os.path.normcase(os.path.abspath(os.path.join(_qol_root, "lib")))
sys.path[:] = [p for p in sys.path
               if os.path.normcase(os.path.abspath(p or os.curdir)) != _qol_lib]
sys.path.insert(0, _qol_lib)

import qol_ui
import qol_wpf
import qol_tool_guide
importlib.reload(qol_ui)
importlib.reload(qol_wpf)
importlib.reload(qol_tool_guide)
qol_tool_guide.show_guide()
