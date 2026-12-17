WALL COMPLIANCE - pyRevit bundle
Version: 0.1
Target: Revit 2025 + pyRevit + IronPython 2.7

INSTALL
1. Copy the complete "Wall Compliance.pushbutton" folder into your active:
   ...\QoL Tools.tab\MODEL.panel\
2. Confirm that script.py and icon.png are directly inside the pushbutton folder.
3. Run pyRevit's Reload command (or restart Revit).
4. Open a project and launch MODEL > Wall Compliance.

FIRST RUN
- Profiles are created automatically for every project Level.
- Newly created profiles start with all criteria unchecked intentionally.
  This prevents the tool from assuming client requirements that you have not set.
- Select a level in "Edit profile for level".
- Tick each criterion the client wants enforced, then enter/select its expected value.
- Repeat for each level, or use "Copy Profile" to copy a profile to another level.
- Click "Save Profiles". Profiles are stored in the pyRevit script configuration
  and are retained between runs on this computer.

CRITERIA
- The wall's associated base Level determines which level profile is applied.
  For Revit Walls this is represented by Base Constraint / Element.LevelId; walls
  do not have a separate independent Schedule Level in the same way some other
  categories do.
- Base Constraint remains available as an explicit criterion. Because it is also
  used to assign the profile, checking it against that same profile level will
  normally be redundant, but it can be retained as a visible client rule.
- Base Offset, Top Offset, Base Extension Distance and Top Extension Distance are
  compared in millimetres.
- Level constraints are selected from the levels in the current project.
- Top Constraint also supports Unconnected.
- Length comparison uses the tolerance shown in the window (default 1 mm).
- Negative offsets/distances are permitted.

RUN MODES
- Active View: checks walls returned by a view-scoped collector for the active view.
- Entire Project: checks walls in the current host document.
- Non-matching walls: walls that fail at least one enabled criterion.
- Matching walls: walls that pass every enabled criterion.
- Walls whose associated base Level has no enabled profile are listed as NOT CHECKED and
  are excluded from both matching and non-matching result sets.
- Select Results selects only the result walls.
- Isolate Results temporarily isolates result walls in the active view. If a result
  wall belongs to a model group, the script also includes the group's members so
  Revit can isolate the group correctly. This may leave other group members visible.
- Use Revit's Reset Temporary Hide/Isolate control to restore the view.

SCOPE / LIMITATIONS
- This version checks walls in the current host model only; it does not inspect
  walls inside Revit links.
- It does not modify wall parameters, geometry, joins, or groups.
- The extension distance checks read the wall instance parameters Base Extension
  Distance and Top Extension Distance. They are not per-compound-layer checks.
- A parameter that is unavailable on a wall is reported as a failed criterion.
- Profiles are keyed by Revit Level ElementId. If levels are deleted/recreated,
  configure the replacement level's profile again.

TROUBLESHOOTING
- If the button does not appear, verify the pushbutton folder is under MODEL.panel
  in the extension that pyRevit is currently loading, then reload pyRevit.
- If the window opens but a project-specific operation fails, send the complete
  pyRevit error output and a screenshot of the selected level profile.

This is an initial implementation. It has been syntax-checked in the build
container but has not yet been executed inside your Revit 2025 environment.
