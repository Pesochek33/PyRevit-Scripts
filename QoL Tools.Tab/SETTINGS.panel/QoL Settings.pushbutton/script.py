#! python3
# -*- coding: utf-8 -*-
# -*- coding: utf-8 -*-
"""Global appearance settings for the QoL Tools extension."""

import os
import sys

_extension_root = os.path.dirname(os.path.abspath(__file__))
while (not os.path.isdir(os.path.join(_extension_root, "lib"))
       and os.path.dirname(_extension_root) != _extension_root):
    _extension_root = os.path.dirname(_extension_root)

sys.path.insert(0, os.path.join(_extension_root, "lib"))

import qol_ui

qol_ui.show_settings()
