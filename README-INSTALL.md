# QoL Tools — Installation and Updates

Repository: https://github.com/Pesochek33/PyRevit-Scripts  
Default branch: \`main\`

## Requirements

- Windows
- Revit with pyRevit installed
- Internet access to GitHub
- No Git installation required
- No GitHub token required

## First-time installation

1. Download the repository ZIP from **Code → Download ZIP**, or download the installer files from the repository.
2. Keep \`Install-QoL-Tools.bat\` and \`Install-QoL-Tools.ps1\` in the same folder.
3. Double-click \`Install-QoL-Tools.bat\`.
4. Press Enter to use the default location:
   \`%APPDATA%\pyRevit\Extensions\QoL Tools.extension\`
5. Alternatively, enter a custom extension folder. A custom folder must already be registered in pyRevit's extension search paths.
6. Type \`INSTALL\` to confirm.
7. Reload pyRevit in Revit.

The installer manages only these repository folders inside the selected extension:
- \`QoL Tools.Tab\`
- \`lib\`

Existing versions of those folders are backed up under:
\`%LOCALAPPDATA%\QoLTools\Backups\`

Other files in the selected extension folder are left untouched.

## Updating

After installation, use:

**QoL Tools → UPDATE → Update QoL Tools**

The updater downloads the public \`main\` branch, validates that the archive contains both managed folders, backs up the current folders, and synchronizes them with the repository.

Reload pyRevit after the updater reports success.

## Notes

- The repository is public; no credential is needed.
- The updater replaces the managed \`QoL Tools.Tab\` and \`lib\` folders. Local edits inside those folders will be overwritten.
- The updater does not modify Revit project files.
- If an update fails during file replacement, it attempts to restore the previous folders from its backup.
- The script should be tested on a non-production workstation before broad deployment.
