# -*- coding: utf-8 -*-
"""Tool Guide window for QoL Tools.

One shared reference window for the QoL tools: what each one does, how to use
it, and optional screenshots stored in lib/tooltips/<id>/.

To add a tool, append a dict to TOOLS. Markdown is not used; each entry is
plain text rendered with WPF TextBlocks in the QoL Everforest palette.
"""

import os

import clr
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

from System import Uri
from System.Diagnostics import Process
from System.Windows import CornerRadius, FontWeights, HorizontalAlignment, TextWrapping, Thickness
from System.Windows.Controls import Border, Image, TextBlock
from System.Windows.Interop import WindowInteropHelper
from System.Windows.Markup import XamlReader
from System.Windows.Media import Stretch
from System.Windows.Media.Imaging import BitmapCacheOption, BitmapImage

import qol_ui
import qol_wpf

HERE = os.path.dirname(os.path.abspath(__file__))
TIP_ROOT = os.path.join(HERE, "tooltips")
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg")
PANEL_ORDER = ("LINKS", "MODEL", "STAIRS", "VIEWS", "UPDATE")

# ---------------------------------------------------------------------------
# Guide content
# ---------------------------------------------------------------------------
TOOLS = [
    {
        "id": "by-manual-offset",
        "panel": "MODEL",
        "title": "Floor by Room",
        "group": "MODEL panel  /  Model Tools stack  /  Room to Floor Creator",
        "summary": (
            "Creates Revit Floor elements from Rooms you pick, using the Floor "
            "Type you choose and a Height Offset From Level that you type in."
        ),
        "steps": [
            "Open a floor plan view of the level where the floors should be created.",
            "Click Floor by Room - the Room to Floor Creator dialog opens.",
            "Choose the Floor Type from the list (types are sorted by name).",
            "Enter the Height Offset From Level. Plain numbers use project units, "
            "or add a unit such as 25 mm or -1 cm. The hint under the field turns "
            "green when the value is valid.",
            "Click Select Rooms in Revit..., pick one or more rooms in the model "
            "and finish the selection (Enter / Finish). Click the button again to "
            "change the rooms; cancelling the pick keeps the previous selection.",
            "Click Create Floors. The button is enabled only when a floor type, a "
            "valid offset and at least one room are present.",
        ],
        "notes": [
            "The creation level is taken from the active view, so run it from the "
            "correct floor plan.",
            "Floor outlines follow the room boundaries at the Finish face of the room.",
            "Each room is created in its own subtransaction: if one room fails "
            "(for example an open or invalid boundary), the other rooms are still "
            "created.",
            "After creation, the new floors replace the current selection so they "
            "are easy to find.",
            "The project needs at least one Floor Type and the active view needs a "
            "level.",
        ],
        "images": "by-manual-offset",
    },
    {
        "id": "check-stairs",
        "panel": "STAIRS",
        "title": "Stair Check",
        "group": "STAIRS panel  /  Stair Check",
        "summary": (
            "Checks component-based stairs against riser, tread and Blondel "
            "(2h + b) limits and highlights failed stairs RED in the active view."
        ),
        "steps": [
            "Open the plan or 3D view where failed stairs should be highlighted.",
            "Click Stair Check.",
            "Select one or more component-based stairs and press Finish / Enter. "
            "Only component-based stairs can be picked.",
            "Read the report in the pyRevit output window: every stair is listed "
            "PASS or FAIL with its riser (h), tread (b) and 2h+b values, and each "
            "failure lists the problems found.",
            "Failed stairs - together with their runs, landings and supports - are "
            "drawn RED in the active view. Passing stairs have this tool's previous "
            "red highlight cleared.",
            "Shift-click Stair Check instead to remove this tool's red overrides "
            "from selected stairs; other user overrides are left untouched.",
        ],
        "notes": [
            "Actual riser height: 165-175 mm. Actual tread depth: 260-300 mm. "
            "Blondel formula 2h + b: 610-630 mm.",
            "If the stair (instance or type) has custom length parameters named "
            "H and b, they are also compared with the actual values (1 mm "
            "tolerance). Missing H/b parameters are ignored; invalid ones are "
            "reported.",
            "Red highlighting needs a view that allows graphic overrides (not a "
            "view template); the checks still run without it.",
            "Stair IDs in the report are clickable and select the stair in Revit.",
            "The Shift-click cleanup only removes overrides that match this "
            "tool's exact red style (red lines, weight 8, solid fill, 45% "
            "transparency).",
        ],
        "images": "check-stairs",
    },
    {
        "id": "head-clearance",
        "panel": "STAIRS",
        "title": "Head Clearance",
        "group": "STAIRS panel  /  Head Clearance",
        "summary": (
            "Draws head-clearance lines and dimensions above stair runs and "
            "landings in the active section view, and marks the segments where "
            "something intrudes into the clearance zone."
        ),
        "steps": [
            "Open a section view that cuts through the stairs and make it active "
            "(the tool reports a note and stops in any other view type).",
            "Click Head Clearance. If stairs are already selected they are used "
            "automatically; otherwise you are prompted to pick the stairs "
            "(component stairs, runs, landings or a multistorey stair) and press "
            "Finish / Enter.",
            "Clearance lines are drawn 2100 mm above runs and 2200 mm above "
            "landings, following the pitch of the flight.",
            "Segments with something in the clearance zone get the FAIL line "
            "style (red, weight 10); clear segments get the OK style (blue, "
            "dashed). Dimensions are placed at the middle of each landing and at "
            "a nosing near the middle of each run.",
            "Read the report in the pyRevit output window: PASS/FAIL per stair, "
            "dimensions created versus expected, obstructing element IDs and "
            "notes.",
        ],
        "notes": [
            "Clearance criteria: stair runs 2100 mm, landings 2200 mm.",
            "Checked against host-model and visible linked-model solids in the "
            "active section: floors, roofs, ceilings, walls, structural framing, "
            "columns and foundations, generic models, stair runs, landings and "
            "supports, ducts and fittings, pipes and fittings, cable trays, "
            "conduits, mechanical equipment and lighting fixtures.",
            "Creates the line styles Headroom OK (blue, dashed) and Headroom FAIL "
            "(red, weight 10) if they do not exist, plus a Headroom Dash line "
            "pattern when the project has no Dash pattern.",
            "Dimension and detail lines are created in the active section view - "
            "use Ctrl+Z to undo them if needed.",
            "A selected MultistoryStairs is expanded into its stair copies, each "
            "checked at its level.",
            "PASS requires every clearance segment to pass and every expected "
            "dimension to be created.",
        ],
        "images": "head-clearance",
    },
    {
        "id": "view-align",
        "panel": "VIEWS",
        "title": "Views Align",
        "group": "VIEWS panel  /  Views Align",
        "summary": (
            "Arranges placed viewports and their titles on the active sheet in a "
            "horizontal row, vertical column or matrix, with set gaps, a chosen "
            "sort order and a chosen title position."
        ),
        "steps": [
            "Open the target sheet so it is the active view, then click Views Align.",
            "Select at least two placed viewports on that sheet and press "
            "Finish / Enter. Only viewports on the active sheet can be picked.",
            "In the Viewport Aligner window choose an Arrangement: Horizontal, "
            "Vertical or Matrix.",
            "Pick a Sort order: Detail Number (ascending / descending), View Name "
            "(A-Z / Z-A) or Current Position (auto). The first view in that order "
            "goes to the left (Horizontal) or top (Vertical) position; Matrix "
            "fills left to right, then top to bottom.",
            "When Arrangement is Matrix, a toggle button appears under Sort "
            "order to switch the matrix fill direction: on fills left to right "
            "then top to bottom (default), off fills top to bottom then left to "
            "right.",
            "Adjust the Horizontal gap and Vertical gap sliders (0-100 mm, "
            "default 30 mm). For Matrix, also set Columns and Rows - the two stay "
            "in sync.",
            "On the View titles page choose where titles sit around each view "
            "(8 positions, default Bottom Center) and the View to title gap "
            "(0-30 mm, default 5 mm).",
            "Choose the Sheet frame used for the preview and centre-line "
            "snapping: Title block or Sheet outline (Revit).",
            "Use the preview to fine-tune: drag a view to move the whole arranged "
            "block, wheel to zoom, drag empty space to pan, and use Reset "
            "position / Reset view to undo those preview changes. Snapping to the "
            "sheet centre lines is on by default; hold Ctrl while dragging to "
            "disable it. Green solid lines mean the block is aligned to a centre "
            "line; a warning appears if views would extend past the sheet edge.",
            "Click Apply to move the viewports and set the titles in one step; "
            "Cancel or Esc leaves the sheet untouched.",
        ],
        "notes": [
            "The active view must be a sheet; otherwise the tool asks you to open "
            "the target sheet first.",
            "Only placed viewports on the active sheet are accepted, and at least "
            "two valid viewports are needed.",
            "Matrix with Current Position (auto) orders the rows by where the "
            "views already sit; with the fill toggle off it orders the columns "
            "instead.",
            "Viewports without a displayed title label are skipped when placing "
            "titles.",
            "All moves happen in one Revit transaction, so a single Ctrl+Z undoes "
            "the whole arrangement.",
            "The preview is only a plan until Apply is pressed.",
        ],
        "images": "view-align",
    },
    {
        "id": "link-manager",
        "panel": "LINKS",
        "title": "Links Manager",
        "group": "LINKS panel  /  Links Manager  /  Visibility and Transfer tabs",
        "summary": (
            "Manages Revit links across views in two tabs: Visibility - choose "
            "which links show in the selected views and set By Host View or a view "
            "from the linked model; Transfer - copy a link's display settings from "
            "one source view to target views."
        ),
        "sections": [
            {
                "title": "Visibility tab",
                "steps": [
                    "Select one or more target views on the left (Ctrl/Shift-click "
                    "or Ctrl+A). The search box filters the view list; [T] marks "
                    "views that have a view template.",
                    "In the links list on the right, tick a link's checkbox to "
                    "show it in all selected views, or untick it to hide it. A "
                    "square means the link differs between the selected views. "
                    "Only the checkbox toggles visibility; clicking the name "
                    "selects the row.",
                    "Expand a link with its arrow to list its individual placed "
                    "instances; tick or untick instance rows to control instances "
                    "one by one. Use Show All / Hide All for every listed link, "
                    "Keep Ticked Only to show fully ticked links and hide mixed or "
                    "unticked ones, and Reset queued changes to discard queued "
                    "changes for the selected views. The Show links hidden in ALL "
                    "target views option and the Filter links box control which "
                    "links are listed.",
                    "To set how a link displays, select a link row (or an "
                    "instance row) from one linked RVT, pick By Host View or a "
                    "view from the linked model in the view combo (the search box "
                    "filters linked views by all words) and click Set for target "
                    "views. For an individual instance row, Inherit from type "
                    "removes the instance override so it follows its link type "
                    "again.",
                    "Views with queued changes are colored and grouped at the "
                    "top - the same queued change shares the same color. Nothing "
                    "is changed until you click Apply Changes.",
                ],
            },
            {
                "title": "Transfer tab",
                "steps": [
                    "Pick one source view on the left (single selection) and tick "
                    "one or more target views on the right (tick the checkbox or "
                    "the view name; Ctrl/Shift-click and Ctrl+A select rows "
                    "without ticking).",
                    "Choose the linked RVT to copy - search or select it from the "
                    "list - or tick Transfer ALL linked RVTs. Optionally tick "
                    "Transfer the linked view / display mode too to also copy the "
                    "source's display mode and linked view; otherwise each target "
                    "keeps its current linked view / display mode and only the "
                    "other link settings are copied. Tick Also transfer the "
                    "link's hidden / visible state to copy visibility too.",
                    "Check the summary box: it lists the source view's link "
                    "visibility, linked view, per-instance overrides, view "
                    "filters, view range, color fill, object styles, nested "
                    "links, discipline, phase, phase filter and detail level, and "
                    "warns when Custom mode is detected.",
                    "Click Queue Transfer. Repeat the steps to queue more "
                    "transfers if needed (Clear Queue removes all queued "
                    "transfers, and the source view itself is never a target).",
                    "Click Apply Changes to run the queued transfers; Cancel or "
                    "Esc leaves everything unchanged (you are asked whether to "
                    "discard pending changes).",
                ],
            },
        ],
        "notes": [
            "Apply Changes commits everything in one Revit transaction (Link "
            "tools), so a single Ctrl+Z undoes it. Queued transfers are applied "
            "first, then visibility changes, so visibility choices win.",
            "A queued transfer reads the source view's state at Apply time, not "
            "when you queue it.",
            "The view lists include project views that can host links - sheets, "
            "schedules, legends, drafting views and similar are excluded. Views "
            "with a template are marked [T]; a view template may block link "
            "changes and is reported in the output.",
            "Choosing a linked-model view needs rows from one linked RVT at a "
            "time, and the linked model must be loaded to list its views.",
            "Closing the window with pending changes asks whether to discard them.",
            "After Apply, a report lists counts and sections: errors, copy "
            "failures, skipped, settings copied, visibility changed, source-view "
            "settings changed and already in requested state.",
            "Explicit per-instance link overrides are copied during a transfer. "
            "For Custom mode, verify category visibility and overrides in the "
            "target views afterwards.",
        ],
        "images": "link-manager",
    },
    {
        "id": "change-material",
        "panel": "MODEL",
        "title": "Manage Material",
        "group": "MODEL panel  /  Manage Material  /  Change Wall / Floor Layer Function",
        "summary": (
            "Changes the compound-layer function for a chosen material in the "
            "used Basic Wall and Floor types of the active project."
        ),
        "steps": [
            "Click Manage Material. The tool collects the used Basic Wall and Floor "
            "types that have a compound structure, then lists every material "
            "found in their layers with how many wall types, floor types and "
            "layers use it.",
            "Pick the material to change (use the search box to filter the "
            "list) and choose the new layer function: Structure, Substrate, "
            "Insulation / Thermal-Air Layer, Finish 1, Finish 2, or Membrane "
            "(zero thickness only). Click Continue.",
            "Review the confirmation: it shows the material, the new function, "
            "the wall and floor types to modify (matching layers and instance "
            "counts), layers already using the function and the affected type "
            "names. Click Yes to continue.",
            "After the update a summary shows how many wall and floor types and "
            "layers were updated, and lists any type that could not be updated.",
        ],
        "notes": [
            "The tool edits the host type's compound structure, so every instance "
            "of an affected type is updated - including all placed instances "
            "(the instance count in the confirmation shows the impact).",
            "Only the active document is modified; linked models and unused types "
            "are not touched.",
            "Membrane can only be assigned to zero-thickness layers. If any "
            "matching layer has thickness, the whole operation stops and no types "
            "are changed.",
            "Layers that already have the chosen function are skipped; if nothing "
            "needs changing the tool tells you so.",
            "Each type is updated in its own subtransaction, so one invalid type "
            "does not stop the others; changes are committed in one transaction "
            "(Ctrl+Z undoes the run).",
            "A read-only document or a project without used compound walls/floors "
            "is reported and nothing changes.",
        ],
        "images": "change-material",
    },
    {
        "id": "type-marks",
        "panel": "MODEL",
        "title": "Type Marks",
        "group": "MODEL panel  /  Type Marks",
        "summary": (
            "Pick family types from a list and number them by size or set the same "
            "Type Mark on all selected types."
        ),
        "steps": [
            "Click Type Marks. The window lists every model type in the project "
            "that has an editable Type Mark. Types of elements you had selected "
            "before running are ticked already.",
            "Filter the list with the search box (all words, any order, matched "
            "against category, family : type and current mark), the Category "
            "dropdown, Placed types only (on by default) and Show ticked only. "
            "Tick all shown / Untick all shown act on the currently filtered list.",
            "Tick the types whose Type Mark should change - the checkboxes in the "
            "list are the selection.",
            "In the right panel choose the Mode: Number by size (base.1, base.2 "
            "...) or Same mark for all, then enter the Type mark (or base) text.",
            "In number mode, choose the source parameters for Fire resistance, "
            "Width and Height (project parameter names, or (none)). The New column "
            "previews the resulting marks as you change ticks and settings.",
            "Click Apply. The Type Marks are written to the ticked types and a "
            "message reports how many types were updated; Cancel leaves them "
            "unchanged.",
        ],
        "notes": [
            "Numbering order: category, then types without NO in the fire "
            "resistance value first, then unknown-size types, then width, height "
            "and name. Types with the same category, fire, width and height get "
            "the same number (for example DOOR.1, DOOR.2 ...); fire rating does "
            "not change the number.",
            "Types with no size values at all each get their own number.",
            "A parameter value is read from the type, or from its instances when "
            "the type has no such parameter and all instances agree. If instances "
            "disagree, the preview shows ? and Apply stays disabled until the "
            "problem is resolved.",
            "Apply is enabled only when at least one type is ticked, a mark/base "
            "is entered and there are no conflicting values.",
            "Only model categories with an editable Type Mark parameter are "
            "listed; changes are made in one transaction (Ctrl+Z undoes them).",
        ],
        "images": "type-marks",
    },
    {
        "id": "attached-groups",
        "panel": "VIEWS",
        "title": "Attached Groups",
        "group": "VIEWS panel  /  Attached Groups  /  Attached Detail Group Manager",
        "summary": (
            "Shows or hides attached Detail Groups on Model Group instances in the "
            "active view, in bulk."
        ),
        "steps": [
            "Activate a supported view containing Model Group instances - floor "
            "plan, ceiling plan, section, elevation, engineering plan, area plan "
            "or detail view (not a view template).",
            "Click Attached Groups. The Attached Detail Group Manager lists the "
            "Model Group types visible in the active view, with each compatible "
            "attached Detail Group as a checkbox. A box starts checked when that "
            "Detail Group is shown on at least one compatible instance in this "
            "view.",
            "Check a Detail Group to show it, uncheck it to hide it. The search "
            "box filters by Detail Group or Model Group name without resetting "
            "your choices; Select All / Select None affect only the currently "
            "shown (filtered) results.",
            "Click Apply. Every compatible Model Group instance in the active view "
            "is set to the chosen state (checked = show, unchecked = hide). "
            "Cancel closes the window without changes.",
        ],
        "notes": [
            "Only attached Detail Groups that are compatible with the Model Group "
            "instances in the active view are listed. No groups are created, "
            "deleted or ungrouped.",
            "Searching only filters the list - checkbox state is preserved, and "
            "the counter shows how many Detail Groups are shown out of the total.",
            "Each change is applied in its own subtransaction, so one failure "
            "does not stop the others; if any change fails, an alert lists the "
            "failed items. There is no success popup on a clean run.",
            "The active view must be a supported non-template view; otherwise the "
            "tool explains why and stops.",
            "Changes are committed in one transaction - Ctrl+Z undoes the run.",
        ],
        "images": "attached-groups",
    },
    {
        "id": "update-reload",
        "panel": "UPDATE",
        "title": "Update & Reload",
        "group": "UPDATE panel  /  Update & Reload",
        "summary": (
            "Downloads the latest public QoL Tools from GitHub, backs up the "
            "current installation, replaces the extension files and reloads "
            "pyRevit automatically on success."
        ),
        "steps": [
            "Click Update & Reload. A PowerShell updater window opens - no GitHub "
            "account, token or Git installation is needed.",
            "The updater downloads the current main branch of "
            "Pesochek33/PyRevit-Scripts from GitHub, extracts and validates it, "
            "and backs up your installed extension to "
            "%LOCALAPPDATA%\\QoLTools\\Backups\\Update_<timestamp>.",
            "It replaces the managed folders QoL Tools.Tab and lib in the "
            "installed extension with the repository version. The lib\\fonts "
            "folder is preserved (copied only if missing) because Revit keeps the "
            "font file locked while running.",
            "If installing fails, the updater restores the previous files from "
            "the backup and reports the error in the PowerShell window.",
            "When the updater finishes, the tool shows a message in Revit. On "
            "success pyRevit reloads automatically; on failure it tells you to "
            "review the PowerShell window and use Reload PyRevit or restart Revit "
            "if needed.",
        ],
        "notes": [
            "The updater pulls from the public GitHub repository's main branch, so "
            "changes must be committed and pushed to main before other PCs can "
            "download them.",
            "Requires Internet access to github.com. Press Enter in the updater "
            "window when prompted so it can close.",
            "Any local edits inside the managed folders QoL Tools.Tab or lib are "
            "overwritten by the repository version - push them to GitHub first.",
            "Backups are kept under %LOCALAPPDATA%\\QoLTools\\Backups\\ for manual "
            "recovery.",
        ],
        "images": "update-reload",
    },
    {
        "id": "copy-views-and-sheets",
        "panel": "LINKS",
        "title": "Copy Views and Sheets",
        "group": "LINKS panel  /  Copy Views and Sheets  /  Link Views",
        "summary": (
            "Recreates the views of loaded Revit links in this model, one set "
            "per link copy, sets each view to By Linked View and copies the "
            "links' sheets and viewport placements."
        ),
        "steps": [
            "Load the linked models in the host model and click Copy Views "
            "and Sheets. If no loaded links are found, a message tells you so.",
            "In the Link Views window tick the link copies to copy from. "
            "Each link is listed as BLD A or BLD B: B marks mirrored copies "
            "(a reflected link transform), and a number is added when "
            "several copies share a letter.",
            "Tick the View types to recreate: Floor plans, Ceiling plans, "
            "Structural plans, Sections, Elevations and Detail views.",
            "Optionally tick Only views placed on sheets in the link to "
            "limit the source views. Keep Copy sheets and view placements "
            "ticked to also recreate the link's sheets; untick it to bring "
            "views only.",
            "Click Create and wait for the run to finish. A report lists "
            "views created, views re-assigned, sheets created, views placed, "
            "failures and notes.",
        ],
        "notes": [
            "Scope boxes and levels are copied per link copy and named "
            "'<name> - BLD A' (or BLD B); the new views and levels are "
            "assigned to the matching scope box.",
            "Views are named '<view name> - BLD A' and set to By Linked View "
            "with the matching view from that link copy. Other copies of the "
            "same link type are hidden in the view so only one building "
            "shows.",
            "Sheets are numbered '<letter>-<original number>' (for example "
            "A-101 and B-101) and named '<sheet name> - BLD A'. Sheet text, "
            "annotation and sheet parameters are copied; the sheet number is "
            "never copied.",
            "New sheets are created without a title block, and schedule "
            "instances are not placed - both are listed in the report notes.",
            "Drafting views are copied once per building; legends are shared "
            "between buildings and need at least one existing legend in the "
            "host model. Elevations need at least one floor plan in the "
            "host model.",
            "Running the tool again updates existing views and sheets with "
            "the same name or number instead of creating duplicates.",
        ],
        "images": "copy-views-and-sheets",
    },
    {
        "id": "annotation-crop",
        "panel": "LINKS",
        "title": "Adjust Annotation Crop Offsets",
        "group": "LINKS panel  /  Adjust Annotation Crop Offsets",
        "summary": (
            "Sets the top, bottom, left and right annotation crop margins for "
            "selected viewports on the active sheet, in paper-space "
            "millimetres, and can switch Annotation Crop on for those views."
        ),
        "steps": [
            "Open the sheet with the views to adjust, then click Adjust "
            "Annotation Crop Offsets.",
            "Select one or more viewports on that sheet. If nothing is "
            "selected, pick viewports in the view and press Finish / Enter. "
            "Only viewports on the active sheet can be picked.",
            "In the dialog enter the Top, Bottom, Left and Right offsets in "
            "paper-space millimetres (printed size). Values below 3.175 mm "
            "(the Revit API minimum) are rejected.",
            "Keep Turn on Annotation Crop for these views ticked to switch "
            "Annotation Crop on for the views; untick it to change only the "
            "offsets.",
            "Click Apply and check the confirmation summary (sheet, views "
            "and offset values), then confirm to update the views.",
            "Read the result dialog: it lists the updated views and any "
            "skipped or failed views with the reason.",
        ],
        "notes": [
            "Works only in a project document from an active sheet; in any "
            "other view the tool explains what to open and stops.",
            "Only the annotation crop offsets and the Annotation Crop on/off "
            "flag are changed - the model crop region and the viewport "
            "placement on the sheet are not touched.",
            "The values are paper-space millimetres, so they mean the same "
            "printed margin at any view scale.",
            "Views that do not support Annotation Crop, or where Annotation "
            "Crop is controlled by a view template or is read-only, are "
            "reported as skipped or failed.",
            "Several selected viewports that show the same view are updated "
            "once. Each view is changed in its own transaction named "
            "'Adjust Annotation Crop - <view name>'.",
            "Cancelling the dialog or the confirmation leaves the model "
            "unchanged.",
        ],
        "images": "annotation-crop",
    },
    {
        "id": "wall-compliance",
        "panel": "MODEL",
        "title": "Wall Compliance",
        "group": "MODEL panel  /  Wall Compliance",
        "summary": (
            "Checks host-model walls against level-specific client profiles "
            "and reports matching, non-matching and not-checked walls; the "
            "results can be selected or temporarily isolated in the active "
            "view."
        ),
        "steps": [
            "Click Wall Compliance. A profile is available for every level in "
            "the project; levels without a saved profile start with every "
            "criterion unticked.",
            "Under Search and comparison choose the Search scope (Active View "
            "or Entire Project), the Find mode (Non-matching walls or "
            "Matching walls) and the Length tolerance in cm (default 0.1 cm, "
            "about 1 mm). Tick Exclude walls belonging to model groups to "
            "ignore grouped walls.",
            "In Level-specific client profile pick a level in Edit profile "
            "for level. Keep Use this level profile ticked to enable it, "
            "then tick only the parameters the client requires for that "
            "level and enter or choose their expected values.",
            "The criteria are Base Constraint, Base Offset (cm), Top "
            "Constraint (a level or Unconnected), Top Offset (cm), Base "
            "Extension Distance (cm) and Top Extension Distance (cm). Length "
            "values are in centimetres and may be negative.",
            "Repeat for the other levels, or use Copy current profile to and "
            "Copy Profile to reuse the current setup on another level.",
            "Click Run Check. The report preview lists the results and the "
            "status line counts walls checked, matching, non-matching, not "
            "checked and selected by the current mode.",
            "Click Save Profiles to keep the profiles and settings for "
            "future runs. Click Select Results to select the mode's walls, "
            "or Isolate Results to temporarily isolate them in the active "
            "view.",
        ],
        "notes": [
            "Which profile applies: with Active View in a plan view, the "
            "plan's level chooses the profile and every wall visible in that "
            "view is checked. Base Constraint is then checked as an ordinary "
            "criterion, so misassigned walls are caught. With Entire Project "
            "or any non-plan view, each wall's Base Constraint chooses its "
            "profile.",
            "An Active View check requires the selected profile level to "
            "match the active plan view's level; otherwise no walls are "
            "checked and the report says so.",
            "Walls whose level has no enabled profile, or a profile with no "
            "ticked criteria, are listed as not checked and left out of both "
            "the matching and non-matching sets.",
            "Only walls in the host model are checked - walls inside linked "
            "models are not inspected. The tool never modifies walls, "
            "parameters, geometry, joins or groups.",
            "Length criteria compare in centimetres within the tolerance. A "
            "parameter that is missing on a wall is reported as a failed "
            "criterion.",
            "Profiles and settings are saved per computer in "
            "%APPDATA%\\QoLTools\\wall_compliance.json, not in the Revit "
            "project. Profiles are keyed by level id, so a deleted and "
            "recreated level needs its profile set again.",
            "Isolate Results includes other members of the same model group "
            "when needed so Revit can isolate grouped walls; use Revit's "
            "Reset Temporary Hide/Isolate to restore the view.",
        ],
        "images": "wall-compliance",
    },
    {
        "id": "check-dist",
        "panel": "MODEL",
        "title": "DimCheck",
        "group": "MODEL panel  /  Model Tools stack  /  Room Distance Check",
        "summary": (
            "Checks selected Rooms for wall gaps, door and window sizes and "
            "distances, and curtain-wall grid spacing that are not multiples "
            "of a chosen step, can highlight failing elements and can "
            "dimension the wrong values."
        ),
        "steps": [
            "Open a plan view and preselect the Rooms to check if you like, "
            "then click DimCheck. Preselected Rooms are counted in the "
            "window.",
            "In the Room Distance Check window set the step (default 10 mm), "
            "the Allowed deviation (default 0.01 mm), the largest wall gap to "
            "measure (default 10000 mm) and the Minimum overlap of opposing "
            "walls (default 100 mm).",
            "Keep Check spacing between adjacent curtain-wall grid lines only "
            "ticked to include curtain-wall grid spacing; curtain-wall panel "
            "and edge spacings are excluded.",
            "Optionally tick Select elements with wrong results after the "
            "check and Temporarily highlight failing elements in the active "
            "view.",
            "Click Select Rooms in Revit..., pick one or more Rooms and press "
            "Finish / Enter. Click Run once the selected room count is right.",
            "Read the report in the pyRevit output window: every Room lists "
            "its boundary walls, wrong wall gaps, door and window values and "
            "openings, and optional curtain-wall grid findings.",
            "If wrong values were found, the result window offers Place "
            "dimensions to dimension them in the active view. Click Close to "
            "skip it.",
            "Shift-click DimCheck instead to clear this tool's highlight "
            "from the active view.",
        ],
        "notes": [
            "What is checked: gaps between opposing wall faces inside each "
            "Room, clear distances along each Room side (corner to opening "
            "and opening to opening), Width, Height, Sill height and Head "
            "height of doors and windows, and optionally spacing between "
            "adjacent curtain-wall grid lines.",
            "A value passes when it is within the Allowed deviation of a "
            "multiple of the step.",
            "Distance and width dimensions are placed in a plan view; sill, "
            "head and height dimensions need a section or elevation view "
            "facing the wall. Curtain-wall heights are reported only. "
            "Openings not visible in the active view are skipped.",
            "Only host-model walls and the doors and windows hosted in them "
            "are checked; linked models, curtain-wall doors and curved sides "
            "are not. Opening edges come from the family Width and are kept "
            "only if the family reference planes agree.",
            "Opposing wall pairs further apart than the maximum gap, or "
            "overlapping by less than the minimum overlap, are ignored.",
            "The temporary highlight is an orange graphic override saved per "
            "view; Shift-click removes it and restores the previous "
            "overrides. Highlighting needs a view that allows graphic "
            "overrides.",
            "Placed dimensions go into the active view in one transaction, so "
            "a single Ctrl+Z removes them. The settings are not saved between "
            "runs.",
        ],
        "images": "check-dist",
    },
    {
        "id": "auto-join",
        "panel": "MODEL",
        "title": "AutoJoin",
        "group": "MODEL panel  /  Model Tools stack  /  Join Geometry by Material",
        "summary": (
            "Finds touching walls and floors that share a material and joins "
            "them, with filters for scope, pair type, worksets and model "
            "groups, and a preview-only mode that changes nothing."
        ),
        "steps": [
            "Click AutoJoin. The Join Geometry by Material window opens.",
            "In Which elements choose Entire project (including elements "
            "inside groups) or Current selection only (selected groups are "
            "expanded), and optionally tick Only elements visible in the "
            "active view.",
            "In Join these pairs tick the pair types to attempt: Wall - "
            "Floor (on by default), Wall - Wall and Floor - Floor. Only "
            "touching pairs are considered.",
            "Under Same material means choose Core (structural layer) "
            "materials are the same or Any shared material (includes finish "
            "layers), and optionally type words in Material name contains to "
            "limit the run to matching material names.",
            "In Worksets tick the worksets to limit the run; with none "
            "ticked all worksets are included (the list is disabled in a "
            "non-workshared project).",
            "Check the Safety options: Also try joins between DIFFERENT "
            "groups / group and non-group is on by default. Tick Preview "
            "only first to list the pairs that would be attempted without "
            "changing the model.",
            "Click Run and read the report in the pyRevit output window. Run "
            "again with Preview only unticked to apply the joins.",
        ],
        "notes": [
            "Candidates are touching wall and floor pairs found from their "
            "bounding boxes (within 5 mm). Only Basic walls and floors with a "
            "compound structure take part.",
            "Core mode compares the primary (thickest structural layer) "
            "material; Any shared material mode compares all layer "
            "materials. Pairs already joined, of an unticked pair type, of a "
            "different material or blocked by the group rule are counted in "
            "the report.",
            "With the cross-group option unticked, only elements in the same "
            "group instance or both ungrouped are joined. Revit applies a "
            "join made inside a group to that group instance only.",
            "Apply runs in one transaction, so a single Ctrl+Z undoes all "
            "joins. Each pair is attempted separately: a refused join is "
            "listed with Revit's message and does not stop the other pairs.",
            "Join warnings raised by Revit are suppressed during the run. "
            "Element ids in the report are links that select the element.",
            "If the pyRevit output window is unavailable, the report opens as "
            "a text file in Notepad. The tool works on project documents "
            "only, not families.",
        ],
        "images": "auto-join",
    },
    {
        "id": "dim-spacing",
        "panel": "VIEWS",
        "title": "DimOffset",
        "group": "VIEWS panel  /  DimOffset",
        "summary": (
            "Spaces parallel linear dimensions evenly on both sides of a "
            "fixed dimension, measured in paper-space millimetres."
        ),
        "steps": [
            "Click DimOffset. If no linear dimension is selected, pick the "
            "dimensions to space and press Finish / Enter; otherwise the "
            "current selection is used.",
            "Click the dimension that should stay in place - it becomes the "
            "fixed row. Only linear dimensions parallel to it take part.",
            "Enter the spacing between dimension lines in millimetres on "
            "paper (default 8 mm) and click Apply.",
            "The other dimensions are moved to equal gaps from the fixed "
            "one, keeping their original side and order.",
        ],
        "notes": [
            "Distances are paper millimetres: the value is scaled by the "
            "active view scale, so the printed spacing is the same at any "
            "scale.",
            "Dimensions on each side of the fixed dimension are grouped into "
            "rows: dimensions closer than 2 mm on paper to the previous one "
            "count as the same row and stay side by side.",
            "Pinned dimensions and dimensions that are not parallel to the "
            "fixed one are skipped and counted in a message.",
            "Angular, radial and spot dimensions are ignored. All moves "
            "happen in one transaction, so Ctrl+Z undoes the whole run.",
            "The spacing is not saved between runs; the dialog starts at 8 mm "
            "every time. Cancel or Esc leaves the dimensions unchanged.",
        ],
        "images": "dim-spacing",
    },
    {
        "id": "window-spots",
        "panel": "VIEWS",
        "title": "Window Spots",
        "group": "VIEWS panel  /  Window Spots",
        "summary": (
            "Places spot elevations at the head and/or sill height of "
            "selected windows in an elevation, section or detail view, with "
            "optional leaders and a chosen spot elevation type."
        ),
        "steps": [
            "Open an elevation, section or detail view showing the windows, "
            "then click Window Spots.",
            "Select one or more windows before running, or pick them when "
            "prompted and press Finish / Enter. Only windows are accepted.",
            "In the settings window tick Head height and/or Sill height, and "
            "choose the Leader side (Right or Left) and the Spot elevation "
            "type from the project's spot elevation types.",
            "Optionally tick Leader and Leader shoulder, and set the Leader "
            "length in millimetres on paper (default 10 mm).",
            "Click Apply. Spot elevations are placed on every selected window "
            "and a message reports how many were placed and lists skipped "
            "windows with the reason.",
        ],
        "notes": [
            "The spot elevation is placed on the first usable horizontal edge "
            "at the window head or sill height: the host wall opening is "
            "tried first, then the window family geometry. Edges within 2 mm "
            "of the head or sill height count.",
            "Head spots are annotated just below the head edge and sill spots "
            "just above the sill edge. With a leader, head and sill spots "
            "share one aligned text column on the chosen side; the elbow "
            "steps inward by 3 mm on paper (the leader shoulder).",
            "Windows that are not visible in the active view, or in an "
            "elevation do not face the view, are skipped and listed.",
            "Settings (head, sill, leader, shoulder, side, leader length and "
            "spot type name) are remembered from the last accepted run in "
            "the pyRevit configuration for this tool; the spot type is "
            "matched by name, so a project without that type falls back to "
            "the first type in the list.",
            "The tool needs at least one spot elevation type in the project "
            "and reports a message if there are none. All placements happen "
            "in one transaction, so Ctrl+Z undoes the run.",
            "Pressing Esc while picking windows is not treated as an error.",
        ],
        "images": "window-spots",
    },
]

XAML = u"""
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="QoL Tools - Tool Guide"
        Width="1020" Height="700" MinWidth="860" MinHeight="560"
        WindowStartupLocation="CenterScreen"
        FontFamily="Segoe UI" FontSize="13" UseLayoutRounding="True"
        Background="#2D353B" Foreground="#D3C6AA"
        TextOptions.TextFormattingMode="Display"
        TextOptions.TextRenderingMode="ClearType">
  <Window.Resources>
@PILL@
    <Style x:Key="ToolItem" TargetType="{x:Type ListBoxItem}">
      <Setter Property="Foreground" Value="#D3C6AA"/>
      <Setter Property="Margin" Value="0,0,0,4"/>
      <Setter Property="Padding" Value="12,10"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="{x:Type ListBoxItem}">
            <Border x:Name="Face" CornerRadius="8" Background="Transparent"
                    BorderThickness="1.5" BorderBrush="Transparent"
                    Padding="{TemplateBinding Padding}">
              <ContentPresenter/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="Face" Property="Background" Value="#3D484D"/>
              </Trigger>
              <Trigger Property="IsSelected" Value="True">
                <Setter TargetName="Face" Property="Background" Value="#3D484D"/>
                <Setter TargetName="Face" Property="BorderBrush" Value="#A7C080"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
  </Window.Resources>
  <DockPanel>
    <Border DockPanel.Dock="Bottom" Padding="16,12" Background="#2F383D">
      <DockPanel>
        <Button x:Name="CloseButton" DockPanel.Dock="Right" Content="Close"
                Style="{StaticResource Pill}" Background="#A7C080"
                BorderBrush="#CFE0AD" Foreground="#1F2628"/>
        <TextBlock x:Name="FooterHint" VerticalAlignment="Center"
                   Foreground="#9DA9A0"
                   Text="Select a tool to read what it does and how to use it."/>
      </DockPanel>
    </Border>
    <Border x:Name="NavPane" DockPanel.Dock="Left" Width="260" Background="#333C43" Padding="12">
      <DockPanel>
        <StackPanel DockPanel.Dock="Top" Margin="4,2,4,10">
          <TextBlock Text="TOOL GUIDE" Foreground="#A7C080" FontWeight="Bold"
                     FontSize="12"/>
          <TextBlock Text="QoL Tools" Foreground="#9DA9A0" FontSize="12"
                     Margin="0,2,0,0"/>
        </StackPanel>
        <ScrollViewer x:Name="NavScroller" VerticalScrollBarVisibility="Auto"
                      HorizontalScrollBarVisibility="Disabled" Focusable="False">
          <StackPanel x:Name="NavPanel" Margin="0,0,18,0"/>
        </ScrollViewer>
      </DockPanel>
    </Border>
    <ScrollViewer x:Name="Scroller" VerticalScrollBarVisibility="Auto"
                  Focusable="False">
      <StackPanel x:Name="Content" Margin="28,24,28,28"/>
    </ScrollViewer>
  </DockPanel>
</Window>
""".replace("@PILL@", qol_wpf.PILL_STYLE)


def _brush(rgb, alpha=255):
    from System.Windows.Media import Color, SolidColorBrush
    return SolidColorBrush(Color.FromArgb(alpha, rgb[0], rgb[1], rgb[2]))


def _safe(handler):
    """WPF event errors should not take Revit down."""
    def wrapped(sender, args):
        try:
            handler(sender, args)
        except Exception as error:
            print("Tool Guide window: {}".format(error))
    return wrapped


def _text(text, size, color, weight=None, margin=(0, 0, 0, 0), line_height=None):
    block = TextBlock()
    block.Text = text
    block.FontSize = size
    block.Foreground = _brush(color)
    block.TextWrapping = TextWrapping.Wrap
    block.Margin = Thickness(*margin)
    if weight is not None:
        block.FontWeight = weight
    if line_height is not None:
        block.LineHeight = line_height
        block.LineStackingStrategy = _line_stacking()
    return block


def _line_stacking():
    from System.Windows import LineStackingStrategy
    return LineStackingStrategy.MaxHeight


def _heading(text):
    palette = qol_ui.GRAPHITE
    return _text(text, 13, palette["approve"], FontWeights.Bold,
                 margin=(0, 22, 0, 8))


def _find_images(folder_name):
    if not folder_name:
        return []
    folder = os.path.join(TIP_ROOT, folder_name)
    if not os.path.isdir(folder):
        return []
    names = []
    for name in os.listdir(folder):
        if os.path.splitext(name)[1].lower() in IMAGE_EXTENSIONS:
            names.append(name)
    names.sort(key=lambda value: value.lower())
    return [os.path.join(folder, name) for name in names]


def _image_control(path):
    bitmap = BitmapImage()
    bitmap.BeginInit()
    bitmap.CacheOption = BitmapCacheOption.OnLoad
    bitmap.UriSource = Uri(path)
    bitmap.EndInit()
    bitmap.Freeze()

    image = Image()
    image.Source = bitmap
    image.Stretch = Stretch.Uniform
    image.MaxWidth = 680
    image.MaxHeight = 520
    image.HorizontalAlignment = HorizontalAlignment.Left

    frame = Border()
    frame.Background = _brush(qol_ui.GRAPHITE["field"])
    frame.CornerRadius = CornerRadius(8)
    frame.Padding = Thickness(6)
    frame.Margin = Thickness(0, 0, 0, 12)
    frame.Child = image
    return frame


def _render(content, tool):
    palette = qol_ui.GRAPHITE
    content.Children.Clear()

    content.Children.Add(_text(tool.get("title", ""), 24, palette["text"],
                               FontWeights.SemiBold))
    if tool.get("group"):
        content.Children.Add(_text(tool["group"], 12, palette["muted"],
                                   margin=(0, 4, 0, 0)))
    if tool.get("summary"):
        content.Children.Add(_text(tool["summary"], 14, palette["text"],
                                   margin=(0, 16, 0, 0), line_height=21))

    steps = tool.get("steps") or []
    sections = tool.get("sections") or []
    if steps or sections:
        content.Children.Add(_heading("How to use"))
        for index, step in enumerate(steps, 1):
            content.Children.Add(_text(u"{}.  {}".format(index, step), 13,
                                       palette["text"], margin=(0, 0, 0, 7),
                                       line_height=19))
        for section in sections:
            section_title = section.get("title")
            if section_title:
                content.Children.Add(_text(section_title, 13, palette["text"],
                                           FontWeights.SemiBold,
                                           margin=(0, 12, 0, 6)))
            for index, step in enumerate(section.get("steps") or [], 1):
                content.Children.Add(_text(u"{}.  {}".format(index, step), 13,
                                           palette["text"], margin=(0, 0, 0, 7),
                                           line_height=19))

    notes = tool.get("notes") or []
    if notes:
        content.Children.Add(_heading("Notes"))
        for note in notes:
            content.Children.Add(_text(u"\u2022  " + note, 13, palette["muted"],
                                       margin=(0, 0, 0, 6), line_height=19))

    images = _find_images(tool.get("images"))
    if images:
        content.Children.Add(_heading("Screenshots"))
        for path in images:
            content.Children.Add(_image_control(path))
    elif tool.get("images"):
        content.Children.Add(_heading("Screenshots"))
        content.Children.Add(_text(
            u"No screenshots yet - drop PNG or JPG files into "
            u"lib/tooltips/{}/.".format(tool["images"]),
            12.5, palette["muted"]))


def _grouped_tools():
    """Return [(panel, [tool, ...]), ...] in tab order, then any extra panels."""
    groups = []
    by_panel = {}
    for tool in TOOLS:
        panel = tool.get("panel", "OTHER")
        if panel not in by_panel:
            by_panel[panel] = (panel, [])
            groups.append(by_panel[panel])
        by_panel[panel][1].append(tool)

    def rank(item):
        panel = item[0]
        if panel in PANEL_ORDER:
            return (0, PANEL_ORDER.index(panel))
        return (1, panel.lower())

    groups.sort(key=rank)
    return groups


def _install_wheel_scrolling(window, nav_pane, nav_scroller, content_scroller):
    """Send mouse-wheel notches to the pane under the cursor.

    The preview event runs before any ListBox inside the nav can swallow the
    wheel, and scrolling the ScrollViewer directly avoids focus requirements.
    """
    def on_wheel(sender, args):
        target = nav_scroller if nav_pane.IsMouseOver else content_scroller
        if target.ScrollableHeight > 0 and args.Delta != 0:
            offset = target.VerticalOffset - (args.Delta / 120.0) * 64.0
            if offset < 0.0:
                offset = 0.0
            elif offset > target.ScrollableHeight:
                offset = target.ScrollableHeight
            target.ScrollToVerticalOffset(offset)
            args.Handled = True
    window.PreviewMouseWheel += _safe(on_wheel)


def build_window():
    """Create and populate the Tool Guide window without showing it."""
    from System.Windows.Controls import ListBox, ScrollBarVisibility, ScrollViewer
    from System.Windows.Media import Brushes

    palette = qol_ui.GRAPHITE

    window = XamlReader.Parse(qol_wpf.themed_xaml(XAML, palette))
    qol_wpf.apply_theme(window, palette["accent"], palette["text"])
    window.Background = _brush(palette["bg"])
    window.Foreground = _brush(palette["text"])
    qol_wpf.own(window)
    qol_wpf.fit_window(window)

    find = window.FindName
    nav = find("NavPanel")
    content = find("Content")
    close_button = find("CloseButton")
    tool_lists = []
    _install_wheel_scrolling(window, find("NavPane"), find("NavScroller"),
                             find("Scroller"))

    def make_handler(box, tools):
        def on_selection(sender, args):
            index = box.SelectedIndex
            if index < 0 or index >= len(tools):
                return
            for other in tool_lists:
                if other is not box:
                    other.SelectedIndex = -1
            _render(content, tools[index])
        return _safe(on_selection)

    for panel, tools in _grouped_tools():
        header = _text(panel + " panel", 11, palette["approve"], FontWeights.Bold,
                       margin=(4, 14, 0, 4))
        nav.Children.Add(header)

        box = ListBox()
        box.Background = Brushes.Transparent
        box.BorderThickness = Thickness(0)
        ScrollViewer.SetHorizontalScrollBarVisibility(box, ScrollBarVisibility.Disabled)
        ScrollViewer.SetVerticalScrollBarVisibility(box, ScrollBarVisibility.Disabled)
        box.ItemContainerStyle = window.FindResource("ToolItem")
        for tool in tools:
            box.Items.Add(tool.get("title", tool.get("id", "Tool")))
        box.SelectionChanged += make_handler(box, tools)
        tool_lists.append(box)
        nav.Children.Add(box)

    def on_close(sender, args):
        window.Close()

    close_button.Click += _safe(on_close)
    close_button.IsCancel = True

    if tool_lists and tool_lists[0].Items.Count:
        tool_lists[0].SelectedIndex = 0

    return window


def show_guide():
    """Open the Tool Guide window (modal)."""
    build_window().ShowDialog()
