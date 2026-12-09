#! python3
# -*- coding: utf-8 -*-
"""Floor creation command entry point."""

import os
import sys
import importlib


def find_tab_root(start_path):
    """Walk upward until the containing .tab folder is found."""
    current = os.path.abspath(start_path)
    while True:
        if current.lower().endswith('.tab'):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            raise RuntimeError('Could not locate the Floor Creation .tab folder.')
        current = parent


_tab_root = find_tab_root(os.path.dirname(__file__))
_lib_path = os.path.join(_tab_root, 'lib')
if _lib_path not in sys.path:
    sys.path.insert(0, _lib_path)

import floor_creator
importlib.reload(floor_creator)
floor_creator.run("type_parameter", __revit__)
