# -*- coding: utf-8 -*-
"""Reload the pyRevit session and rebuild the ribbon without confirmation."""

from pyrevit.loader import sessionmgr

sessionmgr.reload_pyrevit()
