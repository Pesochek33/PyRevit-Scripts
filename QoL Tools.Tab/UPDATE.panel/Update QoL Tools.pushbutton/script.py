# -*- coding: utf-8 -*-
"""Launch the public, token-free QoL Tools updater."""

import os
import subprocess

from pyrevit import forms, script

TITLE = "QoL Tools Updater"
POWERSHELL = "powershell.exe"
CREATE_NEW_CONSOLE = 0x00000010

logger = script.get_logger()
button_folder = os.path.dirname(os.path.abspath(__file__))
updater_path = os.path.join(button_folder, "Update-QoL-Tools.ps1")

if not os.path.isfile(updater_path):
    forms.alert(
        "The updater file is missing:\n\n{}\n\n"
        "Please reinstall or update the QoL Tools extension.".format(updater_path),
        title=TITLE,
        warn_icon=True
    )
else:
    try:
        command = [
            POWERSHELL,
            "-NoLogo",
            "-NoProfile",
            "-ExecutionPolicy", "Bypass",
            "-File", updater_path
        ]
        subprocess.Popen(command, creationflags=CREATE_NEW_CONSOLE)
    except Exception as ex:
        logger.exception("Could not launch the QoL Tools updater")
        forms.alert(
            "Could not start Windows PowerShell.\n\n{}\n\n"
            "Check that Windows PowerShell is available.".format(ex),
            title=TITLE,
            warn_icon=True
        )
