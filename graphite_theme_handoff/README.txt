QOL TOOLS - GRAPHITE THEME UPDATE (FIXED INSTALLER)
==================================================

WHY THE PREVIOUS ATTEMPT FAILED
--------------------------------
The PowerShell source was pasted line-by-line into the interactive console.
That does not run it as a script file, so $PSScriptRoot is empty and the
param() block cannot receive the ExtensionRoot value. No installation was
performed by that attempt.

IMPORTANT: DO NOT PASTE THE CONTENTS OF THE .PS1 FILE INTO POWERSHELL.
Run the .ps1 file with -File or with the PowerShell call operator (&).

INSTALL
-------
1. Close Revit.
2. Extract the complete ZIP to a normal folder, for example:
   C:\Users\<you>\Downloads\QoL_Graphite_Theme_Border_Update
3. Open PowerShell (normal user permissions are sufficient).
4. Run this command (adjust the extracted folder path if needed):

   & "$env:USERPROFILE\Downloads\QoL_Graphite_Theme_Border_Update\graphite_theme_handoff\Apply-Graphite-Theme.ps1" -ExtensionRoot "D:\pyRevitExtensions\PyRevit-Scripts.extension"

   Or, first change directory to the extracted graphite_theme_handoff folder:

   Set-Location "$env:USERPROFILE\Downloads\QoL_Graphite_Theme_Border_Update\graphite_theme_handoff"
   .\Apply-Graphite-Theme.ps1 -ExtensionRoot "D:\pyRevitExtensions\PyRevit-Scripts.extension"

5. The script validates the extension and package paths before making changes.
6. It creates a timestamped backup under:
   %LOCALAPPDATA%\QoLTools\Backups\GraphiteTheme_...
7. Reload pyRevit / restart Revit and test.

WHAT IT CHANGES
---------------
- Installs lib\qol_ui_graphite.py (keeps lib\qol_ui.py unchanged).
- Adds `import qol_ui_graphite` immediately after `import qol_ui` in eligible
  Python scripts under QoL Tools.Tab and lib.
- Updates Link Manager's hand-drawn checkbox outline to use the shared border.
- It does not push or modify GitHub.

GIT REVIEW
----------
From the repository root:
   git status --short
   git diff --stat
   git diff

When satisfied, stage the changed scripts and new adapter module, review,
commit and push. The installer does not perform Git operations.

SCOPE
-----
Only scripts that already import qol_ui receive this Graphite adapter. Stair
Checker and Head Clearance still need a separate migration to the shared UI.
The adapter forces the Graphite palette regardless of Revit's light/dark mode.
