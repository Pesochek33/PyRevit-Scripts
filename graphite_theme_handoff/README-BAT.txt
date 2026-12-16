QOL TOOLS - GRAPHITE THEME INSTALLER (DOUBLE-CLICK VERSION)
===========================================================

1. Extract the complete ZIP package.
2. Open the graphite_theme_handoff folder.
3. Double-click Run-Graphite-Theme-Installer.bat.
4. The launcher tries this default extension path:
   D:\pyRevitExtensions\PyRevit-Scripts.extension
5. If that path is not found, it asks you to enter the full path to your
   actual .extension folder.
6. The BAT launches Apply-Graphite-Theme.ps1 as a script file, passing the
   validated extension path. Do not copy/paste the PS1 source into the
   interactive PowerShell console.

You can also run the BAT with a path argument:
   Run-Graphite-Theme-Installer.bat "D:\OtherPath\PyRevit-Scripts.extension"

The installer creates a backup before editing files. It does not push to
GitHub. Review changes with git status --short and git diff before committing.

Keep the BAT, PS1 and the graphite_theme_handoff\lib folder together.
