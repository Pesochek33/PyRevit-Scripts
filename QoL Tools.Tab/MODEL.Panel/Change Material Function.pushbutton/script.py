# -*- coding: utf-8 -*-
"""Change the compound-layer function for a chosen material in used project walls and floors.

Revit / pyRevit target:
    Revit 2025, pyRevit 7.x, CPython 3

Workflow:
    1. Find used Basic Wall types and Floor types with compound structures.
    2. Let the user choose a material used in those compound structures.
    3. Let the user choose the new layer function.
    4. Preview the impact and ask for confirmation.
    5. Update all matching layers on each affected type.

Only the active document is modified. Linked models and unused types are not.
"""

from pyrevit import revit, forms

from Autodesk.Revit.DB import (
    FilteredElementCollector,
    Wall,
    WallKind,
    Floor,
    Material,
    ElementId,
    Transaction,
    SubTransaction,
    TransactionStatus,
    MaterialFunctionAssignment,
)


# -----------------------------------------------------------------------------
# Configuration
# -----------------------------------------------------------------------------

WINDOW_TITLE = "Change Wall / Floor Layer Function"
MEMBRANE_WIDTH_TOLERANCE = 1.0e-9  # internal feet; effectively zero thickness

FUNCTION_OPTIONS = [
    ("Structure", MaterialFunctionAssignment.Structure),
    ("Substrate", MaterialFunctionAssignment.Substrate),
    ("Insulation / Thermal-Air Layer", MaterialFunctionAssignment.Insulation),
    ("Finish 1", MaterialFunctionAssignment.Finish1),
    ("Finish 2", MaterialFunctionAssignment.Finish2),
    ("Membrane (zero thickness only)", MaterialFunctionAssignment.Membrane),
]


doc = revit.doc


def id_key(element_id):
    """Return a stable numeric key for ElementId across Revit versions."""
    try:
        return int(element_id.Value)
    except Exception:
        return int(element_id.IntegerValue)


def get_type_label(host_type, category_label):
    try:
        type_name = host_type.Name
    except Exception:
        type_name = "Type (ID {})".format(id_key(host_type.Id))
    return "{}: {}".format(category_label, type_name)


def safe_rollback(sub_transaction):
    try:
        if sub_transaction and sub_transaction.GetStatus() == TransactionStatus.Started:
            sub_transaction.RollBack()
    except Exception:
        pass


def _add_used_type(type_data, document, type_id, category_label, instance):
    """Add/increment a used host type, provided it has a compound structure."""
    key = id_key(type_id)
    if key not in type_data:
        host_type = document.GetElement(type_id)
        if host_type is None:
            return

        try:
            compound = host_type.GetCompoundStructure()
        except Exception:
            compound = None

        if compound is None:
            return

        type_data[key] = {
            "host_type": host_type,
            "category": category_label,
            "name": get_type_label(host_type, category_label),
            "instance_count": 0,
            "compound": compound,
        }

    type_data[key]["instance_count"] += 1


def collect_used_host_types(document):
    """Collect unique used Basic Wall and Floor types with compound structures."""
    type_data = {}

    walls = (FilteredElementCollector(document)
             .OfClass(Wall)
             .WhereElementIsNotElementType()
             .ToElements())

    for wall in walls:
        try:
            wall_type = document.GetElement(wall.GetTypeId())
            if wall_type is None or wall_type.Kind != WallKind.Basic:
                continue
            _add_used_type(type_data, document, wall.GetTypeId(), "Wall", wall)
        except Exception:
            # Skip unusual or unsupported wall instances without stopping the scan.
            continue

    floors = (FilteredElementCollector(document)
              .OfClass(Floor)
              .WhereElementIsNotElementType()
              .ToElements())

    for floor in floors:
        try:
            _add_used_type(type_data, document, floor.GetTypeId(), "Floor", floor)
        except Exception:
            # Skip unusual or unsupported floor instances without stopping the scan.
            continue

    return type_data


def build_material_usage(document, type_data):
    """Map material IDs to their usage in the collected wall/floor types."""
    material_usage = {}

    for type_key, entry in type_data.items():
        compound = entry["compound"]
        try:
            layers = compound.GetLayers()
        except Exception:
            continue

        for layer_index, layer in enumerate(layers):
            try:
                material_id = layer.MaterialId
                if material_id is None or material_id == ElementId.InvalidElementId:
                    continue

                material = document.GetElement(material_id)
                if not isinstance(material, Material):
                    continue

                material_key = id_key(material_id)
                if material_key not in material_usage:
                    material_usage[material_key] = {
                        "material": material,
                        "types": {},
                        "layer_count": 0,
                        "wall_type_keys": set(),
                        "floor_type_keys": set(),
                    }

                usage = material_usage[material_key]
                if type_key not in usage["types"]:
                    usage["types"][type_key] = {
                        "entry": entry,
                        "layers": [],
                    }

                usage["types"][type_key]["layers"].append({
                    "index": layer_index,
                    "width": layer.Width,
                    "function": compound.GetLayerFunction(layer_index),
                })
                usage["layer_count"] += 1
                if entry["category"] == "Wall":
                    usage["wall_type_keys"].add(type_key)
                elif entry["category"] == "Floor":
                    usage["floor_type_keys"].add(type_key)
            except Exception:
                continue

    return material_usage


def format_type_preview(type_rows, limit=15):
    names = sorted(
        [row["entry"]["name"] for row in type_rows],
        key=lambda value: value.lower(),
    )
    preview = "\n".join("• " + name for name in names[:limit])
    if len(names) > limit:
        preview += "\n• ... and {} more".format(len(names) - limit)
    return preview


def main():
    if doc is None:
        forms.alert("No active Revit document was found.", title=WINDOW_TITLE)
        return

    if doc.IsReadOnly:
        forms.alert("The active document is read-only. No changes can be made.",
                    title=WINDOW_TITLE, warn_icon=True)
        return

    # 1. Collect used Basic Wall and Floor types.
    type_data = collect_used_host_types(doc)
    if not type_data:
        forms.alert(
            "No used Basic Wall or Floor types with compound structures were found in this project.",
            title=WINDOW_TITLE,
        )
        return

    # 2. Collect materials used in their compound layers.
    material_usage = build_material_usage(doc, type_data)
    if not material_usage:
        forms.alert(
            "No assigned materials were found in the compound layers of used Basic Walls or Floors.",
            title=WINDOW_TITLE,
        )
        return

    material_rows = []
    material_by_label = {}
    for material_key, usage in material_usage.items():
        material = usage["material"]
        wall_count = len(usage["wall_type_keys"])
        floor_count = len(usage["floor_type_keys"])
        label = "{}  |  {} wall type(s), {} floor type(s), {} layer(s)".format(
            material.Name, wall_count, floor_count, usage["layer_count"]
        )
        # Add the ElementId only in the rare case that labels collide.
        if label in material_by_label:
            label = "{}  [ID {}]".format(label, material_key)
        material_rows.append((label, material_key))
        material_by_label[label] = material_key

    material_rows.sort(key=lambda row: row[0].lower())
    selected_material_label = forms.SelectFromList.show(
        [row[0] for row in material_rows],
        title=WINDOW_TITLE + " - Select Material",
        button_name="Select Material",
        multiselect=False,
    )
    if not selected_material_label:
        return

    selected_material_key = material_by_label[selected_material_label]
    selected_usage = material_usage[selected_material_key]
    selected_material = selected_usage["material"]

    # 3. Choose the new compound-layer function.
    function_labels = [item[0] for item in FUNCTION_OPTIONS]
    selected_function_label = forms.CommandSwitchWindow.show(
        function_labels,
        message="Choose the new function for every wall/floor layer using: {}".format(
            selected_material.Name
        ),
    )
    if not selected_function_label:
        return

    function_lookup = {label: function for label, function in FUNCTION_OPTIONS}
    selected_function = function_lookup[selected_function_label]

    # Determine which layers genuinely need a change.
    changed_layer_count = 0
    unchanged_layer_count = 0
    affected_type_rows = []
    membrane_conflicts = []

    for type_key, type_usage in selected_usage["types"].items():
        entry = type_usage["entry"]
        layers_to_change = []

        for layer_info in type_usage["layers"]:
            if layer_info["function"] == selected_function:
                unchanged_layer_count += 1
            else:
                layers_to_change.append(layer_info)

            if (selected_function == MaterialFunctionAssignment.Membrane
                    and abs(layer_info["width"]) > MEMBRANE_WIDTH_TOLERANCE):
                membrane_conflicts.append(entry["name"])

        if layers_to_change:
            affected_type_rows.append({
                "key": type_key,
                "entry": entry,
                "layers": layers_to_change,
            })
            changed_layer_count += len(layers_to_change)

    # A membrane layer must have zero thickness. Abort the whole operation
    # rather than making a partial update if any matching layer has thickness.
    if selected_function == MaterialFunctionAssignment.Membrane and membrane_conflicts:
        unique_conflicts = sorted(set(membrane_conflicts), key=lambda value: value.lower())
        preview = "\n".join("• " + name for name in unique_conflicts[:12])
        if len(unique_conflicts) > 12:
            preview += "\n• ... and {} more".format(len(unique_conflicts) - 12)
        forms.alert(
            "Revit requires Membrane layers to have zero thickness.\n\n"
            "At least one matching layer using this material has a non-zero thickness, "
            "so no wall or floor types were changed.\n\nAffected types:\n{}".format(preview),
            title=WINDOW_TITLE,
            warn_icon=True,
        )
        return

    if not affected_type_rows:
        forms.alert(
            "No changes are required. Every layer using '{}' already has the '{}' function.".format(
                selected_material.Name, selected_function_label
            ),
            title=WINDOW_TITLE,
        )
        return

    wall_type_rows = [row for row in affected_type_rows if row["entry"]["category"] == "Wall"]
    floor_type_rows = [row for row in affected_type_rows if row["entry"]["category"] == "Floor"]
    wall_layer_count = sum(len(row["layers"]) for row in wall_type_rows)
    floor_layer_count = sum(len(row["layers"]) for row in floor_type_rows)
    wall_instance_count = sum(row["entry"]["instance_count"] for row in wall_type_rows)
    floor_instance_count = sum(row["entry"]["instance_count"] for row in floor_type_rows)

    type_preview = format_type_preview(affected_type_rows)
    confirmation = (
        "Material: {}\n"
        "New layer function: {}\n\n"
        "Wall types to modify: {} ({} matching layers, {} instances)\n"
        "Floor types to modify: {} ({} matching layers, {} instances)\n"
        "Matching layers already using this function: {}\n\n"
        "Affected types:\n{}\n\n"
        "This edits the host types, so all instances of each affected type will be updated. "
        "Continue?"
    ).format(
        selected_material.Name,
        selected_function_label,
        len(wall_type_rows), wall_layer_count, wall_instance_count,
        len(floor_type_rows), floor_layer_count, floor_instance_count,
        unchanged_layer_count,
        type_preview,
    )

    if not forms.alert(confirmation, title=WINDOW_TITLE, yes=True, no=True,
                       warn_icon=True):
        return

    # 4. Apply. Each type is isolated in a SubTransaction so one invalid type
    #    does not prevent other valid types from being updated.
    transaction = Transaction(doc, "Change Wall / Floor Layer Function")
    updated_type_counts = {"Wall": 0, "Floor": 0}
    updated_layer_counts = {"Wall": 0, "Floor": 0}
    failed_types = []

    try:
        transaction.Start()

        for row in affected_type_rows:
            entry = row["entry"]
            host_type = entry["host_type"]
            category_label = entry["category"]
            sub_transaction = SubTransaction(doc)

            try:
                sub_transaction.Start()
                compound = host_type.GetCompoundStructure()
                if compound is None:
                    raise Exception("Type no longer has a compound structure.")

                local_changed_count = 0
                for layer_info in row["layers"]:
                    layer_index = layer_info["index"]
                    compound.SetLayerFunction(layer_index, selected_function)
                    local_changed_count += 1

                host_type.SetCompoundStructure(compound)
                sub_status = sub_transaction.Commit()
                if sub_status != TransactionStatus.Committed:
                    raise Exception("Revit did not commit this type.")

                updated_type_counts[category_label] += 1
                updated_layer_counts[category_label] += local_changed_count

            except Exception as error:
                safe_rollback(sub_transaction)
                failed_types.append((entry["name"], str(error)))

        transaction_status = transaction.Commit()
        if transaction_status != TransactionStatus.Committed:
            forms.alert(
                "Revit did not commit the changes. Transaction status: {}.\n\n"
                "Please check the model and run the tool again.".format(transaction_status),
                title=WINDOW_TITLE,
                warn_icon=True,
            )
            return

    except Exception as error:
        try:
            if transaction.GetStatus() == TransactionStatus.Started:
                transaction.RollBack()
        except Exception:
            pass
        forms.alert(
            "The operation could not be completed. Revit rolled back the transaction.\n\n{}".format(
                error
            ),
            title=WINDOW_TITLE,
            warn_icon=True,
        )
        return

    # 5. Report results.
    result_lines = [
        "Material: {}".format(selected_material.Name),
        "New function: {}".format(selected_function_label),
        "",
        "Updated wall types: {} of {}".format(
            updated_type_counts["Wall"], len(wall_type_rows)
        ),
        "Updated wall layers: {}".format(updated_layer_counts["Wall"]),
        "Updated floor types: {} of {}".format(
            updated_type_counts["Floor"], len(floor_type_rows)
        ),
        "Updated floor layers: {}".format(updated_layer_counts["Floor"]),
    ]

    if failed_types:
        result_lines.extend(["", "Types that could not be updated: {}".format(len(failed_types))])
        for name, error in failed_types[:10]:
            result_lines.append("• {} — {}".format(name, error[:180]))
        if len(failed_types) > 10:
            result_lines.append("• ... and {} more".format(len(failed_types) - 10))

    forms.alert(
        "\n".join(result_lines),
        title=WINDOW_TITLE,
        warn_icon=bool(failed_types),
    )


if __name__ == "__main__":
    main()
