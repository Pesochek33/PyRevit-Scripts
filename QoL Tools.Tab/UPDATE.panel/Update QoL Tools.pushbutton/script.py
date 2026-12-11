# -*- coding: utf-8 -*-
"""Launch the QoL Tools PowerShell updater in a visible console window."""
import os
import subprocess
from pyrevit import forms, script

logger = script.get_logger()
updater = os.path.join(os.path.dirname(__file__), "Update-QoL-Tools.ps1")

if not os.path.isfile(updater):
    forms.alert("Updater script not found:\n\n{}".format(updater),
                title="QoL Tools Updater", warn_icon=True)
else:
    try:
        subprocess.Popen([
            "powershell.exe", "-NoLogo", "-NoProfile",
            "-ExecutionPolicy", "Bypass", "-File", updater
        ], creationflags=0x00000010)  # CREATE_NEW_CONSOLE
    except Exception as ex:
        logger.exception("Could not launch updater")
        forms.alert("Could not start PowerShell:\n\n{}".format(ex),
                    title="QoL Tools Updater", warn_icon=True)
