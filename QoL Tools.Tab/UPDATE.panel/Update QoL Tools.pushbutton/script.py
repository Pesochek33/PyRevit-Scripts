#! python3
# -*- coding: utf-8 -*-
# -*- coding: utf-8 -*-
"""Download the latest QoL Tools and reload pyRevit after a successful update."""

import os
import subprocess
import sys

# shared QoL Tools look (lib folder next to the .tab folder)
_qol_root = os.path.dirname(os.path.abspath(__file__))
while not os.path.isdir(os.path.join(_qol_root, "lib")) and os.path.dirname(_qol_root) != _qol_root:
    _qol_root = os.path.dirname(_qol_root)
sys.path.insert(0, os.path.join(_qol_root, "lib"))
import qol_ui

from pyrevit import script
from pyrevit.loader import sessionmgr
from System import TimeSpan
from System.Windows.Threading import DispatcherTimer

TITLE = "QoL Tools Updater"
POWERSHELL = "powershell.exe"
CREATE_NEW_CONSOLE = 0x00000010

logger = script.get_logger()
button_folder = os.path.dirname(os.path.abspath(__file__))
updater_path = os.path.join(button_folder, "Update-QoL-Tools.ps1")

if not os.path.isfile(updater_path):
    qol_ui.message(
        "The updater file is missing:\n\n{}\n\n"
        "Please reinstall or update the QoL Tools extension.".format(updater_path),
        title=TITLE
    )
else:
    command = [
        POWERSHELL,
        "-NoLogo",
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-File", updater_path
    ]

    try:
        process = subprocess.Popen(command, creationflags=CREATE_NEW_CONSOLE)
    except Exception as ex:
        logger.exception("Could not launch the QoL Tools updater")
        qol_ui.message(
            "Could not start Windows PowerShell.\n\n{}\n\n"
            "Check that Windows PowerShell is available.".format(ex),
            title=TITLE
        )
    else:
        # Poll on Revit's UI dispatcher instead of blocking Revit while the
        # PowerShell updater downloads and installs the extension.
        timer = DispatcherTimer()
        timer.Interval = TimeSpan.FromMilliseconds(500)

        def on_updater_finished(sender, args):
            return_code = process.poll()
            if return_code is None:
                return

            timer.Stop()
            try:
                timer.Tick -= on_updater_finished
            except Exception:
                pass

            if return_code == 0:
                qol_ui.message(
                    "QoL Tools updated successfully.\n\n"
                    "pyRevit will now reload automatically.",
                    title=TITLE
                )
                try:
                    sessionmgr.reload_pyrevit()
                except Exception as ex:
                    logger.exception("Update succeeded, but pyRevit reload failed")
                    qol_ui.message(
                        "The update completed, but pyRevit could not reload automatically.\n\n"
                        "Please use Reload PyRevit or restart Revit.\n\n{}".format(ex),
                        title=TITLE
                    )
            else:
                qol_ui.message(
                    "The QoL Tools update did not complete successfully.\n\n"
                    "pyRevit was not reloaded, and the updater should have kept "
                    "or restored the previous installation. Check the PowerShell "
                    "window for the error details.",
                    title=TITLE
                )

        # Keep strong references while the asynchronous update is running.
        _qol_update_process = process
        _qol_update_timer = timer
        _qol_update_handler = on_updater_finished

        timer.Tick += on_updater_finished
        timer.Start()
